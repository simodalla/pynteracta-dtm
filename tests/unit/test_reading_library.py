# SPDX-License-Identifier: Apache-2.0
"""Interfaccia pubblica della lettura nella libreria (spec 05)."""

from __future__ import annotations

import dataclasses
import io

import bigquery_fakes as bf
import pytest
from google.api_core import exceptions as api_exceptions
from structlog.testing import capture_logs

from pynteracta_dtm import exceptions, export, reading
from pynteracta_dtm.exceptions import (
    BigQueryError,
    CostLimitError,
    DtmError,
    ExportFormatError,
    FieldSelectionError,
    PreviewError,
    QueryRejectedError,
)
from pynteracta_dtm.logging import configure_logging

ESTIMATED = 5_000
LIMIT = 1_000


@pytest.mark.criterio("05-C15")
@pytest.mark.parametrize("error", [QueryRejectedError, PreviewError, ExportFormatError])
def test_usage_errors_are_package_value_errors(error):
    assert issubclass(error, DtmError)
    assert issubclass(error, ValueError)
    assert error.__name__ in exceptions.__all__


@pytest.mark.criterio("05-C15")
def test_cost_limit_error_carries_estimate_and_limit():
    error = CostLimitError(ESTIMATED, LIMIT)

    assert isinstance(error, DtmError)
    assert not isinstance(error, ValueError)
    assert error.estimated_bytes == ESTIMATED
    assert error.limit == LIMIT
    assert str(ESTIMATED) in str(error)
    assert str(LIMIT) in str(error)
    assert "CostLimitError" in exceptions.__all__


@pytest.mark.criterio("05-C15")
def test_cost_limit_error_without_estimate():
    error = CostLimitError(None, LIMIT)

    assert error.estimated_bytes is None
    assert str(LIMIT) in str(error)


@pytest.mark.criterio("05-C15")
def test_query_rejected_error_carries_the_reason():
    error = QueryRejectedError("only reads are allowed, not INSERT")

    assert error.reason == "only reads are allowed, not INSERT"
    assert "only reads are allowed, not INSERT" in str(error)


# --- Interfaccia pubblica (T15) ---------------------------------------------------------------

READING_NAMES = {
    "PREVIEW_ROWS",
    "DryRun",
    "QueryPages",
    "ReadResult",
    "dry_run",
    "iter_query",
    "preview",
    "run_query",
    "to_json",
}
EXPORT_NAMES = {
    "EXPORT_FORMATS",
    "ExportFormat",
    "export_format",
    "export_query",
    "export_result",
    "json_value",
    "require_format_library",
    "text_value",
}
MANY = 250


@pytest.mark.criterio("05-C15")
def test_public_names():
    assert set(reading.__all__) == READING_NAMES
    assert set(export.__all__) == EXPORT_NAMES
    for name in READING_NAMES:
        assert hasattr(reading, name)
    for name in EXPORT_NAMES:
        assert hasattr(export, name)


@pytest.mark.criterio("05-C15")
@pytest.mark.parametrize("kind", [reading.DryRun, reading.ReadResult])
def test_results_are_frozen_dataclasses(kind):
    assert dataclasses.is_dataclass(kind)
    assert kind.__dataclass_params__.frozen


class _NoInput(io.StringIO):
    def read(self, *args):
        raise AssertionError("the library must not read stdin")

    readline = read


@pytest.mark.criterio("05-C15")
def test_functions_do_not_use_stdout_or_stdin(
    reading_bigquery, catalog_profile, capsys, monkeypatch, tmp_path
):
    # I log seguono la configurazione di chi chiama (come in 03-C17): qui vanno su stderr.
    configure_logging("debug")
    monkeypatch.setattr("sys.stdin", _NoInput())
    reading_bigquery.query_result = bf.FakeQuery(rows=[{"example_id": i} for i in range(MANY)])
    reading_bigquery.add(
        bf.READ_DATASET,
        "EXAMPLE_TABLE",
        bf.FakeObject(
            "TABLE", columns=[bf.column("example_id", "INTEGER")], rows=[{"example_id": 1}]
        ),
    )
    resolved = catalog_profile()

    reading.dry_run(resolved, "SELECT 1")
    everything = reading.run_query(resolved, "SELECT 1")
    shown = reading.preview(resolved, "EXAMPLE_TABLE")
    export.export_result(shown, tmp_path / "out.csv")
    export.export_query(resolved, "SELECT 1", tmp_path / "all.json")

    assert len(everything.rows) == MANY
    assert everything.truncated is False
    assert capsys.readouterr().out == ""


