# SPDX-License-Identifier: Apache-2.0
"""Comandi `config` e opzioni globali della CLI (spec 02)."""

import json
import tomllib

import pytest
from bigquery_fakes import table_rows
from typer.testing import CliRunner

from pynteracta_dtm.cli import app

GIB = 1_073_741_824
CONFIG_ERROR = 3
USAGE_ERROR = 2

runner = CliRunner()


@pytest.fixture
def config_path(tmp_path):
    return tmp_path / "config.toml"


def _run(config_path, *args, env=None):
    return runner.invoke(app, ["--config-file", str(config_path), *args], env=env)


def _show(config_path, *global_args, env=None):
    result = _run(config_path, *global_args, "--output", "json", "config", "show", env=env)
    assert result.exit_code == 0, result.stderr
    return json.loads(result.stdout)


@pytest.mark.criterio("02-C01")
def test_show_without_file_reports_the_defaults(config_path):
    shown = _show(config_path)

    assert shown["profile"] == "default"
    assert shown["config_file"] == str(config_path)
    fields = shown["fields"]
    assert fields["session_store"] == {"value": "keychain", "source": "default"}
    assert fields["max_bytes_billed"] == {"value": GIB, "source": "default"}
    for name in ("project", "read_dataset", "custom_dataset", "google_client_id", "session_dir"):
        assert fields[name] == {"value": None, "source": None}
    assert set(fields) == {
        "project",
        "read_dataset",
        "custom_dataset",
        "google_client_id",
        "session_store",
        "session_dir",
        "max_bytes_billed",
        "content_dir",
        "pynteracta_profile",
        "max_rows",
        "hidden_columns",
        "export_dir",
    }


@pytest.mark.criterio("02-C02")
def test_config_file_option_wins_over_the_variable(config_path, tmp_path):
    other = tmp_path / "env.toml"

    shown = _show(config_path, env={"PYNTERACTA_DTM_CONFIG_FILE": str(other)})

    assert shown["config_file"] == str(config_path)


@pytest.mark.criterio("02-C02")
def test_variable_selects_the_file_without_the_option(tmp_path):
    path = tmp_path / "env.toml"
    path.write_text('[profiles.default]\nproject = "example-env-file"\n', encoding="utf-8")

    result = runner.invoke(
        app,
        ["--output", "json", "config", "show"],
        env={"PYNTERACTA_DTM_CONFIG_FILE": str(path)},
    )

    assert result.exit_code == 0
    assert json.loads(result.stdout)["fields"]["project"]["value"] == "example-env-file"


@pytest.mark.criterio("02-C03")
def test_precedence_of_option_variable_and_file(config_path):
    config_path.write_text('[profiles.default]\nproject = "example-file"\n', encoding="utf-8")
    env = {"PYNTERACTA_DTM_PROJECT": "example-env"}

    cli = _show(config_path, "--project", "example-cli", env=env)["fields"]["project"]
    from_env = _show(config_path, env=env)["fields"]["project"]
    from_file = _show(config_path)["fields"]["project"]
    blank = _show(config_path, env={"PYNTERACTA_DTM_PROJECT": ""})["fields"]["project"]

    assert cli == {"value": "example-cli", "source": "cli"}
    assert from_env == {"value": "example-env", "source": "env"}
    assert from_file == {"value": "example-file", "source": "file"}
    assert blank == from_file


@pytest.mark.criterio("02-C03")
@pytest.mark.parametrize(
    ("option", "value", "field", "expected"),
    [
        ("--read-dataset", "example_read", "read_dataset", "example_read"),
        ("--custom-dataset", "example_custom", "custom_dataset", "example_custom"),
        ("--google-client-id", "example-client", "google_client_id", "example-client"),
        ("--max-bytes-billed", "2048", "max_bytes_billed", 2048),
        ("--pynteracta-profile", "example", "pynteracta_profile", "example"),
    ],
)
def test_every_field_has_a_global_option(config_path, option, value, field, expected):
    shown = _show(config_path, option, value)["fields"][field]

    assert shown == {"value": expected, "source": "cli"}


@pytest.mark.criterio("02-C04")
def test_profile_choice(config_path):
    config_path.write_text(
        'current_profile = "c"\n'
        '[profiles.a]\nproject = "example-aaa"\n'
        '[profiles.b]\nproject = "example-bbb"\n'
        '[profiles.c]\nproject = "example-ccc"\n',
        encoding="utf-8",
    )

    assert _show(config_path, "--profile", "a")["profile"] == "a"
    assert _show(config_path, env={"PYNTERACTA_DTM_PROFILE": "b"})["profile"] == "b"
    assert _show(config_path)["profile"] == "c"


