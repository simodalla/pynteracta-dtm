# SPDX-License-Identifier: Apache-2.0
"""Le viste pubblicate che dipendono da quelle sostituite da ``views deploy`` (spec 07)."""

from __future__ import annotations

import pytest
from bigquery_fakes import CUSTOM_DATASET, FakeObject

from pynteracta_dtm import _views, deploy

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
