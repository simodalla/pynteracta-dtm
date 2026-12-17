# SPDX-License-Identifier: Apache-2.0
"""Viste personalizzate come file: importazione, controllo e confronto (spec 06).

Le viste del dataset personalizzato si tengono come file nel repository dei contenuti (vedi
:mod:`pynteracta_dtm.content`). Qui si confrontano i file con ciò che è pubblicato in BigQuery.
Nessuna funzione scrive su BigQuery: si leggono metadati e si lanciano prove a secco, che non
hanno costi; le uniche scritture sono i file del repository.

Viste non valide e differenze sono esiti, non errori. Gli errori arrivano come eccezioni di
:mod:`pynteracta_dtm.exceptions`:

- :class:`~pynteracta_dtm.exceptions.ConfigurationError`: campo del profilo mancante, o cartella
  del repository che non esiste;
- :class:`~pynteracta_dtm.exceptions.AuthenticationError`: sessione Google assente o rifiutata;
- :class:`~pynteracta_dtm.exceptions.UnknownViewError`: un nome dato che non esiste;
- :class:`~pynteracta_dtm.exceptions.BigQueryError`: errore di BigQuery o della rete.

Nessuna funzione scrive sullo standard output o legge lo standard input. I log riportano nomi
delle viste, conteggi, byte ed esiti: mai il testo SQL, le descrizioni o i motivi di BigQuery.
"""

from __future__ import annotations

import dataclasses
import difflib
import re
import unicodedata
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal

import structlog
from google.api_core.exceptions import BadRequest, NotFound
from google.cloud.bigquery import DatasetReference, QueryJobConfig, SchemaField, TableReference

from pynteracta_dtm import _sql, auth
from pynteracta_dtm._bigquery import (
    READ_RETRY,
    READ_TIMEOUT,
    bigquery_errors,
    over_bytes_limit,
    refusal_reason,
)
from pynteracta_dtm._files import atomic
from pynteracta_dtm.content import (
    VIEW_SUFFIX,
    VIEWS_DIR,
    ViewFile,
    is_view_name,
    published_sql,
    read_view_file,
    render_view_file,
    same_text,
    visible_lines,
)
from pynteracta_dtm.exceptions import (
    BigQueryError,
    ConfigurationError,
    CostLimitError,
    QueryRejectedError,
    UnknownViewError,
    ViewFileError,
)

if TYPE_CHECKING:
    from pynteracta_dtm.config import ResolvedProfile

__all__ = [
    "CheckOutcome",
    "CheckStep",
    "DiffOutcome",
    "DiffPart",
    "PullOutcome",
    "PullResult",
    "ViewCheck",
    "ViewDiff",
    "check_views",
    "diff_views",
    "pull_views",
    "to_json",
]

type PullOutcome = Literal["written", "unchanged", "different", "replaced", "skipped"]
"""Esito dell'importazione di una vista."""

type CheckOutcome = Literal["valid", "invalid"]
"""Esito del controllo di una vista."""

type CheckStep = Literal["local", "dry_run"]
"""Il passo che rifiuta una vista: controllo locale o prova a secco di BigQuery."""

type DiffOutcome = Literal["equal", "different", "only_in_file", "unmanaged", "conflict"]
"""Esito del confronto di una vista."""

type DiffPart = Literal["sql", "description"]
"""Una parte della vista che può essere diversa."""

_VIEW = "VIEW"
_MATERIALIZED_VIEW = "MATERIALIZED_VIEW"
_PUBLISHED = "published standard view"
_FILE = "view file"

_log = structlog.get_logger("pynteracta_dtm.views")


@dataclass(frozen=True, slots=True)
class PullResult:
    """L'esito dell'importazione di una vista.

    Attributes:
        name: il nome della vista.
        outcome: ``written`` (il file mancava), ``unchanged`` (era uguale), ``different``
            (diverso, non toccato), ``replaced`` (diverso, sostituito) o ``skipped`` (non è una
            vista standard).
        reason: perché la vista è stata saltata o il file non si può sostituire o leggere;
            ``None`` altrimenti.
    """

    name: str
    outcome: PullOutcome
    reason: str | None = None


