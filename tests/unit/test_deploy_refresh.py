# SPDX-License-Identifier: Apache-2.0
"""Colonne non aggiornate in ``views deploy``: avviso nel piano e ``--refresh`` (spec 13).

Una vista ha le colonne non aggiornate quando il suo SQL è uguale a quello del file e BigQuery ne
riporta colonne che non sono più quelle che la vista restituisce. Qui le colonne riportate sono
``OLD`` e quelle della prova a secco ``NEW``.
"""

from __future__ import annotations

import pytest
from bigquery_fakes import CUSTOM_DATASET, FakeObject, FakeQuery, column
from google.api_core import exceptions as api_exceptions

from pynteracta_dtm import _views, deploy, views
from pynteracta_dtm._bigquery import WRITE_TIMEOUT
from pynteracta_dtm.config import DEFAULT_MAX_BYTES_BILLED
from pynteracta_dtm.content import same_text
from pynteracta_dtm.exceptions import BigQueryError, DeployStoppedError

SQL = "SELECT example_id FROM example_read.EXAMPLE_TABLE"
HEADER = '/* pynteracta-dtm\ndescription = "Example"\n*/\n'
LABEL = _views.MARKER_LABEL
OLD = [column("example_old")]
NEW = [column("example_new")]
CHANGES = deploy.ColumnChanges(removed=("example_old",), added=("example_new",))
STALE = (
    "BigQuery still lists the old columns of the published view, which already returns the new "
    "ones: removed 'example_old'; added 'example_new'. To update them: views deploy --refresh "
)
NOT_COMPARED = (
    "its columns could not be compared with those that BigQuery lists: check it with 'views check'"
)
ADOPT = (
    "only its mark is written, because it was not published by pynteracta-dtm: to update its "
    "columns give its name with --adopt too"
)
FORCE = (
    "only its mark is written, because it was changed by hand after the last deploy: to update "
    "its columns give its name with --force too"
)
OTHER = "SELECT example_id, 1 AS example_n FROM example_read.EXAMPLE_TABLE"
STILL = (
    "BigQuery did not update its columns after the write: save the view again from the BigQuery "
    "console"
)
NOT_CHECKED = "its columns were not checked again after the write: check them with 'views check'"
EDITED = {LABEL: _views.fingerprint("SELECT 5 AS example_n", None)}


def mark(sql=SQL, description=None):
    return {LABEL: _views.fingerprint(sql, description)}


def refused(message="Unrecognized name: example_old at [1:8]", reason="invalidQuery"):
    error = api_exceptions.BadRequest(message, errors=[{"reason": reason, "message": message}])
    return FakeQuery(dry_run_error=error)


def dry_runs(client):
    return [call for call in client.calls if call.method == "dry_run"]


@pytest.fixture
def stale(deploy_bigquery, content_repo):
    """Pubblica una vista con le colonne ``OLD`` e ne scrive il file; la prova a secco dà ``NEW``.

    Di norma la vista è gestita e il file è uguale a ciò che è pubblicato.
    """

    def _stale(name="example_a", *, sql=SQL, file=None, labels=None, **options):
        if labels is None:
            labels = mark(sql, options.get("description"))
        view = FakeObject(view_query=sql, columns=OLD, labels=labels, **options)
        deploy_bigquery.add(CUSTOM_DATASET, name, view)
        deploy_bigquery.query_result = FakeQuery(columns=NEW)
        content_repo.write(name, sql if file is None else file)
        return view

    return _stale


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


@pytest.fixture
def run(deploy_bigquery, content_repo):
    """Piano e pubblicazione dalla libreria."""

    def _run(*names, **options):
        profile = content_repo.profile()
        report = deploy.deploy_views(profile, deploy.plan_views(profile, names, **options))
        assert deploy_bigquery.forbidden == []
        assert deploy_bigquery.methods()[-1] == "close"
        assert report.stopped is None
        for write in deploy_bigquery.writes:
            assert (write.retry, write.timeout) == (None, WRITE_TIMEOUT)
        return report

    return _run


# --- Piano senza --refresh -------------------------------------------------------------------


