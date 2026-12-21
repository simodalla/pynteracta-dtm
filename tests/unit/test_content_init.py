# SPDX-License-Identifier: Apache-2.0
"""Preparazione di un repository dei contenuti: ``content init`` (spec 06, 08 e 09)."""

from __future__ import annotations

import json

import pytest
from typer.testing import CliRunner

from pynteracta_dtm import content
from pynteracta_dtm.cli import app
from pynteracta_dtm.cli._common import EXIT_CONFIG, EXIT_GENERIC, EXIT_SUCCESS
from pynteracta_dtm.config import resolve_profile
from pynteracta_dtm.logging import configure_logging

ALL = ["views/", "tables/", "exports/", "AGENTS.md", "CLAUDE.md"]

runner = CliRunner()


@pytest.fixture
def config_path(tmp_path):
    """Un file di configurazione che non esiste: il profilo è fatto solo di opzioni."""
    return tmp_path / "missing.toml"


@pytest.fixture
def init(config_path, fake_bigquery):
    """Lancia ``content init`` in JSON su una cartella; nessun client BigQuery costruito."""

    def _init(directory, *options):
        args = ["--config-file", str(config_path), "--content-dir", str(directory), *options]
        result = runner.invoke(app, [*args, "content", "init"])
        assert fake_bigquery.built == 0
        return result

    return _init


@pytest.mark.criterio("06-C01")
@pytest.mark.criterio("06-C15")
def test_creates_a_missing_directory(init, tmp_path):
    repo = tmp_path / "new" / "content"

    result = init(repo, "--output", "json")

    assert result.exit_code == EXIT_SUCCESS, result.stderr
    assert json.loads(result.stdout) == {"directory": str(repo), "created": ALL, "skipped": []}
    assert (repo / "views").is_dir()
    assert "pynteracta-dtm guide" in (repo / "AGENTS.md").read_text(encoding="utf-8")
    assert "@AGENTS.md" in (repo / "CLAUDE.md").read_text(encoding="utf-8")


@pytest.mark.criterio("06-C01")
def test_second_run_leaves_everything_as_it_was(init, tmp_path):
    init(tmp_path / "content")
    agents = tmp_path / "content" / "AGENTS.md"
    agents.write_bytes(b"# Ours\r\n")

    result = init(tmp_path / "content", "--output", "json")

    assert result.exit_code == EXIT_SUCCESS
    assert agents.read_bytes() == b"# Ours\r\n"
    shown = json.loads(result.stdout)
    assert (shown["created"], shown["skipped"]) == ([], ALL)


@pytest.mark.criterio("06-C01")
def test_existing_directory_gets_only_what_is_missing(init, tmp_path):
    (tmp_path / "views").mkdir()
    (tmp_path / "views" / "example_view.sql").write_text("SELECT 1", encoding="utf-8")
    (tmp_path / "README.md").write_text("ours", encoding="utf-8")

    result = init(tmp_path)

    assert result.exit_code == EXIT_SUCCESS
    assert "Created AGENTS.md" in result.stdout
    assert "Created CLAUDE.md" in result.stdout
    assert "Skipped views/ (already exists)" in result.stdout
    assert (tmp_path / "views" / "example_view.sql").read_text(encoding="utf-8") == "SELECT 1"
    assert (tmp_path / "README.md").read_text(encoding="utf-8") == "ours"


@pytest.mark.criterio("06-C01")
def test_dangling_link_is_not_followed(init, tmp_path):
    repo = tmp_path / "content"
    repo.mkdir()
    (repo / "AGENTS.md").symlink_to(tmp_path / "elsewhere.md")

    result = init(repo, "--output", "json")

    assert json.loads(result.stdout)["skipped"] == ["AGENTS.md"]
    assert not (tmp_path / "elsewhere.md").exists()


@pytest.mark.criterio("06-C01")
def test_without_content_dir_exits_with_3(config_path, fake_bigquery):
    result = runner.invoke(app, ["--config-file", str(config_path), "content", "init"])

    assert result.exit_code == EXIT_CONFIG
    assert "content_dir" in result.stderr
    assert fake_bigquery.built == 0


