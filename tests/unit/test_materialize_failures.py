# SPDX-License-Identifier: Apache-2.0
"""Errori, esiti incerti e cambiamenti dopo il piano nella materializzazione (spec 08)."""

from __future__ import annotations

import concurrent.futures
import json
from datetime import UTC, datetime

import pytest
import requests
from bigquery_fakes import CUSTOM_DATASET, CUSTOM_LOCATION, PROJECT, FakeObject, JobPlan
from google.api_core import exceptions as api_exceptions
from google.auth.credentials import AnonymousCredentials
from google.auth.transport.requests import AuthorizedSession
from google.cloud import bigquery
from tables_helpers import (
    HISTORY,
    REPLACE,
    ROWS,
    SOURCE,
    SOURCE_SQL,
    managed_table,
    program_source,
    publish_source,
)

from pynteracta_dtm import _tables, auth, materialize
from pynteracta_dtm.exceptions import (
    AuthenticationError,
    BigQueryError,
    MaterializeStoppedError,
    UncertainMaterializeError,
)

NAMES = ("example_a", "example_b", "example_c")


def api(kind, message="Example reason", reason="invalid"):
    return kind(message, errors=[{"reason": reason, "message": message}])


@pytest.fixture
def repo(content_repo, tables_bigquery, clock):
    content_repo.write(SOURCE, SOURCE_SQL)
    publish_source(tables_bigquery)
    program_source(tables_bigquery)
    for name in NAMES:
        content_repo.write_table(name, REPLACE)
    return content_repo


@pytest.fixture
def stop(tables_bigquery, repo):
    """Materializza e restituisce l'eccezione con cui ci si ferma; ``before`` gira dopo il piano."""

    def _stop(before=None, kind=MaterializeStoppedError):
        plan = materialize.plan_tables(repo.profile())
        if before is not None:
            before()
        with pytest.raises(kind) as raised:
            materialize.materialize_tables(repo.profile(), plan)
        assert tables_bigquery.methods()[-1] == "close"
        assert tables_bigquery.forbidden == []
        return raised.value

    return _stop


def outcomes(report):
    return [(table.name, table.outcome) for table in report.tables]


def sent(client, method):
    return [call for call in client.calls if call.method == method]


# --- Fallita con certezza --------------------------------------------------------------------


@pytest.mark.criterio("08-C14")
@pytest.mark.parametrize("kind", [api_exceptions.BadRequest, api_exceptions.Forbidden])
def test_refused_creation_stops_the_run(tables_bigquery, repo, stop, kind):
    reason = "accessDenied" if kind is api_exceptions.Forbidden else "invalid"
    tables_bigquery.write_errors["example_b"] = (api(kind, reason=reason), False)

    report = stop().report

    assert report.stopped == "failed"
    assert outcomes(report) == [
        ("example_a", "created"),
        ("example_b", "failed"),
        ("example_c", "not_attempted"),
    ]
    assert len(sent(tables_bigquery, "create_table")) == len(NAMES) - 1
    assert len(sent(tables_bigquery, "query")) == 1
    if kind is api_exceptions.Forbidden:
        assert "create and update tables" in report.tables[1].reason
    else:
        assert report.tables[1].reason == "Example reason"


@pytest.mark.criterio("08-C14")
def test_a_failed_job_stops_the_run_and_a_new_run_does_not_duplicate(tables_bigquery, repo, stop):
    tables_bigquery.job_plans["example_b"] = JobPlan(failure=api(api_exceptions.BadRequest))

    report = stop().report

    assert outcomes(report) == [
        ("example_a", "created"),
        ("example_b", "failed"),
        ("example_c", "not_attempted"),
    ]
    assert "the copy job failed: Example reason" in report.tables[1].reason
    assert report.tables[1].job_id is not None
    assert len(sent(tables_bigquery, "query")) == len(NAMES) - 1

    del tables_bigquery.job_plans["example_b"]
    materialize.materialize_tables(repo.profile(), materialize.plan_tables(repo.profile()))
    assert tables_bigquery.datasets[CUSTOM_DATASET]["example_a"].rows == ROWS


@pytest.mark.criterio("08-C11")
def test_a_job_stopped_by_the_limit_is_a_cost_failure(tables_bigquery, repo, stop):
    tables_bigquery.dry_runs[SOURCE].bytes_billed = 10**15

    report = stop().report

    assert report.stopped == "cost"
    assert report.tables[0].outcome == "failed"
    assert "limit of bytes billed" in report.tables[0].reason


