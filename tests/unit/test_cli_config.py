# SPDX-License-Identifier: Apache-2.0
"""Comandi `config` e opzioni globali della CLI (spec 02)."""

import json

import pytest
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
