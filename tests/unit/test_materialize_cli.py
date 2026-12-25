# SPDX-License-Identifier: Apache-2.0
"""Il comando ``tables materialize``: conferma, piano, resoconto e codici di uscita (spec 08)."""

from __future__ import annotations

import json

import pytest
import requests
import typer
from bigquery_fakes import CUSTOM_DATASET, FakeObject, JobPlan, table_rows
from google.api_core import exceptions as api_exceptions
from tables_helpers import (
    ESTIMATE,
    HISTORY,
    REPLACE,
    SOURCE,
    SOURCE_SQL,
    managed_table,
    program_source,
    publish_source,
)

from pynteracta_dtm import auth
from pynteracta_dtm.cli import tables as tables_cli
from pynteracta_dtm.cli._common import (
    EXIT_AUTH,
    EXIT_BIGQUERY,
    EXIT_CONFIG,
    EXIT_COST,
    EXIT_GENERIC,
    EXIT_INVALID_VIEWS,
    EXIT_REFUSED,
    EXIT_SUCCESS,
    EXIT_UNCERTAIN,
    EXIT_USAGE,
)
from pynteracta_dtm.exceptions import AuthenticationError
from pynteracta_dtm.materialize import MaterializePlan, MaterializeReport, TableMaterialize

RUN = ("tables", "materialize")


@pytest.fixture
def repo(content_repo, tables_bigquery, clock):
    content_repo.write(SOURCE, SOURCE_SQL)
    publish_source(tables_bigquery)
    program_source(tables_bigquery)
    return content_repo


@pytest.fixture
def no_client(monkeypatch):
    """I client chiesti: la lista resta vuota se l'uscita arriva prima della rete."""
    built = []
    monkeypatch.setattr(auth, "bigquery_client", built.append)
    return built


def jobs(client):
    return [call for call in client.calls if call.method == "query"]


def _without(repo, field):
    head, name, rest = repo.config.read_text(encoding="utf-8").partition("[profiles.example]\n")
    lines = rest.split("\n")
    lines.remove(next(line for line in lines if line.startswith(field)))
    repo.config.write_text(head + name + "\n".join(lines), encoding="utf-8")


# --- Conferma --------------------------------------------------------------------------------


@pytest.mark.criterio("08-C13")
def test_a_yes_writes_after_one_question(repo, tables_bigquery):
    repo.write_table("example_a", REPLACE)
    repo.write_table("example_b", REPLACE)
    managed_table(tables_bigquery, "example_b", REPLACE)

    result = repo.run(*RUN, terminal=True, answer="y\n")

    assert result.exit_code == EXIT_SUCCESS, result.stderr
    question = "Materialize 2 tables in dataset 'example_custom' (1 new, 1 updated)?"
    assert result.stderr.count(question) == 1
    assert len(jobs(tables_bigquery)) == 2  # noqa: PLR2004
    rows = [row for row in table_rows(result.stdout) if row[0]]
    assert [row[4] for row in rows[:2]] == ["create", "update"]
    assert [row[2] for row in rows[-2:]] == ["created", "updated"]


@pytest.mark.criterio("08-C13")
@pytest.mark.parametrize("answer", ["n\n", "\n", ""], ids=["no", "empty", "end-of-input"])
def test_anything_but_yes_writes_nothing(repo, tables_bigquery, answer):
    repo.write_table("example_a", REPLACE)

    result = repo.run(*RUN, terminal=True, answer=answer)

    assert result.exit_code == EXIT_GENERIC
    assert "Nothing was written" in result.stderr
    assert tables_bigquery.writes == []
    assert jobs(tables_bigquery) == []


@pytest.mark.criterio("08-C13")
def test_an_interrupted_question_writes_nothing(repo, tables_bigquery, monkeypatch):
    repo.write_table("example_a", REPLACE)

    def interrupted(*_, **__):
        raise typer.Abort  # quello che typer.confirm solleva per Ctrl-C

    monkeypatch.setattr("typer.confirm", interrupted)
    result = repo.run(*RUN, terminal=True)

    assert result.exit_code == EXIT_GENERIC
    assert tables_bigquery.writes == []


@pytest.mark.criterio("08-C13")
@pytest.mark.parametrize("output", ["table", "json"])
def test_no_confirmation_possible_exits_2_before_the_network(repo, no_client, output):
    repo.write_table("example_a", REPLACE)

    result = repo.run(*RUN, output=output, terminal=output == "json")

    assert result.exit_code == EXIT_USAGE
    assert "--yes or --dry-run" in result.stderr
    assert result.stdout == ""
    assert no_client == []


@pytest.mark.criterio("08-C13")
def test_dry_run_with_yes_is_a_usage_error(repo, no_client):
    result = repo.run(*RUN, "--dry-run", "--yes")

    assert result.exit_code == EXIT_USAGE
    assert no_client == []


