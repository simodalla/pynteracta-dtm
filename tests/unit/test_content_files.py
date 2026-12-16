# SPDX-License-Identifier: Apache-2.0
"""Formato dei file di vista del repository dei contenuti (spec 06)."""

from __future__ import annotations

import unicodedata

import pytest

from pynteracta_dtm import content
from pynteracta_dtm.exceptions import DtmError, UnknownViewError, ViewFileError

SQL = "SELECT example_id\nFROM `example-project.example_read.EXAMPLE_TABLE`"
SECRET = "FILE-SECRET-1"


def write(tmp_path, text, name="example_view.sql"):
    path = tmp_path / name
    path.write_bytes(text if isinstance(text, bytes) else text.encode())
    return path


@pytest.mark.criterio("06-C16")
def test_file_without_header_is_a_view_without_description(tmp_path):
    path = write(tmp_path, f"{SQL}\n")

    view = content.read_view_file(path)

    assert (view.name, view.path, view.description) == ("example_view", path, None)
    assert content.same_text(view.sql, SQL)
    assert view.header_lines == 0


@pytest.mark.criterio("06-C16")
@pytest.mark.parametrize("before", ["", "\n\n", "﻿"], ids=["start", "blank-lines", "bom"])
@pytest.mark.parametrize("newline", ["\n", "\r\n"])
def test_header_gives_the_description(tmp_path, before, newline):
    text = f'{before}/* pynteracta-dtm\ndescription = "Example tasks"\n*/\n{SQL};\n'
    path = write(tmp_path, text.replace("\n", newline))

    view = content.read_view_file(path)

    assert view.description == "Example tasks"
    assert content.same_text(view.sql, SQL)
    assert view.header_lines == text.split("SELECT", maxsplit=1)[0].count("\n")


@pytest.mark.criterio("06-C16")
@pytest.mark.parametrize(
    "header",
    ["/* pynteracta-dtm */", "/* pynteracta-dtm\n*/", '/* pynteracta-dtm\ndescription = ""\n*/'],
)
def test_header_without_description(tmp_path, header):
    view = content.read_view_file(write(tmp_path, f"{header} {SQL}"))

    assert view.description is None
    assert view.sql == SQL


@pytest.mark.criterio("06-C06")
@pytest.mark.parametrize(
    "comment", ["/* Example */", "-- Example", "/* pynteracta-dtmx */", "/*pynteracta-dtm */"]
)
def test_any_other_comment_is_part_of_the_sql(tmp_path, comment):
    view = content.read_view_file(write(tmp_path, f"{comment}\n{SQL}"))

    assert view.sql == f"{comment}\n{SQL}"
    assert view.description is None


@pytest.mark.criterio("06-C06")
@pytest.mark.parametrize(
    ("text", "reason"),
    [
        (f"/* pynteracta-dtm\ndescription = {SECRET}\n*/\n{SQL}", "not valid TOML"),
        (f'/* pynteracta-dtm\ntitle = "{SECRET}"\n*/\n{SQL}', "only 'description'"),
        (f"/* pynteracta-dtm\ndescription = 1 # {SECRET}\n*/\n{SQL}", "must be text"),
        (f'/* pynteracta-dtm\ndescription = "{SECRET}"\n{SQL}', "not closed"),
        (b"SELECT '\xff" + SECRET.encode() + b"'", "UTF-8"),
    ],
    ids=["toml", "key", "type", "unclosed", "encoding"],
)
def test_invalid_files_give_a_reason_without_their_content(tmp_path, text, reason):
    with pytest.raises(ViewFileError) as raised:
        content.read_view_file(write(tmp_path, text))

    assert reason in raised.value.reason
    assert SECRET not in str(raised.value)
    assert raised.value.__cause__ is None


@pytest.mark.criterio("06-C06")
def test_unreadable_file_is_invalid(tmp_path):
    with pytest.raises(ViewFileError, match="cannot be read"):
        content.read_view_file(tmp_path / "missing.sql")


