# SPDX-License-Identifier: Apache-2.0
"""Comandi ``tables``: le tabelle materializzate dichiarate in ``tables/`` (spec 08)."""

from __future__ import annotations

from typing import Annotated

import typer

from pynteracta_dtm import _views, materialize, tables
from pynteracta_dtm.cli import _common
from pynteracta_dtm.cli._common import (
    EXIT_AUTH,
    EXIT_BIGQUERY,
    EXIT_COST,
    EXIT_GENERIC,
    EXIT_INVALID_VIEWS,
    EXIT_REFUSED,
    EXIT_SUCCESS,
    EXIT_UNCERTAIN,
    EXIT_USAGE,
    CliState,
    OutputFormat,
    OutputOption,
    YesOption,
    fail,
    format_bytes,
    login_command,
    output_state,
    print_json,
    print_table,
    table_errors,
)
from pynteracta_dtm.cli._progress import progress
from pynteracta_dtm.exceptions import MaterializeStoppedError

app = typer.Typer(
    help="Copy views of the content repository into tables of the custom dataset, as declared "
    "in tables/. Only 'materialize' writes to BigQuery.",
    no_args_is_help=True,
)


@app.callback()
def _group() -> None:
    """Tiene ``tables`` un gruppo anche con un solo comando."""


def _warn(message: str) -> None:
    typer.echo(f"Warning: {message}", err=True)


