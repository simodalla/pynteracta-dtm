# SPDX-License-Identifier: Apache-2.0
"""Segreti ed etichette fuori dai log e dai messaggi del catalogo (04-C12, RNF-001, RNF-007).

Ogni scenario gira dalla CLI con i log al livello ``debug``. Il token di accesso (``AT-SECRET-…``)
e il refresh token vengono dalla sessione custodita e dal rinnovo simulato; l'email dell'account
sta nella sessione; le etichette (``LABEL-SECRET-…``) vengono dalla definizione finta di
Interacta. Nessuno di questi valori compare nei log o sullo standard error; le etichette
compaiono solo nello standard output di ``catalog fields --labels``.
"""

from __future__ import annotations

import logging

import google_fakes as gf
import pytest
from bigquery_fakes import COMMUNITY_ID, COMMUNITY_VIEW, READ_DATASET, FakeObject, column
from google.api_core import exceptions as api_exceptions
from interacta_fakes import post_definition
from pynteracta import exceptions as pynteracta_exceptions
from structlog.testing import capture_logs
from typer.testing import CliRunner

from pynteracta_dtm import _session_store
from pynteracta_dtm.cli import app

LABELS = ("LABEL-SECRET-POST", "LABEL-SECRET-SCREEN")
SECRETS = (gf.ACCESS_TOKEN, gf.REFRESH_TOKEN, gf.CLIENT_SECRET, gf.EMAIL)
COMMANDS = {
    "list": ["catalog", "list"],
    "schema": ["catalog", "schema", COMMUNITY_VIEW],
    "fields": ["catalog", "fields", COMMUNITY_VIEW, "--labels"],
}

runner = CliRunner()


@pytest.fixture
def secret_labels(fake_interacta):
    fake_interacta.definition = post_definition(
        COMMUNITY_ID,
        post_fields=[{"id": 101, "label": LABELS[0], "type": 1}],
        screen_fields=[{"id": 202, "label": LABELS[1], "type": 7}],
    )
    return fake_interacta


@pytest.fixture
def stored_session(catalog_profile, memory_keychain):
    store = _session_store.open_store(catalog_profile())
    store.save(
        _session_store.StoredSession(refresh_token=gf.REFRESH_TOKEN, email=gf.EMAIL, login_at="t"),
        gf.CLIENT_ID,
        gf.CLIENT_SECRET,
    )
    return store


def _run(config_file, command, caplog):
    caplog.set_level(logging.DEBUG)
    with capture_logs() as events:
        result = runner.invoke(
            app, ["--config-file", str(config_file), "--log-level", "debug", *command]
        )
    return result, repr(events) + caplog.text


def _assert_clean(result, logs, *, labels_in_stdout):
    for value in SECRETS + LABELS:
        assert value not in logs, value
        assert value not in result.stderr, value
    for value in SECRETS:
        assert value not in result.stdout, value
    for value in LABELS:
        assert (value in result.stdout) is labels_in_stdout, value


@pytest.mark.criterio("04-C12")
@pytest.mark.parametrize("name", sorted(COMMANDS))
@pytest.mark.usefixtures("secret_labels")
def test_successful_commands_keep_secrets_and_labels_out_of_logs(
    labels_config, fake_bigquery, caplog, monkeypatch, name
):
    monkeypatch.setenv("COLUMNS", "240")
    fake_bigquery.add(
        READ_DATASET,
        COMMUNITY_VIEW,
        FakeObject(columns=[column("id_101_example_text"), column("wf_202_example_choice")]),
    )

    result, logs = _run(labels_config, COMMANDS[name], caplog)

    assert result.exit_code == 0, result.stderr
    _assert_clean(result, logs, labels_in_stdout=name == "fields")


@pytest.mark.criterio("04-C12")
@pytest.mark.parametrize("name", sorted(COMMANDS))
@pytest.mark.usefixtures("stored_session", "secret_labels")
def test_failing_commands_keep_secrets_out(labels_config, google, caplog, name):
    """Il rinnovo riesce (token ``AT-SECRET-…``), poi la guardia di rete ferma BigQuery."""
    result, logs = _run(labels_config, COMMANDS[name], caplog)

    assert result.exit_code != 0
    _assert_clean(result, logs, labels_in_stdout=False)


@pytest.mark.criterio("04-C12")
@pytest.mark.parametrize("name", sorted(COMMANDS))
@pytest.mark.usefixtures("stored_session")
def test_rejected_session_keeps_secrets_out(labels_config, google, caplog, name):
    google.post(gf.TOKEN_URL).mock(return_value=gf.error_response("invalid_grant"))

    result, logs = _run(labels_config, COMMANDS[name], caplog)

    assert result.exit_code != 0
    _assert_clean(result, logs, labels_in_stdout=False)


@pytest.mark.criterio("04-C12")
@pytest.mark.parametrize(
    "error",
    [api_exceptions.Forbidden("TEXT-OF-BIGQUERY"), api_exceptions.NotFound("TEXT-OF-BIGQUERY")],
)
def test_bigquery_texts_stay_out_of_messages(labels_config, fake_bigquery, caplog, error):
    fake_bigquery.errors[READ_DATASET] = error

    result, logs = _run(labels_config, COMMANDS["schema"], caplog)

    assert result.exit_code != 0
    assert "TEXT-OF-BIGQUERY" not in result.stderr + logs


@pytest.mark.criterio("04-C12")
def test_interacta_texts_stay_out_of_the_warning(
    labels_config, fake_bigquery, fake_interacta, caplog
):
    fake_bigquery.add(READ_DATASET, COMMUNITY_VIEW, FakeObject(columns=[column("id_1_example")]))
    fake_interacta.error = pynteracta_exceptions.ServerError("LABEL-SECRET-POST from Interacta")

    result, logs = _run(labels_config, COMMANDS["fields"], caplog)

    assert result.exit_code == 0, result.stderr
    assert "Warning: labels not available" in result.stderr
    _assert_clean(result, logs, labels_in_stdout=False)
