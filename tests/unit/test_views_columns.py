# SPDX-License-Identifier: Apache-2.0
"""Colonne che cambiano rispetto alla vista pubblicata e colonne senza nome (spec 07)."""

from __future__ import annotations

import json

import pytest
from bigquery_fakes import CUSTOM_DATASET, FakeObject, FakeQuery, column
from google.api_core import exceptions as api_exceptions

from pynteracta_dtm import views
from pynteracta_dtm.cli._common import EXIT_INVALID_VIEWS, EXIT_SUCCESS
from pynteracta_dtm.exceptions import BigQueryError

SQL = "SELECT example_id FROM example_read.EXAMPLE_TABLE"
OTHER = "SELECT example_id, 1 AS example_n FROM example_read.EXAMPLE_TABLE"
PREFIX = "its columns differ from those of the published view: "


def dry_runs(client):
    return [call for call in client.calls if call.method == "dry_run"]


def record(name, *fields, mode="NULLABLE", kind="RECORD"):
    return column(name, kind, mode, fields=list(fields))


@pytest.fixture
def check(views_bigquery, content_repo):
    """Controlla un file pubblicato con le colonne ``before``; ora la prova a secco dà ``after``."""

    def _check(before, after, *, sql=OTHER, **options):
        views_bigquery.add(
            CUSTOM_DATASET, "example_a", FakeObject(view_query=SQL, columns=before, **options)
        )
        views_bigquery.query_result = FakeQuery(columns=after)
        content_repo.write("example_a", sql)
        (result,) = views.check_views(content_repo.profile())
        return result

    return _check


# --- Colonne che cambiano --------------------------------------------------------------------


@pytest.mark.criterio("07-C14")
@pytest.mark.parametrize(
    ("before", "after", "text"),
    [
        ([column("example_a"), column("example_b")], [column("example_a")], "removed 'example_b'"),
        ([column("example_a")], [column("example_a"), column("example_b")], "added 'example_b'"),
        (
            [column("example_a", "INTEGER")],
            [column("example_a", "STRING")],
            "type changed 'example_a' (INTEGER to STRING)",
        ),
        (
            [column("example_a", "INTEGER")],
            [column("example_a", "INTEGER", "REPEATED")],
            "type changed 'example_a' (INTEGER to ARRAY<INTEGER>)",
        ),
        (
            [column("example_old"), column("example_b", "DATE")],
            [column("example_new"), column("example_b", "TIMESTAMP")],
            "removed 'example_old'; added 'example_new'; "
            "type changed 'example_b' (DATE to TIMESTAMP)",
        ),
        (
            [record("example_s", column("example_a", "INTEGER"), column("example_b"))],
            [record("example_s", column("example_a", "STRING"), column("example_c"))],
            "removed 'example_s.example_b'; added 'example_s.example_c'; "
            "type changed 'example_s.example_a' (INTEGER to STRING)",
        ),
        (
            [column("example_a"), record("example_s", record("example_t", column("example_b")))],
            [column("example_a")],
            "removed 'example_s'",
        ),
        (
            [record("example_s", column("example_a"))],
            [column("example_s")],
            "type changed 'example_s' (RECORD to STRING)",
        ),
    ],
    ids=["removed", "added", "type", "repeated", "all", "nested", "root-only", "struct-to-scalar"],
)
def test_changed_columns_are_a_warning(check, before, after, text):
    result = check(before, after)

    assert (result.outcome, result.warnings) == ("valid", (PREFIX + text,))


@pytest.mark.criterio("07-C14")
@pytest.mark.parametrize(
    ("before", "after"),
    [
        ([column("example_a"), column("example_b")], [column("example_b"), column("example_a")]),
        ([column("example_a")], [column("EXAMPLE_A")]),
        (
            [column("a", "INTEGER"), column("b", "FLOAT"), column("c", "BOOLEAN"), record("d")],
            [column("a", "INT64"), column("b", "FLOAT64"), column("c", "BOOL"), record("d")],
        ),
        ([record("example_s", column("a"))], [record("example_s", column("A"), kind="STRUCT")]),
        ([], [column("example_a")]),
    ],
    ids=["order", "case", "synonyms", "nested-case", "no-published-schema"],
)
def test_other_differences_are_not_a_warning(check, before, after):
    assert check(before, after).warnings == ()


@pytest.mark.criterio("07-C14")
def test_same_sql_with_new_columns_is_a_warning(check):
    result = check([column("example_a")], [column("example_b")], sql=SQL)

    assert result.warnings == (f"{PREFIX}removed 'example_a'; added 'example_b'",)


@pytest.mark.criterio("07-C14")
def test_legacy_view_is_not_compared(check):
    assert check([column("example_a")], [column("example_b")], legacy=True).warnings == ()


