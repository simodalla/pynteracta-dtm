# SPDX-License-Identifier: Apache-2.0
"""Piano della materializzazione: azioni, rifiuti e tutto o niente (spec 08)."""

from __future__ import annotations

from datetime import UTC, date, datetime

import pytest
from bigquery_fakes import CUSTOM_DATASET, FakeObject, FakeQuery, column
from google.api_core import exceptions as api_exceptions
from tables_helpers import (
    COLUMNS,
    ESTIMATE,
    HISTORY,
    REPLACE,
    SOURCE,
    SOURCE_SQL,
    managed_table,
    program_source,
    publish_source,
)

from pynteracta_dtm import materialize


@pytest.fixture
def repo(content_repo, tables_bigquery):
    content_repo.write(SOURCE, SOURCE_SQL)
    publish_source(tables_bigquery)
    program_source(tables_bigquery)
    return content_repo


def plan(repo, *names, **overrides):
    return materialize.plan_tables(repo.profile(**overrides), names)


def by_name(result):
    return {table.name: table for table in result.tables}


def assert_no_writes(client):
    assert client.writes == []
    assert client.jobs == []


@pytest.mark.criterio("08-C01")
def test_a_free_name_is_created_and_a_managed_table_is_updated(repo, tables_bigquery):
    repo.write_table("example_new", REPLACE)
    repo.write_table("example_old", REPLACE)
    managed_table(tables_bigquery, "example_old", REPLACE)

    result = plan(repo)

    tables = by_name(result)
    assert tables["example_new"].action == "create"
    assert tables["example_old"].action == "update"
    assert (tables["example_new"].estimated_bytes, tables["example_new"].source) == (
        ESTIMATE,
        SOURCE,
    )
    assert result.executable
    assert_no_writes(tables_bigquery)


@pytest.mark.criterio("08-C08")
@pytest.mark.parametrize(
    ("obj", "text"),
    [
        (FakeObject("TABLE"), "a table that pynteracta-dtm did not create"),
        (FakeObject("TABLE", labels={"pynteracta-dtm": "t9-odd"}), "did not create"),
        (FakeObject("TABLE", labels={"pynteracta-dtm": "v1-" + "0" * 40}), "did not create"),
        (FakeObject("VIEW", view_query="SELECT 1"), "an object of type VIEW"),
        (FakeObject("MATERIALIZED_VIEW"), "an object of type MATERIALIZED_VIEW"),
    ],
    ids=["unmarked", "odd", "view-marker", "view", "materialized"],
)
def test_a_name_taken_by_something_else_is_a_conflict(repo, tables_bigquery, obj, text):
    tables_bigquery.add(CUSTOM_DATASET, "example_t", obj)
    repo.write_table("example_t", REPLACE)

    (table,) = plan(repo).tables

    assert table.action == "refused"
    assert table.reason.startswith("conflict")
    assert text in table.reason
    assert_no_writes(tables_bigquery)


@pytest.mark.criterio("08-C10")
@pytest.mark.parametrize(
    ("change", "text"),
    [
        ("missing", "is not published"),
        ("sql", "is published different from its file"),
        ("description", "is published different from its file"),
        ("unmarked", "was not published by pynteracta-dtm"),
        ("edited", "was changed by hand"),
        ("legacy", "legacy SQL"),
    ],
)
def test_a_source_view_not_as_in_its_file_is_refused(repo, tables_bigquery, change, text):
    views = tables_bigquery.datasets[CUSTOM_DATASET]
    if change == "missing":
        del views[SOURCE]
    elif change == "sql":
        publish_source(tables_bigquery, sql="SELECT 2 AS example_id")
    elif change == "description":
        publish_source(tables_bigquery, description="Other")
    elif change == "unmarked":
        publish_source(tables_bigquery, marked=False)
    elif change == "edited":
        views[SOURCE].labels = {"pynteracta-dtm": "v1-" + "0" * 40}
    else:
        views[SOURCE].legacy = True
    repo.write_table("example_t", REPLACE)

    (table,) = plan(repo).tables

    assert table.action == "refused"
    assert text in table.reason
    assert "'views diff'" in table.reason
    assert "'views deploy'" in table.reason


