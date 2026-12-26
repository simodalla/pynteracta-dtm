# SPDX-License-Identifier: Apache-2.0
"""Esportazioni dichiarate: il piano e la scrittura dei file.

:func:`plan_exports` legge le dichiarazioni di ``exports/``, le controlla e dice che cosa
accadrebbe, con sole letture di metadati e prove a secco. Chi chiama decide se eseguirlo, con
:func:`run_exports`: un job di lettura e un file per esportazione, nella cartella dei file
esportati del profilo (``export_dir``).

Ogni esportazione legge l'oggetto pubblicato nel dataset personalizzato con il nome dell'origine,
con tutte le sue colonne e tutte le sue righe: se non corrisponde al repository dei contenuti il
piano lo dice con un avviso, e l'esportazione procede.

Esportazioni non valide od oltre il tetto sono esiti del piano, non errori, e un'esportazione che
fallisce è un esito del resoconto: le altre si scrivono lo stesso. Nessuna funzione chiede
conferme, scrive sullo standard output o legge lo standard input. I log riportano nomi delle
esportazioni, formati, conteggi, byte, identificativi dei job ed esiti: mai il testo SQL, i valori
delle righe, i percorsi dei file o i motivi di BigQuery.
"""

from __future__ import annotations

import errno
import os
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import date, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal

import structlog
from google.cloud.bigquery import QueryJobConfig

from pynteracta_dtm import _exports, _progress, _tables, _views, auth, export, reading
from pynteracta_dtm._bigquery import READ_RETRY, READ_TIMEOUT, bigquery_errors
from pynteracta_dtm._exports import ExportDeclaration, SourceKind
from pynteracta_dtm._files import atomic
from pynteracta_dtm.content import read_view_file
from pynteracta_dtm.exceptions import (
    AuthenticationError,
    BigQueryError,
    CostLimitError,
    ExportFormatError,
    ExportPlanError,
    ExportStoppedError,
)
from pynteracta_dtm.export import ExportFormat

if TYPE_CHECKING:
    from pynteracta_dtm.config import ResolvedProfile

__all__ = [
    "DeclaredExport",
    "ExportAction",
    "ExportFailure",
    "ExportOutcome",
    "ExportPlan",
    "ExportReport",
    "ExportStop",
    "plan_exports",
    "run_exports",
    "to_json",
]

_log = structlog.get_logger("pynteracta_dtm.exports")

type ExportAction = Literal["write", "invalid", "over_limit"]
"""Che cosa prevede il piano per un'esportazione."""

type ExportOutcome = Literal["written", "failed", "not_attempted"]
"""Come è andata un'esportazione."""

type ExportFailure = Literal["bigquery", "cost", "file", "format", "interrupted"]
"""Perché un'esportazione è fallita."""

type ExportStop = Literal["session", "interrupted"]
"""Perché l'esecuzione si è fermata prima della fine."""


@dataclass(frozen=True, slots=True)
class DeclaredExport:
    """Che cosa accadrà, o è accaduto, a un'esportazione.

    Attributes:
        name: il nome dell'esportazione.
        source: la vista o la tabella d'origine; ``None`` se la dichiarazione non si legge.
        source_kind: ``view`` o ``table``, secondo ciò che il repository dichiara con quel nome.
        format: ``csv``, ``json``, ``yaml`` o ``parquet``.
        file: il nome del file, dentro la cartella dei file esportati.
        day: con ``dated``, il giorno nel nome del file.
        action: ``write``, ``invalid`` (la dichiarazione non passa il controllo) o ``over_limit``
            (la stima supera il tetto ai byte).
        outcome: come è andata; ``None`` in un piano, perché nulla è stato scritto.
        reason: perché non è valida, è oltre il tetto, è fallita o non è stata tentata.
        failure: di un'esportazione fallita, che cosa non è andato: ``bigquery`` (errore di
            BigQuery o della rete), ``cost`` (job fermato per il tetto ai byte), ``file`` (il file
            non si scrive), ``format`` (un valore non entra nel formato) o ``interrupted``.
        estimated_bytes: i byte che la lettura elaborerebbe, dalla prova a secco.
        limit: il tetto ai byte dell'esportazione, il minore tra profilo e dichiarazione.
        rows: le righe scritte nel file.
        bytes_billed: i byte fatturati dal job.
        job_id: l'identificativo del job di lettura.
        warnings: che cosa conviene sapere: origine non allineata al repository, stima oltre il
            tetto, tetto della dichiarazione ignorato.
    """

    name: str
    source: str | None
    source_kind: SourceKind | None
    format: ExportFormat | None
    file: str | None
    day: date | None
    action: ExportAction
    outcome: ExportOutcome | None = None
    reason: str | None = None
    failure: ExportFailure | None = None
    estimated_bytes: int | None = None
    limit: int | None = None
    rows: int | None = None
    bytes_billed: int | None = None
    job_id: str | None = None
    warnings: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class _Content:
    """Ciò che serve per scrivere un file, letto per fare il piano."""

    declaration: ExportDeclaration
    source_raw_name: str


