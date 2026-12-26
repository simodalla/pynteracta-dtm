# SPDX-License-Identifier: Apache-2.0
"""Parti comuni dei comandi della CLI: stato globale, codici di uscita, errori e uscita a video."""

from __future__ import annotations

import json
import os
import re
import shlex
import sys
from collections.abc import Generator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from enum import StrEnum
from pathlib import Path
from typing import Annotated, Any

import typer
from rich.console import Console
from rich.table import Table
from rich.text import Text

from pynteracta_dtm.config import (
    PROFILE_ENV,
    ResolvedProfile,
    config_file_path,
    load_config,
    resolve_profile,
)
from pynteracta_dtm.exceptions import (
    AuthenticationError,
    BigQueryError,
    ConfigurationError,
    CostLimitError,
    DeployOptionError,
    ExportFormatError,
    FieldSelectionError,
    PreviewError,
    QueryRejectedError,
    UnknownExportError,
    UnknownTableError,
    UnknownViewError,
)

EXIT_SUCCESS = 0
EXIT_GENERIC = 1
EXIT_USAGE = 2  # errore d'uso: lo produce Typer (comando, opzione o valore non previsti)
EXIT_CONFIG = 3
EXIT_AUTH = 4  # login non riuscito, sessione assente, scaduta o revocata
EXIT_BIGQUERY = 5  # errore di BigQuery o di rete verso Google e BigQuery
EXIT_COST = 6  # query rifiutata per costo: stima o job oltre il tetto ai byte
# `views`, `tables` ed `export`: almeno una vista, tabella o esportazione non è valida;
# `tasks`: una vista globale non ha lo schema atteso
EXIT_INVALID_VIEWS = 7
EXIT_DIFFERENCES = 8  # `views diff --exit-code`: almeno una vista non è uguale
EXIT_REFUSED = 9  # `views deploy`, `tables materialize`: rifiutata per proteggere ciò che c'è
EXIT_UNCERTAIN = 10  # `views deploy`, `tables materialize`: non si sa se una scrittura è avvenuta


OUTPUT_ENV = "PYNTERACTA_DTM_OUTPUT"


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
    testo: la convalida la fa il profilo, così un valore sbagliato dà il codice 3. ``output`` è
    ``None`` se l'opzione globale non è data: il formato lo risolve :func:`output_state`.
    """

    profile: str | None = None
    config_file: Path | None = None
    output: OutputFormat | None = None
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


OutputOption = Annotated[
    OutputFormat | None,
    typer.Option(
        "--output",
        "-o",
        help="Output format on screen; it wins over the global option.",
        show_default=False,
    ),
]


YesOption = Annotated[
    bool,
    typer.Option("--yes", "-y", help="Do not ask for confirmation. Checks still apply."),
]


FieldsOption = Annotated[
    str | None,
    typer.Option(
        "--fields",
        metavar="NAMES",
        help="Read and show only these fields, comma-separated, in this order. "
        "Hidden fields stay hidden.",
        show_default=False,
    ),
]


def field_list(option: str | None) -> list[str] | None:
    """I nomi di ``--fields``; ``None`` se manca. Un testo vuoto resta una scelta, senza nomi."""
    return None if option is None else option.split(",")


def _env_output() -> OutputFormat:
    """Il formato della variabile d'ambiente, o ``table`` se è assente o vuota; non valido → 3."""
    text = os.environ.get(OUTPUT_ENV, "").strip().lower()
    if not text:
        return OutputFormat.TABLE
    try:
        return OutputFormat(text)
    except ValueError:
        message = f"invalid value for {OUTPUT_ENV}: use one of {', '.join(OutputFormat)}"
        raise fail(message, EXIT_CONFIG) from None


def output_state(ctx: typer.Context, option: OutputFormat | None) -> CliState:
    """Lo stato del comando con il formato risolto.

    Vale l'opzione dopo il comando (``option``), poi quella globale, poi la variabile d'ambiente,
    poi ``table``. La variabile si legge solo se decide: una non valida non impedisce di usare
    un'opzione. Va chiamata per prima dai comandi che usano il formato.
    """
    state = get_state(ctx)
    return replace(state, output=option or state.output or _env_output())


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


