# SPDX-License-Identifier: Apache-2.0
"""Dipendenze tra le viste nel controllo: viste toccate, avvisi e cicli (spec 06)."""

from __future__ import annotations

import pytest
from bigquery_fakes import CUSTOM_DATASET, PROJECT, READ_DATASET, FakeObject, FakeQuery
from google.api_core import exceptions as api_exceptions

from pynteracta_dtm import views

A = f"SELECT 'A' AS example_n FROM {CUSTOM_DATASET}.example_b"
B = f"SELECT 'B' AS example_n FROM `{PROJECT}.{CUSTOM_DATASET}.example_c`"
C = f"SELECT example_old FROM {READ_DATASET}.EXAMPLE_TABLE"


def by_name(results):
    return {result.name: result for result in results}


def publish(client, name, sql, **options):
    client.add(CUSTOM_DATASET, name, FakeObject(view_query=sql, **options))


def sent(client):
    return [call.target for call in client.calls if call.method == "dry_run"]


@pytest.fixture
def chain(views_bigquery, content_repo):
    """A usa B, B usa C: file uguali alle viste pubblicate, C rifiutata da BigQuery."""
    for name, sql in (("example_a", A), ("example_b", B), ("example_c", C)):
        content_repo.write(name, sql)
        publish(views_bigquery, name, sql)
    views_bigquery.dry_runs["example_old"] = FakeQuery(
        dry_run_error=api_exceptions.BadRequest("Unrecognized name: example_old")
    )
    return views_bigquery


@pytest.mark.criterio("06-C09")
def test_views_touched_by_an_invalid_one(chain, content_repo):
    results = by_name(views.check_views(content_repo.profile()))

    assert {n: (r.outcome, r.depends_on, r.affected_by) for n, r in results.items()} == {
        "example_a": ("valid", ("example_b",), ("example_c",)),
        "example_b": ("valid", ("example_c",), ("example_c",)),
        "example_c": ("invalid", (), ()),
    }
    assert all(r.warnings == () for r in results.values())


@pytest.mark.criterio("06-C09")
def test_named_view_checks_what_it_depends_on_without_listing_it(chain, content_repo):
    content_repo.write("example_other", "SELECT 'other' AS example_n")

    (result,) = views.check_views(content_repo.profile(), ["example_a"])

    assert (result.name, result.outcome, result.affected_by) == (
        "example_a",
        "valid",
        ("example_c",),
    )
    assert sorted(sent(chain)) == sorted([A, B, C])


@pytest.mark.criterio("06-C09")
def test_locally_invalid_dependency_touches_the_others(chain, content_repo):
    content_repo.write("example_c", "DROP VIEW example_custom.example_c")

    results = by_name(views.check_views(content_repo.profile()))

    assert results["example_c"].step == "local"
    assert results["example_a"].affected_by == ("example_c",)


@pytest.mark.criterio("06-C09")
def test_only_views_of_the_custom_dataset_are_dependencies(views_bigquery, content_repo):
    publish(views_bigquery, "example_unmanaged", "SELECT 1")
    views_bigquery.add(CUSTOM_DATASET, "example_table", FakeObject(type="TABLE"))
    content_repo.write("example_b", "SELECT 2 AS example_n")
    publish(views_bigquery, "example_b", "SELECT 2 AS example_n")
    content_repo.write(
        "example_a",
        f"SELECT 1 FROM {CUSTOM_DATASET}.example_unmanaged, {CUSTOM_DATASET}.example_table, "
        f"{CUSTOM_DATASET}.missing, {CUSTOM_DATASET}.INFORMATION_SCHEMA.VIEWS, "
        f"{READ_DATASET}.example_b, `other-project.{CUSTOM_DATASET}.example_b`",
    )

    result = by_name(views.check_views(content_repo.profile()))["example_a"]

    assert result.depends_on == ("example_unmanaged",)
    assert result.warnings == ()