@pytest.mark.criterio("02-C04")
def test_default_profile_without_current_profile(config_path):
    config_path.write_text('[profiles.default]\nproject = "example-ddd"\n', encoding="utf-8")

    assert _show(config_path)["fields"]["project"]["value"] == "example-ddd"


@pytest.mark.criterio("02-C05")
@pytest.mark.parametrize("how", ["option", "variable", "current_profile"])
def test_missing_named_profile_exits_with_3(config_path, how):
    text = "[profiles.example]\n"
    args, env = [], None
    if how == "option":
        args = ["--profile", "missing"]
    elif how == "variable":
        env = {"PYNTERACTA_DTM_PROFILE": "missing"}
    else:
        text = 'current_profile = "missing"\n' + text
    config_path.write_text(text, encoding="utf-8")

    result = _run(config_path, *args, "config", "show", env=env)

    assert result.exit_code == CONFIG_ERROR
    assert "missing" in result.stderr
    assert result.stdout == ""


@pytest.mark.criterio("02-C05")
def test_missing_default_profile_is_empty(config_path):
    config_path.write_text("[profiles.example]\n", encoding="utf-8")

    assert _show(config_path, "--profile", "default")["profile"] == "default"


@pytest.mark.criterio("02-C09")
@pytest.mark.parametrize(
    ("args", "env", "named"),
    [
        ([], {"PYNTERACTA_DTM_MAX_BYTES_BILLED": "abc"}, "PYNTERACTA_DTM_MAX_BYTES_BILLED"),
        (["--max-bytes-billed", "0"], None, "--max-bytes-billed"),
        (["--session-store", "vault"], None, "--session-store"),
        (["--project", "Example"], None, "--project"),
        ([], {"PYNTERACTA_DTM_READ_DATASET": "example_same"}, "PYNTERACTA_DTM_READ_DATASET"),
    ],
    ids=["env-int", "cli-zero", "cli-store", "cli-project", "env-same-dataset"],
)
def test_invalid_variable_or_option_exits_with_3(config_path, args, env, named):
    config_path.write_text(
        '[profiles.default]\ncustom_dataset = "example_same"\n', encoding="utf-8"
    )

    result = _run(config_path, *args, "config", "show", env=env)

    assert result.exit_code == CONFIG_ERROR
    assert named in result.stderr


@pytest.mark.criterio("02-C13")
def test_show_as_a_table(config_path):
    for args in ([], ["--output", "table"]):
        result = _run(config_path, *args, "config", "show")

        assert result.exit_code == 0
        assert "Source" in result.stdout
        assert "max_bytes_billed" in result.stdout
        with pytest.raises(json.JSONDecodeError):
            json.loads(result.stdout)


@pytest.mark.criterio("02-C13")
def test_unknown_output_format_is_a_usage_error(config_path):
    result = _run(config_path, "--output", "yaml", "config", "show")

    assert result.exit_code == USAGE_ERROR


@pytest.mark.criterio("02-C13")
def test_config_without_subcommand_shows_help(config_path):
    result = _run(config_path, "config")

    assert "show" in result.stdout + result.stderr


SAMPLE = """\
current_profile = "example"

[profiles.example]
project = "example-project-123"
max_bytes_billed = 2048
content_dir = "~/example-content"

[profiles.other]

[profiles.default]
read_dataset = "example_read"
"""
GENERIC_ERROR = 1


@pytest.fixture
def sample(config_path):
    config_path.write_text(SAMPLE, encoding="utf-8")
    return config_path


@pytest.mark.criterio("02-C11")
def test_get_prints_the_value_written_in_the_file(sample):
    result = _run(sample, "config", "get", "project")
    as_path = _run(sample, "config", "get", "content_dir")

    assert result.exit_code == 0
    assert result.stdout == "example-project-123\n"
    assert as_path.stdout == "~/example-content\n"


@pytest.mark.criterio("02-C11")
def test_get_uses_the_chosen_profile(sample):
    result = _run(sample, "--profile", "default", "config", "get", "read_dataset")

    assert result.stdout == "example_read\n"


@pytest.mark.criterio("02-C11")
def test_get_of_a_key_not_set_exits_with_1(sample):
    result = _run(sample, "config", "get", "session_dir")

    assert result.exit_code == GENERIC_ERROR
    assert "session_dir" in result.stderr
    assert result.stdout == ""


