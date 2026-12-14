# SPDX-License-Identifier: Apache-2.0
"""Campi del profilo della lettura: ``max_rows`` e ``hidden_columns`` (spec 05)."""

import json
import tomllib

import pytest
from typer.testing import CliRunner

from pynteracta_dtm.cli import app
from pynteracta_dtm.config import resolve_profile

CONFIG_ERROR = 3
SET_ROWS = 25
OVERRIDE_ROWS = 7

runner = CliRunner()


@pytest.fixture
def config_path(tmp_path):
    return tmp_path / "config.toml"


def _run(config_path, *args, env=None):
    return runner.invoke(app, ["--config-file", str(config_path), *args], env=env)


def _fields(config_path, *global_args, env=None):
    result = _run(config_path, *global_args, "--output", "json", "config", "show", env=env)
    assert result.exit_code == 0, result.stderr
    return json.loads(result.stdout)["fields"]


def _cells(stdout):
    return {
        cells[0]: cells[1:]
        for cells in (
            [cell.strip() for cell in line.split("│")[1:-1]]
            for line in stdout.splitlines()
            if line.startswith("│")
        )
    }


@pytest.mark.criterio("05-C14")
def test_defaults(config_path):
    fields = _fields(config_path)

    assert fields["max_rows"] == {"value": 100, "source": "default"}
    assert fields["hidden_columns"] == {"value": [], "source": "default"}


@pytest.mark.criterio("05-C14")
def test_file_values(config_path):
    config_path.write_text(
        '[profiles.default]\nmax_rows = 20\nhidden_columns = ["example_email", "EXAMPLE_PHONE"]\n',
        encoding="utf-8",
    )

    fields = _fields(config_path)

    assert fields["max_rows"] == {"value": 20, "source": "file"}
    assert fields["hidden_columns"] == {
        "value": ["example_email", "EXAMPLE_PHONE"],
        "source": "file",
    }


@pytest.mark.criterio("05-C14")
def test_precedence_file_variable_option(config_path):
    config_path.write_text(
        '[profiles.default]\nmax_rows = 20\nhidden_columns = ["from_file"]\n', encoding="utf-8"
    )
    env = {"PYNTERACTA_DTM_MAX_ROWS": "30", "PYNTERACTA_DTM_HIDDEN_COLUMNS": "from_env, other"}

    from_env = _fields(config_path, env=env)
    from_cli = _fields(config_path, "--max-rows", "40", "--hidden-columns", "from_cli", env=env)

    assert from_env["max_rows"] == {"value": 30, "source": "env"}
    assert from_env["hidden_columns"] == {"value": ["from_env", "other"], "source": "env"}
    assert from_cli["max_rows"] == {"value": 40, "source": "cli"}
    assert from_cli["hidden_columns"] == {"value": ["from_cli"], "source": "cli"}


@pytest.mark.criterio("05-C14")
@pytest.mark.parametrize("value", ["abc", "0", "-3", "1.5"])
def test_invalid_max_rows_is_refused_and_the_file_kept(config_path, value):
    original = "[profiles.default]\nmax_rows = 20\n"
    config_path.write_text(original, encoding="utf-8")

    result = _run(config_path, "config", "set", "--", "max_rows", value)

    assert result.exit_code == CONFIG_ERROR
    assert "max_rows" in result.stderr
    assert config_path.read_bytes() == original.encode()


@pytest.mark.criterio("05-C14")
def test_invalid_max_rows_from_a_variable_exits_with_3(config_path):
    result = _run(config_path, "config", "show", env={"PYNTERACTA_DTM_MAX_ROWS": "0"})

    assert result.exit_code == CONFIG_ERROR
    assert "PYNTERACTA_DTM_MAX_ROWS" in result.stderr


@pytest.mark.criterio("05-C14")
def test_set_hidden_columns_writes_a_list(config_path):
    result = _run(config_path, "config", "set", "hidden_columns", "a, b, A, , b")

    assert result.exit_code == 0, result.stderr
    written = tomllib.loads(config_path.read_text(encoding="utf-8"))
    assert written["profiles"]["default"]["hidden_columns"] == ["a", "b"]


@pytest.mark.criterio("05-C14")
def test_set_max_rows_writes_an_integer(config_path):
    _run(config_path, "config", "set", "max_rows", str(SET_ROWS))

    written = tomllib.loads(config_path.read_text(encoding="utf-8"))
    assert written["profiles"]["default"]["max_rows"] == SET_ROWS


@pytest.mark.criterio("05-C14")
def test_hidden_columns_as_text_in_tables_and_as_a_list_in_json(config_path):
    _run(config_path, "config", "set", "hidden_columns", "a, b")

    show = _cells(_run(config_path, "config", "show").stdout)
    get = _run(config_path, "config", "get", "hidden_columns")
    get_json = _run(config_path, "--output", "json", "config", "get", "hidden_columns")

    assert show["hidden_columns"] == ["a, b", "file"]
    assert get.stdout == "a, b\n"
    assert json.loads(get_json.stdout)["value"] == ["a", "b"]


@pytest.mark.criterio("05-C14")
def test_library_resolution(config_path):
    resolved = resolve_profile(
        config_file=config_path, overrides={"hidden_columns": "x,y", "max_rows": str(OVERRIDE_ROWS)}
    )

    assert resolved.settings.max_rows == OVERRIDE_ROWS
    assert resolved.settings.hidden_columns == ("x", "y")
