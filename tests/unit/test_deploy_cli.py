# SPDX-License-Identifier: Apache-2.0
"""``views deploy`` dalla riga di comando (spec 07)."""

from __future__ import annotations

import pytest
from bigquery_fakes import table_rows

from pynteracta_dtm import deploy
from pynteracta_dtm.cli import views as cli
from pynteracta_dtm.cli._common import (
    EXIT_AUTH,
    EXIT_BIGQUERY,
    EXIT_GENERIC,
    EXIT_INVALID_VIEWS,
    EXIT_REFUSED,
    EXIT_SUCCESS,
    EXIT_UNCERTAIN,
)
from pynteracta_dtm.views import ViewCheck

# --- Presentazione ---------------------------------------------------------------------------


def view(name, action, **values):
    return deploy.ViewDeploy(name, action, **values)


def plan_of(*views, **values):
    return deploy.DeployPlan("example-project", "example_custom", views, **values)


@pytest.mark.criterio("07-C09")
def test_plan_shows_order_actions_differences_columns_and_downstream(capsys):
    changes = deploy.ColumnChanges(("example_old",), (), (("example_n", "INTEGER", "STRING"),))
    plan = plan_of(
        view("example_b", "replace", changed=("sql",), diff="-old\n+new", columns=changes),
        view("example_a", "create", recheck=True, reason="Not found: [b]x[/b]", diff="+SELECT 1"),
        view("example_c", "mark", warnings=("look at it",)),
        view("example_d", "unchanged", over_limit=True),
        downstream=("example_x", "example_y"),
        warnings=("not known",),
    )

    cli._print_plan(plan)

    shown = capsys.readouterr()
    assert table_rows(shown.out) == [
        ["1", "example_b", "replace", "sql", ""],
        ["2", "example_a", "create (to be checked again)", "", "Not found: [b]x[/b]"],
        ["3", "example_c", "mark", "", ""],
        ["4", "example_d", "unchanged", "", ""],
    ]
    for text in (
        "\n-old\n+new\n",
        "\n+SELECT 1\n",
        "Columns of 'example_b': removed 'example_old'; "
        "type changed 'example_n' (INTEGER to STRING)",
        "'example_x', 'example_y'",
    ):
        assert text in shown.out
    assert shown.err.splitlines() == [
        "Warning: 'example_c': look at it",
        "Warning: 'example_d' would process more bytes than max_bytes_billed",
        "Warning: not known",
    ]


@pytest.mark.criterio("07-C09")
def test_report_shows_outcomes_and_downstream(capsys):
    changes = deploy.ColumnChanges((), ("example_new",))
    report = deploy.DeployReport(
        (
            view("example_a", "create", outcome="created"),
            view("example_b", "replace", outcome="replaced", recheck=True, columns=changes),
            view("example_c", "replace", outcome="uncertain", reason="slow", found="published"),
            view("example_d", "mark", outcome="uncertain", reason="slow", found="unknown"),
        ),
        (ViewCheck("example_x", "invalid", "dry_run", "[bad]"),),
        warnings=("not checked",),
    )

    cli._print_report(report)

    shown = capsys.readouterr()
    assert table_rows(shown.out) == [
        ["1", "example_a", "created", ""],
        ["2", "example_b", "replaced", ""],
        ["3", "example_c", "uncertain", "slow: the new version is published"],
        ["4", "example_d", "uncertain", "slow: it is not known if the new version is published"],
        ["example_x", "invalid", "[bad]"],
    ]
    assert "Columns of 'example_b': added 'example_new'" in shown.out
    assert shown.err.splitlines() == ["Warning: not checked"]


@pytest.mark.criterio("07-C09")
@pytest.mark.parametrize(
    ("actions", "text"),
    [
        (["create"], "Publish 1 view to dataset 'example_custom' (1 new)?"),
        (
            ["create", "replace", "replace", "mark", "unchanged"],
            "Publish 4 views to dataset 'example_custom' (1 new, 2 replaced, 1 only marked)?",
        ),
    ],
)
def test_question_has_the_counts(actions, text):
    assert cli._question(plan_of(*(view(f"v{n}", a) for n, a in enumerate(actions)))) == text


@pytest.mark.criterio("07-C10")
@pytest.mark.parametrize(
    ("values", "code"),
    [
        ({}, EXIT_SUCCESS),
        ({"stopped": "session"}, EXIT_AUTH),
        ({"stopped": "uncertain"}, EXIT_UNCERTAIN),
        ({"stopped": "failed"}, EXIT_BIGQUERY),
        ({"stopped": "bigquery"}, EXIT_BIGQUERY),
        ({"stopped": "refused"}, EXIT_REFUSED),
        ({"stopped": "invalid"}, EXIT_INVALID_VIEWS),
        ({"stopped": "interrupted"}, EXIT_GENERIC),
        ({"downstream_error": "bigquery"}, EXIT_BIGQUERY),
        ({"downstream_error": "session"}, EXIT_AUTH),
        ({"downstream": "valid"}, EXIT_SUCCESS),
        ({"downstream": "invalid"}, EXIT_INVALID_VIEWS),
        ({"stopped": "uncertain", "downstream_error": "session"}, EXIT_UNCERTAIN),
        ({"stopped": "uncertain", "downstream_error": "bigquery"}, EXIT_UNCERTAIN),
        ({"stopped": "refused", "downstream_error": "bigquery"}, EXIT_BIGQUERY),
        ({"stopped": "refused", "downstream": "invalid"}, EXIT_REFUSED),
        ({"stopped": "failed", "downstream": "invalid"}, EXIT_BIGQUERY),
        ({"stopped": "interrupted", "downstream": "invalid"}, EXIT_INVALID_VIEWS),
    ],
    ids=str,
)
def test_exit_code_of_a_report(values, code):
    downstream = values.pop("downstream", None)
    checks = () if downstream is None else (ViewCheck("example_x", downstream),)

    assert cli._deploy_code(deploy.DeployReport((), checks, **values)) == code
