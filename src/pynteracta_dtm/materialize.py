# SPDX-License-Identifier: Apache-2.0
"""Materializzazione delle tabelle dichiarate nel dataset personalizzato (spec 08).

:func:`plan_tables` confronta le dichiarazioni di ``tables/`` con ciò che c'è nel dataset
personalizzato e dice che cosa accadrebbe, con sole letture e prove a secco. Chi chiama decide se
eseguirlo.

Ogni tabella copia una vista del repository dei contenuti, pubblicata uguale al suo file. Lo
strumento scrive solo sulle tabelle che ha creato, riconosciute da un'etichetta propria, e non le
elimina mai.

Tabelle non valide e rifiuti sono esiti del piano, non errori. Nessuna funzione chiede conferme,
scrive sullo standard output o legge lo standard input. I log riportano nomi delle tabelle,
conteggi, byte, identificativi dei job ed esiti: mai il testo SQL, le descrizioni, i nomi delle
colonne, i valori delle righe o i motivi di BigQuery.
"""

from __future__ import annotations

import copy
import uuid
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime
from typing import TYPE_CHECKING, Any, Literal
from zoneinfo import ZoneInfo

import structlog
from google.cloud.bigquery import (
    CreateDisposition,
    QueryJobConfig,
    SchemaUpdateOption,
    Table,
    TableReference,
    TimePartitioning,
    TimePartitioningType,
    WriteDisposition,
)

from pynteracta_dtm import _progress, _tables, _views, auth
from pynteracta_dtm._bigquery import (
    MATERIALIZE_TIMEOUT,
    READ_RETRY,
    READ_TIMEOUT,
    WRITE_TIMEOUT,
    bigquery_errors,
    write_failure,
)
from pynteracta_dtm._tables import TableDeclaration, TableMode
from pynteracta_dtm._views import ColumnChanges
from pynteracta_dtm.content import read_view_file, same_text
from pynteracta_dtm.exceptions import (
    AuthenticationError,
    BigQueryError,
    MaterializePlanError,
    MaterializeStoppedError,
    UncertainMaterializeError,
)
from pynteracta_dtm.tables import selected

if TYPE_CHECKING:
    from pynteracta_dtm.config import ResolvedProfile

__all__ = [
    "ColumnChanges",
    "MaterializeAction",
    "MaterializeOutcome",
    "MaterializePlan",
    "MaterializeReport",
    "MaterializeStop",
    "TableMaterialize",
    "materialize_tables",
    "plan_tables",
    "to_json",
]

type MaterializeAction = Literal["create", "update", "invalid", "refused", "over_limit"]
"""Che cosa prevede il piano per una tabella."""

type MaterializeOutcome = Literal[
    "created",
    "updated",
    "invalid",
    "refused",
    "over_limit",
    "failed",
    "uncertain",
    "not_attempted",
]
"""Come è andata la materializzazione di una tabella."""

type JobFound = Literal["succeeded", "failed", "running", "unknown"]
"""Che cosa dà la rilettura di un job dopo una scrittura dall'esito incerto."""

_WRITES = frozenset({"create", "update"})

_log = structlog.get_logger("pynteracta_dtm.materialize")


