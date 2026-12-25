# SPDX-License-Identifier: Apache-2.0
"""Comandi ``tasks list`` e ``tasks get`` (spec 10, T08 e T09)."""

from __future__ import annotations

import csv
import io
import json
import time
from collections.abc import Iterator
from datetime import datetime

import bigquery_fakes as bf
import google_fakes as gf
import pytest
import requests
import tasks_helpers as th
from google.api_core import exceptions as api_exceptions
from typer.testing import CliRunner

from pynteracta_dtm import _session_store, auth
from pynteracta_dtm.cli import app
from pynteracta_dtm.cli._common import (
    EXIT_AUTH,
    EXIT_BIGQUERY,
    EXIT_CONFIG,
    EXIT_COST,
    EXIT_INVALID_VIEWS,
    EXIT_USAGE,
)

MACHINE = "America/New_York"
GIB = 1_073_741_824
LIMIT_REASON = [{"reason": "bytesBilledLimitExceeded", "message": "Query exceeded limit"}]
MANY = 150
PROFILE_ROWS = 100

runner = CliRunner()


def _cli(config, *args, profile=None):
    head = ["--config-file", str(config)]
    if profile is not None:
        head += ["--profile", profile]
    return runner.invoke(app, [*head, *args])


def _json(config, *args, **options):
    return _cli(config, "--output", "json", *args, **options)


@pytest.fixture(autouse=True)
def machine_zone(monkeypatch: pytest.MonkeyPatch) -> Iterator[str]:
    """Il fuso della macchina forzato a un valore noto, poi rimesso com'era."""
    monkeypatch.setenv("TZ", MACHINE)
    time.tzset()
    yield MACHINE
    monkeypatch.undo()
    time.tzset()


@pytest.fixture
def two(tasks_bigquery):
    tasks_bigquery.query_result = th.result([th.task_row(1), th.task_row(2)])
    return tasks_bigquery


def _job(client):
    ((sql, config),) = client.jobs
    return sql, {p.name: p for p in config.query_parameters}


# --- tasks list: uscita (T08) -----------------------------------------------------------------


@pytest.mark.criterio("10-C01")
def test_list_as_json(two, catalog_config):
    result = _json(catalog_config, "tasks", "list")

    assert result.exit_code == 0, result.stderr
    tasks = json.loads(result.stdout)
    assert [t["task_id"] for t in tasks] == [1, 2]
    assert tuple(tasks[0]) == th.TASK_FIELDS
    assert tasks[0]["state"] == "done"
    assert tasks[0]["deleted"] is False
    assert tasks[0]["due_at"] == "2030-01-31T04:30:00-05:00"
    assert two.methods() == ["get_table", "get_table", "dry_run", "query", "result", "close"]
    assert result.stderr == ""


@pytest.mark.criterio("10-C01")
def test_list_with_no_task(tasks_bigquery, catalog_config):
    tasks_bigquery.query_result = th.result([])

    result = _json(catalog_config, "tasks", "list")

    assert result.exit_code == 0, result.stderr
    assert json.loads(result.stdout) == []


@pytest.mark.criterio("10-C01")
def test_list_as_a_table(two, catalog_config, monkeypatch):
    monkeypatch.setenv("COLUMNS", "400")  # una riga di tabella per task

    result = _cli(catalog_config, "tasks", "list", "--timezone", "UTC")

    assert result.exit_code == 0, result.stderr
    rows = bf.table_rows(result.stdout)
    assert [row[0] for row in rows] == ["1", "2"]
    assert "2030-01-31T09:30:00+00:00" in rows[0]
    assert "Example task 1" in rows[0]
    assert "task_id" in result.stdout
    assert "deleted" not in result.stdout
    assert "assignee_email" not in result.stdout


@pytest.mark.criterio("10-C04")
def test_list_with_names(tasks_bigquery, catalog_config):
    tasks_bigquery.query_result = th.result([th.task_row(1)], (*th.BASE_FIELDS, *th.NAME_FIELDS))

    result = _json(catalog_config, "tasks", "list", "--names")

    assert result.exit_code == 0, result.stderr
    (task,) = json.loads(result.stdout)
    assert task["assignee_email"] == "person1@example.com"
    assert tuple(task)[-4:] == th.NAME_FIELDS
    sql, _ = _job(tasks_bigquery)
    assert th.USERS in sql


