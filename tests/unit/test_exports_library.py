# SPDX-License-Identifier: Apache-2.0
"""Interfaccia della libreria e JSON delle esportazioni dichiarate (spec 09)."""

from __future__ import annotations

import dataclasses
import json
import sys
from datetime import date

import pytest
from exports_helpers import (
    CSV,
    declaration,
    jobs,
    profile_of,
    program,
    run_exports,
    snapshot,
    view_source,
)
from google.api_core import exceptions as api_exceptions
from tables_helpers import ROWS, SOURCE

from pynteracta_dtm import export_run, exports
from pynteracta_dtm.exceptions import (
    AuthenticationError,
    ConfigurationError,
    DtmError,
    ExportPlanError,
    ExportStoppedError,
)
from pynteracta_dtm.logging import configure_logging

CHECK_KEYS = ["name", "outcome", "reason", "warnings"]
EXPORT_KEYS = [
    "name",
    "source",
    "source_kind",
    "format",
    "file",
    "day",
    "estimated_bytes",
    "limit",
    "action",
    "outcome",
    "reason",
    "rows",
    "bytes_billed",
    "job_id",
    "warnings",
]
BILLED = 10_485_760


@pytest.fixture
def out(tmp_path):
    return tmp_path / "out"


@pytest.fixture
def repo(content_repo, exports_bigquery, clock):
    view_source(content_repo, exports_bigquery)
    return content_repo


def round_trip(data):
    return json.loads(json.dumps(data))


# --- JSON ------------------------------------------------------------------------------------


@pytest.mark.criterio("09-C19")
def test_check_as_json(repo):
    repo.write_export("example_b", CSV)
    repo.write_export("example_a", "source = ")

    data = round_trip(exports.to_json(exports.check_exports(repo.profile())))

    assert list(data) == ["exports"]
    assert [item["name"] for item in data["exports"]] == ["example_a", "example_b"]
    assert all(list(item) == CHECK_KEYS for item in data["exports"])
    assert data["exports"][0]["outcome"] == "invalid"
    assert data["exports"][1] == {
        "name": "example_b",
        "outcome": "valid",
        "reason": None,
        "warnings": [],
    }


@pytest.mark.criterio("09-C19")
def test_plan_as_json(repo, exports_bigquery, out):
    repo.write_export("example_b", CSV + "dated = true\n")
    repo.write_export("example_a", declaration(fmt="json", max_bytes_billed=10**15))
    repo.write_export("example_c", "source = ")
    resolved = profile_of(repo, out)

    data = round_trip(export_run.to_json(export_run.plan_exports(resolved)))

    assert list(data) == ["directory", "exports"]
    assert data["directory"] == str(out)
    assert [item["name"] for item in data["exports"]] == ["example_a", "example_b", "example_c"]
    assert all(list(item) == EXPORT_KEYS for item in data["exports"])
    first, second, third = data["exports"]
    limit = resolved.settings.max_bytes_billed
    assert first == {
        "name": "example_a",
        "source": SOURCE,
        "source_kind": "view",
        "format": "json",
        "file": "example_a.json",
        "day": None,
        "estimated_bytes": 1_000,
        "limit": limit,
        "action": "write",
        "outcome": None,
        "reason": None,
        "rows": None,
        "bytes_billed": None,
        "job_id": None,
        "warnings": first["warnings"],
    }
    assert len(first["warnings"]) == 1
    assert (second["file"], second["day"]) == ("example_b_2026-12-18.csv", "2026-12-18")
    assert (third["action"], third["source"], third["file"]) == ("invalid", None, None)
    assert third["reason"]


@pytest.mark.criterio("09-C19")
def test_report_as_json(repo, exports_bigquery, out):
    repo.write_export("example_b", CSV + "dated = true\n")
    repo.write_export("example_a", CSV)

    data = round_trip(export_run.to_json(run_exports(repo, out)))

    assert list(data) == ["directory", "exports", "stopped"]
    assert (data["directory"], data["stopped"]) == (str(out), None)
    assert all(list(item) == EXPORT_KEYS for item in data["exports"])
    first, second = data["exports"]
    assert (first["name"], first["outcome"], first["rows"]) == ("example_a", "written", len(ROWS))
    assert (first["bytes_billed"], first["job_id"]) == (BILLED, "example-job-1")
    assert (second["file"], second["day"]) == ("example_b_2026-12-18.csv", "2026-12-18")


@pytest.mark.criterio("09-C19")
def test_a_failure_and_a_stop_as_json(content_repo, exports_bigquery, clock, out):
    for name in ("example_a", "example_b", "example_c"):
        view_source(content_repo, exports_bigquery, f"{name}_source")
        content_repo.write_export(name, declaration(f"{name}_source"))
    error = api_exceptions.ServiceUnavailable("Example reason")
    program(exports_bigquery, "example_a_source", job_error=error)
    program(exports_bigquery, "example_b_source", job_error=AuthenticationError("expired"))

    with pytest.raises(ExportStoppedError) as raised:
        run_exports(content_repo, out)
    data = round_trip(export_run.to_json(raised.value.report))

    assert list(data) == ["directory", "exports", "stopped"]
    assert data["stopped"] == "session"
    assert all(list(item) == EXPORT_KEYS for item in data["exports"])
    assert [(item["name"], item["outcome"]) for item in data["exports"]] == [
        ("example_a", "failed"),
        ("example_b", "not_attempted"),
        ("example_c", "not_attempted"),
    ]
    assert data["exports"][0]["reason"].startswith("BigQuery ")
    assert "failure" not in data["exports"][0]