@dataclass(frozen=True, slots=True)
class TableMaterialize:
    """Che cosa accadrà, o è accaduto, a una tabella.

    Attributes:
        name: il nome della tabella.
        source: la vista d'origine.
        mode: ``replace`` o ``history``.
        action: ``create``, ``update``, ``invalid`` (la dichiarazione non passa il controllo),
            ``refused`` (la scrittura toccherebbe qualcosa da proteggere) o ``over_limit`` (la
            stima supera il tetto ai byte).
        outcome: come è andata; ``None`` in un piano, perché nulla è stato scritto.
        reason: perché non è valida, è rifiutata, è oltre il tetto o non è stata scritta.
        day: nello storico, il giorno che si scrive.
        estimated_bytes: i byte che la copia leggerebbe, dalla prova a secco.
        limit: il tetto ai byte della tabella, il minore tra profilo e dichiarazione.
        columns: le colonne che cambiano rispetto alla tabella esistente.
        changes: che cosa cambia della dichiarazione rispetto alla tabella esistente, fra
            ``source``, ``timezone``, ``description`` e ``retention_days``.
        found: dopo una scrittura dall'esito incerto, che cosa dà la rilettura del job.
        rows: le righe scritte.
        bytes_billed: i byte fatturati dal job.
        job_id: l'identificativo del job di copia.
        warnings: che cosa conviene sapere prima di scrivere.
    """

    name: str
    source: str | None
    mode: TableMode | None
    action: MaterializeAction
    outcome: MaterializeOutcome | None = None
    reason: str | None = None
    day: date | None = None
    estimated_bytes: int | None = None
    limit: int | None = None
    columns: ColumnChanges | None = None
    changes: tuple[str, ...] = ()
    found: JobFound | None = None
    rows: int | None = None
    bytes_billed: int | None = None
    job_id: str | None = None
    warnings: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class _Content:
    """Ciò che serve per scrivere una tabella, letto per fare il piano."""

    declaration: TableDeclaration
    schema: tuple[Any, ...]
    source_raw_name: str
    source_marker: str | None
    table: Any = None
    default_expiration: int | None = None


@dataclass(frozen=True, slots=True)
class MaterializePlan:
    """Che cosa accadrebbe materializzando le tabelle dichiarate, deciso prima di ogni scrittura.

    Attributes:
        project: il progetto del profilo.
        dataset: il dataset personalizzato.
        tables: le tabelle considerate, in ordine di nome.
        warnings: gli avvisi che non riguardano una sola tabella.
    """

    project: str
    dataset: str
    tables: tuple[TableMaterialize, ...]
    warnings: tuple[str, ...] = ()
    _contents: Mapping[str, _Content] = field(default_factory=dict, repr=False, compare=False)

    @property
    def executable(self) -> bool:
        """Se nessuna tabella è non valida, rifiutata od oltre il tetto."""
        return all(table.action in _WRITES for table in self.tables)

    @property
    def empty(self) -> bool:
        """Se non c'è nessuna tabella dichiarata."""
        return not self.tables


def _now() -> datetime:
    """L'istante del piano; i test lo sostituiscono."""
    return datetime.now(UTC)


# --- Piano -----------------------------------------------------------------------------------


_SOURCE_HINT = "compare it with 'views diff' and publish it with 'views deploy'"


def _source_problem(
    client: Any, target: _tables.TableTarget, source: str, objects: _views.Objects
) -> tuple[str | None, str | None]:
    """Perché la vista d'origine non si copia e, se si copia, il suo contrassegno."""
    found = objects.get(source)
    if found is None or found.kind != _views.VIEW:
        problem: str | None = "is not published"
        published = None
    else:
        published = _views.read_published(client, target.views, source, objects)
        file = read_view_file(_views.view_paths(target.views)[source])
        problem = _views.source_state(published, file)
    if problem is not None or published is None:
        return f"the source view '{source}' {problem}: {_SOURCE_HINT}", None
    return None, published.marker


def _table_problem(found: _views.Object | None, table: Any) -> str | None:
    """Perché la tabella con il nome dichiarato non si scrive; ``None`` se è libera o gestita."""
    if found is None:
        return None
    if found.kind != "TABLE":
        return (
            f"conflict: an object of type {found.kind} has this name, and pynteracta-dtm "
            "writes only the tables it created"
        )
    marker = (table.labels or {}).get(_views.MARKER_LABEL)
    if _tables.marker_parts(marker) is None:
        return (
            "conflict: a table that pynteracta-dtm did not create has this name, and it is "
            "never replaced"
        )
    return None


_DAY_MS = 24 * 60 * 60 * 1000


def _mode_problem(declaration: TableDeclaration, table: Any) -> str | None:
    """Perché una tabella gestita non va più bene per la dichiarazione: modo o colonna data."""
    parts = _tables.marker_parts((table.labels or {}).get(_views.MARKER_LABEL))
    if parts is not None and parts.mode != declaration.mode:
        return (
            f'the table was created with mode "{parts.mode}": a different mode needs a new '
            "table, and pynteracta-dtm never deletes one; change it by hand"
        )
    day = declaration.day_column
    if day is None:
        return None
    partitioned = getattr(table.time_partitioning, "field", None)
    if partitioned is None or partitioned.lower() != day.lower():
        return (
            f"the table is not partitioned on the date column '{day}': a different date column "
            "needs a new table, and pynteracta-dtm never deletes one; change it by hand"
        )
    return None


