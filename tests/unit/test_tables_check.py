# SPDX-License-Identifier: Apache-2.0
"""Controllo delle tabelle dichiarate con la prova a secco: ``tables check`` (spec 08)."""

from __future__ import annotations

import json

import pytest
import requests
from bigquery_fakes import CUSTOM_DATASET, FakeObject, FakeQuery, column, table_rows
from google.api_core import exceptions as api_exceptions

from pynteracta_dtm import tables
from pynteracta_dtm.cli._common import (
    EXIT_AUTH,
    EXIT_BIGQUERY,
    EXIT_CONFIG,
    EXIT_INVALID_VIEWS,
    EXIT_SUCCESS,
    EXIT_USAGE,
)
from pynteracta_dtm.exceptions import UnknownTableError

SOURCE_SQL = "SELECT 1 AS example_id FROM `example-project`.`example_read`.`example_x`"
REPLACE = 'source = "example_source"\nmode = "replace"\n'
HISTORY = 'source = "example_source"\nmode = "history"\n'
COLUMNS = [column("example_id", "INTEGER"), column("example_name")]
ESTIMATE = 1_000
LIMIT = 500


@pytest.fixture
def repo(content_repo, tables_bigquery):
    content_repo.write("example_source", SOURCE_SQL)
    tables_bigquery.dry_runs["example_source"] = FakeQuery(
        columns=COLUMNS, estimated_bytes=ESTIMATE
    )
    return content_repo


def by_name(results):
    return {result.name: result for result in results}


def dry_runs(client):
    return [call for call in client.calls if call.method == "dry_run"]


@pytest.mark.criterio("08-C07")
def test_a_valid_declaration_reads_the_published_source(repo, tables_bigquery):
    repo.write_table("example_t", REPLACE)

    (result,) = tables.check_tables(repo.profile())

    assert (result.name, result.outcome, result.reason) == ("example_t", "valid", None)
    assert result.estimated_bytes == ESTIMATE
    (call,) = dry_runs(tables_bigquery)
    assert call.target == "SELECT * FROM `example-project`.`example_custom`.`example_source`"
    assert call.config.dry_run is True
    assert tables_bigquery.writes == []


@pytest.mark.criterio("08-C07")
def test_a_dry_run_refused_by_bigquery_makes_it_not_valid(repo, tables_bigquery):
    error = api_exceptions.NotFound(
        "Not found: Table example_source", errors=[{"reason": "notFound", "message": "Gone"}]
    )
    tables_bigquery.dry_runs["example_source"] = FakeQuery(dry_run_error=error)
    repo.write_table("example_t", REPLACE)

    (result,) = tables.check_tables(repo.profile())

    assert (result.outcome, result.reason) == ("invalid", "Gone")


@pytest.mark.criterio("08-C07")
@pytest.mark.parametrize("name", ["snapshot_date", "SNAPSHOT_DATE"])
def test_the_date_column_already_returned_by_the_view(repo, tables_bigquery, name):
    tables_bigquery.dry_runs["example_source"] = FakeQuery(columns=[column(name, "DATE")])
    repo.write_table("example_h", HISTORY)
    repo.write_table("example_d", HISTORY + 'date_column = "example_day"\n')

    results = by_name(tables.check_tables(repo.profile()))

    assert results["example_h"].outcome == "invalid"
    assert "already returns a column named 'snapshot_date'" in results["example_h"].reason
    assert results["example_d"].outcome == "valid"


@pytest.mark.criterio("08-C07")
def test_local_problems_and_valid_ones_together(repo, tables_bigquery):
    repo.write_table("example_bad", "source = ")
    repo.write_table("example_nofile", 'source = "example_missing"\nmode = "replace"\n')
    repo.write_table("example_t", REPLACE)

    results = by_name(tables.check_tables(repo.profile()))

    assert [r.outcome for r in results.values()] == ["invalid", "invalid", "valid"]
    assert len(dry_runs(tables_bigquery)) == 1


