# SPDX-License-Identifier: Apache-2.0
"""SQL, descrizioni e segreti fuori dai log delle viste (spec 06).

Ogni scenario gira dalla CLI con i log al livello ``debug``. SQL, descrizioni e motivi di BigQuery
contengono un segnaposto riconoscibile e un'email: stanno nell'esito, cioè sullo standard output, e
mai sullo standard error o nei log.
"""

from __future__ import annotations

import logging

import google_fakes as gf
import pytest
from bigquery_fakes import CUSTOM_DATASET, FakeObject, FakeQuery
from google.api_core import exceptions as api_exceptions
from structlog.testing import capture_logs

from pynteracta_dtm import _session_store

SQL_SECRET = "SQL-SECRET-0001"
TEXT_SECRET = "DESCRIPTION-SECRET-0001"
REASON_SECRET = "REASON-SECRET-0001"
PERSON = "person@example.com"
NEVER = (
    SQL_SECRET,
    TEXT_SECRET,
    REASON_SECRET,
    PERSON,
    gf.ACCESS_TOKEN,
    gf.REFRESH_TOKEN,
    gf.CLIENT_SECRET,
    gf.EMAIL,
)
SQL = f"SELECT 1 AS example_n FROM example_read.T WHERE example_email = '{PERSON}{SQL_SECRET}'"
HEADER = f'/* pynteracta-dtm\ndescription = "{TEXT_SECRET} {PERSON}"\n*/\n'
COMMANDS = {
    "pull": ["pull"],
    "force": ["pull", "--force"],
    "check": ["check"],
    "published": ["check", "--published"],
    "diff": ["diff"],
}


@pytest.fixture(params=sorted(COMMANDS))
def command(request):
    return ["views", *COMMANDS[request.param]]


@pytest.fixture
def repo(views_bigquery, content_repo):
    """Viste e file di ogni genere, tutti con segreti nel SQL e nelle descrizioni."""
    views_bigquery.add(
        CUSTOM_DATASET, "example_a", FakeObject(view_query=SQL, description=TEXT_SECRET)
    )
    views_bigquery.add(CUSTOM_DATASET, "example_b", FakeObject(view_query=f"{SQL} AND FALSE"))
    views_bigquery.add(CUSTOM_DATASET, "example_odd", FakeObject(view_query=f"({SQL}"))
    content_repo.write("example_a", f"{HEADER}{SQL} AND TRUE")
    content_repo.write("example_header", f"/* pynteracta-dtm\n{TEXT_SECRET}\n*/\n{SQL}")
    content_repo.write("example_syntax", f"SELEC '{SQL_SECRET}")
    content_repo.write("example_write", f"DELETE FROM example_read.T WHERE a = '{SQL_SECRET}'")
    content_repo.write("example_top", f"{SQL} AND 1 IN (SELECT 1 FROM {CUSTOM_DATASET}.example_a)")
    return content_repo


def _run(repo, caplog, *args):
    caplog.set_level(logging.DEBUG)
    with capture_logs() as events:
        result = repo.run("--log-level", "debug", *args)
    return result, "\n".join([repr(events), caplog.text, result.stderr])


def _assert_clean(logs, repo):
    for value in (*NEVER, str(repo.path)):
        assert value not in logs, value


@pytest.mark.criterio("06-C14")
def test_successful_runs_log_names_counts_and_outcomes_only(repo, caplog, command):
    result, logs = _run(repo, caplog, *command)

    assert result.exception is None or isinstance(result.exception, SystemExit)
    assert result.stdout
    _assert_clean(logs, repo)
    assert "example_a" in logs
    assert "outcome=" in result.stderr
    assert "count=" in result.stderr


@pytest.mark.criterio("06-C14")
@pytest.mark.parametrize("args", [["check"], ["check", "--published"]], ids=["files", "published"])
def test_bigquery_reasons_go_only_to_the_result(repo, views_bigquery, caplog, args):
    message = f"Bad value '{REASON_SECRET} {PERSON}'"
    views_bigquery.query_result = FakeQuery(
        dry_run_error=api_exceptions.BadRequest(
            "bad", errors=[{"reason": "invalidQuery", "message": message}]
        )
    )

    result, logs = _run(repo, caplog, "--output", "json", "views", *args)

    assert REASON_SECRET in result.stdout
    _assert_clean(logs, repo)


@pytest.mark.criterio("06-C14")
def test_denied_requests_keep_secrets_out(repo, views_bigquery, caplog, command):
    views_bigquery.errors[CUSTOM_DATASET] = api_exceptions.Forbidden(f"no {REASON_SECRET}")

    result, logs = _run(repo, caplog, *command)

    assert result.exit_code != 0
    _assert_clean(logs, repo)


@pytest.mark.criterio("06-C14")
@pytest.mark.usefixtures("memory_keychain", "google")
def test_failing_commands_keep_tokens_out(content_repo, caplog, command):
    """Il rinnovo riesce, poi la guardia di rete ferma BigQuery."""
    _session_store.open_store(content_repo.profile()).save(
        _session_store.StoredSession(refresh_token=gf.REFRESH_TOKEN, email=gf.EMAIL, login_at="t"),
        gf.CLIENT_ID,
        gf.CLIENT_SECRET,
    )

    result, logs = _run(content_repo, caplog, *command)

    assert result.exit_code != 0
    _assert_clean(logs, content_repo)