def _expiration(declaration: TableDeclaration, default: int | None) -> int | None:
    """La scadenza delle partizioni voluta: quella dichiarata o, senza, quella del dataset."""
    days = declaration.retention_days
    return days * _DAY_MS if days else default


def _changes(
    declaration: TableDeclaration, table: Any, default: int | None = None
) -> tuple[str, ...]:
    """Che cosa della dichiarazione cambia rispetto alla tabella gestita.

    ``default`` è la scadenza predefinita delle partizioni del dataset: BigQuery la applica a uno
    storico senza ``retention_days``, e allora non è un cambiamento.
    """
    parts = _tables.marker_parts((table.labels or {}).get(_views.MARKER_LABEL))
    wanted = _tables.marker_of(declaration)
    retention = getattr(table.time_partitioning, "expiration_ms", None)
    changed = {
        "source": parts is not None and parts.source != wanted.source,
        "timezone": parts is not None and parts.zone != wanted.zone,
        "description": not same_text(table.description, declaration.description),
        "retention_days": (
            declaration.mode == "history"
            and (retention or None) != (_expiration(declaration, default) or None)
        ),
    }
    return tuple(key for key, holds in changed.items() if holds)


def _columns(
    declaration: TableDeclaration, table: Any, schema: list[Any]
) -> tuple[ColumnChanges | None, str | None]:
    """Le colonne che cambiano rispetto alla tabella, e il rifiuto se lo storico non le regge."""
    changes = _views.column_changes(table.schema or (), schema)
    if changes is None:
        return None, None
    columns = ColumnChanges(*changes)
    text = _views.column_text(changes)
    if declaration.mode == "history" and (columns.removed or columns.retyped):
        return columns, (
            f"the columns of the source view do not fit the history ({text}): only new columns "
            "can be added to it; change the view or the table by hand"
        )
    return columns, None


class _Planner:
    """Il piano di una tabella dopo l'altra, con il client e gli oggetti del dataset."""

    def __init__(
        self, client: Any, target: _tables.TableTarget, objects: _views.Objects, now: datetime
    ) -> None:
        self.client = client
        self.target = target
        self.objects = objects
        self.now = now
        self.contents: dict[str, _Content] = {}
        self._defaults: list[int | None] = []

    def default_expiration(self) -> int | None:
        """La scadenza predefinita delle partizioni del dataset, letta una volta sola."""
        if not self._defaults:
            target = self.target
            with bigquery_errors(target.place):
                dataset = self.client.get_dataset(
                    target.views.reference, retry=READ_RETRY, timeout=READ_TIMEOUT
                )
            default = dataset.default_partition_expiration_ms
            self._defaults.append(int(default) if default else None)
        return self._defaults[0]

    def plan(self, declaration: TableDeclaration) -> TableMaterialize:
        base = TableMaterialize(declaration.name, declaration.source, declaration.mode, "create")
        tried = _tables.try_copy(self.client, self.target, declaration, self.objects)
        warnings = list(tried.warnings)
        dry = tried.dry_run
        refusal, source_marker = _source_problem(
            self.client, self.target, declaration.source, self.objects
        )
        found = self.objects.get(declaration.name)
        table = None
        if found is not None and found.kind == "TABLE":
            table = _tables.read_table(self.client, self.target, found.raw_name)
        refusal = refusal or _table_problem(found, table)
        schema = _tables.copy_schema(declaration, dry.schema)
        columns, changes, default = None, (), None
        if table is not None and refusal is None:
            refusal = _mode_problem(declaration, table)
            if refusal is None and declaration.mode == "history":
                default = self.default_expiration()
            changes = _changes(declaration, table, default)
            if refusal is None and tried.reason is None:
                columns, refusal = _columns(declaration, table, schema)
        if columns is not None and refusal is None:
            text = _views.column_text((columns.removed, columns.added, columns.retyped))
            warnings.append(f"the columns change from the existing table: {text}")
        zone = declaration.zone
        common = {
            "estimated_bytes": dry.estimated_bytes,
            "limit": tried.limit,
            "columns": columns,
            "changes": changes,
            "day": None if zone is None else self.now.astimezone(ZoneInfo(zone)).date(),
        }
        if tried.reason is not None:
            if refusal:
                warnings.append(refusal)
            return _with(base, "invalid", tried.reason, warnings, **common)
        if refusal:
            return _with(base, "refused", refusal, warnings, **common)
        if dry.over_limit:
            return _with(
                base,
                "over_limit",
                f"the estimate is over the limit of {tried.limit} bytes",
                warnings,
                **common,
            )
        action = "create" if table is None else "update"
        self.contents[declaration.name] = _Content(
            declaration,
            tuple(schema),
            _tables.source_raw_name(self.objects, declaration.source),
            source_marker,
            table,
            default,
        )
        return _with(base, action, None, warnings, **common)


