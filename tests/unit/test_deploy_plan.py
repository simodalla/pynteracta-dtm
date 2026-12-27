# SPDX-License-Identifier: Apache-2.0
"""Il piano di ``views deploy``: azioni, rifiuti e file non validi (spec 07)."""

from __future__ import annotations

import pytest
from bigquery_fakes import CUSTOM_DATASET, FakeObject, FakeQuery, column
from google.api_core import exceptions as api_exceptions

from pynteracta_dtm import _views, deploy
from pynteracta_dtm.config import DEFAULT_MAX_BYTES_BILLED
from pynteracta_dtm.exceptions import BigQueryError, DeployOptionError, UnknownViewError

SQL = "SELECT example_id FROM example_read.EXAMPLE_TABLE"
NEW = "SELECT example_id, 1 AS example_n FROM example_read.EXAMPLE_TABLE"
HEADER = '/* pynteracta-dtm\ndescription = "Example"\n*/\n'
REASON = "Unrecognized name: example_old at [1:8]"


def mark(sql, description=None):
    return {_views.MARKER_LABEL: _views.fingerprint(sql, description)}


def refused(message=REASON, kind=api_exceptions.BadRequest):
    error = kind(message, errors=[{"reason": "invalidQuery", "message": message}])
    return FakeQuery(dry_run_error=error)


def publish(client, name="example_a", sql=SQL, **options):
    return client.add(CUSTOM_DATASET, name, FakeObject(view_query=sql, **options))


def by_name(plan):
    return {view.name: view for view in plan.views}


def actions(plan):
    return {view.name: view.action for view in plan.views}


@pytest.fixture
def plan(deploy_bigquery, content_repo):
    """Fa il piano dalla libreria e controlla che nulla sia scritto."""

    def _plan(*names, **options):
        result = deploy.plan_views(content_repo.profile(), names, **options)
        assert deploy_bigquery.writes == []
        assert deploy_bigquery.forbidden == []
        assert deploy_bigquery.methods()[-1] == "close"
        assert all(view.outcome is None for view in result.views)
        return result

    return _plan


# --- Azioni ----------------------------------------------------------------------------------


@pytest.mark.criterio("07-C01")
def test_unpublished_file_is_to_be_created(content_repo, plan):
    content_repo.write("example_a", f"{HEADER}{NEW};\n")

    result = plan()

    (view,) = result.views
    assert (view.action, view.step, view.reason, view.changed) == ("create", None, None, ())
    assert view.estimated_bytes == 1_000  # noqa: PLR2004
    assert f"+{NEW}" in view.diff.split("\n")
    assert "+Example" in view.diff.split("\n")
    assert (result.publishable, result.empty) == (True, False)


@pytest.mark.criterio("07-C02")
def test_managed_view_that_differs_is_to_be_replaced(deploy_bigquery, content_repo, plan):
    publish(deploy_bigquery, labels=mark(SQL))
    content_repo.write("example_a", f"{HEADER}{NEW}")

    (view,) = plan().views

    assert (view.action, view.changed) == ("replace", ("sql", "description"))
    assert f"-{SQL}" in view.diff.split("\n")
    assert f"+{NEW}" in view.diff.split("\n")


@pytest.mark.criterio("07-C03")
@pytest.mark.criterio("13-C04")
@pytest.mark.parametrize(
    ("published", "expected"),
    [
        ({"sql": SQL, "labels": mark(SQL)}, "unchanged"),
        ({"sql": SQL}, "mark"),
        ({"sql": SQL, "labels": {"other": "x"}}, "mark"),
        ({"sql": SQL, "labels": mark(NEW)}, "mark"),
        ({"sql": SQL, "labels": {_views.MARKER_LABEL: "unknown"}}, "mark"),
        ({"sql": f"/* pynteracta-dtm\n*/\n{SQL}"}, "mark"),
    ],
    ids=["managed", "unmarked", "other-label", "stale", "unknown", "pasted-header"],
)
def test_equal_view_is_unchanged_or_only_marked(
    deploy_bigquery, content_repo, plan, published, expected
):
    publish(deploy_bigquery, **published)
    content_repo.write("example_a", f"{SQL} ;\r\n")

    result = plan()

    (view,) = result.views
    assert (view.action, view.diff, view.changed) == (expected, None, ())
    assert (result.publishable, result.empty) == (True, expected == "unchanged")
    # Anche una vista uguale al file si prova a secco, per confrontarne le colonne (spec 13).
    (tried,) = [call for call in deploy_bigquery.calls if call.method == "dry_run"]
    assert tried.config.maximum_bytes_billed == DEFAULT_MAX_BYTES_BILLED
    assert (view.columns, view.stale_schema, view.warnings) == (None, False, ())
    assert (view.estimated_bytes, view.over_limit) == (None, False)