@pytest.mark.criterio("13-C04")
def test_managed_view_with_stale_columns_is_unchanged_with_a_warning(deploy_bigquery, stale, plan):
    stale()

    result = plan()

    (view,) = result.views
    assert (view.action, view.changed, view.diff) == ("unchanged", (), None)
    assert (view.columns, view.stale_schema) == (CHANGES, True)
    assert view.warnings == (f"{STALE}example_a",)
    assert (view.estimated_bytes, view.over_limit) == (None, False)
    assert (result.publishable, result.empty) == (True, True)


@pytest.mark.criterio("13-C04")
def test_nothing_is_written_for_a_view_with_stale_columns(deploy_bigquery, stale, run):
    stale()

    report = run()

    (view,) = report.views
    assert (view.action, view.outcome) == ("unchanged", "unchanged")
    assert (view.columns, view.stale_schema) == (CHANGES, True)
    assert view.warnings == (f"{STALE}example_a",)
    assert deploy_bigquery.writes == []


@pytest.mark.criterio("13-C04")
@pytest.mark.parametrize("labels", [{}, {"other": "x"}, EDITED], ids=["none", "other", "edited"])
def test_view_to_mark_with_stale_columns_has_the_same_warning(
    deploy_bigquery, stale, plan, run, labels
):
    stale(labels=labels)

    (view,) = plan().views
    assert (view.action, view.columns, view.stale_schema) == ("mark", CHANGES, True)
    assert view.warnings == (f"{STALE}example_a",)

    (done,) = run().views
    assert (done.outcome, done.stale_schema, done.warnings) == ("marked", True, view.warnings)
    (write,) = deploy_bigquery.writes
    assert write.fields == ("labels",)


@pytest.mark.criterio("13-C18")
def test_only_the_description_differs_without_refresh(deploy_bigquery, stale, plan, run):
    stale(description="Old", file=HEADER + SQL)

    (view,) = plan().views
    assert (view.action, view.changed) == ("replace", ("description",))
    assert (view.columns, view.stale_schema) == (CHANGES, True)
    assert view.warnings == (f"{STALE}example_a",)

    (done,) = run().views
    assert (done.outcome, done.stale_schema, done.warnings) == ("replaced", True, view.warnings)
    (write,) = deploy_bigquery.writes
    assert write.resource["description"] == "Example"


@pytest.mark.criterio("13-C18")
def test_refused_view_whose_description_differs_keeps_the_warning(stale, plan):
    stale(description="Old", file=HEADER + SQL, labels={})

    (view,) = plan().views

    assert (view.action, view.stale_schema) == ("refused", True)
    assert "--adopt" in view.reason
    assert view.warnings == (f"{STALE}example_a",)


@pytest.mark.criterio("13-C04")
def test_changed_sql_has_no_warning_about_stale_columns(stale, plan):
    stale(file=OTHER)

    (view,) = plan().views

    assert (view.action, view.columns, view.stale_schema) == ("replace", CHANGES, False)
    assert view.warnings == ()


@pytest.mark.criterio("13-C04")
@pytest.mark.parametrize(
    "after",
    [
        [column("example_old")],
        [column("EXAMPLE_OLD")],
        [column("example_b", "INT64"), column("example_old")],
    ],
    ids=["same", "case", "order-and-synonym"],
)
def test_equal_columns_are_not_a_warning(deploy_bigquery, stale, plan, after):
    stale().columns = [column("example_old"), column("example_b", "INTEGER")][: len(after)]
    deploy_bigquery.query_result = FakeQuery(columns=after)

    (view,) = plan().views

    assert (view.action, view.columns, view.stale_schema, view.warnings) == (
        "unchanged",
        None,
        False,
        (),
    )


# --- Colonne non confrontabili ---------------------------------------------------------------


@pytest.mark.criterio("13-C19")
@pytest.mark.parametrize("labels", [None, {}], ids=["managed", "unmarked"])
@pytest.mark.parametrize(
    "tried",
    [refused(), refused("limit", "bytesBilledLimitExceeded"), FakeQuery(columns=[])],
    ids=["refused", "over-the-cap", "no-columns"],
)
def test_columns_that_cannot_be_compared_are_a_warning(deploy_bigquery, stale, plan, labels, tried):
    stale(labels=labels)
    deploy_bigquery.query_result = tried

    result = plan()

    (view,) = result.views
    assert view.action == ("unchanged" if labels is None else "mark")
    assert (view.columns, view.stale_schema, view.warnings) == (None, False, (NOT_COMPARED,))
    assert (view.step, view.reason, view.over_limit) == (None, None, False)
    assert result.publishable


