# SPDX-License-Identifier: Apache-2.0
"""Errori comuni a ``query`` e ``preview``: profilo, sessione, rete (05-C17)."""

from __future__ import annotations

import bigquery_fakes as bf
import google_fakes as gf
import pytest
import requests
from google.api_core import exceptions as api_exceptions
from typer.testing import CliRunner

from pynteracta_dtm import _session_store, auth
from pynteracta_dtm.cli import app
from pynteracta_dtm.cli._common import EXIT_AUTH, EXIT_BIGQUERY, EXIT_CONFIG

COMMANDS = {
    "query": ["query", "SELECT example_id FROM EXAMPLE_TABLE"],
    "preview": ["preview", "EXAMPLE_TABLE"],
}

runner = CliRunner()


@pytest.fixture(params=sorted(COMMANDS))
def command(request):
    return COMMANDS[request.param]


@pytest.fixture
def stored_session(catalog_profile, memory_keychain):
    store = _session_store.open_store(catalog_profile())
    store.save(
        _session_store.StoredSession(refresh_token=gf.REFRESH_TOKEN, email=gf.EMAIL, login_at="t"),
        gf.CLIENT_ID,
        gf.CLIENT_SECRET,
    )
    return store


def _cli(config, command, *, profile=None):
    head = ["--config-file", str(config)]
    if profile is not None:
        head += ["--profile", profile]
    return runner.invoke(app, [*head, *command])


@pytest.mark.criterio("05-C17")
@pytest.mark.parametrize(
    ("profile", "field"), [("noproject", "project"), ("noread", "read_dataset")]
)
def test_missing_project_or_read_dataset_exits_3_before_the_client(
    catalog_config, command, monkeypatch, profile, field
):
    built = []
    monkeypatch.setattr(auth, "bigquery_client", built.append)

    result = _cli(catalog_config, command, profile=profile)

    assert result.exit_code == EXIT_CONFIG
    assert f"'{field}'" in result.stderr
    assert built == []


@pytest.mark.criterio("05-C17")
@pytest.mark.usefixtures("stored_session")
def test_rejected_session_exits_4_with_the_login_command(catalog_config, command, google):
    google.post(gf.TOKEN_URL).mock(return_value=gf.error_response("invalid_grant"))

    result = _cli(catalog_config, command)

    assert result.exit_code == EXIT_AUTH, result.stderr
    assert "pynteracta-dtm" in result.stderr
    assert "auth login" in result.stderr
    assert result.stdout == ""


@pytest.mark.criterio("05-C17")
@pytest.mark.usefixtures("memory_keychain")
def test_missing_session_exits_4(catalog_config, command):
    result = _cli(catalog_config, command)

    assert result.exit_code == EXIT_AUTH
    assert "auth login" in result.stderr


@pytest.mark.criterio("05-C17")
def test_network_error_exits_5(catalog_config, command, reading_bigquery):
    reading_bigquery.add(bf.READ_DATASET, "EXAMPLE_TABLE", bf.FakeObject("TABLE"))
    reading_bigquery.query_result.dry_run_error = requests.ConnectionError("down")
    reading_bigquery.errors[f"{bf.READ_DATASET}.EXAMPLE_TABLE"] = requests.ConnectionError("x")

    result = _cli(catalog_config, command)

    assert result.exit_code == EXIT_BIGQUERY
    assert "ConnectionError" in result.stderr
    assert result.stdout == ""


@pytest.mark.criterio("05-C17")
def test_syntax_error_exits_5_with_the_reason(catalog_config, reading_bigquery):
    reading_bigquery.query_result.dry_run_error = api_exceptions.BadRequest(
        "bad", errors=[{"reason": "invalidQuery", "message": "Unrecognized name: example_x"}]
    )

    result = _cli(catalog_config, COMMANDS["query"])

    assert result.exit_code == EXIT_BIGQUERY
    assert "Unrecognized name: example_x" in result.stderr
    assert reading_bigquery.jobs == []
