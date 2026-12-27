# SPDX-License-Identifier: Apache-2.0
"""Pubblicazioni che si fermano: rifiuti, errori certi ed esiti incerti (spec 07).

In fondo, gli stessi errori per la scrittura di una vista da aggiornare (spec 13).
"""

from __future__ import annotations

import json

import pytest
import requests
from bigquery_fakes import CUSTOM_DATASET, PROJECT, FakeObject, FakeQuery, column
from google.api_core import exceptions as api_exceptions
from google.auth.credentials import AnonymousCredentials
from google.auth.transport.requests import AuthorizedSession
from google.cloud import bigquery

from pynteracta_dtm import _views, auth, deploy
from pynteracta_dtm.cli import views as cli_views
from pynteracta_dtm.cli._common import EXIT_BIGQUERY, EXIT_REFUSED, EXIT_UNCERTAIN
from pynteracta_dtm.exceptions import (
    AuthenticationError,
    BigQueryError,
    DeployStoppedError,
    UncertainWriteError,
)

SQL = "SELECT 1 AS example_n"
OLD = "SELECT 2 AS example_n"
OTHER = "SELECT 3 AS example_n"
NAMES = ("example_a", "example_b", "example_c")


def mark(sql):
    return {_views.MARKER_LABEL: _views.fingerprint(sql, None)}


def api(kind, message="Example reason"):
    return kind(message, errors=[{"reason": "invalid", "message": message}])


def outcomes(report):
    return [(view.name, view.outcome) for view in report.views]


@pytest.fixture
def repo(deploy_bigquery, content_repo):
    """Tre viste gestite con il file cambiato."""
    for name in NAMES:
        deploy_bigquery.add(CUSTOM_DATASET, name, FakeObject(view_query=OLD, labels=mark(OLD)))
        content_repo.write(name, SQL)
    return content_repo


@pytest.fixture
def stop(deploy_bigquery, repo):
    """Pubblica e restituisce l'eccezione con cui ci si ferma; ``before`` gira dopo il piano."""

    def _stop(before=None, kind=DeployStoppedError):
        plan = deploy.plan_views(repo.profile())
        if before is not None:
            before()
        with pytest.raises(kind) as raised:
            deploy.deploy_views(repo.profile(), plan)
        assert deploy_bigquery.methods()[-1] == "close"
        assert deploy_bigquery.forbidden == []
        return raised.value

    return _stop


def sql_of(client, name):
    return client.datasets[CUSTOM_DATASET][name].view_query


# --- Fallita con certezza --------------------------------------------------------------------


@pytest.mark.criterio("07-C11")
@pytest.mark.parametrize("kind", [api_exceptions.BadRequest, api_exceptions.Forbidden])
def test_refused_write_stops_the_run(deploy_bigquery, repo, stop, kind):
    deploy_bigquery.write_errors["example_b"] = (api(kind), False)

    error = stop()

    assert not isinstance(error, UncertainWriteError)
    assert error.report.stopped == "failed"
    assert outcomes(error.report) == [
        ("example_a", "replaced"),
        ("example_b", "failed"),
        ("example_c", "not_attempted"),
    ]
    assert error.report.views[1].reason == "Example reason"
    assert [w.name for w in deploy_bigquery.writes] == ["example_a", "example_b"]
    assert [sql_of(deploy_bigquery, name) for name in NAMES] == [SQL, OLD, OLD]

    deploy_bigquery.write_errors.clear()
    again = deploy.deploy_views(repo.profile(), deploy.plan_views(repo.profile()))

    assert [view.outcome for view in again.views] == ["unchanged", "replaced", "replaced"]


@pytest.mark.criterio("07-C22")
def test_denied_write_says_which_permission_is_missing(deploy_bigquery, stop):
    deploy_bigquery.write_errors["example_a"] = (api_exceptions.Forbidden("no"), False)

    error = stop()

    assert "create and update views in the custom dataset" in error.report.views[0].reason