@pytest.mark.criterio("13-C19")
def test_equal_file_that_is_not_valid_locally_is_not_tried(deploy_bigquery, stale, plan):
    stale(sql="SELECT FROM WHERE (")

    result = plan()

    (view,) = result.views
    assert (view.action, view.warnings) == ("unchanged", (NOT_COMPARED,))
    assert (view.columns, view.stale_schema) == (None, False)
    assert (result.publishable, result.empty) == (True, True)
    assert dry_runs(deploy_bigquery) == []


@pytest.mark.criterio("13-C19")
def test_estimate_over_the_cap_with_columns_is_compared(deploy_bigquery, stale, content_repo):
    stale()

    result = deploy.plan_views(content_repo.profile(max_bytes_billed=10))

    (view,) = result.views
    assert (view.action, view.stale_schema) == ("unchanged", True)
    assert (view.estimated_bytes, view.over_limit) == (None, False)


@pytest.mark.criterio("13-C19")
def test_other_errors_of_the_dry_run_are_errors(deploy_bigquery, stale, content_repo):
    stale()
    deploy_bigquery.query_result = FakeQuery(dry_run_error=api_exceptions.ServiceUnavailable("no"))

    with pytest.raises(BigQueryError, match="example_a"):
        deploy.plan_views(content_repo.profile())

    assert deploy_bigquery.methods()[-1] == "close"
    assert deploy_bigquery.writes == []


@pytest.mark.criterio("13-C19")
def test_every_equal_view_is_tried_once_with_the_cap(deploy_bigquery, stale, plan):
    stale("example_a")
    stale("example_b", labels={})

    plan()

    tried = dry_runs(deploy_bigquery)
    assert len(tried) == 2  # noqa: PLR2004
    for call in tried:
        assert call.config.dry_run is True
        assert call.config.maximum_bytes_billed == DEFAULT_MAX_BYTES_BILLED
        assert call.config.destination is None


# --- Piano con --refresh ---------------------------------------------------------------------


def actions(plan):
    return {view.name: view.action for view in plan.views}


@pytest.mark.criterio("13-C06")
def test_managed_view_with_stale_columns_is_to_be_refreshed(deploy_bigquery, stale, plan):
    stale()

    result = plan("example_a", refresh=True)

    (view,) = result.views
    assert (view.action, view.changed, view.diff) == ("refresh", (), None)
    assert (view.columns, view.stale_schema, view.warnings) == (CHANGES, True, ())
    assert (view.step, view.reason, view.recheck) == (None, None, False)
    assert (result.publishable, result.empty) == (True, False)
    assert result.downstream == ()


@pytest.mark.criterio("13-C07")
@pytest.mark.parametrize(
    "after",
    [[column("example_old")], [column("EXAMPLE_OLD")]],
    ids=["same", "case"],
)
def test_view_with_fresh_columns_is_unchanged_with_refresh(
    deploy_bigquery, stale, plan, run, after
):
    stale()
    deploy_bigquery.query_result = FakeQuery(columns=after)

    result = plan("example_a", refresh=True)

    (view,) = result.views
    assert (view.action, view.columns, view.stale_schema, view.warnings) == (
        "unchanged",
        None,
        False,
        (),
    )
    assert result.empty
    (done,) = run("example_a", refresh=True).views
    assert done.outcome == "unchanged"
    assert deploy_bigquery.writes == []


@pytest.mark.criterio("13-C07")
def test_order_of_the_columns_does_not_count_with_refresh(deploy_bigquery, stale, plan):
    stale().columns = [column("example_old"), column("example_b", "INTEGER")]
    deploy_bigquery.query_result = FakeQuery(
        columns=[column("example_b", "INT64"), column("example_old")]
    )

    assert actions(plan("example_a", refresh=True)) == {"example_a": "unchanged"}


