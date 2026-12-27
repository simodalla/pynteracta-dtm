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
personalizzato, e nient'altro: ogni scrittura finisce in ``writes`` e cambia l'``etag``. Come
BigQuery, ricalcola le colonne di una vista solo quando il testo SQL ricevuto è diverso, carattere
per carattere, da quello che ha (spec 13); ``keeps_columns`` nomina le viste che non le ricalcolano
mai e ``read_errors_after`` l'errore di ``get_table`` da quando una vista è stata scritta.

Con ``table_writes=True`` (spec 08) permette invece di creare tabelle del dataset personalizzato,
di aggiornarne descrizione, etichette e partizione, e di lanciare job di copia verso una tabella che
esiste, o verso una sua partizione, con ``WRITE_TRUNCATE`` e ``CREATE_NEVER``. Il contenuto copiato
viene dalle query programmate. Gli esiti dei job si programmano per tabella con ``job_plans`` e si
rileggono con ``get_job``, solo nella località del dataset personalizzato: ``CUSTOM_LOCATION``,
diversa da quella predefinita del client, come un dataset in una regione singola.
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from google.api_core import exceptions as api_exceptions
from google.cloud.bigquery import (
    Dataset,
    DatasetReference,
    QueryJobConfig,
    SchemaField,
    TableReference,
)
from google.cloud.bigquery.table import Row, Table, TableListItem

PROJECT = "example-project"
READ_DATASET = "example_read"
CUSTOM_DATASET = "example_custom"
# Località finta del dataset personalizzato; ``get_job`` senza località cerca nella predefinita.
CUSTOM_LOCATION = "example-location"
DEFAULT_LOCATION = "example-default-location"
COMMUNITY_ID = 1234
COMMUNITY_VIEW = f"DATAMART_COMM{COMMUNITY_ID}_POST_M"
CREATED = datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC)

METADATA_METHODS = frozenset({"list_tables", "get_table", "get_dataset", "close"})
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
    time_partitioning: dict[str, Any] | None = None
    partitions: dict[str, list[dict[str, Any]]] = field(default_factory=dict)

    @property
    def num_rows(self) -> int:
        return len(self.rows) + sum(len(rows) for rows in self.partitions.values())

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
        if self.time_partitioning is not None:
            data["timePartitioning"] = dict(self.time_partitioning)
        if self.type == "TABLE":
            data["numRows"] = str(self.num_rows)
        return data

    def list_resource(self, project: str, dataset: str, name: str) -> dict[str, Any]:
        """Come BigQuery nell'elenco: senza SQL, dialetto e descrizione."""
        data = self.resource(project, dataset, name)
        hidden = {"view", "description", "schema", "etag", "numRows"}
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
    job_id: str | None = None
    job_retry: Any = None
    location: str | None = None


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


@dataclass
class JobPlan:
    """L'esito programmato del job di copia verso una tabella (spec 08).

    ``submit_error`` è sollevato all'invio, ``wait_error`` nell'attesa del risultato; con
    ``applied`` i dati si scrivono lo stesso. ``failure`` fa finire il job con quell'errore, senza
    scrivere. ``state`` è lo stato che ``get_job`` rilegge; ``read_error`` è sollevato da
    ``get_job``.
    """

    submit_error: BaseException | None = None
    wait_error: BaseException | None = None
    applied: bool = False
    failure: api_exceptions.GoogleAPICallError | None = None
    state: str | None = None
    read_error: BaseException | None = None


