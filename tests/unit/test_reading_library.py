# SPDX-License-Identifier: Apache-2.0
"""Interfaccia pubblica della lettura nella libreria (spec 05)."""

from __future__ import annotations

import pytest

from pynteracta_dtm import exceptions
from pynteracta_dtm.exceptions import (
    CostLimitError,
    DtmError,
    ExportFormatError,
    PreviewError,
    QueryRejectedError,
)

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