def _with(
    base: TableMaterialize,
    action: MaterializeAction,
    reason: str | None,
    warnings: list[str],
    **values: Any,
) -> TableMaterialize:
    return TableMaterialize(
        base.name,
        base.source,
        base.mode,
        action,
        reason=reason,
        warnings=tuple(warnings),
        **values,
    )


def _log_tables(event: str, dataset: str, tables: Sequence[TableMaterialize], key: str) -> None:
    counts = Counter(str(getattr(table, key)) for table in tables)
    _log.info(event, dataset=dataset, count=len(tables), **counts)


def plan_tables(
    resolved: ResolvedProfile, names: Sequence[str] = (), *, now: datetime | None = None
) -> MaterializePlan:
    """Il piano della materializzazione delle tabelle dichiarate, senza scrivere nulla.

    Ogni dichiarazione passa dagli stessi controlli di :func:`pynteracta_dtm.tables.check_tables`.
    Poi il piano guarda la vista d'origine, che deve essere pubblicata uguale al suo file e con il
    contrassegno dello strumento, e la tabella con il nome dichiarato, che deve mancare o essere
    stata creata dallo strumento.

    Args:
        resolved: il profilo risolto; servono ``project``, ``custom_dataset`` e ``content_dir``.
        names: le tabelle da considerare; nessun nome le considera tutte.
        now: l'istante da cui si calcola il giorno dello storico; di norma adesso.

    Returns:
        Il piano, con una voce per tabella in ordine di nome.

    Raises:
        ConfigurationError: campo mancante o cartella del repository assente.
        UnknownTableError: un nome non ha una dichiarazione, prima di ogni richiesta di rete.
        AuthenticationError: sessione Google assente o rifiutata.
        BigQueryError: errore di BigQuery o della rete diverso dal rifiuto della prova a secco.
    """
    target = _tables.table_target(resolved)
    declarations, unreadable = _tables.load_declarations(selected(target, names))
    planned = {
        name: TableMaterialize(name, None, None, "invalid", reason=reason)
        for name, reason in unreadable.items()
    }
    to_plan: list[TableDeclaration] = []
    for name, declaration in declarations.items():
        if reason := _tables.local_problem(target, declaration):
            planned[name] = TableMaterialize(
                name, declaration.source, declaration.mode, "invalid", reason=reason
            )
        else:
            to_plan.append(declaration)
    contents: dict[str, _Content] = {}
    if to_plan:
        client = auth.bigquery_client(resolved)
        try:
            objects = _views.list_objects(client, target.views)
            planner = _Planner(client, target, objects, now or _now())
            for position, declaration in enumerate(to_plan, 1):
                _progress.report("Checking tables", declaration.name, position, len(to_plan))
                planned[declaration.name] = planner.plan(declaration)
            contents = planner.contents
        finally:
            client.close()
    tables = tuple(planned[name] for name in sorted(planned))
    _log_tables("tables.planned", target.dataset, tables, "action")
    return MaterializePlan(target.project, target.dataset, tables, _contents=contents)


# --- Scrittura -------------------------------------------------------------------------------


