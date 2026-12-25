# SPDX-License-Identifier: Apache-2.0
"""Lettura dei task: controllo degli schemi (spec 10, T03), SQL, parametri e join (T06)."""

from __future__ import annotations

from datetime import UTC, datetime
from zoneinfo import ZoneInfo

import bigquery_fakes as bf
import pytest
import tasks_helpers as th
from google.api_core import exceptions as api_exceptions

from pynteracta_dtm import _typed_views, tasks
from pynteracta_dtm._bigquery import READ_RETRY
from pynteracta_dtm._typed_views import SourceColumn
from pynteracta_dtm.exceptions import (
    BigQueryError,
    ColumnProblem,
    FieldSelectionError,
    HiddenFieldsError,
    ViewSchemaError,
)
from pynteracta_dtm.tasks import TaskFilter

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


# --- list_tasks: SQL, parametri, join e campi nascosti (T06) --------------------------------

FROM = f"`{bf.PROJECT}`.`{bf.READ_DATASET}`"
COMMUNITY_JOIN = f"LEFT JOIN {FROM}.`{th.STATES}` AS s ON s.ID_POST = t.ID_POST"
USERS_JOIN = f"LEFT JOIN {FROM}.`{th.USERS}` AS u ON u.ID_UTENTE = t.ID_USER"
GROUPS_JOIN = f"LEFT JOIN {FROM}.`{th.GROUPS}` AS g ON g.ID_GROUP = t.ID_GROUP"
NOT_DELETED = "(t.CANCELLATO IS NULL OR t.CANCELLATO != 1)"
GIB = 1_073_741_824
ROME = ZoneInfo("Europe/Rome")


@pytest.fixture
def programmed(tasks_bigquery):
    tasks_bigquery.query_result = th.result([th.task_row(1), th.task_row(2)])
    return tasks_bigquery


def _job(client):
    """Testo e configurazione dell'unico job."""
    ((sql, config),) = client.jobs
    return sql, config


def _parameters(config):
    return {p.name: p for p in config.query_parameters}


@pytest.mark.criterio("10-C01")
def test_list_checks_schemas_then_dry_runs_and_runs_one_capped_job(programmed, catalog_profile):
    result = tasks.list_tasks(catalog_profile())

    assert programmed.methods() == ["get_table", "get_table", "dry_run", "query", "result", "close"]
    assert [c.target for c in programmed.calls[:2]] == [
        f"{bf.READ_DATASET}.{th.FACT}",
        f"{bf.READ_DATASET}.{th.STATES}",
    ]
    sql, config = _job(programmed)
    assert config.maximum_bytes_billed == GIB
    dataset = config.default_dataset
    assert (dataset.project, dataset.dataset_id) == (bf.PROJECT, bf.READ_DATASET)
    assert config.destination is None
    assert f"FROM {FROM}.`{th.FACT}` AS t" in sql
    assert COMMUNITY_JOIN in sql
    assert th.USERS not in sql
    assert th.GROUPS not in sql
    assert "t.DATA_ASSEGNAZIONE AS due_at" in sql
    assert "t.DATA_EVSIONE AS completed_at" in sql
    assert "s.ID_COMMUNITY AS community_id" in sql
    assert sql.rstrip().endswith("ORDER BY t.ID_TASK")
    assert [task.task_id for task in result.tasks] == [1, 2]
    assert result.tasks[0].due_at == th.DUE.replace(tzinfo=UTC)
    assert result.tasks[0].state == "done"