@pytest.mark.criterio("10-C04")
def test_list_without_names_reads_no_name_view(two, catalog_config):
    result = _json(catalog_config, "tasks", "list")

    sql, _ = _job(two)
    assert th.USERS not in sql
    assert th.GROUPS not in sql
    assert "assignee_email" not in json.loads(result.stdout)[0]


@pytest.mark.criterio("10-C05")
@pytest.mark.parametrize("output", ["json", "table"])
def test_list_leaves_out_hidden_fields(tasks_bigquery, catalog_config, output):
    fields = tuple(f for f in th.BASE_FIELDS if f != "title")
    tasks_bigquery.query_result = th.result([th.task_row(1)], fields)

    result = _cli(
        catalog_config, "--output", output, "--hidden-columns", "NOME_TASK", "tasks", "list"
    )

    assert result.exit_code == 0, result.stderr
    assert "title" not in result.stdout
    assert "Example task 1" not in result.stdout


@pytest.mark.criterio("10-C05")
def test_list_with_every_field_hidden_exits_2(tasks_bigquery, catalog_config):
    every = ",".join([*th.FIELD_TYPES, "state"])

    result = _cli(catalog_config, "--hidden-columns", every, "tasks", "list")

    assert result.exit_code == EXIT_USAGE
    assert "all the task fields are hidden" in result.stderr
    assert tasks_bigquery.calls == []


# --- tasks list: filtri e date (T08) ----------------------------------------------------------


@pytest.mark.criterio("10-C02")
def test_list_filters_become_parameters(two, catalog_config):
    result = _json(
        catalog_config,
        "tasks",
        "list",
        "--state",
        "open",
        "--community",
        "7",
        "--community",
        "8",
        "--assignee-user",
        "11",
        "--assignee-group",
        "21",
        "--post",
        "101",
        "--include-deleted",
    )

    assert result.exit_code == 0, result.stderr
    sql, parameters = _job(two)
    assert "t.DATA_EVSIONE IS NULL" in sql
    assert "CANCELLATO" not in sql.split("FROM", 1)[1]
    assert parameters["community_ids"].values == [7, 8]
    assert parameters["assignee_user_ids"].values == [11]
    assert parameters["assignee_group_ids"].values == [21]
    assert parameters["post_ids"].values == [101]


@pytest.mark.criterio("10-C03")
@pytest.mark.parametrize(
    ("args", "name", "value"),
    [
        # Senza fuso: il fuso della macchina (New York, -5 d'inverno).
        (["--due-from", "2030-01-31T10:00"], "due_from", datetime(2030, 1, 31, 15, 0)),
        (["--due-from", "2030-01-31"], "due_from", datetime(2030, 1, 31, 5, 0)),
        # Un giorno in --due-to include tutto il giorno.
        (
            ["--due-to", "2030-01-31"],
            "due_to",
            datetime(2030, 2, 1, 4, 59, 59, 999999),
        ),
        # Anche scritto nella forma compatta di ISO 8601.
        (
            ["--due-to", "20300131"],
            "due_to",
            datetime(2030, 2, 1, 4, 59, 59, 999999),
        ),
        (["--due-from", "20300131"], "due_from", datetime(2030, 1, 31, 5, 0)),
        # Con --timezone le date senza fuso valgono lì.
        (
            ["--timezone", "Europe/Rome", "--modified-since", "2030-07-01T08:00"],
            "modified_since",
            datetime(2030, 7, 1, 6, 0),
        ),
        # Con il fuso nella data vale quello.
        (["--due-from", "2030-01-31T10:00+01:00"], "due_from", datetime(2030, 1, 31, 9, 0)),
        (["--due-from", "2030-01-31T10:00Z"], "due_from", datetime(2030, 1, 31, 10, 0)),
    ],
)
def test_list_dates_are_read_in_the_display_zone(two, catalog_config, args, name, value):
    result = _json(catalog_config, "tasks", "list", *args)

    assert result.exit_code == 0, result.stderr
    _, parameters = _job(two)
    assert parameters[name].type_ == "DATETIME"
    assert parameters[name].value == value


