# SPDX-License-Identifier: Apache-2.0
"""Sola lettura, rete chiusa e valori finti delle letture tipizzate (10-C15, RNF-004, RNF-009)."""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

import google_fakes as gf
import pytest
import tasks_helpers as th
from typer.testing import CliRunner

from pynteracta_dtm import _session_store, tasks
from pynteracta_dtm.cli import app
from pynteracta_dtm.cli._common import EXIT_BIGQUERY

runner = CliRunner()
ROOT = Path(__file__).resolve().parents[2]


def _cli(config, *args):
    return runner.invoke(app, ["--config-file", str(config), *args])


SCENARIOS = {
    "list": ["tasks", "list"],
    "list-names-filters": [
        "tasks",
        "list",
        "--names",
        "--state",
        "done",
        "--community",
        "7",
        "--due-from",
        "2030-01-01",
        "--include-deleted",
    ],
    "list-json": ["--output", "json", "tasks", "list"],
    "get": ["tasks", "get", "1"],
    "get-names": ["tasks", "get", "1", "--names"],
}


@pytest.mark.criterio("10-C15")
@pytest.mark.parametrize("args", SCENARIOS.values(), ids=SCENARIOS.keys())
def test_commands_only_read_with_a_cap_and_no_destination(tasks_bigquery, catalog_config, args):
    tasks_bigquery.query_result = th.result([th.task_row(1)], (*th.BASE_FIELDS, *th.NAME_FIELDS))

    result = _cli(catalog_config, *args)

    assert result.exit_code == 0, result.stderr
    _assert_only_capped_reads(tasks_bigquery)


@pytest.mark.criterio("10-C15")
@pytest.mark.parametrize("fmt", ["csv", "json", "yaml", "parquet"])
def test_export_only_reads_with_a_cap(tasks_bigquery, catalog_config, tmp_path, fmt):
    tasks_bigquery.query_result = th.result([th.task_row(1)])

    result = _cli(catalog_config, "tasks", "list", "--export", str(tmp_path / f"t.{fmt}"))

    assert result.exit_code == 0, result.stderr
    _assert_only_capped_reads(tasks_bigquery)


@pytest.mark.criterio("10-C15")
def test_library_functions_only_read_with_a_cap(tasks_bigquery, catalog_profile, tmp_path):
    tasks_bigquery.query_result = th.result([th.task_row(1)])
    resolved = catalog_profile()

    tasks.list_tasks(resolved)
    list(tasks.iter_tasks(resolved))
    tasks.get_task(resolved, 1)
    tasks.export_tasks(resolved, tmp_path / "t.csv")

    _assert_only_capped_reads(tasks_bigquery)
    assert tasks_bigquery.methods().count("close") == 4  # noqa: PLR2004


def _assert_only_capped_reads(client):
    assert client.forbidden == []
    assert set(client.methods()) <= {"get_table", "dry_run", "query", "result", "close"}
    dry_runs = [c.config for c in client.calls if c.method == "dry_run"]
    jobs = [c.config for c in client.calls if c.method == "query"]
    assert dry_runs
    assert jobs
    # La prova a secco non fattura nulla: la sua stima si confronta con il tetto (spec 05).
    for config in dry_runs:
        assert config.dry_run is True
        assert config.destination is None
    for config in jobs:
        assert config.destination is None
        assert config.maximum_bytes_billed is not None


@pytest.mark.criterio("10-C15")
@pytest.mark.parametrize("args", [["tasks", "list"], ["tasks", "get", "1"]], ids=" ".join)
def test_a_command_without_the_fake_is_stopped_by_the_network_guard(
    catalog_config, catalog_profile, memory_keychain, google, args
):
    _session_store.open_store(catalog_profile()).save(
        _session_store.StoredSession(refresh_token=gf.REFRESH_TOKEN, email=gf.EMAIL, login_at="t"),
        gf.CLIENT_ID,
        gf.CLIENT_SECRET,
    )

    result = _cli(catalog_config, *args)

    assert result.exit_code == EXIT_BIGQUERY, result.stderr
    assert "NetworkAccessBlocked" in result.stderr


# --- Nomi reali della piattaforma, valori finti ----------------------------------------------


@pytest.mark.criterio("10-C15")
def test_helpers_use_the_real_view_names():
    assert (th.FACT, th.STATES, th.USERS, th.GROUPS) == (
        tasks.FACT,
        tasks.STATES,
        tasks.USERS,
        tasks.GROUPS,
    )


@pytest.mark.criterio("10-C15")
def test_helper_rows_have_recognizable_fake_values():
    row = th.task_row(1)

    texts = [value for value in row.values() if isinstance(value, str)]
    assert texts
    for text in texts:
        assert "example" in text.casefold(), text
    assert all(d.year >= 2030 for d in (th.DUE, th.DONE, th.MODIFIED))  # noqa: PLR2004


