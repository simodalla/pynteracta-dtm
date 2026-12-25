# SPDX-License-Identifier: Apache-2.0
"""Lettura tipizzata dei task di tutte le community, dalle viste globali del datamart (spec 10).

Ogni task arriva come :class:`Task`, con campi dai nomi chiari e tipi espliciti. La lettura si basa
su viste fornite dalla piattaforma, uguali per ogni cliente, nel dataset di lettura del profilo:

- ``FACT_TASK``, una riga per task;
- ``DATAMART_STATI_ACTUAL_CORE``, una riga per post, per la community del post;
- ``DIM_UTENTE`` e ``DIM_GROUP``, solo quando si chiedono i nomi di chi ha in carico il task.

Prima di ogni query lo strumento controlla dai metadati che le viste abbiano le colonne attese:
se la piattaforma le cambia, la lettura si ferma con
:class:`~pynteracta_dtm.exceptions.ViewSchemaError` invece di restituire dati sbagliati.

Le date della vista sono in UTC senza fuso: i task le portano come istanti con il fuso UTC.
``task_id`` e ``post_id`` sono gli stessi id dell'API di Interacta.
"""

from __future__ import annotations

from collections.abc import Generator, Iterable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any, Literal, Self

import pydantic
import structlog
from google.cloud.bigquery import ArrayQueryParameter, ScalarQueryParameter
from pydantic import StrictInt

from pynteracta_dtm import _fields, _progress, _sql, _typed_views, auth, export, reading
from pynteracta_dtm._bigquery import READ_RETRY, bigquery_errors
from pynteracta_dtm._files import atomic
from pynteracta_dtm._typed_views import SourceColumn
from pynteracta_dtm.exceptions import (
    ColumnProblem,
    HiddenFieldsError,
    TaskFilterError,
    TaskNotFoundError,
    ViewSchemaError,
)

if TYPE_CHECKING:
    from pathlib import Path

    from pynteracta_dtm.config import ResolvedProfile

__all__ = [
    "ColumnProblem",
    "Task",
    "TaskFilter",
    "TaskList",
    "TaskPages",
    "TaskState",
    "export_tasks",
    "get_task",
    "iter_tasks",
    "list_tasks",
    "read_fields",
]

_log = structlog.get_logger("pynteracta_dtm.tasks")

type TaskState = Literal["open", "done"]
"""Lo stato di un task: ``done`` se ha la data di evasione, ``open`` se non ce l'ha."""

FACT = "FACT_TASK"
STATES = "DATAMART_STATI_ACTUAL_CORE"
USERS = "DIM_UTENTE"
GROUPS = "DIM_GROUP"

_COLUMNS: tuple[SourceColumn, ...] = (
    SourceColumn(FACT, "t", "ID_TASK", "INTEGER", "task_id", required=True),
    SourceColumn(FACT, "t", "ID_POST", "INTEGER", "post_id", required=True),
    SourceColumn(FACT, "t", "NOME_TASK", "STRING", "title"),
    SourceColumn(FACT, "t", "DATA_EVSIONE", "DATETIME", "state"),
    SourceColumn(FACT, "t", "DATA_ASSEGNAZIONE", "DATETIME", "due_at"),
    SourceColumn(FACT, "t", "DATA_EVSIONE", "DATETIME", "completed_at"),
    SourceColumn(FACT, "t", "ULTIMA_MODIFICA", "DATETIME", "modified_at"),
    SourceColumn(FACT, "t", "CANCELLATO", "INTEGER", "deleted"),
    SourceColumn(FACT, "t", "TYPE_ID", "INTEGER", "type_id"),
    SourceColumn(FACT, "t", "ID_USER", "INTEGER", "assignee_user_id"),
    SourceColumn(FACT, "t", "ID_GROUP", "INTEGER", "assignee_group_id"),
    SourceColumn(STATES, "s", "ID_POST", "INTEGER", None, group="community"),
    SourceColumn(STATES, "s", "ID_COMMUNITY", "INTEGER", "community_id", group="community"),
    SourceColumn(STATES, "s", "NOME_COMMUNITY", "STRING", "community_name", group="community"),
    SourceColumn(USERS, "u", "ID_UTENTE", "INTEGER", None, group="users"),
    SourceColumn(USERS, "u", "NOME_UTENTE", "STRING", "assignee_first_name", group="users"),
    SourceColumn(USERS, "u", "COGNOME_UTENTE", "STRING", "assignee_last_name", group="users"),
    SourceColumn(USERS, "u", "EMAIL", "STRING", "assignee_email", group="users"),
    SourceColumn(GROUPS, "g", "ID_GROUP", "INTEGER", None, group="groups"),
    SourceColumn(GROUPS, "g", "NOME_GROUP", "STRING", "assignee_group_name", group="groups"),
)

