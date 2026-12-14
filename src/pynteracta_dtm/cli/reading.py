# SPDX-License-Identifier: Apache-2.0
"""Comandi ``query`` e ``preview``: lettura del datamart (spec 05)."""

from __future__ import annotations

import sys
from enum import StrEnum
from pathlib import Path
from typing import Annotated, Any

import typer

from pynteracta_dtm import export, reading
from pynteracta_dtm.cli._common import (
    CliState,
    OutputFormat,
    get_state,
    print_json,
    print_table,
    read_errors,
)
from pynteracta_dtm.config import ResolvedProfile


def _sql_text(sql: str | None, file: str | None) -> str:
    """Il SQL dall'argomento o da ``--file`` (``-`` per lo standard input): uno solo dei due."""
    if (sql is None) == (file is None):
        raise typer.BadParameter("give the SQL exactly once: as an argument or with --file")
    if sql is not None:
        return sql
    if file == "-":
        return str(sys.stdin.read())
    try:
        return Path(str(file)).read_text(encoding="utf-8")
    except OSError as exc:
        raise typer.BadParameter(
            f"cannot read '{file}' ({type(exc).__name__})", param_hint="--file"
        ) from None


def rows_shown(resolved: ResolvedProfile, option: int | None, default: int | None = None) -> int:
    """Le righe da mostrare: ``--max-rows`` (o ``default``) solo al ribasso rispetto al profilo."""
    cap = resolved.settings.max_rows
    wanted = option if option is not None else default
    return cap if wanted is None else min(wanted, cap)


def print_result(state: CliState, result: reading.ReadResult) -> None:
    """Le righe in tabella o in JSON, con l'avviso su stderr se ne mancano."""
    names = [column.name for column in result.columns]
    if state.output is OutputFormat.JSON:
        print_json([export.json_value(row) for row in result.rows])
    else:
        print_table(names, [[export.text_value(row.get(n)) for n in names] for row in result.rows])
    if result.truncated:
        typer.echo(
            f"Warning: showing {len(result.rows)} of {result.total_rows} rows; "
            "use --export to write them all",
            err=True,
        )


_MAX_ROWS_HELP = "Show at most N rows; never more than max_rows of the profile."


def query(
    ctx: typer.Context,
    sql: Annotated[
        str | None, typer.Argument(help="The SQL of a single read (SELECT).", show_default=False)
    ] = None,
    file: Annotated[
        str | None,
        typer.Option("--file", metavar="PATH", help="Read the SQL from PATH; '-' for stdin."),
    ] = None,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help="Only estimate the bytes the query would process."),
    ] = False,
    max_rows: Annotated[
        int | None, typer.Option("--max-rows", min=1, metavar="N", help=_MAX_ROWS_HELP)
    ] = None,
) -> None:
    """Run a read-only SQL query on the datamart, within the bytes billed cap.

    Unqualified table names are in the read dataset of the profile.
    """
    state = get_state(ctx)
    text = _sql_text(sql, file)
    if dry_run:
        with read_errors(state):
            plan = reading.dry_run(state.resolve(), text)
        if state.output is OutputFormat.JSON:
            print_json(reading.to_json(plan))
        else:
            values: dict[str, Any] = reading.to_json(plan)
            print_table(
                ["Key", "Value"],
                [
                    (key, str(value).lower() if isinstance(value, bool) else value)
                    for key, value in values.items()
                ],
            )
        return
    with read_errors(state):
        resolved = state.resolve()
        result = reading.run_query(resolved, text, max_rows=rows_shown(resolved, max_rows))
    print_result(state, result)


class DatasetChoice(StrEnum):
    """Il dataset del profilo in cui cercare l'oggetto."""

    READ = "read"
    CUSTOM = "custom"


def preview(
    ctx: typer.Context,
    name: Annotated[str, typer.Argument(help="Table or view name, without project or dataset.")],
    dataset: Annotated[
        DatasetChoice,
        typer.Option("--dataset", help="Dataset of the profile to look in. Default: read."),
    ] = DatasetChoice.READ,
    max_rows: Annotated[
        int | None,
        typer.Option(
            "--max-rows",
            min=1,
            metavar="N",
            help="Show N rows (default 10); never more than max_rows of the profile.",
        ),
    ] = None,
) -> None:
    """Show a few rows of a table or view, without the hidden columns of the profile.

    Tables are read directly, at no cost; views with a capped query.
    """
    state = get_state(ctx)
    with read_errors(state):
        resolved = state.resolve()
        result = reading.preview(
            resolved,
            name,
            dataset=dataset.value,
            max_rows=rows_shown(resolved, max_rows, reading.PREVIEW_ROWS),
        )
    print_result(state, result)


def register(app: typer.Typer) -> None:
    """Registra i comandi della lettura sull'app radice."""
    app.command("query")(query)
    app.command("preview")(preview)
