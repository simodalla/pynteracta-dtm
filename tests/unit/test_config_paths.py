# SPDX-License-Identifier: Apache-2.0
"""Percorso del file di configurazione e isolamento dei test (spec 02)."""

import os
from pathlib import Path


def test_tests_never_see_the_real_configuration(tmp_path_factory):
    base = tmp_path_factory.getbasetemp()

    assert not [name for name in os.environ if name.startswith("PYNTERACTA_DTM_")]
    assert Path(os.environ["HOME"]).is_relative_to(base)
    assert Path(os.environ["XDG_CONFIG_HOME"]).is_relative_to(base)
    assert Path.home().is_relative_to(base)