@dataclass(frozen=True, slots=True)
class ViewCheck:
    """L'esito del controllo di una vista.

    Attributes:
        name: il nome della vista.
        outcome: ``valid`` o ``invalid``.
        step: il passo che l'ha rifiutata; ``None`` se è valida.
        reason: perché non è valida; quello della prova a secco è il motivo di BigQuery.
        estimated_bytes: i byte che leggerebbe; ``None`` se non è valida o se BigQuery ha
            rifiutato la prova per il tetto.
        over_limit: se la stima supera il tetto ai byte del profilo. Non rende la vista non
            valida.
        depends_on: le altre viste del dataset personalizzato che il suo SQL cita.
        affected_by: le viste non valide da cui dipende, direttamente o tramite altre.
        warnings: perché l'esito potrebbe cambiare dopo la pubblicazione, o cosa non si è potuto
            controllare.
    """

    name: str
    outcome: CheckOutcome
    step: CheckStep | None = None
    reason: str | None = None
    estimated_bytes: int | None = None
    over_limit: bool = False
    depends_on: tuple[str, ...] = ()
    affected_by: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class ViewDiff:
    """L'esito del confronto tra il file di una vista e ciò che è pubblicato.

    Attributes:
        name: il nome della vista.
        outcome: ``equal``, ``different``, ``only_in_file`` (non pubblicata), ``unmanaged``
            (pubblicata, senza file) o ``conflict`` (il nome pubblicato non è di una vista
            standard, o il file non è valido).
        changed: cosa è diverso: ``sql``, ``description`` o tutte e due.
        reason: il motivo di un conflitto; ``None`` altrimenti.
        diff: le differenze in formato unificato, dal pubblicato al file; ``None`` se non ce ne
            sono.
    """

    name: str
    outcome: DiffOutcome
    changed: tuple[DiffPart, ...] = ()
    reason: str | None = None
    diff: str | None = None


def to_json(result: PullResult | ViewCheck | ViewDiff) -> dict[str, Any]:
    """Un esito come dizionario adatto a ``json.dumps``."""
    values = dataclasses.asdict(result)
    return {key: list(v) if isinstance(v, tuple) else v for key, v in values.items()}


# --- Parte comune ----------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class _Target:
    """Dove stanno le viste: dataset personalizzato e cartella dei file."""

    project: str
    dataset: str
    directory: Path
    limit: int

    @property
    def reference(self) -> DatasetReference:
        return DatasetReference(self.project, self.dataset)

    @property
    def place(self) -> str:
        return f"dataset '{self.dataset}' of project '{self.project}'"


@dataclass(frozen=True, slots=True)
class _Object:
    """Un oggetto del dataset personalizzato: il nome come lo dà BigQuery e il tipo."""

    raw_name: str
    kind: str


type _Objects = dict[str, _Object]
"""Gli oggetti per nome, con le lettere accentate composte come nei nomi dei file."""


@dataclass(frozen=True, slots=True)
class _Published:
    """Una vista pubblicata: SQL senza intestazione, descrizione e dialetto."""

    sql: str
    description: str | None
    legacy: bool


def _target(resolved: ResolvedProfile) -> _Target:
    """Campi del profilo e cartelle, controllati prima di ogni richiesta di rete."""
    project: str = resolved.require("project")
    dataset: str = resolved.require("custom_dataset")
    content_dir: Path = resolved.require("content_dir")
    if not content_dir.is_dir():
        raise ConfigurationError(
            f"content_dir '{content_dir}' is not an existing directory: "
            "create it with 'pynteracta-dtm content init'"
        )
    directory = content_dir / VIEWS_DIR
    if directory.exists() and not directory.is_dir():
        raise ConfigurationError(f"'{directory}' in content_dir is not a directory")
    return _Target(project, dataset, directory, resolved.settings.max_bytes_billed)


def _composed(name: str) -> str:
    return unicodedata.normalize("NFC", name)


def _names(names: Iterable[str]) -> list[str]:
    """I nomi dati, senza doppioni e con le lettere accentate composte."""
    return list(dict.fromkeys(_composed(name) for name in names))


def _paths(target: _Target) -> dict[str, Path]:
    """I file di vista per nome, in ordine di nome; una cartella che manca è vuota."""
    if not target.directory.exists():
        return {}
    files = [p for p in target.directory.iterdir() if p.name.endswith(VIEW_SUFFIX) and p.is_file()]
    return {_composed(p.name.removesuffix(VIEW_SUFFIX)): p for p in sorted(files)}