@pytest.mark.criterio("08-C10")
def test_the_source_with_a_description_equal_to_the_file(repo, tables_bigquery):
    sql = SOURCE_SQL
    repo.write(SOURCE, f'/* pynteracta-dtm\ndescription = "Example"\n*/\n{sql}\n')
    publish_source(tables_bigquery, description="Example")
    repo.write_table("example_t", REPLACE)

    (table,) = plan(repo).tables

    assert table.action == "create"


@pytest.mark.criterio("08-C12")
def test_one_problem_blocks_the_whole_plan(repo, tables_bigquery):
    repo.write_table("example_a_bad", "source = ")
    repo.write_table("example_b_conflict", REPLACE)
    tables_bigquery.add(CUSTOM_DATASET, "example_b_conflict", FakeObject("TABLE"))
    repo.write_table("example_c_ok", REPLACE)

    result = plan(repo)

    assert [t.action for t in result.tables] == ["invalid", "refused", "create"]
    assert not result.executable
    assert_no_writes(tables_bigquery)
    assert plan(repo, "example_c_ok").executable


@pytest.mark.criterio("08-C12")
def test_the_dry_run_is_made_also_for_a_refused_table(repo, tables_bigquery):
    error = api_exceptions.BadRequest("x", errors=[{"reason": "invalid", "message": "Broken"}])
    tables_bigquery.dry_runs[SOURCE] = FakeQuery(dry_run_error=error)
    tables_bigquery.add(CUSTOM_DATASET, "example_t", FakeObject("TABLE"))
    repo.write_table("example_t", REPLACE)

    (table,) = plan(repo).tables

    assert (table.action, table.reason) == ("invalid", "Broken")
    assert any("conflict" in warning for warning in table.warnings)


@pytest.mark.criterio("08-C12")
def test_estimate_over_the_limit_blocks_the_plan(repo, tables_bigquery):
    repo.write_table("example_t", REPLACE)
    repo.write_table("example_h", HISTORY)

    result = plan(repo, max_bytes_billed=str(ESTIMATE - 1))

    assert {t.action for t in result.tables} == {"over_limit"}
    assert "over the limit" in result.tables[0].reason
    assert not result.executable


@pytest.mark.criterio("08-C12")
def test_no_declarations_is_an_empty_plan_without_client(repo, tables_bigquery):
    result = plan(repo)

    assert (result.tables, result.empty, tables_bigquery.built) == ((), True, 0)


# --- Modo, colonne, metadati e giorno --------------------------------------------------------


@pytest.mark.criterio("08-C09")
@pytest.mark.parametrize(
    ("existing", "declared", "text"),
    [
        (REPLACE, HISTORY, 'was created with mode "replace"'),
        (HISTORY, REPLACE, 'was created with mode "history"'),
        (HISTORY + 'date_column = "example_day"\n', HISTORY, "date column"),
    ],
    ids=["to-history", "to-replace", "date-column"],
)
def test_a_changed_mode_or_date_column_is_refused(repo, tables_bigquery, existing, declared, text):
    managed_table(tables_bigquery, "example_t", existing)
    repo.write_table("example_t", declared)

    (table,) = plan(repo).tables

    assert table.action == "refused"
    assert text in table.reason
    assert_no_writes(tables_bigquery)


@pytest.mark.criterio("08-C09")
def test_a_history_marker_on_a_table_without_partition_is_refused(repo, tables_bigquery):
    managed_table(tables_bigquery, "example_t", HISTORY).time_partitioning = None
    repo.write_table("example_t", HISTORY)

    (table,) = plan(repo).tables

    assert (table.action, "date column" in table.reason) == ("refused", True)


@pytest.mark.criterio("08-C09")
def test_changes_of_the_declaration_are_shown(repo, tables_bigquery, content_repo):
    content_repo.write("example_other", SOURCE_SQL.replace("example_x", "example_y"))
    publish_source(tables_bigquery, "example_other", SOURCE_SQL.replace("example_x", "example_y"))
    program_source(tables_bigquery, name="example_other")
    managed_table(
        tables_bigquery, "example_t", HISTORY + 'description = "Old"\nretention_days = 30\n'
    )
    repo.write_table(
        "example_t",
        'source = "example_other"\nmode = "history"\ntimezone = "Europe/Rome"\n'
        'description = "New"\nretention_days = 60\n',
    )
    managed_table(tables_bigquery, "example_same", HISTORY + "retention_days = 30\n")
    repo.write_table("example_same", HISTORY + "retention_days = 30\n")

    tables = by_name(plan(repo))

    assert tables["example_t"].action == "update"
    assert tables["example_t"].changes == ("source", "timezone", "description", "retention_days")
    assert tables["example_same"].changes == ()


