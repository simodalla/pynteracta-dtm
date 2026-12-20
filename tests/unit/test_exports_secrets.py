# SPDX-License-Identifier: Apache-2.0
"""Righe, SQL, percorsi, motivi di BigQuery e segreti fuori dalle uscite e dai log (spec 09).

Ogni scenario gira dalla CLI con i log al livello ``debug``. I valori delle righe stanno solo nei
file esportati: mai sullo standard output, sullo standard error o nei log.
"""

from __future__ import annotations

import csv
import io
import json
import logging

import google_fakes as gf
import pytest
import requests
from bigquery_fakes import column
from exports_helpers import declaration, program, view_source
from google.api_core import exceptions as api_exceptions
from structlog.testing import capture_logs
from tables_helpers import SOURCE

from pynteracta_dtm import _session_store
from pynteracta_dtm.exceptions import AuthenticationError

PERSON = "person@example.com"
SQL_SECRET = "SQL-SECRET-0001"
REASON_SECRET = "REASON-SECRET-0001"
VALUE_SECRET = "VALUE-SECRET-0001"
HIDDEN = "example_hidden"
NEVER_IN_LOGS = (
    PERSON,
    SQL_SECRET,
    REASON_SECRET,
    VALUE_SECRET,
    gf.ACCESS_TOKEN,
    gf.REFRESH_TOKEN,
    gf.CLIENT_SECRET,
    gf.EMAIL,
)
SQL = (
    f"SELECT 1 AS {HIDDEN} FROM `example-project`.`example_read`.`example_x` "
    f"WHERE example_mail = '{PERSON}{SQL_SECRET}'"
)
COLUMNS = [column(HIDDEN), column("example_id", "INTEGER")]
ROWS = [{HIDDEN: f"{VALUE_SECRET} {PERSON} {n}", "example_id": n} for n in range(3)]
NAMES = ("example_a", "example_b", "example_c")


def api(kind, reason="invalid"):
    message = f"Bad value '{REASON_SECRET} {PERSON}'"
    return kind(message, errors=[{"reason": reason, "message": message}])


@pytest.fixture
def out(tmp_path):
    return tmp_path / "out-folder-secret"


@pytest.fixture
def repo(content_repo, exports_bigquery, clock):
    """Tre esportazioni di viste con valori riconoscibili; il profilo nasconde una colonna."""
    text = content_repo.config.read_text(encoding="utf-8").replace(
        "[profiles.example]\n",
        f'[profiles.example]\nmax_rows = 1\nhidden_columns = ["{HIDDEN}"]\n',
        1,
    )
    content_repo.config.write_text(text, encoding="utf-8")
    for name in NAMES:
        source = f"{name}_source"
        view_source(content_repo, exports_bigquery, source, SQL, columns=COLUMNS, rows=ROWS)
        content_repo.write_export(name, declaration(source))
    return content_repo


def run(repo, out, caplog, *args, output="table"):
    """Lancia la CLI; restituisce l'esito e i log, senza i messaggi per la persona."""
    caplog.set_level(logging.DEBUG)
    options = ("--log-level", "debug", "--export-dir", str(out))
    with capture_logs() as events:
        result = repo.run(*options, "export", *args, output=output)
    shown = [x for x in result.stderr.split("\n") if not x.startswith(("Warning:", "Error:"))]
    return result, "\n".join([repr(events), caplog.text, *shown])


def assert_clean(logs, repo, out):
    for value in (*NEVER_IN_LOGS, str(repo.path), str(out), out.name, "SELECT"):
        assert value not in logs, value


def assert_no_rows(result):
    """Né lo standard output né lo standard error riportano valori delle righe."""
    for value in (VALUE_SECRET, PERSON):
        assert value not in result.stdout, value
        assert value not in result.stderr, value


# --- Colonne nascoste e righe massime non valgono per i file ---------------------------------


@pytest.mark.criterio("09-C17")
@pytest.mark.parametrize("output", ["table", "json"])
def test_the_file_has_every_column_and_row_and_the_output_none(repo, out, caplog, output):
    assert repo.profile().settings.hidden_columns == (HIDDEN,)
    assert repo.profile().settings.max_rows == 1

    result, _ = run(repo, out, caplog, "run", output=output)

    assert result.exit_code == 0, result.stderr
    for name in NAMES:
        rows = list(csv.reader(io.StringIO((out / f"{name}.csv").read_text(encoding="utf-8"))))
        assert rows[0] == [HIDDEN, "example_id"]
        assert [row[0] for row in rows[1:]] == [row[HIDDEN] for row in ROWS]
    assert_no_rows(result)
    if output == "json":
        assert [item["rows"] for item in json.loads(result.stdout)["exports"]] == [len(ROWS)] * 3


@pytest.mark.criterio("09-C17")
@pytest.mark.parametrize("command", [["check"], ["run", "--dry-run"]], ids=" ".join)
@pytest.mark.parametrize("output", ["table", "json"])
def test_check_and_dry_run_show_no_rows(repo, out, caplog, command, output):
    result, _ = run(repo, out, caplog, *command, output=output)

    assert result.exit_code == 0, result.stderr
    assert_no_rows(result)


