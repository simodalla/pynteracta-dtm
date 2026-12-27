# SPDX-License-Identifier: Apache-2.0
"""Pubblicazione delle viste personalizzate nel dataset personalizzato (spec 07).

È il solo modulo del pacchetto che scrive su BigQuery. :func:`plan_views` confronta i file del
repository dei contenuti con ciò che è pubblicato e dice che cosa accadrebbe, con sole letture;
:func:`deploy_views` pubblica un piano. Chi chiama decide se farlo.

Le sole scritture sono la creazione e l'aggiornamento di una vista che ha un file, nel dataset
personalizzato. Ognuna si invia una volta sola: al primo errore la pubblicazione si ferma, e
l'eccezione porta con sé il resoconto di ciò che è stato fatto.

Ogni vista pubblicata porta un'etichetta BigQuery con l'impronta del suo SQL e della sua
descrizione. Così lo strumento riconosce ciò che ha pubblicato e non sostituisce da sé una vista
pubblicata in altro modo o modificata a mano.

BigQuery registra le colonne di una vista quando la si salva, e non le ricalcola se cambia ciò
che la vista legge. Il piano dice quali viste uguali al file hanno le colonne non aggiornate
(``stale_schema``); con ``refresh`` e i loro nomi si riscrivono, uguali al file, per farle
ricalcolare. Lo stesso si dice, dopo la pubblicazione, delle viste a valle, che non si scrivono mai.

Viste non valide e rifiuti sono esiti del piano, non errori. Nessuna funzione chiede conferme,
scrive sullo standard output o legge lo standard input. I log riportano nomi delle viste,
conteggi, byte ed esiti, e quante viste hanno le colonne non aggiornate: mai il testo SQL, le
descrizioni, i nomi delle colonne o i motivi di BigQuery.
"""

from __future__ import annotations

import copy
import dataclasses
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING, Any, Literal

import structlog
from google.cloud.bigquery import SchemaField, Table, TableReference

from pynteracta_dtm import _progress, _views, auth
from pynteracta_dtm._bigquery import WRITE_TIMEOUT, write_failure
from pynteracta_dtm._views import ColumnChanges
from pynteracta_dtm.content import same_text
from pynteracta_dtm.exceptions import (
    AuthenticationError,
    BigQueryError,
    DeployOptionError,
    DeployPlanError,
    DeployStoppedError,
    DtmError,
    QueryRejectedError,
    UncertainWriteError,
    UnknownViewError,
)
from pynteracta_dtm.views import as_check

if TYPE_CHECKING:
    from pynteracta_dtm._views import DryRun, Objects, Published, Target
    from pynteracta_dtm.config import ResolvedProfile
    from pynteracta_dtm.content import ViewFile
    from pynteracta_dtm.views import CheckStep, DiffPart, ViewCheck

__all__ = [
    "ColumnChanges",
    "DeployAction",
    "DeployOutcome",
    "DeployPlan",
    "DeployReport",
    "DeployStop",
    "ViewDeploy",
    "deploy_views",
    "plan_views",
    "to_json",
]

type DeployAction = Literal[
    "create", "replace", "refresh", "mark", "unchanged", "invalid", "refused"
]
"""Che cosa prevede il piano per una vista."""

type DeployOutcome = Literal[
    "created",
    "replaced",
    "refreshed",
    "stale",
    "marked",
    "unchanged",
    "invalid",
    "refused",
    "failed",
    "uncertain",
    "not_attempted",
]
"""Come è andata la pubblicazione di una vista."""

type DeployStop = Literal[
    "invalid", "refused", "failed", "uncertain", "session", "bigquery", "interrupted"
]
"""Perché la pubblicazione si è fermata."""

_DONE: dict[str, DeployOutcome] = {
    "create": "created",
    "replace": "replaced",
    "refresh": "refreshed",
    "mark": "marked",
}
_CHANGES = frozenset({"create", "replace"})
# Aggiornare le colonne è una scrittura, ma non cambia ciò che le altre viste vedono.
_WRITES = _CHANGES | {"refresh", "mark"}
_BLOCKING = frozenset({"invalid", "refused"})

_COLUMNS_LATER = "the columns that change will be known only when it is checked again"
_STILL_STALE = (
    "BigQuery did not update its columns after the write: save the view again from the BigQuery "
    "console"
)
_NOT_CHECKED_AGAIN = (
    "its columns were not checked again after the write: check them with 'views check'"
)

_log = structlog.get_logger("pynteracta_dtm.deploy")


