# SPDX-License-Identifier: Apache-2.0
"""Client BigQuery finto per le viste: solo metadati e prove a secco (spec 06)."""

from __future__ import annotations

import pytest
from bigquery_fakes import CUSTOM_DATASET, PROJECT, FakeObject, FakeQuery, ForbiddenCall
from google.api_core.exceptions import BadRequest
from google.cloud.bigquery import DatasetReference, QueryJobConfig, TableReference

DATASET = DatasetReference(PROJECT, CUSTOM_DATASET)
DRY = QueryJobConfig(dry_run=True)
ESTIMATE = 7


@pytest.mark.criterio("06-C13")
def test_fake_views_have_sql_description_and_dialect(views_bigquery):
    views_bigquery.add(
        CUSTOM_DATASET, "example_a", FakeObject(view_query="SELECT 1", description="Example")
    )
    views_bigquery.add(CUSTOM_DATASET, "example_old", FakeObject(view_query="x", legacy=True))

    table = views_bigquery.get_table(TableReference(DATASET, "example_a"))
    old = views_bigquery.get_table(TableReference(DATASET, "example_old"))

    assert (table.view_query, table.description) == ("SELECT 1", "Example")
    assert (table.view_use_legacy_sql, old.view_use_legacy_sql) == (False, True)


@pytest.mark.criterio("06-C13")
def test_dry_runs_are_programmed_by_text(views_bigquery):
    views_bigquery.dry_runs["example_bad"] = FakeQuery(dry_run_error=BadRequest("bad"))
    views_bigquery.dry_runs["example_big"] = FakeQuery(estimated_bytes=ESTIMATE)

    with pytest.raises(BadRequest):
        views_bigquery.query("SELECT example_bad", job_config=DRY)
    big = views_bigquery.query("SELECT example_big", job_config=DRY)
    other = views_bigquery.query("SELECT 1", job_config=DRY)

    assert big.total_bytes_processed == ESTIMATE
    assert other.total_bytes_processed == views_bigquery.query_result.estimated_bytes
    assert views_bigquery.methods() == ["dry_run"] * 3


@pytest.mark.criterio("06-C13")
def test_everything_but_metadata_and_dry_runs_is_forbidden(views_bigquery):
    with pytest.raises(ForbiddenCall):
        views_bigquery.query("SELECT 1")
    with pytest.raises(ForbiddenCall):
        views_bigquery.query("SELECT 1", job_config=QueryJobConfig())
    for method in ("list_rows", "create_table", "update_table", "delete_table", "query_and_wait"):
        with pytest.raises(ForbiddenCall):
            getattr(views_bigquery, method)("example")

    assert views_bigquery.jobs == []
