# SPDX-License-Identifier: Apache-2.0
"""Client BigQuery finto per le viste: solo metadati e prove a secco (spec 06)."""

from __future__ import annotations

import re
from importlib import resources
from pathlib import Path

import google_fakes as gf
import pytest
from bigquery_fakes import CUSTOM_DATASET, PROJECT, FakeObject, FakeQuery, ForbiddenCall
from google.api_core.exceptions import BadRequest
from google.cloud.bigquery import DatasetReference, QueryJobConfig, TableReference

from pynteracta_dtm import _session_store
from pynteracta_dtm.cli._common import EXIT_BIGQUERY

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


# --- Rete e valori finti ---------------------------------------------------------------------


@pytest.mark.criterio("06-C17")
@pytest.mark.parametrize("command", [["pull"], ["check"], ["diff"]], ids=lambda c: c[0])
@pytest.mark.usefixtures("memory_keychain", "google")
def test_a_command_without_the_fake_is_stopped_by_the_network_guard(content_repo, command):
    _session_store.open_store(content_repo.profile()).save(
        _session_store.StoredSession(refresh_token=gf.REFRESH_TOKEN, email=gf.EMAIL, login_at="t"),
        gf.CLIENT_ID,
        gf.CLIENT_SECRET,
    )

    result = content_repo.run("views", *command)

    assert result.exit_code == EXIT_BIGQUERY, result.stderr
    assert "NetworkAccessBlocked" in result.stderr


# Progetti e oggetti qualificati, email e viste per community citati nei testi del pacchetto.
QUALIFIED = re.compile(r"(?:\bFROM\s+|\bin the custom dataset:\s+)`?([\w-]+(?:\.[\w-]+)+)`?")
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
COMMUNITY = re.compile(r"DATAMART_COMM\d+\w*")


@pytest.mark.criterio("06-C17")
def test_guide_and_templates_use_only_fake_values():
    folder = resources.files("pynteracta_dtm") / "resources"
    texts = {f.name: f.read_text(encoding="utf-8") for f in folder.iterdir() if f.is_file()}

    assert {"guide.md", "content_agents.md", "content_claude.md"} <= set(texts)
    names = [name for text in texts.values() for name in QUALIFIED.findall(text)]
    assert names
    for name in names:
        *place, _ = name.split(".")
        assert set(place) <= {"example-project", "example_read", "example_custom"}, name
    for text in texts.values():
        assert EMAIL.findall(text) == []
        assert set(COMMUNITY.findall(text)) <= {"DATAMART_COMM1234_POST_M"}


ROOT = Path(__file__).resolve().parents[2]
SPEC_FILES = [
    *sorted((ROOT / "tests").rglob("test_views_*.py")),
    *sorted((ROOT / "tests" / "unit").glob("test_content_*.py")),
    *(path for path in (ROOT / "docs" / "usage" / "views.md", ROOT / "docs" / "api" / "views.md")),
    # le traduzioni italiane delle pagine (spec 11)
    *sorted((ROOT / "docs").rglob("views.it.md")),
]
PROJECT = re.compile(r"`([a-z][a-z0-9-]{4,28}[a-z0-9])`?\.`?\w")
DOMAIN = re.compile(r"[\w.+-]+@([\w-]+(?:\.[\w-]+)+)")


@pytest.mark.criterio("06-C17")
@pytest.mark.parametrize(
    "path", [p for p in SPEC_FILES if p.exists()], ids=lambda p: str(p.relative_to(ROOT))
)
def test_spec_files_use_only_fake_projects_and_emails(path):
    text = path.read_text(encoding="utf-8")

    assert set(PROJECT.findall(text)) <= {"example-project", "other-project"}
    assert set(DOMAIN.findall(text)) <= {"example.com"}
    assert set(COMMUNITY.findall(text)) <= {"DATAMART_COMM1234_POST_M", "DATAMART_COMM"}
