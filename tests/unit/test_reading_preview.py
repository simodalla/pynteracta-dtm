# SPDX-License-Identifier: Apache-2.0
"""Anteprima di tabelle e viste: libreria (spec 05, T08) e comando ``preview`` (T13)."""

from __future__ import annotations

import bigquery_fakes as bf
import pytest
from google.api_core import exceptions as api_exceptions

from pynteracta_dtm import reading
from pynteracta_dtm.exceptions import BigQueryError, CostLimitError, PreviewError

GIB = 1_073_741_824
TABLE = "EXAMPLE_TABLE"
VIEW = "EXAMPLE_VIEW"
HIDDEN = "example_email,missing"
COLUMNS = [
    bf.column("example_name"),
    bf.column("EXAMPLE_EMAIL"),
    bf.column("example_id", "INTEGER"),
]
DEFAULT_ROWS = 10
PROFILE_ROWS = 3
OPTION_ROWS = 5


def _rows(count: int) -> list[dict[str, object]]:
    return [
        {
            "example_name": f"Example Person {i}",
            "EXAMPLE_EMAIL": "person@example.com",
            "example_id": i,
        }
        for i in range(count)
    ]


@pytest.fixture
def objects(reading_bigquery):
    reading_bigquery.add(
        bf.READ_DATASET, TABLE, bf.FakeObject("TABLE", columns=COLUMNS, rows=_rows(40))
    )
    reading_bigquery.add(
        bf.CUSTOM_DATASET, TABLE, bf.FakeObject("TABLE", columns=COLUMNS, rows=_rows(2))
    )
    reading_bigquery.add(bf.READ_DATASET, VIEW, bf.FakeObject("VIEW", columns=COLUMNS))
    reading_bigquery.query_result = bf.FakeQuery(
        columns=[COLUMNS[0], COLUMNS[2]],
        rows=[{"example_name": "Example Person", "example_id": 1}],
    )
    return reading_bigquery


# --- Libreria ---------------------------------------------------------------------------------


@pytest.mark.criterio("05-C07")
def test_table_preview_reads_rows_without_jobs_and_without_hidden_columns(objects, catalog_profile):
    result = reading.preview(catalog_profile(hidden_columns=HIDDEN), TABLE)

    assert objects.methods() == ["get_table", "list_rows", "close"]
    call = objects.calls[1]
    assert call.selected_fields == ["example_name", "example_id"]
    assert call.max_results == DEFAULT_ROWS
    assert call.retry is not None
    assert [c.name for c in result.columns] == ["example_name", "example_id"]
    assert all("EXAMPLE_EMAIL" not in row for row in result.rows)
    assert len(result.rows) == DEFAULT_ROWS
    assert result.total_rows == 40  # noqa: PLR2004
    assert result.truncated is True
    assert (result.source, result.job_id, result.bytes_billed) == ("table", None, None)


@pytest.mark.criterio("05-C07")
@pytest.mark.parametrize(
    ("profile_rows", "option", "expected"),
    [
        (str(PROFILE_ROWS), None, PROFILE_ROWS),
        (None, OPTION_ROWS, OPTION_ROWS),
        (None, 500, 100),
        (str(PROFILE_ROWS), OPTION_ROWS, PROFILE_ROWS),
    ],
)
def test_number_of_rows(objects, catalog_profile, profile_rows, option, expected):
    overrides = {} if profile_rows is None else {"max_rows": profile_rows}

    reading.preview(catalog_profile(**overrides), TABLE, max_rows=option)

    assert objects.calls[1].max_results == expected


@pytest.mark.criterio("05-C07")
def test_custom_dataset(objects, catalog_profile):
    result = reading.preview(catalog_profile(), TABLE, dataset="custom")

    assert objects.calls[0].target == f"{bf.CUSTOM_DATASET}.{TABLE}"
    assert len(result.rows) == 2  # noqa: PLR2004
    assert result.truncated is False


@pytest.mark.criterio("05-C07")
def test_hidden_columns_match_without_case(objects, catalog_profile):
    result = reading.preview(catalog_profile(hidden_columns="EXAMPLE_NAME, example_ID"), TABLE)

    assert [c.name for c in result.columns] == ["EXAMPLE_EMAIL"]


@pytest.mark.criterio("05-C07")
def test_empty_table(objects, catalog_profile):
    objects.datasets[bf.READ_DATASET][TABLE].rows = []

    result = reading.preview(catalog_profile(), TABLE)

    assert result.rows == ()
    assert result.total_rows == 0
    assert result.truncated is False


@pytest.mark.criterio("05-C08")
def test_view_preview_is_a_capped_query_without_hidden_columns(objects, catalog_profile):
    result = reading.preview(catalog_profile(hidden_columns=HIDDEN), VIEW)

    expected = (
        "SELECT * EXCEPT(`EXAMPLE_EMAIL`) FROM "
        f"`{bf.PROJECT}`.`{bf.READ_DATASET}`.`{VIEW}` LIMIT {DEFAULT_ROWS}"
    )
    assert objects.methods() == ["get_table", "dry_run", "query", "result", "close"]
    assert objects.calls[1].target == expected
    assert objects.calls[2].target == expected
    assert objects.calls[2].config.maximum_bytes_billed == GIB
    assert objects.calls[2].config.destination is None
    assert result.source == "query"
    assert result.total_rows is None
    assert result.truncated is False
    assert result.job_id == "example-job-1"


@pytest.mark.criterio("05-C08")
def test_view_preview_without_hidden_columns_has_no_except(objects, catalog_profile):
    reading.preview(catalog_profile(), VIEW, max_rows=OPTION_ROWS)

    assert objects.calls[1].target == (
        f"SELECT * FROM `{bf.PROJECT}`.`{bf.READ_DATASET}`.`{VIEW}` LIMIT {OPTION_ROWS}"
    )


@pytest.mark.criterio("05-C08")
def test_view_preview_over_the_cap_runs_no_job(objects, catalog_profile):
    objects.query_result.estimated_bytes = GIB + 1

    with pytest.raises(CostLimitError):
        reading.preview(catalog_profile(), VIEW)

    assert objects.jobs == []


@pytest.mark.criterio("05-C08")
@pytest.mark.parametrize("name", [TABLE, VIEW])
def test_all_columns_hidden(objects, catalog_profile, name):
    hidden = "example_name,EXAMPLE_EMAIL,example_id"

    with pytest.raises(PreviewError):
        reading.preview(catalog_profile(hidden_columns=hidden), name)

    assert objects.methods() == ["get_table", "close"]


@pytest.mark.criterio("05-C08")
@pytest.mark.parametrize(
    ("name", "error"),
    [
        ("MISSING_OBJECT", None),
        (TABLE, api_exceptions.Forbidden("denied")),
        (f"{bf.READ_DATASET}.{TABLE}", None),
    ],
    ids=["missing", "denied", "qualified"],
)
def test_missing_or_denied_object(objects, catalog_profile, name, error):
    if error is not None:
        objects.errors[f"{bf.READ_DATASET}.{name}"] = error

    with pytest.raises(BigQueryError) as raised:
        reading.preview(catalog_profile(), name)

    assert bf.READ_DATASET in str(raised.value)
    assert name.split(".")[-1] in str(raised.value)