@pytest.mark.criterio("08-C11")
def test_estimate_over_the_limit_is_a_warning(repo):
    repo.write_table("example_t", REPLACE)

    (result,) = tables.check_tables(repo.profile(max_bytes_billed=str(LIMIT)))

    assert (result.outcome, result.over_limit, result.limit) == ("valid", True, LIMIT)
    assert any("over the limit" in warning for warning in result.warnings)


@pytest.mark.criterio("08-C11")
def test_the_limit_of_the_declaration_is_used_only_when_lower(repo, tables_bigquery):
    repo.write_table("example_low", REPLACE + f"max_bytes_billed = {LIMIT}\n")
    repo.write_table("example_high", REPLACE + "max_bytes_billed = 999999999999999\n")

    results = by_name(tables.check_tables(repo.profile()))

    assert results["example_low"].limit == LIMIT
    assert results["example_low"].over_limit is True
    limits = [call.config.maximum_bytes_billed for call in dry_runs(tables_bigquery)]
    assert LIMIT in limits
    assert any("higher than the limit" in w for w in results["example_high"].warnings)


@pytest.mark.criterio("08-C07")
def test_columns_changed_from_the_existing_table_are_a_warning(repo, tables_bigquery):
    tables_bigquery.add(
        CUSTOM_DATASET,
        "example_t",
        FakeObject("TABLE", columns=[column("example_id", "STRING"), column("example_old")]),
    )
    tables_bigquery.add(
        CUSTOM_DATASET,
        "example_h",
        FakeObject("TABLE", columns=[column("snapshot_date", "DATE"), *COLUMNS]),
    )
    repo.write_table("example_t", REPLACE)
    repo.write_table("example_h", HISTORY)

    results = by_name(tables.check_tables(repo.profile()))

    (warning,) = results["example_t"].warnings
    assert "removed 'example_old'" in warning
    assert "added 'example_name'" in warning
    assert "'example_id' (STRING to INTEGER)" in warning
    assert results["example_t"].columns is not None
    assert results["example_h"].warnings == ()


@pytest.mark.criterio("08-C07")
def test_unknown_name_before_the_network(repo, tables_bigquery):
    repo.write_table("example_t", REPLACE)

    with pytest.raises(UnknownTableError, match="example_x"):
        tables.check_tables(repo.profile(), ["example_t", "example_x"])

    assert tables_bigquery.built == 0


@pytest.mark.criterio("08-C07")
def test_no_client_without_declarations_to_try(repo, tables_bigquery):
    assert tables.check_tables(repo.profile()) == []
    repo.write_table("example_bad", "source = ")

    (result,) = tables.check_tables(repo.profile())

    assert result.outcome == "invalid"
    assert tables_bigquery.built == 0


@pytest.mark.criterio("08-C07")
def test_names_select_the_declarations(repo, tables_bigquery):
    repo.write_table("example_a", REPLACE)
    repo.write_table("example_b", REPLACE)

    results = tables.check_tables(repo.profile(), ["example_b"])

    assert [r.name for r in results] == ["example_b"]


# --- CLI -------------------------------------------------------------------------------------


def _without(repo, field):
    """Toglie ``field`` dal primo profilo del file, quello corrente."""
    head, name, rest = repo.config.read_text(encoding="utf-8").partition("[profiles.example]\n")
    lines = rest.split("\n")
    lines.remove(next(line for line in lines if line.startswith(field)))
    repo.config.write_text(head + name + "\n".join(lines), encoding="utf-8")


@pytest.mark.criterio("08-C07")
def test_cli_check_of_valid_declarations(repo):
    repo.write_table("example_t", REPLACE)

    result = repo.run("tables", "check")

    assert result.exit_code == EXIT_SUCCESS, result.stderr
    assert table_rows(result.stdout) == [["example_t", "valid", "1000 B", "1.0 GiB", ""]]
    assert result.stderr == ""