@pytest.mark.criterio("13-C07")
def test_view_only_to_mark_with_fresh_columns_is_marked_with_refresh(deploy_bigquery, stale, plan):
    stale(labels={})
    deploy_bigquery.query_result = FakeQuery(columns=OLD)

    (view,) = plan("example_a", refresh=True).views

    assert (view.action, view.stale_schema, view.warnings) == ("mark", False, ())


@pytest.mark.criterio("13-C08")
@pytest.mark.parametrize(
    ("labels", "options", "expected"),
    [
        (None, {}, "replace"),
        ({}, {}, "refused"),
        ({}, {"adopt": True}, "replace"),
        (EDITED, {}, "refused"),
        (EDITED, {"force": True}, "replace"),
    ],
    ids=["managed", "unmarked", "adopted", "edited", "forced"],
)
def test_changed_sql_is_planned_as_without_refresh(stale, plan, labels, options, expected):
    stale(labels=labels, file=OTHER)

    (without,) = plan("example_a", **options).views
    (view,) = plan("example_a", refresh=True, **options).views

    assert view == without
    assert (view.action, view.changed, view.stale_schema) == (expected, ("sql",), False)
    assert view.columns == CHANGES


@pytest.mark.criterio("13-C08")
def test_changed_sql_that_bigquery_refuses_is_invalid_with_refresh(deploy_bigquery, stale, plan):
    stale(file=OTHER)
    deploy_bigquery.query_result = refused()

    result = plan("example_a", refresh=True)

    (view,) = result.views
    assert (view.action, view.step) == ("invalid", "dry_run")
    assert not result.publishable


@pytest.mark.criterio("13-C08")
def test_unpublished_view_is_created_with_refresh(content_repo, plan):
    content_repo.write("example_a", SQL)

    (view,) = plan("example_a", refresh=True).views

    assert (view.action, view.columns, view.stale_schema) == ("create", None, False)


@pytest.mark.criterio("13-C08")
@pytest.mark.parametrize(
    "published",
    [FakeObject(type="TABLE"), FakeObject(type="MATERIALIZED_VIEW"), FakeObject(legacy=True)],
    ids=["table", "materialized", "legacy"],
)
def test_conflict_is_refused_with_refresh(deploy_bigquery, content_repo, plan, published):
    if published.legacy:
        published.view_query, published.columns = SQL, OLD
    deploy_bigquery.add(CUSTOM_DATASET, "example_a", published)
    deploy_bigquery.query_result = FakeQuery(columns=NEW)
    content_repo.write("example_a", SQL)

    result = plan("example_a", refresh=True, adopt=True, force=True)

    (view,) = result.views
    assert (view.action, view.stale_schema) == ("refused", False)
    assert not result.publishable


@pytest.mark.criterio("13-C09")
@pytest.mark.parametrize(
    ("labels", "option", "warning"),
    [({}, "adopt", ADOPT), ({"other": "x"}, "adopt", ADOPT), (EDITED, "force", FORCE)],
    ids=["unmarked", "other-label", "edited"],
)
def test_view_that_is_not_managed_needs_its_option_too(stale, plan, labels, option, warning):
    stale(labels=labels)
    other = "force" if option == "adopt" else "adopt"

    (alone,) = plan("example_a", refresh=True).views
    (wrong,) = plan("example_a", refresh=True, **{other: True}).views
    (both,) = plan("example_a", refresh=True, **{option: True}).views

    assert alone == wrong
    assert (alone.action, alone.columns, alone.stale_schema) == ("mark", CHANGES, True)
    assert alone.warnings == (warning,)
    assert (both.action, both.columns, both.stale_schema) == ("refresh", CHANGES, True)
    assert both.warnings == ()


@pytest.mark.criterio("13-C09")
@pytest.mark.parametrize("option", ["adopt", "force"])
def test_adopt_and_force_alone_do_not_refresh(stale, plan, option):
    stale(labels={} if option == "adopt" else EDITED)

    (view,) = plan("example_a", **{option: True}).views

    assert (view.action, view.stale_schema) == ("mark", True)
    assert view.warnings == (f"{STALE}example_a",)