def login_command(state: CliState) -> str:
    """Il comando per rifare il login sulla stessa configurazione del comando fallito.

    Ripete ``--config-file`` se il file è diverso da quello che si userebbe senza l'opzione,
    ``--profile`` se senza l'opzione il profilo cambia (viene da ``PYNTERACTA_DTM_PROFILE``,
    poi dal file) e gli override del profilo dati sulla riga di comando.
    """
    parts = ["pynteracta-dtm"]
    if state.config_file is not None and config_file_path(state.config_file) != config_file_path():
        parts += ["--config-file", shlex.quote(str(state.config_file))]
    try:
        current: str | None = load_config(state.config_file).current_profile
    except ConfigurationError:
        current = None
    default = os.environ.get(PROFILE_ENV, "").strip() or current
    chosen = state.profile or default
    if chosen and chosen != default:
        parts += ["--profile", shlex.quote(chosen)]
    for name, value in state.overrides().items():
        parts += [f"--{name.replace('_', '-')}", shlex.quote(value)]
    return " ".join([*parts, "auth", "login"])


@contextmanager
def auth_errors(state: CliState, *, login_hint: bool = True) -> Generator[None]:
    """Traduce gli errori dell'autenticazione e di BigQuery nei codici di uscita 3, 4, 5 e 6.

    Per un errore di sessione il messaggio aggiunge il comando per rifare il login, salvo
    ``login_hint=False``: lo usa ``auth login``, dove il comando è quello appena lanciato.
    """
    try:
        yield
    except ConfigurationError as exc:
        raise fail(str(exc), EXIT_CONFIG) from None
    except AuthenticationError as exc:
        if not login_hint:
            raise fail(str(exc), EXIT_AUTH) from None
        message = str(exc).rstrip(".")
        raise fail(f"{message}. Run '{login_command(state)}'.", EXIT_AUTH) from None
    except BigQueryError as exc:
        raise fail(str(exc), EXIT_BIGQUERY) from None
    except CostLimitError as exc:
        raise fail(str(exc), EXIT_COST) from None


@contextmanager
def read_errors(state: CliState) -> Generator[None]:
    """Come :func:`auth_errors`, più i rifiuti della lettura, dei campi e dell'export (2)."""
    try:
        with auth_errors(state):
            yield
    except (QueryRejectedError, PreviewError, ExportFormatError, FieldSelectionError) as exc:
        raise fail(str(exc), EXIT_USAGE) from None


@contextmanager
def view_errors(state: CliState, *, action: str = "write") -> Generator[None]:
    """Come :func:`auth_errors`, più gli errori d'uso sulle viste (2) e quelli sui file (1).

    ``action`` dice nel messaggio che cosa fa il comando con i file: ``write`` o ``read``.
    """
    try:
        with auth_errors(state):
            yield
    except (UnknownViewError, DeployOptionError) as exc:
        raise fail(str(exc), EXIT_USAGE) from None
    except OSError as exc:
        name = exc.filename or "the content repository"
        raise fail(f"cannot {action} '{name}' ({type(exc).__name__})", EXIT_GENERIC) from None


@contextmanager
def table_errors(state: CliState) -> Generator[None]:
    """Come :func:`auth_errors`, più i nomi senza dichiarazione (2) e gli errori sui file (1)."""
    try:
        with auth_errors(state):
            yield
    except UnknownTableError as exc:
        raise fail(str(exc), EXIT_USAGE) from None
    except OSError as exc:
        name = exc.filename or "the content repository"
        raise fail(f"cannot read '{name}' ({type(exc).__name__})", EXIT_GENERIC) from None


