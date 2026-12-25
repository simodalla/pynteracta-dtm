# SPDX-License-Identifier: Apache-2.0
"""Lettura del datamart: prova a secco, query di sola lettura e anteprima (spec 05).

Ogni query passa da quattro passi: controllo locale del testo, prova a secco di BigQuery (che deve
dire ``SELECT``), confronto della stima con il tetto ai byte del profilo, job con il tetto e con il
dataset di lettura come dataset predefinito. Nessun job ha una tabella di destinazione: la lettura
non scrive mai. Le chiamate sono letture e si ritentano da sole.

Gli errori arrivano come eccezioni di :mod:`pynteracta_dtm.exceptions`:

- :class:`~pynteracta_dtm.exceptions.ConfigurationError`: campo del profilo mancante;
- :class:`~pynteracta_dtm.exceptions.AuthenticationError`: sessione Google assente o rifiutata;
- :class:`~pynteracta_dtm.exceptions.QueryRejectedError`: il SQL non è una sola lettura;
- :class:`~pynteracta_dtm.exceptions.FieldSelectionError`: le colonne scelte per l'anteprima non
  si possono mostrare;
- :class:`~pynteracta_dtm.exceptions.CostLimitError`: la query supera il tetto ai byte;
- :class:`~pynteracta_dtm.exceptions.BigQueryError`: errore di BigQuery o della rete.

Nessuna funzione scrive sullo standard output o legge lo standard input. I log riportano tipo di
istruzione, id dei job, byte e conteggi: mai il testo SQL né i valori delle righe.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Generator, Iterable, Iterator, Sequence
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Literal

import structlog
from google.cloud.bigquery import DatasetReference, QueryJobConfig, SchemaField, TableReference

from pynteracta_dtm import _fields, _progress, _sql, auth
from pynteracta_dtm._bigquery import READ_RETRY, READ_TIMEOUT, bigquery_errors
from pynteracta_dtm.catalog import Column, DatasetRole, _column, _dataset_id, _where
from pynteracta_dtm.exceptions import (
    BigQueryError,
    CostLimitError,
    PreviewError,
    QueryRejectedError,
)

if TYPE_CHECKING:
    from pynteracta_dtm.config import ResolvedProfile

__all__ = [
    "PREVIEW_ROWS",
    "DryRun",
    "QueryPages",
    "ReadResult",
    "dry_run",
    "iter_query",
    "preview",
    "run_query",
    "to_json",
]

PREVIEW_ROWS = 10
"""Le righe dell'anteprima, se non se ne chiedono meno (mai oltre ``max_rows`` del profilo)."""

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

    def config(self, parameters: Sequence[Any] = (), **options: Any) -> QueryJobConfig:
        return QueryJobConfig(
            default_dataset=DatasetReference(self.project, self.read_dataset),
            query_parameters=list(parameters),
            **options,
        )


def _target(resolved: ResolvedProfile) -> _Target:
    """Progetto, dataset di lettura e tetto: controllati prima di ogni richiesta di rete."""
    project: str = resolved.require("project")
    read_dataset: str = resolved.require("read_dataset")
    return _Target(project, read_dataset, resolved.settings.max_bytes_billed)


def _dry_run(
    client: Any, sql: str, target: _Target, *, user_sql: bool, parameters: Sequence[Any] = ()
) -> DryRun:
    config = target.config(parameters, dry_run=True, use_query_cache=False)
    _progress.report("Estimating the query")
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


def _start(
    client: Any, sql: str, target: _Target, *, user_sql: bool, parameters: Sequence[Any] = ()
) -> Any:
    """Prova a secco, confronto con il tetto e job: restituisce il job avviato.

    ``parameters`` sono i parametri della query (``ScalarQueryParameter`` e simili), gli stessi
    per la prova a secco e per il job: i valori non entrano nel testo SQL.
    """
    plan = _dry_run(client, sql, target, user_sql=user_sql, parameters=parameters)
    if plan.over_limit:
        raise CostLimitError(plan.estimated_bytes, target.limit)
    config = target.config(parameters, maximum_bytes_billed=target.limit)
    _progress.report("Running the query")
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


def _run(  # noqa: PLR0913  (i parametri della query si aggiungono a quelli della lettura)
    client: Any,
    sql: str,
    target: _Target,
    max_rows: int | None,
    *,
    user_sql: bool,
    parameters: Sequence[Any] = (),
) -> ReadResult:
    job = _start(client, sql, target, user_sql=user_sql, parameters=parameters)
    with bigquery_errors(_WHERE, limit=target.limit):
        iterator = job.result(max_results=max_rows, retry=READ_RETRY)
        _progress.report("Reading rows")
        rows = _materialize(iterator)
    total = iterator.total_rows
    return _result(job, iterator.schema, rows, None if total is None else int(total))


