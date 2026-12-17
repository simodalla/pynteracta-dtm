# SPDX-License-Identifier: Apache-2.0
"""Ordine di pubblicazione, dipendenze e prova rinviata di ``views deploy`` (spec 07)."""

from __future__ import annotations

import pytest
from bigquery_fakes import CUSTOM_DATASET, FakeObject, FakeQuery, column
from google.api_core import exceptions as api_exceptions

from pynteracta_dtm import _views, deploy
from pynteracta_dtm.exceptions import DeployStoppedError

BASE = "SELECT 1 AS example_n"
MISSING = "Not found: Table example_custom.example_b"


def uses(*names, extra="1"):
    """Un SQL che legge le viste ``names``."""
    tables = " CROSS JOIN ".join(f"{CUSTOM_DATASET}.{name}" for name in names)
    return f"SELECT {extra} AS example_n FROM {tables}"


def mark(sql):
    return {_views.MARKER_LABEL: _views.fingerprint(sql, None)}


def publish(client, name, sql, **options):
    return client.add(CUSTOM_DATASET, name, FakeObject(view_query=sql, **options))


def refused(message=MISSING, kind=api_exceptions.NotFound):
    error = kind(message, errors=[{"reason": "notFound", "message": message}])
    return FakeQuery(dry_run_error=error)


def by_name(result):
    return {view.name: view for view in result.views}


def order(result):
    return [view.name for view in result.views]


@pytest.fixture
def plan(deploy_bigquery, content_repo):
    def _plan(*names, **options):
        result = deploy.plan_views(content_repo.profile(), names, **options)
        assert deploy_bigquery.writes == []
        return result

    return _plan


# --- Piano: ordine ---------------------------------------------------------------------------


@pytest.mark.criterio("07-C07")
def test_views_come_after_those_they_use(content_repo, plan):
    content_repo.write("example_a", uses("example_b"))
    content_repo.write("example_b", uses("example_c"))
    content_repo.write("example_c", BASE)

    result = plan()

    assert order(result) == ["example_c", "example_b", "example_a"]
    assert by_name(result)["example_a"].depends_on == ("example_b",)


@pytest.mark.criterio("07-C07")
def test_names_decide_between_independent_views(content_repo, plan):
    content_repo.write("example_a", uses("example_d"))
    for name in ("example_d", "example_c", "example_b"):
        content_repo.write(name, BASE)

    assert order(plan()) == ["example_b", "example_c", "example_d", "example_a"]


@pytest.mark.criterio("07-C07")
def test_order_goes_through_a_published_view_without_a_file(deploy_bigquery, content_repo, plan):
    publish(deploy_bigquery, "example_middle", uses("example_z"))
    content_repo.write("example_a", uses("example_middle"))
    content_repo.write("example_z", BASE)

    assert order(plan()) == ["example_z", "example_a"]


@pytest.mark.criterio("07-C07")
def test_order_goes_through_a_view_that_is_not_named(deploy_bigquery, content_repo, plan):
    """La catena è quella pubblicata, non quella del file che non si pubblica."""
    publish(deploy_bigquery, "example_middle", uses("example_z"))
    content_repo.write("example_middle", BASE)
    content_repo.write("example_a", uses("example_middle"))
    content_repo.write("example_z", BASE)

    assert order(plan("example_a", "example_z")) == ["example_z", "example_a"]


@pytest.mark.criterio("07-C06")
def test_cycle_through_a_published_view_is_invalid(deploy_bigquery, content_repo, plan):
    publish(deploy_bigquery, "example_a", BASE, labels=mark(BASE))
    publish(deploy_bigquery, "example_b", uses("example_a"))
    content_repo.write("example_a", uses("example_b"))

    (view,) = plan().views

    assert (view.action, view.step) == ("invalid", "local")
    assert "cycle: example_a, example_b" in view.reason


# --- Piano: prova rinviata -------------------------------------------------------------------