@pytest.mark.criterio("08-C09")
def test_removing_description_and_retention_are_changes(repo, tables_bigquery):
    managed_table(
        tables_bigquery, "example_t", HISTORY + 'description = "Old"\nretention_days = 3\n'
    )
    repo.write_table("example_t", HISTORY)

    (table,) = plan(repo).tables

    assert table.changes == ("description", "retention_days")


@pytest.mark.criterio("08-C05")
@pytest.mark.parametrize(
    ("columns", "text"),
    [
        ([column("example_id", "INTEGER")], "removed 'example_name'"),
        ([column("example_id", "STRING"), column("example_name")], "'example_id' (INTEGER to"),
        (
            [
                column("example_id", "INTEGER"),
                column("example_name", "RECORD", fields=[column("example_inner", "STRING")]),
            ],
            "type changed",
        ),
    ],
    ids=["removed", "retyped", "nested"],
)
def test_history_refuses_removed_or_retyped_columns(repo, tables_bigquery, columns, text):
    managed_table(tables_bigquery, "example_t", HISTORY)
    program_source(tables_bigquery, columns=columns)
    repo.write_table("example_t", HISTORY)

    (table,) = plan(repo).tables

    assert table.action == "refused"
    assert text in table.reason
    assert table.columns is not None


@pytest.mark.criterio("08-C05")
def test_history_accepts_added_columns_with_a_warning(repo, tables_bigquery):
    managed_table(tables_bigquery, "example_t", HISTORY)
    program_source(tables_bigquery, columns=[*COLUMNS, column("example_more", "STRING")])
    repo.write_table("example_t", HISTORY)

    (table,) = plan(repo).tables

    assert table.action == "update"
    assert table.columns.added == ("example_more",)
    assert any("added 'example_more'" in w for w in table.warnings)


@pytest.mark.criterio("08-C05")
def test_order_and_case_of_columns_do_not_count(repo, tables_bigquery):
    managed_table(tables_bigquery, "example_t", HISTORY)
    program_source(tables_bigquery, columns=[column("EXAMPLE_NAME"), column("Example_Id", "INT64")])
    repo.write_table("example_t", HISTORY)

    (table,) = plan(repo).tables

    assert (table.action, table.columns, table.warnings) == ("update", None, ())


@pytest.mark.criterio("08-C02")
def test_replace_takes_any_new_schema_with_a_warning(repo, tables_bigquery):
    managed_table(tables_bigquery, "example_t", REPLACE)
    program_source(tables_bigquery, columns=[column("example_other", "BOOL")])
    repo.write_table("example_t", REPLACE)

    (table,) = plan(repo).tables

    assert table.action == "update"
    assert table.columns.removed == ("example_id", "example_name")
    assert any("the columns change" in w for w in table.warnings)


@pytest.mark.criterio("08-C03")
@pytest.mark.parametrize(
    ("now", "zone", "day"),
    [
        (datetime(2026, 12, 18, 23, 30, tzinfo=UTC), "Europe/Rome", date(2026, 12, 19)),
        (datetime(2026, 12, 18, 23, 30, tzinfo=UTC), None, date(2026, 12, 18)),
        (datetime(2026, 3, 29, 22, 30, tzinfo=UTC), "Europe/Rome", date(2026, 3, 30)),
        (datetime(2026, 3, 28, 22, 30, tzinfo=UTC), "Europe/Rome", date(2026, 3, 28)),
    ],
    ids=["rome-next-day", "utc", "summer-time", "winter-time"],
)
def test_the_day_is_today_in_the_declared_zone(repo, clock, now, zone, day):
    clock.now = now
    zone_line = "" if zone is None else f'timezone = "{zone}"\n'
    repo.write_table("example_h", HISTORY + zone_line)
    repo.write_table("example_r", REPLACE)

    tables = by_name(plan(repo))

    assert tables["example_h"].day == day
    assert tables["example_r"].day is None


@pytest.mark.criterio("08-C11")
def test_the_limit_of_the_declaration_in_the_plan(repo, tables_bigquery):
    repo.write_table("example_t", REPLACE + f"max_bytes_billed = {ESTIMATE - 1}\n")

    (table,) = plan(repo).tables

    assert (table.action, table.limit) == ("over_limit", ESTIMATE - 1)