@pytest.mark.criterio("02-C11")
def test_get_without_file_exits_with_1(config_path):
    result = _run(config_path, "config", "get", "project")

    assert result.exit_code == GENERIC_ERROR


@pytest.mark.criterio("02-C11")
def test_get_of_an_unknown_key_exits_with_3(sample):
    result = _run(sample, "config", "get", "bogus")

    assert result.exit_code == CONFIG_ERROR
    assert "bogus" in result.stderr


@pytest.mark.criterio("02-C05")
def test_get_on_a_missing_profile_exits_with_3(sample):
    result = _run(sample, "--profile", "missing", "config", "get", "project")

    assert result.exit_code == CONFIG_ERROR
    assert "missing" in result.stderr


@pytest.mark.criterio("02-C13")
def test_get_as_json(sample):
    result = _run(sample, "--output", "json", "config", "get", "max_bytes_billed")

    assert json.loads(result.stdout) == {
        "profile": "example",
        "key": "max_bytes_billed",
        "value": 2048,
    }


@pytest.mark.criterio("02-C13")
def test_list_as_json(sample):
    result = _run(sample, "--output", "json", "config", "list")

    assert result.exit_code == 0
    assert json.loads(result.stdout) == {
        "current_profile": "example",
        "profiles": {
            "example": {
                "project": "example-project-123",
                "max_bytes_billed": 2048,
                "content_dir": "~/example-content",
            },
            "other": {},
            "default": {"read_dataset": "example_read"},
        },
    }


@pytest.mark.criterio("02-C13")
def test_list_as_a_table_marks_the_current_profile(sample):
    for args in ([], ["--output", "table"]):
        result = _run(sample, *args, "config", "list")

        assert result.exit_code == 0
        assert "Profile" in result.stdout
        assert "example *" in result.stdout
        assert "other" in result.stdout
        with pytest.raises(json.JSONDecodeError):
            json.loads(result.stdout)


@pytest.mark.criterio("02-C13")
def test_list_without_file_is_empty(config_path):
    result = _run(config_path, "--output", "json", "config", "list")

    assert json.loads(result.stdout) == {"current_profile": "default", "profiles": {}}


@pytest.mark.criterio("02-C10")
@pytest.mark.parametrize(
    ("content", "named"),
    [("[profiles.example\n", None), ('[profiles.example]\nprojekt = "x"\n', "projekt")],
    ids=["invalid-toml", "unknown-key"],
)
@pytest.mark.parametrize(
    "command",
    [["show"], ["list"], ["get", "project"]],
    ids=["show", "list", "get"],
)
def test_reading_commands_reject_an_unreadable_file(config_path, content, named, command):
    config_path.write_text(content, encoding="utf-8")
    before = config_path.read_bytes()

    result = _run(config_path, "--profile", "example", "config", *command)

    assert result.exit_code == CONFIG_ERROR
    assert str(config_path) in result.stderr.replace("\n", "")
    if named:
        assert named in result.stderr
    assert config_path.read_bytes() == before


def _toml(path):
    return tomllib.loads(path.read_text(encoding="utf-8"))


@pytest.mark.criterio("02-C06")
def test_set_creates_file_directory_and_profile(tmp_path):
    path = tmp_path / "new" / "config.toml"

    result = _run(path, "config", "set", "project", "example-project-123")

    assert result.exit_code == 0
    assert "project" in result.stdout
    assert "'default'" in result.stdout
    assert _toml(path) == {"profiles": {"default": {"project": "example-project-123"}}}


@pytest.mark.criterio("02-C06")
def test_set_keeps_the_rest_of_the_file(sample):
    commented = "# commento in testa\n" + SAMPLE
    sample.write_text(commented, encoding="utf-8")

    result = _run(sample, "config", "set", "read_dataset", "example_new")

    assert result.exit_code == 0
    text = sample.read_text(encoding="utf-8")
    assert text.replace('read_dataset = "example_new"\n', "", 1) == commented


@pytest.mark.criterio("02-C06")
def test_set_writes_an_integer_and_creates_a_named_profile(sample):
    result = _run(sample, "--profile", "fresh", "config", "set", "max_bytes_billed", "4096")

    assert result.exit_code == 0
    stored = _toml(sample)["profiles"]["fresh"]["max_bytes_billed"]
    assert type(stored) is int


