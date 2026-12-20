# SPDX-License-Identifier: Apache-2.0
"""I comandi ``export check`` ed ``export run``: uscite, tabelle, JSON e codici (spec 09)."""

from __future__ import annotations

import json

import pytest
import requests
from bigquery_fakes import CUSTOM_DATASET, table_rows
from exports_helpers import CSV, declaration, dry_runs, jobs, refuse, view_source
from google.api_core import exceptions as api_exceptions
from tables_helpers import ESTIMATE, SOURCE, SOURCE_SQL

from pynteracta_dtm import auth
from pynteracta_dtm.cli._common import (
    EXIT_AUTH,
    EXIT_BIGQUERY,
    EXIT_CONFIG,
    EXIT_INVALID_VIEWS,
    EXIT_SUCCESS,
    EXIT_USAGE,
)

CHECK = ("export", "check")
LIMIT = 500


@pytest.fixture
def repo(content_repo, exports_bigquery, clock):
    view_source(content_repo, exports_bigquery)
    return content_repo


@pytest.fixture
def no_client(monkeypatch):
    """I client chiesti: la lista resta vuota se l'uscita arriva prima della rete."""
    built = []
    monkeypatch.setattr(auth, "bigquery_client", built.append)
    return built


def _without(repo, field):
    """Toglie ``field`` dal primo profilo del file, quello corrente."""
    head, name, rest = repo.config.read_text(encoding="utf-8").partition("[profiles.example]\n")
    lines = rest.split("\n")
    lines.remove(next(line for line in lines if line.startswith(field)))
    repo.config.write_text(head + name + "\n".join(lines), encoding="utf-8")


def named(stdout):
    """Le righe di una tabella che cominciano una voce (le altre continuano una cella)."""
    return [row for row in table_rows(stdout) if row[0]]


# --- export check ----------------------------------------------------------------------------


@pytest.mark.criterio("09-C05")
def test_check_of_valid_declarations_exits_0(repo, exports_bigquery):
    repo.write_export("example_e", CSV)

    result = repo.run(*CHECK)

    assert result.exit_code == EXIT_SUCCESS, result.stderr
    limit = str(repo.profile().settings.max_bytes_billed)
    assert table_rows(result.stdout) == [["example_e", "valid", str(ESTIMATE), limit, ""]]
    assert result.stderr == ""
    assert jobs(exports_bigquery) == []
    assert exports_bigquery.forbidden == []


@pytest.mark.criterio("09-C05")
def test_check_exits_7_and_shows_every_export(repo, exports_bigquery):
    repo.write_export("example_a", "source = ")
    repo.write_export("example_b", CSV)
    repo.write_export("example_c", declaration("example_missing"))
    repo.write_export("example_d", declaration(fmt="xml"))

    result = repo.run(*CHECK)

    assert result.exit_code == EXIT_INVALID_VIEWS
    assert [row[:2] for row in named(result.stdout)] == [
        ["example_a", "invalid"],
        ["example_b", "valid"],
        ["example_c", "invalid"],
        ["example_d", "invalid"],
    ]
    assert "example_missing" in result.stdout
    assert jobs(exports_bigquery) == []


@pytest.mark.criterio("09-C05")
def test_check_of_a_refused_dry_run_exits_7(repo, exports_bigquery):
    refuse(exports_bigquery)
    repo.write_export("example_e", CSV)

    result = repo.run(*CHECK, output="json")

    assert result.exit_code == EXIT_INVALID_VIEWS
    (item,) = json.loads(result.stdout)["exports"]
    assert (item["name"], item["outcome"]) == ("example_e", "invalid")
    assert item["reason"]


@pytest.mark.criterio("09-C06")
def test_check_of_two_exports_of_the_same_file(repo, exports_bigquery):
    repo.write_export("example_e", CSV + "dated = true\n")
    repo.write_export("example_e_2026-12-18", CSV)

    both = repo.run(*CHECK, output="json")
    alone = repo.run(*CHECK, "example_e", output="json")

    assert both.exit_code == EXIT_INVALID_VIEWS
    first, second = json.loads(both.stdout)["exports"]
    assert (first["outcome"], second["outcome"]) == ("invalid", "invalid")
    assert "'example_e_2026-12-18'" in first["reason"]
    assert "'example_e'" in second["reason"]
    assert alone.exit_code == EXIT_SUCCESS
    assert json.loads(alone.stdout)["exports"][0]["outcome"] == "valid"


@pytest.mark.criterio("09-C19")
def test_check_as_json_is_one_object(repo):
    repo.write_export("example_b", CSV)
    repo.write_export("example_a", "source = ")

    result = repo.run(*CHECK, output="json")

    assert result.exit_code == EXIT_INVALID_VIEWS
    data = json.loads(result.stdout)
    assert list(data) == ["exports"]
    assert [(item["name"], item["outcome"]) for item in data["exports"]] == [
        ("example_a", "invalid"),
        ("example_b", "valid"),
    ]
    assert all(list(item) == ["name", "outcome", "reason", "warnings"] for item in data["exports"])


