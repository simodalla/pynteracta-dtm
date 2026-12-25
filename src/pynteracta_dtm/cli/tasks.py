# SPDX-License-Identifier: Apache-2.0
"""Comandi ``tasks list`` e ``tasks get``: lettura tipizzata dei task (spec 10)."""

from __future__ import annotations

import re
from collections.abc import Generator, Sequence
from contextlib import contextmanager
from datetime import date, datetime, time, tzinfo
from enum import StrEnum
from typing import Annotated, Any

import typer
from typer.core import TyperCommand

from pynteracta_dtm import _typed_views, export, tasks
from pynteracta_dtm.cli._common import (
    EXIT_GENERIC,
    EXIT_INVALID_VIEWS,
    EXIT_USAGE,
    CliState,
    FieldsOption,
    OutputFormat,
    OutputOption,
    fail,
    field_list,
    output_state,
    print_json,
    print_table,
    read_errors,
)
from pynteracta_dtm.cli._progress import progress
from pynteracta_dtm.cli.reading import (
    ExportFormatOption,
    ExportOption,
    _export_format,
    _write,
    rows_shown,
)
from pynteracta_dtm.exceptions import (
    HiddenFieldsError,
    TaskFilterError,
    TaskNotFoundError,
    ViewSchemaError,
)

app = typer.Typer(
    help=(
        "Read the tasks of every community, as typed records. "
        "The names and emails of the assignees come only with --names."
    ),
    no_args_is_help=True,
)


@contextmanager
def task_errors(state: CliState) -> Generator[None]:
    """Come :func:`read_errors`, più gli errori delle letture tipizzate.

    Schema inatteso → 7; task non trovato → 1; filtro non valido o campi tutti nascosti → 2.
    """
    try:
        with read_errors(state):
            yield
    except ViewSchemaError as exc:
        raise fail(str(exc), EXIT_INVALID_VIEWS) from None
    except TaskNotFoundError as exc:
        raise fail(str(exc), EXIT_GENERIC) from None
    except (TaskFilterError, HiddenFieldsError) as exc:
        raise fail(str(exc), EXIT_USAGE) from None


class StateChoice(StrEnum):
    """Lo stato dei task da leggere."""

    OPEN = "open"
    DONE = "done"
    ALL = "all"


_DATE_HELP = "ISO 8601 date or date-time; without an offset, in the display time zone."

TimezoneOption = Annotated[
    str | None,
    typer.Option(
        "--timezone",
        metavar="NAME",
        help="IANA time zone of the dates on screen and of dates without an offset "
        "(default: the machine's); in exports, of the dates written (default: UTC).",
    ),
]
NamesOption = Annotated[
    bool,
    typer.Option(
        "--names",
        help="Also read first name, last name and email of the assignee user and the name of "
        "the assignee group. Use only when the names are needed.",
    ),
]


def _zone(name: str | None) -> tzinfo | None:
    """Il fuso di ``--timezone``, o ``None`` per quello della macchina; sconosciuto → 2."""
    try:
        return _typed_views.display_zone(name)
    except ValueError as exc:
        raise typer.BadParameter(str(exc), param_hint="--timezone") from None


def _instant(
    text: str | None, zone: tzinfo | None, option: str, *, end_of_day: bool = False
) -> datetime | None:
    """La data di un'opzione come istante: un giorno vale dal suo inizio (o fino alla fine)."""
    if text is None:
        return None
    try:
        # Prima il giorno, in ogni forma di ISO 8601 (2030-01-31 o 20300131): datetime lo
        # leggerebbe come mezzanotte, e --due-to perderebbe il giorno.
        day = date.fromisoformat(text)
    except ValueError:
        try:
            value = datetime.fromisoformat(text)
        except ValueError:
            raise typer.BadParameter(
                "not an ISO 8601 date or date-time (such as 2030-01-31 or 2030-01-31T09:30)",
                param_hint=option,
            ) from None
    else:
        value = datetime.combine(day, time.max if end_of_day else time.min)
    return _typed_views.localize(value, zone)


def _row(task: tasks.Task, fields: Sequence[str], zone: tzinfo | None) -> dict[str, Any]:
    """I campi del task da mostrare, con le date nel fuso di visualizzazione."""
    values = task.model_dump(include=set(fields))
    return {
        name: _typed_views.in_zone(values[name], zone)
        if isinstance(values[name], datetime)
        else values[name]
        for name in fields
    }


# I campi della tabella di `tasks list` senza `--fields`: quelli dei nomi solo con `--names`.
SHORT_FIELDS = (
    "task_id",
    "post_id",
    "title",
    "state",
    "due_at",
    "assignee_user_id",
    "assignee_group_id",
    "community_id",
    "assignee_first_name",
    "assignee_last_name",
    "assignee_email",
    "assignee_group_name",
)


def _short_fields(hidden: Sequence[str], *, names: bool) -> list[str] | None:
    """I campi brevi che si possono mostrare, o ``None`` (tutti) se non ne resta nessuno."""
    allowed = tasks.read_fields(hidden, names=names)
    return [name for name in SHORT_FIELDS if name in allowed] or None


