# SPDX-License-Identifier: Apache-2.0
"""Preparazione di un repository dei contenuti: ``content init`` (spec 06)."""

from __future__ import annotations

import json

import pytest
from typer.testing import CliRunner

from pynteracta_dtm import content
from pynteracta_dtm.cli import app
from pynteracta_dtm.cli._common import EXIT_CONFIG, EXIT_GENERIC, EXIT_SUCCESS
from pynteracta_dtm.config import resolve_profile
from pynteracta_dtm.logging import configure_logging

ALL = ["views/", "AGENTS.md", "CLAUDE.md"]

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