type MaterializeStop = Literal["refused", "failed", "cost", "uncertain", "session", "interrupted"]
"""Perché la materializzazione si è fermata."""

_DONE: dict[str, MaterializeOutcome] = {"create": "created", "update": "updated"}

_JOB_PREFIX = "pynteracta_dtm_materialize_"


@dataclass(frozen=True, slots=True)
class MaterializeReport:
    """Che cosa è stato scritto.

    Attributes:
        tables: le tabelle del piano, nello stesso ordine, ognuna con il suo esito.
        stopped: perché la materializzazione si è fermata prima della fine; ``None`` se è
            completa.
        warnings: gli avvisi del piano.
    """

    tables: tuple[TableMaterialize, ...]
    stopped: MaterializeStop | None = None
    warnings: tuple[str, ...] = ()


def _marked(labels: Mapping[str, str] | None, declaration: TableDeclaration) -> dict[str, str]:
    """Le etichette lette con il contrassegno della dichiarazione; quelle di altri restano."""
    return {**(labels or {}), _views.MARKER_LABEL: _tables.table_marker(declaration)}


def _partitioning(
    declaration: TableDeclaration, *, updating: bool = False, default: int | None = None
) -> TimePartitioning | None:
    """La partizione per giorno dello storico, con la scadenza dichiarata.

    In un aggiornamento la scadenza tolta torna quella predefinita del dataset, ``default``, o si
    invia nulla: senza la chiave BigQuery terrebbe quella di prima.
    """
    column = declaration.day_column
    if column is None:
        return None
    partitioning = TimePartitioning(type_=TimePartitioningType.DAY, field=column)
    if declaration.retention_days or updating:
        partitioning.expiration_ms = _expiration(declaration, default)
    return partitioning


def _create(client: Any, target: _tables.TableTarget, content: _Content) -> None:
    """Crea la tabella vuota di una dichiarazione; se l'oggetto esiste BigQuery rifiuta."""
    declaration = content.declaration
    table = Table(
        TableReference(target.views.reference, declaration.name), schema=list(content.schema)
    )
    if declaration.description:
        table.description = declaration.description
    table.labels = _marked(None, declaration)
    if (partitioning := _partitioning(declaration)) is not None:
        table.time_partitioning = partitioning
    client.create_table(table, exists_ok=False, retry=None, timeout=WRITE_TIMEOUT)


def _metadata_fields(content: _Content) -> list[str]:
    """I metadati da aggiornare su una tabella gestita, sempre con il contrassegno."""
    declaration = content.declaration
    table = content.table
    fields: list[str] = []
    if not same_text(table.description, declaration.description):
        fields.append("description")
    if "retention_days" in _changes(declaration, table, content.default_expiration):
        fields.append("time_partitioning")
    if (table.labels or {}).get(_views.MARKER_LABEL) != _tables.table_marker(declaration):
        fields.append("labels")
    return [*fields, "labels"] if fields and "labels" not in fields else fields


def _update(client: Any, content: _Content, fields: list[str]) -> None:
    """Aggiorna sul posto i metadati della tabella letta con il piano.

    La risorsa letta porta il suo ``etag``: se la tabella è cambiata nel frattempo BigQuery
    rifiuta.
    """
    table = Table.from_api_repr(copy.deepcopy(content.table.to_api_repr()))
    declaration = content.declaration
    table.description = declaration.description
    table.labels = _marked(table.labels, declaration)
    if "time_partitioning" in fields:
        table.time_partitioning = _partitioning(
            declaration, updating=True, default=content.default_expiration
        )
    client.update_table(table, fields, retry=None, timeout=WRITE_TIMEOUT)


def _start_copy(
    client: Any,
    target: _tables.TableTarget,
    content: _Content,
    view: TableMaterialize,
    job_id: str,
) -> Any:
    """Lancia il job di copia, una volta sola, verso la tabella o la partizione del giorno."""
    declaration = content.declaration
    destination = declaration.name
    if view.day is not None:
        destination = f"{destination}${view.day:%Y%m%d}"
    config = QueryJobConfig(
        destination=TableReference(target.views.reference, destination),
        write_disposition=WriteDisposition.WRITE_TRUNCATE,
        create_disposition=CreateDisposition.CREATE_NEVER,
        maximum_bytes_billed=view.limit,
        use_query_cache=False,
    )
    if view.day is not None:
        config.schema_update_options = [SchemaUpdateOption.ALLOW_FIELD_ADDITION]
    text = _tables.copy_text(target, declaration, content.source_raw_name, view.day)
    return client.query(
        text,
        job_config=config,
        job_id=job_id,
        retry=None,
        job_retry=None,
        timeout=WRITE_TIMEOUT,
    )


