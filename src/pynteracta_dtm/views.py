# SPDX-License-Identifier: Apache-2.0
"""Viste personalizzate come file: importazione, controllo e confronto (spec 06).

Le viste del dataset personalizzato si tengono come file nel repository dei contenuti (vedi
:mod:`pynteracta_dtm.content`). Qui si confrontano i file con ciò che è pubblicato in BigQuery.
Nessuna funzione scrive su BigQuery: si leggono metadati e si lanciano prove a secco, che non
hanno costi; le uniche scritture sono i file del repository.

Il controllo dice anche se BigQuery riporta, per una vista uguale al suo file, colonne che non
sono più quelle che la vista restituisce (``stale_schema``): succede quando cambia ciò che la
vista legge, perché BigQuery registra le colonne solo al salvataggio.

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
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal

from pynteracta_dtm import _progress, _sql, _views, auth
from pynteracta_dtm._files import atomic
from pynteracta_dtm._views import ColumnChanges, Published, Target
from pynteracta_dtm._views import view_paths as _paths
from pynteracta_dtm.content import (
    VIEW_SUFFIX,
    ViewFile,
    is_view_name,
    read_view_file,
    render_view_file,
    same_text,
)
from pynteracta_dtm.exceptions import (
    BigQueryError,
    QueryRejectedError,
    UnknownViewError,
    ViewFileError,
)

if TYPE_CHECKING:
    from pynteracta_dtm.config import ResolvedProfile

__all__ = [
    "CheckOutcome",
    "CheckStep",
    "ColumnChanges",
    "DiffOutcome",
    "DiffPart",
    "Edited",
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

type Edited = Literal["file", "published", "both", "unknown"]
"""Che cosa è cambiato dall'ultima pubblicazione fatta con lo strumento."""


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
        columns: le colonne del file diverse da quelle che BigQuery riporta per la vista
            pubblicata; ``None`` se sono uguali o se non si confrontano.
        stale_schema: se le colonne sono non aggiornate: il SQL del file è uguale a quello
            pubblicato, la vista restituisce già le colonne nuove e BigQuery riporta ancora le
            vecchie. ``None`` nel controllo delle viste pubblicate, che non confronta le colonne.
        warnings: quali colonne cambiano rispetto alla vista pubblicata o non sono aggiornate,
            perché l'esito potrebbe cambiare dopo la pubblicazione, o cosa non si è potuto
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
    columns: ColumnChanges | None = None
    stale_schema: bool | None = None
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
        edited: per una vista diversa, che cosa è cambiato dall'ultima pubblicazione fatta con lo
            strumento: ``file``, ``published``, ``both`` o ``unknown`` se la vista non ha il
            contrassegno; ``None`` per gli altri esiti.
    """

    name: str
    outcome: DiffOutcome
    changed: tuple[DiffPart, ...] = ()
    reason: str | None = None
    diff: str | None = None
    edited: Edited | None = None


def to_json(result: PullResult | ViewCheck | ViewDiff) -> dict[str, Any]:
    """Un esito come dizionario adatto a ``json.dumps``."""
    values = dataclasses.asdict(result)
    if isinstance(result, ViewCheck):
        values["columns"] = _views.columns_json(result.columns)
    return {key: list(v) if isinstance(v, tuple) else v for key, v in values.items()}


# --- Importazione ----------------------------------------------------------------------------


def _occupied(path: Path) -> bool:
    """Se al percorso c'è già qualcosa, anche un collegamento che non porta a nulla."""
    return path.exists() or path.is_symlink()


def _write(path: Path, view: Published) -> None:
    try:
        with atomic(path) as temporary:
            temporary.write_bytes(render_view_file(view.sql, view.description).encode())
    except OSError as exc:
        # L'errore nomina il file della vista, non quello temporaneo.
        raise OSError(exc.errno, exc.strerror, str(path)) from None


