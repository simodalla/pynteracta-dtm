# SPDX-License-Identifier: Apache-2.0
"""Prova a secco e query: libreria (spec 05, T07) e comando ``query`` (T12)."""

from __future__ import annotations

import bigquery_fakes as bf
import pytest
from google.api_core import exceptions as api_exceptions

from pynteracta_dtm import reading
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