@dataclass(frozen=True, slots=True)
class ViewDeploy:
    """Che cosa accadrà, o è accaduto, a una vista.

    Attributes:
        name: il nome della vista.
        action: ``create``, ``replace``, ``refresh`` (la vista si riscrive, uguale al file, per
            far aggiornare le colonne che BigQuery riporta), ``mark`` (si scrive solo il
            contrassegno), ``unchanged``, ``invalid`` (il file non passa il controllo) o ``refused``
            (la pubblicazione toccherebbe qualcosa da proteggere).
        outcome: come è andata; ``None`` in un piano, perché nulla è stato scritto. Per una vista
            da aggiornare è ``refreshed``, oppure ``stale`` se dopo la scrittura BigQuery riporta
            ancora colonne diverse da quelle attese: non è un errore, e la scrittura non si ripete.
        recheck: se BigQuery per ora rifiuta la vista, ma il piano crea o sostituisce una vista da
            cui dipende: si riprova prima di pubblicarla.
        step: per una vista non valida, il passo che l'ha rifiutata.
        reason: perché non è valida, è rifiutata, non è stata scritta o è da riprovare.
        found: dopo una scrittura dall'esito incerto, che cosa dà la rilettura: ``published`` se la
            nuova versione c'è, ``unknown`` se non si sa.
        changed: per una vista pubblicata, cosa è diverso: ``sql``, ``description`` o tutte e due.
        diff: le differenze in formato unificato, dal pubblicato al file; per una vista da creare il
            testo intero.
        columns: le colonne che cambiano, oppure quelle non aggiornate; ``None`` se sono uguali a
            quelle che BigQuery riporta o non si conoscono.
        stale_schema: se le colonne sono non aggiornate: il SQL del file è uguale a quello
            pubblicato, la vista restituisce già le colonne nuove e BigQuery riporta ancora le
            vecchie. Dopo l'aggiornamento è ``False`` se la rilettura dà le colonne attese, ``True``
            se dà ancora le altre e ``None`` se la rilettura non è riuscita.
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
    stale_schema: bool | None = False
    estimated_bytes: int | None = None
    over_limit: bool = False
    depends_on: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class _Content:
    """Ciò che il piano scriverebbe per una vista.

    Attributes:
        file: il file letto, che non si rilegge.
        published: la vista pubblicata, con la risorsa letta da BigQuery; ``None`` se non c'è.
        after: le viste che il piano crea o sostituisce e da cui questa dipende.
        schema: per una vista da aggiornare, le colonne della prova a secco: quelle che BigQuery
            deve riportare dopo la scrittura.
    """

    file: ViewFile
    published: Published | None
    after: frozenset[str]
    schema: tuple[SchemaField, ...] = ()


@dataclass(frozen=True, slots=True)
class _Reader:
    """Una vista a valle.

    Attributes:
        raw_name: il nome come lo dà BigQuery.
        uses: le viste da sostituire o da aggiornare da cui dipende.
        schema: le colonne che BigQuery ne riporta, lette con il piano.
        has_file: se nel repository c'è il suo file.
    """

    raw_name: str
    uses: frozenset[str]
    schema: tuple[SchemaField, ...] = ()
    has_file: bool = False


@dataclass(frozen=True, slots=True)
class DeployPlan:
    """Che cosa accadrebbe pubblicando i file, deciso prima di ogni scrittura.

    Attributes:
        project: il progetto del profilo.
        dataset: il dataset personalizzato.
        views: le viste considerate, nell'ordine in cui si pubblicherebbero: ognuna dopo quelle da
            cui dipende, e a parità in ordine di nome.
        downstream: le viste standard pubblicate che dipendono, anche tramite altre, da una da
            sostituire o da aggiornare, e che il piano non crea o sostituisce: potrebbero smettere
            di funzionare, o avere le colonne non aggiornate.
        warnings: le viste pubblicate di cui non si sa se dipendono da una da sostituire o da
            aggiornare.
    """

    project: str
    dataset: str
    views: tuple[ViewDeploy, ...]
    downstream: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()
    _contents: Mapping[str, _Content] = field(default_factory=dict, repr=False, compare=False)
    _readers: Mapping[str, _Reader] = field(default_factory=dict, repr=False, compare=False)

    @property
    def publishable(self) -> bool:
        """Se nessuna vista è non valida o rifiutata: altrimenti non si pubblica nulla."""
        return not any(view.action in _BLOCKING for view in self.views)

    @property
    def empty(self) -> bool:
        """Se non c'è niente da scrivere, né da correggere."""
        return all(view.action == "unchanged" for view in self.views)


@dataclass(frozen=True, slots=True)
class DeployReport:
    """Che cosa è stato pubblicato.

    Attributes:
        views: le viste del piano, nello stesso ordine, ognuna con il suo esito.
        downstream: l'esito della prova a secco delle viste che dipendono da quelle sostituite o
            aggiornate; una non valida non annulla la pubblicazione. Per una valida dice anche se
            BigQuery ne riporta colonne diverse da quelle che restituisce: lo strumento non la
            scrive, e l'avviso indica il comando solo se la vista ha un file.
        stopped: perché la pubblicazione si è fermata prima della fine; ``None`` se è completa.
        downstream_error: perché alcune viste a valle non sono state provate: ``session`` o
            ``bigquery``; ``None`` se lo sono state tutte.
        warnings: gli avvisi del piano, e le viste a valle non provate.
    """

    views: tuple[ViewDeploy, ...]
    downstream: tuple[ViewCheck, ...] = ()
    stopped: DeployStop | None = None
    downstream_error: Literal["session", "bigquery"] | None = None
    warnings: tuple[str, ...] = ()


