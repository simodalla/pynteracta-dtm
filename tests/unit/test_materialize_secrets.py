# SPDX-License-Identifier: Apache-2.0
"""Righe, SQL, descrizioni, colonne e segreti fuori dai log delle tabelle (spec 08).

Ogni scenario gira dalla CLI con i log al livello ``debug``. I segnaposto possono stare nel piano e
nel resoconto, cioè sullo standard output, e mai nei log.
"""

from __future__ import annotations

import logging

import google_fakes as gf
import pytest
import requests
from bigquery_fakes import JobPlan, column
from google.api_core import exceptions as api_exceptions
from structlog.testing import capture_logs
from tables_helpers import HISTORY, REPLACE, SOURCE, managed_table, program_source, publish_source

from pynteracta_dtm import _session_store

PERSON = "person@example.com"
SQL_SECRET = "SQL-SECRET-0001"
TEXT_SECRET = "DESCRIPTION-SECRET-0001"
REASON_SECRET = "REASON-SECRET-0001"
VALUE_SECRET = "VALUE-SECRET-0001"
COLUMN_SECRET = "example_column_secret"
NEVER = (
    PERSON,
    SQL_SECRET,
    TEXT_SECRET,
    REASON_SECRET,
    VALUE_SECRET,
    COLUMN_SECRET,
    gf.ACCESS_TOKEN,
    gf.REFRESH_TOKEN,
    gf.CLIENT_SECRET,
    gf.EMAIL,
)
SQL = (
    f"SELECT 1 AS {COLUMN_SECRET} FROM `example-project`.`example_read`.`example_x` "
    f"WHERE example_mail = '{PERSON}{SQL_SECRET}'"
)
COLUMNS = [column(COLUMN_SECRET), column("example_id", "INTEGER")]
ROWS = [{COLUMN_SECRET: f"{VALUE_SECRET} {PERSON}", "example_id": 1}]
DESCRIBED = f'description = "{TEXT_SECRET} {PERSON}"\n'


def api(kind):
    message = f"Bad value '{REASON_SECRET} {PERSON}'"
    return kind(message, errors=[{"reason": "invalid", "message": message}])


@pytest.fixture
def repo(content_repo, tables_bigquery, clock):
    """Una tabella da creare, una da aggiornare con colonne nuove e uno storico."""
    content_repo.write(SOURCE, SQL)
    publish_source(tables_bigquery, sql=SQL)
    program_source(tables_bigquery, columns=COLUMNS, rows=ROWS)
    content_repo.write_table("example_a", REPLACE + DESCRIBED)
    content_repo.write_table("example_b", REPLACE + DESCRIBED)
    content_repo.write_table("example_c", HISTORY + DESCRIBED)
    managed_table(tables_bigquery, "example_b", REPLACE, columns=[column(f"{COLUMN_SECRET}_old")])
    return content_repo


def run(repo, caplog, *args, output="table"):
    """Lancia la CLI; restituisce l'esito e i log, senza i messaggi per la persona."""
    caplog.set_level(logging.DEBUG)
    with capture_logs() as events:
        result = repo.run("--log-level", "debug", *args, output=output)
    shown = [x for x in result.stderr.split("\n") if not x.startswith(("Warning:", "Error:"))]
    return result, "\n".join([repr(events), caplog.text, *shown])


def assert_clean(logs, repo):
    for value in (*NEVER, str(repo.path)):
        assert value not in logs, value


@pytest.mark.criterio("08-C18")
@pytest.mark.parametrize("option", ["--yes", "--dry-run"])
def test_successful_run(repo, caplog, option):
    result, logs = run(repo, caplog, "tables", "materialize", option)

    assert result.exit_code == 0, result.stderr
    assert COLUMN_SECRET in result.stdout
    assert VALUE_SECRET not in result.stdout
    assert_clean(logs, repo)
    assert "tables.planned" in logs


@pytest.mark.criterio("08-C18")
def test_check(repo, caplog):
    result, logs = run(repo, caplog, "tables", "check")

    assert result.exit_code == 0, result.stderr
    assert_clean(logs, repo)
    assert "tables.checked" in logs


@pytest.mark.criterio("08-C18")
def test_every_write_leaves_an_event_without_content(repo, caplog):
    _, logs = run(repo, caplog, "tables", "materialize", "--yes")

    assert_clean(logs, repo)
    for table, action, outcome in (
        ("example_a", "create", "created"),
        ("example_b", "update", "updated"),
        ("example_c", "create", "created"),
    ):
        (line,) = [x for x in logs.split("\n") if "tables.write" in x and f"table='{table}'" in x]
        assert f"action='{action}'" in line
        assert f"outcome='{outcome}'" in line
        assert "dataset='example_custom'" in line
        assert "job_id='pynteracta_dtm_materialize_" in line
        assert "rows=1" in line
        assert "bytes_billed=" in line
    assert "day='2026-12-18'" in logs
    assert "tables.materialized" in logs


ERRORS = {
    "refused": {"write": api(api_exceptions.BadRequest)},
    "denied": {"write": api(api_exceptions.Forbidden)},
    "server": {"write": api(api_exceptions.ServiceUnavailable)},
    "job-failed": {"job": JobPlan(failure=api(api_exceptions.BadRequest))},
    "job-uncertain": {"job": JobPlan(wait_error=requests.ConnectionError(REASON_SECRET))},
}


@pytest.mark.criterio("08-C18")
@pytest.mark.parametrize("name", ERRORS)
def test_failures_keep_reasons_out_of_the_logs(repo, tables_bigquery, caplog, name):
    error = ERRORS[name]
    if "write" in error:
        tables_bigquery.write_errors["example_a"] = (error["write"], False)
    else:
        tables_bigquery.job_plans["example_a"] = error["job"]

    result, logs = run(repo, caplog, "tables", "materialize", "--yes", output="json")

    assert result.exit_code != 0
    assert_clean(logs, repo)
    assert "tables.write" in logs


@pytest.mark.criterio("08-C18")
def test_dry_run_refusal_reasons_go_only_to_the_result(repo, tables_bigquery, caplog):
    tables_bigquery.dry_runs[SOURCE].dry_run_error = api(api_exceptions.BadRequest)

    result, logs = run(repo, caplog, "tables", "check", output="json")

    assert REASON_SECRET in result.stdout
    assert_clean(logs, repo)


@pytest.mark.criterio("08-C18")
@pytest.mark.usefixtures("memory_keychain", "google")
def test_failing_command_keeps_tokens_out(content_repo, caplog):
    """Il rinnovo riesce, poi la guardia di rete ferma BigQuery."""
    content_repo.write(SOURCE, SQL)
    content_repo.write_table("example_a", REPLACE + DESCRIBED)
    _session_store.open_store(content_repo.profile()).save(
        _session_store.StoredSession(refresh_token=gf.REFRESH_TOKEN, email=gf.EMAIL, login_at="t"),
        gf.CLIENT_ID,
        gf.CLIENT_SECRET,
    )

    result, logs = run(content_repo, caplog, "tables", "materialize", "--yes")

    assert result.exit_code != 0
    assert_clean(f"{logs}\n{result.stderr}", content_repo)
