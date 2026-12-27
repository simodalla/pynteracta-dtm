# SPDX-License-Identifier: Apache-2.0
"""Comandi ``views``: le viste personalizzate come file (spec 06) e la pubblicazione (spec 07)."""

from __future__ import annotations

from typing import Annotated

import typer

from pynteracta_dtm import _views, deploy, views
from pynteracta_dtm.cli import _common
from pynteracta_dtm.cli._common import (
    EXIT_AUTH,
    EXIT_BIGQUERY,
    EXIT_DIFFERENCES,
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
    view_errors,
)
from pynteracta_dtm.cli._progress import progress
from pynteracta_dtm.exceptions import DeployStoppedError

app = typer.Typer(
    help="Keep the custom views as files: import, check, compare and deploy them. "
    "Only 'deploy' writes to BigQuery.",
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
    output: OutputOption = None,
) -> None:
    """Import the published views of the custom dataset into the content repository.

    Files that differ from the published view are kept, unless --force is given.
    """
    state = output_state(ctx, output)
    with view_errors(state), progress():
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
        return " ".join(filter(None, [format_bytes(result.estimated_bytes), "(over limit)"]))
    return format_bytes(result.estimated_bytes)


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
    output: OutputOption = None,
) -> None:
    """Check with a free dry run that the views are valid.

    Exits with 7 if at least one view is not valid.
    """
    state = output_state(ctx, output)
    with view_errors(state, action="read"), progress():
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
    output: OutputOption = None,
) -> None:
    """Compare the files with the views published in the custom dataset.

    Differences go from the published view (-) to the file (+).
    """
    state = output_state(ctx, output)
    with view_errors(state, action="read"), progress():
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
_COUNTED = {
    "create": "new",
    "replace": "replaced",
    "refresh": "refreshed",
    "mark": "only marked",
}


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
        typer.echo(f"\nPublished views that depend on the replaced or refreshed ones: {listed}")
    _warn_plan(plan)


def _warn_report(plan: deploy.DeployPlan, report: deploy.DeployReport) -> None:
    """Gli avvisi nuovi: quelli del piano sono già usciti con il piano.

    Sono nuovi gli avvisi che una vista ha preso con la scrittura e quelli delle viste a valle.
    """
    planned = {view.name: view.warnings for view in plan.views}
    for view in (*report.views, *report.downstream):
        for warning in view.warnings:
            if warning not in planned.get(view.name, ()):
                _warn(f"'{view.name}': {warning}")
    for warning in report.warnings:
        if warning not in plan.warnings:
            _warn(warning)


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
            title="Views that depend on the replaced or refreshed ones",
        )


def _question(plan: deploy.DeployPlan) -> str:
    """La sola domanda, con quante viste si creano, si sostituiscono, si aggiornano nelle colonne
    e si contrassegnano.
    """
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


def _refused_plan(plan: deploy.DeployPlan) -> typer.Exit:
    """L'uscita per un piano che non si può pubblicare."""
    if any(view.action == "invalid" for view in plan.views):
        return fail("Nothing was published: at least one view is not valid", EXIT_INVALID_VIEWS)
    return fail(
        "Nothing was published: at least one view was refused, to protect what is published",
        EXIT_REFUSED,
    )


def _finish_deploy(
    state: CliState, plan: deploy.DeployPlan, report: deploy.DeployReport, stopped: str | None
) -> None:
    """Mostra il resoconto, il motivo dello stop e il rimedio, ed esce con il codice giusto."""
    _warn_report(plan, report)
    if state.output is OutputFormat.JSON:
        print_json(deploy.to_json(report))
    else:
        _print_report(report)
    code = _deploy_code(report)
    if code == EXIT_SUCCESS:
        return
    messages = [stopped] if stopped else []
    if report.downstream_error is not None:
        messages.append(
            "the views that depend on the replaced or refreshed ones were not all checked"
        )
    elif any(view.outcome == "invalid" for view in report.downstream):
        messages.append(
            "a view that depends on the replaced or refreshed ones is not valid any more"
        )
    message = "; ".join(messages)
    if code == EXIT_AUTH:
        message += f". Run '{login_command(state)}'."
    if code == EXIT_UNCERTAIN:
        message += ". Look at the published view before you run the command again."
    raise fail(message, code)


@app.command("deploy")
def deploy_command(  # noqa: PLR0913
    ctx: typer.Context,
    names: Annotated[
        list[str] | None,
        typer.Argument(help="Views to deploy. Default: all of them.", show_default=False),
    ] = None,
    *,
    dry_run: Annotated[
        bool, typer.Option("--dry-run", help="Show the plan and write nothing.")
    ] = False,
    yes: YesOption = False,
    adopt: Annotated[
        bool,
        typer.Option(
            "--adopt",
            help="Replace the named views even if they were not published by this tool.",
        ),
    ] = False,
    force: Annotated[
        bool,
        typer.Option(
            "--force",
            help="Replace the named views even if they were changed by hand after the last deploy.",
        ),
    ] = False,
    refresh: Annotated[
        bool,
        typer.Option(
            "--refresh",
            help=(
                "Update the columns that BigQuery lists for the named views, when their SQL is "
                "equal to the file."
            ),
        ),
    ] = False,
    output: OutputOption = None,
) -> None:
    """Publish the files as views of the custom dataset.

    Shows the plan first and asks once before writing. Nothing is written if at least one view is
    not valid (7) or is refused to protect what is published (9). Exits with 10 if it is not known
    whether a write happened.

    A view whose SQL is equal to the file is not written, even when BigQuery still lists its old
    columns: the plan says so, and --refresh with the name of the view writes it again.
    """
    state = output_state(ctx, output)
    if dry_run and yes:
        raise fail("--dry-run and --yes cannot be used together", EXIT_USAGE)
    as_json = state.output is OutputFormat.JSON
    if not (dry_run or yes) and (as_json or not _common.interactive()):
        raise fail("confirmation is not possible here: use --yes or --dry-run", EXIT_USAGE)
    with view_errors(state, action="read"):
        resolved = state.resolve()
        with progress():
            plan = deploy.plan_views(
                resolved, names or (), adopt=adopt, force=force, refresh=refresh
            )
    if not as_json:
        _print_plan(plan)
    else:
        _warn_plan(plan)
        if dry_run or not plan.publishable:
            print_json(deploy.to_json(plan))
    if not plan.publishable:
        raise _refused_plan(plan)
    if plan.empty:
        typer.echo("Nothing to publish.", err=True)
    if dry_run or (plan.empty and not as_json):
        return
    if not yes and not _common.confirm(_question(plan)):
        raise fail("Nothing was published", EXIT_GENERIC)
    stopped = None
    with view_errors(state, action="read"), progress():
        try:
            report = deploy.deploy_views(resolved, plan)
        except DeployStoppedError as exc:
            report, stopped = exc.report, str(exc)
    _finish_deploy(state, plan, report, stopped)