@pytest.mark.criterio("07-C22")
@pytest.mark.parametrize(
    ("error", "stopped", "outcome"),
    [
        (AuthenticationError("expired"), "session", "not_attempted"),
        (BigQueryError("no token"), "failed", "failed"),
    ],
    ids=["session", "refresh"],
)
def test_error_before_the_second_write_is_sent(deploy_bigquery, stop, error, stopped, outcome):
    deploy_bigquery.write_errors["example_b"] = (error, False)

    report = stop().report

    assert report.stopped == stopped
    assert [view.outcome for view in report.views] == ["replaced", outcome, "not_attempted"]
    assert report.views[1].reason == str(error)


# --- Incerta ---------------------------------------------------------------------------------

UNCERTAIN = {
    "network": requests.ConnectionError("down"),
    "timeout": requests.Timeout("slow"),
    "server": api(api_exceptions.InternalServerError),
    "unavailable": api(api_exceptions.ServiceUnavailable),
    "request-timeout": api_exceptions.from_http_status(408, "slow"),
    "unreadable": ValueError("no JSON"),
    "interrupted": KeyboardInterrupt(),
}


@pytest.mark.criterio("07-C12")
@pytest.mark.parametrize("error", UNCERTAIN.values(), ids=UNCERTAIN)
@pytest.mark.parametrize("applied", [True, False], ids=["written", "not-written"])
def test_uncertain_write_is_read_once_and_never_sent_again(deploy_bigquery, stop, error, applied):
    deploy_bigquery.write_errors["example_b"] = (error, applied)

    raised = stop(kind=UncertainWriteError)

    report = raised.report
    assert report.stopped == "uncertain"
    assert [view.outcome for view in report.views] == ["replaced", "uncertain", "not_attempted"]
    assert report.views[1].found == ("published" if applied else "unknown")
    assert type(error).__name__ in report.views[1].reason
    assert [w.name for w in deploy_bigquery.writes] == ["example_a", "example_b"]
    after = deploy_bigquery.calls[[c.method for c in deploy_bigquery.calls].index("update_table") :]
    read = [call for call in after if call.method == "get_table"]
    assert [call.target for call in read] == [f"{CUSTOM_DATASET}.example_b"]
    assert read[0].retry is not None


@pytest.mark.criterio("07-C12")
@pytest.mark.parametrize(
    "error", [api_exceptions.Forbidden("no"), KeyboardInterrupt(), AuthenticationError("x")]
)
def test_outcome_stays_unknown_if_the_view_cannot_be_read(deploy_bigquery, stop, error):
    deploy_bigquery.write_errors["example_a"] = (requests.Timeout("slow"), True)

    def before():
        deploy_bigquery.errors[f"{CUSTOM_DATASET}.example_a"] = error

    report = stop(before, UncertainWriteError).report

    assert (report.views[0].outcome, report.views[0].found) == ("uncertain", "unknown")


@pytest.mark.criterio("07-C12")
@pytest.mark.parametrize("applied", [True, False])
def test_uncertain_creation_and_marking(deploy_bigquery, content_repo, applied):
    error = (requests.Timeout("slow"), applied)
    content_repo.write("example_new", SQL)
    profile = content_repo.profile()
    for _ in ("create", "mark"):
        deploy_bigquery.write_errors["example_new"] = error
        with pytest.raises(UncertainWriteError) as raised:
            deploy.deploy_views(profile, deploy.plan_views(profile))
        assert raised.value.report.views[0].found == ("published" if applied else "unknown")
        # Poi la stessa vista, ma senza contrassegno.
        deploy_bigquery.add(CUSTOM_DATASET, "example_new", FakeObject(view_query=SQL))


class NoAnswerToWrites(requests.adapters.BaseAdapter):
    """Un trasporto HTTP che risponde alle letture e non risponde mai alle scritture."""

    def __init__(self):
        super().__init__()
        self.sent = []

    def close(self):
        pass

    def send(self, request, **_):
        self.sent.append(request.method)
        if request.method != "GET":
            raise requests.ConnectionError("down")
        response = requests.Response()
        response.status_code = 200
        reference = {"projectId": PROJECT, "datasetId": CUSTOM_DATASET, "tableId": "example_a"}
        tables = [{"tableReference": reference, "type": "VIEW"}]
        view = {"query": OLD, "useLegacySql": False}
        body = {"tableReference": reference, "type": "VIEW", "view": view, "etag": "example"}
        body |= {"labels": mark(OLD), "tables": tables}
        response._content = json.dumps(body).encode()
        response.headers["Content-Type"] = "application/json"
        return response


