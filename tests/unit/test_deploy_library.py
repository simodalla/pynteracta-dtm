# SPDX-License-Identifier: Apache-2.0
"""La pubblicazione da Python e il suo JSON (spec 07).

In fondo, l'aggiornamento delle colonne chiesto da Python (spec 13).
"""

from __future__ import annotations

import dataclasses
import inspect
import json
import sys
import typing

import pytest
from bigquery_fakes import CUSTOM_DATASET, FakeObject, FakeQuery, column
from google.api_core import exceptions as api_exceptions

from pynteracta_dtm import _views, deploy, views
from pynteracta_dtm.exceptions import (
    DeployOptionError,
    DeployPlanError,
    DeployStoppedError,
    DtmError,
    UncertainWriteError,
)
from pynteracta_dtm.logging import configure_logging

OLD = "SELECT 1 AS example_n"
NEW = "SELECT '1' AS example_n"
VIEW_KEYS = [
    "name",
    "action",
    "outcome",
    "recheck",
    "step",
    "reason",
    "found",
    "changed",
    "diff",
    "columns",
    "stale_schema",
    "estimated_bytes",
    "over_limit",
    "depends_on",
    "warnings",
]


# Una vista a valle di cui BigQuery non riporta colonne: non c'è nulla da confrontare.
NOT_COMPARED = {"reason": None, "columns": None, "stale_schema": None, "warnings": []}


@pytest.fixture
def repo(deploy_bigquery, content_repo):
    """``example_b`` da sostituire, con il tipo di una colonna che cambia e una vista a valle."""
    before = [column("example_n", "INTEGER")]
    marker = {_views.MARKER_LABEL: _views.fingerprint(OLD, None)}
    view = FakeObject(view_query=OLD, labels=marker, columns=before)
    deploy_bigquery.add(CUSTOM_DATASET, "example_b", view)
    user = f"SELECT 1 AS example_n FROM {CUSTOM_DATASET}.example_b"
    deploy_bigquery.add(CUSTOM_DATASET, "example_user", FakeObject(view_query=user))
    deploy_bigquery.query_result = FakeQuery(columns=[column("example_n")])
    content_repo.write("example_b", NEW)
    content_repo.write("example_c", NEW)
    return content_repo


@pytest.mark.criterio("07-C20")
def test_json_of_a_plan(repo):
    data = deploy.to_json(deploy.plan_views(repo.profile()))

    assert json.loads(json.dumps(data)) == data
    assert list(data) == ["views", "downstream", "warnings"]
    assert [(v["name"], v["action"], v["outcome"]) for v in data["views"]] == [
        ("example_b", "replace", None),
        ("example_c", "create", None),
    ]
    assert all(list(view) == VIEW_KEYS for view in data["views"])
    assert data["views"][0]["columns"] == {
        "removed": [],
        "added": [],
        "retyped": [{"name": "example_n", "published": "INTEGER", "file": "STRING"}],
    }
    assert data["views"][0]["changed"] == ["sql"]
    assert data["downstream"] == [{"name": "example_user", "outcome": None, **NOT_COMPARED}]
    assert data["warnings"] == []


@pytest.mark.criterio("07-C20")
def test_json_of_a_report(repo):
    profile = repo.profile()

    data = deploy.to_json(deploy.deploy_views(profile, deploy.plan_views(profile)))

    assert list(data) == ["views", "downstream", "stopped", "downstream_error", "warnings"]
    assert [(v["name"], v["outcome"]) for v in data["views"]] == [
        ("example_b", "replaced"),
        ("example_c", "created"),
    ]
    assert all(list(view) == VIEW_KEYS for view in data["views"])
    assert data["downstream"] == [{"name": "example_user", "outcome": "valid", **NOT_COMPARED}]
    assert (data["stopped"], data["downstream_error"]) == (None, None)


