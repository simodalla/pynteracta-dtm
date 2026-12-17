# SPDX-License-Identifier: Apache-2.0
"""Colonne con lo stesso nome nei file delle viste: ``views check`` (spec 06).

BigQuery accetta i nomi doppi in una query, e nello schema della prova a secco li rinomina con un
suffisso (``a``, ``a_1``), ma rifiuta una vista che li ha.
"""

from __future__ import annotations

import pytest
from bigquery_fakes import FakeQuery, column
from google.api_core import exceptions as api_exceptions

from pynteracta_dtm import views
from pynteracta_dtm.cli._common import EXIT_INVALID_VIEWS
from pynteracta_dtm.exceptions import BigQueryError

SQL = "SELECT example_a, * FROM example_read.EXAMPLE_TABLE"


def refused(message, kind=api_exceptions.BadRequest, reason="invalidQuery"):
    return FakeQuery(dry_run_error=kind(message, errors=[{"reason": reason, "message": message}]))


def dry_runs(client):
    return [call for call in client.calls if call.method == "dry_run"]


@pytest.fixture
def check(views_bigquery, content_repo):
    """Controlla un file il cui risultato ha le colonne date; ``ambiguous`` sono quelle doppie."""

    def _check(columns, ambiguous=(), sql=SQL):
        content_repo.write("example_a", sql)
        for name in ambiguous:
            views_bigquery.dry_runs[f"checked.`{name}`"] = refused(
                f"Name {name} is ambiguous inside checked at [1:8]"
            )
        views_bigquery.query_result = FakeQuery(columns=[column(name) for name in columns])
        (result,) = views.check_views(content_repo.profile())
        return result

    return _check


@pytest.mark.criterio("06-C07")
def test_duplicate_column_makes_the_view_invalid(check):
    result = check(["example_a", "example_b", "example_a_1"], ["example_a"])

    assert (result.outcome, result.step) == ("invalid", "dry_run")
    assert result.reason == "a view cannot have duplicate column names: 'example_a'"
    assert result.estimated_bytes is None


@pytest.mark.criterio("06-C07")
def test_every_duplicate_is_named_and_letter_case_does_not_count(check):
    columns = ["example_a", "example_b", "EXAMPLE_A_1", "example_b_2", "example_c", "example_c_1"]

    result = check(columns, ["example_a", "example_b"])

    assert result.reason == "a view cannot have duplicate column names: 'example_a', 'example_b'"


@pytest.mark.criterio("06-C07")
def test_duplicate_of_a_name_that_already_has_a_suffix(check):
    result = check(["example_a", "example_a_1", "example_a_1_1"], ["example_a_1"])

    assert result.reason == "a view cannot have duplicate column names: 'example_a_1'"


@pytest.mark.criterio("06-C07")
def test_real_names_with_a_suffix_are_valid(check, views_bigquery):
    result = check(["example_a", "example_a_1"])

    assert (result.outcome, result.reason, result.estimated_bytes) == ("valid", None, 1_000)
    _, second = dry_runs(views_bigquery)
    assert "checked.`example_a`" in second.target


@pytest.mark.criterio("06-C07")
def test_no_second_dry_run_without_suspect_names(check, views_bigquery):
    assert check(["example_a", "example_b_1"]).outcome == "valid"
    assert [call.target for call in dry_runs(views_bigquery)] == [SQL]


@pytest.mark.criterio("06-C07")
@pytest.mark.criterio("06-C13")
def test_second_dry_run_wraps_the_file_under_the_same_cap(check, views_bigquery):
    check(["example_a", "example_a_1"], sql=f"{SQL} -- Example comment")

    first, second = dry_runs(views_bigquery)
    assert second.target == (
        f"SELECT checked.`example_a` FROM (\n{SQL} -- Example comment\n) AS checked"
    )
    assert second.config.dry_run is True
    assert second.config.maximum_bytes_billed == first.config.maximum_bytes_billed
    assert second.config.default_dataset is None
    assert views_bigquery.forbidden == []


@pytest.mark.criterio("06-C12")
def test_other_errors_of_the_second_dry_run_are_errors(check, views_bigquery):
    views_bigquery.dry_runs["checked.`example_a`"] = refused(
        "down", api_exceptions.ServiceUnavailable, "backendError"
    )
    with pytest.raises(BigQueryError, match="example_a"):
        check(["example_a", "example_a_1"])


@pytest.mark.criterio("06-C09")
def test_views_that_use_it_are_affected(views_bigquery, content_repo):
    content_repo.write("example_a", SQL)
    content_repo.write("example_b", "SELECT example_c FROM example_custom.example_a")
    views_bigquery.dry_runs["checked.`example_a`"] = refused("ambiguous")
    views_bigquery.dry_runs[SQL] = FakeQuery(columns=[column("example_a"), column("example_a_1")])

    first, second = views.check_views(content_repo.profile())

    assert (first.outcome, second.affected_by) == ("invalid", ("example_a",))


@pytest.mark.criterio("06-C07")
@pytest.mark.criterio("06-C14")
def test_cli_exits_with_7_and_keeps_column_names_out_of_logs(views_bigquery, content_repo, capfd):
    content_repo.write("example_a", SQL)
    views_bigquery.dry_runs["checked.`example_dup`"] = refused("Name example_dup is ambiguous")
    views_bigquery.query_result = FakeQuery(
        columns=[column("example_dup"), column("example_dup_1")]
    )

    result = content_repo.run("--log-level", "DEBUG", "--output", "json", "views", "check")

    assert result.exit_code == EXIT_INVALID_VIEWS
    assert "example_dup" in result.stdout
    assert "example_dup" not in result.stderr + capfd.readouterr().err