@pytest.mark.criterio("02-C07")
@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("bogus", "x"),
        ("project", "Example"),
        ("read_dataset", "example-read"),
        ("custom_dataset", "example_read"),
        ("max_bytes_billed", "abc"),
        ("max_bytes_billed", "0"),
        ("max_bytes_billed", "-1"),
        ("session_store", "vault"),
        ("session_store", "file"),
    ],
)
def test_invalid_set_exits_with_3_and_keeps_the_file(sample, key, value):
    before = sample.read_bytes()

    # Un valore che comincia con "-" va dopo "--", come per ogni argomento di Click.
    result = _run(sample, "--profile", "default", "config", "set", "--", key, value)

    assert result.exit_code == CONFIG_ERROR
    assert key in result.stderr
    assert sample.read_bytes() == before


@pytest.mark.criterio("02-C07")
def test_invalid_set_does_not_create_the_file(config_path):
    result = _run(config_path, "config", "set", "max_bytes_billed", "0")

    assert result.exit_code == CONFIG_ERROR
    assert not config_path.exists()


@pytest.mark.criterio("02-C08")
def test_session_dir_then_file_store_and_expanded_paths(config_path, tmp_path):
    steps = [
        ("session_dir", "~/example-sessions"),
        ("session_store", "file"),
        ("content_dir", "~/example-content"),
        ("export_dir", "~/example-exports"),
    ]
    for key, value in steps:
        assert _run(config_path, "config", "set", key, value).exit_code == 0

    fields = _show(config_path)["fields"]
    home = _show(config_path)["fields"]["session_dir"]["value"].removesuffix("/example-sessions")
    assert fields["session_store"]["value"] == "file"
    assert "~" not in home
    assert fields["content_dir"]["value"] == f"{home}/example-content"
    assert fields["export_dir"]["value"] == f"{home}/example-exports"


@pytest.mark.criterio("02-C12")
def test_add_use_and_remove_profiles(config_path):
    assert _run(config_path, "config", "add-profile", "example").exit_code == 0
    assert _toml(config_path) == {"profiles": {"example": {}}}
    assert _run(config_path, "config", "add-profile", "example").exit_code == CONFIG_ERROR

    assert _run(config_path, "config", "use-profile", "example").exit_code == 0
    assert _toml(config_path)["current_profile"] == "example"
    assert _run(config_path, "config", "use-profile", "missing").exit_code == CONFIG_ERROR

    assert _run(config_path, "config", "add-profile", "other").exit_code == 0
    assert _run(config_path, "config", "remove-profile", "other").exit_code == 0
    assert _toml(config_path)["current_profile"] == "example"

    removed = _run(config_path, "config", "remove-profile", "example")
    assert removed.exit_code == 0
    assert "default" in removed.stdout
    assert _toml(config_path).get("profiles", {}) == {}
    assert _toml(config_path)["current_profile"] == "default"

    missing = _run(config_path, "config", "remove-profile", "missing")
    assert missing.exit_code == CONFIG_ERROR
    assert "missing" in missing.stderr


@pytest.mark.criterio("02-C10")
@pytest.mark.parametrize(
    ("content", "named"),
    [("[profiles.example\n", None), ('[profiles.example]\nprojekt = "x"\n', "projekt")],
    ids=["invalid-toml", "unknown-key"],
)
@pytest.mark.parametrize(
    "command",
    [
        ["set", "project", "example-abc"],
        ["add-profile", "new"],
        ["remove-profile", "example"],
        ["use-profile", "example"],
    ],
    ids=["set", "add-profile", "remove-profile", "use-profile"],
)
def test_writing_commands_never_touch_an_unreadable_file(config_path, content, named, command):
    config_path.write_text(content, encoding="utf-8")
    before = config_path.read_bytes()

    result = _run(config_path, "config", *command)

    assert result.exit_code == CONFIG_ERROR
    assert str(config_path) in result.stderr.replace("\n", "")
    if named:
        assert named in result.stderr
    assert config_path.read_bytes() == before


# --- Caratterizzazione di `config show` e `config get` (spec 05, T02) ------------------------

FULL = """\
current_profile = "example"

[profiles.example]
project = "example-project-123"
read_dataset = "example_read"
custom_dataset = "example_custom"
google_client_id = "example-client.apps.example.com"
session_store = "keychain"
max_bytes_billed = 2048
content_dir = "/example/content"
pynteracta_profile = "example-interacta"
export_dir = "/example/exports"
"""

