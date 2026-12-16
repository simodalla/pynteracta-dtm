# SPDX-License-Identifier: Apache-2.0
"""Le viste come file da Python e il JSON della CLI (spec 06)."""

from __future__ import annotations

import json

import pytest
from bigquery_fakes import CUSTOM_DATASET, FakeObject

from pynteracta_dtm import views

SQL = "SELECT example_id FROM example_read.EXAMPLE_TABLE"
KEYS = {
    "pull": ["name", "outcome", "reason"],
    "check": [
        "name",
        "outcome",
        "step",
        "reason",
        "estimated_bytes",
        "over_limit",
        "depends_on",
        "affected_by",
        "warnings",
    ],
    "diff": ["name", "outcome", "changed", "reason", "diff"],
}


@pytest.fixture
def repo(views_bigquery, content_repo):
    """Due viste pubblicate, una diversa dal file e usata dall'altra."""
    sql = f"SELECT 1 FROM {CUSTOM_DATASET}.example_b"
    views_bigquery.add(CUSTOM_DATASET, "example_a", FakeObject(view_query=sql))
    views_bigquery.add(CUSTOM_DATASET, "example_b", FakeObject(view_query=SQL))
    content_repo.write("example_a", sql)
    content_repo.write("example_b", "SELECT 2 AS example_id")
    return content_repo


@pytest.mark.criterio("06-C15")
@pytest.mark.criterio("06-C16")
@pytest.mark.parametrize(
    ("command", "function"),
    [
        (["pull"], views.pull_views),
        (["check"], views.check_views),
        (["check", "--published"], lambda p: views.check_views(p, published=True)),
        (["diff"], views.diff_views),
    ],
    ids=["pull", "check", "published", "diff"],
)
def test_json_of_the_cli_is_the_result_of_the_library(repo, command, function):
    result = repo.run("views", *command, output="json")

    shown = json.loads(result.stdout)
    assert shown == [views.to_json(item) for item in function(repo.profile())]
    assert [item["name"] for item in shown] == ["example_a", "example_b"]
    assert all(list(item) == KEYS[command[0]] for item in shown)
