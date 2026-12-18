# SPDX-License-Identifier: Apache-2.0
"""Comandi ``tables``: le tabelle materializzate dichiarate in ``tables/`` (spec 08)."""

from __future__ import annotations

from typing import Annotated

import typer

from pynteracta_dtm import tables
from pynteracta_dtm.cli._common import (
    EXIT_INVALID_VIEWS,
    OutputFormat,
    get_state,
    print_json,
    print_table,
    table_errors,
)

app = typer.Typer(
    help="Copy views of the content repository into tables of the custom dataset, as declared "
    "in tables/. Only 'materialize' writes to BigQuery.",
    no_args_is_help=True,
)


@app.callback()
def _group() -> None:
    """Tiene ``tables`` un gruppo anche con un solo comando."""


def _warn(message: str) -> None:
    typer.echo(f"Warning: {message}", err=True)


@app.command("check")
def check_command(
    ctx: typer.Context,
    names: Annotated[
        list[str] | None,
        typer.Argument(help="Tables to check. Default: all of them.", show_default=False),
    ] = None,
) -> None:
    """Check the table declarations, with a free dry run of their source views.

    Exits with 7 if at least one declaration is not valid.
    """
    state = get_state(ctx)
    with table_errors(state):
        results = tables.check_tables(state.resolve(), names or ())
    for result in results:
        for warning in result.warnings:
            _warn(f"'{result.name}': {warning}")
    if state.output is OutputFormat.JSON:
        print_json(tables.to_json(results))
    else:
        print_table(
            ["Table", "Outcome", "Estimated bytes", "Limit", "Reason"],
            [(r.name, r.outcome, r.estimated_bytes, r.limit, r.reason) for r in results],
        )
    if any(result.outcome == "invalid" for result in results):
        raise typer.Exit(EXIT_INVALID_VIEWS)