@pytest.mark.criterio("10-C03")
@pytest.mark.parametrize(
    ("args", "message"),
    [
        (["--due-from", "31/01/2030"], "--due-from"),
        (["--modified-since", "yesterday"], "--modified-since"),
        (["--due-from", "2030-02-01", "--due-to", "2030-01-01"], "--due-from is after --due-to"),
        (["--community", "seven"], "--community"),
        (["--assignee-user", "1.5"], "--assignee-user"),
        (["--state", "closed"], "--state"),
        (["--timezone", "Example/Nowhere"], "unknown time zone"),
        (["--max-rows", "0"], "--max-rows"),
    ],
)
def test_list_usage_errors_exit_2_without_requests(tasks_bigquery, catalog_config, args, message):
    result = _cli(catalog_config, "tasks", "list", *args)

    assert result.exit_code == EXIT_USAGE, result.stderr
    assert message in result.stderr
    assert tasks_bigquery.built == 0


@pytest.mark.criterio("10-C09")
@pytest.mark.parametrize(
    ("args", "due"),
    [
        ([], "2030-01-31T04:30:00-05:00"),
        (["--timezone", "Europe/Rome"], "2030-01-31T10:30:00+01:00"),
        (["--timezone", "UTC"], "2030-01-31T09:30:00+00:00"),
    ],
)
def test_list_dates_on_screen_in_the_chosen_zone(two, catalog_config, args, due):
    result = _json(catalog_config, "tasks", "list", *args)

    task = json.loads(result.stdout)[0]
    assert task["due_at"] == due


# --- tasks list: righe a video ed export (T08) ------------------------------------------------


@pytest.fixture
def many(tasks_bigquery):
    tasks_bigquery.query_result = th.result([th.task_row(i) for i in range(1, MANY + 1)])
    return tasks_bigquery


@pytest.mark.criterio("10-C07")
@pytest.mark.parametrize(("option", "shown"), [(None, PROFILE_ROWS), ("5", 5), ("500", 100)])
def test_list_rows_on_screen_are_capped(many, catalog_config, option, shown):
    args = [] if option is None else ["--max-rows", option]

    result = _json(catalog_config, "tasks", "list", *args)

    assert result.exit_code == 0, result.stderr
    assert len(json.loads(result.stdout)) == shown
    assert f"showing {shown} of {MANY} rows" in result.stderr
    assert "--export" in result.stderr


@pytest.mark.criterio("10-C08")
@pytest.mark.parametrize("fmt", ["csv", "json", "yaml", "parquet"])
def test_list_export_writes_every_task(many, catalog_config, tmp_path, fmt):
    path = tmp_path / f"tasks.{fmt}"

    result = _cli(catalog_config, "tasks", "list", "--export", str(path))

    assert result.exit_code == 0, result.stderr
    assert result.stdout == ""
    assert f"Wrote {MANY} rows to {path} ({fmt})" in result.stderr
    assert path.exists()


@pytest.mark.criterio("10-C08")
@pytest.mark.criterio("10-C09")
def test_list_export_in_utc_or_the_given_zone(two, catalog_config, tmp_path):
    utc = tmp_path / "utc.csv"
    rome = tmp_path / "rome.csv"

    first = _cli(catalog_config, "tasks", "list", "--export", str(utc))
    second = _cli(
        catalog_config, "tasks", "list", "--export", str(rome), "--timezone", "Europe/Rome"
    )

    assert first.exit_code == second.exit_code == 0
    utc_rows = list(csv.DictReader(io.StringIO(utc.read_text(encoding="utf-8"))))
    rome_rows = list(csv.DictReader(io.StringIO(rome.read_text(encoding="utf-8"))))
    assert utc_rows[0]["due_at"] == "2030-01-31T09:30:00+00:00"
    assert rome_rows[0]["due_at"] == "2030-01-31T10:30:00+01:00"
    assert tuple(utc_rows[0]) == th.TASK_FIELDS


