# SPDX-License-Identifier: Apache-2.0
"""``scripts/release.py``: controlli e note del workflow di rilascio (spec 14).

I repository git sono temporanei e PyPI è simulato: nessun test usa la rete.
"""

import os
import subprocess
from pathlib import Path

import pytest

CHANGELOG = """\
# Changelog

All notable changes to this project will be documented in this file.

## [0.2.10] - 2026-12-30

### Fixes

- Decima correzione

## [0.2.1] - 2026-12-29

### Fixes

- Prima correzione

## [0.2.0] - 2026-12-28

### Features

- Prima funzione
"""


def _git(root: Path, *arguments: str) -> None:
    subprocess.run(
        ["git", *arguments],
        cwd=root,
        # Né la configurazione né gli hook di chi lancia i test.
        env={
            "PATH": os.environ["PATH"],
            "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_CONFIG_NOSYSTEM": "1",
        },
        check=True,
        capture_output=True,
    )


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """Repository alla versione 0.2.1, con il commit già su ``origin/main``."""
    package = tmp_path / "src" / "pynteracta_dtm"
    package.mkdir(parents=True)
    (package / "__init__.py").write_text('__version__ = "0.2.1"\n', encoding="utf-8")
    (tmp_path / "CHANGELOG.md").write_text(CHANGELOG, encoding="utf-8")
    _git(tmp_path, "init", "--quiet", "--initial-branch=main")
    _git(tmp_path, "config", "user.name", "Test")
    _git(tmp_path, "config", "user.email", "test@example.org")
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "--quiet", "-m", "chore: rilascio 0.2.1")
    _git(tmp_path, "update-ref", "refs/remotes/origin/main", "HEAD")
    return tmp_path


# --- check-tag --------------------------------------------------------------------------------


@pytest.mark.criterio("14-C02")
def test_check_tag_accepts_the_released_version_on_main(release_script, repo, capsys):
    assert release_script.main(["--root", str(repo), "check-tag", "v0.2.1"]) == 0
    assert "v0.2.1" in capsys.readouterr().out


@pytest.mark.criterio("14-C02")
def test_check_tag_accepts_a_commit_that_main_has_already_passed(release_script, repo):
    _git(repo, "commit", "--quiet", "--allow-empty", "-m", "docs: dopo il rilascio")
    _git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
    _git(repo, "checkout", "--quiet", "HEAD~1")

    assert release_script.main(["--root", str(repo), "check-tag", "v0.2.1"]) == 0


@pytest.mark.criterio("14-C02")
@pytest.mark.parametrize("tag", ["v0.2.10", "0.2.1", "v0.2.1rc1", "v0.2"])
def test_check_tag_rejects_a_tag_that_is_not_the_version(release_script, repo, capsys, tag):
    assert release_script.main(["--root", str(repo), "check-tag", tag]) == 1

    error = capsys.readouterr().err
    assert f"tag {tag} does not match version 0.2.1" in error
    assert "is not on main" not in error


@pytest.mark.criterio("14-C02")
def test_check_tag_rejects_a_commit_outside_main(release_script, repo, capsys):
    _git(repo, "commit", "--quiet", "--allow-empty", "-m", "feat: fuori da main")

    assert release_script.main(["--root", str(repo), "check-tag", "v0.2.1"]) == 1

    error = capsys.readouterr().err
    assert "is not on main" in error
    assert "does not match" not in error


@pytest.mark.criterio("14-C02")
def test_check_tag_does_not_mistake_a_git_failure_for_a_commit_outside_main(
    release_script, repo, capsys
):
    _git(repo, "update-ref", "-d", "refs/remotes/origin/main")

    assert release_script.main(["--root", str(repo), "check-tag", "v0.2.1"]) == 1

    error = capsys.readouterr().err
    assert "git merge-base" in error
    assert "is not on main" not in error


@pytest.mark.criterio("14-C10")
@pytest.mark.parametrize("missing", ["section", "file"])
def test_check_tag_rejects_a_version_without_changelog(release_script, repo, capsys, missing):
    changelog = repo / "CHANGELOG.md"
    if missing == "file":
        changelog.unlink()
    else:
        changelog.write_text(CHANGELOG.replace("[0.2.1]", "[0.1.9]"), encoding="utf-8")

    assert release_script.main(["--root", str(repo), "check-tag", "v0.2.1"]) == 1
    assert "CHANGELOG.md has no section for 0.2.1" in capsys.readouterr().err


@pytest.mark.criterio("14-C02")
def test_check_tag_reports_every_problem_at_once(release_script, repo, capsys):
    (repo / "CHANGELOG.md").unlink()
    _git(repo, "commit", "--quiet", "--allow-empty", "-m", "feat: fuori da main")

    assert release_script.main(["--root", str(repo), "check-tag", "v9.9.9"]) == 1

    error = capsys.readouterr().err
    assert "does not match" in error
    assert "is not on main" in error
    assert "has no section" in error


# --- notes ------------------------------------------------------------------------------------


@pytest.mark.criterio("14-C07")
@pytest.mark.parametrize(
    ("version", "expected"),
    [
        ("0.2.10", "### Fixes\n\n- Decima correzione\n"),
        ("0.2.1", "### Fixes\n\n- Prima correzione\n"),
        ("0.2.0", "### Features\n\n- Prima funzione\n"),
    ],
)
def test_notes_are_the_section_of_that_version_only(
    release_script, repo, capsys, version, expected
):
    assert release_script.main(["--root", str(repo), "notes", version]) == 0
    assert capsys.readouterr().out == expected


@pytest.mark.criterio("14-C07")
def test_notes_fail_for_a_version_the_changelog_does_not_have(release_script, repo, capsys):
    assert release_script.main(["--root", str(repo), "notes", "0.2"]) == 1

    captured = capsys.readouterr()
    assert captured.out == ""
    assert "CHANGELOG.md has no section for 0.2" in captured.err
