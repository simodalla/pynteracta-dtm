# SPDX-License-Identifier: Apache-2.0
"""SQL, descrizioni, colonne e segreti fuori dai log di ``views deploy`` (spec 07).

Ogni scenario gira dalla CLI con i log al livello ``debug``. I segnaposto possono stare nel piano e
nel resoconto, cioè sullo standard output, e mai nei log.
"""

from __future__ import annotations

import logging

import google_fakes as gf
import pytest
from bigquery_fakes import CUSTOM_DATASET, FakeObject, FakeQuery, column
from google.api_core import exceptions as api_exceptions
from structlog.testing import capture_logs

from pynteracta_dtm import _session_store, _views

PERSON = "person@example.com"
SQL_SECRET = "SQL-SECRET-0001"
TEXT_SECRET = "DESCRIPTION-SECRET-0001"
REASON_SECRET = "REASON-SECRET-0001"
COLUMN_SECRET = "example_column_secret"
NEVER = (
    PERSON,
    SQL_SECRET,
    TEXT_SECRET,
    REASON_SECRET,
    COLUMN_SECRET,
    gf.ACCESS_TOKEN,
    gf.REFRESH_TOKEN,
    gf.CLIENT_SECRET,
    gf.EMAIL,
)
OLD = f"SELECT 1 AS example_n FROM example_read.T WHERE example_mail = '{PERSON}{SQL_SECRET}'"
NEW = f"{OLD} AND TRUE"
HEADER = f'/* pynteracta-dtm\ndescription = "{TEXT_SECRET} {PERSON}"\n*/\n'
MARK = _views.fingerprint(OLD, None)


def api(kind):
    message = f"Bad value '{REASON_SECRET} {PERSON}'"
    return kind(message, errors=[{"reason": "invalid", "message": message}])


@pytest.fixture
def repo(deploy_bigquery, content_repo):
    """Una vista da sostituire con colonne che cambiano, una da creare e una a valle."""
    labels = {_views.MARKER_LABEL: MARK}
    view = FakeObject(view_query=OLD, labels=labels, columns=[column(f"{COLUMN_SECRET}_old")])
    deploy_bigquery.add(CUSTOM_DATASET, "example_a", view)
    user = f"{OLD} AND 1 IN (SELECT 1 FROM {CUSTOM_DATASET}.example_a)"
    deploy_bigquery.add(CUSTOM_DATASET, "example_user", FakeObject(view_query=user))
    deploy_bigquery.query_result = FakeQuery(columns=[column(COLUMN_SECRET)])
    content_repo.write("example_a", f"{HEADER}{NEW}")
    content_repo.write("example_b", f"{HEADER}{NEW}")
    return content_repo


def run(repo, caplog, *args, output="table"):
    """Lancia la CLI; restituisce l'esito e i log, senza i messaggi per la persona."""
    caplog.set_level(logging.DEBUG)
    with capture_logs() as events:
        result = repo.run("--log-level", "debug", *args, output=output)
    shown = [x for x in result.stderr.split("\n") if not x.startswith(("Warning:", "Error:"))]
    return result, "\n".join([repr(events), caplog.text, *shown]), events


def assert_clean(logs, repo):
    for value in (*NEVER, MARK, _views.fingerprint(NEW, None), str(repo.path)):
        assert value not in logs, value


@pytest.mark.criterio("07-C19")
@pytest.mark.parametrize("option", ["--yes", "--dry-run"])
def test_successful_deploy(repo, caplog, option):
    result, logs, _ = run(repo, caplog, "views", "deploy", option)

    assert result.exit_code == 0, result.stderr
    assert SQL_SECRET in result.stdout
    assert COLUMN_SECRET in result.stdout
    assert_clean(logs, repo)
    assert "views.planned" in logs


ERRORS = {
    "refused": api(api_exceptions.BadRequest),
    "denied": api(api_exceptions.Forbidden),
    "changed": api(api_exceptions.PreconditionFailed),
    "server": api(api_exceptions.ServiceUnavailable),
    "network": ConnectionError(f"{REASON_SECRET} {PERSON}"),
}
OUTCOMES = {
    "refused": "failed",
    "denied": "failed",
    "changed": "refused",
    "server": "uncertain",
    "network": "uncertain",
}


@pytest.mark.criterio("07-C19")
@pytest.mark.parametrize("name", ERRORS)
def test_every_write_leaves_an_event_without_content(repo, deploy_bigquery, caplog, name):
    deploy_bigquery.write_errors["example_b"] = (ERRORS[name], False)

    _, logs, _ = run(repo, caplog, "views", "deploy", "--yes")

    assert_clean(logs, repo)
    for view, action, outcome in (
        ("example_a", "replace", "replaced"),
        ("example_b", "create", OUTCOMES[name]),
    ):
        (line,) = [x for x in logs.split("\n") if "views.write" in x and f"view='{view}'" in x]
        assert f"action='{action}'" in line
        assert f"outcome='{outcome}'" in line
        assert f"dataset='{CUSTOM_DATASET}'" in line
    assert "views.deployed" in logs


@pytest.mark.criterio("07-C19")
@pytest.mark.parametrize("where", ["plan", "downstream"])
def test_reasons_of_bigquery_go_only_to_the_result(repo, deploy_bigquery, caplog, where):
    text = "AND TRUE" if where == "plan" else "`example_user`"
    error = FakeQuery(dry_run_error=api(api_exceptions.BadRequest))
    deploy_bigquery.dry_runs[text] = error

    result, logs, _ = run(repo, caplog, "views", "deploy", "--yes", output="json")

    assert REASON_SECRET in result.stdout
    assert_clean(logs, repo)


@pytest.mark.criterio("07-C19")
@pytest.mark.usefixtures("memory_keychain", "google")
def test_failing_command_keeps_tokens_out(content_repo, caplog):
    """Il rinnovo riesce, poi la guardia di rete ferma BigQuery."""
    content_repo.write("example_a", f"{HEADER}{NEW}")
    _session_store.open_store(content_repo.profile()).save(
        _session_store.StoredSession(refresh_token=gf.REFRESH_TOKEN, email=gf.EMAIL, login_at="t"),
        gf.CLIENT_ID,
        gf.CLIENT_SECRET,
    )

    result, logs, _ = run(content_repo, caplog, "views", "deploy", "--yes")

    assert result.exit_code != 0
    assert_clean(f"{logs}\n{result.stderr}", content_repo)
