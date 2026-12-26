# SPDX-License-Identifier: Apache-2.0
"""Catalogo del datamart: oggetti dei dataset, schemi e mappa dei campi (spec 04).

Si leggono solo metadati, con le chiamate ``list_tables`` e ``get_table`` di BigQuery: nessuna
query, nessun job, nessun costo, e le letture si ritentano da sole. Gli errori arrivano come
eccezioni di :mod:`pynteracta_dtm.exceptions`:

- :class:`~pynteracta_dtm.exceptions.ConfigurationError`: campo del profilo mancante;
- :class:`~pynteracta_dtm.exceptions.AuthenticationError`: sessione Google assente o rifiutata;
- :class:`~pynteracta_dtm.exceptions.BigQueryError`: dataset o oggetto negato o non trovato,
  errore di BigQuery o della rete.

Nessuna funzione scrive sullo standard output o legge lo standard input. I log riportano ruoli dei
dataset, nomi degli oggetti e conteggi, mai etichette o dati.
"""

from __future__ import annotations

import dataclasses
import re
from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING, Any, Literal

import structlog
from google.cloud.bigquery import DatasetReference, SchemaField, TableReference

from pynteracta_dtm import _labels, _progress, auth
from pynteracta_dtm._bigquery import READ_RETRY, READ_TIMEOUT, bigquery_errors
from pynteracta_dtm.exceptions import BigQueryError, ViewNameError

if TYPE_CHECKING:
    from collections.abc import Sequence

    from pynteracta_dtm.config import ResolvedProfile

__all__ = [
    "COMMUNITY_VIEW_PATTERN",
    "CatalogObject",
    "Column",
    "DatasetRole",
    "Field",
    "FieldColumns",
    "FieldMap",
    "FieldOrigin",
    "TableSchema",
    "community_id",
    "field_map",
    "list_objects",
    "parse_columns",
    "table_schema",
    "to_json",
]

type DatasetRole = Literal["read", "custom"]
"""Il ruolo di un dataset nel profilo: ``read`` (``read_dataset``) o ``custom``
(``custom_dataset``)."""

type FieldOrigin = Literal["post", "workflow"]
"""Da dove viene un campo: ``post`` (colonne ``id_``) o ``workflow`` (colonne ``wf_``, campi
delle schermate del workflow)."""

_ROLES: tuple[DatasetRole, ...] = ("read", "custom")
_ORIGINS: dict[str, FieldOrigin] = {"id": "post", "wf": "workflow"}

COMMUNITY_VIEW_PATTERN = re.compile(r"^DATAMART_COMM([0-9]+)_POST_M$")
"""La forma del nome delle viste per community; il gruppo è l'id della community."""

_FIELD = re.compile(r"^(id|wf)_([0-9]+)_(.+)$")
_SUFFIXES = (
    ("_plain", "plain"),
    ("_delta", "formatted"),
    ("_label", "link_label"),
    ("_url", "link_url"),
)
_LINK_ROLES = frozenset({"link_label", "link_url"})

_log = structlog.get_logger("pynteracta_dtm.catalog")


@dataclass(frozen=True, slots=True)
class CatalogObject:
    """Una tabella o vista di un dataset del profilo.

    Attributes:
        dataset: ruolo del dataset: ``read`` o ``custom``.
        dataset_id: nome del dataset in BigQuery.
        name: nome dell'oggetto.
        type: tipo di BigQuery: ``TABLE``, ``VIEW``, ``MATERIALIZED_VIEW``, ``EXTERNAL``,
            ``SNAPSHOT``…
        created: data di creazione, in UTC; ``None`` se BigQuery non la dà.
    """

    dataset: DatasetRole
    dataset_id: str
    name: str
    type: str
    created: datetime | None