@pytest.mark.criterio("08-C11")
def test_a_submission_refused_for_the_limit_is_a_cost_failure(tables_bigquery, repo, stop):
    error = api(api_exceptions.BadRequest, reason="bytesBilledLimitExceeded")
    tables_bigquery.job_plans["example_a"] = JobPlan(submit_error=error)

    report = stop().report

    assert (report.stopped, report.tables[0].outcome) == ("cost", "failed")


@pytest.mark.criterio("08-C14")
@pytest.mark.parametrize(
    ("error", "stopped", "outcome"),
    [
        (AuthenticationError("expired"), "session", "not_attempted"),
        (BigQueryError("refresh refused"), "failed", "failed"),
    ],
    ids=["session", "token"],
)
def test_errors_before_the_writes_of_a_table(tables_bigquery, stop, error, stopped, outcome):
    tables_bigquery.write_errors["example_b"] = (error, False)

    report = stop().report

    assert report.stopped == stopped
    assert report.tables[1].outcome == outcome
    assert report.tables[2].outcome == "not_attempted"


@pytest.mark.criterio("08-C14")
@pytest.mark.parametrize(
    ("error", "stopped"),
    [
        (AuthenticationError("expired"), "session"),
        (BigQueryError("down"), "failed"),
    ],
    ids=["session", "network"],
)
def test_a_source_that_cannot_be_read_again(monkeypatch, tables_bigquery, repo, error, stopped):
    plan = materialize.plan_tables(repo.profile())

    def broken(*_, **__):
        raise error

    monkeypatch.setattr(_tables, "read_table", broken)
    with pytest.raises(MaterializeStoppedError) as raised:
        materialize.materialize_tables(repo.profile(), plan)

    report = raised.value.report
    assert (report.stopped, report.tables[0].outcome) == (stopped, "not_attempted")
    assert tables_bigquery.writes == []


# --- Esito incerto ---------------------------------------------------------------------------


UNCERTAIN = {
    "network": requests.ConnectionError("down"),
    "server-500": api_exceptions.from_http_status(500, "boom"),
    "server-503": api_exceptions.from_http_status(503, "busy"),
    "request-timeout": api_exceptions.from_http_status(408, "slow"),
    "unreadable": ValueError("not JSON"),
    "wait-timeout": concurrent.futures.TimeoutError(),
    "interrupted": KeyboardInterrupt(),
}


@pytest.mark.criterio("08-C15")
@pytest.mark.parametrize("where", ["submit", "wait"])
@pytest.mark.parametrize("error", UNCERTAIN.values(), ids=UNCERTAIN.keys())
def test_uncertain_job_is_read_once_and_never_sent_again(tables_bigquery, stop, where, error):
    plan = {"submit_error": error} if where == "submit" else {"wait_error": error}
    tables_bigquery.job_plans["example_a"] = JobPlan(**plan, applied=True)

    raised = stop(kind=UncertainMaterializeError)

    report = raised.report
    assert report.stopped == "uncertain"
    assert outcomes(report) == [
        ("example_a", "uncertain"),
        ("example_b", "not_attempted"),
        ("example_c", "not_attempted"),
    ]
    assert report.tables[0].found == "succeeded"
    (job,) = sent(tables_bigquery, "query")
    (read,) = sent(tables_bigquery, "get_job")
    assert read.target == job.job_id == report.tables[0].job_id
    assert read.retry is not None


@pytest.mark.criterio("08-C15")
@pytest.mark.parametrize("where", ["submit", "wait"])
def test_the_job_is_read_in_the_location_of_the_dataset(tables_bigquery, stop, where):
    """Fuori dalla località predefinita il job si ritrova solo con la località del dataset."""
    error = requests.ConnectionError("down")
    plan = {"submit_error": error} if where == "submit" else {"wait_error": error}
    tables_bigquery.job_plans["example_a"] = JobPlan(**plan, applied=True)

    report = stop(kind=UncertainMaterializeError).report

    (read,) = sent(tables_bigquery, "get_job")
    assert read.location == CUSTOM_LOCATION
    assert (report.tables[0].outcome, report.tables[0].found) == ("uncertain", "succeeded")


