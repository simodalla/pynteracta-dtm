# SPDX-License-Identifier: Apache-2.0
"""Comandi ``views``: le viste personalizzate come file (spec 06) e la pubblicazione (spec 07)."""

from __future__ import annotations

from typing import Annotated

import typer

from pynteracta_dtm import _views, deploy, views
from pynteracta_dtm.cli._common import (
    EXIT_AUTH,
    EXIT_BIGQUERY,
    EXIT_DIFFERENCES,
    EXIT_GENERIC,
    EXIT_INVALID_VIEWS,
    EXIT_REFUSED,
    EXIT_SUCCESS,
    EXIT_UNCERTAIN,
    OutputFormat,
    get_state,
    print_json,
    print_table,
    view_errors,
)

app = typer.Typer(
    help="Keep the custom views as files: import, check and compare them. BigQuery is only read.",
    no_args_is_help=True,
)


@app.callback()
def _group() -> None:
    """Tiene ``views`` un gruppo anche con un solo comando."""


def _warn(message: str) -> None:
    typer.echo(f"Warning: {message}", err=True)


@app.command("pull")
def pull_command(
    ctx: typer.Context,
    names: Annotated[
        list[str] | None,
        typer.Argument(help="Views to import. Default: all of them.", show_default=False),
    ] = None,
    force: Annotated[
        bool,
        typer.Option("--force", help="Replace the files that differ from the published view."),
    ] = False,
) -> None:
    """Import the published views of the custom dataset into the content repository.

    Files that differ from the published view are kept, unless --force is given.
    """
    state = get_state(ctx)
    with view_errors(state):
        results = views.pull_views(state.resolve(), names or (), force=force)
    for result in results:
        if result.outcome == "skipped":
            _warn(f"'{result.name}' was skipped: {result.reason}")
        elif result.outcome == "different" and force:
            _warn(f"the file of '{result.name}' was not written: {result.reason}")
        elif result.outcome == "different":
            detail = f" ({result.reason})" if result.reason else ""
            _warn(
                f"the file of '{result.name}' differs from the published view{detail} and was "
                "kept: compare them with 'views diff', or replace it with --force"
            )
    if state.output is OutputFormat.JSON:
        print_json([views.to_json(result) for result in results])
        return
    print_table(["View", "Outcome", "Reason"], [(r.name, r.outcome, r.reason) for r in results])


def _estimate(result: views.ViewCheck) -> str | None:
    """I byte stimati, con il segno se superano il tetto; la stima può mancare."""
    if result.over_limit:
        known = "" if result.estimated_bytes is None else f"{result.estimated_bytes} "
        return f"{known}(over limit)"
    return None if result.estimated_bytes is None else str(result.estimated_bytes)


@app.command("check")
def check_command(
    ctx: typer.Context,
    names: Annotated[
        list[str] | None,
        typer.Argument(help="Views to check. Default: all of them.", show_default=False),
    ] = None,
    published: Annotated[
        bool,
        typer.Option(
            "--published", help="Check the views published in the custom dataset, not the files."
        ),
    ] = False,
) -> None:
    """Check with a free dry run that the views are valid.

    Exits with 7 if at least one view is not valid.
    """
    state = get_state(ctx)
    with view_errors(state, action="read"):
        results = views.check_views(state.resolve(), names or (), published=published)
    for result in results:
        for warning in result.warnings:
            _warn(f"'{result.name}': {warning}")
        if result.over_limit:
            _warn(f"'{result.name}' would process more bytes than max_bytes_billed")
    if state.output is OutputFormat.JSON:
        print_json([views.to_json(result) for result in results])
    else:
        print_table(
            ["View", "Outcome", "Step", "Estimated bytes", "Affected by", "Reason"],
            [
                (r.name, r.outcome, r.step, _estimate(r), ", ".join(r.affected_by), r.reason)
                for r in results
            ],
        )
    if any(result.outcome == "invalid" for result in results):
        raise typer.Exit(EXIT_INVALID_VIEWS)


