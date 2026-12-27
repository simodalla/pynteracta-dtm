# SPDX-License-Identifier: Apache-2.0
"""Le viste pubblicate che dipendono da quelle sostituite da ``views deploy`` (spec 07).

In fondo, le viste a valle di una vista da aggiornare e il confronto delle loro colonne (spec 13).
"""

from __future__ import annotations

import unicodedata

import pytest
import requests
from bigquery_fakes import CUSTOM_DATASET, PROJECT, FakeObject, FakeQuery, column
from google.api_core import exceptions as api_exceptions

from pynteracta_dtm import _views, deploy
from pynteracta_dtm.cli import views as cli_views
from pynteracta_dtm.cli._common import EXIT_INVALID_VIEWS, EXIT_SUCCESS
from pynteracta_dtm.exceptions import AuthenticationError, DeployStoppedError

OLD = "SELECT 1 AS example_old"
NEW = "SELECT 1 AS example_new"


def uses(name):
    return f"SELECT 1 AS example_n FROM {CUSTOM_DATASET}.{name}"


def mark(sql):
    return {_views.MARKER_LABEL: _views.fingerprint(sql, None)}


def publish(client, name, sql, **options):
    return client.add(CUSTOM_DATASET, name, FakeObject(view_query=sql, **options))


@pytest.fixture
def base(deploy_bigquery, content_repo):
    """``example_base``, da sostituire, e le viste che la usano, dirette e indirette."""
    publish(deploy_bigquery, "example_base", OLD, labels=mark(OLD))
    content_repo.write("example_base", NEW)
    publish(deploy_bigquery, "example_direct", uses("example_base"))
    publish(deploy_bigquery, "example_indirect", uses("example_direct"))
    publish(deploy_bigquery, "example_other", "SELECT 1 AS example_n")
    return deploy_bigquery


# --- Piano -----------------------------------------------------------------------------------


@pytest.mark.criterio("07-C16")
def test_plan_names_the_views_that_use_a_replaced_one(base, content_repo):
    plan = deploy.plan_views(content_repo.profile())

    assert plan.downstream == ("example_direct", "example_indirect")
    assert plan.warnings == ()


@pytest.mark.criterio("07-C16")
def test_views_written_by_the_plan_are_not_downstream(base, content_repo):
    content_repo.write("example_direct", f"{uses('example_base')} WHERE TRUE")

    plan = deploy.plan_views(content_repo.profile(), ["example_base", "example_direct"], adopt=True)

    assert plan.downstream == ("example_indirect",)


@pytest.mark.criterio("07-C16")
def test_unchanged_and_marked_views_are_downstream(base, content_repo):
    content_repo.write("example_direct", uses("example_base"))

    plan = deploy.plan_views(content_repo.profile())

    assert [view.action for view in plan.views] == ["replace", "mark"]
    assert plan.downstream == ("example_direct", "example_indirect")


@pytest.mark.criterio("07-C16")
def test_new_view_has_nothing_downstream(deploy_bigquery, content_repo):
    content_repo.write("example_base", NEW)
    publish(deploy_bigquery, "example_odd", "SELECT FROM (")

    plan = deploy.plan_views(content_repo.profile())

    assert (plan.downstream, plan.warnings) == ((), ())


@pytest.mark.criterio("07-C16")
@pytest.mark.parametrize(
    "options",
    [{"sql": uses("example_base"), "legacy": True}, {"sql": "SELECT FROM ("}],
    ids=["legacy", "not-parsed"],
)
def test_view_that_cannot_be_analysed_is_a_warning(base, content_repo, options):
    publish(base, "example_odd", **options)

    plan = deploy.plan_views(content_repo.profile())

    assert "example_odd" not in plan.downstream
    (warning,) = plan.warnings
    assert "'example_odd'" in warning


# --- Dopo la pubblicazione -------------------------------------------------------------------


REASON = "Unrecognized name: example_old at [1:8]"


def read_of(name):
    return f"SELECT * FROM `{PROJECT}`.`{CUSTOM_DATASET}`.`{name}`"


def refused(error=None):
    error = error or api_exceptions.BadRequest(
        REASON, errors=[{"reason": "invalidQuery", "message": REASON}]
    )
    return FakeQuery(dry_run_error=error)


def reads(client):
    """Le prove a secco delle viste a valle, dopo l'ultima scrittura."""
    last = max(i for i, call in enumerate(client.calls) if call.method == "update_table")
    return [call.target for call in client.calls[last:] if call.method == "dry_run"]


