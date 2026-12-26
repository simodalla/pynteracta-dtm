# SPDX-License-Identifier: Apache-2.0
"""Interfaccia pubblica delle letture tipizzate dei task (spec 10)."""

from __future__ import annotations

import csv
import io
import json
from datetime import datetime

import pydantic
import pytest
import tasks_helpers as th
from google.api_core import exceptions as api_exceptions

from pynteracta_dtm import exceptions, tasks
from pynteracta_dtm.exceptions import (
    ColumnProblem,
    DtmError,
    FieldSelectionError,
    HiddenFieldsError,
    TaskFilterError,
    TaskNotFoundError,
    ViewSchemaError,
)
from pynteracta_dtm.logging import configure_logging

ALL = 5

# --- Eccezioni (T03) --------------------------------------------------------------------------


@pytest.mark.criterio("10-C12")
@pytest.mark.parametrize(
    "error", [ViewSchemaError, TaskNotFoundError, TaskFilterError, HiddenFieldsError]
)
def test_new_errors_derive_from_the_package_base(error):
    assert issubclass(error, DtmError)
    assert error.__name__ in exceptions.__all__


@pytest.mark.criterio("10-C12")
def test_usage_errors_are_value_errors_and_the_others_are_not():
    assert issubclass(TaskFilterError, ValueError)
    assert issubclass(HiddenFieldsError, ValueError)
    assert not issubclass(ViewSchemaError, ValueError)
    assert not issubclass(TaskNotFoundError, ValueError)


@pytest.mark.criterio("10-C12")
def test_view_schema_error_carries_view_column_and_types():
    problem = ColumnProblem("FACT_TASK", "DATA_EVSIONE", "DATETIME", "TIMESTAMP")

    error = ViewSchemaError.from_problems([problem])

    assert error.problems == (problem,)
    assert (problem.view, problem.column, problem.expected, problem.found) == (
        "FACT_TASK",
        "DATA_EVSIONE",
        "DATETIME",
        "TIMESTAMP",
    )


@pytest.mark.criterio("10-C12")
def test_task_not_found_error_carries_the_id():
    error = TaskNotFoundError(42)

    assert error.task_id == 42  # noqa: PLR2004
    assert str(error) == "task 42 not found"


# --- list_tasks (T06) ---------------------------------------------------------------------------


@pytest.fixture
def programmed(tasks_bigquery):
    tasks_bigquery.query_result = th.result([th.task_row(i) for i in range(1, 6)])
    return tasks_bigquery


@pytest.mark.criterio("10-C12")
def test_list_returns_a_typed_result_with_job_and_bytes(programmed, catalog_profile, capsys):
    # I log seguono la configurazione di chi chiama: qui vanno su stderr.
    configure_logging("debug")
    result = tasks.list_tasks(catalog_profile())

    assert isinstance(result, tasks.TaskList)
    assert all(isinstance(task, tasks.Task) for task in result.tasks)
    assert len(result.tasks) == ALL
    assert result.total_rows == ALL
    assert result.truncated is False
    assert result.job_id == "example-job-1"
    assert result.bytes_processed == programmed.query_result.estimated_bytes
    assert result.bytes_billed == programmed.query_result.bytes_billed
    assert result.hidden_fields == th.NAME_FIELDS
    assert capsys.readouterr().out == ""


@pytest.mark.criterio("10-C12")
def test_a_limit_truncates_and_keeps_the_total(programmed, catalog_profile):
    result = tasks.list_tasks(catalog_profile(), limit=2)

    assert [task.task_id for task in result.tasks] == [1, 2]
    assert result.total_rows == ALL
    assert result.truncated is True
    assert programmed.calls[-2].max_results == 2  # noqa: PLR2004


@pytest.mark.criterio("10-C12")
def test_without_a_limit_every_row_is_returned_whatever_max_rows(programmed, catalog_profile):
    result = tasks.list_tasks(catalog_profile(max_rows=2))

    assert len(result.tasks) == ALL
    assert result.truncated is False


@pytest.mark.criterio("10-C12")
def test_task_list_is_frozen(programmed, catalog_profile):
    result = tasks.list_tasks(catalog_profile())

    with pytest.raises(pydantic.ValidationError):
        result.truncated = True  # type: ignore[misc]


# --- iter_tasks, get_task, export_tasks (T07) -------------------------------------------------

MANY_TASKS = 250
PAGE = 100


@pytest.fixture
def paged(tasks_bigquery):
    tasks_bigquery.query_result = th.result(
        [th.task_row(i) for i in range(1, MANY_TASKS + 1)], page_size=PAGE
    )
    return tasks_bigquery


