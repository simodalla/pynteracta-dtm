# SPDX-License-Identifier: Apache-2.0
"""Le viste pubblicate che dipendono da quelle sostituite da ``views deploy`` (spec 07)."""

from __future__ import annotations

import unicodedata

import pytest
import requests
from bigquery_fakes import CUSTOM_DATASET, PROJECT, FakeObject, FakeQuery
from google.api_core import exceptions as api_exceptions

from pynteracta_dtm import _views, deploy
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