_NAME_FIELDS = frozenset(
    {"assignee_first_name", "assignee_last_name", "assignee_email", "assignee_group_name"}
)
_DATE_FIELDS = ("due_at", "completed_at", "modified_at")


class Task(pydantic.BaseModel):
    """Un task, letto dalle viste globali del datamart.

    I tipi sono stretti: un valore di un altro tipo (un id come testo, una data come testo) si
    rifiuta invece di convertirlo; solo ``deleted`` accetta anche ``0`` e ``1``, come nella vista.

    Un campo vuoto è ``None``: perché la vista non ha il valore, perché i nomi non sono stati
    chiesti, perché il campo è nascosto da ``hidden_columns`` o perché non è tra quelli scelti (il
    risultato della lettura dice quali campi mancano per queste ragioni). ``task_id`` e
    ``post_id`` sono sempre presenti, salvo quando sono nascosti o non scelti.

    Attributes:
        task_id: l'id del task, lo stesso dell'API di Interacta.
        post_id: l'id del post del task, lo stesso dell'API.
        title: il titolo.
        state: ``done`` se il task ha la data di evasione, ``open`` se non ce l'ha.
        due_at: la scadenza (nella vista, la colonna ``DATA_ASSEGNAZIONE``).
        completed_at: quando il task è stato evaso.
        modified_at: l'ultima modifica.
        deleted: se il task è cancellato.
        type_id: il tipo del task, come lo dà la vista.
        assignee_user_id: l'utente che ha in carico il task, se è un utente.
        assignee_group_id: il gruppo che ha in carico il task, se è un gruppo.
        community_id: la community del post; vuota se il post non è nella vista degli stati.
        community_name: il nome della community, alle stesse condizioni.
        assignee_first_name: il nome dell'utente; solo con i nomi.
        assignee_last_name: il cognome dell'utente; solo con i nomi.
        assignee_email: l'email dell'utente; solo con i nomi.
        assignee_group_name: il nome del gruppo; solo con i nomi.
    """

    model_config = pydantic.ConfigDict(frozen=True, extra="forbid", strict=True)

    task_id: int | None = None
    post_id: int | None = None
    title: str | None = None
    state: TaskState | None = None
    due_at: datetime | None = None
    completed_at: datetime | None = None
    modified_at: datetime | None = None
    deleted: bool | None = None
    type_id: int | None = None
    assignee_user_id: int | None = None
    assignee_group_id: int | None = None
    community_id: int | None = None
    community_name: str | None = None
    assignee_first_name: str | None = None
    assignee_last_name: str | None = None
    assignee_email: str | None = None
    assignee_group_name: str | None = None

    @pydantic.model_validator(mode="before")
    @classmethod
    def _derive_state(cls, data: Any) -> Any:
        """Lo stato dalla data di evasione, se c'è la data e lo stato non è dato."""
        if isinstance(data, dict) and "state" not in data and "completed_at" in data:
            done = data["completed_at"] is not None
            return {**data, "state": "done" if done else "open"}
        return data

    @pydantic.field_validator("deleted", mode="before")
    @classmethod
    def _deleted(cls, value: Any) -> Any:
        """``0`` e ``1`` della vista come booleano; ogni altro valore va al tipo stretto."""
        if type(value) is int and value in {0, 1}:
            return bool(value)
        return value

    @pydantic.field_validator(*_DATE_FIELDS, mode="after")
    @classmethod
    def _utc(cls, value: datetime | None) -> datetime | None:
        """Una data senza fuso, come nella vista, è in UTC."""
        if value is not None and value.tzinfo is None:
            return value.replace(tzinfo=UTC)
        return value