@pytest.mark.criterio("08-C15")
@pytest.mark.parametrize(
    ("plan", "found"),
    [
        (JobPlan(wait_error=requests.ConnectionError("down"), state="RUNNING"), "running"),
        (
            JobPlan(
                wait_error=requests.ConnectionError("down"),
                failure=api(api_exceptions.BadRequest),
                state="DONE",
            ),
            "failed",
        ),
        (JobPlan(submit_error=requests.ConnectionError("down")), "unknown"),
        (
            JobPlan(
                wait_error=requests.ConnectionError("down"),
                read_error=requests.ConnectionError("still down"),
            ),
            "unknown",
        ),
    ],
    ids=["running", "failed", "not-found", "read-error"],
)
def test_what_the_reading_of_the_job_finds(tables_bigquery, stop, plan, found):
    tables_bigquery.job_plans["example_a"] = plan

    report = stop(kind=UncertainMaterializeError).report

    assert (report.tables[0].outcome, report.tables[0].found) == ("uncertain", found)
    assert len(sent(tables_bigquery, "query")) == 1
    assert len(sent(tables_bigquery, "get_job")) == 1


@pytest.mark.criterio("08-C15")
@pytest.mark.parametrize("applied", [True, False])
@pytest.mark.parametrize("managed", [False, True], ids=["create", "update"])
def test_uncertain_metadata_write_is_unknown(tables_bigquery, repo, stop, applied, managed):
    if managed:
        managed_table(tables_bigquery, "example_a", REPLACE + 'description = "Old"\n')
    tables_bigquery.write_errors["example_a"] = (requests.ConnectionError("down"), applied)

    report = stop(kind=UncertainMaterializeError).report

    table = report.tables[0]
    assert (table.outcome, table.found, table.job_id) == ("uncertain", "unknown", None)
    assert "it is not known whether the table was written" in table.reason
    assert sent(tables_bigquery, "query") == []
    assert sent(tables_bigquery, "get_job") == []
    assert len(tables_bigquery.writes) == 1


@pytest.mark.criterio("08-C15")
def test_interruption_between_tables(monkeypatch, tables_bigquery, repo):
    plan = materialize.plan_tables(repo.profile())
    original = _tables.read_table
    seen = []

    def interrupted(*args, **kwargs):
        seen.append(1)
        if len(seen) > 1:
            raise KeyboardInterrupt
        return original(*args, **kwargs)

    monkeypatch.setattr(_tables, "read_table", interrupted)
    with pytest.raises(MaterializeStoppedError) as raised:
        materialize.materialize_tables(repo.profile(), plan)

    report = raised.value.report
    assert not isinstance(raised.value, UncertainMaterializeError)
    assert report.stopped == "interrupted"
    assert outcomes(report) == [
        ("example_a", "created"),
        ("example_b", "not_attempted"),
        ("example_c", "not_attempted"),
    ]


# --- Cambiata dopo il piano ------------------------------------------------------------------


@pytest.mark.criterio("08-C16")
@pytest.mark.parametrize("kind", ["TABLE", "VIEW"])
def test_an_object_that_appeared_after_the_plan_is_not_replaced(tables_bigquery, stop, kind):
    new = FakeObject(kind, view_query="SELECT 1" if kind == "VIEW" else None)

    report = stop(lambda: tables_bigquery.add(CUSTOM_DATASET, "example_a", new)).report

    assert (report.stopped, report.tables[0].outcome) == ("refused", "refused")
    assert "appeared after the plan" in report.tables[0].reason
    assert tables_bigquery.datasets[CUSTOM_DATASET]["example_a"] is new
    assert sent(tables_bigquery, "query") == []


@pytest.mark.criterio("08-C16")
@pytest.mark.parametrize("described", [False, True], ids=["same-metadata", "new-metadata"])
@pytest.mark.parametrize("change", ["marker", "mode", "deleted"])
def test_a_table_changed_after_the_plan_is_not_written(
    tables_bigquery, repo, stop, described, change
):
    managed = managed_table(tables_bigquery, "example_a", REPLACE)
    if described:
        repo.write_table("example_a", REPLACE + 'description = "New"\n')

    def edit():
        if change == "deleted":
            tables_bigquery.datasets[CUSTOM_DATASET].pop("example_a")
        else:
            value = "" if change == "marker" else "t1-history-00000000-0"
            tables_bigquery.edit("example_a", labels={"pynteracta-dtm": value})

    report = stop(edit).report

    assert (report.stopped, report.tables[0].outcome) == ("refused", "refused")
    assert sent(tables_bigquery, "query") == []
    assert sent(tables_bigquery, "create_table") == []
    assert managed.rows == []


@pytest.mark.criterio("08-C16")
def test_a_source_view_changed_after_the_plan_stops(tables_bigquery, stop):
    def edit():
        publish_source(tables_bigquery, sql="SELECT 2 AS example_id")

    report = stop(edit).report

    assert (report.stopped, report.tables[0].outcome) == ("refused", "refused")
    assert f"the source view '{SOURCE}' changed after the plan" in report.tables[0].reason
    assert tables_bigquery.writes == []