@pytest.mark.criterio("06-C12")
def test_content_dir_that_is_a_file_exits_with_3(init, tmp_path):
    target = tmp_path / "file"
    target.write_text("ours", encoding="utf-8")

    result = init(target)

    assert result.exit_code == EXIT_CONFIG
    assert "content_dir" in result.stderr
    assert target.read_text(encoding="utf-8") == "ours"


@pytest.mark.criterio("06-C01")
def test_directory_that_cannot_be_created_exits_with_1(init, tmp_path):
    (tmp_path / "file").write_text("ours", encoding="utf-8")

    result = init(tmp_path / "file" / "content")

    assert result.exit_code == EXIT_GENERIC
    assert result.stderr.startswith("Error: cannot write")
    assert result.stdout == ""


@pytest.mark.criterio("06-C16")
def test_same_outcome_from_python(config_path, tmp_path, capsys):
    configure_logging("debug")  # i log seguono chi chiama: qui vanno su stderr
    resolved = resolve_profile(
        config_file=config_path, overrides={"content_dir": str(tmp_path / "content")}
    )

    result = content.init_content(resolved)

    assert result == content.InitResult(tmp_path / "content", tuple(ALL), ())
    assert content.to_json(result)["created"] == ALL
    assert capsys.readouterr().out == ""


@pytest.mark.criterio("06-C01")
def test_views_that_is_a_file_is_a_configuration_error(init, tmp_path):
    (tmp_path / "views").write_text("ours", encoding="utf-8")

    result = init(tmp_path)

    assert result.exit_code == EXIT_CONFIG
    assert "views" in result.stderr
    assert "not a directory" in result.stderr
    assert (tmp_path / "views").read_text(encoding="utf-8") == "ours"


@pytest.mark.criterio("08-C22")
def test_creates_tables_in_a_repository_prepared_before(init, tmp_path):
    (tmp_path / "views").mkdir()
    (tmp_path / "AGENTS.md").write_text("# Ours\n", encoding="utf-8")
    (tmp_path / "CLAUDE.md").write_text("@AGENTS.md\n", encoding="utf-8")

    result = init(tmp_path, "--output", "json")

    assert result.exit_code == EXIT_SUCCESS, result.stderr
    shown = json.loads(result.stdout)
    assert (shown["created"], shown["skipped"]) == (
        ["tables/", "exports/"],
        ["views/", "AGENTS.md", "CLAUDE.md"],
    )
    assert (tmp_path / "tables").is_dir()
    assert list((tmp_path / "tables").iterdir()) == []
    assert (tmp_path / "AGENTS.md").read_text(encoding="utf-8") == "# Ours\n"


@pytest.mark.criterio("08-C22")
def test_existing_tables_is_skipped_and_kept(init, tmp_path):
    (tmp_path / "tables").mkdir()
    (tmp_path / "tables" / "example_t.toml").write_text('source = "x"\n', encoding="utf-8")

    result = init(tmp_path)

    assert result.exit_code == EXIT_SUCCESS
    assert "Skipped tables/ (already exists)" in result.stdout
    assert (tmp_path / "tables" / "example_t.toml").read_text(encoding="utf-8") == 'source = "x"\n'


@pytest.mark.criterio("08-C22")
def test_tables_that_is_a_file_is_a_configuration_error(init, tmp_path):
    (tmp_path / "tables").write_text("ours", encoding="utf-8")

    result = init(tmp_path)

    assert result.exit_code == EXIT_CONFIG
    assert "tables" in result.stderr
    assert "not a directory" in result.stderr
    assert (tmp_path / "tables").read_text(encoding="utf-8") == "ours"
    assert not (tmp_path / "AGENTS.md").exists()


@pytest.mark.criterio("08-C22")
def test_the_agents_template_has_a_section_on_tables(init, tmp_path):
    init(tmp_path)

    text = (tmp_path / "AGENTS.md").read_text(encoding="utf-8")

    assert "## Materialized tables" in text
    assert "tables/" in text
    assert "tables materialize --dry-run" in text
    assert "retention_days" in text


# --- Esportazioni dichiarate (spec 09) --------------------------------------------------------


