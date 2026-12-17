# SPDX-License-Identifier: Apache-2.0
"""Pubblicazione delle viste personalizzate nel dataset personalizzato (spec 07).

È il solo modulo del pacchetto che scrive su BigQuery. :func:`plan_views` confronta i file del
repository dei contenuti con ciò che è pubblicato e dice che cosa accadrebbe, con sole letture.

Ogni vista pubblicata porta un'etichetta BigQuery con l'impronta del suo SQL e della sua
descrizione. Così lo strumento riconosce ciò che ha pubblicato e non sostituisce da sé una vista
pubblicata in altro modo o modificata a mano.

Viste non valide e rifiuti sono esiti del piano, non errori. Nessuna funzione chiede conferme,
scrive sullo standard output o legge lo standard input. I log riportano nomi delle viste,
conteggi, byte ed esiti: mai il testo SQL, le descrizioni, i nomi delle colonne o i motivi di
BigQuery.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING, Literal

import structlog

from pynteracta_dtm import _views, auth
from pynteracta_dtm.exceptions import DeployOptionError, UnknownViewError

if TYPE_CHECKING:
    from pynteracta_dtm._views import DryRun, Objects, Published, Target
    from pynteracta_dtm.config import ResolvedProfile
    from pynteracta_dtm.content import ViewFile
    from pynteracta_dtm.views import CheckStep, DiffPart

__all__ = [
    "ColumnChanges",
    "DeployAction",
    "DeployOutcome",
    "DeployPlan",
    "ViewDeploy",
    "plan_views",
]

type DeployAction = Literal["create", "replace", "mark", "unchanged", "invalid", "refused"]
"""Che cosa prevede il piano per una vista."""

type DeployOutcome = Literal[
    "created",
    "replaced",
    "marked",
    "unchanged",
    "invalid",
    "refused",
    "failed",
    "uncertain",
    "not_attempted",
]
"""Come è andata la pubblicazione di una vista."""

_WRITES = frozenset({"create", "replace", "mark"})
_BLOCKING = frozenset({"invalid", "refused"})

_log = structlog.get_logger("pynteracta_dtm.deploy")


@dataclass(frozen=True, slots=True)
class ColumnChanges:
    """Le colonne che cambiano rispetto alla vista pubblicata; quelle annidate con il percorso.

    Attributes:
        removed: le colonne che non ci sono più.
        added: le colonne nuove.
        retyped: per ogni colonna con il tipo cambiato, nome, tipo pubblicato e tipo nuovo.
    """

    removed: tuple[str, ...] = ()
    added: tuple[str, ...] = ()
    retyped: tuple[tuple[str, str, str], ...] = ()


@dataclass(frozen=True, slots=True)
class ViewDeploy:
    """Che cosa accadrà, o è accaduto, a una vista.

    Attributes:
        name: il nome della vista.
        action: ``create``, ``replace``, ``mark`` (si scrive solo il contrassegno), ``unchanged``,
            ``invalid`` (il file non passa il controllo) o ``refused`` (la pubblicazione toccherebbe
            qualcosa da proteggere).
        outcome: come è andata; ``None`` in un piano, perché nulla è stato scritto.
        recheck: se BigQuery per ora rifiuta la vista, ma il piano crea o sostituisce una vista da
            cui dipende: si riprova prima di pubblicarla.
        step: per una vista non valida, il passo che l'ha rifiutata.
        reason: perché non è valida, è rifiutata, non è stata scritta o è da riprovare.
        found: dopo una scrittura dall'esito incerto, che cosa dà la rilettura: ``published`` se la
            nuova versione c'è, ``unknown`` se non si sa.
        changed: per una vista pubblicata, cosa è diverso: ``sql``, ``description`` o tutte e due.
        diff: le differenze in formato unificato, dal pubblicato al file; per una vista da creare il
            testo intero.
        columns: le colonne che cambiano; ``None`` se non cambiano o non si conoscono.
        estimated_bytes: i byte che leggerebbe, dalla prova a secco.
        over_limit: se la stima supera il tetto ai byte del profilo; non blocca.
        depends_on: le altre viste del dataset personalizzato che il suo SQL cita.
        warnings: che cosa conviene sapere prima di pubblicarla.
    """

    name: str
    action: DeployAction
    outcome: DeployOutcome | None = None
    recheck: bool = False
    step: CheckStep | None = None
    reason: str | None = field(default=None, repr=False)
    found: Literal["published", "unknown"] | None = None
    changed: tuple[DiffPart, ...] = ()
    diff: str | None = field(default=None, repr=False)
    columns: ColumnChanges | None = None
    estimated_bytes: int | None = None
    over_limit: bool = False
    depends_on: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class _Content:
    """Ciò che il piano scriverebbe per una vista: il file e la risorsa letta da BigQuery."""

    file: ViewFile
    published: Published | None


@dataclass(frozen=True, slots=True)
class DeployPlan:
    """Che cosa accadrebbe pubblicando i file, deciso prima di ogni scrittura.

    Attributes:
        project: il progetto del profilo.
        dataset: il dataset personalizzato.
        views: le viste considerate, nell'ordine in cui si pubblicherebbero.
    """

    project: str
    dataset: str
    views: tuple[ViewDeploy, ...]
    _contents: Mapping[str, _Content] = field(default_factory=dict, repr=False, compare=False)

    @property
    def publishable(self) -> bool:
        """Se nessuna vista è non valida o rifiutata: altrimenti non si pubblica nulla."""
        return not any(view.action in _BLOCKING for view in self.views)

    @property
    def empty(self) -> bool:
        """Se non c'è niente da scrivere, né da correggere."""
        return all(view.action == "unchanged" for view in self.views)