def _query(resolved: ResolvedProfile, sql: str, max_rows: int | None) -> ReadResult:
    target = _target(resolved)
    _sql.check_read_only(sql)
    client = auth.bigquery_client(resolved)
    try:
        result = _run(client, sql, target, max_rows, user_sql=True)
    finally:
        client.close()
    _log.info(
        "reading.query_done",
        job_id=result.job_id,
        bytes_processed=result.bytes_processed,
        bytes_billed=result.bytes_billed,
        rows=len(result.rows),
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
    return _query(resolved, sql, max_rows)


class QueryPages:
    """Le pagine di un risultato, ciascuna un elenco di righe, lette mentre si consumano.

    Il client BigQuery si chiude quando le pagine finiscono, quando una pagina fallisce o con
    :meth:`close`, anche se nessuna pagina è stata letta. Si usa una volta sola.
    """

    def __init__(self, client: Any, job: Any, iterator: Any, limit: int) -> None:
        self._client: Any = client
        self._pages = self._read(job, iterator, limit)

    def __iter__(self) -> Iterator[list[dict[str, Any]]]:
        return self._pages

    def close(self) -> None:
        """Smette di leggere e chiude il client; chiamarla più volte non fa danni."""
        self._pages.close()
        self._close_client()

    def _close_client(self) -> None:
        client, self._client = self._client, None
        if client is not None:
            client.close()

    def _read(self, job: Any, iterator: Any, limit: int) -> Generator[list[dict[str, Any]]]:
        count = 0
        _progress.report("Reading rows")
        try:
            with bigquery_errors(_WHERE, limit=limit):
                for page in iterator.pages:
                    rows = [dict(row.items()) for row in page]
                    count += len(rows)
                    yield rows
        finally:
            self._close_client()
        _log.info(
            "reading.query_done",
            job_id=job.job_id,
            bytes_processed=job.total_bytes_processed,
            bytes_billed=job.total_bytes_billed,
            rows=count,
            total_rows=iterator.total_rows,
        )


def iter_query(resolved: ResolvedProfile, sql: str) -> tuple[tuple[SchemaField, ...], QueryPages]:
    """Esegue una query come :func:`run_query` e ne restituisce le righe a pagine.

    Serve a scrivere risultati grandi senza tenerli in memoria. Controlli, prova a secco, tetto
    e job avvengono subito; le pagine si leggono mentre si consumano, e il client si chiude
    quando finiscono o con :meth:`QueryPages.close`, da chiamare sempre se non si leggono tutte.

    Returns:
        Lo schema del risultato e le sue pagine.

    Raises:
        ConfigurationError: manca ``project`` o ``read_dataset``, prima di ogni richiesta.
        QueryRejectedError: il SQL non è una sola lettura.
        CostLimitError: la stima supera ``max_bytes_billed``, o BigQuery ferma il job al tetto.
        AuthenticationError: sessione Google assente o rifiutata.
        BigQueryError: errore di BigQuery o della rete; durante le pagine arriva dall'iterazione.
    """
    target = _target(resolved)
    _sql.check_read_only(sql)
    client = auth.bigquery_client(resolved)
    try:
        job = _start(client, sql, target, user_sql=True)
        with bigquery_errors(_WHERE, limit=target.limit):
            iterator = job.result(retry=READ_RETRY)
    except BaseException:
        client.close()
        raise
    schema: tuple[SchemaField, ...] = tuple(iterator.schema)
    return schema, QueryPages(client, job, iterator, target.limit)


def _view_sql(  # noqa: PLR0913  (oggetto, colonne e righe)
    project: str,
    dataset_id: str,
    name: str,
    excluded: Sequence[str],
    rows: int,
    *,
    chosen: Sequence[str] = (),
) -> str:
    """La query dell'anteprima: le colonne ``chosen``, o tutte meno quelle ``excluded``."""
    q = _sql.quote_identifier
    columns = "*"
    if chosen:
        columns = ", ".join(q(column) for column in chosen)
    elif excluded:
        columns = f"* EXCEPT({', '.join(q(column) for column in excluded)})"
    return f"SELECT {columns} FROM {q(project)}.{q(dataset_id)}.{q(name)} LIMIT {rows}"


def _requested(fields: Iterable[str] | None, hidden: set[str]) -> tuple[str, ...] | None:
    """Le colonne chieste, senza quelle nascoste: quelle si rifiutano prima di ogni richiesta."""
    if fields is None:
        return None
    wanted = _fields.requested(fields)
    problems = {name: _fields.HIDDEN for name in wanted if name.casefold() in hidden}
    if problems:
        raise _fields.refusal(problems)
    return wanted


def _without_hidden(result: ReadResult, hidden: set[str]) -> ReadResult:
    """Il risultato della query su una vista senza le colonne nascoste, se ne contiene ancora.

    Lo schema salvato di una vista può non essere aggiornato: una vista ``SELECT *`` restituisce
    le colonne aggiunte dopo alle tabelle sottostanti, che ``EXCEPT`` non poteva escludere.
    """
    schema = tuple(f for f in result.schema if f.name.casefold() not in hidden)
    names = {f.name for f in schema}
    return dataclasses.replace(
        result,
        columns=tuple(c for c in result.columns if c.name in names),
        schema=schema,
        rows=tuple({k: v for k, v in row.items() if k in names} for row in result.rows),
        total_rows=None,
        truncated=False,
    )


def preview(
    resolved: ResolvedProfile,
    name: str,
    *,
    dataset: DatasetRole = "read",
    max_rows: int | None = None,
    fields: Iterable[str] | None = None,
) -> ReadResult:
    """Poche righe di una tabella o vista, senza le colonne nascoste del profilo.

    Le righe sono :data:`PREVIEW_ROWS`, o ``max_rows`` se dato, mai oltre ``max_rows`` del
    profilo. Le colonne di primo livello in ``hidden_columns`` (senza distinguere maiuscole e
    minuscole) non si leggono. Una tabella si legge direttamente, senza job e senza costi; ogni
    altro oggetto con una query costruita dallo strumento, con prova a secco e tetto ai byte.

    Args:
        resolved: il profilo risolto; servono ``project`` e ``read_dataset``.
        name: il nome dell'oggetto, senza progetto né dataset.
        dataset: ``read`` (predefinito) o ``custom``.
        max_rows: quante righe mostrare, entro ``max_rows`` del profilo.
        fields: le colonne di primo livello da leggere, nell'ordine voluto e senza distinguere
            maiuscole e minuscole; tutte quelle non nascoste se manca.

    Raises:
        ConfigurationError: manca ``project``, ``read_dataset`` o, con ``dataset="custom"``,
            ``custom_dataset``. Prima di ogni richiesta.
        FieldSelectionError: una colonna di ``fields`` è nascosta, o la scelta è vuota (nessuna
            richiesta), oppure non esiste (letti solo i metadati).
        PreviewError: tutte le colonne dell'oggetto sono nascoste; nessuna riga letta.
        CostLimitError: la query sulla vista supera il tetto ai byte.
        AuthenticationError: sessione Google assente o rifiutata.
        BigQueryError: oggetto non trovato (anche un nome con ``.``, senza richieste), negato,
            errore di BigQuery o della rete. Il messaggio nomina dataset e oggetto.
    """
    target = _target(resolved)
    dataset_id = _dataset_id(resolved, dataset)
    cap = resolved.settings.max_rows
    rows = min(PREVIEW_ROWS if max_rows is None else max_rows, cap)
    place = _where(target.project, dataset_id)
    not_found = f"BigQuery did not find '{name}' in {place}"
    if not name or "." in name:
        raise BigQueryError(not_found)
    hidden = {column.casefold() for column in resolved.settings.hidden_columns}
    wanted = _requested(fields, hidden)

    client = auth.bigquery_client(resolved)
    try:
        _progress.report("Reading metadata", name)
        with bigquery_errors(f"object '{name}' in {place}", not_found=not_found):
            table = client.get_table(
                TableReference(DatasetReference(target.project, dataset_id), name),
                retry=READ_RETRY,
                timeout=READ_TIMEOUT,
            )
        visible = [f for f in table.schema if f.name.casefold() not in hidden]
        if not visible:
            raise PreviewError(f"all the columns of '{name}' are hidden by hidden_columns")
        chosen: tuple[str, ...] = ()
        if wanted is not None:
            chosen = _fields.choose(wanted, [f.name for f in visible], {})
            visible = [f for f in visible if f.name in chosen]
        if table.table_type == "TABLE":
            _progress.report("Reading rows", name)
            with bigquery_errors(f"object '{name}' in {place}", not_found=not_found):
                iterator = client.list_rows(
                    table,
                    selected_fields=visible,  # nell'ordine dello schema: i valori si assegnano così
                    max_results=rows,
                    retry=READ_RETRY,
                    timeout=READ_TIMEOUT,
                )
                found = _materialize(iterator)
            if chosen:
                visible.sort(key=lambda f: chosen.index(f.name))
                found = tuple({column: row[column] for column in chosen} for row in found)
            result = _result(None, visible, found, int(iterator.total_rows or 0))
        else:
            excluded = [f.name for f in table.schema if f.name.casefold() in hidden]
            sql = _view_sql(target.project, dataset_id, name, excluded, rows, chosen=chosen)
            result = _without_hidden(_run(client, sql, target, rows, user_sql=False), hidden)
            if not result.columns:
                raise PreviewError(f"all the columns of '{name}' are hidden by hidden_columns")
    finally:
        client.close()
    _log.info(
        "reading.previewed",
        dataset=dataset,
        object=name,
        source=result.source,
        rows=len(result.rows),
    )
    return result
