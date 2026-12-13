# SPDX-License-Identifier: Apache-2.0
"""Il catalogo come libreria: interfaccia pubblica, eccezioni, nessuna stampa (04-C10)."""

from __future__ import annotations

import pytest

from pynteracta_dtm.exceptions import DtmError, ViewNameError


@pytest.mark.criterio("04-C10")
def test_view_name_error_is_a_dtm_error_and_a_value_error():
    assert issubclass(ViewNameError, DtmError)
    assert issubclass(ViewNameError, ValueError)
