# SPDX-License-Identifier: Apache-2.0
"""Controllo delle viste con la prova a secco: ``views check`` (spec 06)."""

from __future__ import annotations

import json

import pytest
from bigquery_fakes import CUSTOM_DATASET, PROJECT, FakeObject, FakeQuery, table_rows
from google.api_core import exceptions as api_exceptions

from pynteracta_dtm import views
from pynteracta_dtm.cli._common import EXIT_INVALID_VIEWS, EXIT_SUCCESS, EXIT_USAGE
from pynteracta_dtm.config import DEFAULT_MAX_BYTES_BILLED
from pynteracta_dtm.exceptions import BigQueryError, UnknownViewError

SQL = "SELECT example_id FROM example_read.EXAMPLE_TABLE"
REASON = "Unrecognized name: example_old; Did you mean example_new? at [1:8]"
ESTIMATE = 1_000
LIMIT = 10


def refused(message=REASON, kind=api_exceptions.BadRequest, reason="invalidQuery"):
    """Una prova a secco rifiutata da BigQuery."""
    error = kind(message, errors=[{"reason": reason, "message": message}])
    return FakeQuery(dry_run_error=error)


def by_name(results):
    return {result.name: result for result in results}


def dry_runs(client):
    return [call for call in client.calls if call.method == "dry_run"]


# --- Libreria: file --------------------------------------------------------------------------


@pytest.mark.criterio("06-C06")
@pytest.mark.parametrize(
    ("name", "text", "reason"),
    [
        ("example_bad", "DELETE FROM example_custom.example_t WHERE TRUE", "DELETE"),
        ("example_bad", "SELECT 1; SELECT 2", "more than one"),
        ("example_bad", "", "no statement"),
        ("example_bad", "SELEC 1", "parsed"),
        ("example_bad", f"/* pynteracta-dtm\nnope\n*/\n{SQL}", "TOML"),
        ("example_bad", f'/* pynteracta-dtm\ntitle = "x"\n*/\n{SQL}', "description"),
        ("example_bad", f"/* pynteracta-dtm\ndescription = 1\n*/\n{SQL}", "text"),
        ("example_bad", f"/* pynteracta-dtm\n{SQL}", "closed"),
        ("example.bad", SQL, "name"),
    ],
    ids=["write", "two", "empty", "syntax", "toml", "key", "type", "unclosed", "name"],
)
def test_file_refused_by_the_local_check(views_bigquery, content_repo, name, text, reason):
    content_repo.write(name, text)
    content_repo.write("example_good", SQL)

    results = by_name(views.check_views(content_repo.profile()))

    bad = results[name]
    assert (bad.outcome, bad.step, bad.estimated_bytes) == ("invalid", "local", None)
    assert reason in bad.reason
    assert results["example_good"].outcome == "valid"
    assert [call.target for call in dry_runs(views_bigquery)] == [SQL]


@pytest.mark.criterio("06-C06")
def test_other_files_and_folders_are_ignored(views_bigquery, content_repo):
    content_repo.write("example_a", f"-- Example comment\n{SQL}")
    (content_repo.views / "notes.md").write_text("notes", encoding="utf-8")
    (content_repo.views / "old").mkdir()
    (content_repo.views / "old" / "example_b.sql").write_text("DROP", encoding="utf-8")
    (content_repo.views / "folder.sql").mkdir()

    results = views.check_views(content_repo.profile())

    assert [(r.name, r.outcome) for r in results] == [("example_a", "valid")]


@pytest.mark.criterio("06-C06")
def test_missing_views_directory_is_empty(views_bigquery, content_repo):
    assert views.check_views(content_repo.profile()) == []


