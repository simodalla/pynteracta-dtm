# SPDX-License-Identifier: Apache-2.0
"""Scrittura delle tabelle nel modo ``replace`` (spec 08)."""

from __future__ import annotations

import pytest
from bigquery_fakes import CUSTOM_DATASET, column
from tables_helpers import (
    COLUMNS,
    REPLACE,
    ROWS,
    SOURCE,
    SOURCE_SQL,
    managed_table,
    program_source,
    publish_source,
)

from pynteracta_dtm import _bigquery, _tables, materialize
from pynteracta_dtm._tables import TableDeclaration

DECLARED_LIMIT = 2_000_000_000
COPY = "SELECT * FROM `example-project`.`example_custom`.`example_source`"


@pytest.fixture
def repo(content_repo, tables_bigquery):
    content_repo.write(SOURCE, SOURCE_SQL)
    publish_source(tables_bigquery)
    program_source(tables_bigquery)
    return content_repo


def run(repo, *names, **overrides):
    profile = repo.profile(**overrides)
    return materialize.materialize_tables(profile, materialize.plan_tables(profile, names))


def table(client, name="example_t"):
    return client.datasets[CUSTOM_DATASET][name]


def sent(client, method):
    return [call for call in client.calls if call.method == method]


@pytest.mark.criterio("08-C01")
def test_a_new_table_is_created_and_filled(repo, tables_bigquery):
    repo.write_table("example_t", REPLACE + 'description = "Example"\n')

    report = run(repo)

    (create,) = [w for w in tables_bigquery.writes if w.method == "create_table"]
    resource = create.resource
    assert resource["description"] == "Example"
    marker = _tables.table_marker(TableDeclaration("example_t", SOURCE, "replace"))
    assert resource["labels"] == {"pynteracta-dtm": marker}
    assert [f["name"] for f in resource["schema"]["fields"]] == ["example_id", "example_name"]
    assert "timePartitioning" not in resource
    assert (create.retry, create.timeout) == (None, _bigquery.WRITE_TIMEOUT)

    (job,) = sent(tables_bigquery, "query")
    config = job.config
    assert job.target == COPY
    assert config.destination.table_id == "example_t"
    assert config.destination.dataset_id == CUSTOM_DATASET
    assert (config.write_disposition, config.create_disposition) == (
        "WRITE_TRUNCATE",
        "CREATE_NEVER",
    )
    assert config.maximum_bytes_billed == repo.profile().settings.max_bytes_billed
    assert config.use_query_cache is False
    assert not config.schema_update_options
    assert job.job_id.startswith("pynteracta_dtm_materialize_")
    assert (job.retry, job.job_retry) == (None, None)
    (waited,) = sent(tables_bigquery, "result")
    assert waited.job_retry is None
    assert waited.timeout == _bigquery.MATERIALIZE_TIMEOUT

    (done,) = report.tables
    assert (done.outcome, done.rows, done.job_id) == ("created", len(ROWS), job.job_id)
    assert done.bytes_billed is not None
    assert report.stopped is None
    assert table(tables_bigquery).rows == ROWS


@pytest.mark.criterio("08-C01")
def test_the_limit_of_the_declaration_goes_to_the_job(repo, tables_bigquery):
    repo.write_table("example_t", REPLACE + f"max_bytes_billed = {DECLARED_LIMIT}\n")

    run(repo, max_bytes_billed="3000000000")

    (job,) = sent(tables_bigquery, "query")
    assert job.config.maximum_bytes_billed == DECLARED_LIMIT


@pytest.mark.criterio("08-C02")
def test_a_managed_table_is_replaced_in_place(repo, tables_bigquery):
    old = managed_table(tables_bigquery, "example_t", REPLACE, rows=[{"example_id": 9}])
    old.labels = {"example_other": "kept", "pynteracta-dtm": table_marker()}
    repo.write_table("example_t", REPLACE)

    report = run(repo)

    assert [w.method for w in tables_bigquery.writes] == []
    assert sent(tables_bigquery, "create_table") == []
    assert table(tables_bigquery).rows == ROWS
    assert table(tables_bigquery).labels["example_other"] == "kept"
    assert report.tables[0].outcome == "updated"


def table_marker():
    return _tables.table_marker(TableDeclaration("example_t", SOURCE, "replace"))


@pytest.mark.criterio("08-C02")
def test_a_changed_description_is_updated_and_a_removed_one_dropped(repo, tables_bigquery):
    managed_table(tables_bigquery, "example_t", REPLACE + 'description = "Old"\n')
    repo.write_table("example_t", REPLACE + 'description = "New"\n')
    managed_table(tables_bigquery, "example_u", REPLACE + 'description = "Old"\n')
    repo.write_table("example_u", REPLACE)

    run(repo)

    updates = {w.name: w for w in tables_bigquery.writes if w.method == "update_table"}
    assert set(updates["example_t"].fields) == {"description", "labels"}
    assert updates["example_t"].etag is not None
    assert table(tables_bigquery).description == "New"
    assert updates["example_u"].resource["description"] is None


@pytest.mark.criterio("08-C02")
def test_a_new_schema_replaces_the_old_one(repo, tables_bigquery):
    managed_table(tables_bigquery, "example_t", REPLACE, columns=[column("example_gone")])
    program_source(tables_bigquery, columns=COLUMNS)
    repo.write_table("example_t", REPLACE)

    run(repo)

    assert table(tables_bigquery).columns == COLUMNS
    assert not any(c.method == "delete_table" for c in tables_bigquery.calls)


@pytest.mark.criterio("08-C01")
def test_several_tables_in_order_of_name(repo, tables_bigquery):
    repo.write_table("example_b", REPLACE)
    repo.write_table("example_a", REPLACE)

    report = run(repo)

    assert [t.name for t in report.tables] == ["example_a", "example_b"]
    targets = [c.config.destination.table_id for c in sent(tables_bigquery, "query")]
    assert targets == ["example_a", "example_b"]