@pytest.mark.criterio("08-C07")
def test_cli_check_exits_7_and_shows_every_table(repo, tables_bigquery):
    repo.write_table("example_a", "source = ")
    repo.write_table("example_b", REPLACE)

    result = repo.run("tables", "check")

    assert result.exit_code == EXIT_INVALID_VIEWS
    rows = [row for row in table_rows(result.stdout) if row[0]]
    assert [row[:2] for row in rows] == [["example_a", "invalid"], ["example_b", "valid"]]


@pytest.mark.criterio("08-C07")
def test_cli_check_as_json(repo):
    repo.write_table("example_a", "source = ")
    repo.write_table("example_b", REPLACE)

    result = repo.run("tables", "check", output="json")

    assert result.exit_code == EXIT_INVALID_VIEWS
    data = json.loads(result.stdout)
    assert [(t["name"], t["outcome"]) for t in data["tables"]] == [
        ("example_a", "invalid"),
        ("example_b", "valid"),
    ]


@pytest.mark.criterio("12-C12")
def test_cli_check_leaves_unknown_bytes_empty(repo):
    repo.write_table("example_t", "source = ")

    result = repo.run("tables", "check")

    ((name, outcome, estimate, limit, _),) = table_rows(result.stdout)
    assert (name, outcome, estimate, limit) == ("example_t", "invalid", "", "")


@pytest.mark.criterio("08-C11")
def test_cli_check_warns_on_stderr_and_exits_0_over_the_limit(repo):
    repo.write_table("example_t", REPLACE + "max_bytes_billed = 999999999999999\n")

    result = repo.run("--max-bytes-billed", str(LIMIT), "tables", "check", output="json")

    assert result.exit_code == EXIT_SUCCESS
    assert "Warning: 'example_t': the estimate (1000 bytes) is over the limit" in result.stderr
    assert "higher than the limit of the profile" in result.stderr
    assert json.loads(result.stdout)["tables"][0]["outcome"] == "valid"


@pytest.mark.criterio("08-C21")
def test_cli_check_of_an_unknown_name_exits_2(repo, tables_bigquery):
    result = repo.run("tables", "check", "example_x")

    assert result.exit_code == EXIT_USAGE
    assert "example_x" in result.stderr
    assert result.stdout == ""
    assert tables_bigquery.built == 0


@pytest.mark.criterio("08-C21")
@pytest.mark.parametrize("field", ["project", "custom_dataset", "content_dir"])
def test_cli_check_without_a_field_exits_3(repo, tables_bigquery, field):
    repo.write_table("example_t", REPLACE)
    _without(repo, field)

    result = repo.run("tables", "check")

    assert result.exit_code == EXIT_CONFIG
    assert f"'{field}'" in result.stderr
    assert tables_bigquery.built == 0


@pytest.mark.criterio("08-C21")
@pytest.mark.usefixtures("memory_keychain")
def test_cli_check_without_a_session_exits_4(content_repo):
    content_repo.write("example_source", SOURCE_SQL)
    content_repo.write_table("example_t", REPLACE)

    result = content_repo.run("tables", "check")

    assert result.exit_code == EXIT_AUTH, result.stderr
    assert "auth login" in result.stderr
    assert result.stdout == ""


@pytest.mark.criterio("08-C21")
@pytest.mark.parametrize(
    "error",
    [api_exceptions.InternalServerError("no"), requests.ConnectionError("down")],
    ids=["server", "network"],
)
def test_cli_check_with_a_bigquery_error_exits_5(repo, tables_bigquery, error):
    repo.write_table("example_t", REPLACE)
    tables_bigquery.errors[CUSTOM_DATASET] = error

    result = repo.run("tables", "check", output="json")

    assert result.exit_code == EXIT_BIGQUERY, result.stderr
    assert result.stdout == ""
    assert tables_bigquery.writes == []
