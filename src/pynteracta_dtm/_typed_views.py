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

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Any

from google.cloud.bigquery import DatasetReference, TableReference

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
    for view, expected in views.items():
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


def views_of(columns: Iterable[SourceColumn]) -> list[str]:
    """Le viste delle colonne, senza doppioni, nell'ordine in cui compaiono."""
    return list(dict.fromkeys(column.view for column in columns))