@dataclass(frozen=True, slots=True)
class ExportPlan:
    """Che cosa accadrebbe eseguendo le esportazioni dichiarate, deciso prima di ogni job.

    Attributes:
        project: il progetto del profilo.
        dataset: il dataset personalizzato.
        directory: la cartella in cui si scrivono i file.
        exports: le esportazioni considerate, in ordine di nome.
    """

    project: str
    dataset: str
    directory: Path
    exports: tuple[DeclaredExport, ...]
    _contents: Mapping[str, _Content] = field(default_factory=dict, repr=False, compare=False)

    @property
    def executable(self) -> bool:
        """Se nessuna esportazione è non valida od oltre il tetto."""
        return all(item.action == "write" for item in self.exports)

    @property
    def empty(self) -> bool:
        """Se non c'è nessuna esportazione dichiarata."""
        return not self.exports


@dataclass(frozen=True, slots=True)
class ExportReport:
    """Che cosa è accaduto eseguendo un piano, esportazione per esportazione.

    Attributes:
        directory: la cartella in cui si sono scritti i file.
        exports: le esportazioni del piano, in ordine di nome, ciascuna con il suo esito.
        stopped: perché ci si è fermati prima della fine: ``session`` (sessione Google assente o
            rifiutata) o ``interrupted``; ``None`` se ogni esportazione è stata tentata.
    """

    directory: Path
    exports: tuple[DeclaredExport, ...]
    stopped: ExportStop | None = None


# --- Piano -----------------------------------------------------------------------------------


_VIEW_HINT = "compare it with 'views diff' and publish it with 'views deploy'"


def _source_warning(
    client: Any, target: _exports.ExportTarget, local: _exports.Local, objects: _views.Objects
) -> str | None:
    """Che cosa, dell'origine pubblicata, non corrisponde al repository; con sole letture."""
    declaration = local.declaration
    found = None if declaration is None else objects.get(declaration.source)
    if declaration is None or found is None:
        return None
    source = declaration.source
    expected = _views.VIEW if local.kind == "view" else "TABLE"
    if found.kind != expected:
        return (
            f"the source '{source}' is published as an object of type {found.kind}, not as a "
            f"{local.kind} like in the repository"
        )
    if local.kind == "view":
        published = _views.read_published(client, target.views, source, objects)
        file = read_view_file(_views.view_paths(target.views)[source])
        state = _views.source_state(published, file)
        return None if state is None else f"the source view '{source}' {state}: {_VIEW_HINT}"
    table = _tables.read_table(client, target.tables, found.raw_name)
    if _tables.marker_parts((table.labels or {}).get(_views.MARKER_LABEL)) is None:
        return f"the source table '{source}' was not created by pynteracta-dtm"
    return None


def _base(local: _exports.Local, action: ExportAction, **values: Any) -> DeclaredExport:
    declaration = local.declaration
    return DeclaredExport(
        local.name,
        None if declaration is None else declaration.source,
        local.kind,
        None if declaration is None else declaration.format,
        local.file,
        local.day,
        action,
        **values,
    )