@pytest.mark.criterio("10-C02")
@pytest.mark.parametrize(
    ("values", "condition", "name", "kind", "value"),
    [
        ({"state": "open"}, "t.DATA_EVSIONE IS NULL", None, None, None),
        ({"state": "done"}, "t.DATA_EVSIONE IS NOT NULL", None, None, None),
        (
            {"community_ids": (7, 8)},
            "s.ID_COMMUNITY IN UNNEST(@community_ids)",
            "community_ids",
            "INT64",
            [7, 8],
        ),
        (
            {"assignee_user_ids": (11,)},
            "t.ID_USER IN UNNEST(@assignee_user_ids)",
            "assignee_user_ids",
            "INT64",
            [11],
        ),
        (
            {"assignee_group_ids": (21, 22)},
            "t.ID_GROUP IN UNNEST(@assignee_group_ids)",
            "assignee_group_ids",
            "INT64",
            [21, 22],
        ),
        ({"post_ids": (101,)}, "t.ID_POST IN UNNEST(@post_ids)", "post_ids", "INT64", [101]),
        (
            {"due_from": datetime(2030, 1, 31, 10, 30, tzinfo=ROME)},
            "t.DATA_ASSEGNAZIONE >= @due_from",
            "due_from",
            "DATETIME",
            datetime(2030, 1, 31, 9, 30),
        ),
        (
            {"due_to": datetime(2030, 2, 1, tzinfo=UTC)},
            "t.DATA_ASSEGNAZIONE <= @due_to",
            "due_to",
            "DATETIME",
            datetime(2030, 2, 1),
        ),
        (
            {"modified_since": datetime(2030, 1, 1, 1, tzinfo=ROME)},
            "t.ULTIMA_MODIFICA >= @modified_since",
            "modified_since",
            "DATETIME",
            datetime(2030, 1, 1, 0),
        ),
    ],
)
def test_each_filter_is_a_condition_with_its_values_as_parameters(  # noqa: PLR0913, PLR0917
    programmed, catalog_profile, values, condition, name, kind, value
):
    tasks.list_tasks(catalog_profile(), TaskFilter(**values))

    sql, config = _job(programmed)
    assert condition in sql
    parameters = _parameters(config)
    if name is None:
        assert parameters == {}
        return
    assert set(parameters) == {name}
    parameter = parameters[name]
    if kind == "INT64":
        assert parameter.array_type == "INT64"
        assert parameter.values == value
    else:
        assert parameter.type_ == kind
        assert parameter.value == value
    for item in value if isinstance(value, list) else []:
        assert f" {item}" not in sql.replace("t.ID", "")


@pytest.mark.criterio("10-C02")
def test_filters_combine_with_and_and_empty_filters_add_nothing(programmed, catalog_profile):
    tasks.list_tasks(
        catalog_profile(),
        TaskFilter(state="open", community_ids=(7,), post_ids=(), assignee_user_ids=(1, 2)),
    )

    sql, config = _job(programmed)
    where = sql.split("WHERE", 1)[1].split("ORDER BY", 1)[0]
    assert [part.strip() for part in where.split(" AND ")] == [
        NOT_DELETED,
        "t.DATA_EVSIONE IS NULL",
        "s.ID_COMMUNITY IN UNNEST(@community_ids)",
        "t.ID_USER IN UNNEST(@assignee_user_ids)",
    ]
    assert set(_parameters(config)) == {"community_ids", "assignee_user_ids"}
    assert "post_ids" not in sql


@pytest.mark.criterio("10-C02")
def test_deleted_tasks_are_excluded_unless_included(programmed, catalog_profile):
    tasks.list_tasks(catalog_profile())
    tasks.list_tasks(catalog_profile(), TaskFilter(include_deleted=True))

    (first, _), (second, second_config) = programmed.jobs
    assert NOT_DELETED in first
    assert "CANCELLATO" not in second.split("FROM", 1)[1]
    assert second_config.query_parameters == []


@pytest.mark.criterio("10-C04")
def test_names_join_users_and_groups_only_when_asked(programmed, catalog_profile):
    programmed.query_result = th.result([th.task_row(1)], (*th.BASE_FIELDS, *th.NAME_FIELDS))

    result = tasks.list_tasks(catalog_profile(), names=True)

    sql, _ = _job(programmed)
    assert USERS_JOIN in sql
    assert GROUPS_JOIN in sql
    for alias in (
        "u.NOME_UTENTE AS assignee_first_name",
        "u.COGNOME_UTENTE AS assignee_last_name",
        "u.EMAIL AS assignee_email",
        "g.NOME_GROUP AS assignee_group_name",
    ):
        assert alias in sql
    assert [c.target for c in programmed.calls if c.method == "get_table"] == [
        f"{bf.READ_DATASET}.{view}" for view in (th.FACT, th.STATES, th.USERS, th.GROUPS)
    ]
    assert result.tasks[0].assignee_email == "person1@example.com"
    assert result.hidden_fields == ()


@pytest.mark.criterio("10-C04")
def test_without_names_the_name_fields_are_missing(programmed, catalog_profile):
    result = tasks.list_tasks(catalog_profile())

    assert result.tasks[0].assignee_email is None
    assert result.hidden_fields == th.NAME_FIELDS


@pytest.mark.criterio("10-C05")
@pytest.mark.parametrize("hidden", ["title", "TITLE", "NOME_TASK", "nome_task"])
def test_a_hidden_field_is_not_selected(programmed, catalog_profile, hidden):
    fields = tuple(f for f in th.BASE_FIELDS if f != "title")
    programmed.query_result = th.result([th.task_row(1)], fields)

    result = tasks.list_tasks(catalog_profile(hidden_columns=hidden))

    sql, _ = _job(programmed)
    assert "NOME_TASK" not in sql
    assert " AS title" not in sql
    assert result.tasks[0].title is None
    assert "title" in result.hidden_fields


