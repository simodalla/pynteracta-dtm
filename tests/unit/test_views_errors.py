# SPDX-License-Identifier: Apache-2.0
"""Errori comuni ai comandi ``views`` e richieste ammesse a BigQuery (spec 06)."""

from __future__ import annotations

import google_fakes as gf
import pytest
import requests
from bigquery_fakes import CUSTOM_DATASET, READ_DATASET, FakeObject, FakeQuery
from google.api_core import exceptions as api_exceptions

from pynteracta_dtm import _session_store, auth, views
from pynteracta_dtm.cli._common import (
    EXIT_AUTH,
    EXIT_BIGQUERY,
    EXIT_CONFIG,
    EXIT_DIFFERENCES,
    EXIT_GENERIC,
    EXIT_INVALID_VIEWS,
    EXIT_SUCCESS,
)
from pynteracta_dtm.config import DEFAULT_MAX_BYTES_BILLED

COMMANDS = {
    "pull": ["views", "pull", "--force"],
    "check": ["views", "check"],
    "published": ["views", "check", "--published"],
    "diff": ["views", "diff", "--exit-code"],
}
DRY_RUNS = {"check", "published"}
ERRORS = {
    "denied": api_exceptions.Forbidden("no"),
    "missing": api_exceptions.NotFound("no"),
    "server": api_exceptions.InternalServerError("no"),
    "network": requests.ConnectionError("down"),
}

A = f"SELECT 1 FROM {CUSTOM_DATASET}.example_b"
B = "SELECT 2 AS example_n"


@pytest.fixture(params=sorted(COMMANDS))
def command(request):
    return request.param


@pytest.fixture
def no_client(monkeypatch):
    """I client chiesti: la lista resta vuota se l'errore arriva prima della rete."""
    built = []
    monkeypatch.setattr(auth, "bigquery_client", built.append)
    return built


@pytest.fixture
def repo(views_bigquery, content_repo):
    """Due viste pubblicate con il loro file; la prima usa la seconda."""
    for name, sql in (("example_a", A), ("example_b", B)):
        views_bigquery.add(CUSTOM_DATASET, name, FakeObject(view_query=sql))
        content_repo.write(name, sql)
    return content_repo


def _without(repo, field):
    """Toglie ``field`` dal primo profilo del file, quello corrente."""
    head, name, rest = repo.config.read_text(encoding="utf-8").partition("[profiles.example]\n")
    lines = rest.split("\n")
    lines.remove(next(line for line in lines if line.startswith(field)))
    repo.config.write_text(head + name + "\n".join(lines), encoding="utf-8")


# --- Profilo e cartelle ----------------------------------------------------------------------


@pytest.mark.criterio("06-C12")
@pytest.mark.parametrize("field", ["project", "custom_dataset", "content_dir"])
def test_missing_field_exits_3_before_the_client(content_repo, command, no_client, field):
    _without(content_repo, field)

    result = content_repo.run(*COMMANDS[command])

    assert result.exit_code == EXIT_CONFIG
    assert f"'{field}'" in result.stderr
    assert result.stdout == ""
    assert no_client == []


@pytest.mark.criterio("06-C12")
@pytest.mark.parametrize("kind", ["missing", "file"])
def test_content_dir_that_is_not_a_directory_exits_3(content_repo, command, no_client, kind):
    content_repo.path.rmdir()
    if kind == "file":
        content_repo.path.write_text("x", encoding="utf-8")

    result = content_repo.run(*COMMANDS[command])

    assert result.exit_code == EXIT_CONFIG
    assert "content_dir" in result.stderr
    assert "content init" in result.stderr
    assert no_client == []


@pytest.mark.criterio("06-C12")
def test_views_that_is_a_file_exits_3(content_repo, command, no_client):
    content_repo.views.write_text("x", encoding="utf-8")

    result = content_repo.run(*COMMANDS[command])

    assert result.exit_code == EXIT_CONFIG
    assert "content_dir" in result.stderr
    assert no_client == []


@pytest.mark.criterio("06-C12")
def test_read_dataset_is_not_needed(repo, command):
    _without(repo, "read_dataset")

    assert repo.run(*COMMANDS[command]).exit_code == EXIT_SUCCESS


# --- Sessione --------------------------------------------------------------------------------