@pytest.mark.criterio("07-C20")
@pytest.mark.criterio("07-C21")
@pytest.mark.parametrize(
    ("error", "kind", "stopped"),
    [
        (api_exceptions.BadRequest("no"), DeployStoppedError, "failed"),
        (TimeoutError("slow"), UncertainWriteError, "uncertain"),
    ],
    ids=["failed", "uncertain"],
)
def test_the_exception_of_a_stop_has_the_report(deploy_bigquery, repo, error, kind, stopped):
    deploy_bigquery.write_errors["example_c"] = (error, False)
    profile = repo.profile()
    plan = deploy.plan_views(profile)

    with pytest.raises(DtmError) as raised:
        deploy.deploy_views(profile, plan)

    assert type(raised.value) is kind
    data = deploy.to_json(raised.value.report)
    assert data["stopped"] == stopped
    assert [v["outcome"] for v in data["views"]] == ["replaced", stopped]


@pytest.mark.criterio("07-C21")
def test_library_never_prints_nor_reads(deploy_bigquery, repo, capsys, monkeypatch):
    monkeypatch.setattr(sys, "stdin", None)
    configure_logging("debug")
    profile = repo.profile()

    plan = deploy.plan_views(profile)
    assert deploy_bigquery.writes == []
    deploy.to_json(deploy.deploy_views(profile, plan))

    assert len(deploy_bigquery.writes) == 2  # noqa: PLR2004
    assert capsys.readouterr().out == ""


@pytest.mark.criterio("07-C21")
def test_exceptions_belong_to_the_package():
    assert issubclass(UncertainWriteError, DeployStoppedError)
    for error in (DeployOptionError, DeployPlanError, DeployStoppedError):
        assert issubclass(error, DtmError)


@pytest.mark.criterio("07-C21")
def test_public_names_exist_and_are_documented():
    assert deploy.__all__ == sorted(deploy.__all__)
    for name in deploy.__all__:
        value = getattr(deploy, name)
        if callable(value):
            assert value.__doc__, name


@pytest.mark.criterio("07-C20")
@pytest.mark.criterio("07-C21")
def test_json_of_the_cli_is_the_result_of_the_library(repo):
    plan = deploy.to_json(deploy.plan_views(repo.profile()))

    shown = repo.run("views", "deploy", "--dry-run", output="json")
    report = repo.run("views", "deploy", "--yes", output="json")

    assert json.loads(shown.stdout) == plan
    data = json.loads(report.stdout)
    assert [v["outcome"] for v in data["views"]] == ["replaced", "created"]
    for before, after in zip(plan["views"], data["views"], strict=True):
        assert {**before, "outcome": None} == {**after, "outcome": None}


@pytest.mark.criterio("07-C20")
def test_json_is_one_object_after_an_interruption(deploy_bigquery, repo):
    deploy_bigquery.write_errors["example_c"] = (KeyboardInterrupt(), True)

    result = repo.run("views", "deploy", "--yes", output="json")

    data = json.loads(result.stdout)
    assert data["stopped"] == "uncertain"
    assert data["views"][1]["found"] == "published"
    assert data["downstream"][0]["outcome"] == "valid"


# --- Colonne non aggiornate ------------------------------------------------------------------

SQL = "SELECT example_id FROM example_read.EXAMPLE_TABLE"
USER = f"SELECT * FROM {CUSTOM_DATASET}.example_a"
BEFORE = [column("example_old")]
AFTER = [column("example_new")]
CHANGED = {"removed": ["example_old"], "added": ["example_new"], "retyped": []}


@pytest.fixture
def stale(deploy_bigquery, content_repo):
    """``example_a`` gestita, uguale al file e con le colonne non aggiornate; una vista la legge."""
    marker = {_views.MARKER_LABEL: _views.fingerprint(SQL, None)}
    view = FakeObject(view_query=SQL, labels=marker, columns=BEFORE)
    deploy_bigquery.add(CUSTOM_DATASET, "example_a", view)
    deploy_bigquery.add(CUSTOM_DATASET, "example_user", FakeObject(view_query=USER, columns=BEFORE))
    deploy_bigquery.query_result = FakeQuery(columns=AFTER)
    content_repo.write("example_a", SQL)
    return content_repo


@pytest.mark.criterio("13-C15")
def test_refresh_from_python_gives_the_actions_of_the_cli(deploy_bigquery, stale):
    profile = stale.profile()

    plain = deploy.to_json(deploy.plan_views(profile, ["example_a"]))
    plan = deploy.to_json(deploy.plan_views(profile, ["example_a"], refresh=True))
    shown = stale.run("views", "deploy", "example_a", "--refresh", "--dry-run", output="json")

    assert [view["action"] for view in plain["views"]] == ["unchanged"]
    assert [view["action"] for view in plan["views"]] == ["refresh"]
    assert json.loads(shown.stdout) == plan
    assert deploy_bigquery.writes == []