def _wait(job: Any) -> int | None:
    """Aspetta la fine del job, senza rilanciarlo; le righe scritte."""
    rows = job.result(max_results=0, retry=READ_RETRY, job_retry=None, timeout=MATERIALIZE_TIMEOUT)
    total = getattr(rows, "total_rows", None)
    return None if total is None else int(total)


_COST_REASON = "BigQuery stopped the copy because it was over the limit of bytes billed"


@dataclass(slots=True)
class _Step:
    """Fin dove è arrivata la scrittura: ``read``, ``create``, ``update`` o ``job``.

    ``location`` è la località del dataset personalizzato, presa dalla vista d'origine appena
    riletta: serve a ritrovare il job quando l'invio non ha dato risposta.
    """

    stage: str = "read"
    job_id: str | None = None
    job: Any = None
    location: str | None = None

    def job_location(self) -> str | None:
        """Dove cercare il job: la sua località, se l'invio l'ha data, o quella del dataset."""
        found = getattr(self.job, "location", None)
        return str(found) if found else self.location


def _over_limit(exc: BaseException) -> bool:
    errors = getattr(exc, "errors", None) or []
    return any(error.get("reason") == "bytesBilledLimitExceeded" for error in errors)


def _job_error(job: Any) -> tuple[str, bool] | None:
    """Se il job è finito con un errore, cioè i dati non sono cambiati: motivo e se è il tetto.

    Si guarda lo stato già letto, senza richieste.
    """
    if job is None or getattr(job, "state", None) != "DONE":
        return None
    error = getattr(job, "error_result", None)
    if not error:
        return None
    if error.get("reason") == "bytesBilledLimitExceeded":
        return _COST_REASON, True
    return f"the copy job failed: {error.get('message') or error.get('reason')}", False


def _read_job(client: Any, job_id: str, location: str | None) -> JobFound:
    """Che cosa dà la rilettura del job dopo un esito incerto; una sola volta.

    Il client non ha una località predefinita: senza quella del job, BigQuery non ritrova i job
    di un dataset in un'altra località.
    """
    try:
        job = client.get_job(job_id, location=location, retry=READ_RETRY, timeout=READ_TIMEOUT)
    except Exception:
        return "unknown"
    if job.state != "DONE":
        return "running"
    return "failed" if job.error_result else "succeeded"