@pytest.mark.criterio("10-C05")
def test_a_view_whose_fields_are_all_hidden_is_not_joined(programmed, catalog_profile):
    hidden = "assignee_first_name,COGNOME_UTENTE,email"
    fields = (*th.BASE_FIELDS, "assignee_group_name")
    programmed.query_result = th.result([th.task_row(1)], fields)

    tasks.list_tasks(catalog_profile(hidden_columns=hidden), names=True)

    sql, _ = _job(programmed)
    assert th.USERS not in sql
    assert GROUPS_JOIN in sql
    assert th.USERS not in [c.target.split(".")[-1] for c in programmed.calls]


@pytest.mark.criterio("10-C05")
def test_a_filter_on_a_hidden_field_still_applies(programmed, catalog_profile):
    fields = tuple(f for f in th.BASE_FIELDS if f not in {"community_id", "community_name"})
    programmed.query_result = th.result([th.task_row(1)], fields)

    tasks.list_tasks(
        catalog_profile(hidden_columns="community_id,NOME_COMMUNITY"),
        TaskFilter(community_ids=(7,)),
    )

    sql, config = _job(programmed)
    assert COMMUNITY_JOIN in sql
    assert "AS community_id" not in sql
    assert "s.ID_COMMUNITY IN UNNEST(@community_ids)" in sql
    assert set(_parameters(config)) == {"community_ids"}


@pytest.mark.criterio("10-C05")
def test_the_state_needs_no_completion_date_when_that_is_hidden(programmed, catalog_profile):
    fields = tuple(f for f in th.BASE_FIELDS if f != "completed_at")
    programmed.query_result = bf.FakeQuery(
        columns=[
            *(bf.column(f, th.FIELD_TYPES[f]) for f in fields),
            bf.column("state_done", "BOOLEAN"),
        ],
        rows=[
            {**{f: th.task_row(1)[f] for f in fields}, "state_done": True},
            {**{f: th.task_row(2)[f] for f in fields}, "state_done": False},
        ],
    )

    result = tasks.list_tasks(catalog_profile(hidden_columns="completed_at"))

    sql, _ = _job(programmed)
    assert "AS completed_at" not in sql
    assert "(t.DATA_EVSIONE IS NOT NULL) AS state_done" in sql
    assert [t.state for t in result.tasks] == ["done", "open"]
    assert all(t.completed_at is None for t in result.tasks)


@pytest.mark.criterio("10-C05")
def test_the_completion_column_hides_date_and_state(programmed, catalog_profile):
    fields = tuple(f for f in th.BASE_FIELDS if f != "completed_at")
    programmed.query_result = th.result([th.task_row(1)], fields)

    result = tasks.list_tasks(catalog_profile(hidden_columns="DATA_EVSIONE"))

    sql, _ = _job(programmed)
    assert "DATA_EVSIONE" not in sql.split("FROM", 1)[0]
    assert result.tasks[0].state is None
    assert {"state", "completed_at"} <= set(result.hidden_fields)


@pytest.mark.criterio("10-C05")
def test_every_field_hidden_reads_nothing(programmed, catalog_profile):
    every = ",".join(th.FIELD_TYPES) + ",state"

    with pytest.raises(HiddenFieldsError):
        tasks.list_tasks(catalog_profile(hidden_columns=every), names=True)

    assert programmed.built == 0
    assert programmed.calls == []


@pytest.mark.criterio("10-C06")
def test_a_wrong_schema_stops_before_the_dry_run(reading_bigquery, catalog_profile):
    th.add_views(reading_bigquery, th.without(th.FACT, "DATA_ASSEGNAZIONE"))

    with pytest.raises(ViewSchemaError) as raised:
        tasks.list_tasks(catalog_profile())

    assert "DATA_ASSEGNAZIONE" in str(raised.value)
    assert reading_bigquery.methods() == ["get_table", "get_table", "close"]


@pytest.mark.criterio("10-C06")
def test_a_missing_hidden_column_is_not_an_error(reading_bigquery, catalog_profile):
    th.add_views(reading_bigquery, th.without(th.FACT, "NOME_TASK"))
    fields = tuple(f for f in th.BASE_FIELDS if f != "title")
    reading_bigquery.query_result = th.result([th.task_row(1)], fields)

    result = tasks.list_tasks(catalog_profile(hidden_columns="title"))

    assert [t.task_id for t in result.tasks] == [1]


