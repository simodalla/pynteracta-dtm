# SPDX-License-Identifier: Apache-2.0
"""Parti comuni di chi lavora sulle viste come file (spec 06 e 07).

Cartelle e profilo, oggetti pubblicati nel dataset personalizzato, prove a secco e dipendenze: le
usano :mod:`pynteracta_dtm.views`, che non scrive su BigQuery, e :mod:`pynteracta_dtm.deploy`, che
pubblica. Da qui partono solo letture di metadati e prove a secco.
"""

from __future__ import annotations

import difflib
import hashlib
import json
import re
import unicodedata
from collections import Counter
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal

import structlog
from google.api_core.exceptions import BadRequest, NotFound
from google.cloud.bigquery import DatasetReference, QueryJobConfig, SchemaField, TableReference

from pynteracta_dtm import _progress, _sql
from pynteracta_dtm._bigquery import (
    READ_RETRY,
    READ_TIMEOUT,
    bigquery_errors,
    over_bytes_limit,
    refusal_reason,
)
from pynteracta_dtm.content import (
    VIEW_SUFFIX,
    VIEWS_DIR,
    ViewFile,
    published_sql,
    read_view_file,
    same_text,
    visible_lines,
)
from pynteracta_dtm.exceptions import (
    ConfigurationError,
    CostLimitError,
    QueryRejectedError,
    ViewFileError,
)

if TYPE_CHECKING:
    from pynteracta_dtm.config import ResolvedProfile
    from pynteracta_dtm.views import DiffPart

VIEW = "VIEW"
MATERIALIZED_VIEW = "MATERIALIZED_VIEW"
PUBLISHED = "published standard view"
FILE = "view file"

MARKER_LABEL = "pynteracta-dtm"
"""L'etichetta BigQuery delle viste pubblicate dallo strumento; il valore è l'impronta."""

_FINGERPRINT_VERSION = "v1"
_FINGERPRINT_LENGTH = 40

type MarkerState = Literal["managed", "edited", "unmarked"]
"""Una vista pubblicata dallo strumento, modificata dopo, o mai contrassegnata."""

_log = structlog.get_logger("pynteracta_dtm.views")


# --- Profilo, nomi e file --------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Target:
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


def target_of(resolved: ResolvedProfile) -> Target:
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
    return Target(project, dataset, directory, resolved.settings.max_bytes_billed)


def composed(name: str) -> str:
    return unicodedata.normalize("NFC", name)


def unique_names(names: Iterable[str]) -> list[str]:
    """I nomi dati, senza doppioni e con le lettere accentate composte."""
    return list(dict.fromkeys(composed(name) for name in names))


def view_paths(target: Target) -> dict[str, Path]:
    """I file di vista per nome, in ordine di nome; una cartella che manca è vuota."""
    if not target.directory.exists():
        return {}
    files = [p for p in target.directory.iterdir() if p.name.endswith(VIEW_SUFFIX) and p.is_file()]
    return {composed(p.name.removesuffix(VIEW_SUFFIX)): p for p in sorted(files)}


def load_files(paths: dict[str, Path]) -> tuple[dict[str, ViewFile], dict[str, str]]:
    """I file di vista che si leggono e, per gli altri, il motivo; il SQL non è controllato."""
    files: dict[str, ViewFile] = {}
    unreadable: dict[str, str] = {}
    for name, path in paths.items():
        try:
            files[name] = read_view_file(path)
        except ViewFileError as exc:
            unreadable[name] = exc.reason
    return files, unreadable


def refused_sql(files: dict[str, ViewFile]) -> dict[str, str]:
    """Il motivo per ogni file il cui SQL non è una sola lettura."""
    refused: dict[str, str] = {}
    for name, file in files.items():
        try:
            _sql.check_read_only(file.sql)
        except QueryRejectedError as exc:
            refused[name] = exc.reason
    return refused


def log_outcomes(event: str, target: Target, results: Sequence[Any]) -> None:
    for result in results:
        _log.debug(f"{event}.view", view=result.name, outcome=result.outcome)
    counts = Counter(str(result.outcome) for result in results)
    _log.info(event, dataset=target.dataset, count=len(results), **counts)


