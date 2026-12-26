# SPDX-License-Identifier: Apache-2.0
"""Anteprima di tabelle e viste: libreria (spec 05, T08) e comando ``preview`` (T13)."""

from __future__ import annotations

import json

import bigquery_fakes as bf
import pytest
from google.api_core import exceptions as api_exceptions
from typer.testing import CliRunner

from pynteracta_dtm import reading
from pynteracta_dtm.cli import app
from pynteracta_dtm.exceptions import (
    BigQueryError,
    CostLimitError,
    FieldSelectionError,
    PreviewError,
)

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
@pytest.mark.parametrize("output", ["library", "json", "export"])
def test_view_with_a_stale_schema_never_shows_a_hidden_column(
    objects, catalog_profile, catalog_config, tmp_path, output
):
    # Lo schema salvato della vista non ha ancora la colonna, che la query invece restituisce.
    objects.add(bf.READ_DATASET, VIEW, bf.FakeObject("VIEW", columns=[COLUMNS[0], COLUMNS[2]]))
    objects.query_result = bf.FakeQuery(columns=COLUMNS, rows=_rows(1))

    if output == "library":
        result = reading.preview(catalog_profile(hidden_columns=HIDDEN), VIEW)
        assert [c.name for c in result.columns] == ["example_name", "example_id"]
        assert [f.name for f in result.schema] == ["example_name", "example_id"]
        assert all("EXAMPLE_EMAIL" not in row for row in result.rows)
        return
    args = ["--hidden-columns", HIDDEN]
    if output == "json":
        shown = _cli(catalog_config, *args, "--output", "json", "preview", VIEW)
        assert shown.exit_code == 0, shown.stderr
        assert "EXAMPLE_EMAIL" not in shown.stdout
        assert "person@example.com" not in shown.stdout
        return
    path = tmp_path / "view.csv"
    written = _cli(catalog_config, *args, "preview", "--export", str(path), VIEW)
    assert written.exit_code == 0, written.stderr
    text = path.read_text(encoding="utf-8")
    assert "EXAMPLE_EMAIL" not in text
    assert "person@example.com" not in text


@pytest.mark.criterio("05-C08")
def test_view_whose_result_has_only_hidden_columns_is_refused(objects, catalog_profile):
    objects.add(bf.READ_DATASET, VIEW, bf.FakeObject("VIEW", columns=[COLUMNS[0]]))
    objects.query_result = bf.FakeQuery(
        columns=[COLUMNS[1]], rows=[{"EXAMPLE_EMAIL": "person@example.com"}]
    )

    with pytest.raises(PreviewError) as caught:
        reading.preview(catalog_profile(hidden_columns=HIDDEN), VIEW)

    assert "person@example.com" not in str(caught.value)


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
        ("EXAMPLE_MISSING", None),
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


# --- Comando `preview` (T13) ------------------------------------------------------------------

USAGE_ERROR = 2
CONFIG_ERROR = 3
BIGQUERY_ERROR = 5
COST_ERROR = 6
runner = CliRunner()


def _cli(config, *args):
    return runner.invoke(app, ["--config-file", str(config), *args])


@pytest.mark.criterio("05-C07")
@pytest.mark.parametrize("output", ["table", "json"])
def test_preview_hides_columns_on_screen(objects, catalog_config, output):
    result = _cli(catalog_config, "--hidden-columns", HIDDEN, "--output", output, "preview", TABLE)

    assert result.exit_code == 0, result.stderr
    assert "EXAMPLE_EMAIL" not in result.stdout
    assert "person@example.com" not in result.stdout
    if output == "json":
        rows = json.loads(result.stdout)
        assert len(rows) == DEFAULT_ROWS
        assert set(rows[0]) == {"example_name", "example_id"}
    else:
        assert len(bf.table_rows(result.stdout)) == DEFAULT_ROWS
    assert "showing 10 of 40 rows" in result.stderr


@pytest.mark.criterio("05-C07")
def test_preview_prints_square_brackets_as_they_are(objects, catalog_config):
    rows = [{"example_name": "x [/b] y", "EXAMPLE_EMAIL": "a [foo] b", "example_id": 1}]
    objects.add(bf.READ_DATASET, TABLE, bf.FakeObject("TABLE", columns=COLUMNS, rows=rows))

    result = _cli(catalog_config, "preview", TABLE)

    assert result.exit_code == 0, result.stderr
    assert ["x [/b] y", "a [foo] b", "1"] in bf.table_rows(result.stdout)