@pytest.mark.criterio("05-C15")
def test_iter_query_closes_the_client_when_the_query_is_refused(reading_bigquery, catalog_profile):
    reading_bigquery.query_result.estimated_bytes = 2**40

    with pytest.raises(CostLimitError):
        reading.iter_query(catalog_profile(), "SELECT 1")

    assert reading_bigquery.methods()[-1] == "close"


# --- Pagine senza un client da chiudere (spec 09) ---------------------------------------------

PAGE = 100


@pytest.mark.criterio("09-C01")
@pytest.mark.parametrize("closed", [False, True], ids=["read-to-the-end", "closed-after"])
def test_query_pages_without_a_client_reads_every_page_and_closes_nothing(reading_bigquery, closed):
    """Chi tiene un client per più letture lo passa come ``None`` e lo chiude da sé."""
    rows = [{"example_id": i} for i in range(MANY)]
    reading_bigquery.query_result = bf.FakeQuery(rows=rows, page_size=PAGE)
    job = reading_bigquery.query("SELECT 1")
    iterator = job.result()

    with capture_logs() as events:
        pages = reading.QueryPages(None, job, iterator, 1_000)
        found = list(pages)
        if closed:
            pages.close()
            pages.close()

    assert [len(page) for page in found] == [PAGE, PAGE, MANY - 2 * PAGE]
    assert [row for page in found for row in page] == rows
    assert "close" not in reading_bigquery.methods()
    done = [event for event in events if event["event"] == "reading.query_done"]
    assert len(done) == 1
    assert done[0]["job_id"] == job.job_id
    assert done[0]["rows"] == MANY
    assert done[0]["bytes_billed"] == job.total_bytes_billed


@pytest.mark.criterio("09-C10")
def test_query_pages_without_a_client_translates_a_failing_page(reading_bigquery):
    reading_bigquery.query_result = bf.FakeQuery(
        rows=[{"example_id": i} for i in range(MANY)],
        page_size=PAGE,
        page_error=(1, api_exceptions.ServiceUnavailable("unavailable")),
    )
    job = reading_bigquery.query("SELECT 1")
    pages = reading.QueryPages(None, job, job.result(), 1_000)

    with pytest.raises(BigQueryError):
        list(pages)

    assert "close" not in reading_bigquery.methods()


@pytest.mark.criterio("10-C02")
def test_run_sends_the_parameters_to_the_dry_run_and_the_job(reading_bigquery, catalog_profile):
    from google.cloud.bigquery import ArrayQueryParameter, ScalarQueryParameter  # noqa: PLC0415

    parameters = (
        ScalarQueryParameter("example_id", "INT64", 7),
        ArrayQueryParameter("example_ids", "INT64", [1, 2]),
    )
    target = reading._target(catalog_profile())

    reading._run(reading_bigquery, "SELECT 1", target, None, user_sql=False, parameters=parameters)

    assert reading_bigquery.methods() == ["dry_run", "query", "result"]
    configs = [c.config for c in reading_bigquery.calls if c.method in {"dry_run", "query"}]
    for config in configs:
        assert config.query_parameters == list(parameters)


@pytest.mark.criterio("12-C17")
def test_preview_accepts_a_choice_of_columns(reading_bigquery, catalog_profile):
    columns = [bf.column("example_id", "INTEGER"), bf.column("example_name")]
    rows = [{"example_id": 1, "example_name": "Example Person"}]
    reading_bigquery.add(
        bf.READ_DATASET, "EXAMPLE_TABLE", bf.FakeObject("TABLE", columns=columns, rows=rows)
    )
    resolved = catalog_profile()

    chosen = reading.preview(resolved, "EXAMPLE_TABLE", fields=("example_name",))
    everything = reading.preview(resolved, "EXAMPLE_TABLE")

    assert chosen.rows == ({"example_name": "Example Person"},)
    assert everything == reading.preview(resolved, "EXAMPLE_TABLE", fields=None)
    assert everything.rows == tuple(rows)
    with pytest.raises(FieldSelectionError):
        reading.preview(resolved, "EXAMPLE_TABLE", fields=["example_missing"])