# --- Oggetti pubblicati ----------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Object:
    """Un oggetto del dataset personalizzato: il nome come lo dà BigQuery e il tipo."""

    raw_name: str
    kind: str


type Objects = dict[str, Object]
"""Gli oggetti per nome, con le lettere accentate composte come nei nomi dei file."""


@dataclass(frozen=True, slots=True)
class Published:
    """Una vista pubblicata: SQL senza intestazione, descrizione, dialetto e contrassegno.

    ``table`` è la risorsa letta, con schema, etichette ed ``etag``.
    """

    sql: str
    description: str | None
    legacy: bool
    marker: str | None = None
    table: Any = field(default=None, repr=False, compare=False)


def list_objects(client: Any, target: Target) -> Objects:
    """Gli oggetti del dataset personalizzato, in ordine di nome.

    Se due nomi differiscono solo per la forma degli accenti, il secondo resta com'è.
    """
    _progress.report("Listing objects", target.dataset)
    with bigquery_errors(target.place):
        items = list(client.list_tables(target.reference, retry=READ_RETRY, timeout=READ_TIMEOUT))
    objects: Objects = {}
    listed = [Object(str(item.table_id), str(item.table_type)) for item in items]
    # Prima i nomi già composti, che sono le chiavi.
    for found in sorted(listed, key=lambda o: o.raw_name != composed(o.raw_name)):
        name = composed(found.raw_name)
        objects[found.raw_name if name in objects else name] = found
    return dict(sorted(objects.items()))


def standard_views(objects: Objects) -> set[str]:
    """I nomi delle viste, escluse le materializzate; possono essere in SQL legacy."""
    return {name for name, found in objects.items() if found.kind == VIEW}


def read_published(client: Any, target: Target, name: str, objects: Objects) -> Published:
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
        return published_of(table)


def published_of(table: Any) -> Published:
    """La vista pubblicata di una risorsa letta con ``get_table``."""
    return Published(
        sql=published_sql(str(table.view_query or "")),
        description=table.description or None,
        legacy=bool(table.view_use_legacy_sql),
        marker=(table.labels or {}).get(MARKER_LABEL),
        table=table,
    )


def published_reader(client: Any, target: Target, objects: Objects) -> Callable[[str], Published]:
    """Una funzione che legge una vista di ``objects`` una volta sola."""
    found: dict[str, Published] = {}

    def read(name: str) -> Published:
        if name not in found:
            found[name] = read_published(client, target, name, objects)
        return found[name]

    return read


def fingerprint(sql: str, description: str | None) -> str:
    """L'impronta di SQL e descrizione, uguale per due testi uguali nel confronto delle viste."""
    texts = json.dumps([visible_lines(sql), visible_lines(description)])
    digest = hashlib.sha256(texts.encode()).hexdigest()[:_FINGERPRINT_LENGTH]
    return f"{_FINGERPRINT_VERSION}-{digest}"


def marker_state(view: Published) -> MarkerState:
    """Se il contrassegno c'è e corrisponde a ciò che è pubblicato."""
    if view.marker is None:
        return "unmarked"
    return "managed" if view.marker == fingerprint(view.sql, view.description) else "edited"


def source_state(published: Published, file: ViewFile) -> str | None:
    """Che cosa non va in una vista pubblicata usata come origine, rispetto al suo file.

    ``None`` se è in SQL standard, uguale al file e con il contrassegno di ciò che è pubblicato.
    """
    if published.legacy:
        return "is written in legacy SQL"
    same = same_text(file.sql, published.sql) and same_text(file.description, published.description)
    if not same:
        return "is published different from its file"
    state = marker_state(published)
    if state == "unmarked":
        return "was not published by pynteracta-dtm"
    if state == "edited":
        return "was changed by hand after it was published"
    return None


# --- Prova a secco ---------------------------------------------------------------------------


_SUFFIXED = re.compile(r"(.+)_\d+")
"""Un nome con il suffisso che BigQuery dà alle colonne doppie di una query."""

_AUTOMATIC = re.compile(r"f\d+_", re.IGNORECASE)
"""Un nome come quelli che BigQuery dà alle colonne senza nome di una query."""


