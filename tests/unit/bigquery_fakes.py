# SPDX-License-Identifier: Apache-2.0
"""Client BigQuery finto per i test del catalogo (spec 04) e della lettura (spec 05).

Gli oggetti restituiti sono ``TableListItem`` e ``Table`` veri di ``google-cloud-bigquery``,
costruiti da risorse API finte: nomi e tipi dei campi sono quelli della libreria. Il client
registra ogni chiamata; i metodi di scrittura e quelli che creano job sollevano
:class:`ForbiddenCall`, che deriva da ``BaseException`` perché nessuna traduzione degli errori
la possa assorbire (04-C11). Tutti i valori sono finti (RNF-003).

Con ``reads=True`` (spec 05) il client permette anche le letture di righe: ``query``, per la
prova a secco e per i job, e ``list_rows``. Le righe sono ``Row`` veri e gli schemi
``SchemaField`` veri; ogni job registra testo e configurazione. Le scritture restano vietate.

Con ``dry_runs_only=True`` (spec 06) il client permette, oltre ai metadati, solo le prove a secco,
programmabili per testo con ``dry_runs``: una ``query`` vera è vietata come una scrittura.

Con ``view_writes=True`` (spec 07) permette in più di creare e aggiornare le viste del dataset
personalizzato, e nient'altro: ogni scrittura finisce in ``writes`` e cambia l'``etag``.
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from google.api_core import exceptions as api_exceptions
from google.cloud.bigquery import DatasetReference, QueryJobConfig, SchemaField, TableReference
from google.cloud.bigquery.table import Row, Table, TableListItem

PROJECT = "example-project"
READ_DATASET = "example_read"
CUSTOM_DATASET = "example_custom"
COMMUNITY_ID = 1234
COMMUNITY_VIEW = f"DATAMART_COMM{COMMUNITY_ID}_POST_M"
CREATED = datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC)

METADATA_METHODS = frozenset({"list_tables", "get_table", "close"})
READ_METHODS = frozenset({"query", "list_rows"})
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
    rows: list[dict[str, Any]] = field(default_factory=list)
    view_query: str | None = None
    legacy: bool = False
    description: str | None = None
    labels: dict[str, str] = field(default_factory=dict)
    etag: str | None = None

    def resource(self, project: str, dataset: str, name: str) -> dict[str, Any]:
        data: dict[str, Any] = {
            "tableReference": {"projectId": project, "datasetId": dataset, "tableId": name},
            "type": self.type,
            "schema": {"fields": self.columns},
        }
        if self.created is not None:
            data["creationTime"] = str(int(self.created.timestamp() * 1000))
        if self.view_query is not None:
            data["view"] = {"query": self.view_query, "useLegacySql": self.legacy}
        if self.description is not None:
            data["description"] = self.description
        if self.labels:
            data["labels"] = dict(self.labels)
        if self.etag is not None:
            data["etag"] = self.etag
        return data

    def list_resource(self, project: str, dataset: str, name: str) -> dict[str, Any]:
        """Come BigQuery nell'elenco: senza SQL, dialetto e descrizione."""
        data = self.resource(project, dataset, name)
        hidden = {"view", "description", "schema", "etag"}
        return {key: data[key] for key in data if key not in hidden}


@dataclass
class Call:
    """Una chiamata registrata."""

    method: str
    target: str = ""
    retry: Any = None
    timeout: Any = None
    config: Any = None
    selected_fields: list[str] | None = None
    max_results: int | None = None


@dataclass
class Write:
    """Una scrittura ricevuta dal client finto, riuscita o no.

    ``fields`` sono i campi nominati da un aggiornamento, ``resource`` ciò che è stato inviato.
    """

    method: str
    name: str
    fields: tuple[str, ...]
    resource: dict[str, Any]
    etag: str | None
    retry: Any
    timeout: Any


def schema_fields(columns: list[dict[str, Any]]) -> list[SchemaField]:
    """Gli ``SchemaField`` veri delle risorse API ``columns``."""
    return [SchemaField.from_api_repr(column) for column in columns]


def make_row(fields: list[SchemaField], values: dict[str, Any]) -> Row:
    """Un ``Row`` vero con i valori per nome; le colonne mancanti valgono ``None``."""
    return Row(tuple(values.get(f.name) for f in fields), {f.name: i for i, f in enumerate(fields)})


