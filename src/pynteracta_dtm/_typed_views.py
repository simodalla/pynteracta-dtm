# SPDX-License-Identifier: Apache-2.0
"""Parti comuni delle letture tipizzate sulle viste globali del datamart (spec 10).

Una lettura tipizzata conosce le viste che usa e le colonne che ne attende, con il tipo e il campo
del modello in cui finiscono (:class:`SourceColumn`). Prima di ogni query lo strumento legge gli
schemi di quelle viste dai metadati, senza costi, e si ferma con
:class:`~pynteracta_dtm.exceptions.ViewSchemaError` se una colonna manca o ha un altro tipo:
un cambiamento della piattaforma si vede subito, invece di dare dati sbagliati.

Qui stanno anche i campi nascosti da ``hidden_columns``, la conversione delle righe in modelli senza
riportare valori negli errori e il fuso in cui mostrare le date.
"""

from __future__ import annotations

import types
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, tzinfo
from typing import Any, Literal, TypeAliasType, Union, get_args, get_origin
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import pydantic
from google.cloud.bigquery import DatasetReference, SchemaField, TableReference

from pynteracta_dtm import _progress
from pynteracta_dtm._bigquery import READ_RETRY, READ_TIMEOUT, bigquery_errors
from pynteracta_dtm.catalog import _where
from pynteracta_dtm.exceptions import ColumnProblem, ViewSchemaError

# Sinonimi dei tipi di BigQuery: lo schema di una vista può usare l'uno o l'altro nome.
_TYPE_SYNONYMS = {
    "INT64": "INTEGER",
    "FLOAT64": "FLOAT",
    "BOOL": "BOOLEAN",
    "STRUCT": "RECORD",
}


@dataclass(frozen=True, slots=True)
class SourceColumn:
    """Una colonna attesa di una vista globale.

    Attributes:
        view: il nome della vista, nel dataset di lettura.
        alias: l'alias della vista nella query.
        column: il nome della colonna.
        type: il tipo atteso, con i nomi di BigQuery (``INTEGER``, ``STRING``, ``DATETIME``).
        field: il campo del modello in cui finisce, o ``None`` per una chiave di join.
        required: se il campo, quando si legge, non può essere vuoto.
        group: ``base`` per la vista principale, o il nome della join che porta la vista.
    """

    view: str
    alias: str
    column: str
    type: str
    field: str | None
    required: bool = False
    group: str = "base"


def normalized_type(field_type: str) -> str:
    """Il tipo di BigQuery con il nome usato negli schemi delle viste (``INT64`` → ``INTEGER``)."""
    upper = field_type.upper()
    return _TYPE_SYNONYMS.get(upper, upper)


def check_schemas(
    client: Any, project: str, dataset_id: str, columns: Sequence[SourceColumn]
) -> None:
    """Controlla che le viste abbiano le colonne attese, con il tipo atteso.

    Legge lo schema di ogni vista una volta, nell'ordine in cui compare in ``columns``, con una
    lettura dei metadati (nessuna query, nessun costo). Le colonne in più si ignorano.

    Raises:
        ViewSchemaError: almeno una colonna manca o ha un altro tipo; elenca tutte quelle in
            difetto, di tutte le viste.
        BigQueryError: una vista è assente o negata, o BigQuery non risponde; il messaggio
            nomina dataset e vista.
        AuthenticationError: sessione Google rifiutata.
    """
    views: dict[str, list[SourceColumn]] = {}
    for column in columns:
        views.setdefault(column.view, []).append(column)
    place = _where(project, dataset_id)
    problems: list[ColumnProblem] = []
    for position, (view, expected) in enumerate(views.items(), 1):
        _progress.report("Checking schemas", view, position, len(views))
        not_found = f"BigQuery did not find the view '{view}' in {place}"
        with bigquery_errors(f"view '{view}' in {place}", not_found=not_found):
            table = client.get_table(
                TableReference(DatasetReference(project, dataset_id), view),
                retry=READ_RETRY,
                timeout=READ_TIMEOUT,
            )
        found = {str(f.name).casefold(): normalized_type(str(f.field_type)) for f in table.schema}
        seen: set[str] = set()
        for column in expected:
            if column.column in seen:
                continue
            seen.add(column.column)
            kind = found.get(column.column.casefold())
            if kind != column.type:
                problems.append(ColumnProblem(view, column.column, column.type, kind))
    if problems:
        raise ViewSchemaError.from_problems(problems)


def hidden_fields(columns: Sequence[SourceColumn], hidden_columns: Iterable[str]) -> set[str]:
    """I campi nascosti da ``hidden_columns``: quelli il cui nome o la cui colonna è nell'elenco.

    Il confronto non distingue maiuscole e minuscole; un nome che non corrisponde a nessun campo né
    colonna si ignora. Le chiavi di join, che non hanno un campo, non si nascondono.
    """
    hidden = {name.casefold() for name in hidden_columns}
    return {
        column.field
        for column in columns
        if column.field is not None
        and (column.field.casefold() in hidden or column.column.casefold() in hidden)
    }