@pytest.mark.criterio("07-C07")
@pytest.mark.parametrize("published", [True, False], ids=["replace", "create"])
def test_refused_view_that_uses_one_of_the_plan_is_to_be_checked_again(
    deploy_bigquery, content_repo, plan, published
):
    if published:
        publish(deploy_bigquery, "example_b", BASE, labels=mark(BASE))
    content_repo.write("example_a", uses("example_b", extra="example_new"))
    content_repo.write("example_b", "SELECT 1 AS example_new")
    deploy_bigquery.dry_runs["SELECT example_new"] = refused()

    result = plan()

    view = by_name(result)["example_a"]
    assert (view.action, view.recheck, view.reason) == ("create", True, MISSING)
    assert result.publishable


@pytest.mark.criterio("07-C07")
def test_refused_view_through_a_published_one_is_to_be_checked_again(
    deploy_bigquery, content_repo, plan
):
    publish(deploy_bigquery, "example_b", BASE, labels=mark(BASE))
    publish(deploy_bigquery, "example_middle", uses("example_b"))
    content_repo.write("example_a", uses("example_middle", extra="example_new"))
    content_repo.write("example_b", "SELECT 1 AS example_new")
    deploy_bigquery.dry_runs["SELECT example_new"] = refused()

    assert by_name(plan())["example_a"].recheck


@pytest.mark.criterio("07-C07")
@pytest.mark.parametrize("labels", [{}, mark(BASE)], ids=["marked", "unchanged"])
def test_dependency_that_does_not_change_defers_nothing(
    deploy_bigquery, content_repo, plan, labels
):
    publish(deploy_bigquery, "example_b", BASE, labels=labels)
    content_repo.write("example_a", uses("example_b", extra="example_new"))
    content_repo.write("example_b", BASE)
    deploy_bigquery.dry_runs["SELECT example_new"] = refused()

    view = by_name(plan())["example_a"]

    assert (view.action, view.step, view.recheck) == ("invalid", "dry_run", False)


@pytest.mark.criterio("07-C07")
def test_local_refusals_are_never_deferred(content_repo, plan):
    content_repo.write("example_a", f"{uses('example_b')}; SELECT 2")
    content_repo.write("example_b", BASE)

    view = by_name(plan())["example_a"]

    assert (view.action, view.step, view.recheck) == ("invalid", "local", False)


@pytest.mark.criterio("07-C14")
def test_columns_of_a_view_to_be_checked_again_are_not_known_yet(
    deploy_bigquery, content_repo, plan
):
    publish(deploy_bigquery, "example_a", BASE, labels=mark(BASE))
    content_repo.write("example_a", uses("example_b", extra="example_new"))
    content_repo.write("example_b", "SELECT 1 AS example_new")
    deploy_bigquery.dry_runs["SELECT example_new"] = refused()

    view = by_name(plan())["example_a"]

    assert (view.action, view.recheck, view.columns) == ("replace", True, None)
    assert any("columns" in warning for warning in view.warnings)


# --- Piano: dipendenze fuori dal piano -------------------------------------------------------


@pytest.mark.criterio("07-C08")
def test_named_view_warns_about_a_dependency_with_a_different_file(
    deploy_bigquery, content_repo, plan
):
    publish(deploy_bigquery, "example_b", BASE)
    content_repo.write("example_a", uses("example_b"))
    content_repo.write("example_b", "SELECT 2 AS example_n")

    result = plan("example_a")

    (view,) = result.views
    assert (view.action, result.publishable) == ("create", True)
    assert len(view.warnings) == 1
    assert "'example_b'" in view.warnings[0]


@pytest.mark.criterio("07-C08")
def test_named_view_does_not_warn_about_an_equal_dependency(deploy_bigquery, content_repo, plan):
    publish(deploy_bigquery, "example_b", BASE)
    content_repo.write("example_a", uses("example_b"))
    content_repo.write("example_b", f"{BASE};\n")

    assert plan("example_a").views[0].warnings == ()