def _view_json(view: ViewDeploy) -> dict[str, Any]:
    values = dataclasses.asdict(view)
    values["columns"] = _views.columns_json(view.columns)
    return {key: list(v) if isinstance(v, tuple) else v for key, v in values.items()}


def to_json(result: DeployPlan | DeployReport) -> dict[str, Any]:
    """Un piano o un resoconto come dizionario adatto a ``json.dumps``.

    Le viste, e le viste a valle, hanno le stesse chiavi in tutti e due; in un piano gli esiti
    sono ``None``, e delle viste a valle si sa solo il nome.
    """
    data: dict[str, Any] = {"views": [_view_json(view) for view in result.views]}
    if isinstance(result, DeployPlan):
        data["downstream"] = [
            {
                "name": name,
                "outcome": None,
                "reason": None,
                "columns": None,
                "stale_schema": None,
                "warnings": [],
            }
            for name in result.downstream
        ]
    else:
        data["downstream"] = [
            {
                "name": view.name,
                "outcome": view.outcome,
                "reason": view.reason,
                "columns": _views.columns_json(view.columns),
                "stale_schema": view.stale_schema,
                "warnings": list(view.warnings),
            }
            for view in result.downstream
        ]
        data |= {"stopped": result.stopped, "downstream_error": result.downstream_error}
    return {**data, "warnings": list(result.warnings)}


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


def _only_marked(published: Published, *, adopt: bool, force: bool) -> str | None:
    """Perché di una vista uguale al file si scrive solo il contrassegno, e non si aggiornano le
    colonne, senza chiederlo per nome come per una sostituzione.
    """
    state = _views.marker_state(published)
    if state == "unmarked" and not adopt:
        return (
            "only its mark is written, because it was not published by pynteracta-dtm: to update "
            "its columns give its name with --adopt too"
        )
    if state == "edited" and not force:
        return (
            "only its mark is written, because it was changed by hand after the last deploy: to "
            "update its columns give its name with --force too"
        )
    return None


def _unpublished() -> _views.Published:
    """Una vista vuota, da cui confrontare il testo di una da creare."""
    return _views.Published(sql="", description=None, legacy=False)


@dataclass(frozen=True, slots=True)
class _Dependencies:
    """Chi usa chi dopo la pubblicazione: il SQL dei file considerati e quello delle altre viste.

    Attributes:
        direct: per ogni vista, quelle che cita.
        upstream: per ogni vista, quelle da cui dipende, anche tramite altre.
        unknown: perché non si conoscono le dipendenze di alcune viste pubblicate.
    """

    direct: _views.Graph
    upstream: dict[str, set[str]]
    unknown: dict[str, str]


def _dependencies(
    target: Target,
    read: Callable[[str], Published],
    standard: set[str],
    files: _views.Graph,
    considered: Sequence[str],
) -> _Dependencies:
    """Le dipendenze delle viste considerate, con i riferimenti dei loro ``files``, e delle altre.

    È ciò che BigQuery avrà dopo la pubblicazione. I nomi sono quelli delle viste pubblicate o
    considerate.
    """
    known = standard | set(considered)
    graph: _views.Graph = {name: files.get(name, set()) & known for name in considered}
    unknown: dict[str, str] = {}
    others = sorted(standard - (set(considered) & set(files)))
    for position, name in enumerate(others, 1):
        _progress.report("Reading views", name, position, len(others))
        view = read(name)
        if view.legacy:
            unknown[name] = "it is written in legacy SQL"
            continue
        try:
            graph[name] = _views.references(target, view.sql) & known
        except QueryRejectedError:
            unknown[name] = "its published SQL could not be analysed"
    return _Dependencies(graph, {name: _views.reachable(graph, name) for name in graph}, unknown)


def _ordered(names: Sequence[str], upstream: Mapping[str, set[str]]) -> list[str]:
    """Le viste dopo quelle da cui dipendono; tra quelle pronte, la prima per nome.

    Le viste di un ciclo, che non si pubblicano, escono in ordine di nome.
    """
    left = sorted(names)
    found: list[str] = []
    while left:
        ready = (name for name in left if not upstream.get(name, set()) & (set(left) - {name}))
        name = next(ready, left[0])
        left.remove(name)
        found.append(name)
    return found


