# SPDX-License-Identifier: Apache-2.0
"""Comandi ``content``: il repository dei contenuti (spec 06)."""

from __future__ import annotations

import typer

from pynteracta_dtm import content
from pynteracta_dtm.cli._common import OutputFormat, get_state, print_json, view_errors

app = typer.Typer(
    help="Manage the content repository, which keeps the custom views as files.",
    no_args_is_help=True,
)


@app.callback()
def _group() -> None:
    """Tiene ``content`` un gruppo anche con un solo comando."""


@app.command("init")
def init_command(ctx: typer.Context) -> None:
    """Prepare the content repository in the content_dir of the profile.

    Creates the views directory, AGENTS.md (a template for your conventions) and CLAUDE.md.
    Existing files are never overwritten.
    """
    state = get_state(ctx)
    with view_errors(state):
        result = content.init_content(state.resolve())
    if state.output is OutputFormat.JSON:
        print_json(content.to_json(result))
        return
    typer.echo(f"Content repository: {result.directory}")
    for name in result.created:
        typer.echo(f"Created {name}")
    for name in result.skipped:
        typer.echo(f"Skipped {name} (already exists)")