class _Planner:
    """Il piano di un'esportazione dopo l'altra, con il client e gli oggetti del dataset."""

    def __init__(self, client: Any, target: _exports.ExportTarget, objects: _views.Objects) -> None:
        self.client = client
        self.target = target
        self.objects = objects
        self.contents: dict[str, _Content] = {}

    def plan(self, local: _exports.Local, declaration: ExportDeclaration) -> DeclaredExport:
        tried, raw_name = _exports.try_read(self.client, self.target, declaration, self.objects)
        warnings = list(tried.warnings)
        if tried.reason is not None:
            return _base(
                local, "invalid", reason=tried.reason, limit=tried.limit, warnings=tuple(warnings)
            )
        if warning := _source_warning(self.client, self.target, local, self.objects):
            warnings.append(warning)
        common = {
            "estimated_bytes": tried.dry_run.estimated_bytes,
            "limit": tried.limit,
            "warnings": tuple(warnings),
        }
        if tried.dry_run.over_limit:
            reason = f"the estimate is over the limit of {tried.limit} bytes"
            return _base(local, "over_limit", reason=reason, **common)
        self.contents[local.name] = _Content(declaration, raw_name)
        return _base(local, "write", **common)


def plan_exports(
    resolved: ResolvedProfile, names: Sequence[str] = (), *, now: datetime | None = None
) -> ExportPlan:
    """Il piano delle esportazioni dichiarate, senza job e senza toccare il disco.

    Ogni dichiarazione passa dagli stessi controlli di
    :func:`pynteracta_dtm.exports.check_exports`. Poi il piano guarda l'origine pubblicata: una
    vista diversa dal suo file, senza il contrassegno dello strumento o modificata a mano, una
    tabella che lo strumento non ha creato, o un oggetto di un altro tipo danno un avviso, e
    l'esportazione resta da scrivere. La cartella dei file esportati non viene creata.

    Args:
        resolved: il profilo risolto; servono ``project``, ``custom_dataset``, ``content_dir`` ed
            ``export_dir``.
        names: le esportazioni da considerare; nessun nome le considera tutte.
        now: l'istante da cui si calcola il giorno nel nome dei file; di norma adesso.

    Returns:
        Il piano, con una voce per esportazione in ordine di nome.

    Raises:
        ConfigurationError: campo mancante, cartella del repository assente, o libreria
            facoltativa del formato di una dichiarazione non installata; prima di ogni richiesta
            di rete.
        UnknownExportError: un nome non ha una dichiarazione, prima di ogni richiesta di rete.
        AuthenticationError: sessione Google assente o rifiutata.
        BigQueryError: errore di BigQuery o della rete diverso dal rifiuto della prova a secco.
    """
    directory: Path = resolved.require("export_dir")
    target = _exports.export_target(resolved)
    found = _exports.local_checks(target, names, now or _exports.now())
    planned = {
        local.name: _base(local, "invalid", reason=local.reason)
        for local in found
        if local.reason is not None
    }
    to_plan = [
        (local, local.declaration)
        for local in found
        if local.reason is None and local.declaration is not None
    ]
    contents: dict[str, _Content] = {}
    if to_plan:
        client = auth.bigquery_client(resolved)
        try:
            planner = _Planner(client, target, _views.list_objects(client, target.views))
            for position, (local, declaration) in enumerate(to_plan, 1):
                _progress.report("Checking exports", local.name, position, len(to_plan))
                planned[local.name] = planner.plan(local, declaration)
            contents = planner.contents
        finally:
            client.close()
    exports = tuple(planned[name] for name in sorted(planned))
    _exports.log_outcomes("exports.planned", target, exports, "action")
    return ExportPlan(target.project, target.dataset, directory, exports, _contents=contents)


# --- Esecuzione ------------------------------------------------------------------------------


def _prepare(directory: Path) -> None:
    """Crea la cartella dei file esportati, se manca, e controlla che ci si possa scrivere."""
    directory.mkdir(parents=True, exist_ok=True)
    if not os.access(directory, os.W_OK | os.X_OK):
        raise PermissionError(errno.EACCES, "the export directory is not writable", str(directory))


@dataclass(slots=True)
class _Step:
    """A che punto è un'esportazione: il job, da quando è partito."""

    job: Any = None


_STOPPED: dict[ExportStop, str] = {
    "session": "the Google session is not valid any more",
    "interrupted": "interrupted",
}