@pytest.mark.criterio("07-C03")
def test_equal_view_is_not_checked_even_if_its_sql_cannot_be_parsed(
    deploy_bigquery, content_repo, plan
):
    publish(deploy_bigquery, sql="SELECT FROM WHERE (", labels=mark("SELECT FROM WHERE ("))
    content_repo.write("example_a", "SELECT FROM WHERE (")

    assert actions(plan()) == {"example_a": "unchanged"}


@pytest.mark.criterio("07-C03")
@pytest.mark.parametrize("folder", [True, False])
def test_no_files_is_an_empty_plan(content_repo, plan, folder):
    if folder:
        content_repo.views.mkdir()

    result = plan()

    assert (result.views, result.publishable, result.empty) == ((), True, True)


@pytest.mark.criterio("07-C03")
def test_published_view_without_a_file_is_not_in_the_plan(deploy_bigquery, content_repo, plan):
    publish(deploy_bigquery, "example_b")
    content_repo.write("example_a", SQL)

    assert actions(plan()) == {"example_a": "create"}


# --- Rifiuti ---------------------------------------------------------------------------------


@pytest.mark.criterio("07-C04")
def test_unmarked_view_that_differs_needs_adopt(deploy_bigquery, content_repo, plan):
    publish(deploy_bigquery)
    content_repo.write("example_a", NEW)

    (view,) = plan().views

    assert (view.action, view.step, view.changed) == ("refused", None, ("sql",))
    assert "--adopt" in view.reason
    assert view.diff is not None
    assert not plan().publishable
    assert actions(plan("example_a", force=True)) == {"example_a": "refused"}
    assert actions(plan("example_a", adopt=True)) == {"example_a": "replace"}


@pytest.mark.criterio("07-C05")
@pytest.mark.parametrize(
    ("published", "options"),
    [
        ("SELECT 5 AS example_n", {"labels": mark(SQL)}),
        (SQL, {"labels": mark(SQL), "description": "By hand"}),
        (SQL, {"labels": {_views.MARKER_LABEL: "v9-unknown"}}),
    ],
    ids=["sql", "description", "unknown-value"],
)
def test_view_changed_by_hand_needs_force(deploy_bigquery, content_repo, plan, published, options):
    publish(deploy_bigquery, sql=published, **options)
    content_repo.write("example_a", NEW)

    (view,) = plan().views

    assert view.action == "refused"
    for text in ("views diff", "views pull", "--force"):
        assert text in view.reason
    assert actions(plan("example_a", adopt=True)) == {"example_a": "refused"}
    assert actions(plan("example_a", force=True)) == {"example_a": "replace"}


@pytest.mark.criterio("07-C04")
@pytest.mark.criterio("07-C05")
@pytest.mark.criterio("13-C05")
@pytest.mark.parametrize("option", ["adopt", "force", "refresh"])
def test_options_need_names(deploy_bigquery, content_repo, option):
    content_repo.write("example_a", SQL)

    with pytest.raises(DeployOptionError) as raised:
        deploy.plan_views(content_repo.profile(), **{option: True})

    assert str(raised.value) == "--adopt, --force and --refresh need the names of the views"
    assert deploy_bigquery.built == 0


@pytest.mark.criterio("07-C06")
@pytest.mark.parametrize(
    ("published", "text"),
    [
        (FakeObject(type="TABLE"), "TABLE"),
        (FakeObject(type="MATERIALIZED_VIEW"), "MATERIALIZED_VIEW"),
        (FakeObject(view_query=SQL, legacy=True), "legacy"),
    ],
    ids=["table", "materialized", "legacy"],
)
def test_conflict_is_refused_whatever_the_options(
    deploy_bigquery, content_repo, plan, published, text
):
    deploy_bigquery.add(CUSTOM_DATASET, "example_a", published)
    content_repo.write("example_a", SQL)

    (view,) = plan("example_a", adopt=True, force=True).views

    assert view.action == "refused"
    assert text in view.reason


# --- File non validi -------------------------------------------------------------------------


@pytest.mark.criterio("07-C06")
@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("DROP TABLE example_custom.example_b", ("local", "DROP")),
        ("SELEC 1", ("local", "parsed")),
        (f"/* pynteracta-dtm\nnope\n*/\n{SQL}", ("local", "TOML")),
        (f"SELECT 1 AS n FROM {CUSTOM_DATASET}.example_bad", ("local", "cycle")),
        ("SELECT example_old", ("dry_run", REASON)),
    ],
    ids=["write", "syntax", "header", "cycle", "dry-run"],
)
def test_invalid_file_stops_the_plan(deploy_bigquery, content_repo, plan, text, expected):
    step, reason = expected
    deploy_bigquery.dry_runs["example_old"] = refused()
    content_repo.write("example_bad", text)
    content_repo.write("example_good", SQL)

    result = plan()

    bad = by_name(result)["example_bad"]
    assert (bad.action, bad.step) == ("invalid", step)
    assert reason in bad.reason
    assert by_name(result)["example_good"].action == "create"
    assert not result.publishable
    assert plan("example_good").publishable


