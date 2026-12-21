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

from pynteracta_dtm import _typed_views, tasks
from pynteracta_dtm._typed_views import SourceColumn
from pynteracta_dtm.exceptions import TaskFilterError, ViewSchemaError
from pynteracta_dtm.tasks import Task, TaskFilter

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


# --- Modelli dei task (T05) -------------------------------------------------------------------

FIELDS = (
    "task_id",
    "post_id",
    "title",
    "state",
    "due_at",
    "completed_at",
    "modified_at",
    "deleted",
    "type_id",
    "assignee_user_id",
    "assignee_group_id",
    "community_id",
    "community_name",
    "assignee_first_name",
    "assignee_last_name",
    "assignee_email",
    "assignee_group_name",
)


@pytest.mark.criterio("10-C12")
def test_task_has_the_fields_of_the_spec_in_order():
    assert tuple(Task.model_fields) == FIELDS


@pytest.mark.criterio("10-C09")
@pytest.mark.criterio("10-C10")
def test_task_from_a_row_has_utc_dates_and_derived_values():
    task = Task.model_validate(th.task_row(3))

    assert task.task_id == 3  # noqa: PLR2004
    assert task.due_at == th.DUE.replace(tzinfo=UTC)
    assert task.completed_at == th.DONE.replace(tzinfo=UTC)
    assert task.modified_at == th.MODIFIED.replace(tzinfo=UTC)
    assert task.due_at.tzinfo is UTC
    assert task.state == "done"
    assert task.deleted is False


@pytest.mark.criterio("10-C10")
@pytest.mark.parametrize(("value", "expected"), [(0, False), (1, True), (None, None)])
def test_deleted_comes_from_zero_and_one(value, expected):
    assert Task.model_validate(th.task_row(deleted=value)).deleted is expected


@pytest.mark.criterio("10-C10")
def test_a_row_with_every_optional_value_empty():
    optional = {name: None for name in FIELDS if name not in {"task_id", "post_id", "state"}}

    task = Task.model_validate({"task_id": 1, "post_id": 2, **optional})

    assert task.state == "open"
    assert all(getattr(task, name) is None for name in optional)
    assert task.model_dump()["community_id"] is None


@pytest.mark.criterio("10-C10")
def test_state_is_empty_when_the_completion_date_is_not_read():
    assert Task(task_id=1, post_id=2).state is None
    assert Task(task_id=1, post_id=2, completed_at=None).state == "open"
    assert Task(task_id=1, post_id=2, completed_at=th.DONE, state=None).state is None


@pytest.mark.criterio("10-C12")
def test_task_is_frozen_and_strict_on_shape():
    task = Task(task_id=1, post_id=2)

    with pytest.raises(pydantic.ValidationError):
        task.title = "changed"  # type: ignore[misc]
    with pytest.raises(pydantic.ValidationError):
        Task(task_id=1, post_id=2, example_extra=1)  # type: ignore[call-arg]
    with pytest.raises(pydantic.ValidationError):
        Task(task_id="one", post_id=2)  # type: ignore[arg-type]
    with pytest.raises(pydantic.ValidationError):
        Task(task_id=1, post_id=2, title=123)  # type: ignore[arg-type]
    with pytest.raises(pydantic.ValidationError):
        Task(task_id=1, post_id=2, deleted=2)  # type: ignore[arg-type]


@pytest.mark.criterio("10-C03")
def test_filter_defaults():
    default = TaskFilter()

    assert default.state == "all"
    assert default.community_ids == ()
    assert default.due_from is None
    assert default.include_deleted is False


@pytest.mark.criterio("10-C03")
def test_filter_ids_lose_their_repetitions():
    chosen = TaskFilter(community_ids=(7, 8, 7), post_ids=[3, 3])  # type: ignore[arg-type]

    assert chosen.community_ids == (7, 8)
    assert chosen.post_ids == (3,)