@app.command("check")
def check_command(
    ctx: typer.Context,
    names: Annotated[
        list[str] | None,
        typer.Argument(help="Tables to check. Default: all of them.", show_default=False),
    ] = None,
    output: OutputOption = None,
) -> None:
    """Check the table declarations, with a free dry run of their source views.

    Exits with 7 if at least one declaration is not valid.
    """
    state = output_state(ctx, output)
    with table_errors(state), progress():
        results = tables.check_tables(state.resolve(), names or ())
    for result in results:
        for warning in result.warnings:
            _warn(f"'{result.name}': {warning}")
    if state.output is OutputFormat.JSON:
        print_json(tables.to_json(results))
    else:
        print_table(
            ["Table", "Outcome", "Estimate", "Limit", "Reason"],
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


# --- Materializzazione -----------------------------------------------------------------------

_FOUND = {
    "succeeded": "the copy job finished without errors",
    "failed": "the copy job finished with an error, so the data did not change",
    "running": "the copy job is still running",
    "unknown": "it is not known whether the table was written",
}
_COUNTED = {"create": "new", "update": "updated"}


def _day(table: materialize.TableMaterialize) -> str | None:
    return None if table.day is None else table.day.isoformat()


def _warn_plan(plan: materialize.MaterializePlan) -> None:
    for table in plan.tables:
        for warning in table.warnings:
            _warn(f"'{table.name}': {warning}")
    for warning in plan.warnings:
        _warn(warning)


def _print_plan(plan: materialize.MaterializePlan) -> None:
    """Il piano leggibile: tabelle e azioni, poi colonne e metadati che cambiano."""
    print_table(
        ["#", "Table", "Source", "Mode", "Action", "Day", "Estimate", "Limit", "Reason"],
        [
            (
                number,
                table.name,
                table.source,
                table.mode,
                table.action,
                _day(table),
                format_bytes(table.estimated_bytes),
                format_bytes(table.limit),
                table.reason,
            )
            for number, table in enumerate(plan.tables, 1)
        ],
    )
    for table in plan.tables:
        if table.columns is not None:
            changes = (table.columns.removed, table.columns.added, table.columns.retyped)
            typer.echo(f"\nColumns of '{table.name}': {_views.column_text(changes)}")
        if table.changes:
            typer.echo(
                f"\nChanged in the declaration of '{table.name}': {', '.join(table.changes)}"
            )
    _warn_plan(plan)


def _print_report(report: materialize.MaterializeReport) -> None:
    """Il resoconto leggibile: l'esito di ogni tabella, con righe, byte e job."""
    print_table(
        ["#", "Table", "Outcome", "Day", "Rows", "Billed", "Job", "Reason"],
        [
            (
                number,
                table.name,
                table.outcome,
                _day(table),
                table.rows,
                format_bytes(table.bytes_billed),
                table.job_id,
                f"{table.reason}: {_FOUND[table.found]}" if table.found else table.reason,
            )
            for number, table in enumerate(report.tables, 1)
        ],
    )


def _question(plan: materialize.MaterializePlan) -> str:
    """La sola domanda, con quante tabelle si creano e quante si aggiornano."""
    counts = {
        text: sum(t.action == action for t in plan.tables) for action, text in _COUNTED.items()
    }
    total = sum(counts.values())
    detail = ", ".join(f"{count} {text}" for text, count in counts.items() if count)
    noun = "table" if total == 1 else "tables"
    return f"Materialize {total} {noun} in dataset '{plan.dataset}' ({detail})?"


def _refused_plan(plan: materialize.MaterializePlan) -> typer.Exit:
    """L'uscita per un piano che non si può eseguire: 7, poi 9, poi 6."""
    actions = {table.action for table in plan.tables}
    if "invalid" in actions:
        return fail("Nothing was written: at least one table is not valid", EXIT_INVALID_VIEWS)
    if "refused" in actions:
        return fail(
            "Nothing was written: at least one table was refused, to protect what is there",
            EXIT_REFUSED,
        )
    return fail(
        "Nothing was written: at least one table would process more bytes than its limit",
        EXIT_COST,
    )


def _materialize_code(report: materialize.MaterializeReport) -> int:
    """Il codice di uscita dopo le scritture; se ne valgono più d'uno, prevale il primo."""
    codes = {
        EXIT_UNCERTAIN: report.stopped == "uncertain",
        EXIT_AUTH: report.stopped == "session",
        EXIT_BIGQUERY: report.stopped == "failed",
        EXIT_COST: report.stopped == "cost",
        EXIT_REFUSED: report.stopped == "refused",
        EXIT_GENERIC: report.stopped == "interrupted",
    }
    return next((code for code, holds in codes.items() if holds), EXIT_SUCCESS)


def _finish(state: CliState, report: materialize.MaterializeReport, stopped: str | None) -> None:
    """Mostra il resoconto, il motivo dello stop e il rimedio, ed esce con il codice giusto."""
    if state.output is OutputFormat.JSON:
        print_json(materialize.to_json(report))
    else:
        _print_report(report)
    code = _materialize_code(report)
    if code == EXIT_SUCCESS:
        return
    message = stopped or "the materialization stopped"
    if code == EXIT_AUTH:
        message += f". Run '{login_command(state)}'."
    if code == EXIT_UNCERTAIN:
        message += (
            ". Look at the table and at its copy job before you run the command again: "
            "running it again rewrites the same table or day, without duplicates."
        )
    raise fail(message, code)


@app.command("materialize")
def materialize_command(
    ctx: typer.Context,
    names: Annotated[
        list[str] | None,
        typer.Argument(help="Tables to materialize. Default: all of them.", show_default=False),
    ] = None,
    *,
    dry_run: Annotated[
        bool, typer.Option("--dry-run", help="Show the plan and write nothing.")
    ] = False,
    yes: YesOption = False,
    output: OutputOption = None,
) -> None:
    """Copy the source views into the declared tables of the custom dataset.

    Shows the plan first and asks once before writing. Nothing is written if at least one table
    is not valid (7), is refused to protect what is there (9) or is over the limit of bytes (6).
    Exits with 10 if it is not known whether a write happened.
    """
    state = output_state(ctx, output)
    if dry_run and yes:
        raise fail("--dry-run and --yes cannot be used together", EXIT_USAGE)
    as_json = state.output is OutputFormat.JSON
    if not (dry_run or yes) and (as_json or not _common.interactive()):
        raise fail("confirmation is not possible here: use --yes or --dry-run", EXIT_USAGE)
    with table_errors(state):
        resolved = state.resolve()
        with progress():
            plan = materialize.plan_tables(resolved, names or ())
    if as_json:
        _warn_plan(plan)
        if dry_run or plan.empty or not plan.executable:
            print_json(materialize.to_json(plan))
    else:
        _print_plan(plan)
    if not plan.executable:
        raise _refused_plan(plan)
    if plan.empty:
        typer.echo("No table is declared in tables/: nothing to do.", err=True)
    if dry_run or plan.empty:
        return
    if not yes and not _common.confirm(_question(plan)):
        raise fail("Nothing was written", EXIT_GENERIC)
    stopped = None
    with table_errors(state), progress():
        try:
            report = materialize.materialize_tables(resolved, plan)
        except MaterializeStoppedError as exc:
            report, stopped = exc.report, str(exc)
    _finish(state, report, stopped)