@dataclass(frozen=True, slots=True)
class Column:
    """Una colonna di uno schema, con i suoi sottocampi.

    Attributes:
        name: nome della colonna.
        path: percorso puntato dalla radice dello schema (``parent.child.leaf``).
        type: tipo di BigQuery: ``STRING``, ``INTEGER``, ``RECORD``…
        mode: ``NULLABLE``, ``REQUIRED`` o ``REPEATED``.
        description: descrizione, se c'è.
        fields: i sottocampi di una colonna ``RECORD``, nell'ordine dello schema.
    """

    name: str
    path: str
    type: str
    mode: str
    description: str | None = None
    fields: tuple[Column, ...] = ()


@dataclass(frozen=True, slots=True)
class TableSchema:
    """Lo schema di una tabella o vista.

    Attributes:
        dataset: ruolo del dataset: ``read`` o ``custom``.
        dataset_id: nome del dataset in BigQuery.
        name: nome dell'oggetto.
        type: tipo di BigQuery dell'oggetto.
        columns: le colonne di primo livello, con i sottocampi annidati.
    """

    dataset: DatasetRole
    dataset_id: str
    name: str
    type: str
    columns: tuple[Column, ...]

    def flat(self) -> list[Column]:
        """Tutte le colonne, sottocampi compresi, nell'ordine dello schema."""
        result: list[Column] = []

        def visit(columns: tuple[Column, ...]) -> None:
            for col in columns:
                result.append(col)
                visit(col.fields)

        visit(self.columns)
        return result


@dataclass(frozen=True, slots=True)
class FieldColumns:
    """Le colonne di un campo, per ruolo.

    Attributes:
        value: la colonna del valore (``id_<n>_<nome>``).
        plain: la variante di testo semplice (``…_plain``).
        formatted: la variante di testo formattato (``…_delta``).
        link_label: il testo di un campo link (``…_label``).
        link_url: l'indirizzo di un campo link (``…_url``).
    """

    value: str | None = None
    plain: str | None = None
    formatted: str | None = None
    link_label: str | None = None
    link_url: str | None = None


@dataclass(frozen=True, slots=True)
class Field:
    """Un campo di Interacta in una vista per community.

    Attributes:
        origin: ``post`` (colonne ``id_``) o ``workflow`` (colonne ``wf_``).
        field_id: id del campo in Interacta.
        column_label: il nome come compare nella colonna, senza prefisso e suffisso.
        type: tipo di BigQuery della colonna del valore, o della prima variante.
        multiple: la colonna è ripetuta (``REPEATED``): il campo ha più valori.
        columns: le colonne del campo, per ruolo.
        label: etichetta in Interacta, se chiesta e trovata.
        interacta_type: tipo del campo in Interacta, se chiesto e trovato.
        found: se il campo c'è nella definizione di Interacta; ``None`` senza etichette.
    """

    origin: FieldOrigin
    field_id: int
    column_label: str
    type: str
    multiple: bool
    columns: FieldColumns
    label: str | None = None
    interacta_type: str | None = None
    found: bool | None = None


@dataclass(frozen=True, slots=True)
class FieldMap:
    """La mappa dei campi di una vista per community.

    Attributes:
        dataset: ruolo del dataset: ``read`` o ``custom``.
        dataset_id: nome del dataset in BigQuery.
        view: nome della vista.
        community_id: id della community, dal nome della vista.
        fields: i campi riconosciuti, prima quelli del post e poi quelli del workflow, per id.
        fixed_columns: le altre colonne di primo livello, nell'ordine dello schema.
        labels: ``none`` (non chieste), ``loaded`` (lette da Interacta) o ``unavailable``.
        labels_problem: perché le etichette non sono arrivate; ``None`` altrimenti.
    """

    dataset: DatasetRole
    dataset_id: str
    view: str
    community_id: int
    fields: tuple[Field, ...]
    fixed_columns: tuple[Column, ...]
    labels: Literal["none", "loaded", "unavailable"] = "none"
    labels_problem: str | None = None