@dataclass(frozen=True, slots=True)
class _Planner:
    """Gli elementi comuni al piano di ogni vista.

    Le viste si danno nell'ordine di pubblicazione: ``written`` raccoglie quelle da creare o
    sostituire, che chi viene dopo non può ancora vedere; ``schemas`` le colonne della prova a
    secco di quelle da aggiornare.
    """

    target: Target
    objects: Objects
    files: dict[str, ViewFile]
    invalid: dict[str, str]
    read: Callable[[str], Published]
    try_file: Callable[[str], DryRun]
    dependencies: _Dependencies
    considered: frozenset[str]
    adopt: bool
    force: bool
    refresh: bool
    written: set[str] = field(default_factory=set)
    schemas: dict[str, tuple[SchemaField, ...]] = field(default_factory=dict)

    def plan(self, name: str) -> ViewDeploy:
        """Che cosa accadrebbe a una vista, con dipendenze e avvisi."""
        view = self._action(name)
        if view.action in _CHANGES:
            self.written.add(name)
        return replace(
            view,
            depends_on=tuple(sorted(self.dependencies.direct.get(name, set()))),
            warnings=(*view.warnings, *self._upstream_warnings(name)),
        )

    def _upstream_warnings(self, name: str) -> list[str]:
        """Le viste da cui ``name`` dipende che il piano non considera e che non sono come il file,
        e quelle di cui non si conoscono le dipendenze.
        """
        warnings = []
        for other in sorted(self.dependencies.upstream.get(name, set()) - {name}):
            file = self.files.get(other)
            if other in self.dependencies.unknown:
                warnings.append(f"the dependencies of '{other}', which it uses, are not known")
            elif (
                other not in self.considered
                and file is not None
                and not same_text(file.sql, self.read(other).sql)
            ):
                warnings.append(
                    f"it depends on '{other}', whose file differs from the published view and is "
                    "not in this plan: the published one is used"
                )
        return warnings

    def _action(self, name: str) -> ViewDeploy:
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
            return self._equal(ViewDeploy(name, "unchanged" if managed else "mark"), published)
        diff = _views.unified_diff(name, changed, file, published)
        view = ViewDeploy(name, "replace", changed=tuple(changed), diff=diff)
        return self._checked(view, published)

    def _equal(self, view: ViewDeploy, published: Published) -> ViewDeploy:
        """La vista uguale al file, con le colonne non aggiornate se ne ha.

        La prova a secco serve solo a confrontare le colonne e non cambia l'azione: dire che una
        vista invariata è rotta spetta al controllo. Un file che non passa il controllo locale non
        si prova.
        """
        tried = None if view.name in self.invalid else self.try_file(view.name)
        if tried is None or tried.reason is not None or not tried.schema:
            return replace(view, warnings=(_views.COLUMNS_NOT_COMPARED,))
        view = self._compared(view, published, tried)
        if not (view.stale_schema and self.refresh):
            return self._warned(view)
        if only_marked := _only_marked(published, adopt=self.adopt, force=self.force):
            return replace(view, warnings=(only_marked,))
        return self._refreshed(view, tried)

    def _compared(self, view: ViewDeploy, published: Published | None, tried: DryRun) -> ViewDeploy:
        """La vista con le colonne della prova diverse da quelle riportate, e se sono non
        aggiornate.
        """
        columns, stale = _views.compared_columns(self.files[view.name].sql, published, tried)
        return replace(view, columns=columns, stale_schema=stale)

    def _warned(self, view: ViewDeploy) -> ViewDeploy:
        """La vista con l'avviso che indica il rimedio, se le sue colonne sono non aggiornate."""
        if not view.stale_schema or view.columns is None:
            return view
        warning = _views.columns_warning(view.name, view.columns, stale=True)
        return replace(view, warnings=(*view.warnings, warning))

    def _refreshed(self, view: ViewDeploy, tried: DryRun) -> ViewDeploy:
        """La vista da aggiornare: dopo la scrittura BigQuery deve riportare le colonne provate."""
        self.schemas[view.name] = tried.schema
        return replace(view, action="refresh")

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
        deferred = bool(self.dependencies.upstream.get(view.name, set()) & self.written)
        if tried.reason is not None and deferred and not protected:
            if published is not None:
                notes = (_COLUMNS_LATER,)
            return replace(view, recheck=True, reason=tried.reason, warnings=notes)
        if tried.reason is not None and not deferred:
            return replace(
                view, action="invalid", step="dry_run", reason=tried.reason, warnings=notes
            )
        view = replace(
            self._compared(view, published, tried),
            estimated_bytes=tried.estimated_bytes,
            over_limit=tried.over_limit,
        )
        if protected:
            return replace(self._warned(view), action="refused", reason=protected)
        if view.stale_schema and self.refresh:
            return self._refreshed(view, tried)
        return self._warned(view)


def _log_views(
    event: str,
    dataset: str,
    views: Sequence[ViewDeploy],
    key: str,
    *,
    downstream: Sequence[ViewCheck] = (),
    **values: str | None,
) -> None:
    """Un evento con i conteggi e, al livello di dettaglio, uno per vista.

    Delle colonne non aggiornate va nei log solo quante viste le hanno, a valle comprese.
    """
    for view in views:
        _log.debug(f"{event}.view", view=view.name, **{key: getattr(view, key)})
    counts = Counter(str(getattr(view, key)) for view in views)
    stale = {view.name for view in (*views, *downstream) if view.stale_schema}
    _log.info(
        event, dataset=dataset, count=len(views), **counts, stale_columns=len(stale), **values
    )