@pytest.mark.criterio("05-C07")
@pytest.mark.parametrize(
    ("global_args", "option", "expected"),
    [
        ([], [], DEFAULT_ROWS),
        ([], ["--max-rows", "5"], OPTION_ROWS),
        (["--max-rows", "3"], [], PROFILE_ROWS),
        (["--max-rows", "3"], ["--max-rows", "5"], PROFILE_ROWS),
        ([], ["--max-rows", "500"], 100),
    ],
)
def test_preview_rows(objects, catalog_config, global_args, option, expected):
    objects.datasets[bf.READ_DATASET][TABLE].rows = _rows(40)

    result = _cli(catalog_config, *global_args, "--output", "json", "preview", *option, TABLE)

    assert result.exit_code == 0, result.stderr
    assert objects.calls[1].max_results == expected


@pytest.mark.criterio("05-C07")
def test_preview_custom_dataset_and_empty_table(objects, catalog_config):
    objects.datasets[bf.CUSTOM_DATASET][TABLE].rows = []

    result = _cli(catalog_config, "--output", "json", "preview", "--dataset", "custom", TABLE)

    assert result.exit_code == 0, result.stderr
    assert json.loads(result.stdout) == []
    assert objects.calls[0].target == f"{bf.CUSTOM_DATASET}.{TABLE}"
    assert result.stderr == ""


@pytest.mark.criterio("05-C07")
def test_preview_custom_without_custom_dataset_exits_with_3(objects, catalog_config):
    result = _cli(catalog_config, "--profile", "nocustom", "preview", "--dataset", "custom", TABLE)

    assert result.exit_code == CONFIG_ERROR
    assert "custom_dataset" in result.stderr
    assert objects.calls == []


@pytest.mark.criterio("05-C08")
def test_preview_view_over_the_cap_exits_with_6(objects, catalog_config):
    objects.query_result.estimated_bytes = GIB + 1

    result = _cli(catalog_config, "preview", VIEW)

    assert result.exit_code == COST_ERROR
    assert objects.jobs == []


@pytest.mark.criterio("05-C08")
def test_preview_with_every_column_hidden_exits_with_2(objects, catalog_config):
    hidden = "example_name,EXAMPLE_EMAIL,example_id"

    result = _cli(catalog_config, "--hidden-columns", hidden, "preview", TABLE)

    assert result.exit_code == USAGE_ERROR
    assert "hidden" in result.stderr
    assert "list_rows" not in objects.methods()


@pytest.mark.criterio("05-C08")
def test_preview_of_a_missing_object_exits_with_5(objects, catalog_config):
    result = _cli(catalog_config, "preview", "EXAMPLE_MISSING")

    assert result.exit_code == BIGQUERY_ERROR
    assert bf.READ_DATASET in result.stderr
    assert "EXAMPLE_MISSING" in result.stderr
    assert result.stdout == ""


@pytest.mark.criterio("05-C07")
def test_preview_warning_does_not_promise_every_row_with_export(objects, catalog_config):
    result = _cli(catalog_config, "preview", TABLE)

    assert result.exit_code == 0, result.stderr
    assert "showing 10 of 40 rows" in result.stderr
    assert "use --export" not in result.stderr
    assert "query --export" in result.stderr


@pytest.mark.criterio("05-C20")
def test_empty_hidden_columns_option_does_not_reveal_columns(objects, catalog_config):
    config = catalog_config.read_text(encoding="utf-8")
    catalog_config.write_text(
        config.replace(
            "[profiles.example]\n", '[profiles.example]\nhidden_columns = ["example_email"]\n'
        ),
        encoding="utf-8",
    )

    result = _cli(catalog_config, "--hidden-columns", "", "--output", "json", "preview", TABLE)

    assert result.exit_code == 0, result.stderr
    assert "EXAMPLE_EMAIL" not in objects.calls[1].selected_fields
    assert "EXAMPLE_EMAIL" not in result.stdout


# --- Scelta delle colonne (spec 12, T10) ------------------------------------------------------


@pytest.mark.criterio("12-C07")
def test_table_with_chosen_columns_is_read_in_schema_order_and_shown_as_asked(
    objects, catalog_profile
):
    result = reading.preview(catalog_profile(), TABLE, fields=["EXAMPLE_id", " example_name", ""])

    assert objects.methods() == ["get_table", "list_rows", "close"]
    assert objects.calls[1].selected_fields == ["example_name", "example_id"]
    assert [c.name for c in result.columns] == ["example_id", "example_name"]
    assert [f.name for f in result.schema] == ["example_id", "example_name"]
    assert list(result.rows[1].items()) == [("example_id", 1), ("example_name", "Example Person 1")]
    assert result.total_rows == 40  # noqa: PLR2004
    assert result.truncated is True