@pytest.mark.criterio("13-C10")
def test_refresh_is_only_for_the_named_views(deploy_bigquery, stale, plan):
    stale("example_a")
    stale("example_b")
    stale("example_c", labels={})

    result = plan("example_a", refresh=True)

    assert actions(result) == {"example_a": "refresh"}
    assert result.downstream == ()


@pytest.mark.criterio("13-C18")
def test_only_the_description_differs_with_refresh(stale, plan):
    stale(description="Old", file=HEADER + SQL)

    result = plan("example_a", refresh=True)

    (view,) = result.views
    assert (view.action, view.changed) == ("refresh", ("description",))
    assert "-Old" in view.diff.split("\n")
    assert "+Example" in view.diff.split("\n")
    assert (view.columns, view.stale_schema, view.warnings) == (CHANGES, True, ())
    assert (result.publishable, result.empty) == (True, False)


@pytest.mark.criterio("13-C18")
@pytest.mark.parametrize(
    ("labels", "option"), [({}, "adopt"), (EDITED, "force")], ids=["unmarked", "edited"]
)
def test_description_of_a_view_that_is_not_managed_is_refused_as_today(stale, plan, labels, option):
    stale(description="Old", file=HEADER + SQL, labels=labels)

    (alone,) = plan("example_a", refresh=True).views
    (both,) = plan("example_a", refresh=True, **{option: True}).views

    assert (alone.action, alone.stale_schema) == ("refused", True)
    assert f"--{option}" in alone.reason
    assert (both.action, both.changed, both.warnings) == ("refresh", ("description",), ())


@pytest.mark.criterio("13-C18")
def test_description_with_fresh_columns_is_replaced_with_refresh(deploy_bigquery, stale, plan):
    stale(description="Old", file=HEADER + SQL)
    deploy_bigquery.query_result = FakeQuery(columns=OLD)

    (view,) = plan("example_a", refresh=True).views

    assert (view.action, view.columns, view.stale_schema) == ("replace", None, False)


@pytest.mark.criterio("13-C19")
@pytest.mark.parametrize("labels", [None, {}], ids=["managed", "unmarked"])
@pytest.mark.parametrize(
    "tried",
    [refused(), refused("limit", "bytesBilledLimitExceeded"), FakeQuery(columns=[])],
    ids=["refused", "over-the-cap", "no-columns"],
)
def test_columns_that_cannot_be_compared_are_not_refreshed(
    deploy_bigquery, stale, run, labels, tried
):
    stale(labels=labels)
    deploy_bigquery.query_result = tried

    (view,) = run("example_a", refresh=True, adopt=True, force=True).views

    assert view.action == ("unchanged" if labels is None else "mark")
    assert (view.columns, view.stale_schema, view.warnings) == (None, False, (NOT_COMPARED,))
    assert [write.fields for write in deploy_bigquery.writes] == [("labels",)] * (
        labels is not None
    )


@pytest.mark.criterio("13-C19")
def test_equal_file_that_is_not_valid_locally_is_not_refreshed(deploy_bigquery, stale, plan):
    stale(sql="SELECT FROM WHERE (")

    (view,) = plan("example_a", refresh=True).views

    assert (view.action, view.warnings) == ("unchanged", (NOT_COMPARED,))
    assert dry_runs(deploy_bigquery) == []


# --- Scrittura e rilettura -------------------------------------------------------------------


def outcomes(report):
    return {view.name: view.outcome for view in report.views}


def sent(write):
    return write.resource["view"]["query"]