def _objects(client: Any, target: _Target) -> _Objects:
    """Gli oggetti del dataset personalizzato, in ordine di nome.

    Se due nomi differiscono solo per la forma degli accenti, il secondo resta com'è.
    """
    with bigquery_errors(target.place):
        items = list(client.list_tables(target.reference, retry=READ_RETRY, timeout=READ_TIMEOUT))
    objects: _Objects = {}
    listed = [_Object(str(item.table_id), str(item.table_type)) for item in items]
    # Prima i nomi già composti, che sono le chiavi.
    for found in sorted(listed, key=lambda o: o.raw_name != _composed(o.raw_name)):
        name = _composed(found.raw_name)
        objects[found.raw_name if name in objects else name] = found
    return dict(sorted(objects.items()))


def _standard(objects: _Objects) -> set[str]:
    """I nomi delle viste, escluse le materializzate; possono essere in SQL legacy."""
    return {name for name, found in objects.items() if found.kind == _VIEW}


def _published(client: Any, target: _Target, name: str, objects: _Objects) -> _Published:
    """Il SQL e la descrizione di una vista di ``objects``.

    Il dialetto si legge da qui e non dall'elenco: se l'elenco non lo riporta, la libreria lo dà
    per SQL legacy.
    """
    where = f"view '{name}' in {target.place}"
    with bigquery_errors(where):
        table = client.get_table(
            TableReference(target.reference, objects[name].raw_name),
            retry=READ_RETRY,
            timeout=READ_TIMEOUT,
        )
        return _Published(
            sql=published_sql(str(table.view_query or "")),
            description=table.description or None,
            legacy=bool(table.view_use_legacy_sql),
        )


def _log_outcomes(event: str, target: _Target, results: Sequence[Any]) -> None:
    for result in results:
        _log.debug(f"{event}.view", view=result.name, outcome=result.outcome)
    counts = Counter(str(result.outcome) for result in results)
    _log.info(event, dataset=target.dataset, count=len(results), **counts)


# --- Importazione ----------------------------------------------------------------------------


def _occupied(path: Path) -> bool:
    """Se al percorso c'è già qualcosa, anche un collegamento che non porta a nulla."""
    return path.exists() or path.is_symlink()


def _write(path: Path, view: _Published) -> None:
    try:
        with atomic(path) as temporary:
            temporary.write_bytes(render_view_file(view.sql, view.description).encode())
    except OSError as exc:
        # L'errore nomina il file della vista, non quello temporaneo.
        raise OSError(exc.errno, exc.strerror, str(path)) from None


def _pull(
    target: _Target, paths: dict[str, Path], name: str, view: _Published, *, force: bool
) -> PullResult:
    """Confronta il file con la vista pubblicata e lo scrive se serve."""
    path = paths.get(name)
    if path is None:
        path = target.directory / f"{name}{VIEW_SUFFIX}"
        if _occupied(path):
            if path.is_dir() or (path.is_symlink() and not path.exists()):
                reason = "its path is not a regular file"
            else:
                # Su un disco che non distingue le maiuscole è il file di un'altra vista.
                reason = "the name of another file differs only in letter case"
            return PullResult(name, "different", reason)
        _write(path, view)
        return PullResult(name, "written")
    reason = None
    try:
        file = read_view_file(path)
    except ViewFileError as exc:
        reason = exc.reason
    else:
        if same_text(file.sql, view.sql) and same_text(file.description, view.description):
            return PullResult(name, "unchanged")
    if not force:
        return PullResult(name, "different", reason)
    _write(path, view)
    return PullResult(name, "replaced")


