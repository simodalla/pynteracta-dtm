# SPDX-License-Identifier: Apache-2.0
"""Client BigQuery finto per i test del catalogo (spec 04).

Gli oggetti restituiti sono ``TableListItem`` e ``Table`` veri di ``google-cloud-bigquery``,
costruiti da risorse API finte: nomi e tipi dei campi sono quelli della libreria. Il client
registra ogni chiamata; i metodi di scrittura e quelli che creano job sollevano
:class:`ForbiddenCall`, che deriva da ``BaseException`` perché nessuna traduzione degli errori
la possa assorbire (04-C11). Tutti i valori sono finti (RNF-003).
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from google.cloud.bigquery import DatasetReference, TableReference
from google.cloud.bigquery.table import Table, TableListItem

PROJECT = "example-project"
READ_DATASET = "example_read"
CUSTOM_DATASET = "example_custom"
COMMUNITY_ID = 1234
COMMUNITY_VIEW = f"DATAMART_COMM{COMMUNITY_ID}_POST_M"
CREATED = datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC)

METADATA_METHODS = frozenset({"list_tables", "get_table", "close"})
FORBIDDEN_METHODS = frozenset(
    {
        "query",
        "query_and_wait",
        "load_table_from_uri",
        "load_table_from_file",
        "load_table_from_dataframe",
        "load_table_from_json",
        "insert_rows",
        "insert_rows_json",
        "insert_rows_from_dataframe",
        "create_table",
        "create_dataset",
        "create_routine",
        "delete_table",
        "delete_dataset",
        "delete_routine",
        "update_table",
        "update_dataset",
        "copy_table",
        "extract_table",
        "list_rows",
        "get_job",
        "list_jobs",
    }
)


class ForbiddenCall(BaseException):
    """Il codice sotto test ha chiamato un metodo che scrive, crea job o legge righe."""


def column(
    name: str,
    type_: str = "STRING",
    mode: str = "NULLABLE",
    *,
    description: str | None = None,
    fields: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """La risorsa API di una colonna."""
    resource: dict[str, Any] = {"name": name, "type": type_, "mode": mode}
    if description is not None:
        resource["description"] = description
    if fields is not None:
        resource["fields"] = fields
    return resource


@dataclass
class FakeObject:
    """Una tabella o vista finta: tipo, data di creazione e colonne."""

    type: str = "VIEW"
    created: datetime | None = CREATED
    columns: list[dict[str, Any]] = field(default_factory=list)

    def resource(self, project: str, dataset: str, name: str) -> dict[str, Any]:
        data: dict[str, Any] = {
            "tableReference": {"projectId": project, "datasetId": dataset, "tableId": name},
            "type": self.type,
            "schema": {"fields": self.columns},
        }
        if self.created is not None:
            data["creationTime"] = str(int(self.created.timestamp() * 1000))
        return data


@dataclass
class Call:
    """Una chiamata registrata."""

    method: str
    target: str = ""
    retry: Any = None
    timeout: Any = None


class FakeBigQueryClient:
    """Al posto di ``bigquery.Client``: dataset finti, chiamate registrate, errori programmabili.

    ``datasets`` mappa il nome del dataset agli oggetti per nome; ``errors`` mappa un dataset
    (``"d"``) o un oggetto (``"d.nome"``) all'eccezione da sollevare.
    """

    def __init__(self, project: str = PROJECT) -> None:
        self.project = project
        self.datasets: dict[str, dict[str, FakeObject]] = {}
        self.errors: dict[str, BaseException] = {}
        self.calls: list[Call] = []
        self.forbidden: list[str] = []
        self.built = 0  # quante volte la fixture ha "costruito" il client

    def add(self, dataset: str, name: str, obj: FakeObject | None = None) -> FakeObject:
        """Aggiunge (o sostituisce) un oggetto e lo restituisce."""
        obj = obj or FakeObject()
        self.datasets.setdefault(dataset, {})[name] = obj
        return obj

    def methods(self) -> list[str]:
        return [call.method for call in self.calls]

    def list_tables(
        self, dataset: DatasetReference, *, retry: Any = None, timeout: Any = None
    ) -> Iterator[TableListItem]:
        self.calls.append(Call("list_tables", dataset.dataset_id, retry, timeout))
        if dataset.dataset_id in self.errors:
            raise self.errors[dataset.dataset_id]
        objects = self.datasets.get(dataset.dataset_id, {})
        return iter(
            [
                TableListItem(obj.resource(dataset.project, dataset.dataset_id, name))
                for name, obj in objects.items()
            ]
        )

    def get_table(self, table: TableReference, *, retry: Any = None, timeout: Any = None) -> Table:
        target = f"{table.dataset_id}.{table.table_id}"
        self.calls.append(Call("get_table", target, retry, timeout))
        for key in (target, table.dataset_id):
            if key in self.errors:
                raise self.errors[key]
        obj = self.datasets.get(table.dataset_id, {}).get(table.table_id)
        if obj is None:
            from google.api_core.exceptions import NotFound  # noqa: PLC0415

            raise NotFound(f"Not found: Table {target}")
        return Table.from_api_repr(obj.resource(table.project, table.dataset_id, table.table_id))

    def close(self) -> None:
        self.calls.append(Call("close"))

    def __getattr__(self, name: str) -> Any:
        if name in FORBIDDEN_METHODS:

            def forbidden(*_: object, **__: object) -> None:
                self.forbidden.append(name)
                raise ForbiddenCall(f"the catalog must not call BigQuery '{name}'")

            return forbidden
        raise AttributeError(name)


def table_rows(stdout: str) -> list[list[str]]:
    """Le righe di dati delle tabelle Rich stampate dalla CLI, cella per cella."""
    return [
        [cell.strip() for cell in line.split("│")[1:-1]]
        for line in stdout.splitlines()
        if line.startswith("│")
    ]
