# SPDX-License-Identifier: Apache-2.0
"""Nomi pubblicati con le lettere accentate scomposte: una vista, un solo nome (spec 06)."""

from __future__ import annotations

import unicodedata

import pytest
from bigquery_fakes import CUSTOM_DATASET, PROJECT, FakeObject

from pynteracta_dtm import views

NAME = "example_attività"
RAW = unicodedata.normalize("NFD", NAME)
SQL = "SELECT 1 AS example_n"


@pytest.fixture
def published(views_bigquery):
    assert RAW != NAME
    views_bigquery.add(CUSTOM_DATASET, RAW, FakeObject(view_query=SQL))
    return views_bigquery


def outcomes(results):
    return [(result.name, result.outcome) for result in results]


@pytest.mark.criterio("06-C03")
@pytest.mark.criterio("06-C10")
@pytest.mark.usefixtures("published")
def test_a_decomposed_name_is_matched_to_its_file(content_repo):
    profile = content_repo.profile()

    assert outcomes(views.pull_views(profile)) == [(NAME, "written")]
    assert outcomes(views.pull_views(profile)) == [(NAME, "unchanged")]
    assert outcomes(views.diff_views(profile)) == [(NAME, "equal")]


@pytest.mark.criterio("06-C03")
@pytest.mark.parametrize("name", [NAME, RAW], ids=["composed", "decomposed"])
@pytest.mark.usefixtures("published")
def test_both_forms_can_be_given(content_repo, name):
    profile = content_repo.profile()

    assert outcomes(views.pull_views(profile, [name])) == [(NAME, "written")]
    assert outcomes(views.diff_views(profile, [name])) == [(NAME, "equal")]
    assert outcomes(views.check_views(profile, [name], published=True)) == [(NAME, "valid")]


@pytest.mark.criterio("06-C08")
def test_bigquery_receives_the_name_it_published(published, content_repo):
    views.check_views(content_repo.profile(), published=True)

    (sql,) = [call.target for call in published.calls if call.method == "dry_run"]
    assert sql == f"SELECT * FROM `{PROJECT}`.`{CUSTOM_DATASET}`.`{RAW}`"


@pytest.mark.criterio("06-C08")
def test_two_published_names_that_differ_only_in_form_are_both_kept(published, content_repo):
    published.add(CUSTOM_DATASET, NAME, FakeObject(view_query=SQL))

    results = views.check_views(content_repo.profile(), published=True)

    assert sorted(outcomes(results)) == sorted([(NAME, "valid"), (RAW, "valid")])
