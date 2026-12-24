# SPDX-License-Identifier: Apache-2.0
"""Rete chiusa e client BigQuery finto della lettura (spec 05)."""

from __future__ import annotations

import re
from pathlib import Path

import bigquery_fakes as bf
import google_fakes as gf
import pytest
from google.cloud.bigquery import DatasetReference, QueryJobConfig, TableReference
from typer.testing import CliRunner

from pynteracta_dtm import _session_store
from pynteracta_dtm.cli import app
from pynteracta_dtm.cli._common import EXIT_BIGQUERY

runner = CliRunner()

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


# --- Rete chiusa e nomi finti (T15) -----------------------------------------------------------


@pytest.mark.criterio("05-C18")
@pytest.mark.parametrize(
    "command", [["query", "SELECT 1"], ["preview", "EXAMPLE_TABLE"]], ids=["query", "preview"]
)
def test_a_command_without_the_fake_is_stopped_by_the_network_guard(
    catalog_config, catalog_profile, memory_keychain, google, command
):
    _session_store.open_store(catalog_profile()).save(
        _session_store.StoredSession(refresh_token=gf.REFRESH_TOKEN, email=gf.EMAIL, login_at="t"),
        gf.CLIENT_ID,
        gf.CLIENT_SECRET,
    )

    result = runner.invoke(app, ["--config-file", str(catalog_config), *command])

    assert result.exit_code == EXIT_BIGQUERY, result.stderr
    assert "NetworkAccessBlocked" in result.stderr


ROOT = Path(__file__).resolve().parents[2]
SPEC_FILES = [
    *sorted((ROOT / "tests" / "unit").glob("test_reading_*.py")),
    ROOT / "tests" / "unit" / "test_sql_check.py",
    ROOT / "tests" / "unit" / "test_export_formats.py",
    ROOT / "tests" / "unit" / "test_config_reading_fields.py",
    *sorted((ROOT / "tests" / "integration").glob("test_reading_*.py")),
    *[
        path
        for path in (
            ROOT / "docs" / "usage" / "reading.md",
            ROOT / "docs" / "api" / "reading.md",
            ROOT / "docs" / "api" / "export.md",
        )
        if path.exists()
    ],
    # le traduzioni italiane delle pagine (spec 11)
    *sorted((ROOT / "docs").rglob("reading.it.md")),
    *sorted((ROOT / "docs").rglob("export.it.md")),
]
UPPER_NAME = re.compile(r"\b[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)+\b")
EMAIL = re.compile(r"[A-Za-z0-9._-]+@([A-Za-z0-9.-]+)")
PROJECT = re.compile(r"`([a-z][a-z0-9-]{4,28}[a-z0-9])`\.")
# Nomi in maiuscolo ammessi oltre a quelli con ``EXAMPLE``: costanti dei test e del codice.
ALLOWED_UPPER = {
    "READ_DATASET",
    "CUSTOM_DATASET",
    "LIMIT_REASON",
    "USAGE_ERROR",
    "CONFIG_ERROR",
    "COST_ERROR",
    "GENERIC_ERROR",
    "BIGQUERY_ERROR",
    "SMALL_LIMIT",
    "DEFAULT_ROWS",
    "PROFILE_ROWS",
    "OPTION_ROWS",
    "SET_ROWS",
    "OVERRIDE_ROWS",
    "SQL_SECRET",
    "ROW_SECRET",
    "SPEC_FILES",
    "UPPER_NAME",
    "ALLOWED_UPPER",
    "EXIT_AUTH",
    "EXIT_BIGQUERY",
    "EXIT_CONFIG",
    "EXIT_COST",
    "AS_JSON",
    "AS_CSV",
    "ACCESS_TOKEN",
    "REFRESH_TOKEN",
    "CLIENT_SECRET",
    "CLIENT_ID",
    "TOKEN_URL",
    "PREVIEW_ROWS",
    "DTM_IT_PROFILE",
    "DTM_IT_PROJECT",
    "DTM_IT_READ_DATASET",
    "DTM_IT_CLIENT_ID",
    "DTM_IT_PREVIEW_TABLE",
    "DTM_IT_PREVIEW_VIEW",
    "PYNTERACTA_DTM_MAX_ROWS",
    "PYNTERACTA_DTM_HIDDEN_COLUMNS",
    "NO_COLOR",
    "READING_NAMES",
    "EXPORT_NAMES",
    "EXPORT_FORMATS",
    "TABLE_ENV",
    "VIEW_ENV",
    "GENERATE_ARRAY",
    "GROUP_READ",
    "UMASK_022",
    "FILE_ROWS",
    "LOWER_ROWS",
    "HIGHER_ROWS",
}


@pytest.mark.criterio("05-C18")
def test_spec_files_are_found():
    assert len(SPEC_FILES) >= 6  # noqa: PLR2004


@pytest.mark.criterio("05-C18")
@pytest.mark.parametrize("path", SPEC_FILES, ids=lambda p: str(p.relative_to(ROOT)))
def test_spec_files_use_only_fake_names(path):
    text = path.read_text(encoding="utf-8")

    upper = {m for m in UPPER_NAME.findall(text) if "EXAMPLE" not in m and m not in ALLOWED_UPPER}
    domains = {m for m in EMAIL.findall(text) if m not in {"example.com", "example.invalid"}}
    projects = {m for m in PROJECT.findall(text) if m != "example-project"}

    assert upper == set(), "upper-case names that are neither fake nor declared"
    assert domains == set(), "email domains other than example.com"
    assert projects == set(), "project ids other than example-project"
