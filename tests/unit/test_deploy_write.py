# SPDX-License-Identifier: Apache-2.0
"""Scritture di ``views deploy``: creazione, sostituzione e contrassegno (spec 07)."""

from __future__ import annotations

import unicodedata

import pytest
from bigquery_fakes import CUSTOM_DATASET, FakeObject, FakeQuery, column

from pynteracta_dtm import _views, deploy, views
from pynteracta_dtm._bigquery import WRITE_TIMEOUT
from pynteracta_dtm.exceptions import DeployPlanError

SQL = "SELECT example_id FROM example_read.EXAMPLE_TABLE"
NEW = "SELECT example_id, 1 AS example_n FROM example_read.EXAMPLE_TABLE"
HEADER = '/* pynteracta-dtm\ndescription = "Example"\n*/\n'
LABEL = _views.MARKER_LABEL


def mark(sql, description=None):
    return {LABEL: _views.fingerprint(sql, description)}


def publish(client, name="example_a", sql=SQL, **options):
    return client.add(CUSTOM_DATASET, name, FakeObject(view_query=sql, **options))


def outcomes(report):
    return {view.name: view.outcome for view in report.views}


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


# --- Creare ----------------------------------------------------------------------------------


@pytest.mark.criterio("07-C01")
def test_new_view_is_created_with_sql_description_and_marker(deploy_bigquery, content_repo, run):
    content_repo.write("example_a", f"{HEADER}{SQL};\n")

    report = run()

    assert outcomes(report) == {"example_a": "created"}
    (write,) = deploy_bigquery.writes
    assert write.method == "create_table"
    assert write.resource["view"] == {"query": SQL, "useLegacySql": False}
    assert write.resource["description"] == "Example"
    assert write.resource["labels"] == mark(SQL, "Example")
    assert write.resource["tableReference"]["datasetId"] == CUSTOM_DATASET
    assert [r.outcome for r in views.diff_views(content_repo.profile())] == ["equal"]


@pytest.mark.criterio("07-C01")
def test_second_run_writes_nothing(deploy_bigquery, content_repo, run):
    content_repo.write("example_a", f"{HEADER}{SQL};\n")
    run()
    deploy_bigquery.writes.clear()
    built = deploy_bigquery.built

    report = run()

    assert outcomes(report) == {"example_a": "unchanged"}
    assert deploy_bigquery.writes == []
    assert deploy_bigquery.built == built + 1  # solo il piano


@pytest.mark.criterio("07-C01")
def test_name_with_a_decomposed_accent(deploy_bigquery, content_repo, run):
    content_repo.write(unicodedata.normalize("NFD", "example_città"), SQL)

    assert outcomes(run()) == {"example_città": "created"}
    assert outcomes(run()) == {"example_città": "unchanged"}


# --- Sostituire ------------------------------------------------------------------------------


@pytest.mark.criterio("07-C02")
def test_replaced_view_keeps_everything_else(deploy_bigquery, content_repo, run):
    labels = {**mark(SQL, "Old"), "example_team": "x"}
    published = publish(deploy_bigquery, description="Old", labels=labels)
    etag = published.etag
    content_repo.write("example_a", f"{HEADER}{NEW}")

    report = run()

    assert outcomes(report) == {"example_a": "replaced"}
    (write,) = deploy_bigquery.writes
    assert (write.method, write.etag) == ("update_table", etag)
    assert set(write.fields) == {"view_query", "description", "labels"}
    assert set(write.resource) == {"view", "description", "labels"}
    assert (published.view_query, published.description) == (NEW, "Example")
    assert published.labels == {**mark(NEW, "Example"), "example_team": "x"}


@pytest.mark.criterio("07-C02")
def test_description_that_the_file_does_not_have_is_removed(deploy_bigquery, content_repo, run):
    published = publish(deploy_bigquery, description="Old", labels=mark(SQL, "Old"))
    content_repo.write("example_a", SQL)

    run()

    (write,) = deploy_bigquery.writes
    assert write.resource["description"] is None
    assert (published.view_query, published.description) == (SQL, None)