@pytest.mark.criterio("10-C12")
def test_iter_tasks_gives_pages_of_tasks_and_closes_the_client(paged, catalog_profile):
    pages = tasks.iter_tasks(catalog_profile(max_rows=2))

    sizes = [len(page) for page in pages]

    assert sizes == [PAGE, PAGE, MANY_TASKS - 2 * PAGE]
    assert pages.hidden_fields == th.NAME_FIELDS
    assert pages.fields == th.TASK_FIELDS
    assert paged.methods() == [
        "get_table",
        "get_table",
        "dry_run",
        "query",
        "result",
        "close",
    ]
    assert paged.calls[4].max_results is None


@pytest.mark.criterio("10-C12")
def test_iter_tasks_close_without_reading_closes_the_client(paged, catalog_profile):
    pages = tasks.iter_tasks(catalog_profile())

    pages.close()
    pages.close()

    assert paged.methods()[-1] == "close"
    assert paged.methods().count("close") == 1


@pytest.mark.criterio("10-C12")
def test_iter_tasks_closes_the_client_when_a_page_fails(paged, catalog_profile):
    paged.query_result.page_error = (1, api_exceptions.ServiceUnavailable("down"))
    pages = tasks.iter_tasks(catalog_profile())

    with pytest.raises(exceptions.BigQueryError):
        list(pages)

    assert paged.methods()[-1] == "close"


@pytest.mark.criterio("10-C06")
def test_iter_tasks_finds_a_task_repeated_across_pages(tasks_bigquery, catalog_profile):
    rows = [th.task_row(i) for i in range(1, PAGE + 1)] + [th.task_row(1)]
    tasks_bigquery.query_result = th.result(rows, page_size=PAGE)

    with pytest.raises(exceptions.ViewSchemaError):
        list(tasks.iter_tasks(catalog_profile()))

    assert tasks_bigquery.methods()[-1] == "close"


@pytest.mark.criterio("10-C06")
def test_iter_tasks_closes_the_client_when_the_schema_is_wrong(reading_bigquery, catalog_profile):
    th.add_views(reading_bigquery, th.without(th.FACT, "ID_TASK"))

    with pytest.raises(exceptions.ViewSchemaError):
        tasks.iter_tasks(catalog_profile())

    assert reading_bigquery.methods() == ["get_table", "get_table", "close"]


@pytest.mark.criterio("10-C11")
def test_get_task_reads_one_task_by_id_even_if_deleted(tasks_bigquery, catalog_profile):
    tasks_bigquery.query_result = th.result([th.task_row(42, deleted=1)])

    task = tasks.get_task(catalog_profile(), 42)

    ((sql, config),) = tasks_bigquery.jobs
    assert "t.ID_TASK = @task_id" in sql
    assert "CANCELLATO !=" not in sql
    ((parameter),) = config.query_parameters
    assert (parameter.name, parameter.type_, parameter.value) == ("task_id", "INT64", 42)
    assert "42" not in sql
    assert task.task_id == 42  # noqa: PLR2004
    assert task.deleted is True
    assert tasks_bigquery.methods()[-1] == "close"


@pytest.mark.criterio("10-C11")
def test_get_task_with_names(tasks_bigquery, catalog_profile):
    tasks_bigquery.query_result = th.result([th.task_row(3)], (*th.BASE_FIELDS, *th.NAME_FIELDS))

    task = tasks.get_task(catalog_profile(), 3, names=True)

    assert task.assignee_email == "person3@example.com"
    assert th.USERS in tasks_bigquery.jobs[0][0]


@pytest.mark.criterio("10-C11")
def test_get_task_not_found(tasks_bigquery, catalog_profile):
    tasks_bigquery.query_result = th.result([])

    with pytest.raises(exceptions.TaskNotFoundError) as raised:
        tasks.get_task(catalog_profile(), 99)

    assert raised.value.task_id == 99  # noqa: PLR2004
    assert tasks_bigquery.methods()[-1] == "close"


@pytest.mark.criterio("10-C11")
@pytest.mark.criterio("10-C06")
def test_get_task_with_two_rows_is_a_schema_error(tasks_bigquery, catalog_profile):
    tasks_bigquery.query_result = th.result([th.task_row(5), th.task_row(5)])

    with pytest.raises(exceptions.ViewSchemaError):
        tasks.get_task(catalog_profile(), 5)


@pytest.mark.criterio("10-C11")
@pytest.mark.parametrize("task_id", [True, "7", 1.0])
def test_get_task_refuses_an_id_that_is_not_an_integer(tasks_bigquery, catalog_profile, task_id):
    with pytest.raises(exceptions.TaskFilterError):
        tasks.get_task(catalog_profile(), task_id)

    assert tasks_bigquery.built == 0