def list_command(  # noqa: PLR0913, PLR0917  (un parametro per opzione)
    ctx: typer.Context,
    state_filter: Annotated[
        StateChoice, typer.Option("--state", help="open, done or all.")
    ] = StateChoice.ALL,
    community: Annotated[
        list[int] | None,
        typer.Option("--community", metavar="ID", help="Community id; repeat for more."),
    ] = None,
    assignee_user: Annotated[
        list[int] | None,
        typer.Option("--assignee-user", metavar="ID", help="Assignee user id; repeat for more."),
    ] = None,
    assignee_group: Annotated[
        list[int] | None,
        typer.Option("--assignee-group", metavar="ID", help="Assignee group id; repeat for more."),
    ] = None,
    post: Annotated[
        list[int] | None,
        typer.Option("--post", metavar="ID", help="Post id; repeat for more."),
    ] = None,
    due_from: Annotated[
        str | None,
        typer.Option("--due-from", metavar="DATE", help=f"Due on or after. {_DATE_HELP}"),
    ] = None,
    due_to: Annotated[
        str | None,
        typer.Option(
            "--due-to",
            metavar="DATE",
            help=f"Due on or before; a date includes the whole day. {_DATE_HELP}",
        ),
    ] = None,
    modified_since: Annotated[
        str | None,
        typer.Option(
            "--modified-since", metavar="DATE", help=f"Modified on or after. {_DATE_HELP}"
        ),
    ] = None,
    include_deleted: Annotated[
        bool, typer.Option("--include-deleted", help="Also list the deleted tasks.")
    ] = False,
    names: NamesOption = False,
    fields: FieldsOption = None,
    timezone: TimezoneOption = None,
    max_rows: Annotated[
        int | None,
        typer.Option(
            "--max-rows",
            min=1,
            metavar="N",
            help="Show at most N tasks; never more than max_rows of the profile.",
        ),
    ] = None,
    export_path: ExportOption = None,
    export_format: ExportFormatOption = None,
    output: OutputOption = None,
) -> None:
    """List the tasks, ordered by id; deleted tasks are left out unless asked.

    Filters of different kinds must all match; repeated values of one filter match any.
    With --export every matching task is written to the file.

    Without --fields the table shows task_id, post_id, title, state, due_at, assignee_user_id,
    assignee_group_id and community_id, plus the names with --names; JSON and --export have
    every field.
    """
    state = output_state(ctx, output)
    zone = _zone(timezone)
    start = _instant(due_from, zone, "--due-from")
    end = _instant(due_to, zone, "--due-to", end_of_day=True)
    since = _instant(modified_since, zone, "--modified-since")
    if start is not None and end is not None and start > end:
        raise fail("invalid filter: --due-from is after --due-to", EXIT_USAGE)
    with task_errors(state):
        task_filter = tasks.TaskFilter(
            state=state_filter.value,
            community_ids=tuple(community or ()),
            assignee_user_ids=tuple(assignee_user or ()),
            assignee_group_ids=tuple(assignee_group or ()),
            post_ids=tuple(post or ()),
            due_from=start,
            due_to=end,
            modified_since=since,
            include_deleted=include_deleted,
        )
    fmt = _export_format(state, export_path, export_format)
    chosen = field_list(fields)
    with task_errors(state):
        resolved = state.resolve()
        hidden = resolved.settings.hidden_columns
        if export_path is not None and fmt is not None:
            _write(
                export_path,
                fmt,
                lambda: tasks.export_tasks(
                    resolved,
                    export_path,
                    fmt,
                    task_filter,
                    names=names,
                    fields=chosen,
                    timezone=timezone,
                ),
            )
            return
        if chosen is None and state.output is OutputFormat.TABLE:
            chosen = _short_fields(hidden, names=names)
        with progress():
            result = tasks.list_tasks(
                resolved,
                task_filter,
                names=names,
                fields=chosen,
                limit=rows_shown(resolved, max_rows),
            )
        shown = tasks.read_fields(hidden, names=names, fields=chosen)
    rows = [_row(task, shown, zone) for task in result.tasks]
    if state.output is OutputFormat.JSON:
        print_json([export.json_value(row) for row in rows])
    else:
        print_table(shown, [[export.text_value(row[name]) for name in shown] for row in rows])
    if result.truncated:
        typer.echo(
            f"Warning: showing {len(rows)} of {result.total_rows} rows; "
            "use --export to write them all",
            err=True,
        )


def get_command(  # noqa: PLR0913, PLR0917  (un parametro per opzione)
    ctx: typer.Context,
    task_id: Annotated[int, typer.Argument(metavar="ID", help="The task id, as in Interacta.")],
    names: NamesOption = False,
    fields: FieldsOption = None,
    timezone: TimezoneOption = None,
    output: OutputOption = None,
) -> None:
    """Show one task by id, also when it is deleted."""
    state = output_state(ctx, output)
    zone = _zone(timezone)
    chosen = field_list(fields)
    with task_errors(state):
        resolved = state.resolve()
        with progress():
            task = tasks.get_task(resolved, task_id, names=names, fields=chosen)
        shown = tasks.read_fields(resolved.settings.hidden_columns, names=names, fields=chosen)
    row = _row(task, shown, zone)
    if state.output is OutputFormat.JSON:
        print_json(export.json_value(row))
    else:
        print_table(["Field", "Value"], [(name, export.text_value(row[name])) for name in shown])


class _NegativeIdCommand(TyperCommand):
    """Un comando in cui un numero negativo (``tasks get -1``) è un argomento, non un'opzione.

    Click prenderebbe ``-1`` per un'opzione sconosciuta (uscita 2); la spec vuole che l'id si
    legga e non si trovi (uscita 1), come gli altri. I numeri negativi passano in fondo, dopo
    ``--``; le altre opzioni restano opzioni.
    """

    def parse_args(self, ctx: Any, args: list[str]) -> list[str]:
        if "--" not in args:
            numbers = [arg for arg in args if _NEGATIVE.fullmatch(arg)]
            if numbers:
                args = [arg for arg in args if not _NEGATIVE.fullmatch(arg)] + ["--", *numbers]
        return super().parse_args(ctx, args)


_NEGATIVE = re.compile(r"-\d+")

app.command("list")(list_command)
app.command("get", cls=_NegativeIdCommand)(get_command)
