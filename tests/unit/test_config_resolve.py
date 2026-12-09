# SPDX-License-Identifier: Apache-2.0
"""Caricamento del file e risoluzione del profilo dalla libreria (spec 02)."""

import pytest

from pynteracta_dtm.config import (
    Config,
    Profile,
    ResolvedProfile,
    load_config,
    resolve_profile,
    resolve_profile_name,
)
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


GIB = 1_073_741_824


def _write(path, text):
    path.write_text(text, encoding="utf-8")
    return path


@pytest.fixture
def config_path(tmp_path):
    return tmp_path / "config.toml"


@pytest.mark.criterio("02-C01")
def test_without_file_and_variables_the_default_profile_has_the_defaults(config_path):
    resolved = resolve_profile(config_file=config_path)

    assert resolved.name == "default"
    assert resolved.config_file == config_path
    assert resolved.settings.session_store == "keychain"
    assert resolved.settings.max_bytes_billed == GIB
    assert resolved.sources["session_store"] == "default"
    assert resolved.sources["max_bytes_billed"] == "default"
    for field in ("project", "read_dataset", "custom_dataset", "content_dir"):
        assert getattr(resolved.settings, field) is None
        assert resolved.sources[field] is None


@pytest.mark.criterio("02-C03")
def test_precedence_is_file_then_environment_then_overrides(config_path, monkeypatch):
    _write(config_path, '[profiles.default]\nproject = "example-file"\n')

    from_file = resolve_profile(config_file=config_path)
    monkeypatch.setenv("PYNTERACTA_DTM_PROJECT", "example-env")
    from_env = resolve_profile(config_file=config_path)
    from_cli = resolve_profile(config_file=config_path, overrides={"project": "example-cli"})

    assert (from_file.settings.project, from_file.sources["project"]) == ("example-file", "file")
    assert (from_env.settings.project, from_env.sources["project"]) == ("example-env", "env")
    assert (from_cli.settings.project, from_cli.sources["project"]) == ("example-cli", "cli")


@pytest.mark.criterio("02-C03")
@pytest.mark.parametrize("blank", ["", "   "])
def test_blank_environment_variable_counts_as_missing(config_path, monkeypatch, blank):
    _write(config_path, '[profiles.default]\nproject = "example-file"\n')
    monkeypatch.setenv("PYNTERACTA_DTM_PROJECT", blank)

    resolved = resolve_profile(config_file=config_path)

    assert resolved.sources["project"] == "file"


@pytest.mark.criterio("02-C03")
def test_none_overrides_are_ignored(config_path):
    _write(config_path, '[profiles.default]\nproject = "example-file"\n')

    resolved = resolve_profile(config_file=config_path, overrides={"project": None})

    assert resolved.sources["project"] == "file"


@pytest.mark.criterio("02-C04")
def test_profile_choice_order(config_path, monkeypatch):
    _write(
        config_path,
        'current_profile = "c"\n'
        '[profiles.a]\nproject = "example-aaa"\n'
        '[profiles.b]\nproject = "example-bbb"\n'
        '[profiles.c]\nproject = "example-ccc"\n',
    )

    assert resolve_profile(config_file=config_path).name == "c"
    monkeypatch.setenv("PYNTERACTA_DTM_PROFILE", "b")
    assert resolve_profile(config_file=config_path).settings.project == "example-bbb"
    resolved = resolve_profile("a", config_file=config_path)
    assert (resolved.name, resolved.settings.project) == ("a", "example-aaa")


@pytest.mark.criterio("02-C04")
def test_without_current_profile_the_default_profile_is_used(config_path):
    _write(config_path, '[profiles.default]\nproject = "example-default"\n')

    assert resolve_profile_name(None, config_file=config_path) == "default"
    assert resolve_profile(config_file=config_path).settings.project == "example-default"