@pytest.mark.criterio("09-C08")
def test_check_warns_on_stderr_and_exits_0_over_the_limit(repo):
    repo.write_export("example_e", declaration(max_bytes_billed=999_999_999_999_999))

    result = repo.run("--max-bytes-billed", str(LIMIT), *CHECK, output="json")

    assert result.exit_code == EXIT_SUCCESS
    assert "Warning: 'example_e': the estimate (1000 bytes) is over the limit" in result.stderr
    assert "higher than the limit of the profile" in result.stderr
    (item,) = json.loads(result.stdout)["exports"]
    assert item["outcome"] == "valid"
    assert len(item["warnings"]) == 2  # noqa: PLR2004


@pytest.mark.criterio("09-C08")
def test_check_uses_the_lower_declared_limit(repo, exports_bigquery):
    repo.write_export("example_e", declaration(max_bytes_billed=LIMIT))

    result = repo.run(*CHECK)

    assert result.exit_code == EXIT_SUCCESS
    assert named(result.stdout)[0][2:4] == [str(ESTIMATE), str(LIMIT)]
    assert [call.config.maximum_bytes_billed for call in dry_runs(exports_bigquery)] == [LIMIT]
    assert "Warning: 'example_e': the estimate" in result.stderr


@pytest.mark.criterio("09-C12")
def test_check_works_without_an_export_dir(repo):
    repo.write_export("example_e", CSV)
    assert repo.profile().settings.export_dir is None

    result = repo.run(*CHECK)

    assert result.exit_code == EXIT_SUCCESS


@pytest.mark.criterio("09-C21")
@pytest.mark.parametrize("state", ["missing", "empty"])
def test_check_without_declarations_exits_0(repo, exports_bigquery, state):
    if state == "empty":
        repo.exports.mkdir()

    table = repo.run(*CHECK)
    as_json = repo.run(*CHECK, output="json")

    assert (table.exit_code, as_json.exit_code) == (EXIT_SUCCESS, EXIT_SUCCESS)
    assert json.loads(as_json.stdout) == {"exports": []}
    assert exports_bigquery.built == 0


@pytest.mark.criterio("09-C21")
def test_check_of_an_unknown_name_exits_2(repo, exports_bigquery):
    repo.write_export("example_e", CSV)

    result = repo.run(*CHECK, "example_x")

    assert result.exit_code == EXIT_USAGE
    assert "example_x" in result.stderr
    assert result.stdout == ""
    assert exports_bigquery.built == 0


@pytest.mark.criterio("09-C21")
@pytest.mark.parametrize("field", ["project", "custom_dataset", "content_dir"])
def test_check_without_a_field_exits_3(repo, no_client, field):
    repo.write_export("example_e", CSV)
    _without(repo, field)

    result = repo.run(*CHECK)

    assert result.exit_code == EXIT_CONFIG
    assert f"'{field}'" in result.stderr
    assert no_client == []


@pytest.mark.criterio("09-C21")
@pytest.mark.parametrize(("fmt", "library"), [("parquet", "pyarrow"), ("yaml", "ruamel.yaml")])
def test_check_without_the_library_of_a_format_exits_3(repo, no_client, no_extra, fmt, library):
    repo.write_export("example_a", CSV)
    repo.write_export("example_b", declaration(fmt=fmt))
    no_extra(library)

    result = repo.run(*CHECK)

    assert result.exit_code == EXIT_CONFIG
    assert f"pip install 'pynteracta-dtm[{fmt}]'" in result.stderr
    assert result.stdout == ""
    assert no_client == []


@pytest.mark.criterio("09-C21")
@pytest.mark.usefixtures("memory_keychain")
def test_check_without_a_session_exits_4(content_repo):
    content_repo.write(SOURCE, SOURCE_SQL)
    content_repo.write_export("example_e", CSV)

    result = content_repo.run(*CHECK)

    assert result.exit_code == EXIT_AUTH, result.stderr
    assert "auth login" in result.stderr
    assert result.stdout == ""


@pytest.mark.criterio("09-C21")
@pytest.mark.parametrize(
    "error",
    [api_exceptions.InternalServerError("no"), requests.ConnectionError("down")],
    ids=["server", "network"],
)
def test_check_with_a_bigquery_error_exits_5(repo, exports_bigquery, error):
    repo.write_export("example_e", CSV)
    exports_bigquery.errors[CUSTOM_DATASET] = error

    result = repo.run(*CHECK, output="json")

    assert result.exit_code == EXIT_BIGQUERY, result.stderr
    assert result.stdout == ""
    assert jobs(exports_bigquery) == []


@pytest.mark.criterio("09-C21")
def test_the_export_group_lists_its_commands(repo):
    result = repo.run("export", "--help")

    assert result.exit_code == EXIT_SUCCESS
    assert "check" in result.stdout
    assert "exports/" in result.stdout
