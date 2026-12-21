# SPDX-License-Identifier: Apache-2.0
"""Interfaccia pubblica delle letture tipizzate dei task (spec 10)."""

from __future__ import annotations

import pytest

from pynteracta_dtm import exceptions
from pynteracta_dtm.exceptions import (
    ColumnProblem,
    DtmError,
    HiddenFieldsError,
    TaskFilterError,
    TaskNotFoundError,
    ViewSchemaError,
)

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