class FakeTableJob:
    """Al posto del ``QueryJob`` di una copia: id, stato, errore, byte e righe."""

    def __init__(  # noqa: PLR0913
        self,
        client: FakeBigQueryClient,
        job_id: str,
        *,
        rows: int,
        bytes_billed: int,
        failure: api_exceptions.GoogleAPICallError | None,
        wait_error: BaseException | None,
    ) -> None:
        self._client = client
        self.job_id = job_id
        self.location = CUSTOM_LOCATION
        self._rows = rows
        self._failure = failure
        self._wait_error = wait_error
        self.state = "DONE"
        self.error_result: dict[str, Any] | None = None
        if failure is not None:
            errors = failure.errors or [{"reason": "invalid", "message": str(failure.message)}]
            self.error_result = dict(errors[0])
        self.total_bytes_billed = None if failure is not None else bytes_billed

    def done(self, *_: Any, **__: Any) -> bool:
        return self.state == "DONE"

    def result(
        self,
        *,
        max_results: int | None = None,
        retry: Any = "default",
        timeout: Any = None,
        job_retry: Any = "default",
    ) -> FakeRowIterator:
        self._client.calls.append(
            Call(
                "result",
                self.job_id,
                retry,
                timeout,
                max_results=max_results,
                job_id=self.job_id,
                job_retry=job_retry,
            )
        )
        if self._wait_error is not None:
            raise self._wait_error
        if self._failure is not None:
            raise self._failure
        return FakeRowIterator([], [], total_rows=self._rows)