# --- Piano -----------------------------------------------------------------------------------


def _conflict(name: str, objects: Objects, published: Published | None) -> str | None:
    """Perché il nome non è quello di una vista standard; nessuna opzione lo supera."""
    if name in objects and published is None:
        return f"the published object with this name is a {objects[name].kind}"
    if published is not None and published.legacy:
        return "the published view is written in legacy SQL"
    return None


def _protected(published: Published, *, adopt: bool, force: bool) -> str | None:
    """Perché una vista diversa dal file non si sostituisce senza chiederlo per nome."""
    state = _views.marker_state(published)
    if state == "unmarked" and not adopt:
        return (
            "the published view was not published by pynteracta-dtm and differs from the file: "
            "compare them with 'views diff', then give its name with --adopt to replace it"
        )
    if state == "edited" and not force:
        return (
            "the published view was changed by hand after the last deploy and differs from the "
            "file: compare them with 'views diff', then import it with 'views pull' or give its "
            "name with --force to replace it"
        )
    return None


def _column_changes(published: Published | None, tried: DryRun) -> ColumnChanges | None:
    if published is None or published.table is None:
        return None
    changes = _views.column_changes(published.table.schema, tried.schema)
    return None if changes is None else ColumnChanges(*changes)


def _unpublished() -> _views.Published:
    """Una vista vuota, da cui confrontare il testo di una da creare."""
    return _views.Published(sql="", description=None, legacy=False)


@dataclass(frozen=True, slots=True)
class _Planner:
    """Gli elementi comuni al piano di ogni vista."""

    target: Target
    objects: Objects
    files: dict[str, ViewFile]
    invalid: dict[str, str]
    read: Callable[[str], Published]
    try_file: Callable[[str], DryRun]
    adopt: bool
    force: bool

    def plan(self, name: str) -> ViewDeploy:
        """Che cosa accadrebbe a una vista."""
        published = self.read(name) if name in _views.standard_views(self.objects) else None
        conflict = _conflict(name, self.objects, published)
        file = self.files.get(name)
        if file is None:
            notes = (conflict,) if conflict else ()
            return ViewDeploy(
                name, "invalid", step="local", reason=self.invalid[name], warnings=notes
            )
        if conflict:
            return ViewDeploy(name, "refused", reason=conflict)
        if published is None:
            parts: list[DiffPart] = ["sql", "description"] if file.description else ["sql"]
            diff = _views.unified_diff(name, parts, file, _unpublished())
            return self._checked(ViewDeploy(name, "create", diff=diff), None)
        changed = _views.changed_parts(file, published)
        if not changed:
            managed = _views.marker_state(published) == "managed"
            return ViewDeploy(name, "unchanged" if managed else "mark")
        diff = _views.unified_diff(name, changed, file, published)
        view = ViewDeploy(name, "replace", changed=tuple(changed), diff=diff)
        return self._checked(view, published)

    def _checked(self, view: ViewDeploy, published: Published | None) -> ViewDeploy:
        """La vista da creare o sostituire dopo il controllo del file, che viene prima dei
        rifiuti: così chi legge vede tutti i problemi insieme.
        """
        protected = (
            None if published is None else _protected(published, adopt=self.adopt, force=self.force)
        )
        notes = (protected,) if protected else ()
        if reason := self.invalid.get(view.name):
            return replace(view, action="invalid", step="local", reason=reason, warnings=notes)
        tried = self.try_file(view.name)
        if tried.reason is not None:
            return replace(
                view, action="invalid", step="dry_run", reason=tried.reason, warnings=notes
            )
        view = replace(
            view,
            columns=_column_changes(published, tried),
            estimated_bytes=tried.estimated_bytes,
            over_limit=tried.over_limit,
        )
        return replace(view, action="refused", reason=protected) if protected else view


