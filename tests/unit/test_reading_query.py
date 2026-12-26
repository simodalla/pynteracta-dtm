# SPDX-License-Identifier: Apache-2.0
"""Prova a secco e query: libreria (spec 05, T07) e comando ``query`` (T12)."""

from __future__ import annotations

import json

import bigquery_fakes as bf
import pytest
from google.api_core import exceptions as api_exceptions
from typer.testing import CliRunner

from pynteracta_dtm import reading
from pynteracta_dtm.cli import app
from pynteracta_dtm.exceptions import ConfigurationError, CostLimitError, QueryRejectedError

GIB = 1_073_741_824
MANY = 250
SMALL_LIMIT = 10
LIMIT_REASON = [{"reason": "bytesBilledLimitExceeded", "message": "Query exceeded limit"}]


def _rows(count: int) -> list[dict[str, object]]:
    return [{"example_id": i, "example_name": f"Example Person {i}"} for i in range(count)]


COLUMNS = [bf.column("example_id", "INTEGER"), bf.column("example_name")]


@pytest.fixture
def results(reading_bigquery):
    reading_bigquery.query_result = bf.FakeQuery(columns=COLUMNS, rows=_rows(3))
    return reading_bigquery


# --- Libreria ---------------------------------------------------------------------------------


@pytest.mark.criterio("05-C04")
@pytest.mark.parametrize(("estimate", "over"), [(1_000, False), (GIB + 1, True)])
def test_dry_run_reports_type_estimate_limit_and_excess(results, catalog_profile, estimate, over):
    results.query_result.estimated_bytes = estimate

    plan = reading.dry_run(catalog_profile(), "SELECT 1")

    assert plan == reading.DryRun("SELECT", estimate, GIB, over)
    assert results.methods() == ["dry_run", "close"]
    config = results.calls[0].config
    assert config.dry_run is True
    assert config.use_query_cache is False


@pytest.mark.criterio("05-C02")
def test_dry_run_refuses_a_non_read_without_calls(results, catalog_profile):
    with pytest.raises(QueryRejectedError):
        reading.dry_run(catalog_profile(), "DELETE FROM EXAMPLE_TABLE WHERE TRUE")

    assert results.calls == []
    assert results.built == 0


@pytest.mark.criterio("05-C02")
@pytest.mark.parametrize("call", ["dry_run", "run_query"])
def test_a_dry_run_that_is_not_select_is_refused(results, catalog_profile, call):
    results.query_result.statement_type = "SCRIPT"

    with pytest.raises(QueryRejectedError) as raised:
        getattr(reading, call)(catalog_profile(), "SELECT 1")

    assert "SCRIPT" in raised.value.reason
    assert results.methods() == ["dry_run", "close"]


@pytest.mark.criterio("05-C01")
@pytest.mark.parametrize(
    "sql",
    [
        "SELECT example_id, example_name FROM EXAMPLE_TABLE",
        "WITH a AS (SELECT 1 AS x) SELECT * FROM a",
        "SELECT 1 UNION ALL SELECT 2",
        "FROM EXAMPLE_TABLE |> WHERE example_id > 1",
    ],
)
def test_run_query_dry_runs_then_runs_with_cap_and_default_dataset(results, catalog_profile, sql):
    result = reading.run_query(catalog_profile(), sql)

    assert results.methods() == ["dry_run", "query", "result", "close"]
    for call in results.calls[:2]:
        assert call.target == sql
        assert call.retry is not None
        dataset = call.config.default_dataset
        assert (dataset.project, dataset.dataset_id) == (bf.PROJECT, bf.READ_DATASET)
    job = results.calls[1].config
    assert job.maximum_bytes_billed == GIB
    assert not job.dry_run
    assert job.destination is None
    assert job.write_disposition is None
    assert job.create_disposition is None
    assert [c.name for c in result.columns] == ["example_id", "example_name"]
    assert result.rows == tuple(_rows(3))
    assert result.total_rows == len(result.rows)
    assert result.truncated is False
    assert result.job_id == "example-job-1"
    assert result.bytes_processed == results.query_result.estimated_bytes
    assert result.bytes_billed == results.query_result.bytes_billed
    assert result.source == "query"


