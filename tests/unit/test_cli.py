# SPDX-License-Identifier: Apache-2.0
"""Comando `pynteracta-dtm`: versione, aiuto ed errori d'uso (spec 01)."""

import subprocess
import sys
from pathlib import Path

import pytest
from typer.testing import CliRunner

from pynteracta_dtm import __version__
from pynteracta_dtm.cli import app

USAGE_ERROR = 2

runner = CliRunner()


@pytest.mark.criterio("01-C01")
def test_version_prints_name_and_version():
    result = runner.invoke(app, ["--version"])

    assert result.exit_code == 0
    assert result.stdout == f"pynteracta-dtm {__version__}\n"


@pytest.mark.criterio("01-C01")
def test_installed_command_prints_the_same_version():
    command = Path(sys.executable).parent / "pynteracta-dtm"

    completed = subprocess.run(
        [str(command), "--version"], capture_output=True, text=True, check=False
    )

    assert completed.returncode == 0
    assert completed.stdout == f"pynteracta-dtm {__version__}\n"


@pytest.mark.criterio("01-C02")
def test_help_is_shown_in_english():
    result = runner.invoke(app, ["--help"])

    assert result.exit_code == 0
    assert "Usage" in result.stdout
    assert "--version" in result.stdout
    assert "Unofficial command-line client for the Interacta™ BigQuery datamart." in result.stdout
    assert "Show the pynteracta-dtm version and exit." in result.stdout


@pytest.mark.criterio("01-C02")
def test_no_arguments_shows_the_same_help():
    help_result = runner.invoke(app, ["--help"])

    result = runner.invoke(app, [])

    assert result.exit_code == 0
    assert result.stdout == help_result.stdout


@pytest.mark.criterio("01-C03")
@pytest.mark.parametrize(
    ("args", "message"),
    [
        (["foo"], "No such command"),
        (["--bogus"], "No such option"),
    ],
    ids=["unknown-command", "unknown-option"],
)
def test_unknown_command_or_option_is_a_usage_error(args, message):
    result = runner.invoke(app, args)

    assert result.exit_code == USAGE_ERROR
    assert result.stdout == ""
    assert message in result.stderr
