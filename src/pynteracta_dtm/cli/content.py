# SPDX-License-Identifier: Apache-2.0
"""Comandi ``content`` e ``guide``: repository dei contenuti e guida per gli agenti (spec 06)."""

from __future__ import annotations

import typer

from pynteracta_dtm import __version__, content
from pynteracta_dtm.cli._common import (
    OutputFormat,
    OutputOption,
    output_state,
    print_json,
    view_errors,
)

app = typer.Typer(
    help=(
        "Manage the content repository, which keeps the custom views as files and the "
        "declarations of the materialized tables and of the exports."
    ),
    no_args_is_help=True,
)


@app.callback()
def _group() -> None:
    """Tiene ``content`` un gruppo anche con un solo comando."""


@app.command("init")
def init_command(ctx: typer.Context, output: OutputOption = None) -> None:
    """Prepare the content repository in the content_dir of the profile.

    Creates the views/, tables/ and exports/ directories, AGENTS.md (a template for your
    conventions) and CLAUDE.md. Existing files are never overwritten.
    """
    state = output_state(ctx, output)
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


def guide(ctx: typer.Context, output: OutputOption = None) -> None:
    """Print the guide for coding agents: commands, view files, limits and exit codes."""
    text = content.guide_text()
    if output_state(ctx, output).output is OutputFormat.JSON:
        print_json({"version": __version__, "guide": text})
        return
    typer.echo(text, nl=False)


def register(root: typer.Typer) -> None:
    """Registra ``guide`` sull'app radice."""
    root.command("guide")(guide)
