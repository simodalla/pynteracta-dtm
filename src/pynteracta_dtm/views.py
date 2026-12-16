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
import unicodedata
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal

import structlog
from google.cloud.bigquery import DatasetReference, TableReference

from pynteracta_dtm import auth
from pynteracta_dtm._bigquery import READ_RETRY, READ_TIMEOUT, bigquery_errors
from pynteracta_dtm._files import atomic
from pynteracta_dtm.content import (
    VIEW_SUFFIX,
    VIEWS_DIR,
    is_view_name,
    published_sql,
    read_view_file,
    render_view_file,
    same_text,
)
from pynteracta_dtm.exceptions import (
    BigQueryError,
    ConfigurationError,
    UnknownViewError,
    ViewFileError,
)

if TYPE_CHECKING:
    from pynteracta_dtm.config import ResolvedProfile

__all__ = [
    "PullOutcome",
    "PullResult",
    "pull_views",
    "to_json",
]

type PullOutcome = Literal["written", "unchanged", "different", "replaced", "skipped"]
"""Esito dell'importazione di una vista."""

_VIEW = "VIEW"
_MATERIALIZED_VIEW = "MATERIALIZED_VIEW"
_PUBLISHED = "published standard view"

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


def to_json(result: PullResult) -> dict[str, Any]:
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


def _objects(client: Any, target: _Target) -> dict[str, str]:
    """Gli oggetti del dataset personalizzato: tipo per nome, in ordine di nome."""
    with bigquery_errors(target.place):
        items = list(client.list_tables(target.reference, retry=READ_RETRY, timeout=READ_TIMEOUT))
    return dict(sorted((str(item.table_id), str(item.table_type)) for item in items))


def _published(client: Any, target: _Target, name: str) -> _Published:
    """Il SQL e la descrizione di una vista.

    Il dialetto si legge da qui e non dall'elenco: se l'elenco non lo riporta, la libreria lo dà
    per SQL legacy.
    """
    where = f"view '{name}' in {target.place}"
    with bigquery_errors(where):
        table = client.get_table(
            TableReference(target.reference, name), retry=READ_RETRY, timeout=READ_TIMEOUT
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
        if unknown := [name for name in wanted if objects.get(name) != _VIEW]:
            raise UnknownViewError(unknown, _PUBLISHED)
        for name in [n for n in objects if not wanted or n in wanted]:
            if objects[name] == _MATERIALIZED_VIEW:
                skipped[name] = "it is a materialized view"
            elif objects[name] == _VIEW:
                view = _published(client, target, name)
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