@dataclass
class FakeJobState:
    """Ciò che ``get_job`` rilegge di un job."""

    job_id: str
    state: str
    error_result: dict[str, Any] | None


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
        table_writes: bool = False,
    ) -> None:
        self.project = project
        self.reads = reads
        self.dry_runs_only = dry_runs_only or view_writes or table_writes
        self.view_writes = view_writes
        self.table_writes = table_writes
        # Nome della tabella → esito programmato del job di copia.
        self.job_plans: dict[str, JobPlan] = {}
        self.table_jobs: dict[str, FakeTableJob] = {}
        self.job_tables: dict[str, str] = {}
        self.writes: list[Write] = []
        # Nome della vista → eccezione della scrittura, e se la scrittura avviene lo stesso.
        self.write_errors: dict[str, tuple[BaseException, bool]] = {}
        # Nome della vista → esiti delle prove a secco da quando è stata scritta.
        self.dry_runs_after: dict[str, dict[str, FakeQuery]] = {}
        # Viste le cui colonne non si ricalcolano nemmeno con un testo SQL diverso.
        self.keeps_columns: set[str] = set()
        # Nome della vista → eccezione di ``get_table`` da quando è stata scritta.
        self.read_errors_after: dict[str, BaseException] = {}
        self._versions = 0
        self.dry_runs: dict[str, FakeQuery] = {}  # parte del testo SQL → esito
        self.query_result = FakeQuery()
        self.jobs: list[tuple[str, QueryJobConfig]] = []
        self.datasets: dict[str, dict[str, FakeObject]] = {}
        # Nome del dataset → scadenza predefinita delle partizioni, in millisecondi.
        self.partition_defaults: dict[str, int] = {}
        self.errors: dict[str, BaseException] = {}
        self.calls: list[Call] = []
        self.forbidden: list[str] = []
        self.built = 0  # quante volte la fixture ha "costruito" il client

    def add(self, dataset: str, name: str, obj: FakeObject | None = None) -> FakeObject:
        """Aggiunge (o sostituisce) un oggetto e lo restituisce."""
        obj = obj or FakeObject()
        self.datasets.setdefault(dataset, {})[name] = obj
        if (self.view_writes or self.table_writes) and obj.etag is None:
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
        resource = obj.resource(table.project, table.dataset_id, table.table_id)
        resource["location"] = CUSTOM_LOCATION
        return Table.from_api_repr(resource)

    def get_dataset(
        self, dataset: DatasetReference, *, retry: Any = None, timeout: Any = None
    ) -> Dataset:
        self.calls.append(Call("get_dataset", dataset.dataset_id, retry, timeout))
        if dataset.dataset_id in self.errors:
            raise self.errors[dataset.dataset_id]
        resource: dict[str, Any] = {
            "datasetReference": {"projectId": dataset.project, "datasetId": dataset.dataset_id}
        }
        if (default := self.partition_defaults.get(dataset.dataset_id)) is not None:
            resource["defaultPartitionExpirationMs"] = str(default)
        return Dataset.from_api_repr(resource)

    def close(self) -> None:
        self.calls.append(Call("close"))

    def _read(self, name: str) -> Any:
        if name == "query":
            return self._query
        return self._list_rows

    def _query(  # noqa: PLR0913
        self,
        sql: str,
        *,
        job_config: QueryJobConfig | None = None,
        retry: Any = None,
        timeout: Any = None,
        job_id: str | None = None,
        job_retry: Any = "default",
    ) -> Any:
        config = job_config or QueryJobConfig()
        dry_run = bool(config.dry_run)
        if self.table_writes and not dry_run:
            return self._table_job(
                sql, config, retry=retry, timeout=timeout, job_id=job_id, job_retry=job_retry
            )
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

    def _allowed(self, method: str, table: Table, fields: Sequence[str], kinds: set[str]) -> bool:
        if table.dataset_id != CUSTOM_DATASET:
            return False
        if self.table_writes:
            return (
                set(fields) <= {"description", "labels", "time_partitioning"}
                and kinds <= {"TABLE"}
                and table.view_query is None
            )
        return (
            set(fields) <= {"view_query", "description", "labels"}
            and kinds <= {"VIEW"}
            and not (method == "create_table" and table.view_query is None)
        )

    def _write(
        self, method: str, table: Table, fields: Sequence[str], retry: Any, timeout: Any
    ) -> Table:
        """Controlla, registra ed esegue una scrittura, con l'errore programmato se c'è."""
        name = table.table_id
        existing = self.datasets.get(CUSTOM_DATASET, {}).get(name)
        kinds = {obj.type for obj in (existing,) if obj is not None and method == "update_table"}
        if not self._allowed(method, table, fields, kinds):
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
            self._apply(method, name, existing, resource)
        if error is not None:
            raise error
        return table

    def _apply(
        self, method: str, name: str, existing: FakeObject | None, resource: dict[str, Any]
    ) -> None:
        """Esegue una scrittura ammessa sull'oggetto, che crea se manca."""
        obj = existing or self.add(
            CUSTOM_DATASET, name, FakeObject("TABLE") if self.table_writes else None
        )
        if "schema" in resource and method == "create_table":
            obj.columns = list(resource["schema"].get("fields", []))
        if "timePartitioning" in resource:
            partitioning = resource["timePartitioning"]
            obj.time_partitioning = partitioning and dict(partitioning)
            default = self.partition_defaults.get(CUSTOM_DATASET)
            if method == "create_table" and default and "expirationMs" not in partitioning:
                # Come BigQuery: la scadenza predefinita del dataset vale alla creazione.
                obj.time_partitioning["expirationMs"] = str(default)
        if "view" in resource:
            text = resource["view"]["query"]
            # Lo stesso identico testo non fa ricalcolare le colonne.
            computed = existing is None or (
                text != obj.view_query and name not in self.keeps_columns
            )
            obj.view_query = text
            if computed:
                obj.columns = self._programmed(text or "").columns
        if "description" in resource:
            obj.description = resource["description"]
        obj.labels = {**obj.labels, **(resource.get("labels") or {})}
        self._touch(obj)
        self.dry_runs |= self.dry_runs_after.get(name, {})
        if name in self.read_errors_after:
            self.errors[f"{CUSTOM_DATASET}.{name}"] = self.read_errors_after[name]

    def _table_job(  # noqa: PLR0913
        self,
        sql: str,
        config: QueryJobConfig,
        *,
        retry: Any,
        timeout: Any,
        job_id: str | None,
        job_retry: Any,
    ) -> FakeTableJob:
        """Un job di copia: solo verso una tabella del dataset personalizzato, mai crearla."""
        destination = config.destination
        name, _, partition = (destination.table_id if destination else "").partition("$")
        existing = self.datasets.get(CUSTOM_DATASET, {}).get(name)
        if (
            destination is None
            or destination.dataset_id != CUSTOM_DATASET
            or config.write_disposition != "WRITE_TRUNCATE"
            or config.create_disposition != "CREATE_NEVER"
            or not config.maximum_bytes_billed
            or (existing is not None and existing.type != "TABLE")
        ):
            self.forbidden.append("query")
            raise ForbiddenCall(f"a query job towards {destination} is not allowed")
        job_id = job_id or f"example-job-{len(self.jobs)}"
        self.calls.append(
            Call("query", sql, retry, timeout, config, job_id=job_id, job_retry=job_retry)
        )
        self.jobs.append((sql, config))
        plan = self.job_plans.get(name, JobPlan())
        query = self._programmed(sql)
        failure = plan.failure
        if failure is None and existing is None:
            failure = api_exceptions.NotFound(
                f"Not found: Table {name}", errors=[{"reason": "notFound", "message": "x"}]
            )
        if failure is None and query.bytes_billed > int(config.maximum_bytes_billed):
            failure = api_exceptions.BadRequest(
                "Query exceeded limit for bytes billed",
                errors=[{"reason": "bytesBilledLimitExceeded", "message": "limit"}],
            )
        if failure is None and existing is not None:
            failure = self._schema_failure(existing, query, config, partition)
        error = plan.submit_error or plan.wait_error
        if failure is None and existing is not None and (error is None or plan.applied):
            self._copy(existing, query, partition)
        job = FakeTableJob(
            self,
            job_id,
            rows=len(query.rows),
            bytes_billed=query.bytes_billed,
            failure=failure,
            wait_error=plan.wait_error,
        )
        if plan.wait_error is not None and not plan.applied:
            job.state = "RUNNING"
        if plan.submit_error is None or plan.applied:
            self.table_jobs[job_id] = job
            self.job_tables[job_id] = name
        if plan.submit_error is not None:
            self.job_tables[job_id] = name
            raise plan.submit_error
        return job

    @staticmethod
    def _new_columns(obj: FakeObject, query: FakeQuery, partition: str) -> list[dict[str, Any]]:
        if not partition:
            return list(query.columns)
        day = (obj.time_partitioning or {}).get("field", "snapshot_date")
        return [column(day, "DATE"), *query.columns]

    def _schema_failure(
        self, obj: FakeObject, query: FakeQuery, config: QueryJobConfig, partition: str
    ) -> api_exceptions.GoogleAPICallError | None:
        """Lo schema di una partizione contiene quello della tabella; aggiunte solo se ammesse."""
        if not partition:
            return None
        new = {c["name"].lower() for c in self._new_columns(obj, query, partition)}
        old = {c["name"].lower() for c in obj.columns}
        addition = "ALLOW_FIELD_ADDITION" in (config.schema_update_options or [])
        if not old <= new or (new - old and not addition):
            return api_exceptions.BadRequest(
                "Provided Schema does not match Table",
                errors=[{"reason": "invalid", "message": "schema"}],
            )
        return None

    def _copy(self, obj: FakeObject, query: FakeQuery, partition: str) -> None:
        new = self._new_columns(obj, query, partition)
        if partition:
            known = {c["name"].lower() for c in obj.columns}
            obj.columns = [*obj.columns, *(c for c in new if c["name"].lower() not in known)]
            obj.partitions[partition] = [dict(row) for row in query.rows]
        else:
            obj.columns = new
            obj.rows = [dict(row) for row in query.rows]
            obj.partitions = {}
        self._touch(obj)

    def _get_job(
        self,
        job_id: str,
        *,
        location: str | None = None,
        retry: Any = "default",
        timeout: Any = None,
    ) -> Any:
        """Il job, cercato come BigQuery nella località data o, senza, in quella predefinita."""
        self.calls.append(Call("get_job", job_id, retry, timeout, job_id=job_id, location=location))
        job = self.table_jobs.get(job_id)
        plan = self.job_plans.get(self.job_tables.get(job_id, ""), JobPlan())
        if plan.read_error is not None:
            raise plan.read_error
        if job is None or job.location != (location or DEFAULT_LOCATION):
            raise api_exceptions.NotFound(f"Not found: Job {job_id}")
        return FakeJobState(job_id, plan.state or job.state, job.error_result)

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
        writes = self.__dict__.get("view_writes") or self.__dict__.get("table_writes")
        if name in {"create_table", "update_table"} and writes:
            return self._create_table if name == "create_table" else self._update_table
        if name == "get_job" and self.__dict__.get("table_writes"):
            return self._get_job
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
