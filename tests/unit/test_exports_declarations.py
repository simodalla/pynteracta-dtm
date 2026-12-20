# SPDX-License-Identifier: Apache-2.0
"""Dichiarazioni delle esportazioni e loro controllo locale, senza rete (spec 09)."""

from __future__ import annotations

from datetime import UTC, date, datetime
from pathlib import Path

import pytest

from pynteracta_dtm import _exports, export, exports
from pynteracta_dtm.exceptions import (
    ConfigurationError,
    DtmError,
    ExportDeclarationError,
    UnknownExportError,
)
from pynteracta_dtm.exports import ExportDeclaration

SOURCE_SQL = "SELECT 1 AS example_n FROM `example-project`.`example_read`.`example_x`"
CSV = 'source = "example_source"\nformat = "csv"\n'
DATED = CSV + "dated = true\n"
NOW = datetime(2026, 12, 18, 10, tzinfo=UTC)
DAY = date(2026, 12, 18)


@pytest.fixture
def repo(content_repo):
    content_repo.write("example_source", SOURCE_SQL)
    return content_repo


def read(repo, name, text):
    return _exports.read_declaration(repo.write_export(name, text))


def checked(repo, *names, now=NOW):
    """Le dichiarazioni dopo il controllo locale, per nome."""
    target = _exports.export_target(repo.profile())
    return {found.name: found for found in _exports.local_checks(target, names, now)}


@pytest.mark.criterio("09-C05")
def test_a_declaration_with_the_defaults(repo):
    found = read(repo, "example_e", CSV)

    assert found == ExportDeclaration("example_e", "example_source", "csv")
    assert (found.dated, found.timezone, found.max_bytes_billed, found.zone) == (
        False,
        None,
        None,
        None,
    )


@pytest.mark.criterio("09-C05")
def test_a_declaration_with_every_key(repo):
    text = (
        'source = "example_source"\nformat = "parquet"\ndated = true\n'
        'timezone = "Europe/Rome"\nmax_bytes_billed = 1000\n'
    )

    found = read(repo, "example_e", text)

    assert found == ExportDeclaration(
        "example_e",
        "example_source",
        "parquet",
        dated=True,
        timezone="Europe/Rome",
        max_bytes_billed=1000,
    )
    assert found.zone == "Europe/Rome"


@pytest.mark.criterio("09-C04")
def test_the_zone_is_utc_unless_declared_and_only_when_dated(repo):
    assert read(repo, "example_a", DATED).zone == "UTC"
    assert read(repo, "example_b", CSV + "dated = false\n").zone is None


@pytest.mark.criterio("09-C05")
@pytest.mark.parametrize(
    ("text", "reason"),
    [
        ("source = ", "not valid TOML"),
        ('format = "csv"\n', "'source' is missing"),
        ('source = "example_source"\n', "'format' is missing"),
        (CSV + "example_key = 1\n", "unknown key 'example_key'"),
        (CSV + 'directory = "/example"\n', "unknown key 'directory'"),
        ('source = "example_source"\nformat = "xlsx"\n', "'format' must be one of"),
        ('source = "example_source"\nformat = 1\n', "'format' must be one of"),
        ('source = 1\nformat = "csv"\n', "'source' must be the name"),
        ('source = "example/x"\nformat = "csv"\n', "'source' must be the name"),
        (CSV + 'dated = "yes"\n', "'dated' must be true or false"),
        (CSV + "dated = 1\n", "'dated' must be true or false"),
        (DATED + 'timezone = "Example/Nowhere"\n', "'timezone' is not a known time zone"),
        (DATED + "timezone = 1\n", "'timezone' is not a known time zone"),
        (DATED + 'timezone = ""\n', "'timezone' is not a known time zone"),
        (CSV + 'timezone = "Europe/Rome"\n', "'timezone' is allowed only with dated = true"),
        (
            CSV + 'dated = false\ntimezone = "Europe/Rome"\n',
            "'timezone' is allowed only with dated = true",
        ),
        (CSV + "max_bytes_billed = 0\n", "'max_bytes_billed' must be a positive integer"),
        (CSV + "max_bytes_billed = -1\n", "'max_bytes_billed' must be a positive integer"),
        (CSV + "max_bytes_billed = true\n", "'max_bytes_billed' must be a positive integer"),
        (CSV + "max_bytes_billed = 1.5\n", "'max_bytes_billed' must be a positive integer"),
    ],
)
def test_declarations_that_are_not_valid(repo, text, reason):
    with pytest.raises(ExportDeclarationError) as raised:
        read(repo, "example_e", text)

    assert reason in raised.value.reason
    assert raised.value.name == "example_e"
    assert "example_e" in str(raised.value)


