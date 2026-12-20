# SPDX-License-Identifier: Apache-2.0
"""Modelli della configurazione: famiglia degli errori e regole dei campi (spec 02)."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from pynteracta_dtm.config import Config, Profile
from pynteracta_dtm.exceptions import ConfigurationError, DtmError


@pytest.mark.criterio("02-C14")
def test_configuration_error_belongs_to_the_package_error_family():
    assert issubclass(ConfigurationError, DtmError)
    assert issubclass(DtmError, Exception)
    assert not issubclass(DtmError, (OSError, ValueError))


GIB = 1_073_741_824


def _error_fields(excinfo: pytest.ExceptionInfo[ValidationError]) -> set[str]:
    return {str(error["loc"][0]) if error["loc"] else "" for error in excinfo.value.errors()}


@pytest.mark.criterio("02-C01")
def test_profile_defaults():
    profile = Profile()

    assert profile.session_store == "keychain"
    assert profile.max_bytes_billed == GIB
    assert profile.project is None
    assert profile.read_dataset is None
    assert profile.custom_dataset is None
    assert profile.google_client_id is None
    assert profile.session_dir is None
    assert profile.content_dir is None
    assert profile.pynteracta_profile is None


@pytest.mark.criterio("02-C07")
@pytest.mark.parametrize("project", ["example-project-123", "abcdef", "a" * 30, "example1"])
def test_valid_project_ids(project):
    assert Profile(project=project).project == project


@pytest.mark.criterio("02-C07")
@pytest.mark.parametrize(
    "project",
    ["abcde", "a" * 31, "1example", "Example-project", "example-project-", "example_project", ""],
)
def test_invalid_project_ids(project):
    with pytest.raises(ValidationError) as excinfo:
        Profile(project=project)

    assert _error_fields(excinfo) == {"project"}


@pytest.mark.criterio("02-C07")
@pytest.mark.parametrize("field", ["read_dataset", "custom_dataset"])
@pytest.mark.parametrize("dataset", ["example_read", "Example_2", "_x", "a" * 1024])
def test_valid_dataset_names(field, dataset):
    assert getattr(Profile.model_validate({field: dataset}), field) == dataset


@pytest.mark.criterio("02-C07")
@pytest.mark.parametrize("field", ["read_dataset", "custom_dataset"])
@pytest.mark.parametrize("dataset", ["example-read", "example.read", "a" * 1025, ""])
def test_invalid_dataset_names(field, dataset):
    with pytest.raises(ValidationError) as excinfo:
        Profile.model_validate({field: dataset})

    assert _error_fields(excinfo) == {field}


@pytest.mark.criterio("02-C07")
def test_datasets_must_differ():
    with pytest.raises(ValidationError) as excinfo:
        Profile(read_dataset="example_same", custom_dataset="example_same")

    assert "read_dataset" in str(excinfo.value)
    assert "custom_dataset" in str(excinfo.value)


@pytest.mark.criterio("02-C07")
@pytest.mark.parametrize(
    ("raw", "expected"), [(2048, 2048), ("2048", 2048), (" 10 ", 10)], ids=["int", "text", "spaced"]
)
def test_max_bytes_billed_accepts_integers_and_numeric_text(raw, expected):
    value = Profile.model_validate({"max_bytes_billed": raw}).max_bytes_billed

    assert value == expected
    assert type(value) is int


@pytest.mark.criterio("02-C07")
@pytest.mark.parametrize(
    "raw",
    [0, -1, "0", "-1", "abc", "", 1.5, 2048.0, "1.5", True, False],
    ids=[
        "0",
        "-1",
        "text-0",
        "text-minus-1",
        "abc",
        "empty",
        "1.5",
        "float",
        "text-1.5",
        "true",
        "false",
    ],
)
def test_max_bytes_billed_rejects_everything_else(raw):
    with pytest.raises(ValidationError) as excinfo:
        Profile.model_validate({"max_bytes_billed": raw})

    assert _error_fields(excinfo) == {"max_bytes_billed"}


@pytest.mark.criterio("02-C07")
def test_session_store_values():
    assert Profile(session_store="keychain").session_store == "keychain"
    with pytest.raises(ValidationError) as excinfo:
        Profile.model_validate({"session_store": "vault"})

    assert _error_fields(excinfo) == {"session_store"}


@pytest.mark.criterio("02-C07")
def test_file_session_needs_a_directory():
    with pytest.raises(ValidationError) as excinfo:
        Profile(session_store="file")

    assert "session_dir" in str(excinfo.value)


@pytest.mark.criterio("02-C08")
def test_session_dir_is_allowed_with_the_keychain_and_used_with_file():
    assert Profile(session_dir=Path("/srv/example")).session_store == "keychain"
    profile = Profile(session_store="file", session_dir=Path("/srv/example"))

    assert profile.session_dir == Path("/srv/example")


@pytest.mark.criterio("02-C08")
@pytest.mark.parametrize("field", ["session_dir", "content_dir", "export_dir"])
def test_paths_expand_the_user_directory(field):
    profile = Profile.model_validate({field: "~/example-dir"})

    assert getattr(profile, field) == Path.home() / "example-dir"


@pytest.mark.criterio("02-C07")
@pytest.mark.parametrize("field", ["google_client_id", "pynteracta_profile"])
def test_text_fields_must_not_be_empty(field):
    with pytest.raises(ValidationError) as excinfo:
        Profile.model_validate({field: ""})

    assert _error_fields(excinfo) == {field}


@pytest.mark.criterio("02-C10")
def test_unknown_keys_are_rejected():
    with pytest.raises(ValidationError) as profile_error:
        Profile.model_validate({"client_secret": "example"})
    with pytest.raises(ValidationError) as config_error:
        Config.model_validate({"bogus": 1})

    assert _error_fields(profile_error) == {"client_secret"}
    assert _error_fields(config_error) == {"bogus"}


def test_config_defaults():
    config = Config()

    assert config.current_profile == "default"
    assert config.profiles == {}


# --- Cartella dei file esportati (spec 09) ----------------------------------------------------


@pytest.mark.criterio("09-C12")
def test_export_dir_has_no_default_and_expands_the_user_directory():
    assert Profile().export_dir is None
    assert Profile(export_dir=Path("/srv/example-exports")).export_dir == Path(
        "/srv/example-exports"
    )
    expanded = Profile.model_validate({"export_dir": "~/example-exports"}).export_dir
    assert expanded == Path.home() / "example-exports"


@pytest.mark.criterio("09-C12")
def test_a_config_file_without_export_dir_stays_valid():
    config = Config.model_validate({"profiles": {"example": {"content_dir": "/example/content"}}})

    assert config.profiles["example"].export_dir is None
    assert "export_dir" not in config.profiles["example"].model_fields_set