@pytest.mark.criterio("10-C08")
def test_list_export_format_option(two, catalog_config, tmp_path):
    path = tmp_path / "tasks.out"

    result = _cli(catalog_config, "tasks", "list", "--export", str(path), "--export-format", "json")

    assert result.exit_code == 0, result.stderr
    assert len(json.loads(path.read_text(encoding="utf-8"))) == 2  # noqa: PLR2004


@pytest.mark.criterio("10-C08")
def test_list_export_without_the_extra_exits_3(two, catalog_config, tmp_path, no_extra):
    no_extra("pyarrow")

    result = _cli(catalog_config, "tasks", "list", "--export", str(tmp_path / "t.parquet"))

    assert result.exit_code == EXIT_CONFIG
    assert two.built == 0


@pytest.mark.criterio("10-C08")
def test_list_export_with_an_unknown_format_exits_2(two, catalog_config, tmp_path):
    result = _cli(catalog_config, "tasks", "list", "--export", str(tmp_path / "t.txt"))

    assert result.exit_code == EXIT_USAGE
    assert two.built == 0


@pytest.mark.criterio("10-C08")
def test_list_export_to_an_unwritable_path_exits_1(two, catalog_config, tmp_path):
    blocker = tmp_path / "blocker"
    blocker.write_text("x", encoding="utf-8")

    result = _cli(catalog_config, "tasks", "list", "--export", str(blocker / "t.csv"))

    assert result.exit_code == 1
    assert "cannot write" in result.stderr


# --- Codici di uscita (T08 e T09) -------------------------------------------------------------

COMMANDS = {"list": ["tasks", "list"], "get": ["tasks", "get", "1"]}


@pytest.fixture(params=sorted(COMMANDS))
def command(request):
    return COMMANDS[request.param]


@pytest.fixture
def stored_session(catalog_profile, memory_keychain):
    store = _session_store.open_store(catalog_profile())
    store.save(
        _session_store.StoredSession(refresh_token=gf.REFRESH_TOKEN, email=gf.EMAIL, login_at="t"),
        gf.CLIENT_ID,
        gf.CLIENT_SECRET,
    )
    return store


@pytest.mark.criterio("10-C13")
@pytest.mark.parametrize(
    ("profile", "field"), [("noproject", "project"), ("noread", "read_dataset")]
)
def test_missing_project_or_read_dataset_exits_3(
    catalog_config, command, monkeypatch, profile, field
):
    built = []
    monkeypatch.setattr(auth, "bigquery_client", built.append)

    result = _cli(catalog_config, *command, profile=profile)

    assert result.exit_code == EXIT_CONFIG
    assert f"'{field}'" in result.stderr
    assert built == []


@pytest.mark.criterio("10-C13")
@pytest.mark.usefixtures("stored_session")
def test_rejected_session_exits_4(catalog_config, command, google):
    google.post(gf.TOKEN_URL).mock(return_value=gf.error_response("invalid_grant"))

    result = _cli(catalog_config, *command)

    assert result.exit_code == EXIT_AUTH, result.stderr
    assert "auth login" in result.stderr


@pytest.mark.criterio("10-C13")
@pytest.mark.usefixtures("memory_keychain")
def test_missing_session_exits_4(catalog_config, command):
    result = _cli(catalog_config, *command)

    assert result.exit_code == EXIT_AUTH
    assert "auth login" in result.stderr


@pytest.mark.criterio("10-C13")
def test_network_error_exits_5(tasks_bigquery, catalog_config, command):
    tasks_bigquery.errors[f"{bf.READ_DATASET}.{th.FACT}"] = requests.ConnectionError("down")

    result = _cli(catalog_config, *command)

    assert result.exit_code == EXIT_BIGQUERY
    assert "ConnectionError" in result.stderr
    assert result.stdout == ""


@pytest.mark.criterio("10-C06")
def test_missing_view_exits_5(reading_bigquery, catalog_config, command):
    result = _cli(catalog_config, *command)

    assert result.exit_code == EXIT_BIGQUERY
    assert th.FACT in result.stderr


@pytest.mark.criterio("10-C13")
def test_estimate_over_the_cap_exits_6_without_job(two, catalog_config, command):
    two.query_result.estimated_bytes = GIB + 1

    result = _cli(catalog_config, *command)

    assert result.exit_code == EXIT_COST
    assert two.jobs == []