def _pull(
    target: Target, paths: dict[str, Path], name: str, view: Published, *, force: bool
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
    target = _views.target_of(resolved)
    wanted = _views.unique_names(names)
    paths = _paths(target)
    skipped: dict[str, str] = {}
    found: dict[str, Published] = {}
    client = auth.bigquery_client(resolved)
    try:
        objects = _views.list_objects(client, target)
        standard = _views.standard_views(objects)
        if unknown := [name for name in wanted if name not in standard]:
            raise UnknownViewError(unknown, _views.PUBLISHED)
        chosen = [n for n in objects if not wanted or n in wanted]
        for position, name in enumerate(chosen, 1):
            _progress.report("Reading views", name, position, len(chosen))
            if objects[name].kind == _views.MATERIALIZED_VIEW:
                skipped[name] = "it is a materialized view"
            elif name in standard:
                view = _views.read_published(client, target, name, objects)
                if view.legacy:
                    skipped[name] = "it is written in legacy SQL"
                else:
                    found[name] = view
    finally:
        client.close()
    if unknown := [name for name in wanted if name in skipped]:
        raise UnknownViewError(unknown, _views.PUBLISHED)
    if invalid := [name for name in found if not is_view_name(name)]:
        # BigQuery non li ammette: un nome così non deve diventare un percorso.
        raise BigQueryError(f"unexpected view name {invalid[0]!r} in {target.place}")

    results = [PullResult(name, "skipped", reason) for name, reason in skipped.items()]
    results += [_pull(target, paths, name, view, force=force) for name, view in found.items()]
    results.sort(key=lambda result: result.name)
    _views.log_outcomes("views.pulled", target, results)
    return results


# --- Controllo -------------------------------------------------------------------------------


def _invalid(name: str, step: CheckStep, reason: str) -> ViewCheck:
    return ViewCheck(name, "invalid", step, reason)


def as_check(name: str, tried: _views.DryRun) -> ViewCheck:
    """L'esito di una prova a secco come esito del controllo della vista."""
    if tried.reason is not None:
        return _invalid(name, "dry_run", tried.reason)
    return ViewCheck(
        name, "valid", estimated_bytes=tried.estimated_bytes, over_limit=tried.over_limit
    )


type _Compared = dict[str, tuple[ColumnChanges, bool]]
"""Per ogni vista con colonne diverse da quelle riportate: le colonne, e se sono non aggiornate."""


def _compared_columns(
    read: Callable[[str], Published],
    standard: set[str],
    files: dict[str, ViewFile],
    tried: dict[str, _views.DryRun],
) -> _Compared:
    """Le colonne di ogni file valido che non sono quelle riportate per la vista pubblicata."""
    found: _Compared = {}
    for name in sorted(standard & set(tried)):
        if not tried[name].schema:
            continue
        columns, stale = _views.compared_columns(files[name].sql, read(name), tried[name])
        if columns is not None:
            found[name] = (columns, stale)
    return found


def _finish(
    results: dict[str, ViewCheck],
    graph: _views.Graph,
    warnings: dict[str, list[str]],
    names: list[str],
    compared: _Compared | None = None,
) -> list[ViewCheck]:
    """Gli esiti delle viste ``names`` con dipendenze, viste non valide a monte e avvisi.

    Con ``compared`` anche le colonne diverse da quelle riportate: chi non c'è non ne ha.
    """
    invalid = {name for name, result in results.items() if result.outcome == "invalid"}
    finished = []
    for name in sorted(names):
        result = dataclasses.replace(
            results[name],
            depends_on=tuple(sorted(graph.get(name, ()))),
            affected_by=tuple(sorted((_views.reachable(graph, name) & invalid) - {name})),
            warnings=tuple(warnings.get(name, ())),
        )
        if compared is not None:
            columns, stale = compared.get(name, (None, False))
            result = dataclasses.replace(result, columns=columns, stale_schema=stale)
        finished.append(result)
    return finished


def _unpublished(
    read: Callable[[str], Published], standard: set[str], files: dict[str, ViewFile]
) -> dict[str, str]:
    """L'avviso per ciascuno dei ``files`` che non è pubblicato così com'è."""
    notes: dict[str, str] = {}
    for name, file in files.items():
        if name not in standard:
            notes[name] = f"it depends on '{name}', which is not published yet"
        elif not same_text(file.sql, read(name).sql):
            notes[name] = f"it depends on '{name}', whose file differs from the published view"
    return {
        name: f"{note}: the outcome may change after publication" for name, note in notes.items()
    }


def _add_unmanaged(
    read: Callable[[str], Published],
    standard: set[str],
    target: Target,
    graph: _views.Graph,
    shown: list[str],
) -> dict[str, str]:
    """Aggiunge a ``graph``, che ha tutti i file, le viste senza file da cui ``shown`` dipendono.

    Così una dipendenza si segue anche quando passa da una di loro. Restituisce l'avviso per
    quelle di cui non si possono ricavare le dipendenze.
    """
    notes: dict[str, str] = {}
    known = set(graph) | standard
    while pending := sorted(
        set().union(*(_views.reachable(graph, name) for name in shown)) - set(graph)
    ):
        for name in pending:
            view = read(name)
            graph[name] = set()
            try:
                if not view.legacy:
                    graph[name] = _views.references(target, view.sql) & known
            except QueryRejectedError:
                notes[name] = f"the dependencies of '{name}' could not be read from its SQL"
    return notes


def _check_files(resolved: ResolvedProfile, target: Target, wanted: list[str]) -> list[ViewCheck]:
    """Il controllo dei file: passo locale, cicli, prova a secco e dipendenze."""
    paths = _paths(target)
    if unknown := [name for name in wanted if name not in paths]:
        raise UnknownViewError(unknown, _views.FILE)
    files, unreadable = _views.load_files(paths)
    refused = unreadable | _views.refused_sql(files)
    files = {name: file for name, file in files.items() if name not in refused}
    references = {name: _views.references(target, file.sql) for name, file in files.items()}
    refused |= _views.cycles({name: found & set(paths) for name, found in references.items()})
    shown = wanted or list(paths)
    checked = {name: _invalid(name, "local", reason) for name, reason in refused.items()}
    tried: dict[str, _views.DryRun] = {}
    client = auth.bigquery_client(resolved)
    try:
        objects = _views.list_objects(client, target)
        standard = _views.standard_views(objects)
        read = _views.published_reader(client, target, objects)
        known = set(paths) | standard
        graph = {name: references.get(name, set()) & known for name in paths}
        unread = _add_unmanaged(read, standard, target, graph, shown)
        upstream = {name: _views.reachable(graph, name) for name in shown}
        needed = set(shown).union(*upstream.values())
        to_try = [name for name in files if name in needed and name not in checked]
        for position, name in enumerate(to_try, 1):
            _progress.report("Checking views", name, position, len(to_try))
            text = _views.definition_text(files[name])
            tried[name] = _views.dry_run(client, target, name, text, definition=True)
            checked[name] = as_check(name, tried[name])
        cited = set().union(*upstream.values())
        notes = _unpublished(read, standard, {n: file for n, file in files.items() if n in cited})
        notes |= unread
        compared = _compared_columns(
            read,
            standard,
            files,
            {n: t for n, t in tried.items() if n in shown and t.reason is None},
        )
    finally:
        client.close()
    columns = {
        name: _views.columns_warning(name, found, stale=stale)
        for name, (found, stale) in compared.items()
    }
    warnings = {
        name: [columns[n] for n in (name,) if n in columns]
        + [notes[other] for other in sorted(names - {name}) if other in notes]
        for name, names in upstream.items()
    }
    return _finish(checked, graph, warnings, shown, compared)


def _check_published(
    resolved: ResolvedProfile, target: Target, wanted: list[str]
) -> list[ViewCheck]:
    """Il controllo delle viste pubblicate, con la prova a secco di una lettura di ciascuna."""
    graph: _views.Graph = {}
    warnings: dict[str, list[str]] = {}
    legacy: set[str] = set()
    client = auth.bigquery_client(resolved)
    try:
        objects = _views.list_objects(client, target)
        standard = _views.standard_views(objects)
        if unknown := [name for name in wanted if name not in standard]:
            raise UnknownViewError(unknown, _views.PUBLISHED)
        # Prima i metadati delle viste chieste e di quelle da cui dipendono, poi le prove.
        pending = wanted or sorted(standard)
        while pending:
            found: set[str] = set()
            total = len(graph) + len(pending)
            for name in pending:
                _progress.report("Reading views", name, len(graph) + 1, total)
                view = _views.read_published(client, target, name, objects)
                graph[name] = set()
                if view.legacy:
                    legacy.add(name)
                    continue
                try:
                    graph[name] = _views.references(target, view.sql) & standard
                except QueryRejectedError:
                    warnings[name] = ["its dependencies could not be read from the published SQL"]
                found |= graph[name]
            pending = sorted(found - set(graph))
        if unknown := [name for name in wanted if name in legacy]:
            raise UnknownViewError(unknown, _views.PUBLISHED)
        checked: dict[str, ViewCheck] = {}
        to_try = sorted(set(graph) - legacy)
        for position, name in enumerate(to_try, 1):
            _progress.report("Checking views", name, position, len(to_try))
            text = _views.read_text(target, objects[name].raw_name)
            checked[name] = as_check(name, _views.dry_run(client, target, name, text))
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
    dipendono passano dalla prova, ma tra gli esiti non ci sono. Se le colonne di un file non sono
    quelle che BigQuery riporta per la vista pubblicata, l'esito dice quali, e un avviso distingue
    due casi: il file le cambierebbe, oppure il SQL è uguale e sono le colonne riportate a non
    essere aggiornate.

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
    target = _views.target_of(resolved)
    check = _check_published if published else _check_files
    results = check(resolved, target, _views.unique_names(names))
    _views.log_outcomes("views.checked", target, results)
    return results


# --- Confronto -------------------------------------------------------------------------------


def _edited(file: ViewFile, view: Published) -> Edited:
    """Che cosa è cambiato dall'ultima pubblicazione, per un file diverso dal pubblicato."""
    state = _views.marker_state(view)
    if state == "unmarked":
        return "unknown"
    if state == "managed":
        return "file"
    return "published" if view.marker == _views.fingerprint(file.sql, file.description) else "both"


def _compare(name: str, path: Path, view: Published | None) -> ViewDiff:
    """Confronta un file con la vista pubblicata, se c'è.

    L'uguaglianza viene prima della validità: una vista appena importata è uguale anche se il
    controllo locale non sa leggerne il SQL.
    """
    changed: list[DiffPart] = []
    try:
        file = read_view_file(path)
        if view is not None:
            changed = _views.changed_parts(file, view)
            if not changed:
                return ViewDiff(name, "equal")
        _sql.check_read_only(file.sql)
    except (ViewFileError, QueryRejectedError) as exc:
        return ViewDiff(name, "conflict", reason=exc.reason)
    if view is None:
        return ViewDiff(name, "only_in_file")
    diff = _views.unified_diff(name, changed, file, view)
    return ViewDiff(name, "different", tuple(changed), diff=diff, edited=_edited(file, view))


def diff_views(resolved: ResolvedProfile, names: Sequence[str] = ()) -> list[ViewDiff]:
    """Confronta i file del repository con le viste pubblicate nel dataset personalizzato.

    Per una vista diversa dice anche che cosa è cambiato dall'ultima pubblicazione fatta con lo
    strumento. Le viste materializzate e quelle in SQL legacy senza un file non sono tra gli esiti.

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
    target = _views.target_of(resolved)
    wanted = _views.unique_names(names)
    paths = _paths(target)
    client = auth.bigquery_client(resolved)
    try:
        objects = _views.list_objects(client, target)
        published: dict[str, Published] = {}
        to_read = [
            name for name in sorted(_views.standard_views(objects)) if not wanted or name in wanted
        ]
        for position, name in enumerate(to_read, 1):
            _progress.report("Reading views", name, position, len(to_read))
            published[name] = _views.read_published(client, target, name, objects)
    finally:
        client.close()
    unmanaged = {n for n, view in published.items() if not view.legacy and n not in paths}
    if unknown := [name for name in wanted if name not in paths and name not in unmanaged]:
        raise UnknownViewError(unknown, f"{_views.FILE} or {_views.PUBLISHED}")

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
    _views.log_outcomes("views.diffed", target, results)
    return results
