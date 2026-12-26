# SPDX-License-Identifier: Apache-2.0
"""Comandi ``query`` e ``preview``: lettura del datamart (spec 05)."""

from __future__ import annotations

import sys
from collections.abc import Callable
from enum import StrEnum
from pathlib import Path
from typing import Annotated, Any

import typer

from pynteracta_dtm import export, reading
from pynteracta_dtm.cli._common import (
    EXIT_GENERIC,
    CliState,
    FieldsOption,
    OutputFormat,
    OutputOption,
    fail,
    field_list,
    format_bytes,
    output_state,
    print_json,
    print_table,
    read_errors,
)
from pynteracta_dtm.cli._progress import progress
from pynteracta_dtm.config import ResolvedProfile


def _sql_text(sql: str | None, file: str | None) -> str:
    """Il SQL dall'argomento o da ``--file`` (``-`` per lo standard input): uno solo dei due."""
    if (sql is None) == (file is None):
        raise typer.BadParameter("give the SQL exactly once: as an argument or with --file")
    if sql is not None:
        return sql
    if file == "-":
        return str(sys.stdin.read())
    try:
        return Path(str(file)).read_text(encoding="utf-8")
    except OSError as exc:
        raise typer.BadParameter(
            f"cannot read '{file}' ({type(exc).__name__})", param_hint="--file"
        ) from None


def rows_shown(resolved: ResolvedProfile, option: int | None, default: int | None = None) -> int:
    """Le righe da mostrare: ``--max-rows`` (o ``default``) solo al ribasso rispetto al profilo."""
    cap = resolved.settings.max_rows
    wanted = option if option is not None else default
    return cap if wanted is None else min(wanted, cap)


_QUERY_HINT = "use --export to write them all"
_PREVIEW_HINT = "use query --export to write them all"


def print_result(state: CliState, result: reading.ReadResult, hint: str = _QUERY_HINT) -> None:
    """Le righe in tabella o in JSON, con l'avviso su stderr (e ``hint``) se ne mancano."""
    names = [column.name for column in result.columns]
    if state.output is OutputFormat.JSON:
        print_json([export.json_value(row) for row in result.rows])
    else:
        print_table(names, [[export.text_value(row.get(n)) for n in names] for row in result.rows])
    if result.truncated:
        typer.echo(
            f"Warning: showing {len(result.rows)} of {result.total_rows} rows; {hint}",
            err=True,
        )


_MAX_ROWS_HELP = "Show at most N rows; never more than max_rows of the profile."

ExportOption = Annotated[
    Path | None,
    typer.Option(
        "--export",
        metavar="PATH",
        help="Write the rows to PATH instead of the screen; format from the extension.",
    ),
]
ExportFormatOption = Annotated[
    str | None,
    typer.Option("--export-format", help="Export format override: csv, json, yaml or parquet."),
]


def _export_format(state: CliState, path: Path | None, fmt: str | None) -> str | None:
    """Il formato dell'export, controllato con la sua libreria prima di ogni richiesta."""
    if path is None:
        return None
    with read_errors(state):
        chosen = export.export_format(path, fmt)
        export.require_format_library(chosen)
    return chosen


def _write(path: Path, fmt: str, write: Callable[[], int]) -> None:
    """Esegue la scrittura e stampa il riepilogo su stderr; un file non scrivibile dà 1."""
    try:
        with progress():
            count = write()
    except OSError as exc:
        raise fail(f"cannot write '{path}' ({type(exc).__name__})", EXIT_GENERIC) from None
    typer.echo(f"Wrote {count} rows to {path} ({fmt})", err=True)


def query(  # noqa: PLR0913, PLR0917  (un parametro per opzione)
    ctx: typer.Context,
    sql: Annotated[
        str | None, typer.Argument(help="The SQL of a single read (SELECT).", show_default=False)
    ] = None,
    file: Annotated[
        str | None,
        typer.Option("--file", metavar="PATH", help="Read the SQL from PATH; '-' for stdin."),
    ] = None,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help="Only estimate the bytes the query would process."),
    ] = False,
    max_rows: Annotated[
        int | None, typer.Option("--max-rows", min=1, metavar="N", help=_MAX_ROWS_HELP)
    ] = None,
    export_path: ExportOption = None,
    export_format: ExportFormatOption = None,
    output: OutputOption = None,
) -> None:
    """Run a read-only SQL query on the datamart, within the bytes billed cap.

    Unqualified table names are in the read dataset of the profile. With --export every row
    is written to the file, page by page.
    """
    state = output_state(ctx, output)
    if dry_run and export_path is not None:
        raise typer.BadParameter("cannot be used with --dry-run", param_hint="--export")
    text = _sql_text(sql, file)
    fmt = _export_format(state, export_path, export_format)
    if dry_run:
        with read_errors(state), progress():
            plan = reading.dry_run(state.resolve(), text)
        if state.output is OutputFormat.JSON:
            print_json(reading.to_json(plan))
        else:
            values: dict[str, Any] = reading.to_json(plan)
            values |= {key: format_bytes(values[key]) for key in ("estimated_bytes", "limit")}
            print_table(
                ["Key", "Value"],
                [
                    (key, str(value).lower() if isinstance(value, bool) else value)
                    for key, value in values.items()
                ],
            )
        return
    with read_errors(state):
        resolved = state.resolve()
        if export_path is not None and fmt is not None:
            _write(export_path, fmt, lambda: export.export_query(resolved, text, export_path, fmt))
            return
        with progress():
            result = reading.run_query(resolved, text, max_rows=rows_shown(resolved, max_rows))
    print_result(state, result)


class DatasetChoice(StrEnum):
    """Il dataset del profilo in cui cercare l'oggetto."""

    READ = "read"
    CUSTOM = "custom"


def preview(  # noqa: PLR0913, PLR0917  (un parametro per opzione)
    ctx: typer.Context,
    name: Annotated[str, typer.Argument(help="Table or view name, without project or dataset.")],
    dataset: Annotated[
        DatasetChoice,
        typer.Option("--dataset", help="Dataset of the profile to look in. Default: read."),
    ] = DatasetChoice.READ,
    max_rows: Annotated[
        int | None,
        typer.Option(
            "--max-rows",
            min=1,
            metavar="N",
            help="Show N rows (default 10); never more than max_rows of the profile.",
        ),
    ] = None,
    fields: FieldsOption = None,
    export_path: ExportOption = None,
    export_format: ExportFormatOption = None,
    output: OutputOption = None,
) -> None:
    """Show a few rows of a table or view, without the hidden columns of the profile.

    Tables are read directly, at no cost; views with a capped query.
    """
    state = output_state(ctx, output)
    fmt = _export_format(state, export_path, export_format)
    with read_errors(state):
        resolved = state.resolve()
        with progress():
            result = reading.preview(
                resolved,
                name,
                dataset=dataset.value,
                max_rows=rows_shown(resolved, max_rows, reading.PREVIEW_ROWS),
                fields=field_list(fields),
            )
    if export_path is not None and fmt is not None:
        _write(export_path, fmt, lambda: export.export_result(result, export_path, fmt))
        return
    print_result(state, result, _PREVIEW_HINT)


def register(app: typer.Typer) -> None:
    """Registra i comandi della lettura sull'app radice."""
    app.command("query")(query)
    app.command("preview")(preview)