@pytest.mark.criterio("12-C05")
def test_y_is_yes(repo, tables_bigquery):
    repo.write_table("example_a", REPLACE)
    refused = repo.run(*RUN, "--dry-run", "-y")
    assert refused.exit_code == EXIT_USAGE
    assert tables_bigquery.writes == []

    result = repo.run(*RUN, "-y")

    assert result.exit_code == EXIT_SUCCESS, result.stderr
    assert "?" not in result.stderr
    assert [write.name for write in tables_bigquery.writes] == ["example_a"]


@pytest.mark.criterio("08-C13")
@pytest.mark.parametrize(
    ("problem", "code"),
    [
        (None, EXIT_SUCCESS),
        ("invalid", EXIT_INVALID_VIEWS),
        ("refused", EXIT_REFUSED),
        ("over_limit", EXIT_COST),
    ],
)
def test_dry_run_shows_the_plan_and_writes_nothing(repo, tables_bigquery, problem, code):
    repo.write_table("example_a", HISTORY)
    options = []
    if problem == "invalid":
        repo.write_table("example_b", "source = ")
    elif problem == "refused":
        tables_bigquery.add(CUSTOM_DATASET, "example_a", FakeObject("TABLE"))
    elif problem == "over_limit":
        options = ["--max-bytes-billed", str(ESTIMATE - 1)]

    result = repo.run(*options, *RUN, "--dry-run")

    assert result.exit_code == code, result.stderr
    assert "example_a" in result.stdout
    assert "2026-12-18" in result.stdout
    assert tables_bigquery.writes == []
    assert jobs(tables_bigquery) == []


@pytest.mark.criterio("08-C13")
@pytest.mark.parametrize("state", ["missing", "empty"])
def test_no_declarations_exits_0_without_asking(repo, tables_bigquery, state):
    if state == "empty":
        repo.tables.mkdir()

    result = repo.run(*RUN, terminal=True)

    assert result.exit_code == EXIT_SUCCESS, result.stderr
    assert "nothing to do" in result.stderr
    assert "Materialize" not in result.stderr
    assert tables_bigquery.built == 0


# --- Piano non eseguibile --------------------------------------------------------------------


@pytest.mark.criterio("08-C12")
@pytest.mark.parametrize(
    ("problems", "code"),
    [
        ({"invalid", "refused", "over_limit"}, EXIT_INVALID_VIEWS),
        ({"refused", "over_limit"}, EXIT_REFUSED),
        ({"over_limit"}, EXIT_COST),
    ],
)
def test_a_plan_that_cannot_run_exits_7_then_9_then_6(repo, tables_bigquery, problems, code):
    repo.write_table("example_c", REPLACE + f"max_bytes_billed = {ESTIMATE - 1}\n")
    if "invalid" in problems:
        repo.write_table("example_a", "source = ")
    if "refused" in problems:
        repo.write_table("example_b", REPLACE)
        tables_bigquery.add(CUSTOM_DATASET, "example_b", FakeObject("TABLE"))

    result = repo.run(*RUN, "--yes", output="json")

    assert result.exit_code == code
    data = json.loads(result.stdout)
    assert {t["action"] for t in data["tables"]} == problems
    assert "Nothing was written" in result.stderr
    assert tables_bigquery.writes == []


# --- Dopo le scritture -----------------------------------------------------------------------


def report_with(stopped):
    table = TableMaterialize("example_a", SOURCE, "replace", "create", outcome="created")
    return MaterializeReport((table,), stopped)


@pytest.mark.criterio("08-C14")
@pytest.mark.parametrize(
    ("stopped", "code"),
    [
        ("uncertain", EXIT_UNCERTAIN),
        ("session", EXIT_AUTH),
        ("failed", EXIT_BIGQUERY),
        ("cost", EXIT_COST),
        ("refused", EXIT_REFUSED),
        ("interrupted", EXIT_GENERIC),
        (None, EXIT_SUCCESS),
    ],
)
def test_the_exit_code_after_the_writes(stopped, code):
    assert tables_cli._materialize_code(report_with(stopped)) == code


@pytest.mark.criterio("08-C14")
def test_a_failed_write_shows_the_report_and_exits_5(repo, tables_bigquery):
    for name in ("example_a", "example_b", "example_c"):
        repo.write_table(name, REPLACE)
    error = api_exceptions.BadRequest("x", errors=[{"reason": "invalid", "message": "Bad"}])
    tables_bigquery.write_errors["example_b"] = (error, False)

    result = repo.run(*RUN, "--yes")

    assert result.exit_code == EXIT_BIGQUERY
    rows = [row for row in table_rows(result.stdout) if row[0] and row[0] != "#"]
    outcomes = [(row[1], row[2]) for row in rows if row[1].startswith("example_")]
    assert outcomes[-3:] == [
        ("example_a", "created"),
        ("example_b", "failed"),
        ("example_c", "not_attempted"),
    ]
    assert "BigQuery refused to write a table" in result.stderr