def pull_views(
    resolved: ResolvedProfile, names: Sequence[str] = (), *, force: bool = False
) -> list[PullResult]:
    """Importa nei file le viste pubblicate nel dataset personalizzato.

    Scrive i file che mancano; quelli diversi dal pubblicato restano com'erano, salvo ``force``.
    Le viste materializzate e quelle in SQL legacy si saltano. Tutte le viste si leggono da
    BigQuery prima di scrivere il primo file.

    Args:
        resolved: il profilo risolto; servono ``project``, ``custom_dataset`` e ``content_dir``.
        names: le viste da importare; nessun nome le importa tutte.
        force: sostituisce i file diversi dal pubblicato.

    Returns:
        Un esito per vista, in ordine di nome.

    Raises:
        ConfigurationError: campo mancante o cartella del repository assente.
        UnknownViewError: un nome non è quello di una vista standard pubblicata; nessun file
            scritto.
        AuthenticationError: sessione Google assente o rifiutata.
        BigQueryError: errore di BigQuery o della rete; nessun file scritto.
        OSError: un file non si può scrivere; quelli già scritti restano.
    """
    target = _target(resolved)
    wanted = _names(names)
    paths = _paths(target)
    skipped: dict[str, str] = {}
    found: dict[str, _Published] = {}
    client = auth.bigquery_client(resolved)
    try:
        objects = _objects(client, target)
        standard = _standard(objects)
        if unknown := [name for name in wanted if name not in standard]:
            raise UnknownViewError(unknown, _PUBLISHED)
        for name in [n for n in objects if not wanted or n in wanted]:
            if objects[name].kind == _MATERIALIZED_VIEW:
                skipped[name] = "it is a materialized view"
            elif name in standard:
                view = _published(client, target, name, objects)
                if view.legacy:
                    skipped[name] = "it is written in legacy SQL"
                else:
                    found[name] = view
    finally:
        client.close()
    if unknown := [name for name in wanted if name in skipped]:
        raise UnknownViewError(unknown, _PUBLISHED)
    if invalid := [name for name in found if not is_view_name(name)]:
        # BigQuery non li ammette: un nome così non deve diventare un percorso.
        raise BigQueryError(f"unexpected view name {invalid[0]!r} in {target.place}")

    results = [PullResult(name, "skipped", reason) for name, reason in skipped.items()]
    results += [_pull(target, paths, name, view, force=force) for name, view in found.items()]
    results.sort(key=lambda result: result.name)
    _log_outcomes("views.pulled", target, results)
    return results


# --- Controllo -------------------------------------------------------------------------------


_SUFFIXED = re.compile(r"(.+)_\d+")
"""Un nome con il suffisso che BigQuery dà alle colonne doppie di una query."""


def _invalid(name: str, step: CheckStep, reason: str) -> ViewCheck:
    return ViewCheck(name, "invalid", step, reason)


def _submit(client: Any, target: _Target, name: str, sql: str) -> Any:
    """Lancia una prova a secco, senza dataset predefinito e con il tetto ai byte.

    Restituisce il job o, se BigQuery rifiuta il SQL, anche perché cita un oggetto che non c'è, il
    motivo come testo. Ogni altro errore sale al chiamante.
    """
    config = QueryJobConfig(dry_run=True, use_query_cache=False, maximum_bytes_billed=target.limit)
    with bigquery_errors(f"view '{name}' in {target.place}", limit=target.limit):
        try:
            return client.query(sql, job_config=config, retry=READ_RETRY, timeout=READ_TIMEOUT)
        except (BadRequest, NotFound) as exc:
            if over_bytes_limit(exc):
                raise
            return refusal_reason(exc)


def _duplicates(
    client: Any, target: _Target, name: str, sql: str, schema: Iterable[SchemaField]
) -> list[str]:
    """Le colonne che ``sql`` restituisce più volte, ricavate da un'altra prova a secco.

    Una vista non può averle, ma una query sì: nello schema BigQuery le rinomina con un suffisso
    (``a``, ``a_1``), che può anche essere un nome vero. Le distingue richiamare ``a`` per nome: se
    è doppia, BigQuery la rifiuta come ambigua. Senza nomi sospetti non parte nessuna prova.
    """
    columns = {field.name.lower(): field.name for field in schema}
    bases = [_SUFFIXED.fullmatch(column) for column in columns]
    suspects = sorted({columns[m[1]] for m in bases if m and m[1] in columns})

    def ambiguous(names: Sequence[str]) -> bool:
        selected = ", ".join(f"checked.{_sql.quote_identifier(column)}" for column in names)
        # A capo dopo il SQL: può finire con un commento.
        wrapped = f"SELECT {selected} FROM (\n{sql}\n) AS checked"
        return isinstance(_submit(client, target, name, wrapped), str)

    if not suspects or not ambiguous(suspects):
        return []
    return [column for column in suspects if ambiguous([column])]


