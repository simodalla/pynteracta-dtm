# SPDX-License-Identifier: Apache-2.0
"""Interfaccia della libreria e JSON delle tabelle materializzate (spec 08)."""

from __future__ import annotations

import json
import sys

import pytest
from bigquery_fakes import CUSTOM_DATASET, FakeObject, JobPlan, column
from google.api_core import exceptions as api_exceptions
from tables_helpers import (
    COLUMNS,
    HISTORY,
    REPLACE,
    ROWS,
    SOURCE,
    SOURCE_SQL,
    managed_table,
    program_source,
    publish_source,
)

from pynteracta_dtm import exceptions, materialize, tables
from pynteracta_dtm.exceptions import (
    MaterializePlanError,
    MaterializeStoppedError,
    UncertainMaterializeError,
)
from pynteracta_dtm.logging import configure_logging

CHECK_KEYS = ["name", "outcome", "reason", "warnings"]
TABLE_KEYS = [
    "name",
    "source",
    "mode",
    "action",
    "day",
    "estimated_bytes",
    "limit",
    "columns",
    "changes",
    "outcome",
    "found",
    "reason",
    "rows",
    "bytes_billed",
    "job_id",
    "warnings",
]


@pytest.fixture
def repo(content_repo, tables_bigquery, clock):
    content_repo.write(SOURCE, SOURCE_SQL)
    publish_source(tables_bigquery)
    program_source(tables_bigquery)
    return content_repo


def round_trip(data):
    return json.loads(json.dumps(data))


@pytest.mark.criterio("08-C19")
def test_check_as_json(repo):
    repo.write_table("example_b", REPLACE)
    repo.write_table("example_a", "source = ")

    data = round_trip(tables.to_json(tables.check_tables(repo.profile())))

    assert list(data) == ["tables"]
    assert [table["name"] for table in data["tables"]] == ["example_a", "example_b"]
    assert all(list(table) == CHECK_KEYS for table in data["tables"])
    assert data["tables"][1] == {
        "name": "example_b",
        "outcome": "valid",
        "reason": None,
        "warnings": [],
    }


@pytest.mark.criterio("08-C19")
def test_plan_as_json(repo, tables_bigquery):
    managed_table(tables_bigquery, "example_h", HISTORY)
    program_source(tables_bigquery, columns=[*COLUMNS, column("example_more")])
    repo.write_table("example_h", HISTORY + 'description = "New"\n')
    repo.write_table("example_r", REPLACE)

    data = round_trip(materialize.to_json(materialize.plan_tables(repo.profile())))

    assert list(data) == ["tables", "warnings"]
    history, replace = data["tables"]
    assert list(history) == TABLE_KEYS
    assert history["day"] == "2026-12-18"
    assert history["columns"] == {"removed": [], "added": ["example_more"], "retyped": []}
    assert history["changes"] == ["description"]
    assert (history["action"], history["outcome"], history["rows"]) == ("update", None, None)
    assert (replace["day"], replace["columns"], replace["mode"]) == (None, None, "replace")


@pytest.mark.criterio("08-C19")
def test_report_as_json(repo, tables_bigquery):
    repo.write_table("example_a", REPLACE)

    report = materialize.materialize_tables(repo.profile(), materialize.plan_tables(repo.profile()))
    data = round_trip(materialize.to_json(report))

    assert list(data) == ["tables", "stopped", "warnings"]
    (table,) = data["tables"]
    assert (table["outcome"], table["rows"], data["stopped"]) == ("created", len(ROWS), None)
    assert table["job_id"].startswith("pynteracta_dtm_materialize_")


@pytest.mark.criterio("08-C19")
def test_an_interrupted_run_as_json(repo, tables_bigquery):
    for name in ("example_a", "example_b"):
        repo.write_table(name, REPLACE)
    tables_bigquery.job_plans["example_a"] = JobPlan(wait_error=ConnectionError("down"))

    with pytest.raises(UncertainMaterializeError) as raised:
        materialize.materialize_tables(repo.profile(), materialize.plan_tables(repo.profile()))
    data = round_trip(materialize.to_json(raised.value.report))

    assert data["stopped"] == "uncertain"
    assert [(t["outcome"], t["found"]) for t in data["tables"]] == [
        ("uncertain", "running"),
        ("not_attempted", None),
    ]


@pytest.mark.criterio("08-C20")
def test_the_library_uses_no_standard_streams(repo, capsys, monkeypatch):
    monkeypatch.setattr(sys, "stdin", None)
    configure_logging("debug")
    repo.write_table("example_a", REPLACE)

    checked = tables.check_tables(repo.profile())
    plan = materialize.plan_tables(repo.profile())
    report = materialize.materialize_tables(repo.profile(), plan)

    assert checked[0].outcome == "valid"
    assert report.tables[0].outcome == "created"
    assert capsys.readouterr().out == ""


@pytest.mark.criterio("08-C20")
@pytest.mark.parametrize("problem", ["invalid", "refused", "over_limit", "other-dataset"])
def test_a_plan_that_cannot_run_raises_before_any_request(repo, tables_bigquery, problem):
    repo.write_table("example_a", REPLACE)
    overrides = {}
    if problem == "invalid":
        repo.write_table("example_b", "source = ")
    elif problem == "refused":
        tables_bigquery.add(CUSTOM_DATASET, "example_a", FakeObject("TABLE"))
    elif problem == "over_limit":
        overrides = {"max_bytes_billed": "1"}
    plan = materialize.plan_tables(repo.profile(**overrides))
    if problem == "other-dataset":
        overrides = {"custom_dataset": "example_other"}
    built = tables_bigquery.built

    with pytest.raises(MaterializePlanError):
        materialize.materialize_tables(repo.profile(**overrides), plan)

    assert tables_bigquery.built == built
    assert tables_bigquery.writes == []


@pytest.mark.criterio("08-C20")
def test_stopped_and_uncertain_are_distinct_exceptions(repo, tables_bigquery):
    repo.write_table("example_a", REPLACE)
    error = api_exceptions.BadRequest("x", errors=[{"reason": "invalid", "message": "x"}])
    tables_bigquery.write_errors["example_a"] = (error, False)

    with pytest.raises(MaterializeStoppedError) as raised:
        materialize.materialize_tables(repo.profile(), materialize.plan_tables(repo.profile()))

    assert not isinstance(raised.value, UncertainMaterializeError)
    assert issubclass(UncertainMaterializeError, MaterializeStoppedError)
    assert raised.value.report.stopped == "failed"


@pytest.mark.criterio("08-C20")
def test_public_names():
    assert set(tables.__all__) == {
        "ColumnChanges",
        "TableCheck",
        "TableDeclaration",
        "check_tables",
        "to_json",
    }
    assert set(materialize.__all__) == {
        "ColumnChanges",
        "MaterializeAction",
        "MaterializeOutcome",
        "MaterializePlan",
        "MaterializeReport",
        "MaterializeStop",
        "TableMaterialize",
        "materialize_tables",
        "plan_tables",
        "to_json",
    }
    for module in (tables, materialize):
        assert all(getattr(module, name).__doc__ for name in module.__all__)


@pytest.mark.criterio("08-C20")
def test_every_exception_of_the_package_is_public():
    """Tutte le eccezioni del pacchetto stanno in ``__all__``, anche quelle delle tabelle."""
    defined = {
        name
        for name, value in vars(exceptions).items()
        if isinstance(value, type)
        and issubclass(value, exceptions.DtmError)
        and value.__module__ == exceptions.__name__
    }

    assert defined == set(exceptions.__all__)