@pytest.mark.criterio("10-C03")
@pytest.mark.parametrize(
    ("values", "name"),
    [
        ({"due_from": datetime(2030, 1, 1)}, "due_from"),
        (
            {
                "due_from": datetime(2030, 2, 1, tzinfo=UTC),
                "due_to": datetime(2030, 1, 1, tzinfo=UTC),
            },
            "due_from",
        ),
        ({"community_ids": ("seven",)}, "community_ids"),
        ({"assignee_user_ids": (1.5,)}, "assignee_user_ids"),
        ({"post_ids": (True,)}, "post_ids"),
        ({"state": "example"}, "state"),
    ],
)
@pytest.mark.parametrize(
    "build",
    [
        lambda values: TaskFilter(**values),
        TaskFilter.model_validate,
        lambda values: TaskFilter().model_copy(update=values),
    ],
    ids=["constructor", "model_validate", "model_copy"],
)
def test_invalid_filters_are_refused_without_the_value(values, name, build):
    with pytest.raises(TaskFilterError) as raised:
        build(values)

    assert name in str(raised.value)
    assert "seven" not in str(raised.value)
    assert str(raised.value).count("invalid task filter") == 1
    assert raised.value.__cause__ is None


@pytest.mark.criterio("10-C12")
def test_public_names_of_the_tasks_module():
    for name in ("Task", "TaskFilter", "TaskState", "ColumnProblem"):
        assert name in tasks.__all__


@pytest.mark.criterio("10-C12")
@pytest.mark.parametrize(
    "data",
    [
        {"task_id": "42"},
        {"task_id": 1.0},
        {"task_id": True},
        {"post_id": "7"},
        {"type_id": False},
        {"assignee_user_id": "3"},
        {"assignee_group_id": 4.0},
        {"community_id": "5"},
        {"deleted": "true"},
        {"deleted": 1.0},
        {"due_at": "2030-01-31T09:30:00"},
        {"modified_at": 1_900_000_000},
    ],
)
def test_task_rejects_values_of_another_type_without_converting_them(data):
    with pytest.raises(pydantic.ValidationError):
        Task(**{"task_id": 1, "post_id": 2, **data})


@pytest.mark.criterio("10-C12")
def test_task_reads_the_deleted_flag_of_the_view_as_a_boolean():
    assert Task(task_id=1, post_id=2, deleted=1).deleted is True
    assert Task(task_id=1, post_id=2, deleted=0).deleted is False
    assert Task(task_id=1, post_id=2, deleted=True).deleted is True


@pytest.mark.criterio("10-C03")
def test_an_invalid_filter_from_json_is_refused_without_the_value():
    with pytest.raises(TaskFilterError) as raised:
        TaskFilter.model_validate_json('{"community_ids": ["seven"]}')

    assert "community_ids" in str(raised.value)
    assert "seven" not in str(raised.value)
    assert raised.value.__cause__ is None


@pytest.mark.criterio("10-C03")
def test_a_valid_filter_is_read_the_same_way_in_every_form():
    values = {"community_ids": [3, 3, 1], "due_from": "2030-01-31T09:30:00+01:00"}

    built = TaskFilter(**values)

    assert TaskFilter.model_validate(values) == built
    assert (
        TaskFilter.model_validate_json(
            '{"community_ids": [3, 3, 1], "due_from": "2030-01-31T09:30:00+01:00"}'
        )
        == built
    )
    assert TaskFilter().model_copy(update=values) == built
    assert built.community_ids == (3, 1)


@pytest.mark.criterio("10-C03")
def test_a_filter_from_strings_is_checked_like_the_others():
    built = TaskFilter.model_validate_strings(
        {"state": "open", "due_from": "2030-01-31T09:30:00+01:00"}
    )

    assert built == TaskFilter(state="open", due_from=datetime(2030, 1, 31, 8, 30, tzinfo=UTC))
    with pytest.raises(TaskFilterError) as raised:
        TaskFilter.model_validate_strings({"due_from": "2030-01-31T09:30:00"})
    assert "due_from" in str(raised.value)


@pytest.mark.criterio("10-C03")
def test_a_copy_without_changes_is_equal():
    built = TaskFilter(post_ids=(4,))

    assert built.model_copy() == built
    assert built.model_copy(deep=True) == built