@pytest.mark.criterio("05-C03")
def test_estimate_over_the_cap_runs_no_job(results, catalog_profile):
    results.query_result.estimated_bytes = GIB + 1

    with pytest.raises(CostLimitError) as raised:
        reading.run_query(catalog_profile(), "SELECT 1")

    assert (raised.value.estimated_bytes, raised.value.limit) == (GIB + 1, GIB)
    assert results.jobs == []


@pytest.mark.criterio("05-C03")
def test_estimate_equal_to_the_cap_runs(results, catalog_profile):
    results.query_result.estimated_bytes = GIB

    reading.run_query(catalog_profile(), "SELECT 1")

    assert len(results.jobs) == 1


@pytest.mark.criterio("05-C03")
@pytest.mark.parametrize("where", ["job_error", "result_error"])
def test_job_stopped_by_bigquery_for_the_cap(results, catalog_profile, where):
    setattr(results.query_result, where, api_exceptions.BadRequest("limit", errors=LIMIT_REASON))

    with pytest.raises(CostLimitError) as raised:
        reading.run_query(catalog_profile(), "SELECT 1")

    assert raised.value.limit == GIB
    assert raised.value.estimated_bytes is None


@pytest.mark.criterio("05-C03")
def test_the_cap_comes_from_the_profile(results, catalog_profile):
    results.query_result.estimated_bytes = SMALL_LIMIT + 1

    with pytest.raises(CostLimitError):
        reading.run_query(catalog_profile(max_bytes_billed=str(SMALL_LIMIT)), "SELECT 1")
    results.query_result.estimated_bytes = SMALL_LIMIT
    reading.run_query(catalog_profile(max_bytes_billed=str(SMALL_LIMIT)), "SELECT 1")

    assert results.jobs[0][1].maximum_bytes_billed == SMALL_LIMIT


@pytest.mark.criterio("05-C06")
def test_max_rows_limits_the_rows_returned(results, catalog_profile):
    results.query_result.rows = _rows(MANY)

    limited = reading.run_query(catalog_profile(), "SELECT 1", max_rows=5)
    everything = reading.run_query(catalog_profile(), "SELECT 1")

    assert len(limited.rows) == 5  # noqa: PLR2004
    assert limited.total_rows == MANY
    assert limited.truncated is True
    assert len(everything.rows) == MANY
    assert everything.truncated is False


@pytest.mark.criterio("05-C17")
@pytest.mark.parametrize("profile", ["noproject", "noread"])
@pytest.mark.parametrize("call", ["dry_run", "run_query"])
def test_missing_project_or_read_dataset_before_the_client(results, catalog_profile, profile, call):
    with pytest.raises(ConfigurationError):
        getattr(reading, call)(catalog_profile(profile), "SELECT 1")

    assert results.built == 0


@pytest.mark.criterio("05-C15")
def test_to_json_of_a_dry_run(results, catalog_profile):
    plan = reading.dry_run(catalog_profile(), "SELECT 1")

    assert reading.to_json(plan) == {
        "statement_type": "SELECT",
        "estimated_bytes": 1_000,
        "limit": GIB,
        "over_limit": False,
    }


# --- Comando `query` (T12) --------------------------------------------------------------------

USAGE_ERROR = 2
COST_ERROR = 6
runner = CliRunner()


def _cli(config, *args, input=None):
    return runner.invoke(app, ["--config-file", str(config), *args], input=input)


@pytest.mark.criterio("05-C01")
def test_query_prints_a_table(results, catalog_config):
    result = _cli(catalog_config, "query", "SELECT example_id, example_name FROM EXAMPLE_TABLE")

    assert result.exit_code == 0, result.stderr
    assert bf.table_rows(result.stdout) == [[str(i), f"Example Person {i}"] for i in range(3)]
    assert "example_name" in result.stdout
    assert results.methods() == ["dry_run", "query", "result", "close"]