@pytest.mark.criterio("12-C07")
def test_view_with_chosen_columns_selects_only_those(objects, catalog_profile):
    objects.query_result = bf.FakeQuery(
        columns=[COLUMNS[2], COLUMNS[0]],
        rows=[{"example_id": 1, "example_name": "Example Person"}],
    )

    result = reading.preview(
        catalog_profile(hidden_columns=HIDDEN), VIEW, fields=["example_id", "Example_Name"]
    )

    ((sql, config),) = objects.jobs
    assert sql == (
        "SELECT `example_id`, `example_name` FROM "
        f"`{bf.PROJECT}`.`{bf.READ_DATASET}`.`{VIEW}` LIMIT {DEFAULT_ROWS}"
    )
    assert config.maximum_bytes_billed == GIB
    assert [c.name for c in result.columns] == ["example_id", "example_name"]


@pytest.mark.criterio("12-C07")
@pytest.mark.parametrize("kind", ["TABLE", "VIEW"])
def test_a_nested_column_is_read_whole(objects, catalog_config, kind):
    nested = bf.column(
        "example_parts", "RECORD", fields=[bf.column("example_a"), bf.column("example_b")]
    )
    row = {"example_parts": {"example_a": "x", "example_b": "y"}}
    objects.add(
        bf.READ_DATASET,
        "EXAMPLE_NESTED",
        bf.FakeObject(kind, columns=[*COLUMNS, nested], rows=[{**_rows(1)[0], **row}]),
    )
    objects.query_result = bf.FakeQuery(columns=[nested], rows=[row])

    shown = _cli(
        catalog_config, "preview", "EXAMPLE_NESTED", "--fields", "example_parts", "-o", "json"
    )
    refused = _cli(
        catalog_config, "preview", "EXAMPLE_NESTED", "--fields", "example_parts.example_a"
    )

    assert shown.exit_code == 0, shown.stderr
    assert json.loads(shown.stdout) == [row]
    assert refused.exit_code == USAGE_ERROR


@pytest.mark.criterio("12-C07")
def test_preview_shows_and_exports_the_chosen_columns_in_order(objects, catalog_config, tmp_path):
    path = tmp_path / "rows.csv"
    args = ["preview", TABLE, "--max-rows", "1", "--fields", "example_id,EXAMPLE_NAME"]

    table = _cli(catalog_config, *args)
    shown = _cli(catalog_config, *args, "-o", "json")
    written = _cli(catalog_config, *args, "--export", str(path))

    assert table.exit_code == shown.exit_code == written.exit_code == 0, table.stderr
    assert bf.table_rows(table.stdout) == [["0", "Example Person 0"]]
    assert list(json.loads(shown.stdout)[0].items()) == [
        ("example_id", 0),
        ("example_name", "Example Person 0"),
    ]
    assert path.read_text(encoding="utf-8").splitlines() == [
        "example_id,example_name",
        "0,Example Person 0",
    ]


@pytest.mark.criterio("12-C08")
@pytest.mark.parametrize(
    ("chosen", "message"),
    [
        ("example_name,Example_Email", "field 'Example_Email': it is hidden by hidden_columns"),
        ("missing", "field 'missing': it is hidden by hidden_columns"),
        ("", "no field given: use --fields"),
        (",", "no field given: use --fields"),
    ],
)
def test_hidden_or_empty_choices_are_refused_without_requests(
    objects, catalog_config, chosen, message
):
    result = _cli(catalog_config, "--hidden-columns", HIDDEN, "preview", TABLE, "--fields", chosen)

    assert result.exit_code == USAGE_ERROR
    assert message in result.stderr
    assert result.stdout == ""
    assert objects.built == 0


@pytest.mark.criterio("12-C08")
@pytest.mark.parametrize("name", [TABLE, VIEW])
def test_an_unknown_column_is_refused_after_the_metadata_only(objects, catalog_config, name):
    args = ["--hidden-columns", HIDDEN, "preview", name, "--fields", "example_id,x,y"]

    result = _cli(catalog_config, *args)

    assert result.exit_code == USAGE_ERROR
    assert (
        "cannot show field 'x': it does not exist; field 'y': it does not exist; "
        "available fields: example_name, example_id\n"
    ) in result.stderr
    assert result.stdout == ""
    assert objects.methods() == ["get_table", "close"]


@pytest.mark.criterio("12-C08")
def test_a_view_with_a_stale_schema_does_not_offer_or_read_a_hidden_column(
    objects, catalog_profile
):
    # La vista restituisce una colonna nascosta in più di quelle chieste: non deve uscire.
    objects.query_result = bf.FakeQuery(columns=COLUMNS, rows=_rows(1))

    result = reading.preview(catalog_profile(hidden_columns=HIDDEN), VIEW, fields=["example_id"])

    assert "EXAMPLE_EMAIL" not in [c.name for c in result.columns]
    assert all("EXAMPLE_EMAIL" not in row for row in result.rows)


@pytest.mark.criterio("12-C08")
def test_the_library_refuses_with_the_same_error(objects, catalog_profile):
    with pytest.raises(FieldSelectionError):
        reading.preview(catalog_profile(hidden_columns=HIDDEN), TABLE, fields=["example_email"])

    assert objects.built == 0