@pytest.mark.criterio("07-C16")
def test_downstream_views_are_checked_after_the_deploy(base, content_repo):
    base.dry_runs[read_of("example_direct")] = refused()
    profile = content_repo.profile()

    report = deploy.deploy_views(profile, deploy.plan_views(profile))

    assert [(v.name, v.outcome, v.reason) for v in report.downstream] == [
        ("example_direct", "invalid", REASON),
        ("example_indirect", "valid", None),
    ]
    assert (report.stopped, report.downstream_error) == (None, None)
    assert reads(base) == [read_of("example_direct"), read_of("example_indirect")]
    assert base.datasets[CUSTOM_DATASET]["example_base"].view_query == NEW


@pytest.mark.criterio("07-C16")
def test_only_what_uses_a_replaced_view_is_checked_after_a_stop(base, content_repo):
    publish(base, "example_later", OLD, labels=mark(OLD))
    publish(base, "example_uses_later", uses("example_later"))
    content_repo.write("example_later", NEW)
    base.write_errors["example_later"] = (api_exceptions.BadRequest("no"), False)
    profile = content_repo.profile()
    plan = deploy.plan_views(profile)
    assert plan.downstream == ("example_direct", "example_indirect", "example_uses_later")

    with pytest.raises(DeployStoppedError) as raised:
        deploy.deploy_views(profile, plan)

    report = raised.value.report
    assert report.stopped == "failed"
    assert [view.name for view in report.downstream] == ["example_direct", "example_indirect"]


@pytest.mark.criterio("07-C16")
def test_nothing_is_checked_if_nothing_was_replaced(base, content_repo):
    base.write_errors["example_base"] = (api_exceptions.BadRequest("no"), False)
    profile = content_repo.profile()

    with pytest.raises(DeployStoppedError) as raised:
        deploy.deploy_views(profile, deploy.plan_views(profile))

    assert raised.value.report.downstream == ()
    assert reads(base) == []


@pytest.mark.criterio("07-C16")
@pytest.mark.parametrize(
    ("error", "kind"),
    [
        (requests.ConnectionError("down"), "bigquery"),
        (AuthenticationError("expired"), "session"),
    ],
    ids=["network", "session"],
)
def test_downstream_views_that_cannot_be_checked(base, content_repo, error, kind):
    base.dry_runs[read_of("example_indirect")] = refused(error)
    profile = content_repo.profile()

    report = deploy.deploy_views(profile, deploy.plan_views(profile))

    assert (report.stopped, report.downstream_error) == (None, kind)
    assert [view.name for view in report.downstream] == ["example_direct"]
    (warning,) = report.warnings
    assert "'example_indirect'" in warning
    assert "'example_direct'" not in warning
    assert "not checked" in warning


@pytest.mark.criterio("07-C16")
def test_interruption_while_checking_downstream_views(base, content_repo):
    base.dry_runs[read_of("example_direct")] = refused(KeyboardInterrupt())
    profile = content_repo.profile()
    plan = deploy.plan_views(profile)

    with pytest.raises(DeployStoppedError) as raised:
        deploy.deploy_views(profile, plan)

    report = raised.value.report
    assert (report.stopped, report.views[0].outcome) == ("interrupted", "replaced")
    assert "'example_direct', 'example_indirect'" in report.warnings[0]


@pytest.mark.criterio("07-C16")
def test_downstream_view_with_a_decomposed_accent(base, content_repo):
    raw = unicodedata.normalize("NFD", "example_società")
    publish(base, raw, uses("example_base"))
    profile = content_repo.profile()

    report = deploy.deploy_views(profile, deploy.plan_views(profile))

    assert unicodedata.normalize("NFC", raw) in [view.name for view in report.downstream]
    assert read_of(raw) in reads(base)


# --- Colonne delle viste a valle -------------------------------------------------------------

BEFORE = [column("example_old")]
AFTER = [column("example_new")]
CHANGES = deploy.ColumnChanges(removed=("example_old",), added=("example_new",))
LISTED = "removed 'example_old'; added 'example_new'"
WITH_FILE = (
    "BigQuery still lists the old columns of the published view, which already returns the new "
    f"ones: {LISTED}. To update them: views deploy --refresh example_direct"
)
NO_FILE = (
    f"BigQuery still lists its old columns ({LISTED}) and it has no file: save it again where "
    "it is managed"
)


@pytest.fixture
def stale_base(deploy_bigquery, content_repo):
    """``example_base`` gestita e le viste che la usano, con le colonne ``BEFORE``.

    La prova a secco dei file dà ``BEFORE``; dopo la scrittura di ``example_base`` la lettura di
    ``example_direct`` dà ``AFTER``.
    """
    publish(deploy_bigquery, "example_base", OLD, labels=mark(OLD), columns=BEFORE)
    publish(deploy_bigquery, "example_direct", uses("example_base"), columns=BEFORE)
    publish(deploy_bigquery, "example_indirect", uses("example_direct"), columns=BEFORE)
    deploy_bigquery.query_result = FakeQuery(columns=BEFORE)
    deploy_bigquery.dry_runs[read_of("example_direct")] = FakeQuery(columns=AFTER)
    content_repo.write("example_base", NEW)
    return deploy_bigquery