def _dry_run(
    client: Any, target: _Target, name: str, sql: str, *, definition: bool = False
) -> ViewCheck:
    """L'esito della prova a secco di una vista; il rifiuto del SQL è un esito.

    Con ``definition`` il testo è la definizione della vista, e le sue colonne non possono avere
    nomi doppi.
    """
    try:
        job = _submit(client, target, name, sql)
        if isinstance(job, str):
            return _invalid(name, "dry_run", job)
        statement_type = str(job.statement_type)
        estimated = int(job.total_bytes_processed or 0)
        _log.info("views.dry_run", view=name, job_id=job.job_id, estimated_bytes=estimated)
        if statement_type != "SELECT":
            return _invalid(name, "dry_run", f"only reads are allowed, not {statement_type}")
        if definition and (found := _duplicates(client, target, name, sql, job.schema or ())):
            listed = ", ".join(f"'{column}'" for column in found)
            return _invalid(name, "dry_run", f"a view cannot have duplicate column names: {listed}")
    except CostLimitError:
        # BigQuery ha capito il SQL e l'ha fermato solo per il costo: la vista è valida.
        return ViewCheck(name, "valid", over_limit=True)
    return ViewCheck(name, "valid", estimated_bytes=estimated, over_limit=estimated > target.limit)


def _read_files(paths: dict[str, Path]) -> tuple[dict[str, ViewFile], dict[str, str]]:
    """I file di vista validi e, per gli altri, il motivo del controllo locale."""
    files: dict[str, ViewFile] = {}
    refused: dict[str, str] = {}
    for name, path in paths.items():
        try:
            file = read_view_file(path)
            _sql.check_read_only(file.sql)
        except (ViewFileError, QueryRejectedError) as exc:
            refused[name] = exc.reason
        else:
            files[name] = file
    return files, refused


type _Graph = dict[str, set[str]]
"""Per ogni vista, le altre viste del dataset personalizzato che cita."""


def _references(target: _Target, sql: str) -> set[str]:
    """I nomi citati da ``sql`` nel dataset personalizzato, con o senza progetto."""
    return {
        _composed(ref.name)
        for ref in _sql.table_references(sql)
        if ref.dataset == target.dataset and ref.project in {None, target.project}
    }


def _reachable(graph: _Graph, name: str) -> set[str]:
    """Le viste da cui ``name`` dipende, anche tramite altre; sé stessa solo in un ciclo."""
    found: set[str] = set()
    pending = list(graph.get(name, ()))
    while pending:
        current = pending.pop()
        if current not in found:
            found.add(current)
            pending += graph.get(current, ())
    return found


def _cycles(graph: _Graph) -> dict[str, str]:
    """Il motivo per ogni vista che dipende da sé stessa, con le viste del suo ciclo."""
    reached = {name: _reachable(graph, name) for name in graph}
    return {
        name: "it is in a dependency cycle: "
        + ", ".join(sorted(other for other in names if name in reached.get(other, ())))
        for name, names in reached.items()
        if name in names
    }


def _finish(
    results: dict[str, ViewCheck], graph: _Graph, warnings: dict[str, list[str]], names: list[str]
) -> list[ViewCheck]:
    """Gli esiti delle viste ``names`` con dipendenze, viste non valide a monte e avvisi."""
    invalid = {name for name, result in results.items() if result.outcome == "invalid"}
    return [
        dataclasses.replace(
            results[name],
            depends_on=tuple(sorted(graph.get(name, ()))),
            affected_by=tuple(sorted((_reachable(graph, name) & invalid) - {name})),
            warnings=tuple(warnings.get(name, ())),
        )
        for name in sorted(names)
    ]


def _unpublished(
    client: Any, target: _Target, objects: _Objects, files: dict[str, ViewFile]
) -> dict[str, str]:
    """L'avviso per ciascuno dei ``files`` che non è pubblicato così com'è."""
    notes: dict[str, str] = {}
    for name, file in files.items():
        if name not in _standard(objects):
            notes[name] = f"it depends on '{name}', which is not published yet"
        elif not same_text(file.sql, _published(client, target, name, objects).sql):
            notes[name] = f"it depends on '{name}', whose file differs from the published view"
    return {
        name: f"{note}: the outcome may change after publication" for name, note in notes.items()
    }


def _add_unmanaged(
    client: Any,
    target: _Target,
    objects: _Objects,
    graph: _Graph,
    shown: list[str],
) -> dict[str, str]:
    """Aggiunge a ``graph``, che ha tutti i file, le viste senza file da cui ``shown`` dipendono.

    Così una dipendenza si segue anche quando passa da una di loro. Restituisce l'avviso per
    quelle di cui non si possono ricavare le dipendenze.
    """
    notes: dict[str, str] = {}
    known = set(graph) | _standard(objects)
    while pending := sorted(set().union(*(_reachable(graph, name) for name in shown)) - set(graph)):
        for name in pending:
            view = _published(client, target, name, objects)
            graph[name] = set()
            try:
                if not view.legacy:
                    graph[name] = _references(target, view.sql) & known
            except QueryRejectedError:
                notes[name] = f"the dependencies of '{name}' could not be read from its SQL"
    return notes


