# SPDX-License-Identifier: Apache-2.0
"""Valori dei task, SQL e segreti fuori dai log delle letture tipizzate (10-C14).

Ogni scenario gira dalla CLI con i log al livello ``debug``. Le righe hanno titoli, nomi ed email
riconoscibili, i filtri id riconoscibili, la sessione un token riconoscibile. Nessuno compare nei
log, e nemmeno il testo SQL; i log riportano id del job, byte, numero di righe e nomi dei filtri.
"""

from __future__ import annotations

import logging

import google_fakes as gf
import pytest
import tasks_helpers as th
from google.api_core import exceptions as api_exceptions
from structlog.testing import capture_logs
from typer.testing import CliRunner

from pynteracta_dtm import _session_store, tasks
from pynteracta_dtm.cli import app
from pynteracta_dtm.exceptions import TaskFilterError

TITLE = "TITLE-SECRET-0001"
FIRST = "FIRST-SECRET-0001"
LAST = "LAST-SECRET-0001"
COMMUNITY = "COMMUNITY-SECRET-0001"
EMAIL = "secret.person@example.com"
FILTER_ID = "987654321"
NEVER = (
    TITLE,
    FIRST,
    LAST,
    COMMUNITY,
    EMAIL,
    FILTER_ID,
    gf.ACCESS_TOKEN,
    gf.REFRESH_TOKEN,
    gf.EMAIL,
    # Frammenti del SQL dei task: il testo della query non va nei log.
    "ORDER BY",
    "UNNEST(",
    th.FACT,
)

runner = CliRunner()


def _row(task_id: int = 1, **values):
    return th.task_row(
        task_id,
        title=TITLE,
        community_name=COMMUNITY,
        assignee_first_name=FIRST,
        assignee_last_name=LAST,
        assignee_email=EMAIL,
        **values,
    )


@pytest.fixture
def secret_rows(tasks_bigquery):
    tasks_bigquery.query_result = th.result([_row(1), _row(2)], (*th.BASE_FIELDS, *th.NAME_FIELDS))
    return tasks_bigquery


def _run(config, caplog, *args):
    caplog.set_level(logging.DEBUG)
    with capture_logs() as events:
        result = runner.invoke(app, ["--config-file", str(config), "--log-level", "debug", *args])
    lines = [line for line in result.stderr.splitlines() if line.startswith("timestamp=")]
    return result, events, "\n".join([repr(events), caplog.text, *lines])


def _assert_logs_clean(logs):
    for value in NEVER:
        assert value not in logs, value


FILTERS = ["--community", FILTER_ID, "--post", FILTER_ID, "--due-from", "2030-01-01"]


@pytest.mark.criterio("10-C14")
def test_listing_logs_job_bytes_rows_and_filter_names(secret_rows, catalog_config, caplog):
    result, _, logs = _run(
        catalog_config, caplog, "--output", "json", "tasks", "list", "--names", *FILTERS
    )

    assert result.exit_code == 0, result.stderr
    assert TITLE in result.stdout
    assert EMAIL in result.stdout
    _assert_logs_clean(logs)
    (line,) = [line for line in logs.splitlines() if "event='tasks.listed'" in line]
    for part in (
        "job_id='example-job-1'",
        "bytes_processed=",
        "bytes_billed=",
        "rows=2",
        "total_rows=2",
        "filters=['community_ids', 'post_ids', 'due_from']",
        "names=True",
    ):
        assert part in line


@pytest.mark.criterio("10-C14")
def test_the_listed_event_has_only_the_expected_fields(secret_rows, catalog_profile):
    with capture_logs() as events:
        tasks.list_tasks(catalog_profile(), tasks.TaskFilter(post_ids=(1,)))

    (listed,) = [e for e in events if e["event"] == "tasks.listed"]
    assert set(listed) == {
        "event",
        "log_level",
        "job_id",
        "bytes_processed",
        "bytes_billed",
        "rows",
        "total_rows",
        "filters",
        "names",
    }
    assert listed["filters"] == ["post_ids"]


