# SPDX-License-Identifier: Apache-2.0
"""Scritture ammesse di ``tables materialize``, rete e valori finti (spec 08).

I primi test fissano il client BigQuery finto che scrive tabelle: accetta solo ciò che lo
strumento può fare.
"""

from __future__ import annotations

import pytest
from bigquery_fakes import (
    CUSTOM_DATASET,
    PROJECT,
    READ_DATASET,
    FakeObject,
    FakeQuery,
    JobPlan,
    column,
)
from bigquery_fakes import ForbiddenCall as Forbidden
from google.api_core import exceptions as api_exceptions
from google.cloud.bigquery import (
    DatasetReference,
    QueryJobConfig,
    SchemaField,
    SchemaUpdateOption,
    Table,
    TableReference,
    TimePartitioning,
)

DATASET = DatasetReference(PROJECT, CUSTOM_DATASET)
SOURCE = "SELECT * FROM `example-project`.`example_custom`.`example_source`"
COLUMNS = [column("example_id", "INTEGER"), column("example_name")]
ROWS = [{"example_id": 1, "example_name": "a"}, {"example_id": 2, "example_name": "b"}]


def new_table(name="example_t", *, partition=None):
    table = Table(TableReference(DATASET, name), schema=[SchemaField("example_id", "INTEGER")])
    table.time_partitioning = partition
    return table


def copy(destination, *, truncate=True, never=True, limit=10**9, addition=False):
    config = QueryJobConfig(
        destination=destination,
        write_disposition="WRITE_TRUNCATE" if truncate else "WRITE_APPEND",
        create_disposition="CREATE_NEVER" if never else "CREATE_IF_NEEDED",
    )
    if limit is not None:
        config.maximum_bytes_billed = limit
    if addition:
        config.schema_update_options = [SchemaUpdateOption.ALLOW_FIELD_ADDITION]
    return config


def run(client, config, job_id="example-job"):
    return client.query(SOURCE, job_config=config, job_id=job_id, retry=None, job_retry=None)


@pytest.fixture
def source(tables_bigquery):
    tables_bigquery.dry_runs["example_source"] = FakeQuery(columns=COLUMNS, rows=ROWS)
    return tables_bigquery


@pytest.mark.criterio("08-C17")
def test_fake_creates_and_updates_only_tables_of_the_custom_dataset(source):
    source.create_table(new_table(), retry=None)
    created = source.datasets[CUSTOM_DATASET]["example_t"]
    assert created.type == "TABLE"
    etag = created.etag

    table = source.get_table(TableReference(DATASET, "example_t"))
    table.description = "Example"
    source.update_table(table, ["description", "labels"], retry=None)
    assert (created.description, created.etag != etag) == ("Example", True)

    view = Table(TableReference(DATASET, "example_v"))
    view.view_query = "SELECT 1"
    other = Table(TableReference(DatasetReference(PROJECT, READ_DATASET), "example_t"))
    for call in (
        lambda: source.create_table(view, retry=None),
        lambda: source.create_table(other, retry=None),
        lambda: source.update_table(table, ["schema"], retry=None),
        lambda: source.delete_table(table),
    ):
        with pytest.raises(Forbidden):
            call()
    source.add(CUSTOM_DATASET, "example_view", FakeObject("VIEW", view_query="SELECT 1"))
    with pytest.raises(Forbidden):
        source.update_table(
            source.get_table(TableReference(DATASET, "example_view")), ["labels"], retry=None
        )