def plan_views(
    resolved: ResolvedProfile,
    names: Sequence[str] = (),
    *,
    adopt: bool = False,
    force: bool = False,
    refresh: bool = False,
) -> DeployPlan:
    """Decide che cosa accadrebbe pubblicando i file, senza scrivere nulla.

    Legge i file e i metadati del dataset personalizzato e controlla con una prova a secco, senza
    costi, ogni vista da creare o sostituire. Prova a secco anche le viste uguali al file, solo per
    confrontarne le colonne con quelle che BigQuery riporta: se non sono aggiornate la vista lo
    dice, con un avviso, e la sua azione non cambia. Le viste pubblicate senza file non si toccano.

    Args:
        resolved: il profilo risolto; servono ``project``, ``custom_dataset`` e ``content_dir``.
        names: le viste da pubblicare; nessun nome considera tutti i file.
        adopt: sostituisce le viste nominate anche se non hanno il contrassegno dello strumento.
        force: sostituisce le viste nominate anche se sono state modificate a mano.
        refresh: fa aggiornare le colonne che BigQuery riporta per le viste nominate che le hanno
            non aggiornate: l'azione è ``refresh``. Per una vista senza contrassegno o modificata a
            mano serve anche ``adopt`` o ``force``; senza, se ne scrive solo il contrassegno.

    Returns:
        Il piano. Una vista non valida o rifiutata è un esito, e rende il piano non pubblicabile.

    Raises:
        DeployOptionError: ``adopt``, ``force`` o ``refresh`` senza nomi, prima di ogni richiesta.
        ConfigurationError: campo mancante o cartella del repository assente.
        UnknownViewError: un nome non ha un file, prima di ogni richiesta.
        AuthenticationError: sessione Google assente o rifiutata.
        BigQueryError: errore di BigQuery o della rete diverso dal rifiuto del SQL di una vista.
    """
    if (adopt or force or refresh) and not names:
        raise DeployOptionError("--adopt, --force and --refresh need the names of the views")
    target = _views.target_of(resolved)
    wanted = _views.unique_names(names)
    paths = _views.view_paths(target)
    considered = wanted or list(paths)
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
        standard = _views.standard_views(objects)
        read = _views.published_reader(client, target, objects)

        def try_file(name: str) -> DryRun:
            text = _views.definition_text(files[name])
            return _views.dry_run(client, target, name, text, definition=True)

        dependencies = _dependencies(target, read, standard, references, considered)
        for name in considered:
            missing = references.get(name, set()) & set(paths) - set(objects) - set(considered)
            if missing:
                listed = ", ".join(f"'{other}'" for other in sorted(missing))
                invalid.setdefault(
                    name, f"it depends on {listed}, not published yet and not in this plan"
                )
        for name, reason in _views.cycles(dependencies.direct).items():
            invalid.setdefault(name, reason)
        planner = _Planner(
            target,
            objects,
            files,
            invalid,
            read,
            try_file,
            dependencies,
            frozenset(considered),
            adopt,
            force,
            refresh,
        )
        views: list[ViewDeploy] = []
        for position, name in enumerate(_ordered(considered, dependencies.upstream), 1):
            _progress.report("Checking views", name, position, len(considered))
            views.append(planner.plan(name))
        contents = {
            name: _Content(
                files[name],
                read(name) if name in standard else None,
                frozenset(dependencies.upstream.get(name, set()) & planner.written),
                planner.schemas.get(name, ()),
            )
            for name in (view.name for view in views if view.action in _WRITES)
        }
        # Sostituire o aggiornare una vista può lasciare indietro le colonne di chi la legge.
        touched = {view.name for view in views if view.action in {"replace", "refresh"}}
        readers = {
            name: _Reader(
                objects[name].raw_name,
                frozenset(dependencies.upstream[name] & touched),
                # La vista è già stata letta per il piano: nessuna richiesta in più.
                tuple(read(name).table.schema),
                name in paths,
            )
            for name in sorted(standard - planner.written)
            if dependencies.upstream.get(name, set()) & touched
        }
    finally:
        client.close()
    warnings = [
        f"it is not known whether '{name}' depends on a view to be replaced or refreshed: {reason}"
        for name, reason in dependencies.unknown.items()
        if touched and name not in planner.written
    ]
    _log_views("views.planned", target.dataset, views, "action")
    return DeployPlan(
        target.project,
        target.dataset,
        tuple(views),
        tuple(readers),
        tuple(warnings),
        contents,
        readers,
    )


# --- Pubblicazione ---------------------------------------------------------------------------