@pytest.mark.criterio("07-C14")
def test_published_check_does_not_compare_columns(check, content_repo):
    check([column("example_a")], [column("example_b")])

    (result,) = views.check_views(content_repo.profile(), published=True)

    assert (result.outcome, result.warnings) == ("valid", ())


@pytest.mark.criterio("07-C14")
def test_cli_warns_and_keeps_the_exit_code(check, content_repo):
    check([column("example_a")], [column("example_b")])

    result = content_repo.run("views", "check", output="json")

    text = f"{PREFIX}removed 'example_a'; added 'example_b'"
    assert result.exit_code == EXIT_SUCCESS
    assert f"Warning: 'example_a': {text}" in result.stderr
    assert json.loads(result.stdout)[0]["warnings"] == [text]


# --- Colonne senza nome ----------------------------------------------------------------------


def refused(message, kind=api_exceptions.BadRequest, reason="invalidQuery"):
    return FakeQuery(dry_run_error=kind(message, errors=[{"reason": reason, "message": message}]))


@pytest.fixture
def unnamed(views_bigquery, content_repo):
    """Controlla un file con le colonne date; ``missing`` sono quelle senza nome."""

    def _check(columns, missing=()):
        for name in missing:
            views_bigquery.dry_runs[f"checked.`{name}`"] = refused(
                f"Name {name} not found inside checked at [1:16]"
            )
        views_bigquery.query_result = FakeQuery(columns=[column(name) for name in columns])
        content_repo.write("example_a", SQL)
        (result,) = views.check_views(content_repo.profile())
        return result

    return _check


@pytest.mark.criterio("07-C15")
@pytest.mark.parametrize(
    ("columns", "missing", "shown"),
    [
        (["f0_"], ["f0_"], "column 1 has no name"),
        (["example_a", "f0_", "f1_"], ["f0_", "f1_"], "columns 2, 3 have no name"),
        (["f0_", "f1_"], ["f1_"], "column 2 has no name"),
    ],
    ids=["one", "more", "with-an-alias"],
)
def test_column_without_a_name_makes_the_view_invalid(unnamed, columns, missing, shown):
    result = unnamed(columns, missing)

    assert (result.outcome, result.step) == ("invalid", "dry_run")
    assert result.reason == f"{shown}: give every column of a view a name with an alias"


@pytest.mark.criterio("07-C15")
def test_explicit_name_like_an_automatic_one_is_valid(unnamed, views_bigquery):
    assert unnamed(["f0_", "example_a"]).outcome == "valid"

    first, second = dry_runs(views_bigquery)
    assert second.target == f"SELECT checked.`f0_` FROM (\n{SQL}\n) AS checked"
    assert second.config.maximum_bytes_billed == first.config.maximum_bytes_billed
    assert second.config.dry_run is True


@pytest.mark.criterio("07-C15")
def test_no_second_dry_run_without_suspect_names(unnamed, views_bigquery):
    assert unnamed(["f_", "f0", "example_f0_", "xf0_"]).outcome == "valid"
    assert len(dry_runs(views_bigquery)) == 1


@pytest.mark.criterio("07-C15")
def test_nested_columns_without_a_name_are_allowed(views_bigquery, content_repo):
    views_bigquery.query_result = FakeQuery(columns=[record("example_s", column("f0_"))])
    content_repo.write("example_a", SQL)

    (result,) = views.check_views(content_repo.profile())

    assert result.outcome == "valid"


@pytest.mark.criterio("07-C15")
def test_other_errors_of_the_second_dry_run_are_errors(unnamed, views_bigquery):
    views_bigquery.dry_runs["checked.`f0_`"] = refused("down", api_exceptions.ServiceUnavailable)

    with pytest.raises(BigQueryError, match="example_a"):
        unnamed(["f0_"])


@pytest.mark.criterio("07-C15")
def test_published_check_and_query_are_unchanged(reading_bigquery, content_repo):
    reading_bigquery.add(CUSTOM_DATASET, "example_a", FakeObject(view_query=SQL))
    reading_bigquery.query_result = FakeQuery(columns=[column("f0_")], rows=[{"f0_": "1"}])

    published = content_repo.run("views", "check", "--published")
    query = content_repo.run("query", SQL)

    assert published.exit_code == EXIT_SUCCESS, published.stderr
    assert query.exit_code == EXIT_SUCCESS, query.stderr
    assert "f0_" in query.stdout
    assert not any("checked." in call.target for call in dry_runs(reading_bigquery))


@pytest.mark.criterio("07-C15")
def test_cli_exits_with_7(unnamed, content_repo):
    unnamed(["f0_"], ["f0_"])

    result = content_repo.run("views", "check", output="json")

    assert result.exit_code == EXIT_INVALID_VIEWS
    assert "alias" in json.loads(result.stdout)[0]["reason"]
