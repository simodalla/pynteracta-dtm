# SPDX-License-Identifier: Apache-2.0
"""Comandi ``auth``: login Google per BigQuery, stato e chiusura della sessione."""

from __future__ import annotations

import dataclasses
from contextlib import nullcontext
from pathlib import Path
from typing import Annotated

import typer

from pynteracta_dtm import auth
from pynteracta_dtm.cli._common import (
    EXIT_AUTH,
    EXIT_BIGQUERY,
    OutputFormat,
    OutputOption,
    auth_errors,
    config_errors,
    fail,
    get_state,
    login_command,
    output_state,
    print_json,
    print_table,
)
from pynteracta_dtm.cli._progress import progress

app = typer.Typer(
    help="Sign in to Google for BigQuery, check and close the session.", no_args_is_help=True
)

_DEFAULT_TIMEOUT = 300.0

_NO_BROWSER_STEPS = (
    "To sign in without a browser on this machine:\n"
    "  1. open the URL below in a browser on another machine and give your consent;\n"
    "  2. the browser then fails to load a page on 127.0.0.1: that is expected;\n"
    "  3. copy the full URL of that page from the address bar and paste it here.\n"
)


def _ask_client_secret() -> str:
    return str(typer.prompt("Client secret of the OAuth client", hide_input=True, err=True))


def _show_auth_url(url: str) -> None:
    typer.echo(f"Open this URL in a browser to sign in:\n{url}", err=True)


@app.command("login")
def login(
    ctx: typer.Context,
    client_file: Annotated[
        Path | None,
        typer.Option(
            "--client-file",
            help="JSON file of the organisation's OAuth desktop client, to read the secret from.",
        ),
    ] = None,
    replace_client_secret: Annotated[
        bool,
        typer.Option(
            "--replace-client-secret", help="Ask for the client secret again and replace it."
        ),
    ] = False,
    no_browser: Annotated[
        bool,
        typer.Option(
            "--no-browser",
            help="Sign in without a browser here: open the URL elsewhere and paste the result.",
        ),
    ] = False,
    timeout: Annotated[
        float | None,
        typer.Option(
            "--timeout",
            min=1,
            help="Seconds to wait for the consent in the browser (default 300). Not with "
            "--no-browser, which waits for the pasted URL.",
        ),
    ] = None,
) -> None:
    """Sign in to Google with the profile's OAuth client and save the session."""
    if no_browser and timeout is not None:
        raise typer.BadParameter(
            "applies to the browser sign-in only, not with --no-browser",
            param_hint="'--timeout'",
        )
    state = get_state(ctx)
    with config_errors():
        resolved = state.resolve()
    with auth_errors(state, login_hint=False):
        if no_browser:
            manual = auth.begin_manual_login(
                resolved,
                client_file=client_file,
                ask_client_secret=_ask_client_secret,
                replace_client_secret=replace_client_secret,
            )
            typer.echo(_NO_BROWSER_STEPS, err=True)
            typer.echo(f"{manual.auth_url}\n", err=True)
            pasted = typer.prompt(
                "Paste the URL of the page Google redirected to", hide_input=True, err=True
            )
            result = auth.complete_manual_login(resolved, manual, str(pasted))
        else:
            result = auth.login(
                resolved,
                client_file=client_file,
                ask_client_secret=_ask_client_secret,
                replace_client_secret=replace_client_secret,
                on_auth_url=_show_auth_url,
                timeout=_DEFAULT_TIMEOUT if timeout is None else timeout,
            )
    account = result.account or "an unknown account"
    typer.echo(
        f"Signed in as {account} on profile '{result.profile}' ({result.store}: {result.location})."
    )


def _yes_no(value: bool | None) -> str:
    return "unknown" if value is None else ("yes" if value else "no")


def _check_text(check: auth.CheckResult | None) -> str | None:
    if check is None:
        return None
    return "ok" if check.ok else f"failed: {check.message}"


@app.command("status")
def status(
    ctx: typer.Context,
    check: Annotated[
        bool,
        typer.Option(
            "--check",
            help="Also renew the session and test access to BigQuery (needs the network).",
        ),
    ] = False,
    output: OutputOption = None,
) -> None:
    """Show where the session is kept, for which account and since when."""
    state = output_state(ctx, output)
    with config_errors():
        resolved = state.resolve()
    with auth_errors(state), progress() if check else nullcontext():
        info = auth.session_status(resolved, check=check)
    if state.output is OutputFormat.JSON:
        print_json(dataclasses.asdict(info))
    else:
        print_table(
            ["Key", "Value"],
            [
                ("Profile", info.profile),
                ("Store", info.store),
                ("Location", info.location),
                ("Session", _yes_no(info.session)),
                ("Account", info.account),
                ("Signed in at", info.login_at),
                ("Problem", info.problem),
                ("Check", _check_text(info.check)),
            ],
            title=f"Google session of profile '{info.profile}'",
        )
    if info.check is not None and not info.check.ok:
        if info.check.error == "session":
            message = (info.check.message or "").rstrip(".")
            raise fail(f"{message}. Run '{login_command(state)}'.", EXIT_AUTH)
        raise fail(info.check.message or "BigQuery check failed", EXIT_BIGQUERY)


@app.command("logout")
def logout(
    ctx: typer.Context,
    revoke: Annotated[
        bool,
        typer.Option(
            "--revoke",
            help=(
                "Also revoke the session at Google. This revokes the consent given to the "
                "same OAuth client, so sessions of the same account with the same OAuth client "
                "end too, including those of pynteracta and on other machines."
            ),
        ),
    ] = False,
    forget_client_secret: Annotated[
        bool,
        typer.Option(
            "--forget-client-secret",
            help=(
                "Also remove the saved client secret. In the keychain it is kept when another "
                "profile uses the same OAuth client."
            ),
        ),
    ] = False,
) -> None:
    """Remove the profile's session from where it is kept."""
    state = get_state(ctx)
    with config_errors():
        resolved = state.resolve()
    with auth_errors(state):
        result = auth.logout(resolved, revoke=revoke, forget_client_secret=forget_client_secret)
    if result.removed:
        typer.echo(f"Signed out of profile '{result.profile}'.")
    else:
        typer.echo(f"No session for profile '{result.profile}'.")
    if result.revoked:
        typer.echo("Session revoked at Google.")
    if result.client_secret_removed:
        typer.echo("Client secret removed.")
    elif result.client_secret_shared_with:
        names = ", ".join(f"'{name}'" for name in result.client_secret_shared_with)
        typer.echo(
            f"Client secret kept: the same OAuth client is used by profile(s) {names}, "
            "which share the keychain entry of the secret."
        )
