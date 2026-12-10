# SPDX-License-Identifier: Apache-2.0
"""Credenziali, rinnovo e client BigQuery di un profilo (spec 03)."""

import pytest

from pynteracta_dtm.exceptions import AuthenticationError, BigQueryError, DtmError


@pytest.mark.criterio("03-C17")
@pytest.mark.parametrize("error", [AuthenticationError, BigQueryError])
def test_auth_errors_derive_from_the_package_base(error):
    assert issubclass(error, DtmError)