TASK_FILES = [
    *sorted((ROOT / "tests" / "unit").glob("test_tasks_*.py")),
    ROOT / "tests" / "unit" / "tasks_helpers.py",
    *sorted((ROOT / "tests" / "integration").glob("test_tasks_*.py")),
    *[
        path
        for path in (ROOT / "docs" / "usage" / "tasks.md", ROOT / "docs" / "api" / "tasks.md")
        if path.exists()
    ],
    # le traduzioni italiane delle pagine (spec 11)
    *sorted((ROOT / "docs").rglob("tasks.it.md")),
]
UPPER_NAME = re.compile(r"\b[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)+\b")
EMAIL = re.compile(r"[A-Za-z0-9._-]+@([A-Za-z0-9.-]+)")
PROJECT = re.compile(r"`([a-z][a-z0-9-]{4,28}[a-z0-9])`\.")
# Viste e colonne della piattaforma, uguali per ogni cliente (ADR 0002).
PLATFORM = {c.view for c in tasks._COLUMNS} | {c.column for c in tasks._COLUMNS} | {"TITOLO_POST"}
# Costanti dei test e del codice.
CONSTANTS = {
    "BASE_FIELDS",
    "TASK_FIELDS",
    "NAME_FIELDS",
    "FIELD_TYPES",
    "MANY_TASKS",
    "PROFILE_ROWS",
    "READ_DATASET",
    "READ_RETRY",
    "LIMIT_REASON",
    "COMMUNITY_JOIN",
    "USERS_JOIN",
    "GROUPS_JOIN",
    "NOT_DELETED",
    "FILTER_ID",
    "CLIENT_ID",
    "CLIENT_SECRET",
    "REFRESH_TOKEN",
    "ACCESS_TOKEN",
    "TOKEN_URL",
    "EXIT_AUTH",
    "EXIT_BIGQUERY",
    "EXIT_CONFIG",
    "EXIT_COST",
    "EXIT_INVALID_VIEWS",
    "EXIT_USAGE",
    "TASK_FILES",
    "LIVE_ENV",
    "NO_TESTS_COLLECTED",
    "UPPER_NAME",
    "DTM_IT_PROFILE",
    "DTM_IT_PROJECT",
    "DTM_IT_READ_DATASET",
    "DTM_IT_CLIENT_ID",
}


@pytest.mark.criterio("10-C15")
def test_task_files_are_found():
    assert len(TASK_FILES) >= 6  # noqa: PLR2004


@pytest.mark.criterio("10-C15")
@pytest.mark.parametrize("path", TASK_FILES, ids=lambda p: str(p.relative_to(ROOT)))
def test_task_files_use_only_platform_or_fake_names(path):
    text = path.read_text(encoding="utf-8")

    upper = {
        m
        for m in UPPER_NAME.findall(text)
        if "EXAMPLE" not in m and "SECRET" not in m and m not in PLATFORM | CONSTANTS
    }
    domains = {m for m in EMAIL.findall(text) if m not in {"example.com", "example.invalid"}}
    projects = {m for m in PROJECT.findall(text) if m != "example-project"}

    assert upper == set(), "upper-case names that are neither platform, fake nor declared"
    assert domains == set(), "email domains other than example.com"
    assert projects == set(), "project ids other than example-project"


WRITING = (
    "create_table",
    "update_table",
    "delete_table",
    "insert_rows",
    "load_table",
    "copy_table",
    "destination=",
    "write_disposition",
)


@pytest.mark.criterio("10-C15")
@pytest.mark.parametrize("module", ["tasks.py", "_typed_views.py", "cli/tasks.py"])
def test_the_task_modules_name_no_write(module):
    text = (ROOT / "src" / "pynteracta_dtm" / module).read_text(encoding="utf-8")

    assert [name for name in WRITING if name in text] == []


# --- Test dal vivo (T13) ----------------------------------------------------------------------

LIVE = ROOT / "tests" / "integration" / "test_tasks_live.py"
LIVE_ENV = {
    "DTM_IT_PROFILE": "example",
    "DTM_IT_PROJECT": "example-project",
    "DTM_IT_READ_DATASET": "example_read",
    "DTM_IT_CLIENT_ID": "000000000000-example.apps.googleusercontent.com",
}


def run_live(marker, **values):
    """Lancia il solo file dal vivo in un altro processo, con le sole variabili indicate."""
    inherited = {k: v for k, v in os.environ.items() if not k.startswith("DTM_IT_")}
    command = [sys.executable, "-m", "pytest", "-m", marker, str(LIVE)]
    return subprocess.run(
        [*command, "-rs", "--no-cov", "-p", "no:cacheprovider"],
        cwd=ROOT,
        env={**inherited, **values},
        capture_output=True,
        text=True,
        check=False,
    )


@pytest.mark.criterio("10-C15")
def test_live_test_is_not_in_the_normal_run():
    result = run_live("not integration", **LIVE_ENV)

    assert result.returncode == pytest.ExitCode.NO_TESTS_COLLECTED, result.stdout


@pytest.mark.criterio("10-C15")
def test_live_test_is_skipped_without_its_variables():
    result = run_live("integration")

    assert result.returncode == 0, result.stdout
    assert "DTM_IT_PROFILE" in result.stdout
    assert "skipped" in result.stdout
    assert not re.search(r"\d+ (?:passed|failed|error)", result.stdout)
