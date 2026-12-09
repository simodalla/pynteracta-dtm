# SPDX-License-Identifier: Apache-2.0
"""Comandi ``config``: lettura e scrittura dei profili."""

from __future__ import annotations

from typing import Annotated

import typer

from pynteracta_dtm.cli._common import (
    EXIT_GENERIC,
    OutputFormat,
    config_errors,
    fail,
    get_state,
    print_json,
    print_table,
)
from pynteracta_dtm.config import (
    DEFAULT_PROFILE,
    Profile,
    config_file_path,
    read_file_values,
    resolve_profile_name,
)
from pynteracta_dtm.exceptions import ConfigurationError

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


@app.command("get")
def get(
    ctx: typer.Context,
    key: Annotated[str, typer.Argument(help="Profile key, e.g. project.")],
) -> None:
    """Print the value of KEY as written in the profile of the config file."""
    state = get_state(ctx)
    with config_errors():
        if key not in Profile.model_fields:
            raise ConfigurationError(
                f"unknown key '{key}': valid keys are {', '.join(Profile.model_fields)}"
            )
        config, raw = read_file_values(state.config_file)
        name = resolve_profile_name(state.profile, state.config_file)
        if name not in config.profiles and name != DEFAULT_PROFILE:
            path = config_file_path(state.config_file)
            raise ConfigurationError(f"profile '{name}' not found in {path}")
    values = raw.get("profiles", {}).get(name, {})
    if key not in values:
        raise fail(f"'{key}' is not set in profile '{name}'; see 'config show'", EXIT_GENERIC)
    if state.output is OutputFormat.JSON:
        print_json({"profile": name, "key": key, "value": values[key]})
    else:
        typer.echo(str(values[key]))


@app.command("list")
def list_profiles(ctx: typer.Context) -> None:
    """List the profiles of the config file and their keys; '*' marks the current one."""
    state = get_state(ctx)
    with config_errors():
        config, raw = read_file_values(state.config_file)
    profiles: dict[str, dict[str, object]] = raw.get("profiles", {})
    if state.output is OutputFormat.JSON:
        print_json({"current_profile": config.current_profile, "profiles": profiles})
        return
    rows: list[tuple[object, ...]] = []
    for name, values in profiles.items():
        label = f"{name} *" if name == config.current_profile else name
        if not values:
            rows.append((label, None, None))
        rows.extend((label, key, value) for key, value in values.items())
    print_table(["Profile", "Key", "Value"], rows, title="Configuration profiles")
