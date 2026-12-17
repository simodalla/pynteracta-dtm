# SPDX-License-Identifier: Apache-2.0
"""Confronto tra file e viste pubblicate: ``views diff`` (spec 06)."""

from __future__ import annotations

import json
import re

import pytest
from bigquery_fakes import CUSTOM_DATASET, FakeObject, table_rows

from pynteracta_dtm import _views, views
from pynteracta_dtm.cli._common import EXIT_DIFFERENCES, EXIT_SUCCESS, EXIT_USAGE
from pynteracta_dtm.exceptions import UnknownViewError

SQL = "SELECT example_id\nFROM example_read.EXAMPLE_TABLE"


def header(description):
    return f'/* pynteracta-dtm\ndescription = "{description}"\n*/\n'


def publish(client, name, sql=SQL, **options):
    client.add(CUSTOM_DATASET, name, FakeObject(view_query=sql, **options))


def by_name(results):
    return {result.name: result for result in results}


@pytest.fixture
def mixed(views_bigquery, content_repo):
    """Un repository con tutti gli esiti possibili."""
    content_repo.write("equal", f"{header('Example')}{SQL};  \r\n\n")
    publish(views_bigquery, "equal", SQL, description="Example")
    content_repo.write("sql", SQL.replace("example_id", "example_name"))
    publish(views_bigquery, "sql")
    content_repo.write("description", f"{header('New')}{SQL}")
    publish(views_bigquery, "description", description="Old")
    content_repo.write("both", f"{header('New')}SELECT 1")
    publish(views_bigquery, "both")
    content_repo.write("new", SQL)
    publish(views_bigquery, "unmanaged")
    content_repo.write("table", SQL)
    views_bigquery.add(CUSTOM_DATASET, "table", FakeObject(type="TABLE"))
    content_repo.write("materialized", SQL)
    views_bigquery.add(CUSTOM_DATASET, "materialized", FakeObject(type="MATERIALIZED_VIEW"))
    content_repo.write("legacy", SQL)
    publish(views_bigquery, "legacy", SQL, legacy=True)
    content_repo.write("invalid", "DROP TABLE example")
    publish(views_bigquery, "invalid")
    content_repo.write("invalid_new", f"/* pynteracta-dtm\nnope\n*/\n{SQL}")
    views_bigquery.add(CUSTOM_DATASET, "other_mat", FakeObject(type="MATERIALIZED_VIEW"))
    views_bigquery.add(CUSTOM_DATASET, "other_table", FakeObject(type="TABLE"))
    publish(views_bigquery, "other_legacy", legacy=True)
    return views_bigquery


# --- Libreria --------------------------------------------------------------------------------


@pytest.mark.criterio("06-C10")
def test_every_outcome(mixed, content_repo):
    results = views.diff_views(content_repo.profile())

    assert [r.name for r in results] == sorted(r.name for r in results)
    assert {r.name: (r.outcome, r.changed) for r in results} == {
        "equal": ("equal", ()),
        "sql": ("different", ("sql",)),
        "description": ("different", ("description",)),
        "both": ("different", ("sql", "description")),
        "new": ("only_in_file", ()),
        "unmanaged": ("unmanaged", ()),
        "table": ("conflict", ()),
        "materialized": ("conflict", ()),
        "legacy": ("conflict", ()),
        "invalid": ("conflict", ()),
        "invalid_new": ("conflict", ()),
    }


@pytest.mark.criterio("06-C10")
def test_conflicts_have_a_reason(mixed, content_repo):
    results = by_name(views.diff_views(content_repo.profile()))

    assert "TABLE" in results["table"].reason
    assert "MATERIALIZED_VIEW" in results["materialized"].reason
    assert "legacy" in results["legacy"].reason
    assert "DROP" in results["invalid"].reason
    assert "TOML" in results["invalid_new"].reason
    assert all(r.reason is None for r in results.values() if r.outcome != "conflict")