class _Writer:
    """Una materializzazione in corso: gli esiti fino a qui e, se si è fermata, il motivo."""

    def __init__(self, client: Any, target: _tables.TableTarget, plan: MaterializePlan) -> None:
        self.client = client
        self.target = target
        self.plan = plan
        self.results: dict[str, TableMaterialize] = {}
        self.stopped: MaterializeStop | None = None

    def run(self) -> None:
        """Scrive le tabelle in ordine di nome e si ferma al primo problema."""
        for position, view in enumerate(self.plan.tables, 1):
            if self.stopped is None:
                _progress.report("Copying", view.name, position, len(self.plan.tables))
                self._write(view)

    def tables(self) -> tuple[TableMaterialize, ...]:
        """Le tabelle del piano con il loro esito; quelle senza esito non sono state tentate."""
        return tuple(
            self.results.get(view.name) or replace(view, outcome="not_attempted")
            for view in self.plan.tables
        )

    def _stop(
        self, why: MaterializeStop, view: TableMaterialize, outcome: MaterializeOutcome, reason: str
    ) -> None:
        self.stopped = why
        self.results[view.name] = replace(view, outcome=outcome, reason=reason)

    def _source_changed(self, content: _Content, step: _Step) -> str | None:
        """Perché la vista d'origine non è più quella del piano; ``None`` se lo è.

        Annota in ``step`` la località della vista, che è quella del dataset personalizzato.
        """
        source = content.declaration.source
        table = _tables.read_table(
            self.client, self.target, content.source_raw_name, missing_ok=True
        )
        if table is None:
            return f"the source view '{source}' was deleted after the plan"
        step.location = table.location
        found = _views.published_of(table)
        same = found.marker == content.source_marker and _views.marker_state(found) == "managed"
        return None if same else f"the source view '{source}' changed after the plan"

    def _table_changed(self, content: _Content) -> str | None:
        """Perché la tabella non è più quella del piano; ``None`` se lo è."""
        found = _tables.read_table(
            self.client, self.target, content.table.table_id, missing_ok=True
        )
        if found is None:
            return "the table was deleted after the plan"
        return None if found.etag == content.table.etag else "the table changed after the plan"

    def _write(self, view: TableMaterialize) -> None:
        """Scrive una tabella: metadati, poi il job di copia; registra l'esito."""
        content = self.plan._contents[view.name]
        step = _Step()
        try:
            self._send(view, content, step)
        except KeyboardInterrupt:
            if step.stage == "read":
                self._stop("interrupted", view, "not_attempted", "interrupted before writing")
            else:
                reason = "interrupted while the table was being written"
                self._uncertain(view, reason, step)
        except Exception as exc:
            self._failed(view, exc, step)
        self._log_write(view)

    def _send(self, view: TableMaterialize, content: _Content, step: _Step) -> None:
        """Le richieste di una tabella, in ordine; ``step`` dice fin dove sono arrivate."""
        if changed := self._source_changed(content, step):
            self._stop("refused", view, "refused", changed)
            return
        if content.table is None:
            step.stage = "create"
            _create(self.client, self.target, content)
        elif fields := _metadata_fields(content):
            step.stage = "update"
            _update(self.client, content, fields)
        elif changed := self._table_changed(content):
            self._stop("refused", view, "refused", changed)
            return
        step.stage = "job"
        step.job_id = f"{_JOB_PREFIX}{uuid.uuid4().hex}"
        step.job = _start_copy(self.client, self.target, content, view, step.job_id)
        rows = _wait(step.job)
        self.results[view.name] = replace(
            view,
            outcome=_DONE[view.action],
            rows=rows,
            bytes_billed=step.job.total_bytes_billed,
            job_id=step.job_id,
        )

    def _log_write(self, view: TableMaterialize) -> None:
        done = self.results[view.name]
        _log.info(
            "tables.write",
            dataset=self.target.dataset,
            table=view.name,
            action=view.action,
            day=None if view.day is None else view.day.isoformat(),
            outcome=done.outcome,
            job_id=done.job_id,
            rows=done.rows,
            bytes_billed=done.bytes_billed,
        )

    def _failed(self, view: TableMaterialize, exc: BaseException, step: _Step) -> None:
        """Ferma la materializzazione dopo un errore; una scrittura non si ritenta mai."""
        if step.stage == "read":
            if isinstance(exc, AuthenticationError):
                self._stop("session", view, "not_attempted", str(exc))
            elif isinstance(exc, BigQueryError):
                self._stop("failed", view, "not_attempted", str(exc))
            else:
                raise exc
            return
        if (ended := _job_error(step.job)) is not None:
            reason, cost = ended
            self._stop("cost" if cost else "failed", view, "failed", reason)
            self.results[view.name] = replace(self.results[view.name], job_id=step.job_id)
            return
        where = f"table '{view.name}' in {self.target.place}"
        failure = write_failure(exc, where, creating=step.stage == "create", kind="table")
        if failure.kind == "uncertain":
            self._uncertain(view, failure.reason, step)
        elif failure.kind == "session":
            self._stop("session", view, "not_attempted", failure.reason)
        elif failure.kind == "failed" and _over_limit(exc):
            self._stop("cost", view, "failed", _COST_REASON)
        else:
            self._stop(failure.kind, view, failure.kind, failure.reason)

    def _uncertain(self, view: TableMaterialize, reason: str, step: _Step) -> None:
        """Un esito incerto: si rilegge il job una volta, mai la scrittura."""
        found: JobFound = "unknown"
        if step.stage == "job" and step.job_id is not None:
            found = _read_job(self.client, step.job_id, step.job_location())
        else:
            reason = f"{reason}; it is not known whether the table was written"
        self.stopped = "uncertain"
        self.results[view.name] = replace(
            view, outcome="uncertain", reason=reason, found=found, job_id=step.job_id
        )

    def report(self) -> MaterializeReport:
        return MaterializeReport(self.tables(), self.stopped, self.plan.warnings)