@pytest.mark.criterio("13-C06")
@pytest.mark.parametrize("ending", ["", "\n", " ;\r\n"], ids=["none", "newline", "semicolon"])
def test_refresh_writes_the_view_once_with_another_text(
    deploy_bigquery, content_repo, stale, run, ending
):
    published = stale(file=SQL + ending, labels={**mark(), "example_team": "x"})
    etag = published.etag

    report = run("example_a", refresh=True)

    (view,) = report.views
    assert (view.action, view.outcome, view.stale_schema) == ("refresh", "refreshed", False)
    assert (view.columns, view.warnings) == (CHANGES, ())
    (write,) = deploy_bigquery.writes
    assert (write.method, write.etag) == ("update_table", etag)
    assert set(write.fields) == {"view_query", "description", "labels"}
    assert set(write.resource) == {"view", "description", "labels"}
    # Lo stesso identico testo non farebbe ricalcolare le colonne a BigQuery.
    assert sent(write) != SQL
    assert same_text(sent(write), SQL)
    assert sent(write).startswith(SQL)
    assert published.view_query == sent(write)
    assert published.columns == NEW
    assert published.labels == {**mark(), "example_team": "x"}
    assert published.description is None
    # Dopo la scrittura c'è una sola rilettura, e nient'altro.
    assert deploy_bigquery.methods()[-3:] == ["update_table", "get_table", "close"]
    assert report.downstream == ()


@pytest.mark.criterio("13-C06")
def test_after_a_refresh_the_view_is_equal_and_unchanged(deploy_bigquery, content_repo, stale, run):
    stale()
    run("example_a", refresh=True)
    deploy_bigquery.writes.clear()

    assert [r.outcome for r in views.diff_views(content_repo.profile())] == ["equal"]
    for options in ({}, {"refresh": True}):
        names = ("example_a",) if options else ()
        (view,) = run(*names, **options).views
        assert (view.action, view.outcome) == ("unchanged", "unchanged")
        assert (view.columns, view.stale_schema, view.warnings) == (None, False, ())
    assert deploy_bigquery.writes == []
    (checked,) = views.check_views(content_repo.profile())
    assert (checked.stale_schema, checked.warnings) == (False, ())


@pytest.mark.criterio("13-C06")
def test_second_refresh_sends_the_text_of_the_file_again(deploy_bigquery, stale, run):
    published = stale()
    texts = []
    for columns in (NEW, [column("example_newer")], [column("example_newest")]):
        deploy_bigquery.query_result = FakeQuery(columns=columns)

        assert outcomes(run("example_a", refresh=True)) == {"example_a": "refreshed"}

        assert published.columns == columns
        texts.append(published.view_query)
    # Le due forme si alternano: il testo non cresce.
    assert texts == [f"{SQL} ", SQL, f"{SQL} "]
    assert [sent(write) for write in deploy_bigquery.writes] == texts


@pytest.mark.criterio("13-C06")
def test_pasted_header_is_replaced_by_the_text_of_the_file(deploy_bigquery, stale, run):
    published = stale(sql=f"/* pynteracta-dtm\n*/\n{SQL}", file=SQL, labels=mark())

    assert outcomes(run("example_a", refresh=True)) == {"example_a": "refreshed"}
    assert published.view_query == SQL


@pytest.mark.criterio("13-C06")
def test_views_are_refreshed_in_the_order_of_their_dependencies(deploy_bigquery, stale, run):
    stale("example_a", sql=f"SELECT * FROM {CUSTOM_DATASET}.example_z")
    stale("example_z")

    report = run("example_a", "example_z", refresh=True)

    assert [view.name for view in report.views] == ["example_z", "example_a"]
    assert outcomes(report) == {"example_z": "refreshed", "example_a": "refreshed"}
    assert [write.name for write in deploy_bigquery.writes] == ["example_z", "example_a"]
    # Aggiornare le colonne non cambia ciò che le altre viste vedono: nessuna prova ripetuta
    # prima di scrivere. Alla fine si prova solo la lettura della vista a valle.
    methods = [m for m in deploy_bigquery.methods() if m in {"dry_run", "update_table"}]
    assert methods == ["dry_run", "dry_run", "update_table", "update_table", "dry_run"]
    assert [view.name for view in report.downstream] == ["example_a"]
    assert report.downstream[0].stale_schema is False


@pytest.mark.criterio("13-C09")
@pytest.mark.parametrize(
    ("labels", "warning"),
    [({"example_team": "x"}, ADOPT), (EDITED, FORCE)],
    ids=["unmarked", "edited"],
)
def test_refresh_alone_writes_only_the_mark_of_a_view_that_is_not_managed(
    deploy_bigquery, stale, run, labels, warning
):
    published = stale(labels=labels)

    (view,) = run("example_a", refresh=True).views

    assert (view.action, view.outcome, view.stale_schema) == ("mark", "marked", True)
    assert view.warnings == (warning,)
    (write,) = deploy_bigquery.writes
    assert (write.fields, set(write.resource)) == (("labels",), {"labels"})
    assert (published.view_query, published.columns) == (SQL, OLD)
    assert published.labels == {**labels, **mark()}