def downstream(report):
    return {view.name: view for view in report.downstream}


def deploy_all(content_repo, *names, **options):
    profile = content_repo.profile()
    return deploy.deploy_views(profile, deploy.plan_views(profile, names, **options))


def refreshable(client, content_repo):
    """Rende ``example_base`` uguale al file, con le colonne non aggiornate."""
    content_repo.write("example_base", OLD)
    client.dry_runs["example_old"] = FakeQuery(columns=AFTER)


@pytest.mark.criterio("13-C13")
def test_plan_names_the_views_that_use_a_view_to_refresh(stale_base, content_repo):
    refreshable(stale_base, content_repo)
    publish(stale_base, "example_odd", "SELECT FROM (")

    plan = deploy.plan_views(content_repo.profile(), ["example_base"], refresh=True)

    assert [view.action for view in plan.views] == ["refresh"]
    assert plan.downstream == ("example_direct", "example_indirect")
    (warning,) = plan.warnings
    assert "'example_odd'" in warning
    assert "replaced or refreshed" in warning


@pytest.mark.criterio("13-C13")
@pytest.mark.parametrize("action", ["replace", "refresh"])
def test_downstream_view_without_a_file_with_stale_columns(stale_base, content_repo, action):
    if action == "refresh":
        refreshable(stale_base, content_repo)

    report = deploy_all(content_repo, "example_base", refresh=True)

    done = {"replace": "replaced", "refresh": "refreshed"}[action]
    assert [(v.action, v.outcome) for v in report.views] == [(action, done)]
    direct, indirect = report.downstream
    assert (direct.name, direct.outcome) == ("example_direct", "valid")
    assert (direct.columns, direct.stale_schema, direct.warnings) == (CHANGES, True, (NO_FILE,))
    assert (indirect.columns, indirect.stale_schema, indirect.warnings) == (None, False, ())
    assert (report.stopped, report.downstream_error, report.warnings) == (None, None, ())
    assert cli_views._deploy_code(report) == EXIT_SUCCESS


@pytest.mark.criterio("13-C13")
def test_downstream_view_with_a_file_has_the_command(stale_base, content_repo):
    content_repo.write("example_direct", uses("example_base"))
    direct = stale_base.datasets[CUSTOM_DATASET]["example_direct"]
    direct.labels = mark(uses("example_base"))

    report = deploy_all(content_repo)

    # Al momento del piano le sue colonne risultano aggiornate: resta invariata.
    assert [(v.name, v.action, v.outcome) for v in report.views] == [
        ("example_base", "replace", "replaced"),
        ("example_direct", "unchanged", "unchanged"),
    ]
    assert (report.views[1].stale_schema, report.views[1].warnings) == (False, ())
    found = downstream(report)["example_direct"]
    assert (found.columns, found.stale_schema, found.warnings) == (CHANGES, True, (WITH_FILE,))
    assert [write.name for write in stale_base.writes] == ["example_base"]
    assert (direct.view_query, direct.columns) == (uses("example_base"), BEFORE)


@pytest.mark.criterio("13-C13")
@pytest.mark.parametrize("action", ["replace", "refresh"])
def test_downstream_views_are_never_written_nor_read_again(stale_base, content_repo, action):
    if action == "refresh":
        refreshable(stale_base, content_repo)
    before = {name: view.etag for name, view in stale_base.datasets[CUSTOM_DATASET].items()}

    deploy_all(content_repo, "example_base", refresh=True)

    assert [write.name for write in stale_base.writes] == ["example_base"]
    after = {name: view.etag for name, view in stale_base.datasets[CUSTOM_DATASET].items()}
    assert {name for name in before if before[name] != after[name]} == {"example_base"}
    last = stale_base.methods().index("update_table")
    # Dopo la scrittura si rilegge solo la vista aggiornata, mai quelle a valle.
    reread = [c.target for c in stale_base.calls[last:] if c.method == "get_table"]
    assert reread == [f"{CUSTOM_DATASET}.example_base"] * (action == "refresh")
    assert reads(stale_base) == [read_of("example_direct"), read_of("example_indirect")]
    assert stale_base.forbidden == []


