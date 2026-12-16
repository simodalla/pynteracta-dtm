# SPDX-License-Identifier: Apache-2.0
"""Controllo locale del SQL: solo una istruzione di lettura (spec 05)."""

from __future__ import annotations

import logging

import pytest

from pynteracta_dtm import _sql
from pynteracta_dtm.exceptions import QueryRejectedError


@pytest.mark.criterio("05-C02")
@pytest.mark.parametrize(
    "sql",
    [
        "SELECT 1",
        "SELECT 1;",
        "SELECT 1; -- note",
        "SELECT 1;\n/* note; */\n",
        "-- a comment\nSELECT example_id FROM EXAMPLE_TABLE /* inline */ WHERE TRUE",
        "WITH a AS (SELECT 1 AS x) SELECT * FROM a",
        "SELECT 1 UNION ALL SELECT 2",
        "(SELECT 1)",
        "FROM EXAMPLE_TABLE |> WHERE example_id > 1",
        "SELECT AS STRUCT 1 AS a",
        "SELECT * EXCEPT(example_email) FROM EXAMPLE_TABLE LIMIT 10",
    ],
)
def test_reads_are_accepted(sql):
    _sql.check_read_only(sql)


@pytest.mark.criterio("05-C02")
@pytest.mark.parametrize(
    ("sql", "reason"),
    [
        ("INSERT INTO EXAMPLE_TABLE VALUES (1)", "not INSERT"),
        ("UPDATE EXAMPLE_TABLE SET a = 1 WHERE TRUE", "not UPDATE"),
        ("DELETE FROM EXAMPLE_TABLE WHERE TRUE", "not DELETE"),
        ("MERGE EXAMPLE_TABLE USING EXAMPLE_VIEW ON TRUE WHEN MATCHED THEN DELETE", "not MERGE"),
        ("CREATE TABLE EXAMPLE_TABLE AS SELECT 1", "not CREATE"),
        ("CREATE TEMP FUNCTION f() AS (1); SELECT f()", "more than one statement"),
        ("DROP TABLE EXAMPLE_TABLE", "not DROP"),
        ("TRUNCATE TABLE EXAMPLE_TABLE", "not TRUNCATE"),
        ("ALTER TABLE EXAMPLE_TABLE ADD COLUMN c INT64", "not ALTER"),
        ("GRANT `roles/viewer` ON TABLE EXAMPLE_TABLE TO 'user:person@example.com'", "not GRANT"),
        ("CALL example_procedure()", "not CALL"),
        ("EXECUTE IMMEDIATE 'DROP TABLE EXAMPLE_TABLE'", "not EXECUTE"),
        ("BEGIN SELECT 1; END", "more than one statement"),
        ("DECLARE x INT64", "not DECLARE"),
        ("EXPORT DATA OPTIONS(uri='gs://example/*') AS SELECT 1", "not EXPORT"),
        ("SELECT 1; SELECT 2", "more than one statement"),
        ("SELEC 1", "cannot be parsed"),
        ("", "no statement"),
        ("   ", "no statement"),
        ("-- only a comment", "no statement"),
    ],
)
def test_everything_else_is_refused_with_the_reason(sql, reason):
    with pytest.raises(QueryRejectedError) as raised:
        _sql.check_read_only(sql)

    assert reason in raised.value.reason
    assert raised.value.__cause__ is None


@pytest.mark.criterio("05-C16")
@pytest.mark.parametrize(
    "sql", ["CALL example_procedure('SQL-SECRET-1')", "SELECT 'SQL-SECRET-1' FROM"]
)
def test_sqlglot_warnings_never_reach_the_logs(sql, caplog, capsys):
    caplog.set_level(logging.DEBUG)

    with pytest.raises(QueryRejectedError):
        _sql.check_read_only(sql)

    captured = capsys.readouterr()
    assert "SQL-SECRET-1" not in caplog.text
    assert "SQL-SECRET-1" not in captured.err + captured.out
    assert not logging.getLogger("sqlglot").filters


@pytest.mark.criterio("05-C08")
@pytest.mark.parametrize(
    ("name", "quoted"),
    [
        ("EXAMPLE_TABLE", "`EXAMPLE_TABLE`"),
        ("example-project", "`example-project`"),
        ("we`ird\\", "`we\\`ird\\\\`"),
    ],
)
def test_quote_identifier(name, quoted):
    assert _sql.quote_identifier(name) == quoted