@pytest.mark.criterio("06-C07")
def test_dry_run_has_the_cap_and_no_default_dataset(views_bigquery, content_repo):
    content_repo.write("example_a", f"{SQL};\n")

    (result,) = views.check_views(content_repo.profile())

    assert (result.outcome, result.step, result.reason) == ("valid", None, None)
    assert (result.estimated_bytes, result.over_limit) == (ESTIMATE, False)
    (call,) = dry_runs(views_bigquery)
    assert call.target == SQL
    assert call.config.dry_run is True
    assert call.config.default_dataset is None
    assert call.config.maximum_bytes_billed == DEFAULT_MAX_BYTES_BILLED
    assert call.config.destination is None
    assert call.retry is not None
    assert views_bigquery.methods()[-1] == "close"


@pytest.mark.criterio("06-C07")
def test_positions_given_by_bigquery_are_those_of_the_file(views_bigquery, content_repo):
    text = f'/* pynteracta-dtm\ndescription = "Example"\n*/\n\n{SQL}\n'
    content_repo.write("example_a", text)

    views.check_views(content_repo.profile())

    (call,) = dry_runs(views_bigquery)
    sent = call.target.rstrip().split("\n")
    assert sent == ["", "", "", "", SQL]
    assert text.split("\n")[len(sent) - 1] == SQL


@pytest.mark.criterio("06-C07")
@pytest.mark.parametrize("kind", [api_exceptions.BadRequest, api_exceptions.NotFound])
def test_view_refused_by_bigquery_does_not_stop_the_others(views_bigquery, content_repo, kind):
    content_repo.write("example_a", "SELECT example_old FROM example_read.T")
    content_repo.write("example_b", SQL)
    views_bigquery.dry_runs["example_old"] = refused(kind=kind)

    results = by_name(views.check_views(content_repo.profile()))

    bad = results["example_a"]
    assert (bad.outcome, bad.step, bad.reason) == ("invalid", "dry_run", REASON)
    assert bad.estimated_bytes is None
    assert results["example_b"].outcome == "valid"


@pytest.mark.criterio("06-C07")
def test_statement_that_bigquery_does_not_call_a_read_is_invalid(views_bigquery, content_repo):
    content_repo.write("example_a", SQL)
    views_bigquery.query_result.statement_type = "SCRIPT"

    (result,) = views.check_views(content_repo.profile())

    assert (result.outcome, result.step) == ("invalid", "dry_run")
    assert "SCRIPT" in result.reason


@pytest.mark.criterio("06-C07")
def test_estimate_over_the_cap_is_only_reported(views_bigquery, content_repo):
    content_repo.write("example_a", SQL)

    (result,) = views.check_views(content_repo.profile(max_bytes_billed=LIMIT))

    assert (result.outcome, result.estimated_bytes, result.over_limit) == ("valid", ESTIMATE, True)


@pytest.mark.criterio("06-C07")
@pytest.mark.parametrize("kind", [api_exceptions.BadRequest, api_exceptions.Forbidden])
def test_dry_run_refused_for_the_cap_is_a_valid_view(views_bigquery, content_repo, kind):
    content_repo.write("example_a", SQL)
    views_bigquery.query_result = refused("limit", kind, "bytesBilledLimitExceeded")

    (result,) = views.check_views(content_repo.profile())

    assert (result.outcome, result.estimated_bytes, result.over_limit) == ("valid", None, True)


@pytest.mark.criterio("06-C12")
@pytest.mark.parametrize(
    "error", [api_exceptions.Forbidden("no"), ConnectionError("down")], ids=["denied", "network"]
)
def test_other_errors_name_the_view(views_bigquery, content_repo, error):
    content_repo.write("example_a", SQL)
    views_bigquery.query_result = FakeQuery(dry_run_error=error)

    with pytest.raises(BigQueryError, match="example_a"):
        views.check_views(content_repo.profile())

    assert views_bigquery.methods()[-1] == "close"


@pytest.mark.criterio("06-C07")
def test_names_limit_the_check(views_bigquery, content_repo):
    content_repo.write("example_a", SQL)
    content_repo.write("example_b", "SELECT 2 AS example_n")

    results = views.check_views(content_repo.profile(), ["example_b", "example_b"])

    assert [r.name for r in results] == ["example_b"]
    assert len(dry_runs(views_bigquery)) == 1