@pytest.mark.criterio("13-C13")
def test_downstream_view_that_is_not_valid_has_no_columns(stale_base, content_repo):
    stale_base.dry_runs[read_of("example_direct")] = refused()

    report = deploy_all(content_repo)

    found = downstream(report)["example_direct"]
    assert (found.outcome, found.reason) == ("invalid", REASON)
    assert (found.columns, found.stale_schema, found.warnings) == (None, None, ())
    assert cli_views._deploy_code(report) == EXIT_INVALID_VIEWS


@pytest.mark.criterio("13-C13")
@pytest.mark.parametrize(
    ("reported", "tried"),
    [([], FakeQuery(columns=AFTER)), (BEFORE, FakeQuery(columns=[]))],
    ids=["nothing-reported", "nothing-tried"],
)
def test_downstream_columns_that_cannot_be_compared(stale_base, content_repo, reported, tried):
    stale_base.datasets[CUSTOM_DATASET]["example_direct"].columns = reported
    stale_base.dry_runs[read_of("example_direct")] = tried

    found = downstream(deploy_all(content_repo))["example_direct"]

    assert (found.outcome, found.columns, found.stale_schema) == ("valid", None, None)
    assert found.warnings == ()


@pytest.mark.criterio("13-C13")
def test_view_refreshed_in_the_same_run_is_not_reported_as_stale(stale_base, content_repo):
    content_repo.write("example_direct", uses("example_base"))
    direct = stale_base.datasets[CUSTOM_DATASET]["example_direct"]
    direct.labels = mark(uses("example_base"))
    stale_base.dry_runs["example_base"] = FakeQuery(columns=AFTER)

    report = deploy_all(content_repo, "example_base", "example_direct", refresh=True)

    assert [(v.name, v.action, v.outcome) for v in report.views] == [
        ("example_base", "replace", "replaced"),
        ("example_direct", "refresh", "refreshed"),
    ]
    found = downstream(report)["example_direct"]
    assert (found.columns, found.stale_schema, found.warnings) == (None, False, ())
    assert direct.columns == AFTER


@pytest.mark.criterio("13-C13")
def test_view_that_stays_stale_in_the_same_run_keeps_its_own_outcome(stale_base, content_repo):
    content_repo.write("example_direct", uses("example_base"))
    direct = stale_base.datasets[CUSTOM_DATASET]["example_direct"]
    direct.labels = mark(uses("example_base"))
    stale_base.dry_runs["example_base"] = FakeQuery(columns=AFTER)
    stale_base.keeps_columns.add("example_direct")

    report = deploy_all(content_repo, "example_base", "example_direct", refresh=True)

    assert report.views[1].outcome == "stale"
    found = downstream(report)["example_direct"]
    # L'avviso è già nell'esito della vista: qui non si ripete.
    assert (found.columns, found.stale_schema, found.warnings) == (None, True, ())


@pytest.mark.criterio("13-C13")
@pytest.mark.parametrize(
    "options",
    [{"sql": uses("example_base"), "legacy": True}, {"sql": "SELECT FROM ("}],
    ids=["legacy", "not-parsed"],
)
def test_downstream_view_that_cannot_be_analysed_is_not_compared(stale_base, content_repo, options):
    publish(stale_base, "example_odd", columns=BEFORE, **options)

    report = deploy_all(content_repo)

    assert "example_odd" not in downstream(report)
    (warning,) = report.warnings
    assert "'example_odd'" in warning


@pytest.mark.criterio("13-C13")
def test_downstream_views_that_cannot_be_checked_have_no_columns(stale_base, content_repo):
    stale_base.dry_runs[read_of("example_direct")] = refused(requests.ConnectionError("down"))

    report = deploy_all(content_repo)

    assert (report.downstream, report.downstream_error) == ((), "bigquery")
    assert "not checked" in report.warnings[0]


@pytest.mark.criterio("13-C13")
def test_json_of_the_downstream_views(stale_base, content_repo):
    profile = content_repo.profile()
    plan = deploy.plan_views(profile)

    planned = deploy.to_json(plan)["downstream"]
    done = deploy.to_json(deploy.deploy_views(profile, plan))["downstream"]

    keys = ["name", "outcome", "reason", "columns", "stale_schema", "warnings"]
    assert all(list(view) == keys for view in [*planned, *done])
    empty = {"outcome": None, "reason": None, "columns": None, "stale_schema": None, "warnings": []}
    assert planned == [{"name": name, **empty} for name in ("example_direct", "example_indirect")]
    assert done == [
        {
            "name": "example_direct",
            "outcome": "valid",
            "reason": None,
            "columns": {"removed": ["example_old"], "added": ["example_new"], "retyped": []},
            "stale_schema": True,
            "warnings": [NO_FILE],
        },
        {
            "name": "example_indirect",
            "outcome": "valid",
            "reason": None,
            "columns": None,
            "stale_schema": False,
            "warnings": [],
        },
    ]