@app.command("diff")
def diff_command(
    ctx: typer.Context,
    names: Annotated[
        list[str] | None,
        typer.Argument(help="Views to compare. Default: all of them.", show_default=False),
    ] = None,
    exit_code: Annotated[
        bool,
        typer.Option("--exit-code", help="Exit with 8 if at least one view is not equal."),
    ] = False,
) -> None:
    """Compare the files with the views published in the custom dataset.

    Differences go from the published view (-) to the file (+).
    """
    state = get_state(ctx)
    with view_errors(state, action="read"):
        results = views.diff_views(state.resolve(), names or ())
    if state.output is OutputFormat.JSON:
        print_json([views.to_json(result) for result in results])
    else:
        print_table(
            ["View", "Outcome", "Changed", "Edited", "Reason"],
            [(r.name, r.outcome, ", ".join(r.changed), r.edited, r.reason) for r in results],
        )
        for result in results:
            if result.diff is not None:
                typer.echo(f"\n{result.diff}")
    if exit_code and any(result.outcome != "equal" for result in results):
        raise typer.Exit(EXIT_DIFFERENCES)


# --- Pubblicazione ---------------------------------------------------------------------------

_FOUND = {
    "published": "the new version is published",
    "unknown": "it is not known if the new version is published",
}
_COUNTED = {"create": "new", "replace": "replaced", "mark": "only marked"}


def _print_columns(view: deploy.ViewDeploy) -> None:
    if view.columns is not None:
        changes = (view.columns.removed, view.columns.added, view.columns.retyped)
        typer.echo(f"\nColumns of '{view.name}': {_views.column_text(changes)}")


def _warn_plan(plan: deploy.DeployPlan) -> None:
    for view in plan.views:
        for warning in view.warnings:
            _warn(f"'{view.name}': {warning}")
        if view.over_limit:
            _warn(f"'{view.name}' would process more bytes than max_bytes_billed")
    for warning in plan.warnings:
        _warn(warning)


def _print_plan(plan: deploy.DeployPlan) -> None:
    """Il piano leggibile: ordine e azioni, poi differenze, colonne che cambiano e viste a valle."""
    print_table(
        ["#", "View", "Action", "Changed", "Reason"],
        [
            (
                number,
                view.name,
                f"{view.action} (to be checked again)" if view.recheck else view.action,
                ", ".join(view.changed),
                view.reason,
            )
            for number, view in enumerate(plan.views, 1)
        ],
    )
    for view in plan.views:
        if view.diff is not None:
            typer.echo(f"\n{view.diff}")
        _print_columns(view)
    if plan.downstream:
        listed = ", ".join(f"'{name}'" for name in plan.downstream)
        typer.echo(f"\nPublished views that depend on the replaced ones: {listed}")
    _warn_plan(plan)


def _print_report(report: deploy.DeployReport) -> None:
    """Il resoconto leggibile: l'esito di ogni vista, poi quello delle viste a valle."""
    print_table(
        ["#", "View", "Outcome", "Reason"],
        [
            (
                number,
                view.name,
                view.outcome,
                f"{view.reason}: {_FOUND[view.found]}" if view.found else view.reason,
            )
            for number, view in enumerate(report.views, 1)
        ],
    )
    for view in report.views:
        if view.recheck:  # quelle delle altre viste erano già nel piano
            _print_columns(view)
    if report.downstream:
        print_table(
            ["View", "Outcome", "Reason"],
            [(view.name, view.outcome, view.reason) for view in report.downstream],
            title="Views that depend on the replaced ones",
        )
    for warning in report.warnings:
        _warn(warning)


def _question(plan: deploy.DeployPlan) -> str:
    """La sola domanda, con quante viste si creano, si sostituiscono e si contrassegnano."""
    counts = {
        text: sum(v.action == action for v in plan.views) for action, text in _COUNTED.items()
    }
    total = sum(counts.values())
    detail = ", ".join(f"{count} {text}" for text, count in counts.items() if count)
    noun = "view" if total == 1 else "views"
    return f"Publish {total} {noun} to dataset '{plan.dataset}' ({detail})?"


def _deploy_code(report: deploy.DeployReport) -> int:
    """Il codice di uscita dopo le scritture; se ne valgono più d'uno, prevale il primo."""
    invalid = any(view.outcome == "invalid" for view in report.downstream)
    codes = {
        EXIT_UNCERTAIN: report.stopped == "uncertain",
        EXIT_AUTH: "session" in {report.stopped, report.downstream_error},
        EXIT_BIGQUERY: report.stopped in {"failed", "bigquery"}
        or report.downstream_error == "bigquery",
        EXIT_REFUSED: report.stopped == "refused",
        EXIT_INVALID_VIEWS: report.stopped == "invalid" or invalid,
        EXIT_GENERIC: report.stopped == "interrupted",
    }
    return next((code for code, holds in codes.items() if holds), EXIT_SUCCESS)