@pytest.mark.criterio("06-C09")
@pytest.mark.parametrize(
    ("published", "warning"),
    [("SELECT 'old B' AS example_n", "differs"), (None, "not published")],
    ids=["different", "missing"],
)
def test_warning_when_the_dependency_is_not_as_published(
    views_bigquery, content_repo, published, warning
):
    content_repo.write("example_a", A)
    content_repo.write("example_b", "SELECT 'B' AS example_n")
    content_repo.write("example_top", f"SELECT 'top' FROM {CUSTOM_DATASET}.example_a")
    publish(views_bigquery, "example_a", A)
    if published is not None:
        publish(views_bigquery, "example_b", published)

    results = by_name(views.check_views(content_repo.profile()))

    for name in ("example_a", "example_top"):
        (text,) = results[name].warnings
        assert "example_b" in text
        assert warning in text
    assert results["example_b"].warnings == ()


@pytest.mark.criterio("06-C09")
def test_invisible_differences_and_descriptions_give_no_warning(views_bigquery, content_repo):
    content_repo.write("example_a", A)
    content_repo.write(
        "example_b", '/* pynteracta-dtm\ndescription = "New"\n*/\nSELECT 1 AS example_n  \n\n'
    )
    publish(views_bigquery, "example_b", "SELECT 1 AS example_n", description="Old")

    assert by_name(views.check_views(content_repo.profile()))["example_a"].warnings == ()


def link(*targets):
    return "SELECT 1 FROM " + ", ".join(f"{CUSTOM_DATASET}.{name}" for name in targets)


@pytest.mark.criterio("06-C09")
@pytest.mark.parametrize(
    ("files", "cycle"),
    [
        ({"v1": ["v2"], "v2": ["v1"], "v0": ["v1"]}, {"v1", "v2"}),
        ({"v1": ["v2"], "v2": ["v3"], "v3": ["v1"], "v0": ["v1"]}, {"v1", "v2", "v3"}),
        ({"v1": ["v1"], "v0": ["v1"]}, {"v1"}),
        (
            {"v1": ["v2"], "v2": ["v1"], "v3": ["v4", "v1"], "v4": ["v3"], "v0": ["v3"]},
            {"v1", "v2", "v3", "v4"},
        ),
    ],
    ids=["two", "three", "self", "two-cycles"],
)
def test_views_in_a_cycle_are_invalid(views_bigquery, content_repo, files, cycle):
    for name, targets in files.items():
        content_repo.write(name, link(*targets))

    results = by_name(views.check_views(content_repo.profile()))

    assert {n for n, r in results.items() if r.outcome == "invalid"} == cycle
    assert all(results[name].step == "local" for name in cycle)
    assert all("cycle" in results[name].reason for name in cycle)
    assert set(results["v0"].affected_by) == cycle
    assert sent(views_bigquery) == [link(*files["v0"])]


@pytest.mark.criterio("06-C09")
def test_cycle_reason_names_only_its_own_views(views_bigquery, content_repo):
    for name, targets in {"v1": ["v2"], "v2": ["v1"], "v3": ["v3", "v1"]}.items():
        content_repo.write(name, link(*targets))

    results = by_name(views.check_views(content_repo.profile()))

    assert results["v1"].reason.endswith("v1, v2")
    assert results["v3"].reason.endswith("v3")
    assert "v1" not in results["v3"].reason


# --- Viste pubblicate ------------------------------------------------------------------------


@pytest.mark.criterio("06-C09")
@pytest.mark.criterio("06-C08")
def test_published_views_touched_by_an_invalid_one(chain, content_repo):
    chain.dry_runs = {"`example_c`": chain.dry_runs["example_old"]}

    (result,) = views.check_views(content_repo.profile(), ["example_a"], published=True)

    assert (result.depends_on, result.affected_by) == (("example_b",), ("example_c",))
    assert result.warnings == ()
    assert len(sent(chain)) == len("ABC")