def _source(columns: Sequence[SourceColumn], field: str) -> SourceColumn | None:
    return next((column for column in columns if column.field == field), None)


def _place(column: SourceColumn | None, field: str) -> str:
    if column is None:
        return f"the field '{field}'"
    return f"the column '{column.column}' of the view '{column.view}'"


def to_models[M: pydantic.BaseModel](  # noqa: PLR0913  (il controllo dei doppioni è facoltativo)
    model: type[M],
    rows: Iterable[Mapping[str, Any]],
    columns: Sequence[SourceColumn],
    read: set[str],
    *,
    unique: str | None = None,
    seen: set[Any] | None = None,
) -> list[M]:
    """Le righe di una query con gli alias dei campi, convertite in modelli.

    I campi non letti restano al valore predefinito del modello (``None``). Un campo obbligatorio
    letto e vuoto, un valore che il modello rifiuta o, con ``unique``, un valore già visto (anche
    nelle chiamate precedenti con lo stesso ``seen``) rendono la lettura non valida.

    Raises:
        ViewSchemaError: il messaggio nomina vista e colonna, mai il valore della riga.
    """
    required = [c for c in columns if c.required and c.field is not None and c.field in read]
    known = seen if seen is not None else set()
    models: list[M] = []
    for row in rows:
        for column in required:
            if row.get(str(column.field)) is None:
                raise ViewSchemaError(
                    f"{_place(column, str(column.field))} is empty in a row: "
                    "the view does not have the expected content"
                )
        try:
            item = model.model_validate(dict(row))
        except pydantic.ValidationError as exc:
            # L'errore di pydantic riporta il valore: si usano solo il campo e il tipo dell'errore.
            first = exc.errors(include_input=False, include_url=False)[0]
            field = str(first["loc"][0]) if first["loc"] else "?"
            raise ViewSchemaError(
                f"{_place(_source(columns, field), field)} has a value of an unexpected kind "
                f"({first['type']}): the view does not have the expected content"
            ) from None
        if unique is not None:
            key = getattr(item, unique)
            if key in known:
                raise ViewSchemaError(
                    f"{_place(_source(columns, unique), unique)} repeats a value in more rows: "
                    "the view does not have the expected content"
                )
            known.add(key)
        models.append(item)
    return models


def display_zone(name: str | None) -> tzinfo | None:
    """Il fuso di nome ``name`` (IANA), o ``None`` per il fuso della macchina.

    Raises:
        ValueError: il nome non è un fuso conosciuto.
    """
    if name is None:
        return None
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError):
        raise ValueError(f"unknown time zone '{name}': use an IANA name such as UTC") from None


def in_zone(value: datetime | None, zone: tzinfo | None) -> datetime | None:
    """Lo stesso istante nel fuso ``zone``, o in quello della macchina se ``zone`` è ``None``."""
    if value is None:
        return None
    return value.astimezone() if zone is None else value.astimezone(zone)


def localize(value: datetime, zone: tzinfo | None) -> datetime:
    """Un istante: ``value`` se ha già il fuso, altrimenti letto nel fuso ``zone`` o della macchina.

    Un'ora che non esiste o è ripetuta nel fuso (ora legale) si legge come fa Python, con
    ``fold=0``.
    """
    if value.tzinfo is not None:
        return value
    return value.astimezone() if zone is None else value.replace(tzinfo=zone)


_EXPORT_TYPES: dict[type, str] = {
    bool: "BOOLEAN",
    int: "INTEGER",
    str: "STRING",
    datetime: "TIMESTAMP",
}


def _export_type(annotation: Any) -> str:
    if isinstance(annotation, TypeAliasType):
        return _export_type(annotation.__value__)
    if get_origin(annotation) in {Union, types.UnionType}:
        (inner,) = [arg for arg in get_args(annotation) if arg is not type(None)]
        return _export_type(inner)
    if get_origin(annotation) is Literal:
        return "STRING"
    return _EXPORT_TYPES[annotation]


def export_schema(
    model: type[pydantic.BaseModel], fields: Sequence[str]
) -> tuple[SchemaField, ...]:
    """Lo schema di BigQuery con cui esportare i campi ``fields`` del modello.

    Interi, testo, booleani e istanti con fuso (``TIMESTAMP``); un valore fra pochi
    (``Literal``) è testo. Tutti i campi ammettono il vuoto.
    """
    return tuple(
        SchemaField(name, _export_type(model.model_fields[name].annotation), mode="NULLABLE")
        for name in fields
    )
