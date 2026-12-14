# SPDX-License-Identifier: Apache-2.0
"""Lettura del datamart: prova a secco, query di sola lettura e anteprima (spec 05).

Ogni query passa da quattro passi: controllo locale del testo, prova a secco di BigQuery (che deve
dire ``SELECT``), confronto della stima con il tetto ai byte del profilo, job con il tetto e con il
dataset di lettura come dataset predefinito. Nessun job ha una tabella di destinazione: la lettura
non scrive mai (RNF-004). Le chiamate sono letture e si ritentano da sole (RNF-005).

Gli errori arrivano come eccezioni di :mod:`pynteracta_dtm.exceptions`:

- :class:`~pynteracta_dtm.exceptions.ConfigurationError`: campo del profilo mancante;
- :class:`~pynteracta_dtm.exceptions.AuthenticationError`: sessione Google assente o rifiutata;
- :class:`~pynteracta_dtm.exceptions.QueryRejectedError`: il SQL non è una sola lettura;
- :class:`~pynteracta_dtm.exceptions.CostLimitError`: la query supera il tetto ai byte;
- :class:`~pynteracta_dtm.exceptions.BigQueryError`: errore di BigQuery o della rete.

Nessuna funzione scrive sullo standard output o legge lo standard input. I log riportano tipo di
istruzione, id dei job, byte e conteggi: mai il testo SQL né i valori delle righe (RNF-007).
"""

from __future__ import annotations

import dataclasses
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Literal

import structlog
from google.cloud.bigquery import DatasetReference, QueryJobConfig, SchemaField

from pynteracta_dtm import _sql, auth
from pynteracta_dtm._bigquery import READ_RETRY, READ_TIMEOUT, bigquery_errors
from pynteracta_dtm.catalog import Column, _column
from pynteracta_dtm.exceptions import CostLimitError, QueryRejectedError

if TYPE_CHECKING:
    from pynteracta_dtm.config import ResolvedProfile

__all__ = [
    "DryRun",
    "ReadResult",
    "dry_run",
    "run_query",
    "to_json",
]

_WHERE = "query"
_log = structlog.get_logger("pynteracta_dtm.reading")


@dataclass(frozen=True, slots=True)
class DryRun:
    """L'esito della prova a secco di una query.

    Attributes:
        statement_type: il tipo di istruzione secondo BigQuery (``SELECT``).
        estimated_bytes: i byte che la query elaborerebbe.
        limit: il tetto ai byte fatturabili del profilo.
        over_limit: se la stima supera il tetto.
    """

    statement_type: str
    estimated_bytes: int
    limit: int
    over_limit: bool


@dataclass(frozen=True, slots=True)
class ReadResult:
    """Le righe lette da una query o dall'anteprima di un oggetto.

    Attributes:
        columns: lo schema del risultato, con i sottocampi delle colonne annidate.
        rows: le righe, come mappe dal nome della colonna al valore Python di
            ``google-cloud-bigquery`` (``datetime``, ``date``, ``Decimal``, ``bytes``, ``dict``
            per le colonne ``STRUCT``, ``list`` per quelle ripetute).
        total_rows: le righe del risultato completo, o ``None`` se non si conosce.
        truncated: se ``rows`` ha meno righe di ``total_rows``.
        job_id: l'id del job BigQuery, o ``None`` per la lettura diretta di una tabella.
        bytes_processed: i byte elaborati dal job, o ``None``.
        bytes_billed: i byte fatturati dal job, o ``None``.
        source: ``query`` (job BigQuery) o ``table`` (lettura diretta, senza job).
        schema: lo schema originale di BigQuery, per l'esportazione.
    """

    columns: tuple[Column, ...]
    rows: tuple[dict[str, Any], ...]
    total_rows: int | None
    truncated: bool
    job_id: str | None
    bytes_processed: int | None
    bytes_billed: int | None
    source: Literal["query", "table"]
    schema: tuple[SchemaField, ...] = field(default=(), repr=False, compare=False)


def to_json(obj: DryRun) -> dict[str, Any]:
    """Un esito della prova a secco come dizionario adatto a ``json.dumps``."""
    return dataclasses.asdict(obj)


@dataclass(frozen=True, slots=True)
class _Target:
    project: str
    read_dataset: str
    limit: int

    def config(self, **options: Any) -> QueryJobConfig:
        return QueryJobConfig(
            default_dataset=DatasetReference(self.project, self.read_dataset), **options
        )


def _target(resolved: ResolvedProfile) -> _Target:
    """Progetto, dataset di lettura e tetto: controllati prima di ogni richiesta di rete."""
    project: str = resolved.require("project")
    read_dataset: str = resolved.require("read_dataset")
    return _Target(project, read_dataset, resolved.settings.max_bytes_billed)


