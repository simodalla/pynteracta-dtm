# SPDX-License-Identifier: Apache-2.0
"""``scripts/release.py``: controlli e note del workflow di rilascio (spec 14).

I repository git sono temporanei e PyPI è simulato: nessun test usa la rete.
"""

import hashlib
import os
import re
import subprocess
from importlib import metadata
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


# --- min-pynteracta ---------------------------------------------------------------------------


@pytest.mark.criterio("14-C04")
def test_min_pynteracta_is_the_minimum_of_the_metadata(release_script, capsys):
    declared = [
        requirement
        for requirement in metadata.requires("pynteracta-dtm") or []
        if re.match(r"pynteracta\b(?!-)", requirement)
    ]

    assert release_script.main(["min-pynteracta"]) == 0

    minimum = capsys.readouterr().out.strip()
    assert declared == [f"pynteracta[google]>={minimum}"]


@pytest.mark.criterio("14-C04")
@pytest.mark.parametrize(
    "dependencies",
    [
        pytest.param('["pydantic>=2", "pynteracta-other>=1.0"]', id="missing"),
        pytest.param('["pynteracta[google]"]', id="no-minimum"),
        pytest.param('["pynteracta[google]==0.21.0"]', id="pinned"),
    ],
)
def test_min_pynteracta_fails_without_a_declared_minimum(
    release_script, tmp_path, capsys, dependencies
):
    (tmp_path / "pyproject.toml").write_text(
        f"[project]\ndependencies = {dependencies}\n", encoding="utf-8"
    )

    assert release_script.main(["--root", str(tmp_path), "min-pynteracta"]) == 1

    captured = capsys.readouterr()
    assert captured.out == ""
    assert "minimum version of pynteracta" in captured.err


# --- check-pypi -------------------------------------------------------------------------------

WHEEL = "pynteracta_dtm-0.2.1-py3-none-any.whl"
SDIST = "pynteracta_dtm-0.2.1.tar.gz"
MAX_WAIT_SECONDS = 120


class FakePyPI:
    """PyPI simulato: una risposta per lettura, l'ultima si ripete. ``None`` è una versione assente.

    Sostituisce anche l'orologio dello script: le attese passano senza aspettare.
    """

    def __init__(self, *answers: dict[str, str] | None) -> None:
        self.answers = list(answers)
        self.reads = 0
        self.now = 0.0

    def published_files(self, version: str) -> dict[str, str]:
        assert version == "0.2.1"
        answer = self.answers[min(self.reads, len(self.answers) - 1)]
        self.reads += 1
        return answer or {}

    def monotonic(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.now += seconds


@pytest.fixture
def dist(tmp_path: Path) -> Path:
    folder = tmp_path / "dist"
    folder.mkdir()
    (folder / WHEEL).write_bytes(b"wheel")
    (folder / SDIST).write_bytes(b"sdist")
    return folder


@pytest.fixture
def hashes(dist: Path) -> dict[str, str]:
    return {path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in dist.iterdir()}


def _check_pypi(release_script, monkeypatch, dist: Path, pypi: FakePyPI) -> int:
    monkeypatch.setattr(release_script, "published_files", pypi.published_files)
    monkeypatch.setattr(release_script.time, "monotonic", pypi.monotonic)
    monkeypatch.setattr(release_script.time, "sleep", pypi.sleep)
    return release_script.main(["check-pypi", "0.2.1", str(dist)])


@pytest.mark.criterio("14-C06")
def test_check_pypi_accepts_the_same_files(release_script, monkeypatch, dist, hashes):
    pypi = FakePyPI(hashes)

    assert _check_pypi(release_script, monkeypatch, dist, pypi) == 0
    assert pypi.reads == 1


@pytest.mark.criterio("14-C06")
def test_check_pypi_waits_for_files_that_appear_late(release_script, monkeypatch, dist, hashes):
    answers = [None, {WHEEL: hashes[WHEEL]}, hashes]
    pypi = FakePyPI(*answers)

    assert _check_pypi(release_script, monkeypatch, dist, pypi) == 0
    assert pypi.reads == len(answers)


@pytest.mark.criterio("14-C06")
def test_check_pypi_rejects_different_contents_at_once(
    release_script, monkeypatch, capsys, dist, hashes
):
    pypi = FakePyPI({**hashes, SDIST: "0" * 64})

    assert _check_pypi(release_script, monkeypatch, dist, pypi) == 1
    assert f"{SDIST} on PyPI is not the file built here" in capsys.readouterr().err
    # Un contenuto diverso non cambia aspettando.
    assert pypi.reads == 1


@pytest.mark.criterio("14-C06")
def test_check_pypi_gives_up_on_a_missing_file(release_script, monkeypatch, capsys, dist, hashes):
    pypi = FakePyPI({WHEEL: hashes[WHEEL]})

    assert _check_pypi(release_script, monkeypatch, dist, pypi) == 1
    assert f"{SDIST} is not on PyPI" in capsys.readouterr().err
    assert pypi.reads > 1
    assert pypi.now <= MAX_WAIT_SECONDS


@pytest.mark.criterio("14-C06")
def test_check_pypi_rejects_an_unexpected_file_on_pypi(
    release_script, monkeypatch, capsys, dist, hashes
):
    pypi = FakePyPI({**hashes, "pynteracta_dtm-0.2.1-py2-none-any.whl": "0" * 64})

    assert _check_pypi(release_script, monkeypatch, dist, pypi) == 1
    assert "py2-none-any.whl on PyPI is not the file built here" in capsys.readouterr().err


@pytest.mark.criterio("14-C06")
def test_check_pypi_fails_on_an_empty_folder(release_script, monkeypatch, capsys, tmp_path):
    assert _check_pypi(release_script, monkeypatch, tmp_path, FakePyPI({})) == 1
    assert "no files" in capsys.readouterr().err
