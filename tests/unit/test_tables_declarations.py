# SPDX-License-Identifier: Apache-2.0
"""Dichiarazioni delle tabelle materializzate e loro controllo locale (spec 08)."""

from __future__ import annotations

import pytest

from pynteracta_dtm import _tables
from pynteracta_dtm.exceptions import ConfigurationError, DeclarationError
from pynteracta_dtm.tables import TableDeclaration

SOURCE_SQL = "SELECT 1 AS example_n FROM `example-project`.`example_read`.`example_x`"


@pytest.fixture
def repo(content_repo):
    content_repo.write("example_source", SOURCE_SQL)
    return content_repo


def read(repo, name, text):
    return _tables.read_declaration(repo.write_table(name, text))


def problems(repo):
    target = _tables.table_target(repo.profile())
    declarations, unreadable = _tables.load_declarations(_tables.declaration_paths(target))
    found = dict(unreadable)
    for name, declaration in declarations.items():
        if reason := _tables.local_problem(target, declaration):
            found[name] = reason
    return declarations, found


@pytest.mark.criterio("08-C07")
def test_a_replace_declaration_with_the_defaults(repo):
    found = read(repo, "example_t", 'source = "example_source"\nmode = "replace"\n')

    assert found == TableDeclaration("example_t", "example_source", "replace")
    assert (found.day_column, found.zone) == (None, None)


@pytest.mark.criterio("08-C07")
def test_a_history_declaration_with_every_key(repo):
    text = (
        'source = "example_source"\nmode = "history"\ndescription = "Example"\n'
        'max_bytes_billed = 1000\ndate_column = "example_day"\n'
        'timezone = "Europe/Rome"\nretention_days = 30\n'
    )

    found = read(repo, "example_h", text)

    assert found == TableDeclaration(
        "example_h",
        "example_source",
        "history",
        description="Example",
        max_bytes_billed=1000,
        date_column="example_day",
        timezone="Europe/Rome",
        retention_days=30,
    )
    assert (found.day_column, found.zone) == ("example_day", "Europe/Rome")


@pytest.mark.criterio("08-C07")
def test_history_defaults(repo):
    found = read(repo, "example_h", 'source = "example_source"\nmode = "history"\n')

    assert (found.day_column, found.zone) == ("snapshot_date", "UTC")


BASE = 'source = "example_source"\nmode = "history"\n'


@pytest.mark.criterio("08-C07")
@pytest.mark.parametrize(
    ("text", "reason"),
    [
        ("source = ", "not valid TOML"),
        ('mode = "replace"\n', "'source' is missing"),
        ('source = "example_source"\n', "'mode' is missing"),
        (BASE + "example_key = 1\n", "unknown key 'example_key'"),
        ('source = "example_source"\nmode = "copy"\n', "'mode' must be"),
        ('source = 1\nmode = "replace"\n', "'source' must be the name of a view"),
        ('source = "example/x"\nmode = "replace"\n', "'source' must be the name of a view"),
        (BASE + "description = 1\n", "'description' must be text"),
        (BASE + 'timezone = "Example/Nowhere"\n', "'timezone' is not a known time zone"),
        (BASE + "timezone = 1\n", "'timezone' is not a known time zone"),
        (BASE + "retention_days = 0\n", "'retention_days' must be a positive integer"),
        (BASE + "retention_days = true\n", "'retention_days' must be a positive integer"),
        (BASE + "retention_days = 1.5\n", "'retention_days' must be a positive integer"),
        (BASE + "max_bytes_billed = -1\n", "'max_bytes_billed' must be a positive integer"),
        (BASE + 'date_column = "1 bad"\n', "'date_column' must be a column name"),
        (BASE + 'date_column = ""\n', "'date_column' must be a column name"),
        (
            'source = "example_source"\nmode = "replace"\nretention_days = 3\n',
            "'retention_days' is allowed only with mode = \"history\"",
        ),
        (
            'source = "example_source"\nmode = "replace"\ntimezone = "UTC"\n',
            "'timezone' is allowed only with mode = \"history\"",
        ),
        (
            'source = "example_source"\nmode = "replace"\ndate_column = "example_d"\n',
            "'date_column' is allowed only with mode = \"history\"",
        ),
    ],
)
def test_declarations_that_are_not_valid(repo, text, reason):
    with pytest.raises(DeclarationError) as raised:
        read(repo, "example_t", text)

    assert reason in raised.value.reason
    assert raised.value.name == "example_t"


