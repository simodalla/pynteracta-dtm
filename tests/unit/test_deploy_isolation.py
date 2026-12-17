# SPDX-License-Identifier: Apache-2.0
"""Scritture ammesse di ``views deploy``, rete e valori finti (spec 07).

I primi test fissano il client BigQuery finto che scrive viste: accetta solo ciò che lo strumento
può fare.
"""

from __future__ import annotations

import pytest
from bigquery_fakes import CUSTOM_DATASET, PROJECT, READ_DATASET, FakeObject, FakeQuery, column
from bigquery_fakes import ForbiddenCall as Forbidden
from google.api_core import exceptions as api_exceptions
from google.cloud.bigquery import DatasetReference, QueryJobConfig, Table, TableReference

DATASET = DatasetReference(PROJECT, CUSTOM_DATASET)
DRY = QueryJobConfig(dry_run=True)
SQL = "SELECT 1 AS example_n"


def table(name, dataset=CUSTOM_DATASET, sql=SQL):
    found = Table(TableReference(DatasetReference(PROJECT, dataset), name))
    if sql is not None:
        found.view_query = sql
    return found


def read(client, name):
    return client.get_table(TableReference(DATASET, name))


# --- Client finto ----------------------------------------------------------------------------


@pytest.mark.criterio("07-C18")
def test_fake_creates_a_view_and_never_replaces_one(deploy_bigquery):
    new = table("example_a")
    new.description = "Example"
    new.labels = {"example": "x"}

    deploy_bigquery.create_table(new, retry=None, timeout=1)

    found = read(deploy_bigquery, "example_a")
    assert (found.view_query, found.description, found.labels) == (SQL, "Example", {"example": "x"})
    assert found.etag
    with pytest.raises(api_exceptions.Conflict):
        deploy_bigquery.create_table(new, retry=None, timeout=1)
    # Anche la scrittura rifiutata è registrata.
    sent = [("create_table", "example_a")] * 2
    assert [(w.method, w.name) for w in deploy_bigquery.writes] == sent
    assert deploy_bigquery.writes[0].retry is None


@pytest.mark.criterio("07-C18")
def test_fake_updates_only_the_named_fields_of_the_version_read(deploy_bigquery):
    labels = {"example": "x"}
    deploy_bigquery.add(
        CUSTOM_DATASET, "example_a", FakeObject(view_query=SQL, description="Old", labels=labels)
    )
    stale = read(deploy_bigquery, "example_a")
    stale.view_query, stale.description = "SELECT 2", "Ignored"
    stale.labels = {**stale.labels, "other": "y"}

    deploy_bigquery.update_table(stale, ["view_query", "labels"], retry=None, timeout=1)

    found = read(deploy_bigquery, "example_a")
    assert (found.view_query, found.description) == ("SELECT 2", "Old")
    assert found.labels == {"example": "x", "other": "y"}
    assert found.etag != stale.etag
    with pytest.raises(api_exceptions.PreconditionFailed):
        deploy_bigquery.update_table(stale, ["view_query"], retry=None, timeout=1)
    with pytest.raises(api_exceptions.NotFound):
        deploy_bigquery.update_table(table("missing"), ["view_query"], retry=None, timeout=1)


@pytest.mark.criterio("07-C18")
@pytest.mark.parametrize(
    "target",
    [table("example_a", READ_DATASET), table("example_a", sql=None)],
    ids=["read-dataset", "table"],
)
def test_fake_forbids_other_writes(deploy_bigquery, target):
    deploy_bigquery.add(CUSTOM_DATASET, "example_t", FakeObject(type="TABLE"))

    with pytest.raises(Forbidden):
        deploy_bigquery.create_table(target, retry=None)
    with pytest.raises(Forbidden):
        deploy_bigquery.create_table(table("example_b"), exists_ok=True, retry=None)
    with pytest.raises(Forbidden):
        deploy_bigquery.update_table(table("example_t"), ["view_query"], retry=None)
    with pytest.raises(Forbidden):
        deploy_bigquery.update_table(table("example_a"), ["expires"], retry=None)
    with pytest.raises(Forbidden):
        deploy_bigquery.query(SQL)
    for method in ("delete_table", "insert_rows", "copy_table", "update_dataset"):
        with pytest.raises(Forbidden):
            getattr(deploy_bigquery, method)("example")
    assert deploy_bigquery.writes == []


@pytest.mark.criterio("07-C18")
@pytest.mark.parametrize("applied", [True, False])
def test_fake_write_errors_say_if_the_write_happened(deploy_bigquery, applied):
    deploy_bigquery.write_errors["example_a"] = (ConnectionError("down"), applied)

    with pytest.raises(ConnectionError):
        deploy_bigquery.create_table(table("example_a"), retry=None)

    assert ("example_a" in deploy_bigquery.datasets[CUSTOM_DATASET]) == applied
    assert len(deploy_bigquery.writes) == 1


@pytest.mark.criterio("07-C07")
def test_fake_dry_runs_can_change_after_a_write(deploy_bigquery):
    deploy_bigquery.dry_runs["example_b"] = FakeQuery(dry_run_error=api_exceptions.BadRequest("x"))
    after = FakeQuery(columns=[column("example_n", "INTEGER")])
    deploy_bigquery.dry_runs_after["example_b"] = {"example_b": after}

    with pytest.raises(api_exceptions.BadRequest):
        deploy_bigquery.query("SELECT 1 FROM example_b", job_config=DRY)
    deploy_bigquery.create_table(table("example_b"), retry=None)
    job = deploy_bigquery.query("SELECT 1 FROM example_b", job_config=DRY)

    assert [field.name for field in job.schema] == ["example_n"]
