# SPDX-License-Identifier: Apache-2.0
"""Scritture ammesse di ``tables materialize``, rete e valori finti (spec 08).

I primi test fissano il client BigQuery finto che scrive tabelle: accetta solo ciò che lo
strumento può fare.
"""

from __future__ import annotations

import importlib.util
import os
import re
import subprocess
import sys
from pathlib import Path

import google_fakes as gf
import pytest
from bigquery_fakes import (
    CUSTOM_DATASET,
    CUSTOM_LOCATION,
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
from tables_helpers import (
    HISTORY,
    REPLACE,
    SOURCE_SQL,
    managed_table,
    program_source,
    publish_source,
)
from tables_helpers import SOURCE as SOURCE_NAME

from pynteracta_dtm import _session_store
from pynteracta_dtm.cli._common import EXIT_BIGQUERY

ROOT = Path(__file__).resolve().parents[2]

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
    assert source.get_job("lost", location=CUSTOM_LOCATION).state == "DONE"
    with pytest.raises(api_exceptions.NotFound):
        source.get_job("lost")

    source.job_plans["example_t"] = JobPlan(wait_error=TimeoutError("x"))
    job = run(source, copy(here), "slow")
    with pytest.raises(TimeoutError):
        job.result()
    assert source.get_job("slow", location=CUSTOM_LOCATION).state == "RUNNING"
    with pytest.raises(api_exceptions.NotFound):
        source.get_job("unknown", location=CUSTOM_LOCATION)

    source.job_plans["example_t"] = JobPlan(read_error=ConnectionError("x"))
    with pytest.raises(ConnectionError):
        source.get_job("slow", location=CUSTOM_LOCATION)


@pytest.mark.criterio("08-C17")
def test_fake_records_the_retries_of_the_copy(source):
    source.create_table(new_table(), retry=None)
    job = run(source, copy(TableReference(DATASET, "example_t")))
    job.result(retry=None, job_retry=None)

    sent, waited = [c for c in source.calls if c.method in {"query", "result"}]
    assert (sent.job_id, sent.retry, sent.job_retry) == ("example-job", None, None)
    assert (waited.retry, waited.job_retry) == (None, None)


# --- Scritture del comando -------------------------------------------------------------------


COPY = "SELECT * FROM `example-project`.`example_custom`.`example_source`"
DAY_COPY = (
    "SELECT DATE '2026-12-18' AS `snapshot_date`, * "
    "FROM `example-project`.`example_custom`.`example_source`"
)
DECLARED = {"example_new", "example_replace", "example_history"}
SCENARIOS = {
    "ok": None,
    "failed": JobPlan(failure=api_exceptions.BadRequest("x", errors=[{"reason": "invalid"}])),
    "uncertain": JobPlan(wait_error=ConnectionError("down"), applied=True),
    "interrupted": JobPlan(wait_error=KeyboardInterrupt()),
}


@pytest.fixture
def scene(content_repo, tables_bigquery, clock):
    """Tabelle dichiarate da creare e da aggiornare, più oggetti che nessuno deve toccare."""
    content_repo.write(SOURCE_NAME, SOURCE_SQL)
    publish_source(tables_bigquery)
    program_source(tables_bigquery)
    content_repo.write_table("example_new", REPLACE)
    content_repo.write_table("example_replace", REPLACE + 'description = "Example"\n')
    content_repo.write_table("example_history", HISTORY + "retention_days = 7\n")
    managed_table(tables_bigquery, "example_replace", REPLACE)
    managed_table(tables_bigquery, "example_history", HISTORY)
    # Una tabella dello strumento la cui dichiarazione è stata tolta: resta e non si tocca.
    managed_table(tables_bigquery, "example_undeclared", REPLACE, rows=[{"example_id": 9}])
    tables_bigquery.add(CUSTOM_DATASET, "example_other", FakeObject("TABLE"))
    tables_bigquery.add(READ_DATASET, "example_read_t", FakeObject("TABLE"))
    return content_repo


def assert_only_allowed_writes(client, before):
    assert client.forbidden == []
    assert {w.name for w in client.writes} <= DECLARED
    assert {w.method for w in client.writes} <= {"create_table", "update_table"}
    for write in client.writes:
        assert write.retry is None
        allowed = {"tableReference", "schema", "timePartitioning", "description", "labels"}
        assert set(write.resource) <= allowed | {"etag", "type", "numRows"}
        assert "view" not in write.resource
    assert set(client.methods()) <= {
        "list_tables",
        "get_table",
        "get_dataset",
        "dry_run",
        "create_table",
        "update_table",
        "query",
        "result",
        "get_job",
        "close",
    }
    for call in (c for c in client.calls if c.method == "query"):
        destination = call.config.destination
        assert destination.dataset_id == CUSTOM_DATASET
        assert destination.table_id.split("$")[0] in DECLARED
        assert call.config.maximum_bytes_billed is not None
        assert call.target in {COPY, DAY_COPY}
        assert (call.retry, call.job_retry) == (None, None)
    for call in (c for c in client.calls if c.method == "dry_run"):
        assert call.config.maximum_bytes_billed is not None
    assert client.datasets[CUSTOM_DATASET]["example_undeclared"].rows == [{"example_id": 9}]
    assert client.datasets[READ_DATASET] == before


@pytest.mark.criterio("08-C17")
@pytest.mark.parametrize("plan", SCENARIOS.values(), ids=SCENARIOS)
@pytest.mark.parametrize("output", ["table", "json"])
def test_only_declared_tables_are_written(scene, tables_bigquery, plan, output):
    if plan is not None:
        tables_bigquery.job_plans["example_new"] = plan
    before = dict(tables_bigquery.datasets[READ_DATASET])

    result = scene.run("tables", "materialize", "--yes", output=output)

    assert result.exit_code in {0, 1, 5, 10}, result.stderr
    assert_only_allowed_writes(tables_bigquery, before)
    if plan is None:
        assert {w.name for w in tables_bigquery.writes} == DECLARED


@pytest.mark.criterio("08-C17")
def test_a_refused_plan_writes_nothing(scene, tables_bigquery):
    scene.write_table("example_other", REPLACE)

    result = scene.run("tables", "materialize", "--yes")

    assert result.exit_code == 9  # noqa: PLR2004
    assert tables_bigquery.writes == []
    assert not [c for c in tables_bigquery.calls if c.method == "query"]


@pytest.mark.criterio("08-C17")
@pytest.mark.parametrize("command", [["check"], ["materialize", "--dry-run"]], ids=" ".join)
def test_check_and_dry_run_write_nothing(scene, tables_bigquery, command):
    result = scene.run("tables", *command)

    assert result.exit_code == 0, result.stderr
    assert (tables_bigquery.writes, tables_bigquery.forbidden) == ([], [])
    assert set(tables_bigquery.methods()) <= {
        "list_tables",
        "get_table",
        "get_dataset",
        "dry_run",
        "close",
    }


# --- Rete e valori finti ---------------------------------------------------------------------


@pytest.mark.criterio("08-C24")
@pytest.mark.usefixtures("memory_keychain", "google")
def test_the_command_without_the_fake_is_stopped_by_the_network_guard(content_repo):
    content_repo.write(SOURCE_NAME, SOURCE_SQL)
    content_repo.write_table("example_t", REPLACE)
    _session_store.open_store(content_repo.profile()).save(
        _session_store.StoredSession(refresh_token=gf.REFRESH_TOKEN, email=gf.EMAIL, login_at="t"),
        gf.CLIENT_ID,
        gf.CLIENT_SECRET,
    )

    result = content_repo.run("tables", "materialize", "--yes")

    assert result.exit_code == EXIT_BIGQUERY, result.stderr
    assert "NetworkAccessBlocked" in result.stderr


QUOTED_PROJECT = re.compile(r"`([a-z][a-z0-9-]{4,28}[a-z0-9])`?\.`?\w")
DOMAIN = re.compile(r"[\w.+-]+@([\w-]+(?:\.[\w-]+)+)")
PLACE = re.compile(r"\b(?:FROM|JOIN)\s+`?(?:[\w-]+\.)?(\w+)\.\w+")
SPEC_FILES = [
    *sorted((ROOT / "tests" / "unit").glob("test_materialize_*.py")),
    *sorted((ROOT / "tests" / "unit").glob("test_tables_*.py")),
    ROOT / "tests" / "unit" / "tables_helpers.py",
    ROOT / "tests" / "integration" / "test_materialize_live.py",
    ROOT / "docs" / "usage" / "tables.md",
    # le traduzioni italiane delle pagine (spec 11)
    *sorted((ROOT / "docs").rglob("tables.it.md")),
    ROOT / "src" / "pynteracta_dtm" / "resources" / "guide.md",
]


@pytest.mark.criterio("08-C24")
@pytest.mark.parametrize("path", SPEC_FILES, ids=lambda p: str(p.relative_to(ROOT)))
def test_spec_files_use_only_fake_values(path):
    text = path.read_text(encoding="utf-8")

    placeholders = {"dataset", "project"}
    quoted = set(QUOTED_PROJECT.findall(text)) - placeholders
    assert quoted <= {"example-project", "other-project"}
    assert set(DOMAIN.findall(text)) <= {"example.com"}
    assert set(PLACE.findall(text)) <= {"example_read", "example_custom"}


# --- Test di integrazione che scrive ---------------------------------------------------------


LIVE = ROOT / "tests" / "integration" / "test_materialize_live.py"
LIVE_ENV = {
    "DTM_IT_PROFILE": "example",
    "DTM_IT_PROJECT": PROJECT,
    "DTM_IT_READ_DATASET": READ_DATASET,
    "DTM_IT_CUSTOM_DATASET": CUSTOM_DATASET,
    "DTM_IT_CLIENT_ID": "000000000000-example.apps.googleusercontent.com",
}


def run_live(marker, **values):
    """Lancia il solo file dal vivo in un altro processo, con le sole variabili indicate."""
    inherited = {k: v for k, v in os.environ.items() if not k.startswith("DTM_IT_")}
    command = [sys.executable, "-m", "pytest", "-m", marker, str(LIVE)]
    return subprocess.run(
        [*command, "-rs", "--no-cov", "-p", "no:cacheprovider"],
        cwd=ROOT,
        env={**inherited, **LIVE_ENV, **values},
        capture_output=True,
        text=True,
        check=False,
    )


@pytest.mark.criterio("08-C24")
@pytest.mark.parametrize("values", [{}, {"DTM_IT_ALLOW_WRITES": "0"}], ids=["missing", "not-1"])
def test_live_test_is_skipped_without_its_variable(values):
    result = run_live("integration", **values)

    assert result.returncode == 0, result.stdout
    assert "DTM_IT_ALLOW_WRITES=1" in result.stdout
    assert "skipped" in result.stdout
    assert not re.search(r"\d+ (?:passed|failed|error)", result.stdout)


@pytest.mark.criterio("08-C24")
def test_live_test_is_not_in_the_normal_run():
    result = run_live("not integration", DTM_IT_ALLOW_WRITES="1")

    assert result.returncode == pytest.ExitCode.NO_TESTS_COLLECTED, result.stdout


class Leftovers:
    """Il poco di un client che serve alla pulizia: alcuni oggetti ci sono, uno non si elimina."""

    project = PROJECT

    def __init__(self, names, stuck=()):
        self.names, self.stuck, self.deleted = set(names), stuck, []

    def delete_table(self, table, **_):
        self.deleted.append(table.table_id)
        if table.table_id in self.stuck:
            raise api_exceptions.Forbidden("no")
        self.names.discard(table.table_id)


@pytest.mark.criterio("08-C24")
def test_cleanup_of_the_live_test_deletes_only_its_objects():
    spec = importlib.util.spec_from_file_location("materialize_live", LIVE)
    assert spec is not None
    assert spec.loader is not None
    live = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(live)
    client = Leftovers({"example_other", "example_r", "example_h", "example_src"}, {"example_h"})

    left = live.clean(client, CUSTOM_DATASET, ["example_r", "example_h"])

    assert left == 1
    assert client.deleted == ["example_r", "example_h"]
    assert client.names == {"example_other", "example_h", "example_src"}
