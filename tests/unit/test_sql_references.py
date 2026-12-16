# SPDX-License-Identifier: Apache-2.0
"""Riferimenti a tabelle e viste e punto e virgola finale di un SQL (spec 06)."""

from __future__ import annotations

import logging

import pytest

from pynteracta_dtm._sql import TableRef, strip_final_semicolon, table_references
from pynteracta_dtm.exceptions import QueryRejectedError

PROJECT = "example-project"
A = TableRef(None, "example_custom", "example_a")
B = TableRef(None, "example_custom", "example_b")
FULL_A = TableRef(PROJECT, "example_custom", "example_a")


@pytest.mark.criterio("06-C09")
@pytest.mark.parametrize(
    ("sql", "expected"),
    [
        ("SELECT * FROM example_custom.example_a", {A}),
        ("SELECT * FROM `example_custom.example_a`", {A}),
        ("SELECT * FROM `example_custom`.`example_a`", {A}),
        ("SELECT * FROM `example-project.example_custom.example_a`", {FULL_A}),
        ("SELECT * FROM `example-project`.example_custom.example_a", {FULL_A}),
        ("SELECT * FROM example-project.example_custom.example_a", {FULL_A}),
        ("SELECT * FROM example_custom.example_a JOIN example_custom.example_b USING (x)", {A, B}),
        (
            "SELECT x FROM example_custom.example_a "
            "UNION ALL SELECT x FROM example_custom.example_b",
            {A, B},
        ),
        (
            "SELECT (SELECT MAX(x) FROM example_custom.example_b) FROM example_custom.example_a",
            {A, B},
        ),
        ("WITH example_b AS (SELECT * FROM example_custom.example_a) SELECT * FROM example_b", {A}),
        ("FROM example_custom.example_a |> SELECT x", {A}),
        ("SELECT * FROM example_a", set()),
        ("SELECT 1", set()),
        (
            "SELECT * FROM `example_custom.example_*`",
            {TableRef(None, "example_custom", "example_*")},
        ),
        (
            "SELECT * FROM example_custom.INFORMATION_SCHEMA.TABLES",
            {TableRef(None, "example_custom", "INFORMATION_SCHEMA.TABLES")},
        ),
        (
            "SELECT * FROM `example_custom.example vista-è`",
            {TableRef(None, "example_custom", "example vista-è")},
        ),
    ],
)
def test_table_references(sql, expected):
    assert table_references(sql) == expected


@pytest.mark.criterio("06-C09")
def test_table_references_of_a_text_that_cannot_be_parsed():
    with pytest.raises(QueryRejectedError):
        table_references("SELECT FROM WHERE (")


@pytest.mark.criterio("06-C07")
@pytest.mark.parametrize(
    ("sql", "expected"),
    [
        ("SELECT 1;", "SELECT 1"),
        ("SELECT 1 ;\n\n", "SELECT 1 "),
        ("SELECT 1", "SELECT 1"),
        ("SELECT 1\n", "SELECT 1\n"),
        ("SELECT 1 -- end;", "SELECT 1 -- end;"),
        ("SELECT 1 /* end */;", "SELECT 1 /* end */"),
        ("SELECT 1; -- note", "SELECT 1 -- note"),
        ("SELECT 1;\n/* note; */\n", "SELECT 1\n/* note; */"),
        ("SELECT 'è'; -- è", "SELECT 'è' -- è"),
        ("SELECT ';'", "SELECT ';'"),
        ("SELECT 'è';", "SELECT 'è'"),
        ("SELECT 1; SELECT 2;", "SELECT 1; SELECT 2"),
        ("SELECT 'open;", "SELECT 'open;"),
        ("", ""),
    ],
)
def test_strip_final_semicolon(sql, expected):
    assert strip_final_semicolon(sql) == expected


@pytest.mark.criterio("06-C14")
def test_the_sql_never_reaches_logs_or_screen(caplog, capsys):
    secret = "SQL-SECRET-1"
    with caplog.at_level(logging.DEBUG):
        table_references(f"CALL example_custom.example_p('{secret}')")
        strip_final_semicolon(f"CALL example_custom.example_p('{secret}');")
        with pytest.raises(QueryRejectedError) as raised:
            table_references(f"SELECT '{secret}' FROM WHERE (")

    captured = capsys.readouterr()
    assert secret not in caplog.text + captured.out + captured.err + str(raised.value)