@pytest.mark.criterio("06-C06")
@pytest.mark.parametrize("name", ["a.b", "a(b)", "a$", "a'b", "", "x" * 1025])
def test_invalid_view_names(name):
    assert not content.is_view_name(name)


@pytest.mark.criterio("06-C06")
def test_invalid_file_name_is_an_invalid_file(tmp_path):
    with pytest.raises(ViewFileError, match="name"):
        content.read_view_file(write(tmp_path, SQL, "example.view.sql"))


@pytest.mark.criterio("06-C03")
@pytest.mark.parametrize("name", ["example_1", "example-view", "example view", "attività"])
def test_names_allowed_by_bigquery(tmp_path, name):
    assert content.is_view_name(name)
    path = write(tmp_path, SQL, f"{unicodedata.normalize('NFD', name)}.sql")

    assert content.read_view_file(path).name == name


@pytest.mark.criterio("06-C03")
@pytest.mark.parametrize(
    "description",
    [
        "Example tasks",
        "a */ b */*/",
        "quotes \" '' \"\"\" ''' end\"",
        "back\\slash \\u002F \\",
        "first\nsecond\n",
        "\nleading",
        "windows\r\nlines",
        "lone\rreturn",
        "control \x07 \x1f \x7f tab\t",
        "attività 🙂",
        "several\nlines */ with \x07 and \\",
    ],
)
def test_written_description_reads_back(tmp_path, description):
    text = content.render_view_file(SQL, description)

    view = content.read_view_file(write(tmp_path, text))

    assert text.startswith("/* pynteracta-dtm\n")
    assert view.description == description
    assert view.sql == f"{SQL}\n"


@pytest.mark.criterio("06-C03")
@pytest.mark.parametrize("description", [None, ""])
def test_no_header_without_description(description):
    assert content.render_view_file(SQL, description) == f"{SQL}\n"


@pytest.mark.criterio("06-C03")
def test_indentation_of_the_first_line_is_kept(tmp_path):
    sql = "  SELECT 1\n  AS example_n\n"

    view = content.read_view_file(write(tmp_path, content.render_view_file(sql, "Example")))

    assert view.sql == sql


@pytest.mark.criterio("06-C04")
def test_header_in_the_published_sql_is_not_repeated():
    published = f'/* pynteracta-dtm\ndescription = "Old"\n*/\n{SQL}'

    assert content.published_sql(published) == SQL
    assert content.render_view_file(published, "New").count("pynteracta-dtm") == 1
    assert content.render_view_file(published, None) == f"{SQL}\n"
    assert content.published_sql(f"{SQL};") == SQL


@pytest.mark.criterio("06-C04")
@pytest.mark.parametrize(
    "other",
    ["a\r\n  b", "a  \n  b\t", "\n\n a".replace(" a", "a") + "\n  b", "a\n  b\n\n \n"],
)
def test_same_text_ignores_invisible_differences(other):
    assert content.same_text("a\n  b", other)


@pytest.mark.criterio("06-C04")
@pytest.mark.parametrize(
    "other", ["A\n  b", "a\nb", "a\n\n  b", "a -- x\n  b", " a\n  b", "", None]
)
def test_same_text_sees_every_other_difference(other):
    assert not content.same_text("a\n  b", other)


@pytest.mark.criterio("06-C10")
def test_no_text_is_the_same_as_empty_text():
    assert content.same_text(None, "")
    assert content.same_text(None, " \n")


@pytest.mark.criterio("06-C16")
def test_new_exceptions_belong_to_the_package():
    unknown = UnknownViewError(["example_a", "example_b"], "view file")

    assert isinstance(unknown, DtmError)
    assert isinstance(unknown, ValueError)
    assert unknown.names == ("example_a", "example_b")
    assert str(unknown) == "no view file named 'example_a', 'example_b'"
    assert issubclass(ViewFileError, DtmError)
    assert issubclass(ViewFileError, ValueError)
