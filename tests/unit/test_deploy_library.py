# SPDX-License-Identifier: Apache-2.0
"""La pubblicazione da Python e il suo JSON (spec 07)."""

from __future__ import annotations

import json
import sys

import pytest
from bigquery_fakes import CUSTOM_DATASET, FakeObject, FakeQuery, column
from google.api_core import exceptions as api_exceptions

from pynteracta_dtm import _views, deploy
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