@pytest.mark.criterio("06-C12")
@pytest.mark.usefixtures("memory_keychain")
def test_missing_session_exits_4(content_repo, command):
    result = content_repo.run(*COMMANDS[command])

    assert result.exit_code == EXIT_AUTH, result.stderr
    assert "auth login" in result.stderr
    assert result.stdout == ""


@pytest.mark.criterio("06-C12")
@pytest.mark.usefixtures("memory_keychain")
def test_revoked_session_exits_4(content_repo, command, google):
    _session_store.open_store(content_repo.profile()).save(
        _session_store.StoredSession(refresh_token=gf.REFRESH_TOKEN, email=gf.EMAIL, login_at="t"),
        gf.CLIENT_ID,
        gf.CLIENT_SECRET,
    )
    google.post(gf.TOKEN_URL).mock(return_value=gf.error_response("invalid_grant"))

    result = content_repo.run(*COMMANDS[command])

    assert result.exit_code == EXIT_AUTH, result.stderr
    assert "auth login" in result.stderr
    assert result.stdout == ""


# --- BigQuery --------------------------------------------------------------------------------


@pytest.mark.criterio("06-C12")
@pytest.mark.parametrize("error", ERRORS.values(), ids=ERRORS)
@pytest.mark.parametrize("where", [CUSTOM_DATASET, f"{CUSTOM_DATASET}.example_b"])
def test_metadata_error_exits_5_without_partial_results(
    repo, views_bigquery, command, error, where
):
    views_bigquery.errors[where] = error

    result = repo.run(*COMMANDS[command], output="json")

    assert result.exit_code == EXIT_BIGQUERY, result.stderr
    assert where.split(".")[-1] in result.stderr
    assert result.stdout == ""
    assert views_bigquery.methods()[-1] == "close"


@pytest.mark.criterio("06-C12")
@pytest.mark.parametrize("name", ["denied", "server", "network"])
@pytest.mark.parametrize("command", sorted(DRY_RUNS))
def test_dry_run_error_exits_5_without_partial_results(repo, views_bigquery, command, name):
    views_bigquery.query_result = FakeQuery(dry_run_error=ERRORS[name])

    result = repo.run(*COMMANDS[command], output="json")

    assert result.exit_code == EXIT_BIGQUERY, result.stderr
    assert "example_" in result.stderr
    assert result.stdout == ""


# --- Scritture vietate -----------------------------------------------------------------------


@pytest.mark.criterio("06-C13")
@pytest.mark.criterio("06-C05")
def test_only_metadata_and_capped_dry_runs_reach_bigquery(repo, views_bigquery, command):
    views_bigquery.add(CUSTOM_DATASET, "example_new", FakeObject(view_query="SELECT 3"))
    views_bigquery.add(CUSTOM_DATASET, "example_mat", FakeObject(type="MATERIALIZED_VIEW"))
    repo.write("example_b", "SELECT 4 AS example_n")
    repo.write("example_bad", "DROP TABLE example_custom.example_b")

    result = repo.run(*COMMANDS[command])

    expected = {"check": EXIT_INVALID_VIEWS, "diff": EXIT_DIFFERENCES}
    assert result.exit_code == expected.get(command, EXIT_SUCCESS), result.stderr
    assert set(views_bigquery.methods()) <= {"list_tables", "get_table", "dry_run", "close"}
    dry_runs = [call for call in views_bigquery.calls if call.method == "dry_run"]
    assert bool(dry_runs) == (command in DRY_RUNS)
    for call in dry_runs:
        assert call.config.dry_run is True
        assert call.config.maximum_bytes_billed == DEFAULT_MAX_BYTES_BILLED
        assert call.config.destination is None
        assert call.target.lstrip().startswith("SELECT")
    metadata = [c for c in views_bigquery.calls if c.method in {"list_tables", "get_table"}]
    assert metadata
    assert not any(READ_DATASET in str(call.target) for call in metadata)


@pytest.mark.criterio("06-C12")
@pytest.mark.parametrize("command", ["check", "diff"])
def test_views_that_cannot_be_read_is_not_reported_as_a_write(repo, monkeypatch, command):
    def denied(target):
        raise PermissionError(13, "denied", str(target.directory))

    monkeypatch.setattr(views, "_paths", denied)

    result = repo.run(*COMMANDS[command])

    assert result.exit_code == EXIT_GENERIC
    assert result.stderr.startswith("Error: cannot read")
    assert str(repo.views) in result.stderr