@pytest.mark.criterio("09-C23")
def test_creates_exports_in_a_new_directory(init, tmp_path):
    repo = tmp_path / "new" / "content"

    result = init(repo, "--output", "json")

    assert result.exit_code == EXIT_SUCCESS, result.stderr
    assert "exports/" in json.loads(result.stdout)["created"]
    assert (repo / "exports").is_dir()
    assert list((repo / "exports").iterdir()) == []


@pytest.mark.criterio("09-C23")
def test_creates_exports_in_a_repository_prepared_before(init, tmp_path):
    for folder in ("views", "tables"):
        (tmp_path / folder).mkdir()
    (tmp_path / "views" / "example_view.sql").write_text("SELECT 1", encoding="utf-8")
    (tmp_path / "tables" / "example_t.toml").write_text('source = "x"\n', encoding="utf-8")
    (tmp_path / "AGENTS.md").write_text("# Ours\n", encoding="utf-8")
    (tmp_path / "CLAUDE.md").write_text("@AGENTS.md\n", encoding="utf-8")

    result = init(tmp_path, "--output", "json")

    assert result.exit_code == EXIT_SUCCESS, result.stderr
    shown = json.loads(result.stdout)
    assert (shown["created"], shown["skipped"]) == (
        ["exports/"],
        ["views/", "tables/", "AGENTS.md", "CLAUDE.md"],
    )
    assert (tmp_path / "exports").is_dir()
    assert (tmp_path / "views" / "example_view.sql").read_text(encoding="utf-8") == "SELECT 1"
    assert (tmp_path / "tables" / "example_t.toml").read_text(encoding="utf-8") == 'source = "x"\n'
    assert (tmp_path / "AGENTS.md").read_text(encoding="utf-8") == "# Ours\n"


@pytest.mark.criterio("09-C23")
def test_existing_exports_is_skipped_and_kept(init, tmp_path):
    (tmp_path / "exports").mkdir()
    declaration = tmp_path / "exports" / "example_e.toml"
    declaration.write_text('source = "x"\n', encoding="utf-8")

    result = init(tmp_path)

    assert result.exit_code == EXIT_SUCCESS
    assert "Skipped exports/ (already exists)" in result.stdout
    assert declaration.read_text(encoding="utf-8") == 'source = "x"\n'
    assert [path.name for path in (tmp_path / "exports").iterdir()] == ["example_e.toml"]


@pytest.mark.criterio("09-C23")
def test_exports_that_is_a_file_is_a_configuration_error(init, tmp_path):
    (tmp_path / "exports").write_text("ours", encoding="utf-8")

    result = init(tmp_path)

    assert result.exit_code == EXIT_CONFIG
    assert "exports" in result.stderr
    assert "not a directory" in result.stderr
    assert (tmp_path / "exports").read_text(encoding="utf-8") == "ours"
    assert not (tmp_path / "AGENTS.md").exists()
    assert not (tmp_path / "views").exists()


@pytest.mark.criterio("09-C23")
def test_the_agents_template_has_a_section_on_exports(init, tmp_path):
    init(tmp_path)

    text = (tmp_path / "AGENTS.md").read_text(encoding="utf-8")
    section = text.split("## Exports", 1)[1]

    assert "exports/" in section
    assert "export run --dry-run" in section
    for topic in ("written to files", "uses the files", "how long", "timer"):
        assert topic in section, topic


@pytest.mark.criterio("08-C22")
@pytest.mark.criterio("09-C23")
def test_the_help_of_init_names_what_it_creates(monkeypatch):
    monkeypatch.setenv("COLUMNS", "200")

    result = runner.invoke(app, ["content", "init", "--help"])

    assert result.exit_code == EXIT_SUCCESS
    for item in ALL:
        assert item in result.stdout, item


@pytest.mark.criterio("08-C22")
@pytest.mark.criterio("09-C23")
def test_the_help_of_the_group_names_views_tables_and_exports(monkeypatch):
    monkeypatch.setenv("COLUMNS", "200")

    result = runner.invoke(app, ["content", "--help"])

    assert result.exit_code == EXIT_SUCCESS
    for item in ("views", "tables", "exports"):
        assert item in result.stdout, item