@pytest.mark.criterio("10-C13")
def test_job_stopped_for_the_cap_exits_6(two, catalog_config, command):
    two.query_result.result_error = api_exceptions.BadRequest("limit", errors=LIMIT_REASON)

    result = _cli(catalog_config, *command)

    assert result.exit_code == EXIT_COST


@pytest.mark.criterio("10-C06")
def test_wrong_schema_exits_7_without_dry_run(reading_bigquery, catalog_config, command):
    th.add_views(reading_bigquery, th.retyped(th.FACT, "DATA_EVSIONE", "TIMESTAMP"))

    result = _cli(catalog_config, *command)

    assert result.exit_code == EXIT_INVALID_VIEWS
    assert th.FACT in result.stderr
    assert "DATA_EVSIONE" in result.stderr
    assert "TIMESTAMP" in result.stderr
    assert "DATETIME" in result.stderr
    assert "dry_run" not in reading_bigquery.methods()


@pytest.mark.criterio("10-C06")
def test_a_row_without_task_id_exits_7(tasks_bigquery, catalog_config):
    tasks_bigquery.query_result = th.result([{**th.task_row(1), "task_id": None}])

    result = _cli(catalog_config, "tasks", "list")

    assert result.exit_code == EXIT_INVALID_VIEWS


# --- tasks get (T09) --------------------------------------------------------------------------


@pytest.mark.criterio("10-C11")
def test_get_as_json(tasks_bigquery, catalog_config):
    tasks_bigquery.query_result = th.result([th.task_row(42, deleted=1)])

    result = _json(catalog_config, "tasks", "get", "42")

    assert result.exit_code == 0, result.stderr
    task = json.loads(result.stdout)
    assert isinstance(task, dict)
    assert task["task_id"] == 42  # noqa: PLR2004
    assert task["deleted"] is True
    assert tuple(task) == th.TASK_FIELDS
    assert task["due_at"] == "2030-01-31T04:30:00-05:00"
    sql, parameters = _job(tasks_bigquery)
    assert parameters["task_id"].value == 42  # noqa: PLR2004
    assert "CANCELLATO" not in sql.split("FROM", 1)[1]


@pytest.mark.criterio("10-C11")
def test_get_as_a_table_with_names_and_timezone(tasks_bigquery, catalog_config, monkeypatch):
    monkeypatch.setenv("COLUMNS", "400")
    tasks_bigquery.query_result = th.result([th.task_row(3)], (*th.BASE_FIELDS, *th.NAME_FIELDS))

    result = _cli(catalog_config, "tasks", "get", "3", "--names", "--timezone", "Europe/Rome")

    assert result.exit_code == 0, result.stderr
    rows = dict(bf.table_rows(result.stdout))
    assert "Field" in result.stdout
    assert "Value" in result.stdout
    assert rows["task_id"] == "3"
    assert rows["assignee_email"] == "person3@example.com"
    assert rows["due_at"] == "2030-01-31T10:30:00+01:00"
    assert rows["deleted"] == "false"


@pytest.mark.criterio("10-C05")
def test_get_leaves_out_hidden_fields(tasks_bigquery, catalog_config):
    fields = tuple(f for f in th.BASE_FIELDS if f != "title")
    tasks_bigquery.query_result = th.result([th.task_row(3)], fields)

    result = _json(catalog_config, "--hidden-columns", "title", "tasks", "get", "3")

    assert result.exit_code == 0, result.stderr
    assert "title" not in json.loads(result.stdout)


@pytest.mark.criterio("10-C11")
@pytest.mark.parametrize("separator", [[], ["--"]])
@pytest.mark.parametrize("task_id", ["42", "0", "-1"])
def test_get_of_a_missing_task_exits_1(tasks_bigquery, catalog_config, task_id, separator):
    tasks_bigquery.query_result = th.result([])

    result = _cli(catalog_config, "tasks", "get", *separator, task_id)

    assert result.exit_code == 1
    assert f"task {task_id} not found" in result.stderr
    assert result.stdout == ""