@pytest.mark.criterio("13-C09")
@pytest.mark.parametrize(
    ("labels", "option"),
    [({"example_team": "x"}, "adopt"), (EDITED, "force")],
    ids=["adopt", "force"],
)
def test_view_that_is_not_managed_is_refreshed_with_its_option(
    deploy_bigquery, stale, run, labels, option
):
    published = stale(labels=labels)

    (view,) = run("example_a", refresh=True, **{option: True}).views

    assert (view.action, view.outcome, view.stale_schema) == ("refresh", "refreshed", False)
    (write,) = deploy_bigquery.writes
    assert set(write.fields) == {"view_query", "description", "labels"}
    assert (published.view_query, published.columns) == (f"{SQL} ", NEW)
    assert published.labels == {**labels, **mark()}
    assert outcomes(run()) == {"example_a": "unchanged"}


@pytest.mark.criterio("13-C10")
@pytest.mark.parametrize("with_file", [True, False])
def test_stale_view_that_is_not_named_is_not_written(
    deploy_bigquery, content_repo, stale, run, with_file
):
    stale("example_a")
    other = stale("example_b")
    if not with_file:
        (content_repo.views / "example_b.sql").unlink()

    report = run("example_a", refresh=True)

    assert outcomes(report) == {"example_a": "refreshed"}
    assert [write.name for write in deploy_bigquery.writes] == ["example_a"]
    assert (other.view_query, other.columns) == (SQL, OLD)


@pytest.mark.criterio("13-C11")
def test_columns_that_bigquery_does_not_update_give_stale(deploy_bigquery, stale, run):
    kept = stale("example_a")
    stale("example_b")
    deploy_bigquery.keeps_columns.add("example_a")

    report = run("example_a", "example_b", refresh=True)

    assert outcomes(report) == {"example_a": "stale", "example_b": "refreshed"}
    first, second = report.views
    assert (first.action, first.stale_schema, first.columns) == ("refresh", True, CHANGES)
    assert first.warnings == (STILL,)
    assert (second.stale_schema, second.warnings) == (False, ())
    # La scrittura è avvenuta e non si ripete.
    assert [write.name for write in deploy_bigquery.writes] == ["example_a", "example_b"]
    assert (kept.view_query, kept.columns) == (f"{SQL} ", OLD)
    assert (report.stopped, report.downstream_error) == (None, None)


@pytest.mark.criterio("13-C11")
def test_columns_that_changed_again_give_stale(deploy_bigquery, content_repo, stale):
    stale()
    profile = content_repo.profile()
    plan = deploy.plan_views(profile, ["example_a"], refresh=True)
    deploy_bigquery.query_result = FakeQuery(columns=[column("example_other")])

    (view,) = deploy.deploy_views(profile, plan).views

    # BigQuery riporta colonne che non sono quelle della prova del piano.
    assert (view.outcome, view.stale_schema, view.warnings) == ("stale", True, (STILL,))


@pytest.mark.criterio("13-C20")
@pytest.mark.parametrize(
    "error",
    [api_exceptions.ServiceUnavailable("down"), api_exceptions.Forbidden("no"), ConnectionError()],
    ids=["unavailable", "forbidden", "network"],
)
def test_columns_that_cannot_be_read_again_are_a_warning(deploy_bigquery, stale, run, error):
    stale("example_a")
    stale("example_b")
    deploy_bigquery.read_errors_after["example_a"] = error

    report = run("example_a", "example_b", refresh=True)

    first, second = report.views
    assert (first.outcome, first.stale_schema, first.columns) == ("refreshed", None, CHANGES)
    assert first.warnings == (NOT_CHECKED,)
    assert (second.outcome, second.stale_schema, second.warnings) == ("refreshed", False, ())
    assert [write.name for write in deploy_bigquery.writes] == ["example_a", "example_b"]
    assert report.stopped is None


