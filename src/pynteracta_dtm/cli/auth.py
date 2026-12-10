# SPDX-License-Identifier: Apache-2.0
"""Comandi ``auth``: login Google per BigQuery, stato e chiusura della sessione."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer

from pynteracta_dtm import auth
from pynteracta_dtm.cli._common import auth_errors, config_errors, get_state

app = typer.Typer(
    help="Sign in to Google for BigQuery, check and close the session.", no_args_is_help=True
)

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
        float,
        typer.Option("--timeout", min=1, help="Seconds to wait for the consent in the browser."),
    ] = 300.0,
) -> None:
    """Sign in to Google with the profile's OAuth client and save the session."""
    state = get_state(ctx)
    with config_errors():
        resolved = state.resolve()
    with auth_errors(state):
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
                timeout=timeout,
            )
    account = result.account or "an unknown account"
    typer.echo(
        f"Signed in as {account} on profile '{result.profile}' ({result.store}: {result.location})."
    )