@pytest.mark.criterio("10-C03")
@pytest.mark.parametrize("args", [["seven"], ["1.5"], ["1", "--timezone", "Example/Nowhere"]])
def test_get_usage_errors_exit_2(tasks_bigquery, catalog_config, args):
    result = _cli(catalog_config, "tasks", "get", *args)

    assert result.exit_code == EXIT_USAGE
    assert tasks_bigquery.built == 0


@pytest.mark.criterio("10-C06")
def test_get_with_two_rows_exits_7(tasks_bigquery, catalog_config):
    tasks_bigquery.query_result = th.result([th.task_row(5), th.task_row(5)])

    result = _cli(catalog_config, "tasks", "get", "5")

    assert result.exit_code == EXIT_INVALID_VIEWS


# --- Scelta dei campi e campi brevi (spec 12, T09) --------------------------------------------

short_fields = (
    "task_id",
    "post_id",
    "title",
    "state",
    "due_at",
    "assignee_user_id",
    "assignee_group_id",
    "community_id",
)


def _program(client, *fields):
    """La risposta con le sole colonne che la query chiede per ``fields``."""
    row = {**th.task_row(1), "state_done": True}
    types = {**th.FIELD_TYPES, "state_done": "BOOLEAN"}
    read = ["state_done" if f == "state" else f for f in fields]
    client.query_result = bf.FakeQuery(
        columns=[bf.column(f, types[f]) for f in read], rows=[{f: row[f] for f in read}]
    )


def _header(stdout):
    """I nomi delle colonne di una tabella."""
    line = next(line for line in stdout.splitlines() if "┃" in line)
    return tuple(cell.strip() for cell in line.strip("┃").split("┃"))


def _selected(client):
    sql, _ = _job(client)
    return [part.rsplit(" AS ", 1)[1] for part in sql.split("\n")[0].split(", ")]


@pytest.mark.criterio("12-C06")
@pytest.mark.parametrize("chosen", ["due_at,title", " Due_At , title,,Title,"])
def test_list_shows_the_chosen_fields_in_order(tasks_bigquery, catalog_config, tmp_path, chosen):
    _program(tasks_bigquery, "due_at", "title")
    path = tmp_path / "tasks.csv"
    args = ["tasks", "list", "--names", "--timezone", "UTC", "--fields", chosen]

    table = _cli(catalog_config, *args)
    shown = _json(catalog_config, *args)
    written = _cli(catalog_config, *args, "--export", str(path))

    assert table.exit_code == shown.exit_code == written.exit_code == 0, table.stderr
    assert _header(table.stdout) == ("due_at", "title")
    assert bf.table_rows(table.stdout) == [["2030-01-31T09:30:00+00:00", "Example task 1"]]
    (task,) = json.loads(shown.stdout)
    assert list(task) == ["due_at", "title"]
    assert path.read_text(encoding="utf-8").splitlines()[0] == "due_at,title"
    for sql, _ in tasks_bigquery.jobs:
        assert sql.startswith("SELECT t.DATA_ASSEGNAZIONE AS due_at, t.NOME_TASK AS title\n")
        assert th.USERS not in sql
        assert th.GROUPS not in sql


@pytest.mark.criterio("12-C06")
def test_get_shows_the_chosen_fields_in_order(tasks_bigquery, catalog_config):
    _program(tasks_bigquery, "title", "assignee_email")
    args = ["tasks", "get", "1", "--names", "--fields", "Title, assignee_email"]

    table = _cli(catalog_config, *args)
    shown = _json(catalog_config, *args)

    assert table.exit_code == shown.exit_code == 0, table.stderr
    assert bf.table_rows(table.stdout) == [
        ["title", "Example task 1"],
        ["assignee_email", "person1@example.com"],
    ]
    assert list(json.loads(shown.stdout)) == ["title", "assignee_email"]


