# SPDX-License-Identifier: Apache-2.0
"""Formato e resa dell'uscita a video della CLI (spec 12)."""

from __future__ import annotations

import io
import json
import sys

import pytest
import tasks_helpers
from bigquery_fakes import (
    COMMUNITY_VIEW,
    READ_DATASET,
    FakeObject,
    FakeQuery,
    column,
    table_rows,
)
from exports_helpers import declaration, view_source
from tables_helpers import REPLACE
from typer.main import get_command
from typer.testing import CliRunner

from pynteracta_dtm.cli import LOG_LEVEL_ENV, _common, app
from pynteracta_dtm.cli._common import (
    EXIT_CONFIG,
    EXIT_SUCCESS,
    EXIT_USAGE,
    OUTPUT_ENV,
    print_json,
    print_table,
)

NARROW = 80
TABLE = "EXAMPLE_TABLE"
JSON_FORMS = (["--output", "json"], ["-o", "json"])

# I comandi in cui il formato ha effetto, con gli argomenti di una chiamata che riesce.
COMMANDS: dict[str, list[str]] = {
    "config show": [],
    "config get": ["project"],
    "config list": [],
    "auth status": [],
    "catalog list": [],
    "catalog schema": [TABLE],
    "catalog fields": [COMMUNITY_VIEW],
    "content init": [],
    "guide": [],
    "query": ["SELECT 1"],
    "preview": [TABLE],
    "tasks list": [],
    "tasks get": ["1"],
    "views pull": [],
    "views check": [],
    "views diff": [],
    "views deploy": ["--dry-run"],
    "tables check": [],
    "tables materialize": ["--dry-run"],
    "export check": [],
    "export run": ["--dry-run"],
}

runner = CliRunner()


@pytest.fixture
def cli(content_repo, exports_bigquery, memory_keychain, clock, tmp_path):
    """La CLI con un profilo, un repository e un datamart finti su cui ogni comando riesce."""
    client = exports_bigquery
    columns = [column("example_id", "INTEGER"), column("example_name")]
    rows = [{"example_id": 1, "example_name": "Example Person"}]
    client.add(READ_DATASET, TABLE, FakeObject("TABLE", columns=columns, rows=rows))
    client.add(READ_DATASET, COMMUNITY_VIEW, FakeObject(columns=[column("id_7")]))
    client.query_result = FakeQuery(columns=columns, rows=rows)
    tasks_helpers.add_views(client)
    client.dry_runs[tasks_helpers.FACT] = tasks_helpers.result([tasks_helpers.task_row(1)])
    view_source(content_repo, client)
    content_repo.write_table("example_table", REPLACE)
    content_repo.write_export("example_export", declaration())
    text = content_repo.config.read_text(encoding="utf-8")
    export_dir = f"[profiles.example]\nexport_dir = '{tmp_path / 'out'}'\n"
    text = text.replace("[profiles.example]\n", export_dir, 1)
    content_repo.config.write_text(text, encoding="utf-8")

    def run(*args, env=None):
        return runner.invoke(app, ["--config-file", str(content_repo.config), *args], env=env)

    run("content", "init")  # la prima volta crea i file, le altre li salta
    client.calls.clear()
    client.built = 0
    return run


@pytest.fixture(params=COMMANDS)
def command(request):
    return [*request.param.split(), *COMMANDS[request.param]]


def is_json(result):
    assert result.exit_code == EXIT_SUCCESS, result.stderr
    try:
        json.loads(result.stdout)
    except ValueError:
        return False
    return True


# --- Posizioni dell'opzione -------------------------------------------------------------------


@pytest.mark.criterio("12-C01")
def test_the_option_works_before_and_after_the_command(cli, command):
    expected = cli("--output", "json", *command)
    assert is_json(expected)

    found = [cli("-o", "json", *command), *(cli(*command, *form) for form in JSON_FORMS)]

    for result in found:
        assert (result.stdout, result.exit_code) == (expected.stdout, expected.exit_code)


@pytest.mark.criterio("12-C01")
def test_an_unknown_format_is_a_usage_error_in_both_positions(cli, command):
    for args in (["--output", "xml", *command], [*command, "--output", "xml"]):
        result = cli(*args)
        assert result.exit_code == EXIT_USAGE
        assert result.stdout == ""


@pytest.mark.criterio("12-C01")
def test_a_command_without_a_format_refuses_the_option_after_it(cli):
    result = cli("config", "set", "max_rows", "5", "--output", "json")

    assert result.exit_code == EXIT_USAGE
    assert "No such option" in result.stderr