@pytest.mark.criterio("07-C02")
def test_only_the_description_changes(deploy_bigquery, content_repo, run):
    published = publish(deploy_bigquery, labels=mark(SQL))
    content_repo.write("example_a", f"{HEADER}{SQL}")

    report = run()

    assert report.views[0].changed == ("description",)
    assert (published.view_query, published.description) == (SQL, "Example")


@pytest.mark.criterio("07-C04")
@pytest.mark.criterio("07-C05")
@pytest.mark.parametrize(
    ("labels", "option"), [({}, "adopt"), (mark(NEW), "force")], ids=["adopt", "force"]
)
def test_protected_view_is_replaced_and_marked(deploy_bigquery, content_repo, run, labels, option):
    published = publish(deploy_bigquery, sql="SELECT 5 AS example_n", labels=labels)
    content_repo.write("example_a", NEW)

    assert outcomes(run("example_a", **{option: True})) == {"example_a": "replaced"}
    assert (published.view_query, published.labels) == (NEW, mark(NEW))
    assert outcomes(run()) == {"example_a": "unchanged"}


# --- Contrassegnare --------------------------------------------------------------------------


@pytest.mark.criterio("07-C03")
@pytest.mark.parametrize(
    ("sql", "labels"),
    [(SQL, {"example_team": "x"}), (SQL, mark(NEW)), (f"/* pynteracta-dtm\n*/\n{SQL}", {})],
    ids=["unmarked", "stale", "pasted-header"],
)
def test_equal_view_gets_only_the_marker(deploy_bigquery, content_repo, run, sql, labels):
    published = publish(deploy_bigquery, sql=sql, labels=labels)
    content_repo.write("example_a", SQL)

    assert outcomes(run()) == {"example_a": "marked"}

    (write,) = deploy_bigquery.writes
    assert (write.fields, set(write.resource)) == (("labels",), {"labels"})
    assert published.view_query == sql
    assert published.labels == {**labels, **mark(SQL)}
    assert outcomes(run()) == {"example_a": "unchanged"}


@pytest.mark.criterio("07-C03")
def test_nothing_to_publish(deploy_bigquery, run):
    report = run()

    assert (report.views, report.downstream, report.warnings) == ((), (), ())
    assert deploy_bigquery.built == 1


# --- Piano -----------------------------------------------------------------------------------


@pytest.mark.criterio("07-C09")
def test_the_content_of_the_plan_is_published_even_if_the_file_changes(
    deploy_bigquery, content_repo
):
    content_repo.write("example_a", SQL)
    profile = content_repo.profile()
    plan = deploy.plan_views(profile)
    content_repo.write("example_a", "SELECT 2 AS example_changed")

    deploy.deploy_views(profile, plan)

    assert deploy_bigquery.datasets[CUSTOM_DATASET]["example_a"].view_query == SQL


@pytest.mark.criterio("07-C21")
@pytest.mark.parametrize("kind", ["invalid", "refused", "other-dataset"])
def test_plan_that_cannot_be_published(deploy_bigquery, content_repo, kind):
    content_repo.write("example_a", "DROP TABLE x" if kind == "invalid" else SQL)
    if kind == "refused":
        deploy_bigquery.add(CUSTOM_DATASET, "example_a", FakeObject(type="TABLE"))
    plan = deploy.plan_views(content_repo.profile())
    calls = len(deploy_bigquery.calls)
    other = {"custom_dataset": "example_other"} if kind == "other-dataset" else {}

    with pytest.raises(DeployPlanError):
        deploy.deploy_views(content_repo.profile(**other), plan)

    assert (deploy_bigquery.built, len(deploy_bigquery.calls)) == (1, calls)


@pytest.mark.criterio("07-C14")
def test_changed_columns_stay_in_the_report(deploy_bigquery, content_repo, run):
    publish(deploy_bigquery, labels=mark(SQL), columns=[column("example_old")])
    deploy_bigquery.query_result = FakeQuery(columns=[column("example_new")])
    content_repo.write("example_a", NEW)

    assert run().views[0].columns == deploy.ColumnChanges(("example_old",), ("example_new",))
