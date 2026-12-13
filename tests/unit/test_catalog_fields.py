# SPDX-License-Identifier: Apache-2.0
"""Mappa dei campi delle viste per community (04-C05, 04-C06)."""

from __future__ import annotations

import pytest
from bigquery_fakes import COMMUNITY_ID, COMMUNITY_VIEW, column

from pynteracta_dtm import catalog
from pynteracta_dtm.catalog import Column, FieldColumns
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