@pytest.mark.criterio("10-C14")
def test_get_keeps_values_out_of_logs(tasks_bigquery, catalog_config, caplog):
    tasks_bigquery.query_result = th.result([_row(5)], (*th.BASE_FIELDS, *th.NAME_FIELDS))

    result, _, logs = _run(catalog_config, caplog, "tasks", "get", "5", "--names")

    assert result.exit_code == 0, result.stderr
    _assert_logs_clean(logs)
    assert "event='tasks.read'" in logs


@pytest.mark.criterio("10-C14")
@pytest.mark.parametrize("fmt", ["csv", "json", "yaml", "parquet"])
def test_export_keeps_values_and_path_out_of_logs(
    secret_rows, catalog_config, caplog, tmp_path, fmt
):
    path = tmp_path / f"{TITLE}.{fmt}"

    result, _, logs = _run(
        catalog_config, caplog, "tasks", "list", "--names", *FILTERS, "--export", str(path)
    )

    assert result.exit_code == 0, result.stderr
    _assert_logs_clean(logs)
    assert "event='tasks.exported'" in logs


@pytest.mark.criterio("10-C14")
def test_wrong_schema_keeps_values_out(reading_bigquery, catalog_config, caplog):
    th.add_views(reading_bigquery, th.without(th.FACT, "NOME_TASK"))

    result, _, logs = _run(catalog_config, caplog, "tasks", "list", *FILTERS)

    assert result.exit_code == 7  # noqa: PLR2004
    _assert_logs_clean(logs)
    assert FILTER_ID not in result.stderr


@pytest.mark.criterio("10-C14")
@pytest.mark.parametrize(
    "broken",
    [{"due_at": TITLE}, {"task_id": None}, {"deleted": TITLE}, {"title": 12345}],
    ids=["date", "id", "deleted", "title"],
)
def test_invalid_row_keeps_values_out_of_logs_and_message(
    tasks_bigquery, catalog_config, caplog, broken
):
    tasks_bigquery.query_result = th.result([{**_row(1), **broken}])

    # Con il formato json, che legge tutti i campi: la tabella non mostra "deleted".
    result, _, logs = _run(catalog_config, caplog, "tasks", "list", *FILTERS, "-o", "json")

    assert result.exit_code == 7  # noqa: PLR2004
    _assert_logs_clean(logs)
    for value in (TITLE, COMMUNITY, "12345"):
        assert value not in result.stderr


@pytest.mark.criterio("10-C14")
def test_bigquery_error_keeps_values_out(secret_rows, catalog_config, caplog):
    secret_rows.query_result.result_error = api_exceptions.ServiceUnavailable("down")

    result, _, logs = _run(catalog_config, caplog, "tasks", "list", *FILTERS)

    assert result.exit_code == 5  # noqa: PLR2004
    _assert_logs_clean(logs)


@pytest.mark.criterio("10-C14")
def test_invalid_filter_keeps_the_value_out(tasks_bigquery, catalog_config, caplog):
    result, _, logs = _run(catalog_config, caplog, "tasks", "list", "--community", TITLE)

    assert result.exit_code == 2  # noqa: PLR2004
    _assert_logs_clean(logs)


@pytest.mark.criterio("10-C14")
def test_library_errors_carry_no_values():
    with pytest.raises(TaskFilterError) as raised:
        tasks.TaskFilter(community_ids=(TITLE,))  # type: ignore[arg-type]

    assert TITLE not in str(raised.value)
    assert raised.value.__cause__ is None


@pytest.mark.criterio("10-C14")
@pytest.mark.parametrize("args", [["tasks", "list"], ["tasks", "get", "1"]], ids=" ".join)
@pytest.mark.usefixtures("memory_keychain", "google")
def test_failing_commands_keep_tokens_out(catalog_config, catalog_profile, caplog, args):
    """Il rinnovo riesce (token riconoscibile), poi la guardia di rete ferma BigQuery."""
    _session_store.open_store(catalog_profile()).save(
        _session_store.StoredSession(refresh_token=gf.REFRESH_TOKEN, email=gf.EMAIL, login_at="t"),
        gf.CLIENT_ID,
        gf.CLIENT_SECRET,
    )

    result, _, logs = _run(catalog_config, caplog, *args)

    assert result.exit_code != 0
    _assert_logs_clean(logs)
    for value in (gf.ACCESS_TOKEN, gf.REFRESH_TOKEN, gf.CLIENT_SECRET):
        assert value not in result.stderr
