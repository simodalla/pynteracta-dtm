# SPDX-License-Identifier: Apache-2.0
"""Lettura dei task: controllo degli schemi (spec 10, T03), SQL, parametri e join (T06)."""

from __future__ import annotations

import bigquery_fakes as bf
import pytest
import tasks_helpers as th
from google.api_core import exceptions as api_exceptions

from pynteracta_dtm import _typed_views
from pynteracta_dtm._bigquery import READ_RETRY
from pynteracta_dtm._typed_views import SourceColumn
from pynteracta_dtm.exceptions import BigQueryError, ColumnProblem, ViewSchemaError

# Colonne di prova per il controllo degli schemi: due viste, con una chiave senza campo.
CHECKED = (
    SourceColumn(th.FACT, "t", "ID_TASK", "INTEGER", "task_id", required=True),
    SourceColumn(th.FACT, "t", "DATA_EVSIONE", "DATETIME", "completed_at"),
    SourceColumn(th.FACT, "t", "NOME_TASK", "STRING", "title"),
    SourceColumn(th.STATES, "s", "ID_POST", "INTEGER", None, group="community"),
    SourceColumn(th.STATES, "s", "NOME_COMMUNITY", "STRING", "community_name", group="community"),
)


def _check(client):
    _typed_views.check_schemas(client, bf.PROJECT, bf.READ_DATASET, CHECKED)


# --- Controllo degli schemi (T03) -------------------------------------------------------------


@pytest.mark.criterio("10-C06")
def test_expected_schemas_pass_with_metadata_reads_only(reading_bigquery):
    th.add_views(reading_bigquery)

    _check(reading_bigquery)

    assert reading_bigquery.methods() == ["get_table", "get_table"]
    assert [c.target for c in reading_bigquery.calls] == [
        f"{bf.READ_DATASET}.{th.FACT}",
        f"{bf.READ_DATASET}.{th.STATES}",
    ]
    assert all(c.retry is READ_RETRY for c in reading_bigquery.calls)


@pytest.mark.criterio("10-C06")
def test_extra_columns_and_legacy_type_names_are_accepted(reading_bigquery):
    schemas = th.retyped(th.FACT, "ID_TASK", "INT64")
    schemas[th.FACT].append(bf.column("EXAMPLE_NEW_COLUMN"))
    th.add_views(reading_bigquery, schemas)

    _check(reading_bigquery)


@pytest.mark.criterio("10-C06")
def test_every_missing_or_retyped_column_is_reported(reading_bigquery):
    schemas = th.without(th.FACT, "DATA_EVSIONE")
    schemas = {
        **schemas,
        th.FACT: [
            {**c, "type": "TIMESTAMP"} if c["name"] == "NOME_TASK" else c for c in schemas[th.FACT]
        ],
    }
    schemas[th.STATES] = [c for c in schemas[th.STATES] if c["name"] != "ID_POST"]
    th.add_views(reading_bigquery, schemas)

    with pytest.raises(ViewSchemaError) as raised:
        _check(reading_bigquery)

    assert raised.value.problems == (
        ColumnProblem(th.FACT, "DATA_EVSIONE", "DATETIME", None),
        ColumnProblem(th.FACT, "NOME_TASK", "STRING", "TIMESTAMP"),
        ColumnProblem(th.STATES, "ID_POST", "INTEGER", None),
    )
    message = str(raised.value)
    assert f"the view '{th.FACT}' does not have the expected schema" in message
    assert "column 'DATA_EVSIONE' missing (expected DATETIME)" in message
    assert "column 'NOME_TASK' is TIMESTAMP (expected STRING)" in message
    assert f"the view '{th.STATES}'" in message


@pytest.mark.criterio("10-C06")
def test_datetime_turned_timestamp_is_a_different_type(reading_bigquery):
    th.add_views(reading_bigquery, th.retyped(th.FACT, "DATA_EVSIONE", "TIMESTAMP"))

    with pytest.raises(ViewSchemaError) as raised:
        _check(reading_bigquery)

    assert raised.value.problems == (
        ColumnProblem(th.FACT, "DATA_EVSIONE", "DATETIME", "TIMESTAMP"),
    )


@pytest.mark.criterio("10-C06")
@pytest.mark.parametrize(
    ("error", "text"),
    [
        (None, "did not find"),
        (api_exceptions.Forbidden("denied"), "denied access"),
    ],
)
def test_missing_or_denied_view_is_a_bigquery_error(reading_bigquery, error, text):
    schemas = dict(th.SCHEMAS)
    del schemas[th.STATES]
    th.add_views(reading_bigquery, schemas)
    if error is not None:
        reading_bigquery.add(bf.READ_DATASET, th.STATES, bf.FakeObject("VIEW"))
        reading_bigquery.errors[f"{bf.READ_DATASET}.{th.STATES}"] = error

    with pytest.raises(BigQueryError) as raised:
        _check(reading_bigquery)

    assert text in str(raised.value)
    assert th.STATES in str(raised.value)
    assert bf.READ_DATASET in str(raised.value)