@pytest.mark.criterio("07-C12")
@pytest.mark.parametrize(("name", "method"), [("example_a", "PATCH"), ("example_new", "POST")])
def test_real_client_sends_a_write_once(monkeypatch, content_repo, name, method):
    transport = NoAnswerToWrites()
    session = AuthorizedSession(AnonymousCredentials())
    session.mount("https://", transport)
    client = bigquery.Client(PROJECT, AnonymousCredentials(), _http=session)
    monkeypatch.setattr(auth, "bigquery_client", lambda _: client)
    monkeypatch.setattr(_views, "dry_run", lambda *_, **__: _views.DryRun())
    content_repo.write(name, SQL)
    profile = content_repo.profile()

    with pytest.raises(UncertainWriteError):
        deploy.deploy_views(profile, deploy.plan_views(profile))

    assert [sent for sent in transport.sent if sent != "GET"] == [method]


# --- Cambiata dopo il piano ------------------------------------------------------------------


@pytest.mark.criterio("07-C13")
def test_view_changed_after_the_plan_is_not_replaced(deploy_bigquery, stop):
    report = stop(lambda: deploy_bigquery.edit("example_a", view_query=OTHER)).report

    assert report.stopped == "refused"
    assert [v.outcome for v in report.views] == ["refused", "not_attempted", "not_attempted"]
    assert "changed after the plan" in report.views[0].reason
    assert sql_of(deploy_bigquery, "example_a") == OTHER


@pytest.mark.criterio("07-C13")
def test_view_deleted_after_the_plan_is_not_created(deploy_bigquery, stop):
    report = stop(lambda: deploy_bigquery.datasets[CUSTOM_DATASET].pop("example_a")).report

    assert (report.stopped, report.views[0].outcome) == ("refused", "refused")
    assert "example_a" not in deploy_bigquery.datasets[CUSTOM_DATASET]


@pytest.mark.criterio("07-C13")
@pytest.mark.parametrize("kind", ["VIEW", "TABLE"])
def test_object_that_appeared_after_the_plan_is_not_replaced(deploy_bigquery, content_repo, kind):
    content_repo.write("example_new", SQL)
    profile = content_repo.profile()
    plan = deploy.plan_views(profile)
    new = FakeObject(type=kind, view_query=OTHER if kind == "VIEW" else None)
    deploy_bigquery.add(CUSTOM_DATASET, "example_new", new)

    with pytest.raises(DeployStoppedError) as raised:
        deploy.deploy_views(profile, plan)

    assert raised.value.report.stopped == "refused"
    assert deploy_bigquery.datasets[CUSTOM_DATASET]["example_new"] is new
    assert new.view_query == (OTHER if kind == "VIEW" else None)


# --- Prova rinviata e interruzioni -----------------------------------------------------------


@pytest.mark.criterio("07-C11")
@pytest.mark.parametrize(
    ("error", "stopped"),
    [
        (requests.ConnectionError("down"), "bigquery"),
        (AuthenticationError("expired"), "session"),
        (KeyboardInterrupt(), "interrupted"),
    ],
    ids=["network", "session", "interrupted"],
)
def test_view_that_cannot_be_checked_again_is_not_attempted(
    deploy_bigquery, content_repo, error, stopped
):
    content_repo.write("example_a", f"SELECT 1 AS example_n FROM {CUSTOM_DATASET}.example_b")
    content_repo.write("example_b", SQL)
    deploy_bigquery.dry_runs_after["example_b"] = {"example_b": FakeQuery(dry_run_error=error)}
    profile = content_repo.profile()
    plan = deploy.plan_views(profile)

    with pytest.raises(DeployStoppedError) as raised:
        deploy.deploy_views(profile, plan)

    report = raised.value.report
    assert report.stopped == stopped
    assert outcomes(report) == [("example_b", "created"), ("example_a", "not_attempted")]
    assert [w.name for w in deploy_bigquery.writes] == ["example_b"]


# --- Vista da aggiornare ---------------------------------------------------------------------

RATE_LIMIT = "Exceeded rate limits: too many table update operations for this table"


