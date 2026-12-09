# SPDX-License-Identifier: Apache-2.0
"""Comandi ``config``: lettura e scrittura dei profili."""

from __future__ import annotations

import typer

from pynteracta_dtm.cli._common import (
    OutputFormat,
    config_errors,
    get_state,
    print_json,
    print_table,
)

app = typer.Typer(help="Manage configuration profiles.", no_args_is_help=True)


@app.command("show")
def show(ctx: typer.Context) -> None:
    """Show the resolved profile: every field, its effective value and where it comes from."""
    state = get_state(ctx)
    with config_errors():
        resolved = state.resolve()
    values = resolved.settings.model_dump(mode="json")
    if state.output is OutputFormat.JSON:
        print_json(
            {
                "profile": resolved.name,
                "config_file": str(resolved.config_file),
                "fields": {
                    name: {"value": value, "source": resolved.sources[name]}
                    for name, value in values.items()
                },
            }
        )
        return
    print_table(
        ["Key", "Value", "Source"],
        [(name, value, resolved.sources[name]) for name, value in values.items()],
        title=f"Profile '{resolved.name}' ({resolved.config_file})",
    )