@pytest.mark.criterio("10-C06")
def test_a_missing_filter_column_is_an_error_even_if_hidden(reading_bigquery, catalog_profile):
    th.add_views(reading_bigquery, th.without(th.STATES, "ID_COMMUNITY"))

    with pytest.raises(ViewSchemaError) as raised:
        tasks.list_tasks(
            catalog_profile(hidden_columns="community_id"), TaskFilter(community_ids=(7,))
        )

    assert "ID_COMMUNITY" in str(raised.value)


@pytest.mark.criterio("10-C06")
@pytest.mark.parametrize("field", ["task_id", "post_id"])
def test_a_row_without_a_required_id_is_a_schema_error(programmed, catalog_profile, field):
    broken = {**th.task_row(2), field: None}
    programmed.query_result = th.result([th.task_row(1), broken])

    with pytest.raises(ViewSchemaError):
        tasks.list_tasks(catalog_profile())

    assert programmed.methods()[-1] == "close"


@pytest.mark.criterio("10-C06")
@pytest.mark.criterio("10-C10")
def test_a_repeated_task_is_a_schema_error(programmed, catalog_profile):
    programmed.query_result = th.result([th.task_row(1), th.task_row(1)])

    with pytest.raises(ViewSchemaError) as raised:
        tasks.list_tasks(catalog_profile())

    assert "ID_TASK" in str(raised.value)


@pytest.mark.criterio("10-C10")
def test_a_task_without_community_and_optional_values(programmed, catalog_profile):
    empty = {f: None for f in th.BASE_FIELDS if f not in {"task_id", "post_id"}}
    programmed.query_result = th.result([th.task_row(5, **empty)])

    (task,) = tasks.list_tasks(catalog_profile()).tasks

    assert (task.task_id, task.post_id) == (5, 105)
    assert task.state == "open"
    assert task.community_id is None
    assert task.deleted is None


# --- Testo esatto della query (spec 12, T01) -------------------------------------------------

base_select = (
    "SELECT t.ID_TASK AS task_id, t.ID_POST AS post_id, t.NOME_TASK AS title, "
    "t.DATA_ASSEGNAZIONE AS due_at, t.DATA_EVSIONE AS completed_at, "
    "t.ULTIMA_MODIFICA AS modified_at, t.CANCELLATO AS deleted, t.TYPE_ID AS type_id, "
    "t.ID_USER AS assignee_user_id, t.ID_GROUP AS assignee_group_id, "
    "s.ID_COMMUNITY AS community_id, s.NOME_COMMUNITY AS community_name"
)
names_select = (
    ", u.NOME_UTENTE AS assignee_first_name, u.COGNOME_UTENTE AS assignee_last_name, "
    "u.EMAIL AS assignee_email, g.NOME_GROUP AS assignee_group_name"
)


@pytest.mark.criterio("12-C06")
@pytest.mark.criterio("12-C17")
@pytest.mark.parametrize("names", [False, True])
@pytest.mark.parametrize("single", [False, True], ids=["list", "get"])
def test_the_exact_query_without_a_choice_of_fields(programmed, catalog_profile, names, single):
    fields = (*th.BASE_FIELDS, *th.NAME_FIELDS) if names else th.BASE_FIELDS
    programmed.query_result = th.result([th.task_row(1)], fields)

    if single:
        tasks.get_task(catalog_profile(), 1, names=names)
    else:
        tasks.list_tasks(catalog_profile(), names=names)

    lines = [
        base_select + (names_select if names else ""),
        f"FROM {FROM}.`{th.FACT}` AS t",
        COMMUNITY_JOIN,
        *([USERS_JOIN, GROUPS_JOIN] if names else []),
        f"WHERE {'t.ID_TASK = @task_id' if single else NOT_DELETED}",
        "ORDER BY t.ID_TASK",
    ]
    sql, _ = _job(programmed)
    assert sql == "\n".join(lines)


# --- Scelta dei campi (spec 12, T08) ---------------------------------------------------------


def _views(client):
    return [c.target.split(".")[-1] for c in client.calls if c.method == "get_table"]


