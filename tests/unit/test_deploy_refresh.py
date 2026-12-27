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

from pynteracta_dtm import _views, deploy
from pynteracta_dtm._bigquery import WRITE_TIMEOUT
from pynteracta_dtm.config import DEFAULT_MAX_BYTES_BILLED
from pynteracta_dtm.exceptions import BigQueryError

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
@pytest.mark.parametrize(
    "labels", [{}, {"other": "x"}, mark("SELECT 5 AS example_n")], ids=["none", "other", "edited"]
)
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
    stale(file="SELECT example_id, 1 AS example_n FROM example_read.EXAMPLE_TABLE")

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