def to_json(obj: Any) -> dict[str, Any]:
    """Un oggetto del catalogo come dizionario adatto a ``json.dumps``.

    Le date diventano testi ISO 8601 con il fuso orario; le colonne annidate restano annidate.
    """
    if not dataclasses.is_dataclass(obj) or isinstance(obj, type):
        raise TypeError(f"not a catalog object: {type(obj).__name__}")
    return _jsonable(dataclasses.asdict(obj))


def _jsonable(value: Any) -> Any:
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, dict):
        return {key: _jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(item) for item in value]
    return value


def _dataset_id(resolved: ResolvedProfile, role: DatasetRole) -> str:
    """Il nome del dataset del ruolo, o ``ConfigurationError`` se il profilo non lo ha."""
    dataset_id: str = resolved.require("read_dataset" if role == "read" else "custom_dataset")
    return dataset_id


def _where(project: str, dataset_id: str) -> str:
    return f"dataset '{dataset_id}' of project '{project}'"


def list_objects(
    resolved: ResolvedProfile, dataset: DatasetRole | None = None
) -> list[CatalogObject]:
    """Le tabelle e le viste dei dataset del profilo.

    Args:
        resolved: il profilo risolto; servono ``project`` e ``read_dataset``.
        dataset: ``read`` o ``custom`` per un solo dataset; ``None`` per tutti e due, o per il
            solo dataset di lettura se il profilo non ha ``custom_dataset``.

    Returns:
        Gli oggetti ordinati per dataset (lettura prima) e per nome.

    Raises:
        ConfigurationError: manca ``project``, ``read_dataset`` o, con ``dataset="custom"``,
            ``custom_dataset``. Prima di ogni richiesta.
        AuthenticationError: sessione Google assente o rifiutata.
        BigQueryError: uno dei dataset è negato, non esiste o non risponde; nessun elenco
            parziale.
    """
    project: str = resolved.require("project")
    resolved.require("read_dataset")
    if dataset is not None:
        roles: tuple[DatasetRole, ...] = (dataset,)
    else:
        roles = _ROLES if resolved.settings.custom_dataset is not None else ("read",)
    datasets = [(role, _dataset_id(resolved, role)) for role in roles]

    objects: list[CatalogObject] = []
    client = auth.bigquery_client(resolved)
    try:
        for position, (role, dataset_id) in enumerate(datasets, 1):
            _progress.report("Listing objects", dataset_id, position, len(datasets))
            with bigquery_errors(_where(project, dataset_id)):
                items = list(
                    client.list_tables(
                        DatasetReference(project, dataset_id),
                        retry=READ_RETRY,
                        timeout=READ_TIMEOUT,
                    )
                )
            objects += [
                CatalogObject(
                    dataset=role,
                    dataset_id=dataset_id,
                    name=str(item.table_id),
                    type=str(item.table_type),
                    created=item.created,
                )
                for item in items
            ]
            _log.info("catalog.listed", dataset=role, count=len(items))
    finally:
        client.close()
    return sorted(objects, key=lambda o: (_ROLES.index(o.dataset), o.name))


def _column(field: SchemaField, parent: str | None = None) -> Column:
    path = field.name if parent is None else f"{parent}.{field.name}"
    children: tuple[SchemaField, ...] = tuple(field.fields or ())
    return Column(
        name=str(field.name),
        path=path,
        type=str(field.field_type),
        mode=str(field.mode),
        description=field.description,
        fields=tuple(_column(child, path) for child in children),
    )