@pytest.mark.criterio("10-C11")
@pytest.mark.parametrize("task_id", [0, -1])
def test_get_task_reads_zero_and_negative_ids_like_the_others(
    tasks_bigquery, catalog_profile, task_id
):
    tasks_bigquery.query_result = th.result([])

    with pytest.raises(exceptions.TaskNotFoundError):
        tasks.get_task(catalog_profile(), task_id)

    ((_, config),) = tasks_bigquery.jobs
    assert config.query_parameters[0].value == task_id


def _read_export(path, fmt):
    if fmt == "csv":
        return list(csv.DictReader(io.StringIO(path.read_text(encoding="utf-8"))))
    if fmt == "json":
        return json.loads(path.read_text(encoding="utf-8"))
    if fmt == "yaml":
        from ruamel.yaml import YAML  # noqa: PLC0415

        return YAML(typ="safe").load(path.read_text(encoding="utf-8"))
    import pyarrow.parquet as pq  # noqa: PLC0415

    return pq.read_table(path).to_pylist()


@pytest.mark.criterio("10-C08")
@pytest.mark.parametrize("fmt", ["csv", "json", "yaml", "parquet"])
def test_export_writes_every_task_with_field_names(paged, catalog_profile, tmp_path, fmt):
    path = tmp_path / f"tasks.{fmt}"

    written = tasks.export_tasks(catalog_profile(max_rows=2), path)

    assert written == MANY_TASKS
    rows = _read_export(path, fmt)
    assert len(rows) == MANY_TASKS
    assert tuple(rows[0]) == th.TASK_FIELDS
    assert str(rows[0]["task_id"]) == "1"
    assert rows[0]["state"] == "done"


@pytest.mark.criterio("10-C09")
@pytest.mark.parametrize(
    ("timezone", "text"),
    [(None, "2030-01-31T09:30:00+00:00"), ("Europe/Rome", "2030-01-31T10:30:00+01:00")],
)
def test_export_dates_are_utc_or_in_the_given_zone(
    tasks_bigquery, catalog_profile, tmp_path, timezone, text
):
    due = datetime(2030, 1, 31, 9, 30)
    tasks_bigquery.query_result = th.result([th.task_row(1, due_at=due)])
    path = tmp_path / "tasks.json"

    tasks.export_tasks(catalog_profile(), path, timezone=timezone)

    assert json.loads(path.read_text(encoding="utf-8"))[0]["due_at"] == text


@pytest.mark.criterio("10-C08")
@pytest.mark.criterio("10-C09")
@pytest.mark.parametrize("count", [0, 2])
def test_export_parquet_has_the_types_of_the_plan(tasks_bigquery, catalog_profile, tmp_path, count):
    import pyarrow as pa  # noqa: PLC0415
    import pyarrow.parquet as pq  # noqa: PLC0415

    tasks_bigquery.query_result = th.result([th.task_row(i) for i in range(1, count + 1)])
    path = tmp_path / "tasks.parquet"

    tasks.export_tasks(catalog_profile(), path, timezone="Europe/Rome")

    schema = pq.read_schema(path)
    assert schema.field("task_id").type == pa.int64()
    assert schema.field("title").type == pa.string()
    assert schema.field("state").type == pa.string()
    assert schema.field("deleted").type == pa.bool_()
    assert schema.field("due_at").type == pa.timestamp("us", tz="Europe/Rome")
    assert pq.read_table(path).num_rows == count


@pytest.mark.criterio("10-C08")
@pytest.mark.parametrize(("name", "fmt"), [("tasks.txt", None), ("tasks.csv", "xml")])
def test_export_checks_the_format_before_the_client(
    tasks_bigquery, catalog_profile, tmp_path, name, fmt
):
    with pytest.raises(exceptions.ExportFormatError):
        tasks.export_tasks(catalog_profile(), tmp_path / name, fmt)

    assert tasks_bigquery.built == 0


@pytest.mark.criterio("10-C08")
def test_export_checks_the_library_before_the_client(
    tasks_bigquery, catalog_profile, tmp_path, no_extra
):
    no_extra("pyarrow")

    with pytest.raises(exceptions.ConfigurationError):
        tasks.export_tasks(catalog_profile(), tmp_path / "tasks.parquet")

    assert tasks_bigquery.built == 0