def _log_export(done: DeclaredExport) -> None:
    _log.info(
        "exports.export",
        export=done.name,
        format=done.format,
        outcome=done.outcome,
        job_id=done.job_id,
        rows=done.rows,
        bytes_billed=done.bytes_billed,
    )


class _Runner:
    """La scrittura di un'esportazione dopo l'altra, con il client del giro."""

    def __init__(self, client: Any, target: _exports.ExportTarget, plan: ExportPlan) -> None:
        self.client = client
        self.target = target
        self.plan = plan
        self.stopped: ExportStop | None = None

    def run(self) -> tuple[DeclaredExport, ...]:
        """Scrive le esportazioni in ordine di nome; dopo uno stop le restanti non si tentano."""
        done = []
        for position, item in enumerate(self.plan.exports, 1):
            if self.stopped is None:
                _progress.report("Exporting", item.name, position, len(self.plan.exports))
                done.append(self._export(item))
            else:
                done.append(replace(item, outcome="not_attempted"))
            _log_export(done[-1])
        return tuple(done)

    def _export(self, item: DeclaredExport) -> DeclaredExport:
        """Scrive un'esportazione; un fallimento è il suo esito, e non ferma le altre."""
        step = _Step()
        limit = item.limit if item.limit is not None else self.target.limit
        try:
            return self._write(item, limit, step)
        except AuthenticationError:
            self.stopped = "session"
            return replace(item, outcome="not_attempted", reason=_STOPPED["session"])
        except KeyboardInterrupt:
            self.stopped = "interrupted"
            failure: ExportFailure = "interrupted"
            reason = "interrupted while the file was being written"
        except (CostLimitError, BigQueryError, ExportFormatError, OSError) as exc:
            failure, reason = _why(exc, item, limit)
        return _failed(item, failure, reason, step)

    def _write(self, item: DeclaredExport, limit: int, step: _Step) -> DeclaredExport:
        """Legge l'origine pubblicata e ne scrive le righe nel file, che compare solo se completo.

        Il file temporaneo si crea prima del job: una cartella in cui non si scrive non costa byte.
        """
        content = self.plan._contents[item.name]
        declaration = content.declaration
        destination = self.plan.directory / _exports.file_name(declaration, item.day)
        if destination.exists() and not destination.is_file():
            return _failed(item, "file", f"cannot write '{item.file}' (not a file)", step)
        text = _views.read_text(self.target.views, content.source_raw_name)
        config = QueryJobConfig(maximum_bytes_billed=limit)
        with atomic(destination) as temporary:
            with bigquery_errors(self.target.place, limit=limit):
                step.job = self.client.query(
                    text, job_config=config, retry=READ_RETRY, timeout=READ_TIMEOUT
                )
                iterator = step.job.result(retry=READ_RETRY)
            pages = reading.QueryPages(None, step.job, iterator, limit)
            rows = export.write_pages(temporary, declaration.format, tuple(iterator.schema), pages)
        return replace(
            item,
            outcome="written",
            rows=rows,
            bytes_billed=step.job.total_bytes_billed,
            job_id=step.job.job_id,
        )


def _why(exc: Exception, item: DeclaredExport, limit: int) -> tuple[ExportFailure, str]:
    """Che cosa non è andato e il motivo da riportare, che non cita valori né percorsi."""
    if isinstance(exc, CostLimitError):
        return "cost", f"BigQuery stopped the job at the limit of {limit} bytes billed"
    if isinstance(exc, BigQueryError):
        return "bigquery", str(exc)
    if isinstance(exc, ExportFormatError):
        return "format", str(exc)
    # Del file che non si scrive si dicono il nome e il tipo dell'errore, non il percorso.
    return "file", f"cannot write '{item.file}' ({type(exc).__name__})"


def _failed(
    item: DeclaredExport, failure: ExportFailure, reason: str, step: _Step
) -> DeclaredExport:
    """L'esportazione fallita; se il job era partito restano il suo identificativo e i byte."""
    job = step.job
    return replace(
        item,
        outcome="failed",
        failure=failure,
        reason=reason,
        job_id=None if job is None else job.job_id,
        bytes_billed=None if job is None else job.total_bytes_billed,
    )


