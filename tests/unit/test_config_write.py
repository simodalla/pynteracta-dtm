# SPDX-License-Identifier: Apache-2.0
"""Scritture del file di configurazione dalla libreria (spec 02)."""

import tomllib

import pytest

from pynteracta_dtm.config import (
    add_profile,
    remove_profile,
    resolve_profile,
    set_profile_value,
    use_profile,
)
from pynteracta_dtm.exceptions import ConfigurationError

COMMENTED = """\
# configurazione di prova
current_profile = "example"

[profiles.example]
# progetto finto
project = "example-project-123"

[profiles.other]
read_dataset = "example_other"  # commento in linea
"""


def _read(path):
    return tomllib.loads(path.read_text(encoding="utf-8"))


@pytest.fixture
def config_path(tmp_path):
    return tmp_path / "nested" / "dir" / "config.toml"


@pytest.mark.criterio("02-C06")
def test_set_creates_file_directory_and_profile(config_path):
    set_profile_value("project", "example-project-123", config_file=config_path)

    assert _read(config_path) == {"profiles": {"default": {"project": "example-project-123"}}}


@pytest.mark.criterio("02-C06")
def test_set_keeps_comments_and_other_profiles(config_path):
    config_path.parent.mkdir(parents=True)
    config_path.write_text(COMMENTED, encoding="utf-8")

    set_profile_value("read_dataset", "example_read", config_file=config_path)

    text = config_path.read_text(encoding="utf-8")
    assert text.replace('read_dataset = "example_read"\n', "", 1) == COMMENTED
    assert _read(config_path)["profiles"]["example"]["read_dataset"] == "example_read"


@pytest.mark.criterio("02-C06")
def test_set_writes_integers_as_integers(config_path):
    set_profile_value("max_bytes_billed", "2048", config_file=config_path)

    stored = _read(config_path)["profiles"]["default"]["max_bytes_billed"]
    assert stored == int("2048")
    assert type(stored) is int


@pytest.mark.criterio("02-C06")
def test_set_on_a_named_profile_creates_it(config_path):
    config_path.parent.mkdir(parents=True)
    config_path.write_text(COMMENTED, encoding="utf-8")

    set_profile_value("project", "example-new", profile="new", config_file=config_path)

    assert _read(config_path)["profiles"]["new"] == {"project": "example-new"}


@pytest.mark.criterio("02-C06")
def test_set_returns_the_profile_name(config_path):
    assert set_profile_value("project", "example-abc", config_file=config_path) == "default"


@pytest.mark.criterio("02-C07")
@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("projekt", "example-project-123"),
        ("project", "Example"),
        ("read_dataset", "example-read"),
        ("custom_dataset", "example_other"),
        ("max_bytes_billed", "abc"),
        ("max_bytes_billed", "0"),
        ("max_bytes_billed", "-1"),
        ("session_store", "vault"),
        ("session_store", "file"),
    ],
)
def test_invalid_set_leaves_the_file_untouched(config_path, key, value):
    config_path.parent.mkdir(parents=True)
    config_path.write_text(
        '# commento\n[profiles.default]\nread_dataset = "example_other"\n', encoding="utf-8"
    )
    before = config_path.read_bytes()

    with pytest.raises(ConfigurationError) as excinfo:
        set_profile_value(key, value, config_file=config_path)

    assert f"'{key}'" in str(excinfo.value)
    assert config_path.read_bytes() == before


@pytest.mark.criterio("02-C07")
def test_invalid_set_does_not_create_the_file(config_path):
    with pytest.raises(ConfigurationError):
        set_profile_value("max_bytes_billed", "0", config_file=config_path)

    assert not config_path.exists()
    assert not config_path.parent.exists()


@pytest.mark.criterio("02-C08")
def test_session_dir_then_file_store(config_path):
    set_profile_value("session_dir", "~/example-sessions", config_file=config_path)
    set_profile_value("session_store", "file", config_file=config_path)
    set_profile_value("content_dir", "~/example-content", config_file=config_path)

    raw = _read(config_path)["profiles"]["default"]
    assert raw["session_dir"] == "~/example-sessions"
    settings = resolve_profile(config_file=config_path).settings
    assert settings.session_store == "file"
    assert str(settings.session_dir).endswith("example-sessions")
    assert "~" not in str(settings.session_dir)