@pytest.mark.criterio("12-C01")
def test_the_option_is_exactly_where_the_format_has_an_effect():
    found = set()
    for name, command in get_command(app).commands.items():
        nested = {f"{name} {n}": c for n, c in getattr(command, "commands", {}).items()}
        for path, leaf in (nested or {name: command}).items():
            options = {option for parameter in leaf.params for option in parameter.opts}
            if {"--output", "-o"} <= options:
                found.add(path)

    assert found == set(COMMANDS)


@pytest.mark.criterio("12-C02")
def test_the_option_after_the_command_wins(cli, command):
    assert not is_json(cli("--output", "json", *command, "--output", "table"))
    assert is_json(cli("--output", "table", *command, "--output", "json"))


# --- Variabile d'ambiente ---------------------------------------------------------------------


@pytest.mark.criterio("12-C03")
@pytest.mark.parametrize("value", ["json", "JSON", " Json "])
def test_the_variable_gives_the_format_without_options(cli, command, value):
    assert is_json(cli(*command, env={OUTPUT_ENV: value}))


@pytest.mark.criterio("12-C03")
def test_an_option_wins_over_the_variable(cli, command):
    env = {OUTPUT_ENV: "json"}

    assert not is_json(cli("--output", "table", *command, env=env))
    assert not is_json(cli(*command, "-o", "table", env=env))


@pytest.mark.criterio("12-C03")
@pytest.mark.parametrize("value", [None, "", "  "])
def test_an_empty_or_missing_variable_means_table(cli, command, value):
    assert not is_json(cli(*command, env={OUTPUT_ENV: value}))


@pytest.mark.criterio("12-C04")
def test_an_invalid_variable_is_a_configuration_error_before_the_network(
    cli, command, exports_bigquery
):
    result = cli(*command, env={OUTPUT_ENV: "xml"})

    assert result.exit_code == EXIT_CONFIG
    assert result.stdout == ""
    assert f"invalid value for {OUTPUT_ENV}: use one of table, json" in result.stderr
    assert exports_bigquery.built == 0


@pytest.mark.criterio("12-C04")
def test_an_invalid_variable_does_not_matter_with_an_option(cli, command):
    env = {OUTPUT_ENV: "xml"}

    assert is_json(cli("--output", "json", *command, env=env))
    assert is_json(cli(*command, "--output", "json", env=env))


@pytest.mark.criterio("12-C04")
@pytest.mark.parametrize(
    "args",
    [
        ["--help"],
        ["config", "--help"],
        ["config", "show", "--help"],
        ["--version"],
        ["config", "set", "max_rows", "5"],
    ],
    ids=" ".join,
)
def test_an_invalid_variable_does_not_matter_where_the_format_is_not_used(cli, args):
    assert cli(*args, env={OUTPUT_ENV: "xml"}).exit_code == EXIT_SUCCESS


@pytest.mark.criterio("12-C03")
@pytest.mark.parametrize("args", [["views", "deploy"], ["tables", "materialize"]], ids=" ".join)
def test_a_write_cannot_ask_when_the_variable_says_json(cli, args, monkeypatch):
    monkeypatch.setattr(_common, "interactive", lambda: True)

    result = cli(*args, env={OUTPUT_ENV: "json"})

    assert result.exit_code == EXIT_USAGE
    assert "confirmation is not possible here" in result.stderr


@pytest.mark.criterio("12-C04")
def test_the_help_names_the_variable():
    assert OUTPUT_ENV in runner.invoke(app, ["--help"]).stdout


# --- Forme brevi ------------------------------------------------------------------------------


@pytest.mark.criterio("12-C05")
@pytest.mark.parametrize("level", [None, "verbose"], ids=["valid-level", "invalid-level"])
@pytest.mark.parametrize("args", [[], ["views"], ["views", "check"], ["guide"]], ids=" ".join)
def test_h_is_help(args, level):
    env = {LOG_LEVEL_ENV: level}

    expected = runner.invoke(app, [*args, "--help"], env=env)
    result = runner.invoke(app, [*args, "-h"], env=env)

    assert expected.exit_code == EXIT_SUCCESS, expected.stderr
    assert "Usage" in expected.stdout
    assert (result.stdout, result.exit_code) == (expected.stdout, expected.exit_code)


@pytest.mark.criterio("12-C05")
def test_capital_v_is_version():
    expected = runner.invoke(app, ["--version"])
    result = runner.invoke(app, ["-V"])

    assert expected.stdout.startswith("pynteracta-dtm ")
    assert (result.stdout, result.exit_code) == (expected.stdout, EXIT_SUCCESS)


# --- Resa a terminale -------------------------------------------------------------------------


@pytest.fixture
def terminal(monkeypatch):
    """Lo standard output visto come un terminale."""
    monkeypatch.setattr(_common, "stdout_is_terminal", lambda: True)


