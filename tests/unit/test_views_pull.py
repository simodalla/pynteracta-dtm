# SPDX-License-Identifier: Apache-2.0
"""Importazione delle viste pubblicate nei file: ``views pull`` (spec 06)."""

from __future__ import annotations

import json

import pytest
from bigquery_fakes import CUSTOM_DATASET, READ_DATASET, FakeObject, table_rows
from google.api_core import exceptions as api_exceptions

from pynteracta_dtm import content, views
from pynteracta_dtm.cli._common import EXIT_GENERIC, EXIT_SUCCESS, EXIT_USAGE
from pynteracta_dtm.exceptions import BigQueryError, UnknownViewError

SQL = "SELECT example_id\nFROM `example-project.example_read.EXAMPLE_TABLE`"
OTHER = "SELECT 2 AS example_id"
HEADER = '/* pynteracta-dtm\ndescription = "Example tasks"\n*/\n'


def view(sql=SQL, description=None, **options):
    return FakeObject(view_query=sql, description=description, **options)


def outcomes(results):
    return {result.name: result.outcome for result in results}


@pytest.fixture
def published(views_bigquery):
    """Due viste standard, una con descrizione, e una tabella."""
    views_bigquery.add(CUSTOM_DATASET, "example_b", view(description="Example tasks"))
    views_bigquery.add(CUSTOM_DATASET, "example_a", view())
    views_bigquery.add(CUSTOM_DATASET, "example_table", FakeObject(type="TABLE"))
    return views_bigquery


# --- Libreria --------------------------------------------------------------------------------


@pytest.mark.criterio("06-C03")
def test_writes_one_file_per_standard_view(published, content_repo):
    results = views.pull_views(content_repo.profile())

    assert [(r.name, r.outcome, r.reason) for r in results] == [
        ("example_a", "written", None),
        ("example_b", "written", None),
    ]
    assert content_repo.files() == ["example_a.sql", "example_b.sql"]
    assert (content_repo.views / "example_a.sql").read_text(encoding="utf-8") == f"{SQL}\n"
    assert (content_repo.views / "example_b.sql").read_text(encoding="utf-8") == (
        f"{HEADER}{SQL}\n"
    )
    assert published.built == 1
    assert published.methods()[-1] == "close"


@pytest.mark.criterio("06-C03")
def test_empty_description_gives_no_header(views_bigquery, content_repo):
    views_bigquery.add(CUSTOM_DATASET, "example_a", view(description=""))

    views.pull_views(content_repo.profile())

    assert (content_repo.views / "example_a.sql").read_text(encoding="utf-8") == f"{SQL}\n"


@pytest.mark.criterio("06-C03")
def test_empty_dataset_writes_nothing(views_bigquery, content_repo):
    assert views.pull_views(content_repo.profile()) == []
    assert content_repo.files() == []


@pytest.mark.criterio("06-C03")
@pytest.mark.parametrize("name", ["example-view", "example view", "attività_1"])
def test_names_with_dashes_spaces_and_accents(views_bigquery, content_repo, name):
    views_bigquery.add(CUSTOM_DATASET, name, view(description="Example"))

    assert outcomes(views.pull_views(content_repo.profile())) == {name: "written"}

    read = content.read_view_file(content_repo.views / f"{name}.sql")
    assert (read.name, read.description) == (name, "Example")
    assert outcomes(views.pull_views(content_repo.profile())) == {name: "unchanged"}


@pytest.mark.criterio("06-C04")
@pytest.mark.parametrize("force", [False, True])
@pytest.mark.parametrize(
    "text",
    [SQL, f"{SQL}  \n\n\n", SQL.replace("\n", "\r\n"), f"\n\n{SQL}\t\n", f"{SQL};"],
    ids=["same", "trailing", "crlf", "leading", "semicolon"],
)
def test_same_file_is_not_touched(published, content_repo, text, force):
    path = content_repo.write("example_a", text)
    before = path.stat()

    results = views.pull_views(content_repo.profile(), ["example_a"], force=force)

    assert outcomes(results) == {"example_a": "unchanged"}
    assert path.read_bytes() == text.encode()
    assert path.stat().st_mtime_ns == before.st_mtime_ns
    assert path.stat().st_ino == before.st_ino