def _marked(labels: Mapping[str, str] | None, file: ViewFile) -> dict[str, str]:
    """Le etichette lette con il contrassegno del file; quelle di altri restano."""
    marker = _views.fingerprint(file.sql, file.description)
    return {**(labels or {}), _views.MARKER_LABEL: marker}


def _create(client: Any, target: Target, file: ViewFile) -> None:
    """Crea la vista di un file; se l'oggetto esiste BigQuery rifiuta."""
    table = Table(TableReference(target.reference, file.name))
    table.view_query = file.sql
    if file.description:
        table.description = file.description
    table.labels = _marked(None, file)
    client.create_table(table, exists_ok=False, retry=None, timeout=WRITE_TIMEOUT)


def _refresh_text(file: ViewFile, published: Published) -> str:
    """Il SQL da inviare perché BigQuery ricalcoli le colonne di una vista uguale al file.

    BigQuery le ricalcola solo se il testo ricevuto è diverso, carattere per carattere, da quello
    che ha. Il testo inviato resta uguale al file per il confronto delle viste, e quindi per il
    contrassegno: è il SQL del file, oppure, se è già quello pubblicato, lo stesso con uno spazio
    in coda. Due aggiornamenti di seguito alternano le due forme, e il testo non cresce.
    """
    current = str(published.table.view_query or "")
    return f"{file.sql} " if current == file.sql else file.sql


def _update(
    client: Any, file: ViewFile, published: Published, *, only_marker: bool, sql: str | None = None
) -> None:
    """Aggiorna sul posto la vista letta con il piano, inviando solo i campi che cambiano.

    La risorsa letta porta il suo ``etag``: se la vista è cambiata nel frattempo BigQuery rifiuta.
    ``sql`` è il testo da inviare al posto di quello del file, a cui è uguale per il confronto
    delle viste.
    """
    table = Table.from_api_repr(copy.deepcopy(published.table.to_api_repr()))
    fields = ["labels"]
    if not only_marker:
        table.view_query = file.sql if sql is None else sql
        table.description = file.description
        fields = ["view_query", "description", "labels"]
    table.labels = _marked(table.labels, file)
    client.update_table(table, fields, retry=None, timeout=WRITE_TIMEOUT)


