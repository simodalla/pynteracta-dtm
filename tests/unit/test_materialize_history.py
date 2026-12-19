# SPDX-License-Identifier: Apache-2.0
"""Scrittura delle tabelle nel modo ``history`` e conservazione delle partizioni (spec 08)."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from bigquery_fakes import CUSTOM_DATASET, column
from tables_helpers import (
    COLUMNS,
    HISTORY,
    ROWS,
    SOURCE,
    SOURCE_SQL,
    managed_table,
    program_source,
    publish_source,
)

from pynteracta_dtm import materialize

DAY_MS = 24 * 60 * 60 * 1000
RETENTION = 30
LONGER = 60


@pytest.fixture
def repo(content_repo, tables_bigquery, clock):
    content_repo.write(SOURCE, SOURCE_SQL)
    publish_source(tables_bigquery)
    program_source(tables_bigquery)
    return content_repo


def run(repo, *names):
    profile = repo.profile()
    return materialize.materialize_tables(profile, materialize.plan_tables(profile, names))


def table(client, name="example_h"):
    return client.datasets[CUSTOM_DATASET][name]


def queries(client):
    return [call for call in client.calls if call.method == "query"]


def writes(client, method):
    return [write for write in client.writes if write.method == method]


@pytest.mark.criterio("08-C03")
def test_the_first_run_creates_a_partitioned_table(repo, tables_bigquery):
    repo.write_table("example_h", HISTORY)

    (done,) = run(repo).tables

    (create,) = writes(tables_bigquery, "create_table")
    partitioning = create.resource["timePartitioning"]
    assert (partitioning["type"], partitioning["field"]) == ("DAY", "snapshot_date")
    assert "expirationMs" not in partitioning
    fields = create.resource["schema"]["fields"]
    assert (fields[0]["name"], fields[0]["type"]) == ("snapshot_date", "DATE")
    (job,) = queries(tables_bigquery)
    assert job.config.destination.table_id == "example_h$20261218"
    assert job.config.schema_update_options == ["ALLOW_FIELD_ADDITION"]
    assert "DATE '2026-12-18' AS `snapshot_date`, *" in job.target
    assert (done.outcome, done.day.isoformat(), done.rows) == ("created", "2026-12-18", len(ROWS))
    assert table(tables_bigquery).partitions == {"20261218": ROWS}


@pytest.mark.criterio("08-C03")
def test_the_declared_date_column_and_zone(repo, tables_bigquery, clock):
    clock.now = datetime(2026, 12, 18, 23, 30, tzinfo=UTC)
    repo.write_table(
        "example_h", HISTORY + 'date_column = "example_day"\ntimezone = "Europe/Rome"\n'
    )

    run(repo)

    (create,) = writes(tables_bigquery, "create_table")
    assert create.resource["timePartitioning"]["field"] == "example_day"
    (job,) = queries(tables_bigquery)
    assert job.config.destination.table_id == "example_h$20261219"
    assert "AS `example_day`" in job.target


@pytest.mark.criterio("08-C04")
def test_a_new_run_replaces_only_the_partition_of_the_day(repo, tables_bigquery, clock):
    repo.write_table("example_h", HISTORY)
    before = [{"example_id": 7, "example_name": "z"}]
    managed_table(tables_bigquery, "example_h", HISTORY).partitions = {
        "20261217": before,
        "20261218": before,
    }

    run(repo)
    run(repo)

    assert table(tables_bigquery).partitions == {"20261217": before, "20261218": ROWS}
    clock.now = datetime(2026, 12, 19, 10, tzinfo=UTC)
    run(repo)
    assert set(table(tables_bigquery).partitions) == {"20261217", "20261218", "20261219"}
    assert writes(tables_bigquery, "create_table") == []


@pytest.mark.criterio("08-C04")
def test_there_is_no_option_for_another_day():
    with pytest.raises(TypeError):
        materialize.materialize_tables(None, None, day="2026-01-01")  # type: ignore[call-arg]


@pytest.mark.criterio("08-C05")
def test_an_added_column_is_added_to_the_table(repo, tables_bigquery):
    managed_table(tables_bigquery, "example_h", HISTORY)
    program_source(tables_bigquery, columns=[*COLUMNS, column("example_more")])
    repo.write_table("example_h", HISTORY)

    (done,) = run(repo).tables

    assert done.outcome == "updated"
    names = [c["name"] for c in table(tables_bigquery).columns]
    assert names == ["snapshot_date", "example_id", "example_name", "example_more"]


@pytest.mark.criterio("08-C05")
def test_a_removed_column_is_refused_without_writing(repo, tables_bigquery):
    managed_table(tables_bigquery, "example_h", HISTORY)
    program_source(tables_bigquery, columns=[column("example_id", "INTEGER")])
    repo.write_table("example_h", HISTORY)

    profile = repo.profile()
    plan = materialize.plan_tables(profile)

    assert not plan.executable
    with pytest.raises(materialize.MaterializePlanError):
        materialize.materialize_tables(profile, plan)
    assert tables_bigquery.writes == []
    assert queries(tables_bigquery) == []


@pytest.mark.criterio("08-C06")
def test_the_retention_is_set_changed_and_removed(repo, tables_bigquery):
    repo.write_table("example_h", HISTORY + f"retention_days = {RETENTION}\n")

    run(repo)

    (create,) = writes(tables_bigquery, "create_table")
    assert create.resource["timePartitioning"]["expirationMs"] == str(RETENTION * DAY_MS)

    repo.write_table("example_h", HISTORY + f"retention_days = {LONGER}\n")
    plan = materialize.plan_tables(repo.profile())
    assert plan.tables[0].changes == ("retention_days",)
    materialize.materialize_tables(repo.profile(), plan)
    (update,) = writes(tables_bigquery, "update_table")
    assert "time_partitioning" in update.fields
    assert table(tables_bigquery).time_partitioning["expirationMs"] == str(LONGER * DAY_MS)

    repo.write_table("example_h", HISTORY)
    run(repo)
    removed = writes(tables_bigquery, "update_table")[-1].resource["timePartitioning"]
    assert "expirationMs" in removed
    assert removed["expirationMs"] is None
    assert table(tables_bigquery).time_partitioning.get("expirationMs") is None
    assert table(tables_bigquery).time_partitioning["field"] == "snapshot_date"
    assert not [c for c in tables_bigquery.calls if "delete" in c.method]


@pytest.mark.criterio("08-C06")
def test_the_default_partition_expiration_of_the_dataset_is_kept(repo, tables_bigquery):
    tables_bigquery.partition_defaults[CUSTOM_DATASET] = RETENTION * DAY_MS
    repo.write_table("example_h", HISTORY)

    run(repo)

    assert table(tables_bigquery).time_partitioning["expirationMs"] == str(RETENTION * DAY_MS)
    plan = materialize.plan_tables(repo.profile())
    assert plan.tables[0].changes == ()
    materialize.materialize_tables(repo.profile(), plan)
    assert writes(tables_bigquery, "update_table") == []

    repo.write_table("example_h", HISTORY + f"retention_days = {LONGER}\n")
    run(repo)
    assert table(tables_bigquery).time_partitioning["expirationMs"] == str(LONGER * DAY_MS)

    repo.write_table("example_h", HISTORY)
    plan = materialize.plan_tables(repo.profile())
    assert plan.tables[0].changes == ("retention_days",)
    materialize.materialize_tables(repo.profile(), plan)
    removed = writes(tables_bigquery, "update_table")[-1].resource["timePartitioning"]
    assert removed["expirationMs"] == str(RETENTION * DAY_MS)
    assert [c.method for c in tables_bigquery.calls].count("get_dataset") >= 1
