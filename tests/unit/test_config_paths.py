# SPDX-License-Identifier: Apache-2.0
"""Percorso del file di configurazione e isolamento dei test (spec 02)."""

import os
from pathlib import Path

import pytest

from pynteracta_dtm import config as config_module
from pynteracta_dtm.config import config_file_path


def test_tests_never_see_the_real_configuration(tmp_path_factory):
    base = tmp_path_factory.getbasetemp()

    assert not [name for name in os.environ if name.startswith("PYNTERACTA_DTM_")]
    assert Path(os.environ["HOME"]).is_relative_to(base)
    assert Path(os.environ["XDG_CONFIG_HOME"]).is_relative_to(base)
    assert Path.home().is_relative_to(base)


@pytest.mark.criterio("02-C02")
def test_default_path_follows_xdg_without_the_variable(monkeypatch):
    monkeypatch.delenv("XDG_CONFIG_HOME")

    assert config_file_path() == Path.home() / ".config" / "pynteracta-dtm" / "config.toml"


@pytest.mark.criterio("02-C02")
def test_default_path_uses_xdg_config_home(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))

    assert config_file_path() == tmp_path / "xdg" / "pynteracta-dtm" / "config.toml"


@pytest.mark.criterio("02-C02")
def test_blank_xdg_config_home_is_ignored(monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", "  ")

    assert config_file_path() == Path.home() / ".config" / "pynteracta-dtm" / "config.toml"


@pytest.mark.criterio("02-C02")
def test_environment_variable_overrides_the_default(monkeypatch, tmp_path):
    monkeypatch.setenv("PYNTERACTA_DTM_CONFIG_FILE", str(tmp_path / "env.toml"))

    assert config_file_path() == tmp_path / "env.toml"


@pytest.mark.criterio("02-C02")
def test_argument_wins_over_the_environment_variable(monkeypatch, tmp_path):
    monkeypatch.setenv("PYNTERACTA_DTM_CONFIG_FILE", str(tmp_path / "env.toml"))

    assert config_file_path(tmp_path / "arg.toml") == tmp_path / "arg.toml"


@pytest.mark.criterio("02-C02")
def test_windows_uses_the_platform_config_directory(monkeypatch, tmp_path):
    calls = []

    def fake_user_config_dir(appname, appauthor):
        calls.append((appname, appauthor))
        return str(tmp_path / "AppData" / appname)

    monkeypatch.setattr(config_module.sys, "platform", "win32")
    monkeypatch.setattr(config_module.platformdirs, "user_config_dir", fake_user_config_dir)

    assert config_file_path() == tmp_path / "AppData" / "pynteracta-dtm" / "config.toml"
    assert calls == [("pynteracta-dtm", False)]