def _unique(values: Any) -> Any:
    """Gli id senza doppioni, nell'ordine dato."""
    if isinstance(values, list | tuple):
        return tuple(dict.fromkeys(values))
    return values


@contextmanager
def _filter_errors() -> Generator[None]:
    """Traduce l'errore di pydantic in ``TaskFilterError``, con il filtro ma senza il valore."""
    try:
        yield
    except pydantic.ValidationError as exc:
        errors = exc.errors(include_input=False, include_url=False)
        # Il costruttore passa anche da model_validate: il suo errore torna com'era.
        for error in errors:
            inner = error.get("ctx", {}).get("error")
            if isinstance(inner, TaskFilterError):
                raise inner from None
        reasons = "; ".join(
            f"{'.'.join(str(part) for part in error['loc'][:1]) or 'filter'}: "
            f"{error['msg'].removeprefix('Value error, ')}"
            for error in errors
        )
        raise TaskFilterError(f"invalid task filter: {reasons}") from None


class TaskFilter(pydantic.BaseModel):
    """Quali task leggere. Filtri diversi si combinano con "e", i valori di un elenco con "o".

    Attributes:
        state: ``open``, ``done`` o ``all`` (predefinito).
        community_ids: le community; un task senza community non corrisponde.
        assignee_user_ids: gli utenti che hanno in carico il task.
        assignee_group_ids: i gruppi che hanno in carico il task.
        post_ids: i post.
        due_from: scadenza uguale o successiva; i task senza scadenza non corrispondono.
        due_to: scadenza uguale o precedente; i task senza scadenza non corrispondono.
        modified_since: ultima modifica uguale o successiva.
        include_deleted: se includere i task cancellati, di norma esclusi.

    Le date sono istanti con il fuso. Un filtro non valido solleva
    :class:`~pynteracta_dtm.exceptions.TaskFilterError`.
    """

    model_config = pydantic.ConfigDict(frozen=True, extra="forbid")

    state: Literal["open", "done", "all"] = "all"
    community_ids: tuple[StrictInt, ...] = ()
    assignee_user_ids: tuple[StrictInt, ...] = ()
    assignee_group_ids: tuple[StrictInt, ...] = ()
    post_ids: tuple[StrictInt, ...] = ()
    due_from: datetime | None = None
    due_to: datetime | None = None
    modified_since: datetime | None = None
    include_deleted: bool = False

    def __init__(self, **data: Any) -> None:
        with _filter_errors():
            super().__init__(**data)

    @classmethod
    def model_validate(cls, obj: Any, *args: Any, **kwargs: Any) -> Self:
        """Come il costruttore: un filtro non valido solleva ``TaskFilterError``."""
        with _filter_errors():
            return super().model_validate(obj, *args, **kwargs)

    @classmethod
    def model_validate_json(cls, json_data: Any, *args: Any, **kwargs: Any) -> Self:
        """Come il costruttore: un filtro non valido solleva ``TaskFilterError``."""
        with _filter_errors():
            return super().model_validate_json(json_data, *args, **kwargs)

    @classmethod
    def model_validate_strings(cls, obj: Any, *args: Any, **kwargs: Any) -> Self:
        """Come il costruttore: un filtro non valido solleva ``TaskFilterError``."""
        with _filter_errors():
            return super().model_validate_strings(obj, *args, **kwargs)

    def model_copy(self, *, update: Mapping[str, Any] | None = None, deep: bool = False) -> Self:
        """Una copia; con ``update`` il filtro nuovo si controlla come nel costruttore.

        Il ``model_copy`` di pydantic non controlla i valori di ``update``: qui una data senza
        fuso o un intervallo rovesciato sollevano ``TaskFilterError`` anche da questa via.
        """
        if not update:
            return super().model_copy(deep=deep)
        return type(self)(**{**self.model_dump(), **update})

    @pydantic.field_validator(
        "community_ids", "assignee_user_ids", "assignee_group_ids", "post_ids", mode="before"
    )
    @classmethod
    def _ids(cls, value: Any) -> Any:
        return _unique(value)

    @pydantic.field_validator("due_from", "due_to", "modified_since", mode="after")
    @classmethod
    def _aware(cls, value: datetime | None) -> datetime | None:
        if value is not None and value.tzinfo is None:
            raise ValueError("the date needs a time zone")
        return value

    @pydantic.model_validator(mode="after")
    def _interval(self) -> TaskFilter:
        if self.due_from is not None and self.due_to is not None and self.due_from > self.due_to:
            raise ValueError("due_from is after due_to")
        return self