@pytest.mark.criterio("07-C08")
def test_named_view_with_an_unpublished_dependency_is_invalid(content_repo, plan):
    content_repo.write("example_a", uses("example_b"))
    content_repo.write("example_b", BASE)

    (view,) = plan("example_a").views

    assert (view.action, view.step) == ("invalid", "local")
    assert "'example_b'" in view.reason
    assert "not published" in view.reason


# --- Pubblicazione ---------------------------------------------------------------------------


def written(client):
    return [write.name for write in client.writes]


@pytest.fixture
def run(content_repo):
    def _run(*names, **options):
        profile = content_repo.profile()
        return deploy.deploy_views(profile, deploy.plan_views(profile, names, **options))

    return _run


@pytest.mark.criterio("07-C07")
@pytest.mark.parametrize("middle", ["file", "published"])
def test_views_are_written_in_order(deploy_bigquery, content_repo, run, middle):
    content_repo.write("example_a", uses("example_b"))
    content_repo.write("example_c", BASE)
    if middle == "file":
        content_repo.write("example_b", uses("example_c"))
    else:
        publish(deploy_bigquery, "example_b", uses("example_c"))

    run()

    expected = ["example_c", "example_b", "example_a"]
    if middle == "published":
        expected.remove("example_b")
    assert written(deploy_bigquery) == expected


@pytest.fixture
def deferred(deploy_bigquery, content_repo):
    """A usa una colonna nuova di B: la sua prova riesce solo dopo la pubblicazione di B."""
    content_repo.write("example_a", uses("example_b", extra="example_new"))
    content_repo.write("example_b", "SELECT 1 AS example_new")
    content_repo.write("example_c", uses("example_a"))
    deploy_bigquery.dry_runs["SELECT example_new"] = refused()
    return deploy_bigquery


@pytest.mark.criterio("07-C07")
def test_deferred_view_is_checked_again_and_published(deferred, run):
    deferred.dry_runs_after["example_b"] = {"SELECT example_new": FakeQuery()}

    report = run()

    assert written(deferred) == ["example_b", "example_a", "example_c"]
    view = by_name(report)["example_a"]
    assert (view.outcome, view.recheck, view.reason) == ("created", True, None)
    assert view.estimated_bytes is not None


@pytest.mark.criterio("07-C07")
def test_deferred_view_that_is_still_refused_stops_the_run(deferred, content_repo):
    profile = content_repo.profile()
    plan = deploy.plan_views(profile)
    deferred.dry_runs_after["example_b"] = {"SELECT example_new": refused("Still wrong")}

    with pytest.raises(DeployStoppedError) as raised:
        deploy.deploy_views(profile, plan)

    report = raised.value.report
    assert {v.name: v.outcome for v in report.views} == {
        "example_b": "created",
        "example_a": "invalid",
        "example_c": "not_attempted",
    }
    view = by_name(report)["example_a"]
    assert (view.step, view.reason, report.stopped) == ("dry_run", "Still wrong", "invalid")
    assert written(deferred) == ["example_b"]


@pytest.mark.criterio("07-C07")
def test_only_views_that_use_a_changed_one_are_checked_again(deploy_bigquery, content_repo, run):
    publish(deploy_bigquery, "example_marked", BASE)
    content_repo.write("example_marked", BASE)
    content_repo.write("example_top", uses("example_marked"))
    content_repo.write("example_z", uses("example_top"))

    run()

    tried = [call.target for call in deploy_bigquery.calls if call.method == "dry_run"]
    assert tried.count(uses("example_marked")) == 1
    assert tried.count(uses("example_top")) == 2  # noqa: PLR2004


@pytest.mark.criterio("07-C14")
def test_columns_of_a_deferred_view_are_in_the_report(deferred, content_repo, run):
    publish(deferred, "example_a", BASE, labels=mark(BASE), columns=[column("example_old")])
    after = FakeQuery(columns=[column("example_n")])
    deferred.dry_runs_after["example_b"] = {"SELECT example_new": after}

    view = by_name(run())["example_a"]

    assert view.outcome == "replaced"
    assert view.columns == deploy.ColumnChanges(("example_old",), ("example_n",))
    assert view.warnings == ()