@pytest.mark.criterio("02-C05")
@pytest.mark.parametrize("how", ["argument", "variable", "current_profile"])
def test_named_profile_missing_from_the_file_is_an_error(config_path, monkeypatch, how):
    text = '[profiles.example]\nproject = "example-project"\n'
    argument = None
    if how == "argument":
        argument = "missing"
    elif how == "variable":
        monkeypatch.setenv("PYNTERACTA_DTM_PROFILE", "missing")
    else:
        text = 'current_profile = "missing"\n' + text
    _write(config_path, text)

    with pytest.raises(ConfigurationError) as excinfo:
        resolve_profile(argument, config_file=config_path)

    assert "'missing'" in str(excinfo.value)
    assert str(config_path) in str(excinfo.value)


@pytest.mark.criterio("02-C05")
def test_missing_default_profile_is_empty(config_path):
    _write(config_path, '[profiles.example]\nproject = "example-project"\n')

    resolved = resolve_profile("default", config_file=config_path)

    assert resolved.settings == Profile()


@pytest.mark.criterio("02-C09")
@pytest.mark.parametrize(
    ("variable", "value", "field"),
    [
        ("PYNTERACTA_DTM_MAX_BYTES_BILLED", "abc", "max_bytes_billed"),
        ("PYNTERACTA_DTM_SESSION_STORE", "vault", "session_store"),
        ("PYNTERACTA_DTM_PROJECT", "Example", "project"),
    ],
)
def test_invalid_environment_value_names_the_variable(
    config_path, monkeypatch, variable, value, field
):
    monkeypatch.setenv(variable, value)

    with pytest.raises(ConfigurationError) as excinfo:
        resolve_profile(config_file=config_path)

    assert variable in str(excinfo.value)
    assert f"'{field}'" in str(excinfo.value)


@pytest.mark.criterio("02-C09")
@pytest.mark.parametrize(
    ("field", "value", "option"),
    [
        ("max_bytes_billed", "0", "--max-bytes-billed"),
        ("session_store", "vault", "--session-store"),
        ("read_dataset", "example-read", "--read-dataset"),
    ],
)
def test_invalid_override_names_the_option(config_path, field, value, option):
    with pytest.raises(ConfigurationError) as excinfo:
        resolve_profile(config_file=config_path, overrides={field: value})

    assert option in str(excinfo.value)


@pytest.mark.criterio("02-C09")
def test_cross_field_rule_names_every_source(config_path, monkeypatch):
    _write(config_path, '[profiles.default]\ncustom_dataset = "example_same"\n')
    monkeypatch.setenv("PYNTERACTA_DTM_READ_DATASET", "example_same")

    with pytest.raises(ConfigurationError) as excinfo:
        resolve_profile(config_file=config_path)

    message = str(excinfo.value)
    assert "PYNTERACTA_DTM_READ_DATASET" in message
    assert str(config_path) in message


@pytest.mark.criterio("02-C09")
def test_file_session_without_directory_from_an_override(config_path):
    with pytest.raises(ConfigurationError) as excinfo:
        resolve_profile(config_file=config_path, overrides={"session_store": "file"})

    assert "--session-store" in str(excinfo.value)
    assert "session_dir" in str(excinfo.value)


@pytest.mark.criterio("02-C14")
def test_resolved_profile_is_typed_and_requires_fields(config_path):
    resolved = resolve_profile(config_file=config_path, overrides={"project": "example-cli"})

    assert isinstance(resolved, ResolvedProfile)
    assert isinstance(resolved.settings, Profile)
    assert resolved.require("project") == "example-cli"
    assert resolved.require("max_bytes_billed") == GIB
    with pytest.raises(ConfigurationError) as excinfo:
        resolved.require("read_dataset")

    message = str(excinfo.value)
    assert "'read_dataset'" in message
    assert "PYNTERACTA_DTM_READ_DATASET" in message
    assert "--read-dataset" in message
    assert "'default'" in message


@pytest.mark.criterio("02-C14")
def test_require_rejects_unknown_fields(config_path):
    resolved = resolve_profile(config_file=config_path)

    with pytest.raises(KeyError):
        resolved.require("bogus")


@pytest.mark.criterio("02-C14")
def test_resolution_uses_the_environment_config_file(config_path, monkeypatch):
    _write(config_path, '[profiles.default]\nproject = "example-env-file"\n')
    monkeypatch.setenv("PYNTERACTA_DTM_CONFIG_FILE", str(config_path))

    assert resolve_profile().settings.project == "example-env-file"