class TaskList(pydantic.BaseModel):
    """I task letti da :func:`list_tasks`.

    Attributes:
        tasks: i task, in ordine di ``task_id``.
        total_rows: quanti task corrispondono al filtro, o ``None`` se non si sa.
        truncated: se ``tasks`` ne ha meno di ``total_rows``, per il limite dato.
        hidden_fields: i campi vuoti perché non letti: nascosti da ``hidden_columns``, nomi non
            chiesti o campi non scelti con ``fields``, nell'ordine dei campi del task.
        job_id: l'id del job BigQuery.
        bytes_processed: i byte elaborati dal job.
        bytes_billed: i byte fatturati dal job.
    """

    model_config = pydantic.ConfigDict(frozen=True, extra="forbid")

    tasks: tuple[Task, ...]
    total_rows: int | None
    truncated: bool
    hidden_fields: tuple[str, ...]
    job_id: str | None
    bytes_processed: int | None
    bytes_billed: int | None


# --- Costruzione della query ------------------------------------------------------------------

_JOINS: dict[str, tuple[str, str]] = {
    # gruppo → (vista, condizione della join)
    "community": (STATES, "s.ID_POST = t.ID_POST"),
    "users": (USERS, "u.ID_UTENTE = t.ID_USER"),
    "groups": (GROUPS, "g.ID_GROUP = t.ID_GROUP"),
}
_JOIN_KEYS: dict[str, tuple[tuple[str, str], ...]] = {
    # gruppo → colonne (vista, colonna) che la join usa
    "community": ((FACT, "ID_POST"), (STATES, "ID_POST")),
    "users": ((FACT, "ID_USER"), (USERS, "ID_UTENTE")),
    "groups": ((FACT, "ID_GROUP"), (GROUPS, "ID_GROUP")),
}
_ALIASES = {FACT: "t", STATES: "s", USERS: "u", GROUPS: "g"}
_ID_FILTERS: tuple[tuple[str, str, str], ...] = (
    # campo del filtro, vista, colonna
    ("community_ids", STATES, "ID_COMMUNITY"),
    ("assignee_user_ids", FACT, "ID_USER"),
    ("assignee_group_ids", FACT, "ID_GROUP"),
    ("post_ids", FACT, "ID_POST"),
)
_DATE_FILTERS: tuple[tuple[str, str, str], ...] = (
    ("due_from", "DATA_ASSEGNAZIONE", ">="),
    ("due_to", "DATA_ASSEGNAZIONE", "<="),
    ("modified_since", "ULTIMA_MODIFICA", ">="),
)
_STATE_DONE = "state_done"
_FIELDS: tuple[str, ...] = tuple(Task.model_fields)


def _column(view: str, name: str) -> SourceColumn:
    """La colonna attesa ``name`` della vista, con il suo tipo."""
    return next(c for c in _COLUMNS if c.view == view and c.column == name)


def _field_column(field: str) -> SourceColumn:
    return next(c for c in _COLUMNS if c.field == field)


@dataclass(frozen=True, slots=True)
class _Plan:
    """Che cosa legge una lettura dei task: campi, viste, SQL e parametri."""

    read: tuple[str, ...]
    missing: tuple[str, ...]
    checked: tuple[SourceColumn, ...]
    sql: str
    parameters: tuple[Any, ...]
    filters: tuple[str, ...]


def _utc_datetime(value: datetime) -> datetime:
    """Un istante come ``DATETIME`` della vista: UTC senza fuso."""
    return value.astimezone(UTC).replace(tzinfo=None)