def _check_files(resolved: ResolvedProfile, target: _Target, wanted: list[str]) -> list[ViewCheck]:
    """Il controllo dei file: passo locale, cicli, prova a secco e dipendenze."""
    paths = _paths(target)
    if unknown := [name for name in wanted if name not in paths]:
        raise UnknownViewError(unknown, _FILE)
    files, refused = _read_files(paths)
    references = {name: _references(target, file.sql) for name, file in files.items()}
    refused |= _cycles({name: found & set(paths) for name, found in references.items()})
    shown = wanted or list(paths)
    checked = {name: _invalid(name, "local", reason) for name, reason in refused.items()}
    client = auth.bigquery_client(resolved)
    try:
        objects = _objects(client, target)
        known = set(paths) | _standard(objects)
        graph = {name: references.get(name, set()) & known for name in paths}
        unread = _add_unmanaged(client, target, objects, graph, shown)
        upstream = {name: _reachable(graph, name) for name in shown}
        needed = set(shown).union(*upstream.values())
        for name, file in files.items():
            if name in needed and name not in checked:
                # Righe vuote al posto dell'intestazione: le posizioni nei motivi di BigQuery
                # sono così quelle del file.
                text = "\n" * file.header_lines + file.sql
                checked[name] = _dry_run(client, target, name, text, definition=True)
        cited = set().union(*upstream.values())
        notes = _unpublished(
            client, target, objects, {n: file for n, file in files.items() if n in cited}
        )
        notes |= unread
    finally:
        client.close()
    warnings = {
        name: [notes[other] for other in sorted(names - {name}) if other in notes]
        for name, names in upstream.items()
    }
    return _finish(checked, graph, warnings, shown)


def _check_published(
    resolved: ResolvedProfile, target: _Target, wanted: list[str]
) -> list[ViewCheck]:
    """Il controllo delle viste pubblicate, con la prova a secco di una lettura di ciascuna."""
    graph: _Graph = {}
    warnings: dict[str, list[str]] = {}
    legacy: set[str] = set()
    client = auth.bigquery_client(resolved)
    try:
        objects = _objects(client, target)
        standard = _standard(objects)
        if unknown := [name for name in wanted if name not in standard]:
            raise UnknownViewError(unknown, _PUBLISHED)
        # Prima i metadati delle viste chieste e di quelle da cui dipendono, poi le prove.
        pending = wanted or sorted(standard)
        while pending:
            found: set[str] = set()
            for name in pending:
                view = _published(client, target, name, objects)
                graph[name] = set()
                if view.legacy:
                    legacy.add(name)
                    continue
                try:
                    graph[name] = _references(target, view.sql) & standard
                except QueryRejectedError:
                    warnings[name] = ["its dependencies could not be read from the published SQL"]
                found |= graph[name]
            pending = sorted(found - set(graph))
        if unknown := [name for name in wanted if name in legacy]:
            raise UnknownViewError(unknown, _PUBLISHED)
        q = _sql.quote_identifier
        dataset = f"{q(target.project)}.{q(target.dataset)}"
        checked = {
            name: _dry_run(
                client, target, name, f"SELECT * FROM {dataset}.{q(objects[name].raw_name)}"
            )
            for name in sorted(set(graph) - legacy)
        }
    finally:
        client.close()
    return _finish(checked, graph, warnings, wanted or list(checked))


def check_views(
    resolved: ResolvedProfile, names: Sequence[str] = (), *, published: bool = False
) -> list[ViewCheck]:
    """Controlla che le viste siano valide, senza eseguirle e senza costi.

    Di norma controlla i file del repository. Ogni file passa dal controllo locale (nome,
    intestazione, una sola lettura, nessun ciclo di dipendenze) e poi dalla prova a secco di
    BigQuery, che vede le altre viste come sono pubblicate. Anche le viste da cui quelle nominate
    dipendono passano dalla prova, ma tra gli esiti non ci sono.

    Con ``published`` controlla invece le viste standard pubblicate, con la prova a secco di una
    lettura di ciascuna, e non legge i file: serve dopo la ricostruzione del datamart.

    Args:
        resolved: il profilo risolto; servono ``project``, ``custom_dataset`` e ``content_dir``.
        names: le viste da controllare; nessun nome le controlla tutte.
        published: controlla le viste pubblicate invece dei file.

    Returns:
        Un esito per vista, in ordine di nome. Una vista non valida è un esito, non un errore.

    Raises:
        ConfigurationError: campo mancante o cartella del repository assente.
        UnknownViewError: un nome non ha un file, o una vista standard pubblicata, prima di
            ogni prova a secco.
        AuthenticationError: sessione Google assente o rifiutata.
        BigQueryError: errore di BigQuery o della rete diverso dal rifiuto del SQL di una vista.
    """
    target = _target(resolved)
    check = _check_published if published else _check_files
    results = check(resolved, target, _names(names))
    _log_outcomes("views.checked", target, results)
    return results