@dataclass(frozen=True, slots=True)
class DryRun:
    """L'esito di una prova a secco: il motivo del rifiuto, oppure la stima e le colonne.

    Le colonne mancano anche quando BigQuery ha fermato la prova per il tetto ai byte.
    """

    reason: str | None = None
    estimated_bytes: int | None = None
    over_limit: bool = False
    schema: tuple[SchemaField, ...] = ()


def _submit(client: Any, target: Target, name: str, sql: str) -> Any:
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


def _refused_by_name(
    client: Any, target: Target, name: str, sql: str, suspects: Sequence[str]
) -> list[str]:
    """Le colonne ``suspects`` di ``sql`` che non si possono richiamare per nome.

    Lo dice un'altra prova a secco, e poi una per colonna se la prima è rifiutata. Senza nomi
    sospetti non parte nessuna prova.
    """

    def refused(names: Sequence[str]) -> bool:
        selected = ", ".join(f"checked.{_sql.quote_identifier(column)}" for column in names)
        # A capo dopo il SQL: può finire con un commento.
        wrapped = f"SELECT {selected} FROM (\n{sql}\n) AS checked"
        return isinstance(_submit(client, target, name, wrapped), str)

    if not suspects or not refused(suspects):
        return []
    return [column for column in suspects if refused([column])]


def _bad_columns(
    client: Any, target: Target, name: str, sql: str, schema: Sequence[SchemaField]
) -> str | None:
    """Perché le colonne di ``sql`` non vanno in una vista: senza nome, o con un nome doppio.

    In una query si può, e nello schema BigQuery dà alle prime un nome automatico (``f0_``) e alle
    seconde un suffisso (``a``, ``a_1``), che possono anche essere nomi veri. Li distingue
    richiamarli per nome: BigQuery rifiuta ``f0_`` perché non esiste e ``a`` perché è ambigua.
    """
    automatic = [field.name for field in schema if _AUTOMATIC.fullmatch(field.name)]
    if unnamed := _refused_by_name(client, target, name, sql, automatic):
        positions = [str(n) for n, field in enumerate(schema, 1) if field.name in unnamed]
        subject = "column {} has" if len(positions) == 1 else "columns {} have"
        return (
            f"{subject.format(', '.join(positions))} no name: "
            "give every column of a view a name with an alias"
        )
    columns = {field.name.lower(): field.name for field in schema}
    bases = [_SUFFIXED.fullmatch(column) for column in columns]
    suspects = sorted({columns[m[1]] for m in bases if m and m[1] in columns})
    if duplicates := _refused_by_name(client, target, name, sql, suspects):
        listed = ", ".join(f"'{column}'" for column in duplicates)
        return f"a view cannot have duplicate column names: {listed}"
    return None


def dry_run(
    client: Any, target: Target, name: str, sql: str, *, definition: bool = False
) -> DryRun:
    """L'esito della prova a secco di una vista; il rifiuto del SQL è un esito.

    Con ``definition`` il testo è la definizione della vista, e le sue colonne devono avere un nome,
    tutti diversi.
    """
    try:
        job = _submit(client, target, name, sql)
        if isinstance(job, str):
            return DryRun(job)
        schema = tuple(job.schema or ())
        statement_type = str(job.statement_type)
        estimated = int(job.total_bytes_processed or 0)
        _log.info("views.dry_run", view=name, job_id=job.job_id, estimated_bytes=estimated)
        if statement_type != "SELECT":
            return DryRun(f"only reads are allowed, not {statement_type}")
        if definition and (reason := _bad_columns(client, target, name, sql, schema)):
            return DryRun(reason)
    except CostLimitError:
        # BigQuery ha capito il SQL e l'ha fermato solo per il costo: la vista è valida.
        return DryRun(over_limit=True)
    return DryRun(estimated_bytes=estimated, over_limit=estimated > target.limit, schema=schema)


def definition_text(file: ViewFile) -> str:
    """Il SQL di un file da provare a secco, con righe vuote al posto dell'intestazione.

    Le posizioni nei motivi di BigQuery sono così quelle del file.
    """
    return "\n" * file.header_lines + file.sql