# --- Libreria --------------------------------------------------------------------------------


@pytest.mark.criterio("09-C20")
def test_the_library_uses_no_standard_streams(repo, out, capsys, monkeypatch):
    monkeypatch.setattr(sys, "stdin", None)
    configure_logging("debug")
    repo.write_export("example_e", CSV)
    resolved = profile_of(repo, out)

    checked = exports.check_exports(resolved)
    plan = export_run.plan_exports(resolved)
    report = export_run.run_exports(resolved, plan)

    assert checked[0].outcome == "valid"
    assert report.exports[0].outcome == "written"
    assert capsys.readouterr().out == ""


@pytest.mark.criterio("09-C20")
def test_the_types_are_frozen_and_typed(repo, out):
    repo.write_export("example_e", CSV + "dated = true\n")
    resolved = profile_of(repo, out)

    (checked,) = exports.check_exports(resolved)
    plan = export_run.plan_exports(resolved)

    assert isinstance(checked, exports.ExportCheck)
    assert isinstance(plan, export_run.ExportPlan)
    (item,) = plan.exports
    assert isinstance(item, export_run.DeclaredExport)
    assert item.day == date(2026, 12, 18)
    assert (plan.executable, plan.empty) == (True, False)
    assert "_contents" not in repr(plan)
    for kind in (
        exports.ExportCheck,
        exports.ExportDeclaration,
        export_run.DeclaredExport,
        export_run.ExportPlan,
        export_run.ExportReport,
    ):
        assert kind.__dataclass_params__.frozen
    with pytest.raises(dataclasses.FrozenInstanceError):
        item.outcome = "written"


@pytest.mark.criterio("09-C20")
def test_the_plan_runs_no_job_and_touches_no_disk(repo, exports_bigquery, out, tmp_path):
    repo.write_export("example_e", CSV)
    before = snapshot(tmp_path)

    plan = export_run.plan_exports(profile_of(repo, out))

    assert plan.executable
    assert jobs(exports_bigquery) == []
    assert snapshot(tmp_path) == before
    assert not out.exists()


@pytest.mark.criterio("09-C20")
@pytest.mark.parametrize(
    "problem", ["invalid", "over_limit", "other-project", "other-dataset", "other-directory"]
)
def test_a_plan_that_cannot_run_raises_before_any_request(
    repo, exports_bigquery, out, tmp_path, problem
):
    repo.write_export("example_a", CSV)
    overrides = {}
    if problem == "invalid":
        repo.write_export("example_b", "source = ")
    elif problem == "over_limit":
        overrides = {"max_bytes_billed": "1"}
    plan = export_run.plan_exports(profile_of(repo, out, **overrides))
    directory = out
    if problem == "other-project":
        overrides = {"project": "example-other"}
    elif problem == "other-dataset":
        overrides = {"custom_dataset": "example_other"}
    elif problem == "other-directory":
        directory = tmp_path / "elsewhere"
    built = exports_bigquery.built

    with pytest.raises(ExportPlanError) as raised:
        export_run.run_exports(profile_of(repo, directory, **overrides), plan)

    assert isinstance(raised.value, DtmError)
    assert exports_bigquery.built == built
    assert jobs(exports_bigquery) == []
    assert not out.exists()
    assert not (tmp_path / "elsewhere").exists()


@pytest.mark.criterio("09-C20")
def test_running_without_an_export_dir_is_a_configuration_error(repo, exports_bigquery, out):
    repo.write_export("example_a", CSV)
    plan = export_run.plan_exports(profile_of(repo, out))
    built = exports_bigquery.built

    with pytest.raises(ConfigurationError, match="export_dir"):
        export_run.run_exports(repo.profile(), plan)

    assert exports_bigquery.built == built
    assert not out.exists()


@pytest.mark.criterio("09-C20")
def test_a_failed_export_is_an_outcome_and_a_refused_session_an_exception(
    repo, exports_bigquery, out
):
    repo.write_export("example_e", CSV)
    program(exports_bigquery, job_error=api_exceptions.ServiceUnavailable("Example reason"))

    report = run_exports(repo, out)

    assert (report.exports[0].outcome, report.exports[0].failure) == ("failed", "bigquery")

    program(exports_bigquery, job_error=AuthenticationError("expired"))
    with pytest.raises(ExportStoppedError) as raised:
        run_exports(repo, out)

    assert raised.value.report.stopped == "session"
    assert raised.value.report.exports[0].outcome == "not_attempted"


@pytest.mark.criterio("09-C20")
def test_public_names():
    assert set(exports.__all__) == {"ExportCheck", "ExportDeclaration", "check_exports", "to_json"}
    assert set(export_run.__all__) == {
        "DeclaredExport",
        "ExportAction",
        "ExportFailure",
        "ExportOutcome",
        "ExportPlan",
        "ExportReport",
        "ExportStop",
        "plan_exports",
        "run_exports",
        "to_json",
    }
    assert all(hasattr(export_run, name) for name in export_run.__all__)
    assert all(hasattr(exports, name) for name in exports.__all__)
