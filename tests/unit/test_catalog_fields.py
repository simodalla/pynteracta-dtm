# SPDX-License-Identifier: Apache-2.0
"""Mappa dei campi delle viste per community (04-C05, 04-C06)."""

from __future__ import annotations

import json

import pytest
from bigquery_fakes import (
    COMMUNITY_ID,
    COMMUNITY_VIEW,
    CUSTOM_DATASET,
    READ_DATASET,
    FakeObject,
    column,
    table_rows,
)
from typer.testing import CliRunner

from pynteracta_dtm import catalog
from pynteracta_dtm.catalog import Column, FieldColumns
from pynteracta_dtm.cli import app
from pynteracta_dtm.cli._common import EXIT_USAGE
from pynteracta_dtm.exceptions import ViewNameError

TEXT_STRUCT = [column("value_id", "INTEGER"), column("value1"), column("value2")]

COMMUNITY_COLUMNS = [
    column("ID_EXAMPLE", "INTEGER", "REQUIRED"),
    column("wf_202_example_choice"),
    column("id_101_example_text"),
    column("id_101_example_text_plain"),
    column("id_101_example_text_delta"),
    column("EXAMPLE_TITLE"),
    column("id_102_example_list", "RECORD", "REPEATED", fields=TEXT_STRUCT),
    column("wf_101_example_flag", "BOOLEAN"),
    column("id_7"),
    column("xx_9_other"),
    column("id_103_example_note_plain"),
]

BAD_NAMES = ["EXAMPLE_VIEW", "DATAMART_COMMabc_POST_M", "datamart_comm1_post_m"]


def _columns(resources):
    """Le colonne di primo livello, come le dà ``table_schema`` (senza sottocampi)."""
    return [
        Column(name=r["name"], path=r["name"], type=r["type"], mode=r["mode"]) for r in resources
    ]


def _summary(fields):
    return [(f.origin, f.field_id, f.column_label, f.type, f.multiple, f.columns) for f in fields]


EXPECTED_FIELDS = [
    (
        "post",
        101,
        "example_text",
        "STRING",
        False,
        FieldColumns(
            value="id_101_example_text",
            plain="id_101_example_text_plain",
            formatted="id_101_example_text_delta",
        ),
    ),
    ("post", 102, "example_list", "RECORD", True, FieldColumns(value="id_102_example_list")),
    ("post", 103, "example_note", "STRING", False, FieldColumns(plain="id_103_example_note_plain")),
    ("workflow", 101, "example_flag", "BOOLEAN", False, FieldColumns(value="wf_101_example_flag")),
    (
        "workflow",
        202,
        "example_choice",
        "STRING",
        False,
        FieldColumns(value="wf_202_example_choice"),
    ),
]
EXPECTED_FIXED = ["ID_EXAMPLE", "EXAMPLE_TITLE", "id_7", "xx_9_other"]


# --- Riconoscimento --------------------------------------------------------------------------


@pytest.mark.criterio("04-C05")
def test_parse_columns_groups_fields_by_origin_and_id():
    fields, fixed = catalog.parse_columns(_columns(COMMUNITY_COLUMNS))

    assert _summary(fields) == EXPECTED_FIELDS
    assert [c.name for c in fixed] == EXPECTED_FIXED
    assert all(f.label is None and f.interacta_type is None and f.found is None for f in fields)


@pytest.mark.criterio("04-C05")
def test_a_second_column_with_the_same_role_stays_among_the_fixed_columns():
    resources = [column("id_101_example_text"), column("id_101_example_other", "INTEGER")]

    fields, fixed = catalog.parse_columns(_columns(resources))

    assert _summary(fields) == [
        ("post", 101, "example_text", "STRING", False, FieldColumns(value="id_101_example_text"))
    ]
    assert [c.name for c in fixed] == ["id_101_example_other"]


@pytest.mark.criterio("04-C05")
def test_type_and_multiple_come_from_the_first_variant_without_a_value_column():
    resources = [
        column("id_5_example_delta", "STRING", "REPEATED"),
        column("id_5_example_plain", "INTEGER"),
    ]

    fields, fixed = catalog.parse_columns(_columns(resources))

    assert _summary(fields) == [
        (
            "post",
            5,
            "example",
            "STRING",
            True,
            FieldColumns(plain="id_5_example_plain", formatted="id_5_example_delta"),
        )
    ]
    assert fixed == []


@pytest.mark.criterio("04-C05")
def test_community_id_comes_from_the_view_name():
    assert catalog.community_id(COMMUNITY_VIEW) == COMMUNITY_ID
    assert catalog.COMMUNITY_VIEW_PATTERN.fullmatch(COMMUNITY_VIEW)


@pytest.mark.criterio("04-C06")
@pytest.mark.parametrize("name", BAD_NAMES)
def test_other_names_are_a_view_name_error(name):
    with pytest.raises(ViewNameError, match=r"DATAMART_COMM<id>_POST_M"):
        catalog.community_id(name)


# --- Mappa dalla vista -----------------------------------------------------------------------


runner = CliRunner()