@pytest.mark.criterio("07-C14")
def test_metadata_requests_of_the_check(views_bigquery, content_repo):
    """I metadati di ogni vista pubblicata che ha un file servono per confrontare le colonne."""
    texts = {"example_a": f"SELECT 1 FROM {CUSTOM_DATASET}.example_b", "example_b": SQL}
    for name, sql in {**texts, "example_c": SQL}.items():
        views_bigquery.add(CUSTOM_DATASET, name, FakeObject(view_query=sql))
        content_repo.write(name, sql)

    views.check_views(content_repo.profile())

    read = [call.target for call in views_bigquery.calls if call.method == "get_table"]
    assert sorted(read) == [f"{CUSTOM_DATASET}.{name}" for name in (*texts, "example_c")]


@pytest.mark.criterio("06-C07")
def test_name_without_a_file_is_an_error_before_any_request(views_bigquery, content_repo):
    content_repo.write("example_a", SQL)

    with pytest.raises(UnknownViewError, match="missing") as raised:
        views.check_views(content_repo.profile(), ["example_a", "missing"])

    assert raised.value.names == ("missing",)
    assert views_bigquery.built == 0


@pytest.mark.criterio("06-C12")
def test_denied_dataset_is_an_error_even_without_files(views_bigquery, content_repo):
    views_bigquery.errors[CUSTOM_DATASET] = api_exceptions.Forbidden("no")

    with pytest.raises(BigQueryError, match=PROJECT):
        views.check_views(content_repo.profile())


# --- Libreria: viste pubblicate --------------------------------------------------------------


def published_read(name):
    return f"SELECT * FROM `{PROJECT}`.`{CUSTOM_DATASET}`.`{name}`"


@pytest.fixture
def published(views_bigquery, content_repo):
    """Tre viste pubblicate, di cui una legacy, altri oggetti e solo file non validi."""
    for name in ("example_a", "example_b"):
        views_bigquery.add(CUSTOM_DATASET, name, FakeObject(view_query=SQL))
    views_bigquery.add(CUSTOM_DATASET, "example_old", FakeObject(view_query="x", legacy=True))
    views_bigquery.add(CUSTOM_DATASET, "example_mat", FakeObject(type="MATERIALIZED_VIEW"))
    views_bigquery.add(CUSTOM_DATASET, "example_table", FakeObject(type="TABLE"))
    content_repo.write("example_a", "DROP TABLE x")
    content_repo.write("example_only_file", "not sql")
    return views_bigquery


@pytest.mark.criterio("06-C08")
def test_published_views_are_read_and_files_are_not(published, content_repo):
    results = views.check_views(content_repo.profile(), published=True)

    assert [(r.name, r.outcome) for r in results] == [
        ("example_a", "valid"),
        ("example_b", "valid"),
    ]
    assert [r.estimated_bytes for r in results] == [ESTIMATE, ESTIMATE]
    calls = dry_runs(published)
    assert [call.target for call in calls] == [
        published_read("example_a"),
        published_read("example_b"),
    ]
    assert all(c.config.maximum_bytes_billed == DEFAULT_MAX_BYTES_BILLED for c in calls)
    assert all(c.config.default_dataset is None for c in calls)


@pytest.mark.criterio("06-C08")
def test_published_view_that_no_longer_works(published, content_repo):
    published.dry_runs["example_a"] = refused()

    results = by_name(views.check_views(content_repo.profile(), published=True))

    assert (results["example_a"].step, results["example_a"].reason) == ("dry_run", REASON)
    assert results["example_b"].outcome == "valid"


@pytest.mark.criterio("06-C08")
def test_published_names(published, content_repo):
    results = views.check_views(content_repo.profile(), ["example_b"], published=True)

    assert [r.name for r in results] == ["example_b"]
    assert len(dry_runs(published)) == 1