@pytest.mark.criterio("06-C04")
@pytest.mark.parametrize(
    "text",
    [
        f"{HEADER}{OTHER}",
        SQL,
        f"{HEADER.replace('tasks', 'posts')}{SQL}",
        f"/* pynteracta-dtm\nnope\n*/\n{SQL}",
    ],
    ids=["sql", "no-description", "description", "invalid"],
)
def test_different_file_is_kept_unless_forced(published, content_repo, text):
    path = content_repo.write("example_b", text)

    kept = views.pull_views(content_repo.profile(), ["example_b"])

    assert outcomes(kept) == {"example_b": "different"}
    assert path.read_bytes() == text.encode()

    forced = views.pull_views(content_repo.profile(), ["example_b"], force=True)

    assert outcomes(forced) == {"example_b": "replaced"}
    assert path.read_text(encoding="utf-8") == f"{HEADER}{SQL}\n"


@pytest.mark.criterio("06-C04")
@pytest.mark.parametrize("name", ["missing", "example_table", "example_mat", "example_old"])
def test_name_that_is_not_a_standard_view_writes_nothing(published, content_repo, name):
    published.add(CUSTOM_DATASET, "example_mat", FakeObject(type="MATERIALIZED_VIEW"))
    published.add(CUSTOM_DATASET, "example_old", view(legacy=True))

    with pytest.raises(UnknownViewError) as raised:
        views.pull_views(content_repo.profile(), ["example_a", name])

    assert raised.value.names == (name,)
    assert content_repo.files() == []


@pytest.mark.criterio("06-C04")
def test_failed_write_keeps_what_was_written(published, content_repo, monkeypatch):
    real = views.atomic

    def broken(path):
        if path.name == "example_b.sql":
            raise PermissionError(13, "denied", "temporary")
        return real(path)

    monkeypatch.setattr(views, "atomic", broken)

    with pytest.raises(PermissionError) as raised:
        views.pull_views(content_repo.profile())

    assert raised.value.filename == str(content_repo.views / "example_b.sql")
    assert content_repo.files() == ["example_a.sql"]


@pytest.mark.criterio("06-C04")
def test_header_in_the_published_sql_is_not_written_twice(views_bigquery, content_repo):
    views_bigquery.add(CUSTOM_DATASET, "example_a", view(f"{HEADER}{SQL}"))

    views.pull_views(content_repo.profile())

    assert (content_repo.views / "example_a.sql").read_text(encoding="utf-8") == f"{SQL}\n"


@pytest.mark.criterio("06-C04")
@pytest.mark.parametrize("force", [False, True])
def test_names_that_differ_only_in_case_never_overwrite(
    views_bigquery, content_repo, monkeypatch, force
):
    # Il disco di chi lancia i test può distinguere le maiuscole: qui si finge che non lo faccia.
    def occupied(path):
        names = {p.name.casefold() for p in path.parent.iterdir()} if path.parent.exists() else ()
        return path.name.casefold() in names

    monkeypatch.setattr(views, "_occupied", occupied)
    views_bigquery.add(CUSTOM_DATASET, "Example_a", view())
    views_bigquery.add(CUSTOM_DATASET, "example_a", view(OTHER))

    first, second = views.pull_views(content_repo.profile(), force=force)

    assert (first.name, first.outcome) == ("Example_a", "written")
    assert (second.name, second.outcome) == ("example_a", "different")
    assert "case" in second.reason
    assert content_repo.files() == ["Example_a.sql"]
    assert (content_repo.views / "Example_a.sql").read_text(encoding="utf-8") == f"{SQL}\n"


@pytest.mark.criterio("06-C05")
def test_materialized_and_legacy_views_are_skipped(published, content_repo):
    published.add(CUSTOM_DATASET, "example_mat", FakeObject(type="MATERIALIZED_VIEW"))
    published.add(CUSTOM_DATASET, "example_old", view(legacy=True))
    published.add(READ_DATASET, "EXAMPLE_READ", view())

    results = {r.name: r for r in views.pull_views(content_repo.profile())}

    assert results["example_mat"].outcome == results["example_old"].outcome == "skipped"
    assert "materialized" in results["example_mat"].reason
    assert "legacy" in results["example_old"].reason
    assert "EXAMPLE_READ" not in results
    assert content_repo.files() == ["example_a.sql", "example_b.sql"]
    assert not any(READ_DATASET in call.target for call in published.calls)


