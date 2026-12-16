# SPDX-License-Identifier: Apache-2.0
"""Comandi ``views``: le viste personalizzate come file (spec 06)."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Annotated

import typer
from rich.markup import escape

from pynteracta_dtm import views
from pynteracta_dtm.cli._common import (
    OutputFormat,
    get_state,
    print_json,
    print_table,
    view_errors,
)

app = typer.Typer(
    help="Keep the custom views as files: import, check and compare them. BigQuery is only read.",
    no_args_is_help=True,
)


@app.callback()
def _group() -> None:
    """Tiene ``views`` un gruppo anche con un solo comando."""


def _warn(message: str) -> None:
    typer.echo(f"Warning: {message}", err=True)


def _table(columns: Sequence[str], rows: Sequence[Sequence[object]]) -> None:
    """Come ``print_table``, con le celle alla lettera: un motivo può avere parentesi quadre."""
    print_table(
        columns, [[None if cell is None else escape(str(cell)) for cell in row] for row in rows]
    )


@app.command("pull")
def pull_command(
    ctx: typer.Context,
    names: Annotated[
        list[str] | None,
        typer.Argument(help="Views to import. Default: all of them.", show_default=False),
    ] = None,
    force: Annotated[
        bool,
        typer.Option("--force", help="Replace the files that differ from the published view."),
    ] = False,
) -> None:
    """Import the published views of the custom dataset into the content repository.

    Files that differ from the published view are kept, unless --force is given.
    """
    state = get_state(ctx)
    with view_errors(state):
        results = views.pull_views(state.resolve(), names or (), force=force)
    for result in results:
        if result.outcome == "skipped":
            _warn(f"'{result.name}' was skipped: {result.reason}")
        elif result.outcome == "different" and force:
            _warn(f"the file of '{result.name}' was not written: {result.reason}")
        elif result.outcome == "different":
            detail = f" ({result.reason})" if result.reason else ""
            _warn(
                f"the file of '{result.name}' differs from the published view{detail} and was "
                "kept: compare them with 'views diff', or replace it with --force"
            )
    if state.output is OutputFormat.JSON:
        print_json([views.to_json(result) for result in results])
        return
    _table(["View", "Outcome", "Reason"], [(r.name, r.outcome, r.reason) for r in results])
