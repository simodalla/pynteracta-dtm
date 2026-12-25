# SPDX-License-Identifier: Apache-2.0
"""Scelta dei campi: nomi ripuliti, ordine e rifiuti (spec 12)."""

from __future__ import annotations

import pytest
import typer

from pynteracta_dtm import _fields, exceptions
from pynteracta_dtm.cli._common import EXIT_USAGE, CliState, read_errors
from pynteracta_dtm.exceptions import DtmError, FieldSelectionError

AVAILABLE = ("task_id", "title", "EXAMPLE_Name")
REFUSED = {"example_email": _fields.HIDDEN, "example_person": _fields.NEEDS_NAMES}


@pytest.mark.criterio("12-C06")
@pytest.mark.parametrize(
    ("fields", "expected"),
    [
        (["title", "task_id"], ("title", "task_id")),
        ([" title ", "", "TITLE", "task_id", "  "], ("title", "task_id")),
        (("Title",), ("Title",)),
    ],
)
def test_requested_names_are_cleaned_and_keep_their_order(fields, expected):
    assert _fields.requested(fields) == expected


@pytest.mark.criterio("12-C08")
@pytest.mark.parametrize("fields", [[], [""], [" ", ""]])
def test_a_choice_without_names_is_refused(fields):
    with pytest.raises(FieldSelectionError) as raised:
        _fields.requested(fields)

    assert str(raised.value) == (
        "no field given: use --fields with one or more comma-separated names"
    )


@pytest.mark.criterio("12-C06")
def test_chosen_fields_have_their_own_names_in_the_requested_order():
    chosen = _fields.choose(("example_name", "TASK_ID"), AVAILABLE, REFUSED)

    assert chosen == ("EXAMPLE_Name", "task_id")


@pytest.mark.criterio("12-C08")
@pytest.mark.parametrize(
    ("wanted", "message"),
    [
        (
            ("x",),
            "cannot show field 'x': it does not exist; "
            "available fields: task_id, title, EXAMPLE_Name",
        ),
        (("EXAMPLE_email",), "cannot show field 'example_email': it is hidden by hidden_columns"),
        (("example_person",), "cannot show field 'example_person': it needs --names"),
        (
            ("title", "x", "example_email", "y", "example_person"),
            "cannot show field 'x': it does not exist; "
            "field 'example_email': it is hidden by hidden_columns; "
            "field 'y': it does not exist; field 'example_person': it needs --names; "
            "available fields: task_id, title, EXAMPLE_Name",
        ),
    ],
)
def test_every_refused_field_is_named_with_its_reason(wanted, message):
    with pytest.raises(FieldSelectionError) as raised:
        _fields.choose(wanted, AVAILABLE, REFUSED)

    assert str(raised.value) == message


@pytest.mark.criterio("12-C17")
def test_the_error_is_a_public_value_error_of_the_package():
    assert issubclass(FieldSelectionError, DtmError)
    assert issubclass(FieldSelectionError, ValueError)
    assert "FieldSelectionError" in exceptions.__all__


@pytest.mark.criterio("12-C08")
def test_the_cli_exits_with_2(capsys):
    with pytest.raises(typer.Exit) as raised, read_errors(CliState()):
        raise FieldSelectionError("cannot show field 'x'")

    assert raised.value.exit_code == EXIT_USAGE
    assert capsys.readouterr().err == "Error: cannot show field 'x'\n"