def table_schema(
    resolved: ResolvedProfile, name: str, *, dataset: DatasetRole = "read"
) -> TableSchema:
    """Lo schema di una tabella o vista di un dataset del profilo.

    Args:
        resolved: il profilo risolto; servono ``project`` e ``read_dataset``.
        name: il nome dell'oggetto, senza progetto né dataset.
        dataset: ``read`` (predefinito) o ``custom``; l'oggetto non si cerca nell'altro.

    Raises:
        ConfigurationError: manca ``project``, ``read_dataset`` o, con ``dataset="custom"``,
            ``custom_dataset``. Prima di ogni richiesta.
        AuthenticationError: sessione Google assente o rifiutata.
        BigQueryError: oggetto non trovato (anche un nome con ``.``, senza richieste), negato,
            errore di BigQuery o della rete. Il messaggio nomina dataset e oggetto.
    """
    project: str = resolved.require("project")
    resolved.require("read_dataset")
    dataset_id = _dataset_id(resolved, dataset)
    where = f"object '{name}' in {_where(project, dataset_id)}"
    not_found = f"BigQuery did not find '{name}' in {_where(project, dataset_id)}"
    if not name or "." in name:
        raise BigQueryError(not_found)

    client = auth.bigquery_client(resolved)
    try:
        _progress.report("Reading metadata", name)
        with bigquery_errors(where, not_found=not_found):
            table = client.get_table(
                TableReference(DatasetReference(project, dataset_id), name),
                retry=READ_RETRY,
                timeout=READ_TIMEOUT,
            )
    finally:
        client.close()
    schema = TableSchema(
        dataset=dataset,
        dataset_id=dataset_id,
        name=name,
        type=str(table.table_type),
        columns=tuple(_column(field) for field in table.schema),
    )
    _log.info("catalog.schema_read", dataset=dataset, object=name, columns=len(schema.flat()))
    return schema


def community_id(view: str) -> int:
    """L'id della community dal nome di una vista per community.

    Raises:
        ViewNameError: il nome non ha la forma ``DATAMART_COMM<id>_POST_M``.
    """
    match = COMMUNITY_VIEW_PATTERN.fullmatch(view)
    if match is None:
        raise ViewNameError(
            f"'{view}' is not a community view: expected a name like DATAMART_COMM<id>_POST_M"
        )
    return int(match.group(1))


def _role(rest: str) -> tuple[str, str]:
    """Ruolo della colonna e nome del campo, dal resto del nome dopo ``<origine>_<id>_``.

    I ruoli del link (``link_label``, ``link_url``) sono candidati: valgono solo in coppia.
    """
    for suffix, role in _SUFFIXES:
        if rest.endswith(suffix) and len(rest) > len(suffix):
            return role, rest[: -len(suffix)]
    return "value", rest


def _label(name: str, field_id: int) -> str:
    """Il nome dalla colonna senza la coda ``_column_<id>`` del campo stesso."""
    tail = f"_column_{field_id}"
    return name[: -len(tail)] if name.endswith(tail) and len(name) > len(tail) else name


def parse_columns(columns: Sequence[Column]) -> tuple[list[Field], list[Column]]:
    """Riconosce i campi di Interacta tra le colonne di primo livello di una vista.

    Una colonna ``id_<n>_<nome>`` è un campo del post, ``wf_<n>_<nome>`` un campo delle schermate
    del workflow; i suffissi ``_plain`` e ``_delta`` sono le varianti di testo semplice e
    formattato, ``_label`` e ``_url`` il testo e l'indirizzo di un campo link, ma solo quando il
    campo ha tutte e due le colonne (da sola, una delle due è la colonna del valore). Le colonne
    dello stesso campo (origine e id) si raggruppano; una seconda colonna con lo stesso ruolo
    resta tra le fisse, così nessuna colonna sparisce. Dal nome dalla colonna si toglie la coda
    ``_column_<id>`` quando l'id è quello del campo.

    Returns:
        I campi, prima quelli del post e poi quelli del workflow, per id; le colonne fisse,
        nell'ordine dello schema.
    """
    candidates: dict[tuple[FieldOrigin, int], list[tuple[Column, str, str, str]]] = {}
    for col in columns:
        match = _FIELD.fullmatch(col.name)
        if match is None:
            continue
        key = (_ORIGINS[match.group(1)], int(match.group(2)))
        role, name = _role(match.group(3))
        candidates.setdefault(key, []).append((col, role, name, match.group(3)))

    taken: set[str] = set()
    fields: list[Field] = []
    for (origin, field_id), entries in candidates.items():
        link = {"link_label", "link_url"} <= {role for _, role, _, _ in entries}
        roles: dict[str, tuple[Column, str]] = {}
        for col, found, short, rest in entries:
            role, name = ("value", rest) if found in _LINK_ROLES and not link else (found, short)
            if role not in roles:
                roles[role] = (col, name)
                taken.add(col.name)
        main, name = roles.get("value") or next(iter(roles.values()))
        fields.append(
            Field(
                origin=origin,
                field_id=field_id,
                column_label=_label(name, field_id),
                type=main.type,
                multiple=main.mode == "REPEATED",
                columns=FieldColumns(
                    value=_name(roles, "value"),
                    plain=_name(roles, "plain"),
                    formatted=_name(roles, "formatted"),
                    link_label=_name(roles, "link_label"),
                    link_url=_name(roles, "link_url"),
                ),
            )
        )
    fields.sort(key=lambda f: (f.origin != "post", f.field_id))
    fixed = [col for col in columns if col.name not in taken]
    return fields, fixed