@pytest.mark.criterio("06-C08")
@pytest.mark.parametrize(
    "name", ["example_only_file", "example_table", "example_mat", "example_old"]
)
def test_name_that_is_not_a_published_standard_view(published, content_repo, name):
    with pytest.raises(UnknownViewError) as raised:
        views.check_views(content_repo.profile(), ["example_a", name], published=True)

    assert raised.value.names == (name,)
    assert dry_runs(published) == []


# --- CLI -------------------------------------------------------------------------------------


@pytest.mark.criterio("06-C07")
def test_cli_check_of_valid_views(views_bigquery, content_repo):
    content_repo.write("example_a", SQL)

    result = content_repo.run("views", "check")

    assert result.exit_code == EXIT_SUCCESS, result.stderr
    assert table_rows(result.stdout) == [["example_a", "valid", "", "1000 B", "", ""]]
    assert result.stderr == ""


@pytest.mark.criterio("06-C06")
@pytest.mark.criterio("06-C07")
def test_cli_check_exits_with_7_and_reports_every_view(views_bigquery, content_repo):
    content_repo.write("example_a", "DROP TABLE x")
    content_repo.write("example_b", "SELECT example_old FROM example_read.T")
    content_repo.write("example_c", SQL)
    views_bigquery.dry_runs["example_old"] = refused("No [/b] and [x] here")

    result = content_repo.run("views", "check")

    assert result.exit_code == EXIT_INVALID_VIEWS
    rows = table_rows(result.stdout)
    assert [row[:3] for row in rows if row[0]] == [
        ["example_a", "invalid", "local"],
        ["example_b", "invalid", "dry_run"],
        ["example_c", "valid", ""],
    ]
    assert "No [/b] and [x] here" in " ".join(row[-1] for row in rows)


@pytest.mark.criterio("06-C09")
def test_cli_check_of_a_valid_view_that_depends_on_an_invalid_one(views_bigquery, content_repo):
    content_repo.write("example_a", f"SELECT 1 FROM {CUSTOM_DATASET}.example_c")
    content_repo.write("example_c", "DROP TABLE x")

    result = content_repo.run("views", "check", "example_a")

    assert result.exit_code == EXIT_SUCCESS
    assert table_rows(result.stdout)[0][4] == "example_c"
    assert "Warning: 'example_a': it depends on 'example_c'" not in result.stderr


@pytest.mark.criterio("06-C09")
def test_cli_check_prints_the_warnings(views_bigquery, content_repo):
    content_repo.write("example_a", f"SELECT 1 FROM {CUSTOM_DATASET}.example_c")
    content_repo.write("example_c", SQL)

    result = content_repo.run("views", "check", output="json")

    shown = {item["name"]: item for item in json.loads(result.stdout)}
    (warning,) = shown["example_a"]["warnings"]
    assert "not published" in warning
    assert f"Warning: 'example_a': {warning}" in result.stderr


@pytest.mark.criterio("06-C07")
@pytest.mark.criterio("12-C12")
def test_cli_check_reports_the_estimate_over_the_cap(views_bigquery, content_repo):
    content_repo.write("example_a", SQL)

    result = content_repo.run("--max-bytes-billed", str(LIMIT), "views", "check")

    assert result.exit_code == EXIT_SUCCESS
    assert table_rows(result.stdout)[0][3] == "1000 B (over limit)"
    assert "max_bytes_billed" in result.stderr


@pytest.mark.criterio("06-C08")
def test_cli_check_of_published_views(published, content_repo):
    good = content_repo.run("views", "check", "--published")
    published.dry_runs["example_a"] = refused()
    bad = content_repo.run("views", "check", "--published")
    unknown = content_repo.run("views", "check", "--published", "example_old")

    assert good.exit_code == EXIT_SUCCESS
    assert bad.exit_code == EXIT_INVALID_VIEWS
    assert unknown.exit_code == EXIT_USAGE
    assert unknown.stdout == ""
