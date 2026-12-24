# SPDX-License-Identifier: Apache-2.0
"""Il catalogo legge solo metadati: nessun job, nessuna riga, nessuna scrittura (04-C11, 04-C14)."""

from __future__ import annotations

import re
from pathlib import Path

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


# --- Nomi finti nei test e nella documentazione (RNF-003) ------------------------------------


ROOT = Path(__file__).resolve().parents[2]
SPEC_FILES = [
    *sorted((ROOT / "tests" / "unit").glob("test_catalog_*.py")),
    ROOT / "tests" / "unit" / "bigquery_fakes.py",
    ROOT / "tests" / "unit" / "interacta_fakes.py",
    ROOT / "tests" / "unit" / "test_bigquery_errors.py",
    *sorted((ROOT / "tests" / "integration").glob("test_catalog_*.py")),
    *[
        path
        for path in (ROOT / "docs" / "usage" / "catalog.md", ROOT / "docs" / "api" / "catalog.md")
        if path.exists()
    ],
    # le traduzioni italiane delle pagine (spec 11)
    *sorted((ROOT / "docs").rglob("catalog.it.md")),
]
FIELD_COLUMN = re.compile(r"\b(?:id|wf)_[0-9]+_[A-Za-z0-9_]+")
COMMUNITY = re.compile(r"\bDATAMART_COMM([0-9]+)_POST_M\b")
UPPER_NAME = re.compile(r"\b[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)+\b")
# Nomi in maiuscolo ammessi oltre a quelli con ``EXAMPLE``: costanti dei test e del codice,
# segnaposto della documentazione.
ALLOWED_UPPER = {
    "COMMUNITY_VIEW",
    "COMMUNITY_ID",
    "COMMUNITY_COLUMNS",
    "COMMUNITY_VIEW_PATTERN",
    "DATAMART_COMM",
    "POST_M",
    "READ_DATASET",
    "CUSTOM_DATASET",
    "CUSTOM_LOCATION",
    "DEFAULT_LOCATION",
    "READ_RETRY",
    "READ_TIMEOUT",
    "PYNTERACTA_PROFILE",
    "PYNTERACTA_CONFIG_FILE",
    "POST_FIELDS",
    "SCREEN_FIELDS",
    "TEXT_STRUCT",
    "VIEW_COLUMNS",
    "LINK_COLUMNS",
    "BAD_NAMES",
    "EXPECTED_FIELDS",
    "EXPECTED_FIXED",
    "METADATA_METHODS",
    "FORBIDDEN_METHODS",
    "READ_METHODS",
    "EXIT_BIGQUERY",
    "EXIT_CONFIG",
    "EXIT_AUTH",
    "EXIT_USAGE",
    "ACCESS_TOKEN",
    "REFRESH_TOKEN",
    "CLIENT_SECRET",
    "CLIENT_ID",
    "TOKEN_URL",
    "SPEC_FILES",
    "FIELD_COLUMN",
    "UPPER_NAME",
    "ALLOWED_UPPER",
    "LABEL_SECRET",
    "TEXT_OF_BIGQUERY",
    "INTERACTA_TEXT",
    "AT_SECRET",
    "DTM_IT_PROFILE",
    "DTM_IT_PROJECT",
    "DTM_IT_READ_DATASET",
    "DTM_IT_CLIENT_ID",
    "VIEW_ENV",
    "DTM_IT_COMMUNITY_VIEW",
    "MATERIALIZED_VIEW",
    "NO_COLOR",
    "WRITE_TRUNCATE",
    "CREATE_NEVER",
    "ALLOW_FIELD_ADDITION",
}


@pytest.mark.criterio("04-C14")
@pytest.mark.parametrize("path", SPEC_FILES, ids=lambda p: str(p.relative_to(ROOT)))
def test_spec_files_use_only_fake_names(path):
    text = path.read_text(encoding="utf-8")

    columns = {m for m in FIELD_COLUMN.findall(text) if "example" not in m.lower()}
    communities = {m for m in COMMUNITY.findall(text) if m != "1234"}
    upper = {
        m
        for m in UPPER_NAME.findall(text)
        if "EXAMPLE" not in m and m not in ALLOWED_UPPER and not m.startswith("DATAMART_COMM")
    }

    assert columns == set(), "field columns without 'example'"
    assert communities == set(), "community ids other than 1234"
    assert upper == set(), "upper-case names that are neither fake nor declared"