@pytest.mark.criterio("12-C11")
def test_json_on_a_terminal_is_indented_and_readable(capsys, terminal):
    print_json({"title": "Attività d'esempio", "rows": [1, None], "empty": []})

    assert capsys.readouterr().out == (
        "{\n"
        '  "title": "Attività d\'esempio",\n'
        '  "rows": [\n'
        "    1,\n"
        "    null\n"
        "  ],\n"
        '  "empty": []\n'
        "}\n"
    )


@pytest.mark.criterio("12-C10")
def test_a_long_value_wraps_in_its_cell_on_a_terminal(capsys, monkeypatch, terminal):
    monkeypatch.setenv("COLUMNS", str(NARROW))
    value = "example " * 20

    print_table(["Id", "Title"], [[1, value]])

    out = capsys.readouterr().out
    rows = table_rows(out)
    assert len(rows) > 1
    assert [row[0] for row in rows] == ["1", *[""] * (len(rows) - 1)]
    assert " ".join(row[1] for row in rows) == value.strip()
    assert max(len(line) for line in out.splitlines()) <= NARROW


# --- Resa fuori da un terminale ---------------------------------------------------------------


@pytest.mark.criterio("12-C10")
@pytest.mark.criterio("12-C11")
@pytest.mark.parametrize("answer", [True, False])
def test_the_terminal_is_the_one_of_standard_output(monkeypatch, answer):
    stream = io.StringIO()
    monkeypatch.setattr(stream, "isatty", lambda: answer, raising=False)
    monkeypatch.setattr(sys, "stdout", stream)
    monkeypatch.setenv("FORCE_COLOR", "1")  # Rich direbbe che anche una pipe è un terminale

    assert _common.stdout_is_terminal() is answer


@pytest.mark.criterio("12-C10")
def test_a_table_has_one_line_for_each_row(capsys, monkeypatch):
    monkeypatch.setenv("COLUMNS", str(NARROW))
    long = "example " * 37 + "last"
    title = "Example title " * 12 + "end"

    print_table(
        ["Id", "Title", "Note"],
        [[1, long, "a\nb\r\nc\rd"], [2, "x\ty", None]],
        title=title,
    )

    out = capsys.readouterr().out
    assert out.splitlines()[0] == title
    assert table_rows(out) == [["1", long, r"a\nb\nc\nd"], ["2", "x       y", ""]]
    assert len({len(line) for line in out.splitlines()[1:]}) == 1


@pytest.mark.criterio("12-C10")
def test_a_table_without_rows_has_only_the_header(capsys):
    print_table(["Id", "Title"], [])

    out = capsys.readouterr().out
    assert "Id" in out
    assert "Title" in out
    assert table_rows(out) == []


@pytest.mark.criterio("12-C10")
def test_a_command_writes_whole_values_outside_a_terminal(cli, exports_bigquery, monkeypatch):
    monkeypatch.setenv("COLUMNS", str(NARROW))
    value = "Example value " * 20 + "end"
    exports_bigquery.datasets[READ_DATASET][TABLE].rows = [{"example_id": 1, "example_name": value}]

    result = cli("preview", TABLE)

    assert result.exit_code == EXIT_SUCCESS, result.stderr
    assert table_rows(result.stdout) == [["1", value]]


@pytest.mark.criterio("12-C11")
def test_json_is_one_compact_line_with_the_same_content(capsys, monkeypatch):
    data = {"title": "Attività, d'esempio: 1", "rows": [1, None, {"a": "x\ny"}], "empty": []}

    print_json(data)
    compact = capsys.readouterr().out
    monkeypatch.setattr(_common, "stdout_is_terminal", lambda: True)
    print_json(data)
    indented = capsys.readouterr().out

    assert compact == (
        '{"title":"Attività, d\'esempio: 1","rows":[1,null,{"a":"x\\ny"}],"empty":[]}\n'
    )
    assert json.loads(compact) == json.loads(indented) == data
    assert len(indented.splitlines()) > 1


# --- Byte leggibili ---------------------------------------------------------------------------


@pytest.mark.criterio("12-C12")
@pytest.mark.parametrize(
    ("value", "text"),
    [
        (None, None),
        (0, "0 B"),
        (512, "512 B"),
        (1023, "1023 B"),
        (1024, "1.0 KiB"),
        (1536, "1.5 KiB"),
        (1024**2 - 1, "1.0 MiB"),
        (1024**3, "1.0 GiB"),
        (5 * 1024**4, "5.0 TiB"),
        (2048 * 1024**5, "2048.0 PiB"),
    ],
)
def test_bytes_have_a_binary_unit(value, text):
    assert _common.format_bytes(value) == text