def _dry_run(client: Any, sql: str, target: _Target, *, user_sql: bool) -> DryRun:
    config = target.config(dry_run=True, use_query_cache=False)
    with bigquery_errors(_WHERE, report_reason=user_sql):
        job = client.query(sql, job_config=config, retry=READ_RETRY, timeout=READ_TIMEOUT)
    statement_type = str(job.statement_type)
    if statement_type != "SELECT":
        raise QueryRejectedError(f"only reads are allowed, not {statement_type}")
    estimated = int(job.total_bytes_processed or 0)
    plan = DryRun(statement_type, estimated, target.limit, estimated > target.limit)
    _log.info(
        "reading.dry_run",
        statement_type=statement_type,
        estimated_bytes=estimated,
        limit=target.limit,
    )
    return plan


def _start(client: Any, sql: str, target: _Target, *, user_sql: bool) -> Any:
    """Prova a secco, confronto con il tetto e job: restituisce il job avviato."""
    plan = _dry_run(client, sql, target, user_sql=user_sql)
    if plan.over_limit:
        raise CostLimitError(plan.estimated_bytes, target.limit)
    config = target.config(maximum_bytes_billed=target.limit)
    with bigquery_errors(_WHERE, limit=target.limit):
        return client.query(sql, job_config=config, retry=READ_RETRY, timeout=READ_TIMEOUT)


def _materialize(rows: Iterable[Any]) -> tuple[dict[str, Any], ...]:
    return tuple(dict(row.items()) for row in rows)


def _result(
    job: Any, schema: Iterable[SchemaField], rows: tuple[dict[str, Any], ...], total: int | None
) -> ReadResult:
    fields = tuple(schema)
    return ReadResult(
        columns=tuple(_column(f) for f in fields),
        rows=rows,
        total_rows=total,
        truncated=total is not None and len(rows) < total,
        job_id=None if job is None else job.job_id,
        bytes_processed=None if job is None else job.total_bytes_processed,
        bytes_billed=None if job is None else job.total_bytes_billed,
        source="table" if job is None else "query",
        schema=fields,
    )


def _query(
    resolved: ResolvedProfile, sql: str, max_rows: int | None, *, user_sql: bool
) -> ReadResult:
    target = _target(resolved)
    if user_sql:
        _sql.check_read_only(sql)
    client = auth.bigquery_client(resolved)
    try:
        job = _start(client, sql, target, user_sql=user_sql)
        with bigquery_errors(_WHERE, limit=target.limit):
            iterator = job.result(max_results=max_rows, retry=READ_RETRY)
            rows = _materialize(iterator)
    finally:
        client.close()
    total = iterator.total_rows
    result = _result(job, iterator.schema, rows, None if total is None else int(total))
    _log.info(
        "reading.query_done",
        job_id=result.job_id,
        bytes_processed=result.bytes_processed,
        bytes_billed=result.bytes_billed,
        rows=len(rows),
        total_rows=result.total_rows,
    )
    return result


def dry_run(resolved: ResolvedProfile, sql: str) -> DryRun:
    """La prova a secco di una query: tipo di istruzione, byte stimati e tetto.

    Non esegue la query e non ha costi. La stima oltre il tetto non è un errore: lo dice
    ``over_limit``.

    Args:
        resolved: il profilo risolto; servono ``project`` e ``read_dataset``.
        sql: il testo della query; i nomi non qualificati sono del dataset di lettura.

    Raises:
        ConfigurationError: manca ``project`` o ``read_dataset``, prima di ogni richiesta.
        QueryRejectedError: il SQL non è una sola lettura, per il controllo locale (senza
            richieste) o per la prova a secco.
        AuthenticationError: sessione Google assente o rifiutata.
        BigQueryError: errore di BigQuery (con il motivo, per un SQL non valido) o della rete.
    """
    target = _target(resolved)
    _sql.check_read_only(sql)
    client = auth.bigquery_client(resolved)
    try:
        return _dry_run(client, sql, target, user_sql=True)
    finally:
        client.close()


def run_query(resolved: ResolvedProfile, sql: str, *, max_rows: int | None = None) -> ReadResult:
    """Esegue una query di sola lettura con il tetto ai byte del profilo.

    Args:
        resolved: il profilo risolto; servono ``project`` e ``read_dataset``.
        sql: il testo della query; i nomi non qualificati sono del dataset di lettura.
        max_rows: quante righe restituire al massimo; ``None`` le restituisce tutte.

    Raises:
        ConfigurationError: manca ``project`` o ``read_dataset``, prima di ogni richiesta.
        QueryRejectedError: il SQL non è una sola lettura; nessun job eseguito.
        CostLimitError: la stima supera il tetto (nessun job eseguito) o BigQuery ha fermato il
            job per il tetto.
        AuthenticationError: sessione Google assente o rifiutata.
        BigQueryError: errore di BigQuery o della rete.
    """
    return _query(resolved, sql, max_rows, user_sql=True)
