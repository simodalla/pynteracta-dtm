# SPDX-License-Identifier: Apache-2.0
"""Modelli della configurazione: famiglia degli errori e regole dei campi (spec 02)."""

import pytest

from pynteracta_dtm.exceptions import ConfigurationError, DtmError


@pytest.mark.criterio("02-C14")
def test_configuration_error_belongs_to_the_package_error_family():
    assert issubclass(ConfigurationError, DtmError)
    assert issubclass(DtmError, Exception)
    assert not issubclass(DtmError, (OSError, ValueError))