@pytest.mark.criterio("08-C17")
def test_fake_copy_replaces_the_table_or_one_partition(source):
    source.create_table(new_table(), retry=None)
    run(source, copy(TableReference(DATASET, "example_t"))).result()
    run(source, copy(TableReference(DATASET, "example_t")), "example-job-2").result()
    table = source.datasets[CUSTOM_DATASET]["example_t"]
    assert (table.rows, table.columns) == (ROWS, COLUMNS)

    day = TimePartitioning(field="snapshot_date")
    history = new_table("example_h", partition=day)
    history.schema = [SchemaField("snapshot_date", "DATE"), SchemaField("example_id", "INTEGER")]
    source.create_table(history, retry=None)
    for job, part in (("a", "20261217"), ("b", "20261218"), ("c", "20261218")):
        destination = TableReference(DATASET, f"example_h${part}")
        run(source, copy(destination, addition=True), job).result()
    found = source.datasets[CUSTOM_DATASET]["example_h"]
    assert found.partitions == {"20261217": ROWS, "20261218": ROWS}
    assert [c["name"] for c in found.columns] == ["snapshot_date", "example_id", "example_name"]


@pytest.mark.criterio("08-C17")
def test_fake_copy_refuses_what_the_tool_must_not_do(source):
    source.create_table(new_table(), retry=None)
    here = TableReference(DATASET, "example_t")
    for config in (
        copy(here, truncate=False),
        copy(here, never=False),
        copy(here, limit=None),
        copy(TableReference(DatasetReference(PROJECT, READ_DATASET), "example_t")),
    ):
        with pytest.raises(Forbidden):
            run(source, config)


@pytest.mark.criterio("08-C17")
def test_fake_copy_fails_on_a_missing_table_on_the_limit_and_on_the_schema(source):
    missing = run(source, copy(TableReference(DATASET, "example_missing")))
    with pytest.raises(api_exceptions.NotFound):
        missing.result()
    assert missing.error_result["reason"] == "notFound"

    source.create_table(new_table(), retry=None)
    costly = run(source, copy(TableReference(DATASET, "example_t"), limit=10), "j2")
    with pytest.raises(api_exceptions.BadRequest):
        costly.result()
    assert costly.error_result["reason"] == "bytesBilledLimitExceeded"

    history = new_table("example_h", partition=TimePartitioning(field="snapshot_date"))
    history.schema = [SchemaField("snapshot_date", "DATE"), SchemaField("example_gone", "STRING")]
    source.create_table(history, retry=None)
    narrower = run(source, copy(TableReference(DATASET, "example_h$20261218"), addition=True), "j3")
    with pytest.raises(api_exceptions.BadRequest):
        narrower.result()
    assert source.datasets[CUSTOM_DATASET]["example_h"].partitions == {}


@pytest.mark.criterio("08-C17")
def test_fake_job_errors_are_programmable_and_read_back(source):
    source.create_table(new_table(), retry=None)
    here = TableReference(DATASET, "example_t")
    source.job_plans["example_t"] = JobPlan(submit_error=ConnectionError("x"), applied=True)
    with pytest.raises(ConnectionError):
        run(source, copy(here), "lost")
    assert source.datasets[CUSTOM_DATASET]["example_t"].rows == ROWS
    assert source.get_job("lost").state == "DONE"

    source.job_plans["example_t"] = JobPlan(wait_error=TimeoutError("x"))
    job = run(source, copy(here), "slow")
    with pytest.raises(TimeoutError):
        job.result()
    assert source.get_job("slow").state == "RUNNING"
    with pytest.raises(api_exceptions.NotFound):
        source.get_job("unknown")

    source.job_plans["example_t"] = JobPlan(read_error=ConnectionError("x"))
    with pytest.raises(ConnectionError):
        source.get_job("slow")


@pytest.mark.criterio("08-C17")
def test_fake_records_the_retries_of_the_copy(source):
    source.create_table(new_table(), retry=None)
    job = run(source, copy(TableReference(DATASET, "example_t")))
    job.result(retry=None, job_retry=None)

    sent, waited = [c for c in source.calls if c.method in {"query", "result"}]
    assert (sent.job_id, sent.retry, sent.job_retry) == ("example-job", None, None)
    assert (waited.retry, waited.job_retry) == (None, None)