_STOPPED: dict[MaterializeStop, str] = {
    "refused": "an object changed after the plan and was not written",
    "failed": "BigQuery refused to write a table",
    "cost": "BigQuery stopped a copy over the limit of bytes billed",
    "uncertain": "it is not known whether a table was written",
    "session": "the Google session is not valid any more",
    "interrupted": "interrupted",
}


def materialize_tables(resolved: ResolvedProfile, plan: MaterializePlan) -> MaterializeReport:
    """Esegue un piano nel dataset personalizzato, senza chiedere conferme.

    Scrive le tabelle in ordine di nome, con le dichiarazioni lette per fare il piano. Prima di
    ogni tabella controlla che la vista d'origine e la tabella siano quelle del piano. Ogni
    scrittura si invia una volta sola; al primo problema ci si ferma, senza tornare indietro.

    Args:
        resolved: il profilo risolto, lo stesso del piano.
        plan: il piano di :func:`plan_tables`.

    Returns:
        Il resoconto di una materializzazione completa.

    Raises:
        MaterializePlanError: il piano non si può eseguire, o è di un altro progetto o dataset;
            nessuna richiesta è partita.
        ConfigurationError: campo mancante o cartella del repository assente.
        AuthenticationError: sessione Google assente o rifiutata prima di cominciare.
        UncertainMaterializeError: non si sa se una scrittura è avvenuta; porta il resoconto.
        MaterializeStoppedError: la materializzazione si è fermata per un altro motivo; porta il
            resoconto.
    """
    target = _tables.table_target(resolved)
    if (plan.project, plan.dataset) != (target.project, target.dataset):
        raise MaterializePlanError("the plan was made for another custom dataset: make a new one")
    if not plan.executable:
        raise MaterializePlanError(
            "the plan has tables that are not valid, were refused or are over the limit"
        )
    if plan.empty:
        return MaterializeReport((), warnings=plan.warnings)
    client = auth.bigquery_client(resolved)
    try:
        writer = _Writer(client, target, plan)
        writer.run()
    finally:
        client.close()
    report = writer.report()
    _log_tables("tables.materialized", target.dataset, report.tables, "outcome")
    if report.stopped is not None:
        error = (
            UncertainMaterializeError if report.stopped == "uncertain" else MaterializeStoppedError
        )
        raise error(f"the materialization stopped: {_STOPPED[report.stopped]}", report)
    return report


# --- JSON ------------------------------------------------------------------------------------


def _table_json(table: TableMaterialize) -> dict[str, Any]:
    return {
        "name": table.name,
        "source": table.source,
        "mode": table.mode,
        "action": table.action,
        "day": None if table.day is None else table.day.isoformat(),
        "estimated_bytes": table.estimated_bytes,
        "limit": table.limit,
        "columns": _views.columns_json(table.columns),
        "changes": list(table.changes),
        "outcome": table.outcome,
        "found": table.found,
        "reason": table.reason,
        "rows": table.rows,
        "bytes_billed": table.bytes_billed,
        "job_id": table.job_id,
        "warnings": list(table.warnings),
    }


def to_json(result: MaterializePlan | MaterializeReport) -> dict[str, Any]:
    """Un piano o un resoconto come dizionario adatto a ``json.dumps``.

    Le tabelle hanno le stesse chiavi in tutti e due; in un piano gli esiti sono ``None``. Le date
    sono in ISO 8601.
    """
    data: dict[str, Any] = {"tables": [_table_json(table) for table in result.tables]}
    if isinstance(result, MaterializeReport):
        data["stopped"] = result.stopped
    return {**data, "warnings": list(result.warnings)}
