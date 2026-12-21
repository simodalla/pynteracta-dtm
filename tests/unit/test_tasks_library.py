# SPDX-License-Identifier: Apache-2.0
"""Interfaccia pubblica delle letture tipizzate dei task (spec 10)."""

from __future__ import annotations

import pydantic
import pytest
import tasks_helpers as th

from pynteracta_dtm import exceptions, tasks
from pynteracta_dtm.exceptions import (
    ColumnProblem,
    DtmError,
    HiddenFieldsError,
    TaskFilterError,
    TaskNotFoundError,
    ViewSchemaError,
)
from pynteracta_dtm.logging import configure_logging

ALL = 5

# --- Eccezioni (T03) --------------------------------------------------------------------------


@pytest.mark.criterio("10-C12")
@pytest.mark.parametrize(
    "error", [ViewSchemaError, TaskNotFoundError, TaskFilterError, HiddenFieldsError]
)
def test_new_errors_derive_from_the_package_base(error):
    assert issubclass(error, DtmError)
    assert error.__name__ in exceptions.__all__


@pytest.mark.criterio("10-C12")
def test_usage_errors_are_value_errors_and_the_others_are_not():
    assert issubclass(TaskFilterError, ValueError)
    assert issubclass(HiddenFieldsError, ValueError)
    assert not issubclass(ViewSchemaError, ValueError)
    assert not issubclass(TaskNotFoundError, ValueError)


@pytest.mark.criterio("10-C12")
def test_view_schema_error_carries_view_column_and_types():
    problem = ColumnProblem("FACT_TASK", "DATA_EVSIONE", "DATETIME", "TIMESTAMP")

    error = ViewSchemaError.from_problems([problem])

    assert error.problems == (problem,)
    assert (problem.view, problem.column, problem.expected, problem.found) == (
        "FACT_TASK",
        "DATA_EVSIONE",
        "DATETIME",
        "TIMESTAMP",
    )


@pytest.mark.criterio("10-C12")
def test_task_not_found_error_carries_the_id():
    error = TaskNotFoundError(42)

    assert error.task_id == 42  # noqa: PLR2004
    assert str(error) == "task 42 not found"


# --- list_tasks (T06) ---------------------------------------------------------------------------


@pytest.fixture
def programmed(tasks_bigquery):
    tasks_bigquery.query_result = th.result([th.task_row(i) for i in range(1, 6)])
    return tasks_bigquery


@pytest.mark.criterio("10-C12")
def test_list_returns_a_typed_result_with_job_and_bytes(programmed, catalog_profile, capsys):
    # I log seguono la configurazione di chi chiama: qui vanno su stderr.
    configure_logging("debug")
    result = tasks.list_tasks(catalog_profile())

    assert isinstance(result, tasks.TaskList)
    assert all(isinstance(task, tasks.Task) for task in result.tasks)
    assert len(result.tasks) == ALL
    assert result.total_rows == ALL
    assert result.truncated is False
    assert result.job_id == "example-job-1"
    assert result.bytes_processed == programmed.query_result.estimated_bytes
    assert result.bytes_billed == programmed.query_result.bytes_billed
    assert result.hidden_fields == th.NAME_FIELDS
    assert capsys.readouterr().out == ""


@pytest.mark.criterio("10-C12")
def test_a_limit_truncates_and_keeps_the_total(programmed, catalog_profile):
    result = tasks.list_tasks(catalog_profile(), limit=2)

    assert [task.task_id for task in result.tasks] == [1, 2]
    assert result.total_rows == ALL
    assert result.truncated is True
    assert programmed.calls[-2].max_results == 2  # noqa: PLR2004


@pytest.mark.criterio("10-C12")
def test_without_a_limit_every_row_is_returned_whatever_max_rows(programmed, catalog_profile):
    result = tasks.list_tasks(catalog_profile(max_rows=2))

    assert len(result.tasks) == ALL
    assert result.truncated is False


@pytest.mark.criterio("10-C12")
def test_task_list_is_frozen(programmed, catalog_profile):
    result = tasks.list_tasks(catalog_profile())

    with pytest.raises(pydantic.ValidationError):
        result.truncated = True  # type: ignore[misc]
