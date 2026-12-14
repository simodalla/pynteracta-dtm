# SPDX-License-Identifier: Apache-2.0
"""Interfaccia pubblica della lettura nella libreria (spec 05)."""

from __future__ import annotations

import dataclasses
import io

import bigquery_fakes as bf
import pytest

from pynteracta_dtm import exceptions, export, reading
from pynteracta_dtm.exceptions import (
    CostLimitError,
    DtmError,
    ExportFormatError,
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
