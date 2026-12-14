# SPDX-License-Identifier: Apache-2.0
"""SQL, righe e segreti fuori dai log della lettura (05-C16, RNF-001, RNF-007).

Ogni scenario gira dalla CLI con i log al livello ``debug``. Il testo SQL ha un letterale
riconoscibile (``SQL-SECRET-…``), le righe valori riconoscibili (``ROW-SECRET-…`` e un'email),
il token e l'email dell'account vengono dalla sessione custodita e dal rinnovo simulato. Nessuno
compare nei log; i log riportano id del job, byte e numero di righe.
"""

from __future__ import annotations

import logging

import bigquery_fakes as bf
import google_fakes as gf
import pytest
from google.api_core import exceptions as api_exceptions
from structlog.testing import capture_logs
from typer.testing import CliRunner

from pynteracta_dtm import _session_store
from pynteracta_dtm.cli import app

SQL_SECRET = "SQL-SECRET-0001"
ROW_SECRET = "ROW-SECRET-0001"
PERSON = "person@example.com"
SQL = f"SELECT example_name FROM EXAMPLE_TABLE WHERE example_name = '{SQL_SECRET}'"
ROWS = [{"example_name": ROW_SECRET, "example_email": PERSON}]
COLUMNS = [bf.column("example_name"), bf.column("example_email")]
NEVER = (SQL_SECRET, ROW_SECRET, PERSON, gf.ACCESS_TOKEN, gf.REFRESH_TOKEN, gf.EMAIL)

runner = CliRunner()


@pytest.fixture
def rows(reading_bigquery):
    reading_bigquery.query_result = bf.FakeQuery(columns=COLUMNS, rows=ROWS)
    reading_bigquery.add(
        bf.READ_DATASET, "EXAMPLE_TABLE", bf.FakeObject("TABLE", columns=COLUMNS, rows=ROWS)
    )
    return reading_bigquery


def _run(config, caplog, *args):
    caplog.set_level(logging.DEBUG)
    with capture_logs() as events:
        result = runner.invoke(app, ["--config-file", str(config), "--log-level", "debug", *args])
    # I log della CLI vanno sullo standard error, una riga per evento.
    lines = [line for line in result.stderr.splitlines() if line.startswith("timestamp=")]
    return result, "\n".join([repr(events), caplog.text, *lines])


def _assert_logs_clean(logs):
    for value in NEVER:
        assert value not in logs, value


@pytest.mark.criterio("05-C16")
def test_successful_query_logs_job_bytes_and_rows_only(rows, catalog_config, caplog):
    result, logs = _run(catalog_config, caplog, "--output", "json", "query", SQL)

    assert result.exit_code == 0, result.stderr
    assert ROW_SECRET in result.stdout
    _assert_logs_clean(logs)
    assert "example-job-1" in logs
    assert "bytes_billed" in logs
    assert "rows=1" in logs


@pytest.mark.criterio("05-C16")
@pytest.mark.parametrize(
    "args",
    [
        ["query", f"CALL example_procedure('{SQL_SECRET}')"],
        ["query", f"DELETE FROM EXAMPLE_TABLE WHERE a = '{SQL_SECRET}'"],
        ["query", "--dry-run", SQL],
        ["preview", "EXAMPLE_TABLE"],
    ],
    ids=["call", "delete", "dry-run", "preview"],
)
def test_other_commands_keep_sql_and_rows_out_of_logs(rows, catalog_config, caplog, args):
    result, logs = _run(catalog_config, caplog, *args)

    _assert_logs_clean(logs)
    assert SQL_SECRET not in result.stderr


@pytest.mark.criterio("05-C16")
def test_query_over_the_cap_keeps_sql_out(rows, catalog_config, caplog):
    rows.query_result.estimated_bytes = 2**40

    result, logs = _run(catalog_config, caplog, "query", SQL)

    assert result.exit_code == 6  # noqa: PLR2004
    _assert_logs_clean(logs)
    assert SQL_SECRET not in result.stderr


@pytest.mark.criterio("05-C16")
def test_bigquery_reason_goes_to_stderr_only(rows, catalog_config, caplog):
    rows.query_result.dry_run_error = api_exceptions.BadRequest(
        "bad", errors=[{"reason": "invalidQuery", "message": f"Bad value '{SQL_SECRET}'"}]
    )

    result, logs = _run(catalog_config, caplog, "query", SQL)

    assert result.exit_code == 5  # noqa: PLR2004
    assert SQL_SECRET in result.stderr
    _assert_logs_clean(logs)


@pytest.mark.criterio("05-C16")
@pytest.mark.parametrize("fmt", ["csv", "json", "yaml", "parquet"])
def test_export_keeps_rows_and_path_out_of_logs(rows, catalog_config, caplog, tmp_path, fmt):
    path = tmp_path / f"{ROW_SECRET}.{fmt}"

    result, logs = _run(catalog_config, caplog, "query", "--export", str(path), SQL)

    assert result.exit_code == 0, result.stderr
    _assert_logs_clean(logs)
    assert "export.written" in logs


@pytest.mark.criterio("05-C16")
@pytest.mark.parametrize("args", [["query", SQL], ["preview", "EXAMPLE_TABLE"]])
@pytest.mark.usefixtures("memory_keychain", "google")
def test_failing_commands_keep_tokens_out(catalog_config, catalog_profile, caplog, args):
    """Il rinnovo riesce (token ``AT-SECRET-…``), poi la guardia di rete ferma BigQuery."""
    _session_store.open_store(catalog_profile()).save(
        _session_store.StoredSession(refresh_token=gf.REFRESH_TOKEN, email=gf.EMAIL, login_at="t"),
        gf.CLIENT_ID,
        gf.CLIENT_SECRET,
    )

    result, logs = _run(catalog_config, caplog, *args)

    assert result.exit_code != 0
    _assert_logs_clean(logs)
    for value in (gf.ACCESS_TOKEN, gf.REFRESH_TOKEN, gf.CLIENT_SECRET):
        assert value not in result.stderr