@pytest.mark.criterio("09-C05")
def test_bytes_that_are_not_utf8_and_a_bad_name(repo):
    repo.exports.mkdir()
    path = repo.exports / "example_e.toml"
    path.write_bytes(b"\xff")
    with pytest.raises(ExportDeclarationError, match="not UTF-8"):
        _exports.read_declaration(path)
    bad = repo.exports / "example$e.toml"
    bad.write_text(CSV, encoding="utf-8")
    with pytest.raises(ExportDeclarationError, match="not a valid export name"):
        _exports.read_declaration(bad)
    with pytest.raises(ExportDeclarationError, match="cannot be read"):
        _exports.read_declaration(repo.exports / "example_missing.toml")


@pytest.mark.criterio("09-C05")
def test_errors_belong_to_the_package_family():
    for error in (ExportDeclarationError, UnknownExportError):
        assert issubclass(error, DtmError)
        assert issubclass(error, ValueError)
    assert UnknownExportError(["example_a", "example_b"]).names == ("example_a", "example_b")


# --- Origine ---------------------------------------------------------------------------------

TABLE = 'source = "example_source"\nmode = "replace"\n'


@pytest.mark.criterio("09-C03")
def test_the_source_is_a_view_or_a_table_and_the_view_wins(repo):
    repo.write_table("example_table", TABLE)
    repo.write("example_both", SOURCE_SQL)
    repo.write_table("example_both", TABLE)
    repo.write_export("example_a", CSV)
    repo.write_export("example_b", 'source = "example_table"\nformat = "csv"\n')
    repo.write_export("example_c", 'source = "example_both"\nformat = "csv"\n')

    found = checked(repo)

    assert [(f.name, f.kind, f.reason) for f in found.values()] == [
        ("example_a", "view", None),
        ("example_b", "table", None),
        ("example_c", "view", None),
    ]


@pytest.mark.criterio("09-C05")
def test_local_problems_of_the_source(repo):
    repo.write("example_bad", "DELETE FROM `example-project`.`example_custom`.`example_x`")
    repo.write_table("example_broken_table", "source = ")
    repo.write_table("example_orphan_table", 'source = "example_missing"\nmode = "replace"\n')
    repo.write_export("example_ok", CSV)
    repo.write_export("example_nofile", 'source = "example_missing"\nformat = "csv"\n')
    repo.write_export("example_badfile", 'source = "example_bad"\nformat = "csv"\n')
    repo.write_export("example_badtable", 'source = "example_broken_table"\nformat = "csv"\n')
    repo.write_export("example_orphan", 'source = "example_orphan_table"\nformat = "csv"\n')
    repo.write_export("example_broken", "source = ")

    found = checked(repo)

    assert list(found) == sorted(found)
    reasons = {name: item.reason for name, item in found.items() if item.reason}
    assert set(reasons) == set(found) - {"example_ok"}
    assert (
        "'example_missing' has neither a file in views/ nor a declaration in tables/"
        in reasons["example_nofile"]
    )
    assert "the file of the source view 'example_bad' is not valid" in reasons["example_badfile"]
    assert (
        "the declaration of the source table 'example_broken_table' is not valid: "
        "the declaration is not valid TOML"
    ) in reasons["example_badtable"]
    assert (
        "the declaration of the source table 'example_orphan_table' is not valid: "
        "the source view 'example_missing' has no file in views/"
    ) in reasons["example_orphan"]
    assert "not valid TOML" in reasons["example_broken"]
    assert found["example_broken"].declaration is None
    assert found["example_broken"].file is None
    assert found["example_ok"].declaration == ExportDeclaration(
        "example_ok", "example_source", "csv"
    )


# --- Nome del file ---------------------------------------------------------------------------


@pytest.mark.criterio("09-C02")
@pytest.mark.criterio("09-C04")
@pytest.mark.parametrize(
    ("fmt", "extension"),
    [("csv", ".csv"), ("json", ".json"), ("yaml", ".yaml"), ("parquet", ".parquet")],
)
def test_the_file_name_comes_from_the_name_the_day_and_the_format(repo, fmt, extension):
    plain = ExportDeclaration("example_e", "example_source", fmt)
    dated = ExportDeclaration("example_e", "example_source", fmt, dated=True)

    assert _exports.file_name(plain, _exports.day_of(plain, NOW)) == f"example_e{extension}"
    assert _exports.day_of(plain, NOW) is None
    assert _exports.day_of(dated, NOW) == DAY
    assert _exports.file_name(dated, DAY) == f"example_e_2026-12-18{extension}"
    # L'estensione è una di quelle da cui `query --export` deduce lo stesso formato.
    assert export.export_format(Path(_exports.file_name(plain, None))) == fmt


@pytest.mark.criterio("09-C04")
def test_the_day_is_the_one_of_the_declared_zone():
    late = datetime(2026, 12, 18, 23, 30, tzinfo=UTC)
    rome = ExportDeclaration("example_e", "example_source", "csv", True, "Europe/Rome")
    utc = ExportDeclaration("example_e", "example_source", "csv", True)

    assert _exports.day_of(rome, late) == date(2026, 12, 19)
    assert _exports.day_of(utc, late) == DAY