def _log_views(event: str, dataset: str, views: Sequence[ViewDeploy], key: str) -> None:
    """Un evento con i conteggi e, al livello di dettaglio, uno per vista."""
    for view in views:
        _log.debug(f"{event}.view", view=view.name, **{key: getattr(view, key)})
    counts = Counter(str(getattr(view, key)) for view in views)
    _log.info(event, dataset=dataset, count=len(views), **counts)


def plan_views(
    resolved: ResolvedProfile,
    names: Sequence[str] = (),
    *,
    adopt: bool = False,
    force: bool = False,
) -> DeployPlan:
    """Decide che cosa accadrebbe pubblicando i file, senza scrivere nulla.

    Legge i file e i metadati del dataset personalizzato e controlla con una prova a secco, senza
    costi, ogni vista da creare o sostituire. Le viste pubblicate senza file non si toccano.

    Args:
        resolved: il profilo risolto; servono ``project``, ``custom_dataset`` e ``content_dir``.
        names: le viste da pubblicare; nessun nome considera tutti i file.
        adopt: sostituisce le viste nominate anche se non hanno il contrassegno dello strumento.
        force: sostituisce le viste nominate anche se sono state modificate a mano.

    Returns:
        Il piano. Una vista non valida o rifiutata è un esito, e rende il piano non pubblicabile.

    Raises:
        DeployOptionError: ``adopt`` o ``force`` senza nomi.
        ConfigurationError: campo mancante o cartella del repository assente.
        UnknownViewError: un nome non ha un file, prima di ogni richiesta.
        AuthenticationError: sessione Google assente o rifiutata.
        BigQueryError: errore di BigQuery o della rete diverso dal rifiuto del SQL di una vista.
    """
    if (adopt or force) and not names:
        raise DeployOptionError("--adopt and --force need the names of the views to replace")
    target = _views.target_of(resolved)
    wanted = _views.unique_names(names)
    paths = _views.view_paths(target)
    if unknown := [name for name in wanted if name not in paths]:
        raise UnknownViewError(unknown, _views.FILE)
    files, invalid = _views.load_files(paths)
    invalid |= _views.refused_sql(files)
    references = {
        name: _views.references(target, file.sql)
        for name, file in files.items()
        if name not in invalid
    }
    invalid |= _views.cycles({name: found & set(paths) for name, found in references.items()})
    client = auth.bigquery_client(resolved)
    try:
        objects = _views.list_objects(client, target)
        read = _views.published_reader(client, target, objects)

        def try_file(name: str) -> DryRun:
            text = _views.definition_text(files[name])
            return _views.dry_run(client, target, name, text, definition=True)

        planner = _Planner(target, objects, files, invalid, read, try_file, adopt, force)
        views = [planner.plan(name) for name in sorted(wanted or paths)]
        standard = _views.standard_views(objects)
        contents = {
            view.name: _Content(
                files[view.name], read(view.name) if view.name in standard else None
            )
            for view in views
            if view.action in _WRITES
        }
    finally:
        client.close()
    _log_views("views.planned", target.dataset, views, "action")
    return DeployPlan(target.project, target.dataset, tuple(views), contents)