@pytest.mark.criterio("08-C15")
def test_an_uncertain_write_exits_10_with_advice(repo, tables_bigquery):
    repo.write_table("example_a", REPLACE)
    tables_bigquery.job_plans["example_a"] = JobPlan(
        wait_error=requests.ConnectionError("down"), state="RUNNING"
    )

    result = repo.run(*RUN, "--yes", output="json")

    assert result.exit_code == EXIT_UNCERTAIN
    (table,) = json.loads(result.stdout)["tables"]
    assert (table["outcome"], table["found"]) == ("uncertain", "running")
    assert "Look at the table and at its copy job" in result.stderr


@pytest.mark.criterio("08-C19")
def test_json_is_one_object_also_when_stopped_after_the_first_table(repo, tables_bigquery):
    for name in ("example_a", "example_b"):
        repo.write_table(name, REPLACE)
    error = api_exceptions.BadRequest("x", errors=[{"reason": "invalid", "message": "Bad"}])
    tables_bigquery.write_errors["example_b"] = (error, False)

    result = repo.run(*RUN, "--yes", output="json")

    data = json.loads(result.stdout)
    assert [t["name"] for t in data["tables"]] == ["example_a", "example_b"]
    assert data["stopped"] == "failed"


@pytest.mark.criterio("08-C21")
def test_an_expired_session_during_the_writes_exits_4_with_the_report(repo, tables_bigquery):
    repo.write_table("example_a", REPLACE)
    tables_bigquery.write_errors["example_a"] = (AuthenticationError("expired"), False)

    result = repo.run(*RUN, "--yes", output="json")

    assert result.exit_code == EXIT_AUTH
    assert "auth login" in result.stderr
    assert json.loads(result.stdout)["stopped"] == "session"


@pytest.mark.criterio("08-C21")
def test_a_denied_write_names_the_permissions(repo, tables_bigquery):
    repo.write_table("example_a", REPLACE)
    error = api_exceptions.Forbidden("no", errors=[{"reason": "accessDenied", "message": "no"}])
    tables_bigquery.write_errors["example_a"] = (error, False)

    result = repo.run(*RUN, "--yes", output="json")

    assert result.exit_code == EXIT_BIGQUERY
    (table,) = json.loads(result.stdout)["tables"]
    assert "create and update tables and run query jobs in the custom dataset" in table["reason"]


# --- Errori prima di scrivere ----------------------------------------------------------------


@pytest.mark.criterio("08-C21")
@pytest.mark.parametrize("field", ["project", "custom_dataset", "content_dir"])
def test_a_missing_field_exits_3(repo, no_client, field):
    repo.write_table("example_a", REPLACE)
    _without(repo, field)

    result = repo.run(*RUN, "--yes")

    assert result.exit_code == EXIT_CONFIG
    assert no_client == []


@pytest.mark.criterio("08-C21")
@pytest.mark.usefixtures("memory_keychain")
def test_without_a_session_exits_4(content_repo):
    content_repo.write(SOURCE, SOURCE_SQL)
    content_repo.write_table("example_a", REPLACE)

    result = content_repo.run(*RUN, "--yes")

    assert result.exit_code == EXIT_AUTH
    assert "auth login" in result.stderr


@pytest.mark.criterio("08-C21")
def test_a_bigquery_error_in_the_plan_exits_5(repo, tables_bigquery):
    repo.write_table("example_a", REPLACE)
    tables_bigquery.errors[CUSTOM_DATASET] = requests.ConnectionError("down")

    result = repo.run(*RUN, "--yes", output="json")

    assert result.exit_code == EXIT_BIGQUERY
    assert result.stdout == ""
    assert tables_bigquery.writes == []


@pytest.mark.criterio("08-C21")
def test_an_unknown_name_exits_2(repo, tables_bigquery):
    result = repo.run(*RUN, "--yes", "example_x")

    assert result.exit_code == EXIT_USAGE
    assert tables_bigquery.built == 0


# --- Byte leggibili (spec 12) ----------------------------------------------------------------


@pytest.mark.criterio("12-C12")
def test_bytes_have_a_unit_in_the_tables_and_are_integers_in_json(repo):
    repo.write_table("example_a", REPLACE)

    shown = repo.run(*RUN, "--yes")
    plan = repo.run(*RUN, "--dry-run", output="json")
    report = repo.run(*RUN, "--yes", output="json")

    planned, written = [row for row in table_rows(shown.stdout) if row[0]]
    assert planned[6:8] == ["1000 B", "1.0 GiB"]
    assert written[5] == "10.0 MiB"
    (table,) = json.loads(plan.stdout)["tables"]
    assert (table["estimated_bytes"], table["limit"]) == (ESTIMATE, 1_073_741_824)
    assert json.loads(report.stdout)["tables"][0]["bytes_billed"] == 10_485_760  # noqa: PLR2004


@pytest.mark.criterio("12-C12")
def test_bytes_that_are_not_known_are_an_empty_cell(capsys):
    table = TableMaterialize("example_a", None, None, "invalid", outcome="failed")

    tables_cli._print_plan(MaterializePlan("example-project", "example_custom", (table,)))
    tables_cli._print_report(MaterializeReport((table,)))

    planned, reported = table_rows(capsys.readouterr().out)
    assert planned[6:8] == ["", ""]
    assert reported[5] == ""