@pytest.mark.criterio("13-C20")
def test_interruption_while_reading_again_does_not_make_the_write_uncertain(
    deploy_bigquery, content_repo, stale
):
    stale("example_a")
    stale("example_b")
    deploy_bigquery.read_errors_after["example_a"] = KeyboardInterrupt()
    profile = content_repo.profile()
    plan = deploy.plan_views(profile, ["example_a", "example_b"], refresh=True)

    with pytest.raises(DeployStoppedError) as raised:
        deploy.deploy_views(profile, plan)

    report = raised.value.report
    assert report.stopped == "interrupted"
    assert outcomes(report) == {"example_a": "refreshed", "example_b": "not_attempted"}
    assert (report.views[0].stale_schema, report.views[0].found) == (None, None)
    assert [write.name for write in deploy_bigquery.writes] == ["example_a"]


@pytest.mark.criterio("13-C18")
def test_refresh_writes_the_description_too(deploy_bigquery, content_repo, stale, run):
    published = stale(description="Old", file=HEADER + SQL)

    (view,) = run("example_a", refresh=True).views

    assert (view.action, view.outcome, view.changed) == ("refresh", "refreshed", ("description",))
    assert (view.stale_schema, view.warnings) == (False, ())
    (write,) = deploy_bigquery.writes
    assert write.resource["description"] == "Example"
    assert (published.view_query, published.description) == (f"{SQL} ", "Example")
    assert (published.columns, published.labels) == (NEW, mark(SQL, "Example"))
    assert [r.outcome for r in views.diff_views(content_repo.profile())] == ["equal"]


# --- Vista da aggiornare che dipende da una sostituita ---------------------------------------


USER = f"SELECT * FROM {CUSTOM_DATASET}.example_base"
NEWER = [column("example_newer")]


@pytest.fixture
def chain(deploy_bigquery, content_repo, stale):
    """``example_user`` legge tutto da ``example_base``, che il piano sostituisce."""
    stale("example_base", file=OTHER)
    stale("example_user", sql=USER)
    return deploy_bigquery


@pytest.mark.criterio("13-C06")
def test_view_to_refresh_is_tried_again_after_the_view_it_uses(chain, content_repo, run):
    chain.dry_runs_after["example_base"] = {"example_base": FakeQuery(columns=NEWER)}

    report = run("example_base", "example_user", refresh=True)

    assert [(v.name, v.action, v.outcome) for v in report.views] == [
        ("example_base", "replace", "replaced"),
        ("example_user", "refresh", "refreshed"),
    ]
    # Le colonne attese sono quelle della prova ripetuta, non quelle del piano.
    assert report.views[1].stale_schema is False
    assert chain.datasets[CUSTOM_DATASET]["example_user"].columns == NEWER
    tried = [call.target for call in dry_runs(chain) if "example_base" in call.target]
    assert tried[:2] == [USER, USER]
    assert [write.name for write in chain.writes] == ["example_base", "example_user"]


@pytest.mark.criterio("13-C06")
def test_view_to_refresh_that_is_refused_after_the_view_it_uses_stops(chain, content_repo):
    chain.dry_runs_after["example_base"] = {"example_base": refused()}
    profile = content_repo.profile()
    plan = deploy.plan_views(profile, ["example_base", "example_user"], refresh=True)

    with pytest.raises(DeployStoppedError) as raised:
        deploy.deploy_views(profile, plan)

    report = raised.value.report
    assert report.stopped == "invalid"
    user = report.views[1]
    assert (user.action, user.outcome, user.step) == ("refresh", "invalid", "dry_run")
    assert "example_old" in user.reason
    assert [write.name for write in chain.writes] == ["example_base"]


@pytest.mark.criterio("13-C20")
def test_view_tried_again_without_columns_is_not_checked_after_the_write(chain, run):
    chain.dry_runs_after["example_base"] = {
        "example_base": refused("limit", "bytesBilledLimitExceeded")
    }

    report = run("example_base", "example_user", refresh=True)

    user = report.views[1]
    assert (user.outcome, user.stale_schema, user.warnings) == ("refreshed", None, (NOT_CHECKED,))