@pytest.mark.criterio("02-C12")
def test_add_profile(config_path):
    add_profile("example", config_file=config_path)

    assert _read(config_path) == {"profiles": {"example": {}}}
    with pytest.raises(ConfigurationError) as excinfo:
        add_profile("example", config_file=config_path)
    assert "'example'" in str(excinfo.value)


@pytest.mark.criterio("02-C12")
def test_use_profile(config_path):
    config_path.parent.mkdir(parents=True)
    config_path.write_text(COMMENTED, encoding="utf-8")

    use_profile("other", config_file=config_path)

    assert _read(config_path)["current_profile"] == "other"
    with pytest.raises(ConfigurationError) as excinfo:
        use_profile("missing", config_file=config_path)
    assert "'missing'" in str(excinfo.value)


@pytest.mark.criterio("02-C12")
def test_remove_a_profile_that_is_not_current(config_path):
    config_path.parent.mkdir(parents=True)
    config_path.write_text(COMMENTED, encoding="utf-8")

    assert remove_profile("other", config_file=config_path) is False

    raw = _read(config_path)
    assert "other" not in raw["profiles"]
    assert raw["current_profile"] == "example"


@pytest.mark.criterio("02-C12")
def test_remove_the_current_profile_resets_to_default(config_path):
    config_path.parent.mkdir(parents=True)
    config_path.write_text(COMMENTED, encoding="utf-8")

    assert remove_profile("example", config_file=config_path) is True

    raw = _read(config_path)
    assert "example" not in raw["profiles"]
    assert raw["current_profile"] == "default"


@pytest.mark.criterio("02-C12")
def test_remove_a_missing_profile_is_an_error(config_path):
    with pytest.raises(ConfigurationError) as excinfo:
        remove_profile("missing", config_file=config_path)

    assert "'missing'" in str(excinfo.value)
    assert not config_path.exists()


@pytest.mark.criterio("02-C10")
@pytest.mark.parametrize(
    "content", ["[profiles.example\n", '[profiles.example]\nprojekt = "example"\n']
)
@pytest.mark.parametrize(
    "write",
    [
        lambda path: set_profile_value("project", "example-abc", config_file=path),
        lambda path: add_profile("new", config_file=path),
        lambda path: remove_profile("example", config_file=path),
        lambda path: use_profile("example", config_file=path),
    ],
    ids=["set", "add-profile", "remove-profile", "use-profile"],
)
def test_writes_never_touch_an_unreadable_file(config_path, content, write):
    config_path.parent.mkdir(parents=True)
    config_path.write_text(content, encoding="utf-8")
    before = config_path.read_bytes()

    with pytest.raises(ConfigurationError) as excinfo:
        write(config_path)

    assert str(config_path) in str(excinfo.value)
    assert config_path.read_bytes() == before


@pytest.mark.criterio("02-C12")
def test_use_profile_adds_current_profile_at_the_top_level(config_path):
    config_path.parent.mkdir(parents=True)
    config_path.write_text("[profiles.a]\n\n[profiles.b]\n", encoding="utf-8")

    use_profile("b", config_file=config_path)

    assert _read(config_path) == {"current_profile": "b", "profiles": {"a": {}, "b": {}}}


@pytest.mark.criterio("09-C12")
def test_export_dir_is_written_as_given_and_resolved_expanded(config_path):
    set_profile_value("export_dir", "~/example-exports", config_file=config_path)

    assert _read(config_path)["profiles"]["default"]["export_dir"] == "~/example-exports"
    resolved = resolve_profile(config_file=config_path)
    assert str(resolved.settings.export_dir).endswith("example-exports")
    assert "~" not in str(resolved.settings.export_dir)
    assert resolved.sources["export_dir"] == "file"