@pytest.mark.criterio("06-C10")
def test_unified_difference_goes_from_published_to_file(mixed, content_repo):
    results = by_name(views.diff_views(content_repo.profile()))

    lines = results["sql"].diff.split("\n")
    assert lines[:2] == ["--- published/sql (sql)", "+++ file/sql (sql)"]
    assert "-SELECT example_id" in lines
    assert "+SELECT example_name" in lines
    assert " FROM example_read.EXAMPLE_TABLE" in lines
    assert "-Old" in results["description"].diff
    assert "+New" in results["description"].diff
    assert "(sql)" not in results["description"].diff
    assert "+++ file/both (sql)" in results["both"].diff
    assert "+++ file/both (description)" in results["both"].diff
    assert all(r.diff is None for r in results.values() if r.outcome != "different")


@pytest.mark.criterio("06-C10")
def test_header_in_the_published_sql_leaves_only_the_description(views_bigquery, content_repo):
    content_repo.write("example_a", f"{header('Example')}{SQL}")
    publish(views_bigquery, "example_a", f"{header('Example')}{SQL}")

    (result,) = views.diff_views(content_repo.profile())

    assert (result.outcome, result.changed) == ("different", ("description",))


@pytest.mark.criterio("06-C04")
@pytest.mark.parametrize(
    "sql", [SQL, f"{header('Old')}{SQL}", "SELECT FROM WHERE (", "  SELECT 1\r\n  AS n;\n"]
)
@pytest.mark.parametrize("description", [None, "Example */ with\nlines"])
def test_everything_is_equal_after_a_pull(views_bigquery, content_repo, sql, description):
    publish(views_bigquery, "example_a", sql, description=description)
    views.pull_views(content_repo.profile())

    (result,) = views.diff_views(content_repo.profile())

    assert result.outcome == "equal"


@pytest.mark.criterio("06-C11")
def test_names_limit_the_comparison(mixed, content_repo):
    results = views.diff_views(content_repo.profile(), ["new", "unmanaged", "equal"])

    assert [r.name for r in results] == ["equal", "new", "unmanaged"]


@pytest.mark.criterio("06-C11")
@pytest.mark.parametrize("name", ["missing", "other_table", "other_mat", "other_legacy"])
def test_name_that_is_neither_a_file_nor_a_view(mixed, content_repo, name):
    with pytest.raises(UnknownViewError) as raised:
        views.diff_views(content_repo.profile(), ["equal", name])

    assert raised.value.names == (name,)


@pytest.mark.criterio("06-C10")
def test_empty_dataset_and_missing_directory(views_bigquery, content_repo):
    assert views.diff_views(content_repo.profile()) == []

    content_repo.write("example_a", SQL)

    assert [r.outcome for r in views.diff_views(content_repo.profile())] == ["only_in_file"]


# --- Che cosa è cambiato dall'ultima pubblicazione -------------------------------------------

EDITS = {
    "file": (SQL, "SELECT 2 AS example_n", SQL),
    "published": ("SELECT 2 AS example_n", SQL, SQL),
    "both": ("SELECT 2 AS example_n", "SELECT 3 AS example_n", SQL),
    "unknown": (SQL, "SELECT 2 AS example_n", None),
}
"""Per ogni esito: SQL pubblicato, SQL del file e SQL dell'ultima pubblicazione."""


def marked(sql, description=None):
    return {_views.MARKER_LABEL: _views.fingerprint(sql, description)}


@pytest.mark.criterio("07-C17")
@pytest.mark.parametrize("edited", EDITS)
def test_diff_says_what_changed(views_bigquery, content_repo, edited):
    published, file, last = EDITS[edited]
    publish(views_bigquery, "example_a", published, labels=marked(last) if last else {"other": "x"})
    content_repo.write("example_a", file)

    (result,) = views.diff_views(content_repo.profile())
    shown = content_repo.run("views", "diff")
    (data,) = json.loads(content_repo.run("views", "diff", output="json").stdout)

    assert (result.outcome, result.edited) == ("different", edited)
    assert table_rows(shown.stdout) == [["example_a", "different", "sql", edited, ""]]
    assert data["edited"] == edited
    assert shown.exit_code == EXIT_SUCCESS