def read_text(target: Target, raw_name: str) -> str:
    """La lettura di una vista pubblicata, da provare a secco."""
    q = _sql.quote_identifier
    return f"SELECT * FROM {q(target.project)}.{q(target.dataset)}.{q(raw_name)}"


# --- Colonne ---------------------------------------------------------------------------------


_SYNONYMS = {"INTEGER": "INT64", "FLOAT": "FLOAT64", "BOOLEAN": "BOOL", "RECORD": "STRUCT"}
_STRUCTS = frozenset({"RECORD", "STRUCT"})


@dataclass(frozen=True, slots=True)
class Column:
    """Una colonna, anche annidata: percorso puntato, tipo e se è ripetuta."""

    path: str
    kind: str
    repeated: bool

    @property
    def shown_type(self) -> str:
        return f"ARRAY<{self.kind}>" if self.repeated else self.kind

    def same_type(self, other: Column) -> bool:
        kinds = {_SYNONYMS.get(column.kind, column.kind) for column in (self, other)}
        return len(kinds) == 1 and self.repeated == other.repeated


@dataclass(frozen=True, slots=True)
class ColumnChanges:
    """Le colonne che cambiano rispetto all'oggetto pubblicato; quelle annidate con il percorso.

    Attributes:
        removed: le colonne che non ci sono più.
        added: le colonne nuove.
        retyped: per ogni colonna con il tipo cambiato, nome, tipo pubblicato e tipo nuovo.
    """

    removed: tuple[str, ...] = ()
    added: tuple[str, ...] = ()
    retyped: tuple[tuple[str, str, str], ...] = ()


def columns_json(changes: ColumnChanges | None) -> dict[str, Any] | None:
    """Le colonne che cambiano come dizionario adatto a ``json.dumps``."""
    if changes is None:
        return None
    return {
        "removed": list(changes.removed),
        "added": list(changes.added),
        "retyped": [
            {"name": name, "published": old, "file": new} for name, old, new in changes.retyped
        ],
    }


type ColumnDiff = tuple[tuple[str, ...], tuple[str, ...], tuple[tuple[str, str, str], ...]]
"""Colonne tolte, aggiunte e con il tipo cambiato (percorso, tipo pubblicato, tipo nuovo)."""


def _columns(schema: Iterable[SchemaField], prefix: str = "") -> dict[str, Column]:
    """Le colonne per percorso in minuscolo, ognuna seguita da quelle annidate."""
    found: dict[str, Column] = {}
    for item in schema:
        kind = str(item.field_type).upper()
        column = Column(f"{prefix}{item.name}", kind, item.mode == "REPEATED")
        found[column.path.lower()] = column
        found |= _columns(item.fields, f"{column.path}.")
    return found


def _missing(columns: dict[str, Column], others: dict[str, Column]) -> tuple[str, ...]:
    """Le colonne che non sono tra le ``others``; di un gruppo che manca, solo la radice."""

    def reported(key: str) -> bool:
        parent = key.rpartition(".")[0]
        return not parent or (parent in others and others[parent].kind in _STRUCTS)

    return tuple(c.path for key, c in columns.items() if key not in others and reported(key))


def column_changes(
    published: Iterable[SchemaField], new: Iterable[SchemaField]
) -> ColumnDiff | None:
    """Le colonne che cambiano tra due schemi; ``None`` se sono uguali o uno dei due manca.

    Non contano l'ordine, le maiuscole e i due nomi che BigQuery dà allo stesso tipo.
    """
    before, after = _columns(published), _columns(new)
    if not before or not after:
        return None
    retyped = tuple(
        (column.path, column.shown_type, after[key].shown_type)
        for key, column in before.items()
        if key in after and not column.same_type(after[key])
    )
    changes = (_missing(before, after), _missing(after, before), retyped)
    return changes if any(changes) else None


def column_text(changes: ColumnDiff) -> str:
    """Le colonne che cambiano, in una riga."""
    removed, added, retyped = changes
    parts = {
        "removed": [f"'{path}'" for path in removed],
        "added": [f"'{path}'" for path in added],
        "type changed": [f"'{path}' ({old} to {new})" for path, old, new in retyped],
    }
    return "; ".join(f"{label} {', '.join(names)}" for label, names in parts.items() if names)