class FakeRowIterator:
    """Al posto di ``RowIterator``: schema, totale, righe e pagine.

    ``page_error`` solleva l'eccezione quando si chiede quella pagina (contata da 0).
    """

    def __init__(
        self,
        fields: list[SchemaField],
        rows: list[dict[str, Any]],
        *,
        total_rows: int | None = None,
        page_size: int = 100,
        page_error: tuple[int, BaseException] | None = None,
    ) -> None:
        self.schema = fields
        self._rows = [make_row(fields, values) for values in rows]
        self.total_rows = len(rows) if total_rows is None else total_rows
        self._page_size = page_size
        self._page_error = page_error

    def __iter__(self) -> Iterator[Row]:
        for page in self.pages:
            yield from page

    @property
    def pages(self) -> Iterator[list[Row]]:
        for number, start in enumerate(range(0, len(self._rows), self._page_size)):
            if self._page_error is not None and self._page_error[0] == number:
                raise self._page_error[1]
            yield self._rows[start : start + self._page_size]


@dataclass
class FakeQuery:
    """Il risultato programmato delle query: prova a secco, job e righe.

    ``dry_run_error``, ``job_error`` e ``result_error`` sono sollevati dalla prova a secco, dalla
    creazione del job o dalla lettura del risultato; ``page_error`` da una pagina.
    """

    columns: list[dict[str, Any]] = field(default_factory=lambda: [column("example_id", "INTEGER")])
    rows: list[dict[str, Any]] = field(default_factory=list)
    statement_type: str = "SELECT"
    estimated_bytes: int = 1_000
    bytes_billed: int = 10_485_760
    page_size: int = 100
    dry_run_error: BaseException | None = None
    job_error: BaseException | None = None
    result_error: BaseException | None = None
    page_error: tuple[int, BaseException] | None = None


class FakeJob:
    """Al posto di ``QueryJob``: tipo di istruzione, schema, byte, id e risultato."""

    def __init__(self, client: FakeBigQueryClient, query: FakeQuery, *, dry_run: bool) -> None:
        self._client = client
        self._query = query
        self.job_id = None if dry_run else f"example-job-{len(client.jobs)}"
        self.statement_type = query.statement_type
        self.schema = schema_fields(query.columns)
        self.total_bytes_processed = query.estimated_bytes
        self.total_bytes_billed = None if dry_run else query.bytes_billed

    def result(
        self, *, max_results: int | None = None, retry: Any = None, timeout: Any = None
    ) -> FakeRowIterator:
        self._client.calls.append(
            Call("result", self.job_id or "", retry, timeout, max_results=max_results)
        )
        if self._query.result_error is not None:
            raise self._query.result_error
        rows = self._query.rows
        return FakeRowIterator(
            schema_fields(self._query.columns),
            rows if max_results is None else rows[:max_results],
            total_rows=len(rows),
            page_size=self._query.page_size,
            page_error=self._query.page_error,
        )