@pytest.mark.criterio("07-C17")
def test_description_is_part_of_the_marker(views_bigquery, content_repo):
    publish(views_bigquery, "example_a", SQL, description="By hand", labels=marked(SQL, "Example"))
    content_repo.write("example_a", f"{header('Example')}{SQL}")

    (result,) = views.diff_views(content_repo.profile())

    assert (result.changed, result.edited) == (("description",), "published")


@pytest.mark.criterio("07-C17")
def test_only_different_views_say_what_changed(mixed, content_repo):
    results = views.diff_views(content_repo.profile())

    assert {r.name for r in results if r.edited is not None} == {"sql", "description", "both"}


@pytest.mark.criterio("07-C17")
def test_fingerprint_follows_the_rule_of_equal_texts():
    first = _views.fingerprint("SELECT 1  \r\nAS n\n\n", "Example ")

    assert first == _views.fingerprint("\nSELECT 1\nAS n", "Example")
    assert _views.fingerprint(SQL, None) == _views.fingerprint(SQL, "")
    different = {
        first,
        _views.fingerprint("SELECT 1\n  AS n", "Example"),
        _views.fingerprint("SELECT 1\nAS n", None),
        _views.fingerprint("", "SELECT 1\nAS n"),
    }
    assert len(different) == 4  # noqa: PLR2004
    assert re.fullmatch(r"[a-z0-9-]{1,63}", first)


@pytest.mark.criterio("07-C17")
@pytest.mark.parametrize(
    ("change", "state"),
    [
        (lambda marker: marker, "managed"),
        (lambda marker: marker.replace("v1-", "v2-"), "edited"),
        (lambda marker: marker[:-1], "edited"),
        (lambda _: "", "edited"),
        (lambda _: None, "unmarked"),
    ],
    ids=["same", "version", "short", "empty", "missing"],
)
def test_marker_that_is_not_recognised_never_matches(change, state):
    marker = change(_views.fingerprint(SQL, None))

    assert _views.marker_state(_views.Published(SQL, None, False, marker)) == state


# --- CLI -------------------------------------------------------------------------------------


@pytest.mark.criterio("06-C10")
def test_cli_diff_shows_outcomes_and_differences(mixed, content_repo):
    result = content_repo.run("views", "diff", "sql", "equal", "both")

    assert result.exit_code == EXIT_SUCCESS, result.stderr
    assert table_rows(result.stdout) == [
        ["both", "different", "sql, description", "unknown", ""],
        ["equal", "equal", "", "", ""],
        ["sql", "different", "sql", "unknown", ""],
    ]
    lines = result.stdout.splitlines()
    assert "-SELECT example_id" in lines
    assert "+SELECT example_name" in lines
    assert lines.count("--- published/both (description)") == 1


@pytest.mark.criterio("06-C10")
def test_cli_diff_prints_the_sql_as_it_is(views_bigquery, content_repo):
    content_repo.write("example_a", "SELECT '[/b]' AS example_x")
    publish(views_bigquery, "example_a", "SELECT '[bold]' AS example_x")

    result = content_repo.run("views", "diff")

    assert "+SELECT '[/b]' AS example_x" in result.stdout
    assert "-SELECT '[bold]' AS example_x" in result.stdout


@pytest.mark.criterio("06-C11")
@pytest.mark.parametrize("name", ["sql", "new", "unmanaged", "table"])
def test_cli_diff_exit_code(mixed, content_repo, name):
    plain = content_repo.run("views", "diff", name)
    asked = content_repo.run("views", "diff", "equal", name, "--exit-code")
    same = content_repo.run("views", "diff", "equal", "--exit-code")

    assert (plain.exit_code, asked.exit_code, same.exit_code) == (
        EXIT_SUCCESS,
        EXIT_DIFFERENCES,
        EXIT_SUCCESS,
    )
    assert name in asked.stdout


@pytest.mark.criterio("06-C11")
def test_cli_diff_of_an_unknown_name(mixed, content_repo):
    result = content_repo.run("views", "diff", "missing", "--exit-code")

    assert result.exit_code == EXIT_USAGE
    assert "missing" in result.stderr
    assert result.stdout == ""
