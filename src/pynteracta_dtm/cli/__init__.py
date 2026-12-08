# SPDX-License-Identifier: Apache-2.0
"""Radice della CLI: app Typer e opzioni globali.

I sottocomandi delle spec successive entrano come moduli di questo pacchetto e si registrano
sull'``app`` definita qui.
"""

from typing import Annotated

import typer

from pynteracta_dtm import __version__

app = typer.Typer(
    name="pynteracta-dtm",
    help="Unofficial command-line client for the Interacta™ BigQuery datamart.",
)


def _version_callback(value: bool) -> None:
    if value:
        typer.echo(f"pynteracta-dtm {__version__}")
        raise typer.Exit()


@app.callback(invoke_without_command=True)
def _main(
    ctx: typer.Context,
    version: Annotated[
        bool,
        typer.Option(
            "--version",
            help="Show the pynteracta-dtm version and exit.",
            callback=_version_callback,
            is_eager=True,
        ),
    ] = False,
) -> None:
    # Senza argomenti si mostra l'aiuto e si esce con 0: `no_args_is_help=True` mostrerebbe lo
    # stesso testo ma uscirebbe con il codice 2 di un errore d'uso.
    if ctx.invoked_subcommand is None:
        typer.echo(ctx.get_help())
