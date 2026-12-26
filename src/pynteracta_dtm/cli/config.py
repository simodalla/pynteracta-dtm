# SPDX-License-Identifier: Apache-2.0
"""Comandi ``config``: lettura e scrittura dei profili."""

from __future__ import annotations

from typing import Annotated

import typer

from pynteracta_dtm.cli._common import (
    EXIT_GENERIC,
    OutputFormat,
    OutputOption,
    config_errors,
    fail,
    get_state,
    output_state,
    print_json,
    print_table,
)
from pynteracta_dtm.config import (
    DEFAULT_PROFILE,
    Profile,
    add_profile,
    config_file_path,
    read_file_values,
    remove_profile,
    resolve_profile_name,
    set_profile_value,
    use_profile,
)
from pynteracta_dtm.exceptions import ConfigurationError

app = typer.Typer(help="Manage configuration profiles.", no_args_is_help=True)


@app.command("show")
def show(ctx: typer.Context, output: OutputOption = None) -> None:
    """Show the resolved profile: every field, its effective value and where it comes from."""
    state = output_state(ctx, output)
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
        [(name, _as_text(value), resolved.sources[name]) for name, value in values.items()],
        title=f"Profile '{resolved.name}' ({resolved.config_file})",
    )


def _as_text(value: object) -> object:
    """Un elenco (``hidden_columns``) come testo separato da virgole, nelle uscite in tabella."""
    if isinstance(value, list | tuple):
        return ", ".join(str(item) for item in value)
    return value


@app.command("get")
def get(
    ctx: typer.Context,
    key: Annotated[str, typer.Argument(help="Profile key, e.g. project.")],
    output: OutputOption = None,
) -> None:
    """Print the value of KEY as written in the profile of the config file."""
    state = output_state(ctx, output)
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
        typer.echo(str(_as_text(values[key])))


@app.command("list")
def list_profiles(ctx: typer.Context, output: OutputOption = None) -> None:
    """List the profiles of the config file and their keys; '*' marks the current one."""
    state = output_state(ctx, output)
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
        rows.extend((label, key, _as_text(value)) for key, value in values.items())
    print_table(["Profile", "Key", "Value"], rows, title="Configuration profiles")


@app.command("set")
def set_value(
    ctx: typer.Context,
    key: Annotated[str, typer.Argument(help="Profile key, e.g. project.")],
    value: Annotated[str, typer.Argument(help="Value to write.")],
) -> None:
    """Write KEY = VALUE in the profile, creating the file and the profile if needed."""
    state = get_state(ctx)
    with config_errors():
        name = set_profile_value(key, value, profile=state.profile, config_file=state.config_file)
    typer.echo(f"Set {key} in profile '{name}' ({config_file_path(state.config_file)}).")


@app.command("add-profile")
def add(
    ctx: typer.Context,
    name: Annotated[str, typer.Argument(help="Name of the new profile.")],
) -> None:
    """Add an empty profile."""
    state = get_state(ctx)
    with config_errors():
        add_profile(name, config_file=state.config_file)
    typer.echo(f"Profile '{name}' added.")


@app.command("remove-profile")
def remove(
    ctx: typer.Context,
    name: Annotated[str, typer.Argument(help="Name of the profile to remove.")],
) -> None:
    """Remove a profile; removing the current one resets the current profile to 'default'."""
    state = get_state(ctx)
    with config_errors():
        was_current = remove_profile(name, config_file=state.config_file)
    typer.echo(f"Profile '{name}' removed.")
    if was_current:
        typer.echo(f"Current profile reset to '{DEFAULT_PROFILE}'.")


@app.command("use-profile")
def use(
    ctx: typer.Context,
    name: Annotated[str, typer.Argument(help="Name of the profile to make current.")],
) -> None:
    """Make NAME the current profile."""
    state = get_state(ctx)
    with config_errors():
        use_profile(name, config_file=state.config_file)
    typer.echo(f"Current profile set to '{name}'.")
