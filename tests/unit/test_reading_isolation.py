# SPDX-License-Identifier: Apache-2.0
"""Rete chiusa e client BigQuery finto della lettura (spec 05)."""

from __future__ import annotations

import bigquery_fakes as bf
import pytest
from google.cloud.bigquery import DatasetReference, QueryJobConfig, TableReference

ROWS = [{"example_id": 1, "example_name": "Example Person"}, {"example_id": 2}]
COLUMNS = [bf.column("example_id", "INTEGER"), bf.column("example_name")]


@pytest.mark.criterio("05-C18")
def test_reading_fake_records_queries_and_returns_real_rows():
    client = bf.FakeBigQueryClient(reads=True)
    client.query_result = bf.FakeQuery(columns=COLUMNS, rows=ROWS, page_size=1)

    plan = client.query("SELECT 1", job_config=QueryJobConfig(dry_run=True))
    job = client.query("SELECT 1", job_config=QueryJobConfig(maximum_bytes_billed=10))
    rows = job.result(max_results=1)

    assert plan.statement_type == "SELECT"
    assert plan.job_id is None
    assert job.job_id == "example-job-1"
    assert client.methods() == ["dry_run", "query", "result"]
    assert client.jobs[0][1].maximum_bytes_billed == 10  # noqa: PLR2004
    assert rows.total_rows == len(ROWS)
    assert [dict(row.items()) for row in rows] == [ROWS[0]]
    assert [f.name for f in rows.schema] == ["example_id", "example_name"]


@pytest.mark.criterio("05-C18")
def test_reading_fake_lists_rows_of_a_table():
    client = bf.FakeBigQueryClient(reads=True)
    client.add(bf.READ_DATASET, "EXAMPLE_TABLE", bf.FakeObject("TABLE", columns=COLUMNS, rows=ROWS))
    table = client.get_table(
        TableReference(DatasetReference(bf.PROJECT, bf.READ_DATASET), "EXAMPLE_TABLE")
    )

    rows = client.list_rows(table, selected_fields=table.schema[:1], max_results=1)

    assert [dict(r.items()) for r in rows] == [{"example_id": 1}]
    assert rows.total_rows == len(ROWS)
    assert client.calls[-1].selected_fields == ["example_id"]
    assert client.calls[-1].max_results == 1


@pytest.mark.criterio("05-C18")
@pytest.mark.parametrize("reads", [False, True])
def test_writes_stay_forbidden(reads):
    client = bf.FakeBigQueryClient(reads=reads)

    with pytest.raises(bf.ForbiddenCall):
        client.insert_rows("x", [])
    with pytest.raises(bf.ForbiddenCall):
        client.create_table("x")


@pytest.mark.criterio("05-C18")
def test_reads_are_forbidden_by_default():
    client = bf.FakeBigQueryClient()

    with pytest.raises(bf.ForbiddenCall):
        client.query("SELECT 1")
    with pytest.raises(bf.ForbiddenCall):
        client.list_rows("x")
