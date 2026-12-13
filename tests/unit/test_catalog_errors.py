# SPDX-License-Identifier: Apache-2.0
"""Errori comuni ai tre comandi del catalogo: profilo, sessione, rete (04-C09)."""

from __future__ import annotations

import google_fakes as gf
import pytest
import requests
from bigquery_fakes import COMMUNITY_VIEW
from typer.testing import CliRunner

from pynteracta_dtm import _session_store, auth
from pynteracta_dtm.cli import app
from pynteracta_dtm.cli._common import EXIT_AUTH, EXIT_BIGQUERY, EXIT_CONFIG

COMMANDS = {
    "list": ["catalog", "list"],
    "schema": ["catalog", "schema", "EXAMPLE_OBJECT"],
    "fields": ["catalog", "fields", COMMUNITY_VIEW],
}

runner = CliRunner()


@pytest.fixture(params=sorted(COMMANDS))
def command(request):
    return COMMANDS[request.param]


@pytest.fixture
def stored_session(catalog_profile, memory_keychain):
    """Una sessione Google custodita per il profilo ``example`` (portachiavi in memoria)."""
    store = _session_store.open_store(catalog_profile())
    store.save(
        _session_store.StoredSession(refresh_token=gf.REFRESH_TOKEN, email=gf.EMAIL, login_at="t"),
        gf.CLIENT_ID,
        gf.CLIENT_SECRET,
    )
    return store


def _cli(config_file, command, *, profile=None):
    head = ["--config-file", str(config_file)]
    if profile is not None:
        head += ["--profile", profile]
    return runner.invoke(app, [*head, *command])


@pytest.mark.criterio("04-C09")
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


@pytest.mark.criterio("04-C09")
@pytest.mark.usefixtures("stored_session")
def test_rejected_session_exits_4_with_the_login_command(catalog_config, command, google):
    google.post(gf.TOKEN_URL).mock(return_value=gf.error_response("invalid_grant"))

    result = _cli(catalog_config, command)

    assert result.exit_code == EXIT_AUTH, result.stderr
    assert "pynteracta-dtm" in result.stderr
    assert "auth login" in result.stderr
    assert result.stdout == ""


@pytest.mark.criterio("04-C09")
@pytest.mark.usefixtures("memory_keychain")
def test_missing_session_exits_4(catalog_config, command):
    result = _cli(catalog_config, command)

    assert result.exit_code == EXIT_AUTH
    assert "auth login" in result.stderr


@pytest.mark.criterio("04-C09")
def test_network_error_exits_5(catalog_config, command, fake_bigquery):
    fake_bigquery.errors["example_read"] = requests.ConnectionError("down")

    result = _cli(catalog_config, command)

    assert result.exit_code == EXIT_BIGQUERY
    assert "ConnectionError" in result.stderr
    assert result.stdout == ""