class FakeBigQueryClient:
    """Al posto di ``bigquery.Client``: dataset finti, chiamate registrate, errori programmabili.

    ``datasets`` mappa il nome del dataset agli oggetti per nome; ``errors`` mappa un dataset
    (``"d"``) o un oggetto (``"d.nome"``) all'eccezione da sollevare.
    """

    def __init__(
        self,
        project: str = PROJECT,
        *,
        reads: bool = False,
        dry_runs_only: bool = False,
        view_writes: bool = False,
    ) -> None:
        self.project = project
        self.reads = reads
        self.dry_runs_only = dry_runs_only or view_writes
        self.view_writes = view_writes
        self.writes: list[Write] = []
        # Nome della vista → eccezione della scrittura, e se la scrittura avviene lo stesso.
        self.write_errors: dict[str, tuple[BaseException, bool]] = {}
        # Nome della vista → esiti delle prove a secco da quando è stata scritta.
        self.dry_runs_after: dict[str, dict[str, FakeQuery]] = {}
        self._versions = 0
        self.dry_runs: dict[str, FakeQuery] = {}  # parte del testo SQL → esito
        self.query_result = FakeQuery()
        self.jobs: list[tuple[str, QueryJobConfig]] = []
        self.datasets: dict[str, dict[str, FakeObject]] = {}
        self.errors: dict[str, BaseException] = {}
        self.calls: list[Call] = []
        self.forbidden: list[str] = []
        self.built = 0  # quante volte la fixture ha "costruito" il client

    def add(self, dataset: str, name: str, obj: FakeObject | None = None) -> FakeObject:
        """Aggiunge (o sostituisce) un oggetto e lo restituisce."""
        obj = obj or FakeObject()
        self.datasets.setdefault(dataset, {})[name] = obj
        if self.view_writes and obj.etag is None:
            self._touch(obj)
        return obj

    def _touch(self, obj: FakeObject) -> None:
        self._versions += 1
        obj.etag = f"example-etag-{self._versions}"

    def edit(self, name: str, **values: Any) -> None:
        """Modifica a mano una vista del dataset personalizzato, come dalla console."""
        obj = self.datasets[CUSTOM_DATASET][name]
        for key, value in values.items():
            setattr(obj, key, value)
        self._touch(obj)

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
                TableListItem(obj.list_resource(dataset.project, dataset.dataset_id, name))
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

    def _read(self, name: str) -> Any:
        if name == "query":
            return self._query
        return self._list_rows

    def _query(
        self,
        sql: str,
        *,
        job_config: QueryJobConfig | None = None,
        retry: Any = None,
        timeout: Any = None,
    ) -> FakeJob:
        config = job_config or QueryJobConfig()
        dry_run = bool(config.dry_run)
        if self.dry_runs_only and not dry_run:
            self.forbidden.append("query")
            raise ForbiddenCall("only dry runs are allowed")
        self.calls.append(Call("dry_run" if dry_run else "query", sql, retry, timeout, config))
        query = self._programmed(sql)
        if dry_run:
            if query.dry_run_error is not None:
                raise query.dry_run_error
        else:
            self.jobs.append((sql, config))
            if query.job_error is not None:
                raise query.job_error
        return FakeJob(self, query, dry_run=dry_run)

    def _programmed(self, sql: str) -> FakeQuery:
        programmed = (value for text, value in self.dry_runs.items() if text in sql)
        return next(programmed, self.query_result)

    def _write(
        self, method: str, table: Table, fields: Sequence[str], retry: Any, timeout: Any
    ) -> Table:
        """Controlla, registra ed esegue una scrittura, con l'errore programmato se c'è."""
        name = table.table_id
        existing = self.datasets.get(CUSTOM_DATASET, {}).get(name)
        kinds = {obj.type for obj in (existing,) if obj is not None and method == "update_table"}
        if (
            table.dataset_id != CUSTOM_DATASET
            or not set(fields) <= {"view_query", "description", "labels"}
            or not kinds <= {"VIEW"}
            or (method == "create_table" and table.view_query is None)
        ):
            self.forbidden.append(method)
            raise ForbiddenCall(f"{method} on {table.reference} is not allowed")
        resource = (
            table.to_api_repr() if method == "create_table" else table._build_resource(fields)
        )
        self.calls.append(Call(method, f"{CUSTOM_DATASET}.{name}", retry, timeout))
        self.writes.append(Write(method, name, tuple(fields), resource, table.etag, retry, timeout))
        error, applied = self.write_errors.get(name, (None, True))
        if error is None and method == "create_table" and existing is not None:
            error, applied = api_exceptions.Conflict(f"Already Exists: {name}"), False
        if error is None and method == "update_table" and existing is None:
            error, applied = api_exceptions.NotFound(f"Not found: {name}"), False
        if error is None and existing is not None and table.etag not in {None, existing.etag}:
            error, applied = api_exceptions.PreconditionFailed("Precondition check failed"), False
        if applied:
            obj = existing or self.add(CUSTOM_DATASET, name)
            if "view" in resource:
                obj.view_query = resource["view"]["query"]
                obj.columns = self._programmed(obj.view_query or "").columns
            if "description" in resource:
                obj.description = resource["description"]
            obj.labels = {**obj.labels, **resource.get("labels", {})}
            self._touch(obj)
            self.dry_runs |= self.dry_runs_after.get(name, {})
        if error is not None:
            raise error
        return table

    def _create_table(
        self, table: Table, exists_ok: bool = False, retry: Any = "default", timeout: Any = None
    ) -> Table:
        if exists_ok:
            self.forbidden.append("create_table")
            raise ForbiddenCall("create_table must not accept an existing object")
        return self._write("create_table", table, (), retry, timeout)

    def _update_table(
        self, table: Table, fields: Sequence[str], *, retry: Any = "default", timeout: Any = None
    ) -> Table:
        return self._write("update_table", table, fields, retry, timeout)

    def _list_rows(
        self,
        table: Table,
        *,
        selected_fields: list[SchemaField] | None = None,
        max_results: int | None = None,
        retry: Any = None,
        timeout: Any = None,
    ) -> FakeRowIterator:
        target = f"{table.dataset_id}.{table.table_id}"
        names = None if selected_fields is None else [f.name for f in selected_fields]
        self.calls.append(
            Call(
                "list_rows", target, retry, timeout, selected_fields=names, max_results=max_results
            )
        )
        if f"{target}#rows" in self.errors:
            raise self.errors[f"{target}#rows"]
        obj = self.datasets[table.dataset_id][table.table_id]
        fields = list(selected_fields) if selected_fields is not None else list(table.schema)
        rows = obj.rows if max_results is None else obj.rows[:max_results]
        return FakeRowIterator(fields, rows, total_rows=len(obj.rows))

    def __getattr__(self, name: str) -> Any:
        if name in READ_METHODS and self.__dict__.get("reads"):
            return self._read(name)
        if name == "query" and self.__dict__.get("dry_runs_only"):
            return self._query
        if name in {"create_table", "update_table"} and self.__dict__.get("view_writes"):
            return self._create_table if name == "create_table" else self._update_table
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