def _name(roles: dict[str, tuple[Column, str]], role: str) -> str | None:
    entry = roles.get(role)
    return None if entry is None else entry[0].name


def field_map(
    resolved: ResolvedProfile,
    view: str,
    *,
    dataset: DatasetRole = "read",
    labels: bool = False,
) -> FieldMap:
    """La mappa dei campi di una vista per community (``DATAMART_COMM<id>_POST_M``).

    Args:
        resolved: il profilo risolto; servono ``project`` e ``read_dataset``.
        view: il nome della vista.
        dataset: ``read`` (predefinito) o ``custom``.
        labels: aggiunge etichetta e tipo di Interacta, con il profilo di ``pynteracta`` indicato
            da ``pynteracta_profile``. Se le etichette non arrivano la mappa resta senza, con
            ``labels="unavailable"`` e il motivo in ``labels_problem``: non è un errore.

    Raises:
        ViewNameError: il nome non è di una vista per community; prima di ogni richiesta.
        ConfigurationError: come :func:`table_schema`.
        AuthenticationError: come :func:`table_schema`.
        BigQueryError: come :func:`table_schema`.
    """
    cid = community_id(view)
    schema = table_schema(resolved, view, dataset=dataset)
    fields, fixed = parse_columns(schema.columns)
    mapping = FieldMap(
        dataset=dataset,
        dataset_id=schema.dataset_id,
        view=view,
        community_id=cid,
        fields=tuple(fields),
        fixed_columns=tuple(fixed),
    )
    if labels:
        mapping = _with_labels(resolved, mapping)
    _log.info("catalog.fields_mapped", community=cid, fields=len(fields), labels=mapping.labels)
    return mapping


def _with_labels(resolved: ResolvedProfile, mapping: FieldMap) -> FieldMap:
    """La mappa con le etichette di Interacta, o senza e con il motivo."""
    name = resolved.settings.pynteracta_profile
    if name is None:
        return dataclasses.replace(
            mapping,
            labels="unavailable",
            labels_problem=f"profile '{resolved.name}' has no pynteracta_profile",
        )
    _progress.report("Reading the labels from Interacta")
    result = _labels.fetch_labels(name, mapping.community_id)
    if isinstance(result, str):
        return dataclasses.replace(mapping, labels="unavailable", labels_problem=result)
    fields = []
    for f in mapping.fields:
        info = (result.post if f.origin == "post" else result.workflow).get(f.field_id)
        if info is None:
            fields.append(dataclasses.replace(f, found=False))
        else:
            fields.append(
                dataclasses.replace(f, label=info.label, interacta_type=info.type, found=True)
            )
    return dataclasses.replace(mapping, fields=tuple(fields), labels="loaded")