@pytest.fixture
def stale(deploy_bigquery, content_repo):
    """Tre viste gestite e uguali al file, con le colonne non aggiornate."""
    for name in NAMES:
        view = FakeObject(view_query=SQL, labels=mark(SQL), columns=[column("example_old")])
        deploy_bigquery.add(CUSTOM_DATASET, name, view)
        content_repo.write(name, SQL)
    deploy_bigquery.query_result = FakeQuery(columns=[column("example_new")])
    return content_repo


@pytest.fixture
def stop_refresh(deploy_bigquery, stale):
    """Aggiorna le tre viste e restituisce l'eccezione; ``before`` gira dopo il piano."""

    def _stop(before=None, kind=DeployStoppedError):
        plan = deploy.plan_views(stale.profile(), NAMES, refresh=True)
        assert [view.action for view in plan.views] == ["refresh"] * 3
        if before is not None:
            before()
        with pytest.raises(kind) as raised:
            deploy.deploy_views(stale.profile(), plan)
        assert deploy_bigquery.methods()[-1] == "close"
        assert deploy_bigquery.forbidden == []
        return raised.value

    return _stop


@pytest.mark.criterio("13-C12")
@pytest.mark.parametrize(
    "error", [UNCERTAIN["network"], UNCERTAIN["timeout"], UNCERTAIN["unavailable"]]
)
@pytest.mark.parametrize("applied", [True, False], ids=["written", "not-written"])
def test_uncertain_refresh_is_read_once_and_never_sent_again(
    deploy_bigquery, stop_refresh, error, applied
):
    deploy_bigquery.write_errors["example_b"] = (error, applied)

    report = stop_refresh(kind=UncertainWriteError).report

    assert report.stopped == "uncertain"
    assert outcomes(report) == [
        ("example_a", "refreshed"),
        ("example_b", "uncertain"),
        ("example_c", "not_attempted"),
    ]
    # Il contrassegno è lo stesso di prima: che la nuova versione ci sia lo dice il testo.
    assert report.views[1].found == ("published" if applied else "unknown")
    assert [w.name for w in deploy_bigquery.writes] == ["example_a", "example_b"]
    assert all(write.retry is None for write in deploy_bigquery.writes)
    assert cli_views._deploy_code(report) == EXIT_UNCERTAIN


@pytest.mark.criterio("13-C12")
def test_refresh_of_a_view_changed_after_the_plan_is_refused(deploy_bigquery, stop_refresh):
    report = stop_refresh(lambda: deploy_bigquery.edit("example_a", description="By hand")).report

    assert report.stopped == "refused"
    assert outcomes(report) == [
        ("example_a", "refused"),
        ("example_b", "not_attempted"),
        ("example_c", "not_attempted"),
    ]
    assert "changed after the plan" in report.views[0].reason
    assert sql_of(deploy_bigquery, "example_a") == SQL
    assert [w.name for w in deploy_bigquery.writes] == ["example_a"]
    assert cli_views._deploy_code(report) == EXIT_REFUSED


@pytest.mark.criterio("13-C12")
@pytest.mark.parametrize(
    ("error", "reason"),
    [
        (api(api_exceptions.BadRequest), "Example reason"),
        (
            api_exceptions.Forbidden(
                RATE_LIMIT, errors=[{"reason": "rateLimitExceeded", "message": RATE_LIMIT}]
            ),
            RATE_LIMIT,
        ),
    ],
    ids=["refused", "rate-limit"],
)
def test_refresh_that_bigquery_refuses_fails(deploy_bigquery, stop_refresh, error, reason):
    deploy_bigquery.write_errors["example_b"] = (error, False)

    report = stop_refresh().report

    assert report.stopped == "failed"
    assert outcomes(report) == [
        ("example_a", "refreshed"),
        ("example_b", "failed"),
        ("example_c", "not_attempted"),
    ]
    assert report.views[1].reason == reason
    assert [w.name for w in deploy_bigquery.writes] == ["example_a", "example_b"]
    assert [sql_of(deploy_bigquery, name) for name in NAMES] == [f"{SQL} ", SQL, SQL]
    assert cli_views._deploy_code(report) == EXIT_BIGQUERY