@pytest.mark.criterio("13-C15")
def test_refresh_without_names_is_an_error_of_the_package(deploy_bigquery, stale):
    with pytest.raises(DtmError) as raised:
        deploy.plan_views(stale.profile(), refresh=True)

    assert type(raised.value) is DeployOptionError
    assert "--refresh" in str(raised.value)
    assert deploy_bigquery.built == 0


@pytest.mark.criterio("13-C15")
def test_json_of_a_plan_and_a_report_with_a_refresh(deploy_bigquery, stale):
    profile = stale.profile()
    plan = deploy.plan_views(profile, ["example_a"], refresh=True)

    planned = deploy.to_json(plan)
    done = deploy.to_json(deploy.deploy_views(profile, plan))

    for data in (planned, done):
        assert json.loads(json.dumps(data)) == data
        assert all(list(view) == VIEW_KEYS for view in data["views"])
    (before,), (after,) = planned["views"], done["views"]
    assert (before["action"], before["outcome"]) == ("refresh", None)
    assert (before["columns"], before["stale_schema"]) == (CHANGED, True)
    assert (after["action"], after["outcome"]) == ("refresh", "refreshed")
    assert (after["columns"], after["stale_schema"]) == (CHANGED, False)
    (user,) = done["downstream"]
    assert (user["name"], user["columns"], user["stale_schema"]) == ("example_user", CHANGED, True)
    assert len(user["warnings"]) == 1


@pytest.mark.criterio("13-C15")
def test_json_of_a_refresh_that_stays_stale(deploy_bigquery, stale):
    deploy_bigquery.keeps_columns.add("example_a")
    profile = stale.profile()

    data = deploy.to_json(
        deploy.deploy_views(profile, deploy.plan_views(profile, ["example_a"], refresh=True))
    )

    assert json.loads(json.dumps(data)) == data
    (view,) = data["views"]
    assert (view["outcome"], view["stale_schema"]) == ("stale", True)
    assert data["stopped"] is None


@pytest.mark.criterio("13-C15")
def test_check_and_plan_have_the_new_fields(stale):
    profile = stale.profile()

    (checked,) = views.check_views(profile, ["example_a"])
    (planned,) = deploy.plan_views(profile, ["example_a"]).views

    changes = deploy.ColumnChanges(removed=("example_old",), added=("example_new",))
    assert (checked.columns, checked.stale_schema) == (changes, True)
    assert (planned.columns, planned.stale_schema) == (changes, True)
    assert views.ColumnChanges is deploy.ColumnChanges
    for kind in (views.ViewCheck, deploy.ViewDeploy):
        names = [found.name for found in dataclasses.fields(kind)]
        assert names.index("columns") + 1 == names.index("stale_schema")
        assert "stale_schema" in inspect.getdoc(kind)


@pytest.mark.criterio("13-C15")
def test_new_actions_and_outcomes_are_public():
    actions = typing.get_args(deploy.DeployAction.__value__)
    outcomes = typing.get_args(deploy.DeployOutcome.__value__)

    assert "refresh" in actions
    assert {"refreshed", "stale"} <= set(outcomes)
    assert "refresh" in inspect.signature(deploy.plan_views).parameters
    for text in ("refresh", "refreshed", "stale"):
        assert f"``{text}``" in inspect.getdoc(deploy.ViewDeploy)
    assert "refresh" in inspect.getdoc(deploy.plan_views)
    assert "refresh" in inspect.getdoc(deploy)


@pytest.mark.criterio("13-C15")
def test_library_never_prints_nor_reads_with_a_refresh(deploy_bigquery, stale, capsys, monkeypatch):
    monkeypatch.setattr(sys, "stdin", None)
    configure_logging("debug")
    profile = stale.profile()

    views.to_json(views.check_views(profile)[0])
    plan = deploy.plan_views(profile, ["example_a"], refresh=True)
    assert deploy_bigquery.writes == []
    deploy.to_json(deploy.deploy_views(profile, plan))

    assert [write.name for write in deploy_bigquery.writes] == ["example_a"]
    assert capsys.readouterr().out == ""