FULL_VALUES = {
    "project": ("example-project-123", "file"),
    "read_dataset": ("example_read", "file"),
    "custom_dataset": ("example_custom", "file"),
    "google_client_id": ("example-client.apps.example.com", "file"),
    "session_store": ("keychain", "file"),
    "session_dir": (None, None),
    "max_bytes_billed": (2048, "file"),
    "content_dir": ("/example/content", "file"),
    "pynteracta_profile": ("example-interacta", "file"),
    "export_dir": ("/example/exports", "file"),
}


def _table_cells(stdout):
    return {
        cells[0]: cells[1:]
        for cells in (
            [cell.strip() for cell in line.split("│")[1:-1]]
            for line in stdout.splitlines()
            if line.startswith("│")
        )
    }


@pytest.fixture
def full(config_path):
    config_path.write_text(FULL, encoding="utf-8")
    return config_path


@pytest.mark.criterio("02-C13")
def test_show_json_reports_every_field_of_a_full_profile(full):
    fields = _show(full)["fields"]

    for name, (value, source) in FULL_VALUES.items():
        assert fields[name] == {"value": value, "source": source}, name


@pytest.mark.criterio("02-C13")
def test_show_table_reports_every_field_of_a_full_profile(full):
    result = _run(full, "config", "show")
    cells = _table_cells(result.stdout)

    assert result.exit_code == 0
    for name, (value, source) in FULL_VALUES.items():
        assert cells[name] == ["" if value is None else str(value), source or ""], name


@pytest.mark.criterio("02-C11")
@pytest.mark.parametrize("name", [n for n, (v, _) in FULL_VALUES.items() if v is not None])
def test_get_prints_every_field_of_a_full_profile(full, name):
    value = FULL_VALUES[name][0]
    text = _run(full, "config", "get", name)
    as_json = _run(full, "--output", "json", "config", "get", name)

    assert text.stdout == f"{value}\n"
    assert json.loads(as_json.stdout) == {"profile": "example", "key": name, "value": value}


# --- Cartella dei file esportati (spec 09) ----------------------------------------------------


@pytest.mark.criterio("09-C12")
def test_export_dir_from_file_variable_and_option(config_path):
    config_path.write_text(
        '[profiles.default]\nexport_dir = "/example/from-file"\n', encoding="utf-8"
    )
    env = {"PYNTERACTA_DTM_EXPORT_DIR": "/example/from-env"}

    cli = _show(config_path, "--export-dir", "/example/from-cli", env=env)["fields"]["export_dir"]
    from_env = _show(config_path, env=env)["fields"]["export_dir"]
    from_file = _show(config_path)["fields"]["export_dir"]

    assert cli == {"value": "/example/from-cli", "source": "cli"}
    assert from_env == {"value": "/example/from-env", "source": "env"}
    assert from_file == {"value": "/example/from-file", "source": "file"}


@pytest.mark.criterio("09-C12")
def test_export_dir_without_a_value_has_no_source(config_path):
    assert _show(config_path)["fields"]["export_dir"] == {"value": None, "source": None}


@pytest.mark.criterio("09-C12")
def test_export_dir_with_config_set_get_and_show(config_path):
    assert _run(config_path, "config", "set", "export_dir", "~/example-exports").exit_code == 0

    assert _toml(config_path)["profiles"]["default"]["export_dir"] == "~/example-exports"
    assert _run(config_path, "config", "get", "export_dir").stdout == "~/example-exports\n"
    shown = _show(config_path)["fields"]["export_dir"]
    assert shown["source"] == "file"
    assert shown["value"].endswith("/example-exports")
    assert "~" not in shown["value"]
    table = _run(config_path, "config", "show")
    assert "export_dir" in table.stdout


# --- Resa in tabella (spec 12) ---------------------------------------------------------------


@pytest.mark.criterio("12-C12")
@pytest.mark.criterio("12-C13")
def test_show_and_list_have_the_same_text_for_lists_and_bytes(config_path):
    _run(config_path, "config", "set", "hidden_columns", "a, b")
    _run(config_path, "config", "set", "max_bytes_billed", "2048")

    show = {row[0]: row[1] for row in table_rows(_run(config_path, "config", "show").stdout)}
    listed = {row[1]: row[2] for row in table_rows(_run(config_path, "config", "list").stdout)}
    as_json = json.loads(_run(config_path, "-o", "json", "config", "list").stdout)

    assert show["hidden_columns"] == listed["hidden_columns"] == "a, b"
    assert show["max_bytes_billed"] == listed["max_bytes_billed"] == "2048"
    assert _run(config_path, "config", "get", "max_bytes_billed").stdout == "2048\n"
    assert as_json["profiles"]["default"]["hidden_columns"] == ["a", "b"]