@pytest.mark.criterio("09-C04")
def test_the_clock_gives_an_instant_with_a_zone():
    assert _exports.now().tzinfo is not None


# --- Doppioni --------------------------------------------------------------------------------


@pytest.mark.criterio("09-C06")
def test_a_dated_export_and_a_name_that_ends_with_the_same_date(repo):
    repo.write_export("example_e", DATED)
    repo.write_export("example_e_2026-12-18", CSV)
    repo.write_export("example_other", CSV)

    found = checked(repo)

    assert (
        found["example_e"].file
        == found["example_e_2026-12-18"].file
        == ("example_e_2026-12-18.csv")
    )
    assert "'example_e_2026-12-18'" in found["example_e"].reason
    assert "'example_e'" in found["example_e_2026-12-18"].reason
    assert "would write the same file" in found["example_e"].reason
    assert found["example_other"].reason is None


@pytest.mark.criterio("09-C06")
def test_names_that_differ_only_by_case(repo, tmp_path):
    probe = tmp_path / "Probe"
    probe.write_text("x", encoding="utf-8")
    if (tmp_path / "probe").exists():
        pytest.skip("the file system does not tell upper and lower case apart")
    repo.write_export("example_e", CSV)
    repo.write_export("Example_E", CSV)
    repo.write_export("EXAMPLE_E", 'source = "example_source"\nformat = "json"\n')

    found = checked(repo)

    assert "'Example_E'" in found["example_e"].reason
    assert "'example_e'" in found["Example_E"].reason
    assert found["EXAMPLE_E"].reason is None


@pytest.mark.criterio("09-C06")
def test_the_same_file_name_without_telling_case_apart():
    names = {"example_e": "example_e.csv", "Example_E": "Example_E.csv", "example_x": "x.csv"}

    found = _exports.duplicates(names)

    assert set(found) == {"example_e", "Example_E"}
    assert "'Example_E'" in found["example_e"]


@pytest.mark.criterio("09-C06")
def test_one_of_two_duplicates_alone_is_valid(repo):
    repo.write_export("example_e", DATED)
    repo.write_export("example_e_2026-12-18", CSV)

    assert checked(repo, "example_e")["example_e"].reason is None
    alone = checked(repo, "example_e_2026-12-18")
    assert list(alone) == ["example_e_2026-12-18"]
    assert alone["example_e_2026-12-18"].reason is None


@pytest.mark.criterio("09-C06")
def test_a_declaration_with_another_problem_keeps_its_reason(repo):
    repo.write_export("example_e", DATED)
    repo.write_export("example_e_2026-12-18", 'source = "example_missing"\nformat = "csv"\n')

    found = checked(repo)

    assert "has neither a file" in found["example_e_2026-12-18"].reason
    assert "would write the same file" in found["example_e"].reason


@pytest.mark.criterio("09-C02")
def test_the_same_source_in_two_formats_or_with_two_names_is_allowed(repo):
    repo.write_export("example_a", CSV)
    repo.write_export("example_b", CSV)
    repo.write_export("example_c", 'source = "example_source"\nformat = "json"\n')

    assert [item.reason for item in checked(repo).values()] == [None, None, None]


# --- Cartella e nomi -------------------------------------------------------------------------


@pytest.mark.criterio("09-C05")
def test_other_files_and_folders_in_exports_are_ignored(repo):
    repo.write_export("example_e", CSV)
    (repo.exports / "README.md").write_text("x", encoding="utf-8")
    (repo.exports / "example_dir.toml").mkdir()
    (repo.exports / "sub").mkdir()
    (repo.exports / "sub" / "example_u.toml").write_text(CSV, encoding="utf-8")

    target = _exports.export_target(repo.profile())

    assert list(_exports.declaration_paths(target)) == ["example_e"]
    assert list(checked(repo)) == ["example_e"]


@pytest.mark.criterio("09-C16")
def test_a_missing_exports_folder_means_no_declarations_and_a_file_is_an_error(repo):
    target = _exports.export_target(repo.profile())
    assert _exports.declaration_paths(target) == {}
    assert checked(repo) == {}

    (repo.path / "exports").write_text("x", encoding="utf-8")
    with pytest.raises(ConfigurationError, match="is not a directory"):
        _exports.export_target(repo.profile())


@pytest.mark.criterio("09-C21")
def test_a_name_without_a_declaration_is_a_usage_error(repo):
    repo.write_export("example_e", CSV)

    with pytest.raises(UnknownExportError) as raised:
        checked(repo, "example_e", "example_missing")

    assert raised.value.names == ("example_missing",)
    assert "no export declaration named 'example_missing'" in str(raised.value)


@pytest.mark.criterio("09-C20")
def test_public_names_of_the_declarations():
    assert "ExportDeclaration" in exports.__all__
    assert exports.ExportDeclaration is _exports.ExportDeclaration