class _Publisher:
    """Una pubblicazione in corso: gli esiti fino a qui e, se si è fermata, il motivo."""

    def __init__(self, client: Any, target: Target, plan: DeployPlan) -> None:
        self.client = client
        self.target = target
        self.plan = plan
        self.results: dict[str, ViewDeploy] = {}
        self.stopped: DeployStop | None = None
        self.sending: ViewDeploy | None = None
        self.downstream: dict[str, ViewCheck] = {}
        self.downstream_error: Literal["session", "bigquery"] | None = None
        self.warnings = list(plan.warnings)

    def run(self) -> None:
        """Pubblica le viste nell'ordine del piano e si ferma al primo problema.

        Anche un'interruzione da tastiera lascia un resoconto; se arriva durante una scrittura,
        l'esito di quella è incerto.
        """
        for view in self.plan.views:
            if view.action == "unchanged":
                self.results[view.name] = replace(view, outcome="unchanged")
        try:
            to_write = [view for view in self.plan.views if view.action in _WRITES]
            for position, view in enumerate(to_write, 1):
                if self.stopped is None:
                    _progress.report("Publishing", view.name, position, len(to_write))
                    self._publish(view)
        except KeyboardInterrupt as exc:
            if self.sending is None or self.sending.name in self.results:
                self.stopped = self.stopped or "interrupted"
            else:
                self._failed(self.sending, exc)
                self._log_write(self.sending)

    def views(self) -> tuple[ViewDeploy, ...]:
        """Le viste del piano con il loro esito; quelle senza esito non sono state tentate."""
        return tuple(
            self.results.get(view.name) or replace(view, outcome="not_attempted")
            for view in self.plan.views
        )

    def _changed(self) -> set[str]:
        """Le viste create o sostituite fino a qui."""
        done = {"created", "replaced"}
        return {name for name, view in self.results.items() if view.outcome in done}

    def _stop(self, why: DeployStop, view: ViewDeploy, outcome: DeployOutcome, reason: str) -> None:
        self.stopped = why
        self.results[view.name] = replace(view, outcome=outcome, reason=reason)

    def _publish(self, view: ViewDeploy) -> None:
        content = self.plan._contents[view.name]
        expected = content.schema
        if view.action != "mark" and content.after & self._changed():
            tried = self._try_again(view, content)
            if tried is None:
                return
            expected = tried.schema
            if view.action != "refresh":
                view = self._checked_again(view, content, tried)
        self.sending = view
        try:
            if content.published is None:
                _create(self.client, self.target, content.file)
            elif view.action == "refresh":
                text = _refresh_text(content.file, content.published)
                _update(self.client, content.file, content.published, only_marker=False, sql=text)
            else:
                only_marker = view.action == "mark"
                _update(self.client, content.file, content.published, only_marker=only_marker)
        except Exception as exc:
            self._failed(view, exc)
        else:
            self.results[view.name] = replace(view, outcome=_DONE[view.action])
        try:
            if self.results[view.name].outcome == "refreshed":
                self._verify(view, expected)
        finally:
            self._log_write(view)
            self.sending = None

    def _verify(self, view: ViewDeploy, expected: Sequence[SchemaField]) -> None:
        """Rilegge una volta le colonne di una vista appena aggiornata e dice se sono le attese.

        L'esito è già registrato: la scrittura è riuscita, e un'interruzione qui non la rende
        incerta. Se la lettura non riesce resta solo da ricontrollare.
        """
        done = replace(self.results[view.name], stale_schema=None)
        self.results[view.name] = done
        try:
            reported = self._reread(view).table.schema
        except DtmError:
            reported = ()
        if not reported or not expected:
            done = replace(done, warnings=(*done.warnings, _NOT_CHECKED_AGAIN))
        elif _views.column_changes(reported, expected) is None:
            done = replace(done, stale_schema=False)
        else:
            warnings = (*done.warnings, _STILL_STALE)
            done = replace(done, outcome="stale", stale_schema=True, warnings=warnings)
        self.results[view.name] = done

    def _log_write(self, view: ViewDeploy) -> None:
        _log.info(
            "views.write",
            dataset=self.target.dataset,
            view=view.name,
            action=view.action,
            outcome=self.results[view.name].outcome,
        )

    def _failed(self, view: ViewDeploy, exc: BaseException) -> None:
        """Ferma la pubblicazione dopo una scrittura in errore, che non si ritenta."""
        where = f"view '{view.name}' in {self.target.place}"
        failure = write_failure(exc, where, creating=view.action == "create")
        if failure.kind == "uncertain":
            view = replace(view, found=self._read_back(view))
        if failure.kind == "session":
            self._stop("session", view, "not_attempted", failure.reason)
        else:
            self._stop(failure.kind, view, failure.kind, failure.reason)

    def _read_back(self, view: ViewDeploy) -> Literal["published", "unknown"]:
        """Se BigQuery ha la nuova versione dopo una scrittura dall'esito incerto.

        È una lettura sola, e se non la trova non vuol dire che non arriverà: non si sa.
        """
        content = self.plan._contents[view.name]
        try:
            found = self._reread(view)
        except (DtmError, KeyboardInterrupt):
            return "unknown"
        marker = _views.fingerprint(content.file.sql, content.file.description)
        written = found.marker == marker and _views.marker_state(found) == "managed"
        if view.action == "refresh" and content.published is not None:
            # Il contrassegno può essere quello di prima: la nuova versione ha il testo inviato.
            text = _refresh_text(content.file, content.published)
            written = written and str(found.table.view_query or "") == text
        return "published" if written else "unknown"

    def _reread(self, view: ViewDeploy) -> Published:
        """La vista come è pubblicata adesso, con una lettura sola."""
        content = self.plan._contents[view.name]
        table = None if content.published is None else content.published.table
        raw_name = view.name if table is None else str(table.table_id)
        objects = {view.name: _views.Object(raw_name, _views.VIEW)}
        return _views.read_published(self.client, self.target, view.name, objects)

    def _try_again(self, view: ViewDeploy, content: _Content) -> DryRun | None:
        """La prova a secco della vista contro quelle appena pubblicate; ``None`` se ci si ferma."""
        text = _views.definition_text(content.file)
        try:
            tried = _views.dry_run(self.client, self.target, view.name, text, definition=True)
        except AuthenticationError as exc:
            self._stop("session", view, "not_attempted", str(exc))
            return None
        except BigQueryError as exc:
            self._stop("bigquery", view, "not_attempted", str(exc))
            return None
        if tried.reason is not None:
            self._stop("invalid", replace(view, step="dry_run"), "invalid", tried.reason)
            return None
        return tried

    def _checked_again(self, view: ViewDeploy, content: _Content, tried: DryRun) -> ViewDeploy:
        """La vista da creare o sostituire con ciò che dice la prova ripetuta."""
        return replace(
            view,
            reason=None,
            columns=_views.compared_columns(content.file.sql, content.published, tried)[0],
            estimated_bytes=tried.estimated_bytes,
            over_limit=tried.over_limit,
            warnings=tuple(text for text in view.warnings if text != _COLUMNS_LATER),
        )

    def check_downstream(self) -> None:
        """Prova a secco le viste che dipendono da quelle sostituite o aggiornate, anche dopo uno
        stop, e ne confronta le colonne con quelle che BigQuery riporta.

        Un errore qui non è un errore della pubblicazione, che è già avvenuta.
        """
        done = {"replaced", "refreshed", "stale"}
        touched = {name for name, view in self.results.items() if view.outcome in done}
        names = [name for name, found in self.plan._readers.items() if found.uses & touched]
        cause = "interrupted"
        try:
            for position, name in enumerate(names, 1):
                _progress.report("Checking dependent views", name, position, len(names))
                text = _views.read_text(self.target, self.plan._readers[name].raw_name)
                tried = _views.dry_run(self.client, self.target, name, text)
                self.downstream[name] = self._downstream(name, tried)
        except AuthenticationError as exc:
            self.downstream_error, cause = "session", str(exc)
        except BigQueryError as exc:
            self.downstream_error, cause = "bigquery", str(exc)
        except KeyboardInterrupt:
            self.stopped = self.stopped or "interrupted"
        if left := [f"'{name}'" for name in names if name not in self.downstream]:
            self.warnings.append(
                "these views, which depend on the replaced or refreshed ones, were not checked: "
                f"{', '.join(left)} ({cause})"
            )

    def _downstream(self, name: str, tried: DryRun) -> ViewCheck:
        """L'esito di una vista a valle, con le colonne non aggiornate se ne ha.

        Le colonne riportate sono quelle lette con il piano: scrivere una vista a monte non le
        cambia. Una vista che questa esecuzione ha appena aggiornato prende ciò che ha già detto
        la sua rilettura.
        """
        check = as_check(name, tried)
        reader = self.plan._readers[name]
        own = self.results.get(name)
        if check.outcome != "valid":
            return check
        if own is not None and own.outcome in {"refreshed", "stale"}:
            return replace(check, stale_schema=own.stale_schema)
        if not reader.schema or not tried.schema:
            return check
        columns = _views.changed_columns(reader.schema, tried.schema)
        if columns is None:
            return replace(check, stale_schema=False)
        warning = _views.columns_warning(name, columns, stale=True, has_file=reader.has_file)
        return replace(check, columns=columns, stale_schema=True, warnings=(warning,))

    def report(self) -> DeployReport:
        return DeployReport(
            self.views(),
            tuple(self.downstream.values()),
            self.stopped,
            self.downstream_error,
            tuple(self.warnings),
        )