FAILURES = {
    "job": {"job_error": api(api_exceptions.BadRequest)},
    "denied": {"result_error": api(api_exceptions.Forbidden)},
    "page": {"page_error": (1, api(api_exceptions.ServiceUnavailable)), "page_size": 1},
    "network": {"job_error": requests.ConnectionError(f"{REASON_SECRET} {PERSON}")},
    "cost": {"job_error": api(api_exceptions.BadRequest, "bytesBilledLimitExceeded")},
    "session": {"job_error": AuthenticationError(f"{REASON_SECRET} {PERSON}")},
    "interrupted": {"page_error": (1, KeyboardInterrupt()), "page_size": 1},
}


@pytest.mark.criterio("09-C17")
@pytest.mark.criterio("09-C18")
@pytest.mark.parametrize("name", FAILURES)
@pytest.mark.parametrize("output", ["table", "json"])
def test_a_failed_run_shows_no_rows_and_logs_no_reason(  # noqa: PLR0913, PLR0917
    repo, exports_bigquery, out, caplog, name, output
):
    program(exports_bigquery, "example_b_source", columns=COLUMNS, rows=ROWS, **FAILURES[name])

    result, logs = run(repo, out, caplog, "run", output=output)

    assert result.exit_code != 0
    assert_no_rows(result)
    assert REASON_SECRET not in result.stdout + result.stderr
    assert_clean(logs, repo, out)
    assert "exports.export" in logs
    assert "exports.done" in logs


@pytest.mark.criterio("09-C17")
def test_a_value_that_parquet_cannot_hold_is_not_shown(repo, exports_bigquery, out, caplog):
    from decimal import Decimal  # noqa: PLC0415

    huge = Decimal("5" + "0" * 38)
    columns = [*COLUMNS, column("example_big", "BIGNUMERIC")]
    rows = [{**ROWS[0], "example_big": huge}]
    program(exports_bigquery, "example_b_source", columns=columns, rows=rows)
    repo.write_export("example_b", declaration("example_b_source", "parquet"))

    result, logs = run(repo, out, caplog, "run", output="json")

    assert result.exit_code == 2  # noqa: PLR2004
    assert_no_rows(result)
    assert str(huge) not in result.stdout + result.stderr + logs
    assert_clean(logs, repo, out)


# --- Log -------------------------------------------------------------------------------------


@pytest.mark.criterio("09-C18")
@pytest.mark.parametrize("option", [[], ["--dry-run"]], ids=["run", "dry-run"])
def test_a_successful_run_logs_no_content(repo, out, caplog, option):
    result, logs = run(repo, out, caplog, "run", *option)

    assert result.exit_code == 0, result.stderr
    assert_clean(logs, repo, out)
    assert "exports.planned" in logs


@pytest.mark.criterio("09-C18")
def test_check_logs_no_content(repo, out, caplog):
    result, logs = run(repo, out, caplog, "check")

    assert result.exit_code == 0, result.stderr
    assert_clean(logs, repo, out)
    assert "exports.checked" in logs


@pytest.mark.criterio("09-C18")
def test_every_export_leaves_an_event_with_its_numbers(repo, out, caplog):
    _, logs = run(repo, out, caplog, "run")

    assert_clean(logs, repo, out)
    for number, name in enumerate(NAMES, 1):
        (line,) = [x for x in logs.split("\n") if "exports.export" in x and f"'{name}'" in x]
        assert "format='csv'" in line
        assert "outcome='written'" in line
        assert f"job_id='example-job-{number}'" in line
        assert f"rows={len(ROWS)}" in line
        assert "bytes_billed=10485760" in line
    assert "exports.done" in logs


@pytest.mark.criterio("09-C18")
def test_dry_run_refusal_reasons_go_only_to_the_result(repo, exports_bigquery, out, caplog):
    program(
        exports_bigquery,
        "example_b_source",
        columns=COLUMNS,
        rows=ROWS,
        dry_run_error=api(api_exceptions.BadRequest),
    )

    result, logs = run(repo, out, caplog, "check", output="json")

    assert result.exit_code == 7  # noqa: PLR2004
    assert REASON_SECRET in result.stdout
    assert_clean(logs, repo, out)


@pytest.mark.criterio("09-C18")
@pytest.mark.usefixtures("memory_keychain", "google")
@pytest.mark.parametrize("command", [["check"], ["run"]], ids=" ".join)
def test_a_failing_command_keeps_tokens_out(content_repo, out, caplog, command):
    """Il rinnovo riesce, poi la guardia di rete ferma BigQuery."""
    content_repo.write(SOURCE, SQL)
    content_repo.write_export("example_a", declaration())
    _session_store.open_store(content_repo.profile()).save(
        _session_store.StoredSession(refresh_token=gf.REFRESH_TOKEN, email=gf.EMAIL, login_at="t"),
        gf.CLIENT_ID,
        gf.CLIENT_SECRET,
    )

    result, logs = run(content_repo, out, caplog, *command)

    assert result.exit_code != 0
    for value in (gf.ACCESS_TOKEN, gf.REFRESH_TOKEN, gf.CLIENT_SECRET, gf.EMAIL, SQL_SECRET):
        assert value not in f"{logs}\n{result.stderr}", value