@pytest.mark.criterio("10-C09")
def test_export_checks_the_zone_before_the_client(tasks_bigquery, catalog_profile, tmp_path):
    with pytest.raises(ValueError, match="unknown time zone"):
        tasks.export_tasks(catalog_profile(), tmp_path / "tasks.csv", timezone="Example/Nowhere")

    assert tasks_bigquery.built == 0


@pytest.mark.criterio("10-C08")
def test_export_keeps_the_previous_file_when_a_page_fails(paged, catalog_profile, tmp_path):
    paged.query_result.page_error = (1, api_exceptions.ServiceUnavailable("down"))
    path = tmp_path / "tasks.csv"
    path.write_bytes(b"previous content")

    with pytest.raises(exceptions.BigQueryError):
        tasks.export_tasks(catalog_profile(), path)

    assert path.read_bytes() == b"previous content"
    assert sorted(p.name for p in tmp_path.iterdir() if p.suffix != ".toml") == ["tasks.csv"]
    assert paged.methods()[-1] == "close"


@pytest.mark.criterio("10-C05")
@pytest.mark.criterio("10-C08")
def test_export_leaves_out_hidden_fields(tasks_bigquery, catalog_profile, tmp_path):
    fields = tuple(f for f in th.BASE_FIELDS if f != "title")
    tasks_bigquery.query_result = th.result([th.task_row(1)], fields)
    path = tmp_path / "tasks.csv"

    tasks.export_tasks(catalog_profile(hidden_columns="NOME_TASK"), path)

    assert tuple(_read_export(path, "csv")[0]) == tuple(f for f in th.TASK_FIELDS if f != "title")


@pytest.mark.criterio("10-C05")
def test_read_fields_without_network(tasks_bigquery):
    assert tasks.read_fields([]) == th.TASK_FIELDS
    assert tasks.read_fields([], names=True) == (*th.TASK_FIELDS, *th.NAME_FIELDS)
    assert "title" not in tasks.read_fields(["nome_task"])
    hidden = tasks.read_fields(["DATA_EVSIONE"])
    assert "state" not in hidden
    assert "completed_at" not in hidden
    assert tasks_bigquery.built == 0


# --- Scelta dei campi (spec 12, T08) ---------------------------------------------------------

chosen = ("title", "task_id", "due_at")


@pytest.fixture
def one(tasks_bigquery):
    tasks_bigquery.query_result = th.result([th.task_row(1)], chosen)
    return tasks_bigquery


@pytest.mark.criterio("12-C17")
def test_read_fields_follows_the_choice(tasks_bigquery):
    assert tasks.read_fields([], fields=["Title", " task_id"]) == ("title", "task_id")
    assert tasks.read_fields([], fields=["assignee_email"], names=True) == ("assignee_email",)
    assert tasks.read_fields(["title"], fields=None)[:2] == ("task_id", "post_id")
    with pytest.raises(FieldSelectionError):
        tasks.read_fields(["title"], fields=["title"])
    assert tasks_bigquery.built == 0


@pytest.mark.criterio("12-C17")
@pytest.mark.usefixtures("one")
def test_the_fields_not_chosen_are_among_the_missing_ones(catalog_profile):
    missing = tuple(f for f in tasks.Task.model_fields if f not in chosen)

    result = tasks.list_tasks(catalog_profile(), fields=chosen)
    pages = tasks.iter_tasks(catalog_profile(), fields=chosen)

    assert result.hidden_fields == missing
    assert pages.hidden_fields == missing
    assert pages.fields == chosen
    assert [[t.title for t in page] for page in pages] == [["Example task 1"]]


@pytest.mark.criterio("12-C06")
@pytest.mark.criterio("12-C17")
@pytest.mark.usefixtures("one")
@pytest.mark.parametrize("fmt", ["csv", "json", "yaml", "parquet"])
def test_export_writes_the_chosen_fields_in_order(catalog_profile, tmp_path, fmt):
    path = tmp_path / f"tasks.{fmt}"

    written = tasks.export_tasks(catalog_profile(), path, fields=chosen)

    assert written == 1
    (row,) = _read_export(path, fmt)
    assert tuple(row) == chosen
    assert (row["title"], str(row["task_id"])) == ("Example task 1", "1")


@pytest.mark.criterio("12-C08")
@pytest.mark.criterio("12-C17")
def test_pages_and_export_refuse_a_field_before_the_client(one, catalog_profile, tmp_path):
    with pytest.raises(FieldSelectionError):
        tasks.iter_tasks(catalog_profile(), fields=["example_field"])
    with pytest.raises(FieldSelectionError):
        tasks.export_tasks(catalog_profile(), tmp_path / "t.csv", fields=["example_field"])

    assert one.built == 0
    assert not (tmp_path / "t.csv").exists()
