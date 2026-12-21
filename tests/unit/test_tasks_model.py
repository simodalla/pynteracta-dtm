# SPDX-License-Identifier: Apache-2.0
"""Letture tipizzate: campi nascosti, righe e fuso (spec 10, T04); modelli dei task (T05)."""

from __future__ import annotations

import time
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Literal
from zoneinfo import ZoneInfo

import pydantic
import pytest
import tasks_helpers as th

from pynteracta_dtm import _typed_views
from pynteracta_dtm._typed_views import SourceColumn
from pynteracta_dtm.exceptions import ViewSchemaError

SECRET = "example-recognizable-value"
ROME = ZoneInfo("Europe/Rome")
MACHINE = "America/New_York"


@pytest.fixture
def machine_zone(monkeypatch: pytest.MonkeyPatch) -> Iterator[str]:
    """Il fuso della macchina forzato a un valore noto, poi rimesso com'era."""
    monkeypatch.setenv("TZ", MACHINE)
    time.tzset()
    yield MACHINE
    monkeypatch.undo()
    time.tzset()


class _Example(pydantic.BaseModel):
    """Un modello di prova per la conversione."""

    model_config = pydantic.ConfigDict(frozen=True, extra="forbid")

    example_id: int | None = None
    example_name: str | None = None
    example_at: datetime | None = None
    example_flag: bool | None = None
    example_state: Literal["a", "b"] | None = None


COLUMNS = (
    SourceColumn(th.FACT, "t", "ID_TASK", "INTEGER", "example_id", required=True),
    SourceColumn(th.FACT, "t", "NOME_TASK", "STRING", "example_name"),
    SourceColumn(th.FACT, "t", "ULTIMA_MODIFICA", "DATETIME", "example_at"),
    SourceColumn(th.STATES, "s", "ID_POST", "INTEGER", None, group="community"),
)


# --- Campi nascosti (T04) ---------------------------------------------------------------------


@pytest.mark.criterio("10-C05")
@pytest.mark.parametrize(
    ("hidden", "expected"),
    [
        (["example_name"], {"example_name"}),
        (["EXAMPLE_NAME"], {"example_name"}),
        (["nome_task"], {"example_name"}),
        (["NOME_TASK", "ultima_modifica"], {"example_name", "example_at"}),
        (["ID_POST", "missing", "example_missing"], set()),
        ([], set()),
    ],
)
def test_hidden_fields_match_field_or_column_names(hidden, expected):
    assert _typed_views.hidden_fields(COLUMNS, hidden) == expected


# --- Conversione delle righe (T04) ------------------------------------------------------------


@pytest.mark.criterio("10-C06")
def test_rows_become_models_and_unread_fields_stay_empty():
    rows = [{"example_id": 1, "example_name": "Example task"}, {"example_id": 2}]

    models = _typed_views.to_models(_Example, rows, COLUMNS, {"example_id", "example_name"})

    assert models == [
        _Example(example_id=1, example_name="Example task"),
        _Example(example_id=2),
    ]
    assert models[1].example_at is None


@pytest.mark.criterio("10-C06")
def test_an_empty_required_column_is_a_schema_error():
    with pytest.raises(ViewSchemaError) as raised:
        _typed_views.to_models(_Example, [{"example_id": None}], COLUMNS, {"example_id"})

    message = str(raised.value)
    assert th.FACT in message
    assert "ID_TASK" in message
    assert raised.value.problems == ()


@pytest.mark.criterio("10-C06")
def test_a_required_column_not_read_is_not_checked():
    models = _typed_views.to_models(_Example, [{"example_name": "x"}], COLUMNS, {"example_name"})

    assert models == [_Example(example_name="x")]


@pytest.mark.criterio("10-C06")
@pytest.mark.criterio("10-C14")
def test_a_value_of_the_wrong_type_is_reported_without_the_value():
    rows = [{"example_id": 1, "example_at": SECRET}]

    with pytest.raises(ViewSchemaError) as raised:
        _typed_views.to_models(_Example, rows, COLUMNS, {"example_id", "example_at"})

    message = str(raised.value)
    assert "ULTIMA_MODIFICA" in message
    assert th.FACT in message
    assert SECRET not in message
    assert raised.value.__cause__ is None
    assert raised.value.__suppress_context__


@pytest.mark.criterio("10-C06")
def test_a_repeated_unique_field_is_a_schema_error():
    rows = [{"example_id": 1}, {"example_id": 1}]

    with pytest.raises(ViewSchemaError) as raised:
        _typed_views.to_models(_Example, rows, COLUMNS, {"example_id"}, unique="example_id")

    assert "ID_TASK" in str(raised.value)
    assert "1" not in str(raised.value).replace(th.FACT, "")


@pytest.mark.criterio("10-C06")
def test_repeated_values_are_found_across_calls_with_the_same_seen_set():
    seen: set[object] = set()
    _typed_views.to_models(
        _Example, [{"example_id": 1}], COLUMNS, {"example_id"}, unique="example_id", seen=seen
    )

    with pytest.raises(ViewSchemaError):
        _typed_views.to_models(
            _Example, [{"example_id": 1}], COLUMNS, {"example_id"}, unique="example_id", seen=seen
        )


# --- Fuso (T04) -------------------------------------------------------------------------------


@pytest.mark.criterio("10-C09")
def test_display_zone_by_name_or_the_machine():
    assert _typed_views.display_zone("Europe/Rome") == ROME
    assert _typed_views.display_zone(None) is None


@pytest.mark.criterio("10-C03")
@pytest.mark.parametrize("name", ["Example/Nowhere", "", "../etc"])
def test_an_unknown_zone_is_a_value_error(name):
    with pytest.raises(ValueError, match="unknown time zone"):
        _typed_views.display_zone(name)


@pytest.mark.criterio("10-C09")
def test_in_zone_keeps_the_instant(machine_zone):
    instant = datetime(2030, 1, 31, 9, 30, tzinfo=UTC)

    rome = _typed_views.in_zone(instant, ROME)
    local = _typed_views.in_zone(instant, None)

    assert rome == instant
    assert rome.utcoffset() == timedelta(hours=1)
    assert local == instant
    assert local.utcoffset() == timedelta(hours=-5)
    assert _typed_views.in_zone(None, ROME) is None


@pytest.mark.criterio("10-C03")
def test_localize_reads_a_naive_value_in_the_zone_or_the_machine(machine_zone):
    naive = datetime(2030, 7, 1, 8, 0)

    assert _typed_views.localize(naive, ROME) == datetime(2030, 7, 1, 6, 0, tzinfo=UTC)
    assert _typed_views.localize(naive, None) == datetime(2030, 7, 1, 12, 0, tzinfo=UTC)
    aware = datetime(2030, 7, 1, 8, 0, tzinfo=UTC)
    assert _typed_views.localize(aware, ROME) is aware


# --- Schema per l'export (T04) ----------------------------------------------------------------


@pytest.mark.criterio("10-C08")
def test_export_schema_follows_the_field_types():
    fields = ("example_id", "example_name", "example_at", "example_flag", "example_state")

    schema = _typed_views.export_schema(_Example, fields)

    assert [(f.name, f.field_type, f.mode) for f in schema] == [
        ("example_id", "INTEGER", "NULLABLE"),
        ("example_name", "STRING", "NULLABLE"),
        ("example_at", "TIMESTAMP", "NULLABLE"),
        ("example_flag", "BOOLEAN", "NULLABLE"),
        ("example_state", "STRING", "NULLABLE"),
    ]