_STOPPED: dict[DeployStop, str] = {
    "invalid": "a view is not valid after the publication of those it uses",
    "refused": "a published object changed after the plan and was not replaced",
    "failed": "BigQuery refused to write a view",
    "uncertain": "it is not known whether a view was written",
    "session": "the Google session is not valid any more",
    "bigquery": "a view could not be checked again",
    "interrupted": "interrupted",
}


def deploy_views(resolved: ResolvedProfile, plan: DeployPlan) -> DeployReport:
    """Pubblica un piano nel dataset personalizzato, senza chiedere conferme.

    Scrive, nell'ordine del piano, il contenuto letto per farlo: i file non si rileggono. Una vista
    che dipende da una appena creata o sostituita si prova di nuovo a secco prima di pubblicarla.
    Ogni scrittura si invia una volta sola; al primo problema ci si ferma, senza tornare indietro.
    Dopo la scrittura di una vista da aggiornare si rileggono una volta le colonne che BigQuery
    riporta: se non sono quelle attese l'esito è ``stale``, senza errori e senza altre scritture.
    Alla fine, anche se ci si è fermati, si provano a secco le viste che dipendono da quelle
    sostituite o aggiornate, e si dice quali hanno le colonne non aggiornate: nessuna si scrive.

    Args:
        resolved: il profilo risolto, lo stesso del piano.
        plan: il piano di :func:`plan_views`.

    Returns:
        Il resoconto di una pubblicazione completa.

    Raises:
        DeployPlanError: il piano non si può pubblicare, o è di un altro progetto o dataset;
            nessuna richiesta è partita.
        ConfigurationError: campo mancante o cartella del repository assente.
        AuthenticationError: sessione Google assente o rifiutata prima di cominciare.
        UncertainWriteError: non si sa se una scrittura è avvenuta; porta il resoconto.
        DeployStoppedError: la pubblicazione si è fermata per un altro motivo; porta il resoconto.
    """
    target = _views.target_of(resolved)
    if (plan.project, plan.dataset) != (target.project, target.dataset):
        raise DeployPlanError("the plan was made for another custom dataset: make a new one")
    if not plan.publishable:
        raise DeployPlanError("the plan has views that are not valid or that were refused")
    if plan.empty:
        unchanged = tuple(replace(view, outcome="unchanged") for view in plan.views)
        return DeployReport(unchanged, warnings=plan.warnings)
    client = auth.bigquery_client(resolved)
    try:
        publisher = _Publisher(client, target, plan)
        publisher.run()
        publisher.check_downstream()
    finally:
        client.close()
    report = publisher.report()
    _log_views(
        "views.deployed",
        target.dataset,
        report.views,
        "outcome",
        downstream=report.downstream,
        stopped=report.stopped,
    )
    if report.stopped is not None:
        error = UncertainWriteError if report.stopped == "uncertain" else DeployStoppedError
        raise error(f"the deploy stopped: {_STOPPED[report.stopped]}", report)
    return report