@pytest.mark.criterio("08-C16")
def test_a_source_view_deleted_after_the_plan_stops(tables_bigquery, stop):
    def edit():
        tables_bigquery.datasets[CUSTOM_DATASET].pop(SOURCE)

    report = stop(edit).report

    assert (report.stopped, report.tables[0].outcome) == ("refused", "refused")
    assert f"the source view '{SOURCE}' was deleted after the plan" in report.tables[0].reason
    assert tables_bigquery.writes == []


@pytest.mark.criterio("08-C16")
def test_the_day_written_is_the_day_of_the_plan(tables_bigquery, content_repo, clock):
    content_repo.write(SOURCE, SOURCE_SQL)
    publish_source(tables_bigquery)
    program_source(tables_bigquery)
    content_repo.write_table("example_h", HISTORY)
    clock.now = datetime(2026, 12, 18, 23, 59, tzinfo=UTC)
    plan = materialize.plan_tables(content_repo.profile())
    clock.now = datetime(2026, 12, 19, 0, 1, tzinfo=UTC)

    materialize.materialize_tables(content_repo.profile(), plan)

    (job,) = sent(tables_bigquery, "query")
    assert job.config.destination.table_id == "example_h$20261218"


# --- Client vero: un solo invio --------------------------------------------------------------


class CopyTransport(requests.adapters.BaseAdapter):
    """Un trasporto HTTP che risponde come BigQuery a una sola copia, secondo ``job``.

    ``job`` è ``"no-answer"`` (l'invio del job non riceve risposta) o ``"backend-error"`` (il job
    finisce con un errore che la libreria, da sola, ritenterebbe rilanciando la query).
    """

    def __init__(self, job, source):
        super().__init__()
        self.job = job
        self.source = source
        self.sent = []

    def close(self):
        pass

    def send(self, request, **_):
        path = request.path_url.split("?")[0]
        self.sent.append((request.method, path))
        if request.method == "POST" and path.endswith("/jobs"):
            if self.job == "no-answer":
                raise requests.ConnectionError("down")
            return self._answer(self._job(request))
        if "/jobs/" in path or "/queries/" in path:
            return self._answer(self._job(request) | {"jobComplete": True})
        if request.method == "POST":
            return self._answer(json.loads(request.body))
        return self._answer(self.source)

    def _job(self, request):
        job_id = self.job_id(request)
        reference = {"projectId": PROJECT, "jobId": job_id, "location": "EU"}
        error = {"reason": "backendError", "message": "Example backend error"}
        status = {"state": "DONE", "errorResult": error, "errors": [error]}
        return {"jobReference": reference, "status": status, "configuration": {"query": {}}}

    def job_id(self, request):
        if request.method == "POST":
            return json.loads(request.body)["jobReference"]["jobId"]
        return request.path_url.split("?")[0].rsplit("/", 1)[-1]

    @staticmethod
    def _answer(body):
        response = requests.Response()
        response.status_code = 200
        response._content = json.dumps(body).encode()
        response.headers["Content-Type"] = "application/json"
        return response

    def inserts(self):
        return [path for method, path in self.sent if method == "POST" and path.endswith("/jobs")]


@pytest.mark.criterio("08-C15")
@pytest.mark.parametrize(
    ("job", "kind", "outcome"),
    [
        ("no-answer", UncertainMaterializeError, "uncertain"),
        ("backend-error", MaterializeStoppedError, "failed"),
    ],
)
def test_real_client_sends_the_copy_once(  # noqa: PLR0913, PLR0917
    monkeypatch, tables_bigquery, content_repo, job, kind, outcome
):
    content_repo.write(SOURCE, SOURCE_SQL)
    publish_source(tables_bigquery)
    program_source(tables_bigquery)
    content_repo.write_table("example_a", REPLACE)
    profile = content_repo.profile()
    plan = materialize.plan_tables(profile)
    published = tables_bigquery.datasets[CUSTOM_DATASET][SOURCE]
    source = published.resource(PROJECT, CUSTOM_DATASET, SOURCE)
    transport = CopyTransport(job, source)
    session = AuthorizedSession(AnonymousCredentials())
    session.mount("https://", transport)
    client = bigquery.Client(PROJECT, AnonymousCredentials(), _http=session, location="EU")
    monkeypatch.setattr(auth, "bigquery_client", lambda _: client)

    with pytest.raises(kind) as raised:
        materialize.materialize_tables(profile, plan)

    assert raised.value.report.tables[0].outcome == outcome
    assert len(transport.inserts()) == 1