@pytest.mark.criterio("12-C06")
@pytest.mark.parametrize("single", [False, True], ids=["list", "get"])
def test_only_the_columns_of_the_chosen_fields_are_read(programmed, catalog_profile, single):
    programmed.query_result = th.result([th.task_row(1)], ("title", "due_at"))
    chosen = [" Title", "", "Due_At", "title"]

    if single:
        task = tasks.get_task(catalog_profile(), 1, fields=chosen, names=True)
    else:
        (task,) = tasks.list_tasks(catalog_profile(), fields=chosen, names=True).tasks

    sql, _ = _job(programmed)
    assert sql == "\n".join(
        [
            "SELECT t.NOME_TASK AS title, t.DATA_ASSEGNAZIONE AS due_at",
            f"FROM {FROM}.`{th.FACT}` AS t",
            f"WHERE {'t.ID_TASK = @task_id' if single else NOT_DELETED}",
            "ORDER BY t.ID_TASK",
        ]
    )
    assert _views(programmed) == [th.FACT]
    assert (task.title, task.task_id) == ("Example task 1", None)


@pytest.mark.criterio("12-C06")
def test_the_join_of_a_chosen_name_is_the_only_one(programmed, catalog_profile):
    chosen = ("assignee_group_name", "task_id")
    programmed.query_result = th.result([th.task_row(1)], chosen)

    tasks.list_tasks(catalog_profile(), fields=chosen, names=True)

    sql, _ = _job(programmed)
    assert sql.startswith("SELECT g.NOME_GROUP AS assignee_group_name, t.ID_TASK AS task_id\n")
    assert GROUPS_JOIN in sql
    assert th.USERS not in sql
    assert th.STATES not in sql


@pytest.mark.criterio("12-C06")
def test_a_filter_on_a_field_not_chosen_still_applies(programmed, catalog_profile):
    programmed.query_result = th.result([th.task_row(1)], ("title",))

    tasks.list_tasks(
        catalog_profile(), TaskFilter(community_ids=(7,), state="open"), fields=["title"]
    )

    sql, config = _job(programmed)
    assert sql.startswith("SELECT t.NOME_TASK AS title\n")
    assert COMMUNITY_JOIN in sql
    assert "s.ID_COMMUNITY IN UNNEST(@community_ids)" in sql
    assert "t.DATA_EVSIONE IS NULL" in sql
    assert set(_parameters(config)) == {"community_ids"}


@pytest.mark.criterio("12-C06")
def test_the_state_alone_does_not_read_the_completion_date(programmed, catalog_profile):
    programmed.query_result = bf.FakeQuery(
        columns=[bf.column("state_done", "BOOLEAN")],
        rows=[{"state_done": True}, {"state_done": False}],
    )

    result = tasks.list_tasks(catalog_profile(), fields=["state"])

    sql, _ = _job(programmed)
    assert sql.startswith("SELECT (t.DATA_EVSIONE IS NOT NULL) AS state_done\n")
    assert [t.state for t in result.tasks] == ["done", "open"]
    assert all(t.completed_at is None for t in result.tasks)


@pytest.mark.criterio("12-C06")
def test_a_missing_column_that_is_not_needed_is_not_an_error(reading_bigquery, catalog_profile):
    th.add_views(reading_bigquery, th.without(th.FACT, "NOME_TASK"))
    reading_bigquery.query_result = th.result([th.task_row(1)], ("task_id",))

    result = tasks.list_tasks(catalog_profile(), fields=["task_id"])

    assert [t.task_id for t in result.tasks] == [1]


@pytest.mark.criterio("12-C08")
@pytest.mark.parametrize(
    ("fields", "names", "message"),
    [
        (["NOME_TASK"], False, "field 'NOME_TASK': it does not exist; available fields: task_id,"),
        (["title"], False, "field 'title': it is hidden by hidden_columns"),
        (["assignee_email"], False, "field 'assignee_email': it needs --names"),
        (["assignee_last_name"], False, "field 'assignee_last_name': it is hidden"),
        (["assignee_last_name"], True, "field 'assignee_last_name': it is hidden"),
        ([], False, "no field given"),
        ([" ", ""], False, "no field given"),
    ],
)
@pytest.mark.parametrize("single", [False, True], ids=["list", "get"])
def test_refused_fields_stop_before_the_client(  # noqa: PLR0913, PLR0917
    programmed, catalog_profile, fields, names, message, single
):
    profile = catalog_profile(hidden_columns="NOME_TASK,assignee_last_name")

    read, args = (tasks.get_task, [1]) if single else (tasks.list_tasks, [])

    with pytest.raises(FieldSelectionError) as raised:
        read(profile, *args, fields=fields, names=names)

    text = str(raised.value)
    assert message in text
    if "available" in text:
        listed = text.split("available fields: ")[1].split(", ")
        assert listed == [f for f in th.TASK_FIELDS if f != "title"]
    assert programmed.built == 0