def _conditions(
    task_filter: TaskFilter, task_id: int | None
) -> tuple[list[str], list[Any], list[tuple[str, str]], list[str]]:
    """Condizioni, parametri, colonne usate e nomi dei filtri usati."""
    conditions: list[str] = []
    parameters: list[Any] = []
    used: list[tuple[str, str]] = [(FACT, "ID_TASK")]
    names: list[str] = []
    if task_id is not None:
        conditions.append("t.ID_TASK = @task_id")
        parameters.append(ScalarQueryParameter("task_id", "INT64", task_id))
        names.append("task_id")
    elif not task_filter.include_deleted:
        conditions.append("(t.CANCELLATO IS NULL OR t.CANCELLATO != 1)")
        used.append((FACT, "CANCELLATO"))
    else:
        names.append("include_deleted")
    if task_filter.state != "all":
        test = "IS NULL" if task_filter.state == "open" else "IS NOT NULL"
        conditions.append(f"t.DATA_EVSIONE {test}")
        used.append((FACT, "DATA_EVSIONE"))
        names.append("state")
    for name, view, column in _ID_FILTERS:
        values: tuple[int, ...] = getattr(task_filter, name)
        if values:
            conditions.append(f"{_ALIASES[view]}.{column} IN UNNEST(@{name})")
            parameters.append(ArrayQueryParameter(name, "INT64", list(values)))
            used.append((view, column))
            names.append(name)
    for name, column, operator in _DATE_FILTERS:
        value: datetime | None = getattr(task_filter, name)
        if value is not None:
            conditions.append(f"t.{column} {operator} @{name}")
            parameters.append(ScalarQueryParameter(name, "DATETIME", _utc_datetime(value)))
            used.append((FACT, column))
            names.append(name)
    return conditions, parameters, used, names


def read_fields(
    hidden_columns: Iterable[str], *, names: bool = False, fields: Iterable[str] | None = None
) -> tuple[str, ...]:
    """I campi che una lettura dei task legge, senza richieste di rete.

    Senza ``fields`` sono tutti i campi del task, nell'ordine del modello, meno quelli dei nomi se
    ``names`` è falso e meno quelli nascosti da ``hidden_columns`` (per nome del campo o della
    colonna d'origine). Con ``fields`` sono quelli chiesti, nell'ordine dato: si scelgono solo fra
    i precedenti, senza distinguere maiuscole e minuscole.

    Raises:
        FieldSelectionError: un campo chiesto non esiste, è nascosto o è un nome e ``names`` è
            falso, oppure ``fields`` non contiene nessun nome.
    """
    hidden = _typed_views.hidden_fields(_COLUMNS, hidden_columns)
    allowed = tuple(f for f in _FIELDS if (names or f not in _NAME_FIELDS) and f not in hidden)
    if fields is None:
        return allowed
    refused = {
        f: _fields.HIDDEN if f in hidden else _fields.NEEDS_NAMES
        for f in _FIELDS
        if f not in allowed
    }
    return _fields.choose(_fields.requested(fields), allowed, refused)


def _plan(  # noqa: PLR0913  (filtro, nomi, campi e id sono scelte distinte)
    target: Any,
    task_filter: TaskFilter,
    *,
    names: bool,
    hidden_columns: Iterable[str],
    fields: Iterable[str] | None = None,
    task_id: int | None = None,
) -> _Plan:
    """Campi letti, join, colonne da controllare, SQL e parametri, senza rete.

    Raises:
        FieldSelectionError: la scelta dei campi non è valida.
        HiddenFieldsError: nessun campo resta da leggere.
    """
    read = read_fields(hidden_columns, names=names, fields=fields)
    if not read:
        raise HiddenFieldsError("all the task fields are hidden by hidden_columns")
    conditions, parameters, used, filter_names = _conditions(task_filter, task_id)

    groups = {_field_column(f).group for f in read} - {"base"}
    if task_filter.community_ids:
        groups.add("community")
    selected: list[str] = []
    for field in read:
        if field == "state":
            continue
        column = _field_column(field)
        selected.append(f"{column.alias}.{column.column} AS {field}")
        used.append((column.view, column.column))
    if "state" in read and "completed_at" not in read:
        selected.append(f"(t.DATA_EVSIONE IS NOT NULL) AS {_STATE_DONE}")
        used.append((FACT, "DATA_EVSIONE"))

    q = _sql.quote_identifier
    prefix = f"{q(target.project)}.{q(target.read_dataset)}"
    lines = [f"SELECT {', '.join(selected)}", f"FROM {prefix}.{q(FACT)} AS t"]
    for group in ("community", "users", "groups"):
        if group in groups:
            view, on = _JOINS[group]
            lines.append(f"LEFT JOIN {prefix}.{q(view)} AS {_ALIASES[view]} ON {on}")
            used.extend(_JOIN_KEYS[group])
    if conditions:
        lines.append(f"WHERE {' AND '.join(conditions)}")
    lines.append("ORDER BY t.ID_TASK")

    order = [FACT, STATES, USERS, GROUPS]
    checked = sorted(
        {_column(view, column) for view, column in used},
        key=lambda c: (order.index(c.view), _COLUMNS.index(c)),
    )
    return _Plan(
        read=read,
        missing=tuple(f for f in _FIELDS if f not in read),
        checked=tuple(checked),
        sql="\n".join(lines),
        parameters=tuple(parameters),
        filters=tuple(filter_names),
    )


