# SPDX-License-Identifier: Apache-2.0
"""Radice della CLI: app Typer e opzioni globali.

I sottocomandi entrano come moduli di questo pacchetto e si registrano sull'``app`` definita
qui. Le opzioni globali stanno prima del sottocomando e finiscono in uno stato condiviso
(``ctx.obj``) che i comandi leggono.
"""

import os
from pathlib import Path
from typing import Annotated, Any

import typer
from typer.core import TyperGroup

from pynteracta_dtm import __version__
from pynteracta_dtm.cli import auth as _auth_cli
from pynteracta_dtm.cli import catalog as _catalog_cli
from pynteracta_dtm.cli import config as _config_cli
from pynteracta_dtm.cli import content as _content_cli
from pynteracta_dtm.cli import export as _export_cli
from pynteracta_dtm.cli import reading as _reading_cli
from pynteracta_dtm.cli import tables as _tables_cli
from pynteracta_dtm.cli import tasks as _tasks_cli
from pynteracta_dtm.cli import views as _views_cli
from pynteracta_dtm.cli._common import (
    EXIT_CONFIG,
    OUTPUT_ENV,
    CliState,
    LogLevel,
    OutputFormat,
    fail,
)
from pynteracta_dtm.logging import LOG_LEVELS, configure_logging

_HELP = ("-h", "--help")
_HELP_REQUESTED = "pynteracta_dtm.help_requested"


class _RootGroup(TyperGroup):
    """Il gruppo radice: annota se la riga di comando chiede l'aiuto di un sottocomando.

    Il callback radice gira prima che il sottocomando legga il proprio ``--help`` (o ``-h``),
    quando gli argomenti non sono più nel contesto: si guardano qui, mentre il gruppo li legge.
    """

    # Il tipo del contesto è quello della copia di Click interna a Typer, che è privata.
    def parse_args(self, ctx: Any, args: list[str]) -> list[str]:
        ctx.meta[_HELP_REQUESTED] = any(option in args for option in _HELP)
        return super().parse_args(ctx, args)


app = typer.Typer(
    cls=_RootGroup,
    name="pynteracta-dtm",
    help="Unofficial command-line client for the Interacta™ BigQuery datamart.",
    context_settings={"help_option_names": list(_HELP)},
)
app.add_typer(_auth_cli.app, name="auth")
app.add_typer(_catalog_cli.app, name="catalog")
app.add_typer(_config_cli.app, name="config")
app.add_typer(_content_cli.app, name="content")
app.add_typer(_export_cli.app, name="export")
app.add_typer(_tables_cli.app, name="tables")
app.add_typer(_tasks_cli.app, name="tasks")
app.add_typer(_views_cli.app, name="views")
_reading_cli.register(app)
_content_cli.register(app)

_PROFILE_PANEL = "Profile overrides"
LOG_LEVEL_ENV = "PYNTERACTA_DTM_LOG_LEVEL"


def _setup_logging(option: LogLevel | None, *, help_requested: bool = False) -> None:
    """Configura i log: opzione, poi variabile d'ambiente, poi ``warning``.

    Una variabile non valida è un errore di configurazione, salvo quando si chiede solo
    l'aiuto di un sottocomando: allora si usa ``warning``, perché l'aiuto resti leggibile.
    """
    if option is not None:
        level = option.value
    else:
        level = os.environ.get(LOG_LEVEL_ENV, "").strip().lower() or "warning"
        if level not in LOG_LEVELS and help_requested:
            level = "warning"
        elif level not in LOG_LEVELS:
            raise fail(
                f"invalid value for {LOG_LEVEL_ENV}: use one of {', '.join(LOG_LEVELS)}",
                EXIT_CONFIG,
            )
    configure_logging(level)


def _version_callback(value: bool) -> None:
    if value:
        typer.echo(f"pynteracta-dtm {__version__}")
        raise typer.Exit()