@pytest.mark.criterio("05-C01")
def test_query_prints_square_brackets_as_they_are(results, catalog_config):
    results.query_result = bf.FakeQuery(
        columns=[bf.column("example [foo]"), bf.column("example [/b]")],
        rows=[{"example [foo]": "x [/b] y", "example [/b]": "a [foo] b"}],
    )

    result = _cli(catalog_config, "query", "SELECT 1")

    assert result.exit_code == 0, result.stderr
    assert "example [foo]" in result.stdout
    assert "example [/b]" in result.stdout
    assert ["x [/b] y", "a [foo] b"] in bf.table_rows(result.stdout)


@pytest.mark.criterio("05-C01")
def test_query_as_json(results, catalog_config):
    result = _cli(catalog_config, "--output", "json", "query", "SELECT 1")

    assert result.exit_code == 0, result.stderr
    assert json.loads(result.stdout) == _rows(3)
    assert result.stderr == ""


@pytest.mark.criterio("05-C02")
@pytest.mark.parametrize(
    "sql", ["DELETE FROM EXAMPLE_TABLE WHERE TRUE", "SELECT 1; SELECT 2", "SELEC 1"]
)
def test_query_refuses_non_reads_with_2(results, catalog_config, sql):
    result = _cli(catalog_config, "query", sql)

    assert result.exit_code == USAGE_ERROR
    assert "the query was refused" in result.stderr
    assert results.calls == []
    assert result.stdout == ""


@pytest.mark.criterio("05-C02")
def test_query_refused_by_the_dry_run(results, catalog_config):
    results.query_result.statement_type = "SCRIPT"

    result = _cli(catalog_config, "query", "SELECT 1")

    assert result.exit_code == USAGE_ERROR
    assert "SCRIPT" in result.stderr
    assert results.jobs == []


@pytest.mark.criterio("05-C03")
def test_query_over_the_cap_exits_with_6(results, catalog_config):
    results.query_result.estimated_bytes = GIB + 1

    result = _cli(catalog_config, "query", "SELECT 1")

    assert result.exit_code == COST_ERROR
    assert str(GIB + 1) in result.stderr
    assert str(GIB) in result.stderr
    assert "--max-bytes-billed" in result.stderr
    assert results.jobs == []


@pytest.mark.criterio("05-C03")
def test_query_stopped_by_bigquery_exits_with_6(results, catalog_config):
    results.query_result.result_error = api_exceptions.BadRequest("limit", errors=LIMIT_REASON)

    result = _cli(catalog_config, "query", "SELECT 1")

    assert result.exit_code == COST_ERROR


@pytest.mark.criterio("05-C03")
def test_max_bytes_billed_option_changes_the_cap(results, catalog_config):
    results.query_result.estimated_bytes = SMALL_LIMIT + 1

    result = _cli(catalog_config, "--max-bytes-billed", str(SMALL_LIMIT), "query", "SELECT 1")

    assert result.exit_code == COST_ERROR
    assert str(SMALL_LIMIT) in result.stderr


@pytest.mark.criterio("05-C04")
@pytest.mark.criterio("12-C12")
@pytest.mark.parametrize(
    ("estimate", "shown", "over"),
    [(1_000, "1000 B", False), (0, "0 B", False), (2 * GIB, "2.0 GiB", True)],
)
def test_dry_run_option(results, catalog_config, estimate, shown, over):
    results.query_result.estimated_bytes = estimate

    table = _cli(catalog_config, "query", "--dry-run", "SELECT 1")
    as_json = _cli(catalog_config, "--output", "json", "query", "--dry-run", "SELECT 1")

    assert table.exit_code == 0, table.stderr
    cells = {row[0]: row[1] for row in bf.table_rows(table.stdout)}
    assert cells == {
        "statement_type": "SELECT",
        "estimated_bytes": shown,
        "limit": "1.0 GiB",
        "over_limit": str(over).lower(),
    }
    assert json.loads(as_json.stdout) == {
        "statement_type": "SELECT",
        "estimated_bytes": estimate,
        "limit": GIB,
        "over_limit": over,
    }
    assert set(results.methods()) == {"dry_run", "close"}


