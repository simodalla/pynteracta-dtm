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
@pytest.mark.criterio("05-C20")
def test_sources_combine_file_variable_option(config_path):
    config_path.write_text(
        '[profiles.default]\nmax_rows = 40\nhidden_columns = ["from_file"]\n', encoding="utf-8"
    )
    env = {"PYNTERACTA_DTM_MAX_ROWS": "30", "PYNTERACTA_DTM_HIDDEN_COLUMNS": "from_env, other"}

    from_env = _fields(config_path, env=env)
    from_cli = _fields(config_path, "--max-rows", "20", "--hidden-columns", "from_cli", env=env)

    assert from_env["max_rows"] == {"value": 30, "source": "env"}
    assert from_env["hidden_columns"] == {
        "value": ["from_file", "from_env", "other"],
        "source": "env",
    }
    assert from_cli["max_rows"] == {"value": 20, "source": "cli"}
    assert from_cli["hidden_columns"] == {
        "value": ["from_file", "from_env", "other", "from_cli"],
        "source": "cli",
    }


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


# --- Limiti che variabile e opzione possono solo stringere (ADR 0001) -------------------------

FILE_ROWS = 50
LOWER_ROWS = 20
HIGHER_ROWS = 500
DEFAULT_ROWS = 100


def _with_file(config_path, text):
    config_path.write_text("[profiles.default]\n" + text, encoding="utf-8")


@pytest.mark.criterio("05-C20")
@pytest.mark.parametrize(
    ("global_args", "env", "source"),
    [
        (["--hidden-columns", "b"], {}, "cli"),
        ([], {"PYNTERACTA_DTM_HIDDEN_COLUMNS": "B"}, "env"),
    ],
    ids=["option", "variable"],
)
def test_hidden_columns_are_the_union(config_path, global_args, env, source):
    _with_file(config_path, 'hidden_columns = ["a"]\n')

    fields = _fields(config_path, *global_args, env=env)

    assert fields["hidden_columns"]["value"] in (["a", "b"], ["a", "B"])
    assert fields["hidden_columns"]["source"] == source


@pytest.mark.criterio("05-C20")
@pytest.mark.parametrize(
    ("global_args", "env"),
    [
        (["--hidden-columns", ""], {}),
        (["--hidden-columns", ","], {}),
        ([], {"PYNTERACTA_DTM_HIDDEN_COLUMNS": ","}),
        (["--hidden-columns", "A"], {"PYNTERACTA_DTM_HIDDEN_COLUMNS": "a"}),
    ],
    ids=["empty-option", "comma-option", "comma-variable", "same-name"],
)
def test_hidden_columns_cannot_be_removed(config_path, global_args, env):
    _with_file(config_path, 'hidden_columns = ["a"]\n')

    fields = _fields(config_path, *global_args, env=env)

    assert fields["hidden_columns"] == {"value": ["a"], "source": "file"}


@pytest.mark.criterio("05-C20")
@pytest.mark.parametrize("where", ["option", "variable"])
@pytest.mark.parametrize(
    ("value", "expected", "wins"),
    [
        (HIGHER_ROWS, FILE_ROWS, False),
        (LOWER_ROWS, LOWER_ROWS, True),
        (FILE_ROWS, FILE_ROWS, False),
    ],
    ids=["higher", "lower", "equal"],
)
def test_max_rows_is_the_minimum(config_path, where, value, expected, wins):
    _with_file(config_path, f"max_rows = {FILE_ROWS}\n")
    source = "cli" if where == "option" else "env"
    args = ["--max-rows", str(value)] if where == "option" else []
    env = {"PYNTERACTA_DTM_MAX_ROWS": str(value)} if where == "variable" else {}

    fields = _fields(config_path, *args, env=env)

    assert fields["max_rows"] == {"value": expected, "source": source if wins else "file"}


@pytest.mark.criterio("05-C20")
def test_max_rows_above_the_default_needs_the_file(config_path):
    env = {"PYNTERACTA_DTM_MAX_ROWS": str(HIGHER_ROWS)}

    fields = _fields(config_path, "--max-rows", str(HIGHER_ROWS), env=env)

    assert fields["max_rows"] == {"value": DEFAULT_ROWS, "source": "default"}


@pytest.mark.criterio("05-C20")
def test_invalid_value_names_its_source_even_when_it_would_not_win(config_path):
    _with_file(config_path, "max_rows = 5\n")

    result = _run(config_path, "config", "show", env={"PYNTERACTA_DTM_MAX_ROWS": "abc"})
    option = _run(config_path, "--max-rows", "abc", "config", "show")

    assert result.exit_code == CONFIG_ERROR
    assert "PYNTERACTA_DTM_MAX_ROWS" in result.stderr
    assert option.exit_code == CONFIG_ERROR
    assert "--max-rows" in option.stderr


@pytest.mark.criterio("05-C20")
def test_python_overrides_can_only_narrow(config_path):
    _with_file(config_path, f'max_rows = {FILE_ROWS}\nhidden_columns = ["a"]\n')

    wider = resolve_profile(
        config_file=config_path, overrides={"hidden_columns": "", "max_rows": HIGHER_ROWS}
    )
    narrower = resolve_profile(
        config_file=config_path, overrides={"hidden_columns": ["b"], "max_rows": LOWER_ROWS}
    )

    assert wider.settings.hidden_columns == ("a",)
    assert wider.settings.max_rows == FILE_ROWS
    assert wider.sources["max_rows"] == "file"
    assert narrower.settings.hidden_columns == ("a", "b")
    assert narrower.settings.max_rows == LOWER_ROWS
    assert narrower.sources["hidden_columns"] == "cli"


@pytest.mark.criterio("05-C20")
def test_config_show_table_reports_the_deciding_source(config_path):
    _with_file(config_path, f'max_rows = {FILE_ROWS}\nhidden_columns = ["a"]\n')

    result = _run(
        config_path, "--max-rows", str(HIGHER_ROWS), "--hidden-columns", "b", "config", "show"
    )

    cells = _cells(result.stdout)
    assert cells["max_rows"] == [str(FILE_ROWS), "file"]
    assert cells["hidden_columns"] == ["a, b", "cli"]