@contextmanager
def export_errors(state: CliState, *, action: str = "read") -> Generator[None]:
    """Come :func:`auth_errors`, più i nomi senza dichiarazione (2) e gli errori sui file (1).

    ``action`` dice nel messaggio che cosa fa il comando con i file: ``read`` per le dichiarazioni,
    ``write`` per la cartella dei file esportati.
    """
    try:
        with auth_errors(state):
            yield
    except UnknownExportError as exc:
        raise fail(str(exc), EXIT_USAGE) from None
    except OSError as exc:
        fallback = "the content repository" if action == "read" else "the export directory"
        name = exc.filename or fallback
        raise fail(f"cannot {action} '{name}' ({type(exc).__name__})", EXIT_GENERIC) from None


def stdout_is_terminal() -> bool:
    """Se lo standard output è un terminale, qualunque cosa dica ``FORCE_COLOR``."""
    return bool(sys.stdout.isatty())


def print_json(data: Any) -> None:
    """Stampa ``data`` come documento JSON sullo standard output, senza Rich.

    A terminale è indentato; altrove sta su una sola riga, senza spazi superflui.
    """
    layout: dict[str, Any] = {"indent": 2} if stdout_is_terminal() else {"separators": (",", ":")}
    typer.echo(json.dumps(data, ensure_ascii=False, allow_nan=False, **layout))


_LINE_BREAK = re.compile(r"\r\n|\n|\r")
# Più larga di ogni tabella: serve solo a misurare quanto spazio vogliono i valori interi.
_ANY_WIDTH = 1_000_000_000


def _literal(value: object, *, one_line: bool, style: str = "") -> Text:
    """Il testo di una cella o del titolo, alla lettera; con ``one_line`` su una riga sola."""
    text = "" if value is None else str(value)
    if one_line:
        text = _LINE_BREAK.sub(r"\\n", text)
    found = Text(text, style=style)
    if one_line:
        found.expand_tabs(8)  # Rich lo farebbe dopo aver misurato, e la cella non basterebbe più
    return found


def print_table(
    columns: Sequence[str], rows: Sequence[Sequence[object]], *, title: str | None = None
) -> None:
    """Stampa una tabella leggibile; ``None`` diventa una cella vuota.

    Celle, intestazioni e titolo escono alla lettera: come ``Text``, Rich non vi cerca né markup
    (``[b]``) né emoji (``:smile:``). Chi chiama non deve usare ``rich.markup.escape``.

    A terminale la tabella si adatta alla larghezza. Altrove è larga quanto serve: ogni riga di
    dati sta su una riga di testo, con i valori interi e i ritorni a capo scritti ``\\n``.
    """
    full = not stdout_is_terminal()
    # Lo stile predefinito del titolo Rich lo applica solo alle stringhe, non ai ``Text``.
    heading = None if title is None else _literal(title, one_line=full, style="table.title")
    table = Table(title=None if full else heading)
    for column in columns:
        table.add_column(_literal(column, one_line=full))
    for row in rows:
        table.add_row(*(_literal(cell, one_line=full) for cell in row))
    if not full:
        Console().print(table)
        return
    if heading is not None:
        # Dentro la tabella il titolo andrebbe a capo alla larghezza delle colonne.
        typer.echo(heading.plain)
    width = Console(width=_ANY_WIDTH).measure(table).maximum
    Console(width=width).print(table)


_BYTE_UNITS = ("KiB", "MiB", "GiB", "TiB", "PiB")


def format_bytes(value: int | None) -> str | None:
    """Un numero di byte per una tabella: ``512 B``, ``1.0 GiB``; ``None`` resta ``None``."""
    if value is None:
        return None
    if value < 1024:  # noqa: PLR2004
        return f"{value} B"
    amount, shown = float(value), ""
    for unit in _BYTE_UNITS:
        amount /= 1024
        shown = f"{amount:.1f} {unit}"
        if round(amount, 1) < 1024:  # noqa: PLR2004
            break
    return shown


def interactive() -> bool:
    """Se si può fare una domanda a una persona."""
    return sys.stdin is not None and bool(sys.stdin.isatty())


def confirm(question: str) -> bool:
    """La risposta a una domanda sì o no; un'interruzione o la fine dell'input valgono no."""
    try:
        return typer.confirm(question, default=False, err=True)
    except typer.Abort:
        typer.echo(err=True)
        return False