@pytest.mark.criterio("05-C04")
def test_dry_run_of_a_non_read_exits_with_2(results, catalog_config):
    result = _cli(catalog_config, "query", "--dry-run", "DROP TABLE EXAMPLE_TABLE")

    assert result.exit_code == USAGE_ERROR


@pytest.mark.criterio("05-C05")
def test_query_from_a_file_and_from_stdin(results, catalog_config, tmp_path):
    sql = "SELECT example_id FROM EXAMPLE_TABLE"
    source = tmp_path / "q.sql"
    source.write_text(sql, encoding="utf-8")

    from_file = _cli(catalog_config, "query", "--file", str(source))
    from_stdin = _cli(catalog_config, "query", "--file", "-", input=sql)

    assert from_file.exit_code == 0, from_file.stderr
    assert from_stdin.exit_code == 0, from_stdin.stderr
    assert [c.target for c in results.calls if c.method == "dry_run"] == [sql, sql]


@pytest.mark.criterio("05-C05")
@pytest.mark.parametrize(
    "args",
    [
        ["SELECT 1", "--file", "q.sql"],
        [],
        ["--file", "missing.sql"],
    ],
    ids=["both", "neither", "missing-file"],
)
def test_query_source_errors(results, catalog_config, tmp_path, monkeypatch, args):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "q.sql").write_text("SELECT 1", encoding="utf-8")

    result = _cli(catalog_config, "query", *args)

    assert result.exit_code == USAGE_ERROR
    assert results.calls == []
    if "missing.sql" in args:
        assert "missing.sql" in result.stderr


@pytest.mark.criterio("05-C06")
@pytest.mark.parametrize(("option", "shown"), [(None, 100), ("5", 5), ("500", 100)])
def test_rows_on_screen_are_capped(results, catalog_config, option, shown):
    results.query_result.rows = _rows(MANY)
    args = [] if option is None else ["--max-rows", option]

    result = _cli(catalog_config, "--output", "json", "query", *args, "SELECT 1")

    assert result.exit_code == 0, result.stderr
    assert len(json.loads(result.stdout)) == shown
    assert f"showing {shown} of {MANY} rows" in result.stderr


@pytest.mark.criterio("05-C06")
def test_no_warning_when_every_row_is_shown(results, catalog_config):
    results.query_result.rows = _rows(100)

    result = _cli(catalog_config, "query", "SELECT 1")

    assert result.exit_code == 0
    assert "showing" not in result.stderr


@pytest.mark.criterio("05-C06")
@pytest.mark.parametrize("value", ["0", "-1"])
def test_max_rows_below_one_is_a_usage_error(results, catalog_config, value):
    result = _cli(catalog_config, "query", f"--max-rows={value}", "SELECT 1")

    assert result.exit_code == USAGE_ERROR
    assert results.calls == []


@pytest.mark.criterio("05-C06")
def test_query_warning_suggests_export(results, catalog_config):
    results.query_result.rows = _rows(MANY)

    result = _cli(catalog_config, "query", "SELECT 1")

    assert "use --export to write them all" in result.stderr


# --- Parametri della query (spec 10, T01) -------------------------------------------------------


@pytest.mark.criterio("10-C01")
@pytest.mark.criterio("10-C02")
def test_query_and_view_preview_send_no_query_parameters(results, catalog_profile):
    """Caratterizzazione: query e anteprima di una vista non hanno parametri di query."""
    results.add(bf.READ_DATASET, "EXAMPLE_VIEW", bf.FakeObject("VIEW", columns=COLUMNS))

    reading.run_query(catalog_profile(), "SELECT 1")
    reading.preview(catalog_profile(), "EXAMPLE_VIEW")

    jobs = ["dry_run", "query", "result", "close"]
    assert results.methods() == [*jobs, "get_table", *jobs]
    configs = [call.config for call in results.calls if call.method in {"dry_run", "query"}]
    for config in configs:
        assert config.query_parameters == []
        dataset = config.default_dataset
        assert (dataset.project, dataset.dataset_id) == (bf.PROJECT, bf.READ_DATASET)
    assert [c.maximum_bytes_billed for c in configs if not c.dry_run] == [GIB, GIB]