def _rows(plan: _Plan, rows: Iterable[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Le righe con i soli campi letti e lo stato già ricavato, pronte per il modello."""
    prepared: list[dict[str, Any]] = []
    for row in rows:
        data = {f: row.get(f) for f in plan.read if f != "state"}
        if "state" not in plan.read:
            data["state"] = None
        else:
            done = (
                row.get("completed_at") is not None
                if "completed_at" in plan.read
                else bool(row.get(_STATE_DONE))
            )
            data["state"] = "done" if done else "open"
        prepared.append(data)
    return prepared


def _tasks(plan: _Plan, rows: Iterable[Mapping[str, Any]], seen: set[Any]) -> list[Task]:
    unique = "task_id" if "task_id" in plan.read else None
    return _typed_views.to_models(
        Task, _rows(plan, rows), _COLUMNS, set(plan.read), unique=unique, seen=seen
    )


def _check(client: Any, target: Any, plan: _Plan) -> None:
    _typed_views.check_schemas(client, target.project, target.read_dataset, plan.checked)


def list_tasks(
    resolved: ResolvedProfile,
    task_filter: TaskFilter | None = None,
    *,
    names: bool = False,
    fields: Iterable[str] | None = None,
    limit: int | None = None,
) -> TaskList:
    """I task che corrispondono al filtro, in ordine di ``task_id``.

    Prima della query controlla gli schemi delle viste che usa; la query passa dalla prova a
    secco e dal tetto ai byte del profilo, e non scrive nulla. ``max_rows`` del profilo non si
    applica: senza ``limit`` restituisce tutti i task.

    Args:
        resolved: il profilo risolto; servono ``project`` e ``read_dataset``.
        task_filter: quali task leggere; tutti i task non cancellati se manca.
        names: se leggere nome, cognome ed email dell'utente e il nome del gruppo che hanno in
            carico il task.
        fields: i campi da leggere, nell'ordine voluto e senza distinguere maiuscole e minuscole;
            tutti quelli ammessi se manca.
        limit: quanti task restituire al massimo; ``None`` li restituisce tutti.

    Raises:
        ConfigurationError: manca ``project`` o ``read_dataset``, prima di ogni richiesta.
        FieldSelectionError: un campo di ``fields`` non esiste, è nascosto o chiede ``names``,
            oppure la scelta è vuota; nessuna richiesta.
        HiddenFieldsError: tutti i campi sono nascosti da ``hidden_columns``; nessuna richiesta.
        ViewSchemaError: una vista non ha le colonne attese, o una riga non è valida.
        CostLimitError: la query supera il tetto ai byte.
        AuthenticationError: sessione Google assente o rifiutata.
        BigQueryError: una vista assente o negata, errore di BigQuery o della rete.
    """
    target = reading._target(resolved)
    plan = _plan(
        target,
        task_filter or TaskFilter(),
        names=names,
        hidden_columns=resolved.settings.hidden_columns,
        fields=fields,
    )
    client = auth.bigquery_client(resolved)
    try:
        _check(client, target, plan)
        result = reading._run(
            client, plan.sql, target, limit, user_sql=False, parameters=plan.parameters
        )
        found = _tasks(plan, result.rows, set())
    finally:
        client.close()
    _log.info(
        "tasks.listed",
        job_id=result.job_id,
        bytes_processed=result.bytes_processed,
        bytes_billed=result.bytes_billed,
        rows=len(found),
        total_rows=result.total_rows,
        filters=list(plan.filters),
        names=names,
    )
    return TaskList(
        tasks=tuple(found),
        total_rows=result.total_rows,
        truncated=result.truncated,
        hidden_fields=plan.missing,
        job_id=result.job_id,
        bytes_processed=result.bytes_processed,
        bytes_billed=result.bytes_billed,
    )


class TaskPages:
    """I task di :func:`iter_tasks`, a pagine, letti mentre si consumano.

    Ogni pagina è un elenco di :class:`Task`. Il client BigQuery si chiude quando le pagine
    finiscono, quando una pagina fallisce o con :meth:`close`, da chiamare sempre se non si leggono
    tutte. Si usa una volta sola.

    Attributes:
        fields: i campi letti, nell'ordine chiesto o in quello dei campi del task.
        hidden_fields: i campi vuoti perché nascosti, non scelti o perché i nomi non sono stati
            chiesti.
    """

    def __init__(self, plan: _Plan, pages: reading.QueryPages) -> None:
        self._plan = plan
        self._pages = pages
        self.fields: tuple[str, ...] = plan.read
        self.hidden_fields: tuple[str, ...] = plan.missing
        self._iterator = self._read()

    def __iter__(self) -> Iterator[list[Task]]:
        return self._iterator

    def close(self) -> None:
        """Smette di leggere e chiude il client; chiamarla più volte non fa danni."""
        self._iterator.close()
        self._pages.close()

    def _read(self) -> Generator[list[Task]]:
        seen: set[Any] = set()
        try:
            for rows in self._pages:
                yield _tasks(self._plan, rows, seen)
        finally:
            self._pages.close()


def _start_pages(plan: _Plan, client: Any, target: Any) -> reading.QueryPages:
    """Schemi, prova a secco, job e pagine; se qualcosa fallisce chiude il client."""
    try:
        _check(client, target, plan)
        job = reading._start(client, plan.sql, target, user_sql=False, parameters=plan.parameters)
        with bigquery_errors("BigQuery", limit=target.limit):
            iterator = job.result(retry=READ_RETRY)
        _progress.report("Reading rows")
    except BaseException:
        client.close()
        raise
    return reading.QueryPages(client, job, iterator, target.limit)


def iter_tasks(
    resolved: ResolvedProfile,
    task_filter: TaskFilter | None = None,
    *,
    names: bool = False,
    fields: Iterable[str] | None = None,
) -> TaskPages:
    """I task che corrispondono al filtro, come :func:`list_tasks`, ma a pagine.

    Serve a leggere molti task senza tenerli tutti in memoria. Controllo degli schemi, prova a
    secco e job avvengono subito; le pagine si leggono mentre si consumano.

    Gli errori sono quelli di :func:`list_tasks`; durante le pagine, ``BigQueryError`` e
    ``ViewSchemaError`` arrivano dall'iterazione.
    """
    target = reading._target(resolved)
    plan = _plan(
        target,
        task_filter or TaskFilter(),
        names=names,
        hidden_columns=resolved.settings.hidden_columns,
        fields=fields,
    )
    client = auth.bigquery_client(resolved)
    return TaskPages(plan, _start_pages(plan, client, target))


def get_task(
    resolved: ResolvedProfile,
    task_id: int,
    *,
    names: bool = False,
    fields: Iterable[str] | None = None,
) -> Task:
    """Il task con l'id dato, anche se cancellato.

    Args:
        resolved: il profilo risolto; servono ``project`` e ``read_dataset``.
        task_id: l'id del task, lo stesso dell'API di Interacta.
        names: se leggere i nomi di chi ha in carico il task.
        fields: i campi da leggere, come in :func:`list_tasks`.

    Raises:
        TaskFilterError: l'id non è un intero; nessuna richiesta. Zero e negativi si leggono
            come gli altri, e non si trovano.
        FieldSelectionError: la scelta dei campi non è valida; nessuna richiesta.
        TaskNotFoundError: nessun task ha quell'id.
        ViewSchemaError: la vista ha più righe per quell'id, o colonne diverse da quelle attese.
        BigQueryError: come in :func:`list_tasks`, con gli altri errori della lettura.
    """
    if type(task_id) is not int:
        raise TaskFilterError("invalid task id: it must be an integer")
    target = reading._target(resolved)
    plan = _plan(
        target,
        TaskFilter(),
        names=names,
        hidden_columns=resolved.settings.hidden_columns,
        fields=fields,
        task_id=task_id,
    )
    client = auth.bigquery_client(resolved)
    try:
        _check(client, target, plan)
        result = reading._run(
            client, plan.sql, target, None, user_sql=False, parameters=plan.parameters
        )
    finally:
        client.close()
    if not result.rows:
        raise TaskNotFoundError(task_id)
    if len(result.rows) > 1:
        raise ViewSchemaError(
            f"the view '{FACT}' has more rows for one task: "
            "the view does not have the expected content"
        )
    (task,) = _tasks(plan, result.rows, set())
    _log.info("tasks.read", job_id=result.job_id, bytes_billed=result.bytes_billed, names=names)
    return task


def _export_rows(
    pages: TaskPages, fields: tuple[str, ...], zone: Any
) -> Iterator[list[dict[str, Any]]]:
    for page in pages:
        rows = []
        for task in page:
            row = task.model_dump(include=set(fields))
            for name in _DATE_FIELDS:
                if name in row:
                    row[name] = _typed_views.in_zone(row[name], zone)
            rows.append({name: row[name] for name in fields})
        yield rows


def export_tasks(  # noqa: PLR0913  (filtro, nomi e fuso si aggiungono a quelli dell'export)
    resolved: ResolvedProfile,
    path: Path,
    fmt: str | None = None,
    task_filter: TaskFilter | None = None,
    *,
    names: bool = False,
    fields: Iterable[str] | None = None,
    timezone: str | None = None,
) -> int:
    """Scrive su file tutti i task che corrispondono al filtro, a pagine.

    Le colonne hanno i nomi dei campi letti; ``max_rows`` del profilo non si applica. Le date sono
    in UTC, o nel fuso ``timezone``; nel Parquet sono ``TIMESTAMP`` con quel fuso. Formato,
    libreria facoltativa e fuso si controllano prima di ogni richiesta di rete.

    Args:
        resolved: il profilo risolto.
        path: il file; uno esistente si sostituisce solo a scrittura finita.
        fmt: il formato; ``None`` lo deduce dall'estensione.
        task_filter: quali task scrivere; tutti i task non cancellati se manca.
        names: se scrivere anche i nomi di chi ha in carico il task.
        fields: i campi da scrivere, come in :func:`list_tasks`; le colonne ne seguono l'ordine.
        timezone: il fuso delle date (nome IANA); UTC se manca.

    Returns:
        Il numero di task scritti.

    Raises:
        ExportFormatError: formato sconosciuto o non deducibile.
        ConfigurationError: manca la libreria del formato, o un campo del profilo.
        ValueError: il fuso non è conosciuto.
        FieldSelectionError: la scelta dei campi non è valida; nessuna richiesta.
        BigQueryError: come in :func:`list_tasks`, con gli altri errori della lettura; il file
            precedente resta com'era.
    """
    chosen = export.export_format(path, fmt)
    export.require_format_library(chosen)
    zone = _typed_views.display_zone(timezone) or UTC
    with atomic(path) as temporary:
        pages = iter_tasks(resolved, task_filter, names=names, fields=fields)
        try:
            schema = _typed_views.export_schema(Task, pages.fields)
            count = export.write_file(
                temporary,
                chosen,
                schema,
                _export_rows(pages, pages.fields, zone),
                timezone=timezone or "UTC",
            )
        finally:
            pages.close()
    _log.info("tasks.exported", format=chosen, rows=count)
    return count
