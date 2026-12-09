# SPDX-License-Identifier: Apache-2.0
"""Caricamento del file e risoluzione del profilo dalla libreria (spec 02)."""

import pytest

from pynteracta_dtm.config import Config, load_config
from pynteracta_dtm.exceptions import ConfigurationError


def test_missing_file_is_an_empty_configuration(tmp_path):
    assert load_config(tmp_path / "missing.toml") == Config()


def test_load_reads_profiles(tmp_path):
    path = tmp_path / "config.toml"
    path.write_text(
        'current_profile = "example"\n\n[profiles.example]\nproject = "example-project-123"\n',
        encoding="utf-8",
    )

    config = load_config(path)

    assert config.current_profile == "example"
    assert config.profiles["example"].project == "example-project-123"


@pytest.mark.criterio("02-C10")
def test_invalid_toml_names_the_file_and_the_line(tmp_path):
    path = tmp_path / "config.toml"
    path.write_text('current_profile = "example"\n[profiles.example\n', encoding="utf-8")

    with pytest.raises(ConfigurationError) as excinfo:
        load_config(path)

    message = str(excinfo.value)
    assert str(path) in message
    assert "line 2" in message


@pytest.mark.criterio("02-C10")
def test_unknown_key_names_the_file_the_profile_and_the_key(tmp_path):
    path = tmp_path / "config.toml"
    path.write_text('[profiles.example]\nprojekt = "example-project-123"\n', encoding="utf-8")

    with pytest.raises(ConfigurationError) as excinfo:
        load_config(path)

    message = str(excinfo.value)
    assert str(path) in message
    assert "'example'" in message
    assert "'projekt'" in message


@pytest.mark.criterio("02-C10")
def test_invalid_value_in_the_file_names_the_key(tmp_path):
    path = tmp_path / "config.toml"
    path.write_text("[profiles.example]\nmax_bytes_billed = 0\n", encoding="utf-8")

    with pytest.raises(ConfigurationError) as excinfo:
        load_config(path)

    assert "'max_bytes_billed'" in str(excinfo.value)


@pytest.mark.criterio("02-C10")
def test_unknown_top_level_key_names_the_key(tmp_path):
    path = tmp_path / "config.toml"
    path.write_text('current_profil = "example"\n', encoding="utf-8")

    with pytest.raises(ConfigurationError) as excinfo:
        load_config(path)

    assert "'current_profil'" in str(excinfo.value)
