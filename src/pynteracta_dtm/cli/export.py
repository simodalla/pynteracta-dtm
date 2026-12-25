# SPDX-License-Identifier: Apache-2.0
"""Comandi ``export``: le esportazioni su file dichiarate in ``exports/`` (spec 09)."""

from __future__ import annotations

from typing import Annotated

import typer

from pynteracta_dtm import export_run, exports
from pynteracta_dtm.cli._common import (
    EXIT_AUTH,
    EXIT_BIGQUERY,
    EXIT_COST,
    EXIT_GENERIC,
    EXIT_INVALID_VIEWS,
    EXIT_SUCCESS,
    EXIT_USAGE,
    CliState,
    OutputFormat,
    OutputOption,
    export_errors,
    fail,
    format_bytes,
    login_command,
    output_state,
    print_json,
    print_table,
)
from pynteracta_dtm.cli._progress import progress
from pynteracta_dtm.exceptions import ExportStoppedError

app = typer.Typer(
    help="Write views and tables of the content repository to files, as declared in exports/. "
    "Nothing is written to BigQuery.",
    no_args_is_help=True,
)


@app.callback()
def _group() -> None:
    """Il gruppo ``export``."""


def _warn(message: str) -> None:
    typer.echo(f"Warning: {message}", err=True)


@app.command("check")
def check_command(
    ctx: typer.Context,
    names: Annotated[
        list[str] | None,
        typer.Argument(help="Exports to check. Default: all of them.", show_default=False),
    ] = None,
    output: OutputOption = None,
) -> None:
    """Check the export declarations, with a free dry run of their sources.

    Exits with 7 if at least one declaration is not valid.
    """
    state = output_state(ctx, output)
    with export_errors(state), progress():
        results = exports.check_exports(state.resolve(), names or ())
    for result in results:
        for warning in result.warnings:
            _warn(f"'{result.name}': {warning}")
    if state.output is OutputFormat.JSON:
        print_json(exports.to_json(results))
    else:
        print_table(
            ["Export", "Outcome", "Estimate", "Limit", "Reason"],
            [
                (
                    r.name,
                    r.outcome,
                    format_bytes(r.estimated_bytes),
                    format_bytes(r.limit),
                    r.reason,
                )
                for r in results
            ],
        )
    if any(result.outcome == "invalid" for result in results):
        raise typer.Exit(EXIT_INVALID_VIEWS)


# --- Esecuzione ------------------------------------------------------------------------------

_FAILURE_CODES: dict[export_run.ExportFailure, int] = {
    "bigquery": EXIT_BIGQUERY,
    "cost": EXIT_COST,
    "file": EXIT_GENERIC,
    "format": EXIT_USAGE,
    "interrupted": EXIT_GENERIC,
}


def _day(item: export_run.DeclaredExport) -> str | None:
    return None if item.day is None else item.day.isoformat()


def _warn_plan(plan: export_run.ExportPlan) -> None:
    for item in plan.exports:
        for warning in item.warnings:
            _warn(f"'{item.name}': {warning}")


def _print_plan(plan: export_run.ExportPlan) -> None:
    """Il piano leggibile: che cosa si scriverebbe, da dove e in quale file."""
    columns = ["#", "Export", "Source", "Type", "Format", "File", "Day", "Action"]
    print_table(
        [*columns, "Estimate", "Limit", "Reason"],
        [
            (
                number,
                item.name,
                item.source,
                item.source_kind,
                item.format,
                item.file,
                _day(item),
                item.action,
                format_bytes(item.estimated_bytes),
                format_bytes(item.limit),
                item.reason,
            )
            for number, item in enumerate(plan.exports, 1)
        ],
        title=f"Exports to '{plan.directory}'",
    )
    _warn_plan(plan)


def _print_report(report: export_run.ExportReport) -> None:
    """Il resoconto leggibile: l'esito di ogni esportazione, con file, righe, byte e job."""
    print_table(
        ["#", "Export", "Outcome", "File", "Rows", "Billed", "Job", "Reason"],
        [
            (
                number,
                item.name,
                item.outcome,
                item.file,
                item.rows,
                format_bytes(item.bytes_billed),
                item.job_id,
                item.reason,
            )
            for number, item in enumerate(report.exports, 1)
        ],
    )


def _refused_plan(plan: export_run.ExportPlan) -> typer.Exit:
    """L'uscita per un piano che non si può eseguire: 7, poi 6."""
    if any(item.action == "invalid" for item in plan.exports):
        return fail("Nothing was exported: at least one export is not valid", EXIT_INVALID_VIEWS)
    return fail(
        "Nothing was exported: at least one export would process more bytes than its limit",
        EXIT_COST,
    )


def _run_code(report: export_run.ExportReport) -> int:
    """Il codice di uscita dopo l'esecuzione.

    La sessione che non vale più prevale; altrimenti conta la prima esportazione fallita, in
    ordine di nome.
    """
    if report.stopped == "session":
        return EXIT_AUTH
    failures = (item.failure for item in report.exports if item.outcome == "failed")
    first = next(failures, None)
    return EXIT_SUCCESS if first is None else _FAILURE_CODES[first]


def _finish(state: CliState, report: export_run.ExportReport, stopped: str | None) -> None:
    """Mostra il resoconto, dice quante esportazioni sono fallite ed esce con il codice giusto."""
    if state.output is OutputFormat.JSON:
        print_json(export_run.to_json(report))
    else:
        _print_report(report)
    code = _run_code(report)
    if code == EXIT_SUCCESS:
        return
    total = len(report.exports)
    failed = sum(item.outcome == "failed" for item in report.exports)
    noun = "export" if total == 1 else "exports"
    parts = [f"{failed} of {total} {noun} failed"] if failed else []
    if stopped is not None:
        parts.append(stopped)
    message = "; ".join(parts)
    if code == EXIT_AUTH:
        message += f". Run '{login_command(state)}'."
    raise fail(message, code)


@app.command("run")
def run_command(
    ctx: typer.Context,
    names: Annotated[
        list[str] | None,
        typer.Argument(help="Exports to write. Default: all of them.", show_default=False),
    ] = None,
    *,
    dry_run: Annotated[
        bool, typer.Option("--dry-run", help="Show the plan and write nothing.")
    ] = False,
    output: OutputOption = None,
) -> None:
    """Write the declared exports to files in the export directory of the profile.

    Shows the plan first and then writes, without asking: it only reads from BigQuery, and each
    file replaces the one of the same name. Nothing is written if at least one export is not
    valid (7) or is over the limit of bytes (6). An export that fails does not stop the others:
    the command exits with the code of the first one that failed, in name order.
    """
    state = output_state(ctx, output)
    as_json = state.output is OutputFormat.JSON
    with export_errors(state):
        resolved = state.resolve()
        with progress():
            plan = export_run.plan_exports(resolved, names or ())
    if as_json:
        _warn_plan(plan)
        if dry_run or plan.empty or not plan.executable:
            print_json(export_run.to_json(plan))
    else:
        _print_plan(plan)
    if not plan.executable:
        raise _refused_plan(plan)
    if plan.empty:
        typer.echo("No export is declared in exports/: nothing to do.", err=True)
    if dry_run or plan.empty:
        return
    stopped = None
    with export_errors(state, action="write"), progress():
        try:
            report = export_run.run_exports(resolved, plan)
        except ExportStoppedError as exc:
            report, stopped = exc.report, str(exc)
    _finish(state, report, stopped)