@pytest.mark.criterio("07-C06")
def test_every_problem_is_in_the_plan(deploy_bigquery, content_repo, plan):
    deploy_bigquery.dry_runs["example_old"] = refused()
    deploy_bigquery.add(CUSTOM_DATASET, "example_table", FakeObject(type="TABLE"))
    publish(deploy_bigquery, "example_unmarked")
    for name, sql in {
        "example_dry": "SELECT example_old",
        "example_local": "DROP TABLE x",
        "example_ok": SQL,
        "example_table": SQL,
        "example_unmarked": NEW,
    }.items():
        content_repo.write(name, sql)

    assert actions(plan()) == {
        "example_dry": "invalid",
        "example_local": "invalid",
        "example_ok": "create",
        "example_table": "refused",
        "example_unmarked": "refused",
    }


@pytest.mark.criterio("07-C06")
def test_invalid_view_to_protect_has_the_refusal_as_a_warning(deploy_bigquery, content_repo, plan):
    deploy_bigquery.dry_runs["example_old"] = refused()
    publish(deploy_bigquery)
    content_repo.write("example_a", "SELECT example_old")

    (view,) = plan().views

    assert (view.action, view.reason) == ("invalid", REASON)
    assert any("--adopt" in warning for warning in view.warnings)


@pytest.mark.criterio("07-C06")
def test_unknown_name_is_an_error_before_any_request(deploy_bigquery, content_repo):
    content_repo.write("example_a", SQL)

    with pytest.raises(UnknownViewError) as raised:
        deploy.plan_views(content_repo.profile(), ["example_a", "missing"])

    assert raised.value.names == ("missing",)
    assert deploy_bigquery.built == 0


@pytest.mark.criterio("07-C22")
@pytest.mark.parametrize("where", [CUSTOM_DATASET, f"{CUSTOM_DATASET}.example_a"])
def test_bigquery_error_while_planning(deploy_bigquery, content_repo, where):
    publish(deploy_bigquery)
    content_repo.write("example_a", SQL)
    deploy_bigquery.errors[where] = api_exceptions.Forbidden("no")

    with pytest.raises(BigQueryError):
        deploy.plan_views(content_repo.profile())

    assert deploy_bigquery.methods()[-1] == "close"


# --- Stima e colonne -------------------------------------------------------------------------


@pytest.mark.criterio("07-C06")
def test_estimate_over_the_cap_does_not_stop_the_plan(deploy_bigquery, content_repo):
    content_repo.write("example_a", SQL)

    result = deploy.plan_views(content_repo.profile(max_bytes_billed=10))

    assert (result.views[0].over_limit, result.publishable) == (True, True)


@pytest.mark.criterio("07-C14")
def test_changed_columns_are_listed(deploy_bigquery, content_repo, plan):
    before = [column("example_old"), column("example_n", "INTEGER"), column("example_same")]
    after = [column("EXAMPLE_SAME"), column("example_n", "STRING"), column("example_new")]
    publish(deploy_bigquery, labels=mark(SQL), columns=before)
    deploy_bigquery.query_result = FakeQuery(columns=after)
    content_repo.write("example_a", NEW)

    result = plan()

    (view,) = result.views
    assert view.columns == deploy.ColumnChanges(
        removed=("example_old",),
        added=("example_new",),
        retyped=(("example_n", "INTEGER", "STRING"),),
    )
    assert (view.action, result.publishable) == ("replace", True)


@pytest.mark.criterio("07-C14")
def test_no_changed_columns(deploy_bigquery, content_repo, plan):
    publish(deploy_bigquery, labels=mark(SQL), columns=deploy_bigquery.query_result.columns)
    content_repo.write("example_a", NEW)
    content_repo.write("example_b", NEW)

    assert [view.columns for view in plan().views] == [None, None]


@pytest.mark.criterio("07-C15")
def test_column_without_a_name_is_invalid(deploy_bigquery, content_repo, plan):
    deploy_bigquery.dry_runs["checked.`f0_`"] = refused("Name f0_ not found inside checked")
    deploy_bigquery.query_result = FakeQuery(columns=[column("f0_")])
    content_repo.write("example_a", "SELECT COUNT(*) FROM example_read.EXAMPLE_TABLE")

    (view,) = plan().views

    assert (view.action, view.step) == ("invalid", "dry_run")
    assert "alias" in view.reason


# --- Contenuto riservato ---------------------------------------------------------------------


@pytest.mark.criterio("07-C19")
def test_plan_does_not_show_its_content_in_repr(content_repo, plan):
    content_repo.write("example_a", f"{HEADER}{SQL}")

    result = plan()

    assert "example_a" in repr(result)
    assert "EXAMPLE_TABLE" not in repr(result)
    assert 'Example"' not in repr(result)
    assert "+Example" not in repr(result)