def _run(
    resolved: ResolvedProfile, target: _exports.ExportTarget, plan: ExportPlan
) -> ExportReport:
    """Il giro con un solo client; senza sessione nessuna esportazione è tentata."""
    try:
        client = auth.bigquery_client(resolved)
    except AuthenticationError:
        skipped = tuple(replace(item, outcome="not_attempted") for item in plan.exports)
        for item in skipped:
            _log_export(item)
        return ExportReport(plan.directory, skipped, "session")
    try:
        runner = _Runner(client, target, plan)
        return ExportReport(plan.directory, runner.run(), runner.stopped)
    finally:
        client.close()


def _log_done(target: _exports.ExportTarget, report: ExportReport) -> None:
    counts = Counter(str(item.outcome) for item in report.exports)
    _log.info(
        "exports.done",
        dataset=target.dataset,
        count=len(report.exports),
        stopped=report.stopped,
        **counts,
    )


def run_exports(resolved: ResolvedProfile, plan: ExportPlan) -> ExportReport:
    """Esegue un piano: un job di lettura e un file per esportazione, in ordine di nome.

    Un'esportazione che fallisce non ferma le altre: è un esito del resoconto, con il motivo. Ci
    si ferma solo se la sessione Google non vale più o con un'interruzione da tastiera, e le
    esportazioni restanti risultano non tentate.

    Ogni file si scrive accanto alla sua destinazione e la sostituisce solo quando è completo: chi
    legge la cartella non trova mai un file a metà, e se l'esportazione fallisce il file di prima
    resta com'era. Un file sostituito tiene i suoi permessi; uno nuovo ha quelli predefiniti. Gli
    altri file della cartella non si toccano, e nulla viene eliminato.

    Args:
        resolved: il profilo risolto, lo stesso con cui è stato fatto il piano.
        plan: il piano di :func:`plan_exports`.

    Returns:
        Il resoconto, con una voce per esportazione in ordine di nome.

    Raises:
        ExportPlanError: il piano ha esportazioni non valide od oltre il tetto, o è di un altro
            progetto, dataset o cartella dei file esportati; nessuna richiesta è partita.
        ConfigurationError: campo mancante o cartella del repository assente.
        OSError: la cartella dei file esportati non si crea o non è scrivibile; nessun job è
            partito.
        ExportStoppedError: le esportazioni si sono fermate prima della fine; porta il resoconto.
    """
    target = _exports.export_target(resolved)
    directory: Path = resolved.require("export_dir")
    if (plan.project, plan.dataset, plan.directory) != (target.project, target.dataset, directory):
        raise ExportPlanError(
            "the plan was made for another project, custom dataset or export directory: "
            "make a new one"
        )
    if not plan.executable:
        raise ExportPlanError("the plan has exports that are not valid or are over the limit")
    if plan.empty:
        return ExportReport(plan.directory, ())
    _prepare(plan.directory)
    report = _run(resolved, target, plan)
    _log_done(target, report)
    if report.stopped is not None:
        raise ExportStoppedError(f"the exports stopped: {_STOPPED[report.stopped]}", report)
    return report


# --- JSON ------------------------------------------------------------------------------------


def _export_json(item: DeclaredExport) -> dict[str, Any]:
    return {
        "name": item.name,
        "source": item.source,
        "source_kind": item.source_kind,
        "format": item.format,
        "file": item.file,
        "day": None if item.day is None else item.day.isoformat(),
        "estimated_bytes": item.estimated_bytes,
        "limit": item.limit,
        "action": item.action,
        "outcome": item.outcome,
        "reason": item.reason,
        "rows": item.rows,
        "bytes_billed": item.bytes_billed,
        "job_id": item.job_id,
        "warnings": list(item.warnings),
    }


def to_json(result: ExportPlan | ExportReport) -> dict[str, Any]:
    """Un piano o un resoconto come dizionario adatto a ``json.dumps``.

    Le esportazioni hanno le stesse chiavi in tutti e due; in un piano gli esiti sono ``None``.
    ``file`` è il nome del file dentro ``directory``; il giorno è in ISO 8601. Un resoconto ha in
    più ``stopped``.
    """
    data: dict[str, Any] = {
        "directory": str(result.directory),
        "exports": [_export_json(item) for item in result.exports],
    }
    if isinstance(result, ExportReport):
        data["stopped"] = result.stopped
    return data