@pytest.mark.criterio("06-C12")
def test_bigquery_error_on_one_view_writes_nothing(published, content_repo):
    published.errors[f"{CUSTOM_DATASET}.example_b"] = api_exceptions.Forbidden("no")

    with pytest.raises(BigQueryError, match="example_b"):
        views.pull_views(content_repo.profile())

    assert content_repo.files() == []
    assert published.methods()[-1] == "close"


# --- CLI -------------------------------------------------------------------------------------


@pytest.mark.criterio("06-C03")
@pytest.mark.criterio("06-C15")
def test_cli_pull_prints_only_the_outcomes(published, content_repo):
    result = content_repo.run("views", "pull", output="json")

    assert result.exit_code == EXIT_SUCCESS, result.stderr
    assert json.loads(result.stdout) == [
        {"name": "example_a", "outcome": "written", "reason": None},
        {"name": "example_b", "outcome": "written", "reason": None},
    ]
    assert result.stderr == ""
    assert content_repo.files() == ["example_a.sql", "example_b.sql"]


@pytest.mark.criterio("06-C04")
def test_cli_pull_warns_about_different_files(published, content_repo):
    path = content_repo.write("example_a", OTHER)

    result = content_repo.run("views", "pull")

    assert result.exit_code == EXIT_SUCCESS
    assert table_rows(result.stdout) == [
        ["example_a", "different", ""],
        ["example_b", "written", ""],
    ]
    assert "example_a" in result.stderr
    assert "--force" in result.stderr
    assert "views diff" in result.stderr
    assert path.read_text(encoding="utf-8") == OTHER

    forced = content_repo.run("views", "pull", "--force", "example_a")

    assert forced.exit_code == EXIT_SUCCESS
    assert table_rows(forced.stdout) == [["example_a", "replaced", ""]]
    assert forced.stderr == ""
    assert path.read_text(encoding="utf-8") == f"{SQL}\n"


@pytest.mark.criterio("06-C05")
def test_cli_pull_warns_about_skipped_views(published, content_repo):
    published.add(CUSTOM_DATASET, "example_old", view(legacy=True))

    result = content_repo.run("views", "pull")

    assert result.exit_code == EXIT_SUCCESS
    assert "Warning: 'example_old' was skipped: it is written in legacy SQL" in result.stderr


@pytest.mark.criterio("06-C04")
def test_cli_pull_of_an_unknown_name(published, content_repo):
    result = content_repo.run("views", "pull", "example_[/b]")

    assert result.exit_code == EXIT_USAGE
    assert "'example_[/b]'" in result.stderr
    assert result.stdout == ""
    assert content_repo.files() == []


@pytest.mark.criterio("06-C04")
def test_cli_pull_that_cannot_write(published, content_repo, monkeypatch):
    def broken(path):
        raise PermissionError(13, "denied", "temporary")

    monkeypatch.setattr(views, "atomic", broken)

    result = content_repo.run("views", "pull")

    assert result.exit_code == EXIT_GENERIC
    assert "example_a.sql" in result.stderr
    assert "PermissionError" in result.stderr
    assert result.stdout == ""


@pytest.mark.criterio("06-C04")
@pytest.mark.parametrize("force", [False, True])
@pytest.mark.parametrize("kind", ["directory", "link"])
def test_a_path_that_is_not_a_file_has_its_own_reason(published, content_repo, kind, force):
    path = content_repo.views / "example_a.sql"
    path.parent.mkdir()
    if kind == "directory":
        path.mkdir()
    else:
        path.symlink_to(content_repo.path / "missing")

    (result,) = views.pull_views(content_repo.profile(), ["example_a"], force=force)

    assert (result.outcome, result.reason) == ("different", "its path is not a regular file")
    assert path.is_dir() or path.is_symlink()