@pytest.mark.criterio("06-C09")
def test_published_sql_that_cannot_be_parsed_is_still_checked(views_bigquery, content_repo):
    publish(views_bigquery, "example_a", "SELECT FROM WHERE (")

    (result,) = views.check_views(content_repo.profile(), published=True)

    assert (result.outcome, result.depends_on) == ("valid", ())
    assert "dependencies" in result.warnings[0]


@pytest.mark.criterio("06-C09")
def test_header_in_the_published_sql_does_not_hide_dependencies(views_bigquery, content_repo):
    publish(views_bigquery, "example_a", f'/* pynteracta-dtm\ndescription = "x"\n*/\n{A};')
    publish(views_bigquery, "example_b", "SELECT 1")

    results = by_name(views.check_views(content_repo.profile(), published=True))

    assert results["example_a"].depends_on == ("example_b",)


# --- Attraverso viste pubblicate senza file --------------------------------------------------


@pytest.mark.criterio("06-C09")
@pytest.mark.parametrize("names", [(), ("example_a",)], ids=["all", "named"])
def test_dependencies_go_through_published_views_without_a_file(
    views_bigquery, content_repo, names
):
    content_repo.write("example_a", f"SELECT 1 FROM {CUSTOM_DATASET}.unmanaged_1")
    publish(views_bigquery, "unmanaged_1", f"SELECT 1 FROM {CUSTOM_DATASET}.unmanaged_2")
    publish(views_bigquery, "unmanaged_2", f"SELECT 1 FROM {CUSTOM_DATASET}.example_c")
    publish(views_bigquery, "example_c", "SELECT 1")
    content_repo.write("example_c", "DROP TABLE x")

    result = by_name(views.check_views(content_repo.profile(), names))["example_a"]

    assert (result.outcome, result.depends_on) == ("valid", ("unmanaged_1",))
    assert result.affected_by == ("example_c",)

    content_repo.write("example_c", "SELECT 2")

    result = by_name(views.check_views(content_repo.profile(), names))["example_a"]

    assert result.affected_by == ()
    (warning,) = result.warnings
    assert "'example_c'" in warning
    assert "differs" in warning


@pytest.mark.criterio("06-C09")
def test_published_views_that_depend_on_each_other_do_not_loop(views_bigquery, content_repo):
    content_repo.write("example_a", link("unmanaged_1"))
    publish(views_bigquery, "unmanaged_1", link("unmanaged_2"))
    publish(views_bigquery, "unmanaged_2", link("unmanaged_1", "example_a"))
    publish(views_bigquery, "example_a", link("unmanaged_1"))

    (result,) = views.check_views(content_repo.profile())

    assert (result.outcome, result.affected_by, result.warnings) == ("valid", (), ())


@pytest.mark.criterio("06-C09")
def test_unmanaged_view_that_cannot_be_parsed_gives_a_warning(views_bigquery, content_repo):
    content_repo.write("example_a", link("unmanaged_1"))
    publish(views_bigquery, "unmanaged_1", "SELECT FROM WHERE (")

    (result,) = views.check_views(content_repo.profile())

    assert result.outcome == "valid"
    (warning,) = result.warnings
    assert "'unmanaged_1'" in warning
    assert "dependencies" in warning


@pytest.mark.criterio("06-C09")
def test_a_chain_through_files_and_published_views_is_followed_to_the_end(
    views_bigquery, content_repo
):
    """File → vista senza file → file → file non valido, con la sola prima vista nominata."""
    content_repo.write("example_a", link("unmanaged_1"))
    publish(views_bigquery, "unmanaged_1", link("example_c"))
    content_repo.write("example_c", link("example_d"))
    content_repo.write("example_d", "DROP TABLE x")
    content_repo.write("example_other", link("unmanaged_2"))
    publish(views_bigquery, "unmanaged_2", "SELECT 1")

    (result,) = views.check_views(content_repo.profile(), ["example_a"])

    assert result.affected_by == ("example_d",)
    # Ciò che le viste nominate non usano non si legge nemmeno.
    assert not any("unmanaged_2" in str(call.target) for call in views_bigquery.calls)
