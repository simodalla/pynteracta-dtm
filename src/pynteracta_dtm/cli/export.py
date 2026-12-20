# SPDX-License-Identifier: Apache-2.0
"""Comandi ``export``: le esportazioni su file dichiarate in ``exports/`` (spec 09)."""

from __future__ import annotations

from typing import Annotated

import typer

from pynteracta_dtm import exports
from pynteracta_dtm.cli._common import (
    EXIT_INVALID_VIEWS,
    OutputFormat,
    export_errors,
    get_state,
    print_json,
    print_table,
)

app = typer.Typer(
    help="Write views and tables of the content repository to files, as declared in exports/. "
    "Nothing is written to BigQuery.",
    no_args_is_help=True,
)


@app.callback()
def _group() -> None:
    """Tiene ``export`` un gruppo anche con un solo comando."""


def _warn(message: str) -> None:
    typer.echo(f"Warning: {message}", err=True)


@app.command("check")
def check_command(
    ctx: typer.Context,
    names: Annotated[
        list[str] | None,
        typer.Argument(help="Exports to check. Default: all of them.", show_default=False),
    ] = None,
) -> None:
    """Check the export declarations, with a free dry run of their sources.

    Exits with 7 if at least one declaration is not valid.
    """
    state = get_state(ctx)
    with export_errors(state):
        results = exports.check_exports(state.resolve(), names or ())
    for result in results:
        for warning in result.warnings:
            _warn(f"'{result.name}': {warning}")
    if state.output is OutputFormat.JSON:
        print_json(exports.to_json(results))
    else:
        print_table(
            ["Export", "Outcome", "Estimate", "Limit", "Reason"],
            [(r.name, r.outcome, r.estimated_bytes, r.limit, r.reason) for r in results],
        )
    if any(result.outcome == "invalid" for result in results):
        raise typer.Exit(EXIT_INVALID_VIEWS)
