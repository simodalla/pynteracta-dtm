# SPDX-License-Identifier: Apache-2.0
"""Il catalogo legge solo metadati: nessun job, nessuna riga, nessuna scrittura (04-C11, 04-C14)."""

from __future__ import annotations

import google_fakes as gf
import pytest
from bigquery_fakes import (
    COMMUNITY_VIEW,
    FORBIDDEN_METHODS,
    METADATA_METHODS,
    READ_DATASET,
    FakeBigQueryClient,
    FakeObject,
    ForbiddenCall,
    column,
)
from typer.testing import CliRunner

from pynteracta_dtm import _session_store, catalog
from pynteracta_dtm._bigquery import READ_RETRY, READ_TIMEOUT, bigquery_errors
from pynteracta_dtm.cli import app
from pynteracta_dtm.cli._common import EXIT_BIGQUERY

runner = CliRunner()


@pytest.mark.criterio("04-C11")
@pytest.mark.parametrize("method", sorted(FORBIDDEN_METHODS))
def test_the_fake_fails_on_writes_jobs_and_rows_even_through_error_translation(method):
    client = FakeBigQueryClient()

    with pytest.raises(ForbiddenCall), bigquery_errors("somewhere"):
        getattr(client, method)("anything")

    assert client.forbidden == [method]


@pytest.mark.criterio("04-C11")
def test_list_calls_carry_the_read_retry_and_timeout(catalog_profile, fake_bigquery):
    catalog.list_objects(catalog_profile())

    reads = [c for c in fake_bigquery.calls if c.method != "close"]
    assert [c.target for c in reads] == [READ_DATASET, "example_custom"]
    assert all(c.retry is READ_RETRY and c.timeout == READ_TIMEOUT for c in reads)


@pytest.mark.criterio("04-C11")
@pytest.mark.parametrize("labels", [False, True], ids=["plain", "labels"])
def test_the_three_commands_only_read_metadata(
    labels_config, fake_bigquery, fake_interacta, labels
):
    catalog_config = labels_config
    fake_bigquery.add(READ_DATASET, COMMUNITY_VIEW, FakeObject(columns=[column("id_1_example")]))
    fields = ["catalog", "fields", COMMUNITY_VIEW, *(["--labels"] if labels else [])]

    for command in (["catalog", "list"], ["catalog", "schema", COMMUNITY_VIEW], fields):
        result = runner.invoke(app, ["--config-file", str(catalog_config), *command])
        assert result.exit_code == 0, result.stderr

    assert set(fake_bigquery.methods()) <= METADATA_METHODS
    assert fake_bigquery.forbidden == []
    assert len(fake_interacta.requests) == int(labels)


@pytest.mark.criterio("04-C14")
@pytest.mark.parametrize(
    "command",
    [
        ["catalog", "list"],
        ["catalog", "schema", "EXAMPLE_OBJECT"],
        ["catalog", "fields", COMMUNITY_VIEW],
    ],
    ids=["list", "schema", "fields"],
)
def test_a_command_without_the_fake_is_stopped_by_the_network_guard(
    catalog_config, catalog_profile, memory_keychain, google, command
):
    store = _session_store.open_store(catalog_profile())
    store.save(
        _session_store.StoredSession(refresh_token=gf.REFRESH_TOKEN, email=gf.EMAIL, login_at="t"),
        gf.CLIENT_ID,
        gf.CLIENT_SECRET,
    )

    result = runner.invoke(app, ["--config-file", str(catalog_config), *command])

    assert result.exit_code == EXIT_BIGQUERY, result.stderr
    assert "NetworkAccessBlocked" in result.stderr