# --- Confronto -------------------------------------------------------------------------------


def _unified(name: str, part: DiffPart, published: str | None, file: str | None) -> str:
    return "\n".join(
        difflib.unified_diff(
            visible_lines(published),
            visible_lines(file),
            f"published/{name} ({part})",
            f"file/{name} ({part})",
            lineterm="",
        )
    )


def _compare(name: str, path: Path, view: _Published | None) -> ViewDiff:
    """Confronta un file con la vista pubblicata, se c'è.

    L'uguaglianza viene prima della validità: una vista appena importata è uguale anche se il
    controllo locale non sa leggerne il SQL.
    """
    changed: list[DiffPart] = []
    try:
        file = read_view_file(path)
        if view is not None:
            if not same_text(file.sql, view.sql):
                changed.append("sql")
            if not same_text(file.description, view.description):
                changed.append("description")
            if not changed:
                return ViewDiff(name, "equal")
        _sql.check_read_only(file.sql)
    except (ViewFileError, QueryRejectedError) as exc:
        return ViewDiff(name, "conflict", reason=exc.reason)
    if view is None:
        return ViewDiff(name, "only_in_file")
    texts: dict[DiffPart, tuple[str | None, str | None]] = {
        "sql": (view.sql, file.sql),
        "description": (view.description, file.description),
    }
    diff = "\n".join(_unified(name, part, *texts[part]) for part in changed)
    return ViewDiff(name, "different", tuple(changed), diff=diff)


def diff_views(resolved: ResolvedProfile, names: Sequence[str] = ()) -> list[ViewDiff]:
    """Confronta i file del repository con le viste pubblicate nel dataset personalizzato.

    Non dice chi ha cambiato cosa, se il file o la vista pubblicata. Le viste materializzate e
    quelle in SQL legacy senza un file non sono tra gli esiti.

    Args:
        resolved: il profilo risolto; servono ``project``, ``custom_dataset`` e ``content_dir``.
        names: le viste da confrontare; nessun nome le confronta tutte.

    Returns:
        Un esito per vista, in ordine di nome. Una differenza è un esito, non un errore.

    Raises:
        ConfigurationError: campo mancante o cartella del repository assente.
        UnknownViewError: un nome non ha né un file né una vista standard pubblicata.
        AuthenticationError: sessione Google assente o rifiutata.
        BigQueryError: errore di BigQuery o della rete.
    """
    target = _target(resolved)
    wanted = _names(names)
    paths = _paths(target)
    client = auth.bigquery_client(resolved)
    try:
        objects = _objects(client, target)
        published = {
            name: _published(client, target, name, objects)
            for name in _standard(objects)
            if not wanted or name in wanted
        }
    finally:
        client.close()
    unmanaged = {n for n, view in published.items() if not view.legacy and n not in paths}
    if unknown := [name for name in wanted if name not in paths and name not in unmanaged]:
        raise UnknownViewError(unknown, f"{_FILE} or {_PUBLISHED}")

    results: list[ViewDiff] = []
    for name in wanted or [*paths, *unmanaged]:
        view = published.get(name)
        if name in unmanaged:
            results.append(ViewDiff(name, "unmanaged"))
        elif view is None and name in objects:
            reason = f"the published object with this name is a {objects[name].kind}"
            results.append(ViewDiff(name, "conflict", reason=reason))
        elif view is not None and view.legacy:
            reason = "the published view is written in legacy SQL"
            results.append(ViewDiff(name, "conflict", reason=reason))
        else:
            results.append(_compare(name, paths[name], view))
    results.sort(key=lambda result: result.name)
    _log_outcomes("views.diffed", target, results)
    return results
