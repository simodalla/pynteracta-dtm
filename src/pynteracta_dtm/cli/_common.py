# SPDX-License-Identifier: Apache-2.0
"""Parti comuni dei comandi della CLI: stato globale, codici di uscita, errori e uscita a video."""

from __future__ import annotations

import json
from collections.abc import Generator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import Any

import typer
from rich.console import Console
from rich.table import Table

from pynteracta_dtm.config import ResolvedProfile, resolve_profile
from pynteracta_dtm.exceptions import ConfigurationError

EXIT_SUCCESS = 0
EXIT_GENERIC = 1
EXIT_USAGE = 2  # errore d'uso: lo produce Typer (comando, opzione o valore non previsti)
EXIT_CONFIG = 3


class LogLevel(StrEnum):
    """Livello dei log della CLI, dall'opzione globale ``--log-level``."""

    DEBUG = "debug"
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"
    CRITICAL = "critical"


class OutputFormat(StrEnum):
    """Formato dell'uscita a video dei comandi che stampano dati."""

    TABLE = "table"
    JSON = "json"


@dataclass
class CliState:
    """Opzioni globali della CLI, messe dal callback radice in ``ctx.obj``.

    ``fields`` contiene gli override dei campi del profilo dati con le opzioni globali, come
    testo: la convalida la fa il profilo, così un valore sbagliato dà il codice 3.
    """

    profile: str | None = None
    config_file: Path | None = None
    output: OutputFormat = OutputFormat.TABLE
    fields: dict[str, str | None] = field(default_factory=dict)

    def overrides(self) -> dict[str, str]:
        """Gli override effettivamente dati sulla riga di comando."""
        return {name: value for name, value in self.fields.items() if value is not None}

    def resolve(self) -> ResolvedProfile:
        """Risolve il profilo con le opzioni globali come livello più alto."""
        return resolve_profile(
            self.profile, config_file=self.config_file, overrides=self.overrides()
        )


def get_state(ctx: typer.Context) -> CliState:
    """Lo stato globale del comando; vuoto se il comando è invocato senza il callback radice."""
    state = ctx.find_root().obj
    return state if isinstance(state, CliState) else CliState()


def fail(message: str, code: int) -> typer.Exit:
    """Scrive ``Error: <message>`` sullo standard error e prepara l'uscita con ``code``."""
    typer.echo(f"Error: {message}", err=True)
    return typer.Exit(code)


@contextmanager
def config_errors() -> Generator[None]:
    """Traduce una :class:`ConfigurationError` nel messaggio su stderr e nel codice 3."""
    try:
        yield
    except ConfigurationError as exc:
        raise fail(str(exc), EXIT_CONFIG) from None


def print_json(data: Any) -> None:
    """Stampa ``data`` come documento JSON sullo standard output, senza Rich."""
    typer.echo(json.dumps(data, indent=2, ensure_ascii=False))


def print_table(
    columns: Sequence[str], rows: Sequence[Sequence[object]], *, title: str | None = None
) -> None:
    """Stampa una tabella leggibile; ``None`` diventa una cella vuota."""
    table = Table(*columns, title=title)
    for row in rows:
        table.add_row(*("" if cell is None else str(cell) for cell in row))
    Console().print(table)