@pytest.mark.criterio("12-C08")
@pytest.mark.parametrize(
    ("args", "message"),
    [
        (["--fields", "x"], "field 'x': it does not exist; available fields: task_id, post_id,"),
        (["--fields", "NOME_TASK"], "field 'NOME_TASK': it does not exist"),
        (["--fields", "task_id,title"], "field 'title': it is hidden by hidden_columns"),
        (["--fields", "assignee_email"], "field 'assignee_email': it needs --names"),
        (["--fields", "assignee_last_name", "--names"], "it is hidden by hidden_columns"),
        (["--fields", ""], "no field given: use --fields"),
        (["--fields", " , "], "no field given: use --fields"),
    ],
)
@pytest.mark.parametrize("extra", [[], ["-o", "json"]], ids=["table", "json"])
def test_refused_fields_exit_2_without_requests(  # noqa: PLR0913, PLR0917
    tasks_bigquery, catalog_config, command, args, message, extra
):
    hidden = ["--hidden-columns", "title,assignee_last_name"]

    result = _cli(catalog_config, *hidden, *command, *args, *extra)

    assert result.exit_code == EXIT_USAGE
    assert message in result.stderr
    assert result.stdout == ""
    if "available" in result.stderr:
        assert "title" not in result.stderr
        assert "assignee_last_name" not in result.stderr
    assert tasks_bigquery.built == 0


@pytest.mark.criterio("12-C08")
def test_refused_fields_leave_the_exported_file_as_it_was(tasks_bigquery, catalog_config, tmp_path):
    path = tmp_path / "tasks.csv"
    path.write_bytes(b"previous content")

    result = _cli(catalog_config, "tasks", "list", "--fields", "x", "--export", str(path))

    assert result.exit_code == EXIT_USAGE
    assert path.read_bytes() == b"previous content"
    assert tasks_bigquery.built == 0


@pytest.mark.criterio("12-C09")
@pytest.mark.parametrize(
    ("hidden", "names", "expected"),
    [
        ("", False, short_fields),
        ("", True, (*short_fields, *th.NAME_FIELDS)),
        ("NOME_TASK", False, tuple(f for f in short_fields if f != "title")),
        (
            ",".join(short_fields),
            False,
            ("completed_at", "modified_at", "deleted", "type_id", "community_name"),
        ),
    ],
)
def test_the_table_of_list_reads_and_shows_the_short_fields(
    tasks_bigquery, catalog_config, hidden, names, expected
):
    _program(tasks_bigquery, *expected)
    args = ["--names"] if names else []

    result = _cli(catalog_config, "--hidden-columns", hidden, "tasks", "list", *args)

    assert result.exit_code == 0, result.stderr
    assert _header(result.stdout) == expected
    read = ["state_done" if f == "state" else f for f in expected]
    assert sorted(_selected(tasks_bigquery)) == sorted(read)


@pytest.mark.criterio("12-C09")
def test_json_export_and_get_keep_every_field(two, catalog_config, tmp_path):
    path = tmp_path / "tasks.json"

    shown = _json(catalog_config, "tasks", "list")
    written = _cli(catalog_config, "tasks", "list", "--export", str(path))
    two.query_result = th.result([th.task_row(1)])
    single = _cli(catalog_config, "tasks", "get", "1")

    assert shown.exit_code == written.exit_code == single.exit_code == 0
    assert tuple(json.loads(shown.stdout)[0]) == th.TASK_FIELDS
    assert tuple(json.loads(path.read_text(encoding="utf-8"))[0]) == th.TASK_FIELDS
    assert tuple(row[0] for row in bf.table_rows(single.stdout)) == th.TASK_FIELDS


@pytest.mark.criterio("12-C09")
def test_a_missing_column_that_the_table_does_not_show(reading_bigquery, catalog_config):
    th.add_views(reading_bigquery, th.without(th.FACT, "ULTIMA_MODIFICA"))
    _program(reading_bigquery, *short_fields)

    table = _cli(catalog_config, "tasks", "list")
    shown = _json(catalog_config, "tasks", "list")

    assert table.exit_code == 0, table.stderr
    assert shown.exit_code == EXIT_INVALID_VIEWS
    assert "ULTIMA_MODIFICA" in shown.stderr


@pytest.mark.criterio("12-C09")
def test_the_help_of_list_names_the_fields_of_the_table():
    text = " ".join(runner.invoke(app, ["tasks", "list", "--help"]).stdout.split())

    for name in short_fields:
        assert name in text
    assert "--fields" in text
