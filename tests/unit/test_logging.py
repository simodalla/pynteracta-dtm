# SPDX-License-Identifier: Apache-2.0
"""Log della CLI sullo standard error, con livello configurabile (spec 03)."""

import json
import subprocess
import sys

import pytest
import structlog
from typer.testing import CliRunner

from pynteracta_dtm.cli import _common, app
from pynteracta_dtm.cli._common import EXIT_CONFIG, EXIT_USAGE
from pynteracta_dtm.logging import LOG_LEVELS, configure_logging

runner = CliRunner()


@pytest.fixture
def chatty_resolve(monkeypatch):
    """Fa emettere un evento per livello alla risoluzione del profilo di ``config show``."""
    original = _common.resolve_profile

    def resolve(*args, **kwargs):
        log = structlog.get_logger("pynteracta_dtm.test")
        log.debug("event.debug")
        log.info("event.info")
        log.warning("event.warning")
        return original(*args, **kwargs)

    monkeypatch.setattr(_common, "resolve_profile", resolve)


def _show(*options, env=None):
    from pynteracta_dtm.cli import app  # noqa: PLC0415

    return runner.invoke(app, [*options, "--output", "json", "config", "show"], env=env)


@pytest.mark.criterio("03-C16")
@pytest.mark.parametrize("before", [True, False], ids=["google-first", "ours-first"])
def test_google_logs_still_reach_stderr_after_google_api_core_setup(capsys, monkeypatch, before):
    import logging  # noqa: PLC0415

    from google.api_core import client_logging  # noqa: PLC0415

    monkeypatch.setattr(client_logging, "_LOGGING_INITIALIZED", False)
    google = logging.getLogger("google")
    monkeypatch.setattr(google, "propagate", True)
    monkeypatch.setattr(google, "level", logging.NOTSET)
    if before:
        client_logging.initialize_logging()
    configure_logging("info")
    client_logging.initialize_logging()
    logging.getLogger("google.example").warning("stdlib event")

    assert "stdlib event" in capsys.readouterr().err


@pytest.mark.criterio("03-C16")
def test_levels_are_the_documented_ones():
    assert LOG_LEVELS == ("debug", "info", "warning", "error", "critical")


@pytest.mark.criterio("03-C16")
def test_configure_logging_writes_structlog_and_stdlib_to_stderr(capsys):
    import logging  # noqa: PLC0415

    configure_logging("info")
    structlog.get_logger("example").info("example.event", profile="example")
    structlog.get_logger("example").debug("example.hidden")
    logging.getLogger("google.example").warning("stdlib event")

    captured = capsys.readouterr()
    assert captured.out == ""
    assert "example.event" in captured.err
    assert "example.hidden" not in captured.err
    assert "stdlib event" in captured.err


@pytest.mark.criterio("03-C16")
def test_default_level_is_warning(chatty_resolve):
    result = _show()

    assert result.exit_code == 0, result.output
    assert "event.warning" in result.stderr
    assert "event.info" not in result.stderr
    json.loads(result.stdout)


@pytest.mark.criterio("03-C16")
def test_environment_variable_sets_the_level(chatty_resolve):
    result = _show(env={"PYNTERACTA_DTM_LOG_LEVEL": "info"})

    assert result.exit_code == 0, result.output
    assert "event.info" in result.stderr
    assert "event.debug" not in result.stderr


@pytest.mark.criterio("03-C16")
def test_option_wins_over_the_environment_variable(chatty_resolve):
    result = _show("--log-level", "debug", env={"PYNTERACTA_DTM_LOG_LEVEL": "error"})

    assert result.exit_code == 0, result.output
    assert "event.debug" in result.stderr
    assert json.loads(result.stdout)["profile"] == "default"


@pytest.mark.criterio("03-C16")
def test_invalid_option_is_a_usage_error():
    result = _show("--log-level", "verbose")

    assert result.exit_code == EXIT_USAGE


@pytest.mark.criterio("03-C16")
def test_invalid_environment_variable_is_a_configuration_error():
    result = _show(env={"PYNTERACTA_DTM_LOG_LEVEL": "verbose"})

    assert result.exit_code == EXIT_CONFIG
    assert "PYNTERACTA_DTM_LOG_LEVEL" in result.stderr


@pytest.mark.criterio("03-C16")
@pytest.mark.parametrize(
    "args",
    [["auth", "--help"], ["auth", "login", "--help"], ["config", "show", "--help"]],
    ids=["group", "command", "config"],
)
def test_help_of_subcommands_works_with_an_invalid_environment_variable(args):
    result = runner.invoke(app, args, env={"PYNTERACTA_DTM_LOG_LEVEL": "verbose"})

    assert result.exit_code == 0, result.output
    assert "Usage" in result.stdout


@pytest.mark.criterio("03-C16")
@pytest.mark.parametrize(
    "module", ["pynteracta_dtm", "pynteracta_dtm.logging", "pynteracta_dtm.auth"]
)
def test_importing_the_library_does_not_configure_logging(module):
    code = f"import {module}, structlog; print(structlog.is_configured())"
    result = subprocess.run(
        [sys.executable, "-I", "-c", code], capture_output=True, text=True, check=True
    )

    assert result.stdout.strip() == "False"