@pytest.fixture
def community_view(fake_bigquery):
    fake_bigquery.add(READ_DATASET, COMMUNITY_VIEW, FakeObject(columns=COMMUNITY_COLUMNS))
    fake_bigquery.add(CUSTOM_DATASET, COMMUNITY_VIEW, FakeObject(columns=COMMUNITY_COLUMNS[:3]))
    return fake_bigquery


def _cli(config_file, *args):
    return runner.invoke(app, ["--config-file", str(config_file), *args])


@pytest.mark.criterio("04-C05")
def test_field_map_reads_the_view_and_recognises_fields(catalog_profile, community_view):
    mapping = catalog.field_map(catalog_profile(), COMMUNITY_VIEW)

    assert (mapping.dataset, mapping.dataset_id, mapping.view, mapping.community_id) == (
        "read",
        READ_DATASET,
        COMMUNITY_VIEW,
        COMMUNITY_ID,
    )
    assert _summary(mapping.fields) == EXPECTED_FIELDS
    assert [c.name for c in mapping.fixed_columns] == EXPECTED_FIXED
    assert (mapping.labels, mapping.labels_problem) == ("none", None)
    assert community_view.methods() == ["get_table", "close"]


@pytest.mark.criterio("04-C05")
def test_field_map_of_the_custom_dataset(catalog_profile, community_view):
    mapping = catalog.field_map(catalog_profile(), COMMUNITY_VIEW, dataset="custom")

    assert mapping.dataset_id == CUSTOM_DATASET
    assert [f.field_id for f in mapping.fields] == [101, 202]


@pytest.mark.criterio("04-C05")
def test_cli_fields_prints_fields_and_fixed_columns(catalog_config, community_view, monkeypatch):
    monkeypatch.setenv("COLUMNS", "200")  # la tabella dei campi è larga: niente celle troncate
    result = _cli(catalog_config, "catalog", "fields", COMMUNITY_VIEW)

    assert result.exit_code == 0, result.stderr
    out = result.stdout
    assert f"Fields of {COMMUNITY_VIEW} (community {COMMUNITY_ID})" in out
    assert "Fixed columns" in out
    header = " ".join(line for line in out.splitlines() if line.startswith("┃"))
    for word in ("Origin", "Field", "id", "Column", "label", "Type", "Multiple", "Value", "Plain"):
        assert word in header
    assert "Label" not in header
    rows = table_rows(out)
    assert rows[:5] == [
        [
            "post",
            "101",
            "example_text",
            "STRING",
            "",
            "id_101_example_text",
            "id_101_example_text_plain",
            "id_101_example_text_delta",
        ],
        ["post", "102", "example_list", "RECORD", "yes", "id_102_example_list", "", ""],
        ["post", "103", "example_note", "STRING", "", "", "id_103_example_note_plain", ""],
        ["workflow", "101", "example_flag", "BOOLEAN", "", "wf_101_example_flag", "", ""],
        ["workflow", "202", "example_choice", "STRING", "", "wf_202_example_choice", "", ""],
    ]
    assert rows[5:] == [
        ["ID_EXAMPLE", "INTEGER", "REQUIRED"],
        ["EXAMPLE_TITLE", "STRING", "NULLABLE"],
        ["id_7", "STRING", "NULLABLE"],
        ["xx_9_other", "STRING", "NULLABLE"],
    ]


@pytest.mark.criterio("04-C05")
def test_cli_fields_json_has_the_same_content(catalog_config, community_view):
    result = _cli(catalog_config, "--output", "json", "catalog", "fields", COMMUNITY_VIEW)

    assert result.exit_code == 0, result.stderr
    data = json.loads(result.stdout)
    assert data["community_id"] == COMMUNITY_ID
    assert data["labels"] == "none"
    assert data["labels_problem"] is None
    assert [
        (f["origin"], f["field_id"], f["column_label"], f["type"], f["multiple"])
        for f in data["fields"]
    ] == [entry[:5] for entry in EXPECTED_FIELDS]
    assert data["fields"][0]["columns"] == {
        "value": "id_101_example_text",
        "plain": "id_101_example_text_plain",
        "formatted": "id_101_example_text_delta",
    }
    assert data["fields"][0]["found"] is None
    assert [c["name"] for c in data["fixed_columns"]] == EXPECTED_FIXED


@pytest.mark.criterio("04-C06")
@pytest.mark.parametrize("name", BAD_NAMES)
def test_cli_other_names_exit_2_without_requests(catalog_config, fake_bigquery, name):
    result = _cli(catalog_config, "catalog", "fields", name)

    assert result.exit_code == EXIT_USAGE
    assert "DATAMART_COMM<id>_POST_M" in result.stderr
    assert fake_bigquery.calls == []
    assert fake_bigquery.built == 0


@pytest.mark.criterio("04-C06")
def test_field_map_rejects_other_names_before_any_request(catalog_profile, fake_bigquery):
    with pytest.raises(ViewNameError):
        catalog.field_map(catalog_profile(), "EXAMPLE_VIEW")

    assert fake_bigquery.built == 0