@app.callback(invoke_without_command=True)
def _main(  # noqa: PLR0913, PLR0917  (un parametro per opzione globale)
    ctx: typer.Context,
    version: Annotated[
        bool,
        typer.Option(
            "--version",
            "-V",
            help="Show the pynteracta-dtm version and exit.",
            callback=_version_callback,
            is_eager=True,
        ),
    ] = False,
    profile: Annotated[
        str | None, typer.Option("--profile", help="Profile to use from the config file.")
    ] = None,
    config_file: Annotated[
        Path | None, typer.Option("--config-file", help="Path of the config file.")
    ] = None,
    output: Annotated[
        OutputFormat | None,
        typer.Option(
            "--output",
            "-o",
            help="Output format on screen (default: table), also accepted after the command. "
            f"The environment variable {OUTPUT_ENV} sets it when no option does.",
            show_default=False,
        ),
    ] = None,
    log_level: Annotated[
        LogLevel | None,
        typer.Option(
            "--log-level",
            metavar="LEVEL",
            help="Log level on stderr: debug, info, warning (default), error, critical.",
            case_sensitive=False,
        ),
    ] = None,
    project: Annotated[
        str | None,
        typer.Option("--project", help="BigQuery project id.", rich_help_panel=_PROFILE_PANEL),
    ] = None,
    read_dataset: Annotated[
        str | None,
        typer.Option("--read-dataset", help="Read-only dataset.", rich_help_panel=_PROFILE_PANEL),
    ] = None,
    custom_dataset: Annotated[
        str | None,
        typer.Option("--custom-dataset", help="Custom dataset.", rich_help_panel=_PROFILE_PANEL),
    ] = None,
    google_client_id: Annotated[
        str | None,
        typer.Option(
            "--google-client-id",
            help="Id of the organisation's OAuth desktop client.",
            rich_help_panel=_PROFILE_PANEL,
        ),
    ] = None,
    session_store: Annotated[
        str | None,
        typer.Option(
            "--session-store",
            help="Where the Google session is kept: keychain or file.",
            rich_help_panel=_PROFILE_PANEL,
        ),
    ] = None,
    session_dir: Annotated[
        str | None,
        typer.Option(
            "--session-dir",
            help="Session directory, when the session is kept in a file.",
            rich_help_panel=_PROFILE_PANEL,
        ),
    ] = None,
    max_bytes_billed: Annotated[
        str | None,
        typer.Option(
            "--max-bytes-billed",
            help="Cap on the bytes billed by each query.",
            rich_help_panel=_PROFILE_PANEL,
        ),
    ] = None,
    content_dir: Annotated[
        str | None,
        typer.Option(
            "--content-dir",
            help="Directory of the content repository.",
            rich_help_panel=_PROFILE_PANEL,
        ),
    ] = None,
    export_dir: Annotated[
        str | None,
        typer.Option(
            "--export-dir",
            help="Directory where export run writes the declared exports.",
            rich_help_panel=_PROFILE_PANEL,
        ),
    ] = None,
    pynteracta_profile: Annotated[
        str | None,
        typer.Option(
            "--pynteracta-profile",
            help="pynteracta profile used for field labels.",
            rich_help_panel=_PROFILE_PANEL,
        ),
    ] = None,
    max_rows: Annotated[
        str | None,
        typer.Option(
            "--max-rows",
            help=(
                "Cap on the rows shown on screen by query and preview; "
                "it can only lower the profile value."
            ),
            rich_help_panel=_PROFILE_PANEL,
        ),
    ] = None,
    hidden_columns: Annotated[
        str | None,
        typer.Option(
            "--hidden-columns",
            help=(
                "Comma-separated columns that preview never reads or shows, "
                "added to those of the profile."
            ),
            rich_help_panel=_PROFILE_PANEL,
        ),
    ] = None,
) -> None:
    _setup_logging(log_level, help_requested=bool(ctx.meta.get(_HELP_REQUESTED)))
    ctx.obj = CliState(
        profile=profile,
        config_file=config_file,
        output=output,
        fields={
            "project": project,
            "read_dataset": read_dataset,
            "custom_dataset": custom_dataset,
            "google_client_id": google_client_id,
            "session_store": session_store,
            "session_dir": session_dir,
            "max_bytes_billed": max_bytes_billed,
            "content_dir": content_dir,
            "export_dir": export_dir,
            "pynteracta_profile": pynteracta_profile,
            "max_rows": max_rows,
            "hidden_columns": hidden_columns,
        },
    )
    # Senza argomenti si mostra l'aiuto e si esce con 0: `no_args_is_help=True` mostrerebbe lo
    # stesso testo ma uscirebbe con il codice 2 di un errore d'uso.
    if ctx.invoked_subcommand is None:
        typer.echo(ctx.get_help())