def compared_columns(
    file_sql: str, published: Published | None, tried: DryRun
) -> tuple[ColumnChanges | None, bool]:
    """Le colonne di una prova a secco diverse da quelle che BigQuery riporta per la vista.

    Con le colonne dice se sono **non aggiornate**: il SQL del file è uguale a quello pubblicato,
    quindi la vista restituisce già le colonne nuove e BigQuery ne riporta ancora le vecchie. Per
    una vista senza file si passa come ``file_sql`` il SQL pubblicato.

    Le colonne sono ``None`` se la vista non c'è o è in SQL legacy, se uno dei due elenchi manca o
    se sono uguali.
    """
    if published is None or published.table is None or published.legacy:
        return None, False
    columns = changed_columns(published.table.schema, tried.schema)
    if columns is None:
        return None, False
    return columns, same_text(file_sql, published.sql)


def changed_columns(
    reported: Iterable[SchemaField], found: Iterable[SchemaField]
) -> ColumnChanges | None:
    """Le colonne ``found`` diverse da quelle riportate; ``None`` come :func:`column_changes`."""
    changes = column_changes(reported, found)
    return None if changes is None else ColumnChanges(*changes)


COLUMNS_NOT_COMPARED = (
    "its columns could not be compared with those that BigQuery lists: check it with 'views check'"
)
"""L'avviso per una vista uguale al file di cui la prova a secco non ha dato le colonne."""


def columns_warning(
    name: str, columns: ColumnChanges, *, stale: bool, has_file: bool = True
) -> str:
    """L'avviso sulle colonne di una vista: quelle che il file cambierebbe, oppure quelle non
    aggiornate, con il comando che le aggiorna se la vista ha un file.
    """
    text = column_text((columns.removed, columns.added, columns.retyped))
    if not stale:
        return f"its columns differ from those of the published view: {text}"
    if not has_file:
        return (
            f"BigQuery still lists its old columns ({text}) and it has no file: save it again "
            "where it is managed"
        )
    return (
        "BigQuery still lists the old columns of the published view, which already returns the "
        f"new ones: {text}. To update them: views deploy --refresh {name}"
    )


# --- Dipendenze ------------------------------------------------------------------------------


type Graph = dict[str, set[str]]
"""Per ogni vista, le altre viste del dataset personalizzato che cita."""


def references(target: Target, sql: str) -> set[str]:
    """I nomi citati da ``sql`` nel dataset personalizzato, con o senza progetto."""
    return {
        composed(ref.name)
        for ref in _sql.table_references(sql)
        if ref.dataset == target.dataset and ref.project in {None, target.project}
    }


def reachable(graph: Graph, name: str) -> set[str]:
    """Le viste da cui ``name`` dipende, anche tramite altre; sé stessa solo in un ciclo."""
    found: set[str] = set()
    pending = list(graph.get(name, ()))
    while pending:
        current = pending.pop()
        if current not in found:
            found.add(current)
            pending += graph.get(current, ())
    return found


def cycles(graph: Graph) -> dict[str, str]:
    """Il motivo per ogni vista che dipende da sé stessa, con le viste del suo ciclo."""
    reached = {name: reachable(graph, name) for name in graph}
    return {
        name: "it is in a dependency cycle: "
        + ", ".join(sorted(other for other in names if name in reached.get(other, ())))
        for name, names in reached.items()
        if name in names
    }


# --- Differenze ------------------------------------------------------------------------------


def changed_parts(file: ViewFile, view: Published) -> list[DiffPart]:
    """Le parti del file diverse dalla vista pubblicata."""
    changed: list[DiffPart] = []
    if not same_text(file.sql, view.sql):
        changed.append("sql")
    if not same_text(file.description, view.description):
        changed.append("description")
    return changed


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


def unified_diff(name: str, parts: Sequence[DiffPart], file: ViewFile, view: Published) -> str:
    """Le differenze di ``parts`` in formato unificato, dal pubblicato al file."""
    texts: dict[DiffPart, tuple[str | None, str | None]] = {
        "sql": (view.sql, file.sql),
        "description": (view.description, file.description),
    }
    return "\n".join(_unified(name, part, *texts[part]) for part in parts)
