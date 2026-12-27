# SPDX-License-Identifier: Apache-2.0
"""Le viste come file da Python e il JSON della CLI (spec 06)."""

from __future__ import annotations

import json

import pytest
from bigquery_fakes import CUSTOM_DATASET, FakeObject

from pynteracta_dtm import content, views
from pynteracta_dtm.exceptions import DtmError, UnknownViewError
from pynteracta_dtm.logging import configure_logging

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
        "columns",
        "stale_schema",
        "warnings",
    ],
    "diff": ["name", "outcome", "changed", "reason", "diff", "edited"],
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


@pytest.mark.criterio("13-C03")
@pytest.mark.parametrize(
    "command", [["check"], ["check", "--published"]], ids=["files", "published"]
)
def test_json_of_check_has_these_keys_and_values(repo, command):
    result = repo.run("views", *command, "example_b", output="json")
    stale = None if "--published" in command else False

    (shown,) = json.loads(result.stdout)
    assert list(shown.items()) == [
        ("name", "example_b"),
        ("outcome", "valid"),
        ("step", None),
        ("reason", None),
        ("estimated_bytes", 1000),
        ("over_limit", False),
        ("depends_on", []),
        ("affected_by", []),
        ("columns", None),
        ("stale_schema", stale),
        ("warnings", []),
    ]


@pytest.mark.criterio("06-C16")
def test_library_never_prints(repo, capsys):
    configure_logging("debug")
    profile = repo.profile()

    content.init_content(profile)
    content.guide_text()
    content.read_view_file(repo.views / "example_a.sql")
    views.pull_views(profile, force=True)
    views.check_views(profile)
    views.check_views(profile, published=True)
    views.diff_views(profile)

    assert capsys.readouterr().out == ""


@pytest.mark.criterio("06-C16")
def test_unknown_names_are_errors_and_other_outcomes_are_not(repo):
    profile = repo.profile()
    repo.write("example_bad", "DROP TABLE x")
    calls = [
        views.pull_views,
        views.check_views,
        lambda p, names: views.check_views(p, names, published=True),
        views.diff_views,
    ]

    for call in calls:
        with pytest.raises(DtmError) as raised:
            call(profile, ["missing"])
        assert isinstance(raised.value, UnknownViewError)
    assert "invalid" in {r.outcome for r in views.check_views(profile)}
    assert {"different", "conflict"} <= {r.outcome for r in views.diff_views(profile)}


@pytest.mark.criterio("06-C16")
@pytest.mark.parametrize("module", [content, views])
def test_public_names_exist_and_are_documented(module):
    assert module.__all__ == sorted(module.__all__, key=lambda n: (not n.isupper(), n))
    for name in module.__all__:
        value = getattr(module, name)
        if callable(value):
            assert value.__doc__, name