@pytest.mark.criterio("08-C07")
def test_bytes_that_are_not_utf8_and_a_bad_name(repo):
    repo.tables.mkdir()
    path = repo.tables / "example_t.toml"
    path.write_bytes(b"\xff")
    with pytest.raises(DeclarationError, match="not UTF-8"):
        _tables.read_declaration(path)
    bad = repo.tables / "example$t.toml"
    bad.write_text(BASE, encoding="utf-8")
    with pytest.raises(DeclarationError, match="not a valid table name"):
        _tables.read_declaration(bad)


@pytest.mark.criterio("08-C07")
def test_local_problems_of_the_source_and_of_the_name(repo):
    repo.write("example_bad", "DELETE FROM `example-project`.`example_custom`.`example_x`")
    repo.write("example_clash", SOURCE_SQL)
    repo.write_table("example_ok", BASE)
    repo.write_table("example_nofile", 'source = "example_missing"\nmode = "replace"\n')
    repo.write_table("example_badfile", 'source = "example_bad"\nmode = "replace"\n')
    repo.write_table("example_clash", BASE)
    repo.write_table("example_broken", "source = ")

    declarations, found = problems(repo)

    assert set(declarations) == {"example_ok", "example_nofile", "example_badfile", "example_clash"}
    assert set(found) == {"example_nofile", "example_badfile", "example_clash", "example_broken"}
    assert "'example_missing' has no file in views/" in found["example_nofile"]
    assert "the file of the source view 'example_bad' is not valid" in found["example_badfile"]
    assert "a view file has the same name" in found["example_clash"]
    assert "not valid TOML" in found["example_broken"]


@pytest.mark.criterio("08-C07")
def test_other_files_and_folders_in_tables_are_ignored(repo):
    repo.write_table("example_t", BASE)
    (repo.tables / "README.md").write_text("x", encoding="utf-8")
    (repo.tables / "example_dir.toml").mkdir()
    (repo.tables / "sub").mkdir()
    (repo.tables / "sub" / "example_u.toml").write_text(BASE, encoding="utf-8")

    target = _tables.table_target(repo.profile())

    assert list(_tables.declaration_paths(target)) == ["example_t"]


@pytest.mark.criterio("08-C07")
def test_missing_tables_folder_means_no_declarations_and_a_file_is_an_error(repo):
    target = _tables.table_target(repo.profile())
    assert _tables.declaration_paths(target) == {}

    (repo.path / "tables").write_text("x", encoding="utf-8")
    with pytest.raises(ConfigurationError, match="is not a directory"):
        _tables.table_target(repo.profile())


PROFILE_LIMIT = 5000


@pytest.mark.criterio("08-C11")
def test_the_effective_limit_is_the_lower_one(repo):
    target = _tables.table_target(repo.profile(max_bytes_billed=str(PROFILE_LIMIT)))
    lower = TableDeclaration("example_t", "example_source", "replace", max_bytes_billed=1000)
    higher = TableDeclaration("example_t", "example_source", "replace", max_bytes_billed=9000)
    plain = TableDeclaration("example_t", "example_source", "replace")

    assert _tables.effective_limit(target, lower) == (1000, None)
    assert _tables.effective_limit(target, plain) == (PROFILE_LIMIT, None)
    limit, warning = _tables.effective_limit(target, higher)
    assert limit == PROFILE_LIMIT
    assert "higher than the limit of the profile" in warning
