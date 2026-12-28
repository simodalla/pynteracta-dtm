# SPDX-License-Identifier: Apache-2.0
"""Versione e changelog calcolati dai commit (spec 14).

I test lanciano ``semantic-release`` e ``git-cliff``, nelle versioni del lock e con la
configurazione del repository, su repository git temporanei: provano le regole che valgono davvero
al rilascio, non la sola presenza delle chiavi. Nessuno dei due strumenti usa la rete.
"""

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
BIN_DIR = Path(sys.executable).parent
VERSION_FILE = Path("src/pynteracta_dtm/__init__.py")
BREAKING_FOOTER = "fix: chiave tolta\n\nBREAKING CHANGE: la chiave non esiste più"


class Repository:
    """Repository git temporaneo con la configurazione di rilascio di questo progetto."""

    def __init__(self, root: Path) -> None:
        self.root = root
        # Né la configurazione né gli hook di chi lancia i test, e nessuna variabile di una CI.
        self.env = {
            "PATH": os.environ["PATH"],
            "HOME": str(root),
            "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_CONFIG_NOSYSTEM": "1",
            "NO_COLOR": "1",
        }
        for name in ("pyproject.toml", "cliff.toml"):
            shutil.copy(REPO_ROOT / name, root / name)
        (root / VERSION_FILE).parent.mkdir(parents=True)
        (root / VERSION_FILE).write_text('__version__ = "0.2.0"\n', encoding="utf-8")
        self.git("init", "--quiet", "--initial-branch=main")
        self.git("config", "user.name", "Test")
        self.git("config", "user.email", "test@example.org")
        # semantic-release vuole un remoto, che qui non contatta mai.
        self.git("remote", "add", "origin", "https://github.com/example/example.git")
        self.git("add", ".")
        self.git("commit", "--quiet", "-m", "feat: prima funzione")
        self.git("tag", "v0.2.0")

    def run(self, *command: str) -> str:
        completed = subprocess.run(
            command, cwd=self.root, env=self.env, capture_output=True, text=True, check=False
        )
        assert completed.returncode == 0, completed.stderr
        return completed.stdout

    def git(self, *arguments: str) -> str:
        return self.run("git", *arguments)

    def commit(self, *messages: str) -> None:
        for message in messages:
            self.git("commit", "--quiet", "--allow-empty", "-m", message)

    def semantic_release(self, *arguments: str) -> str:
        return self.run(str(BIN_DIR / "semantic-release"), *arguments).strip()

    def changelog(self, tag: str) -> str:
        return self.run(str(BIN_DIR / "git-cliff"), "--tag", tag)


@pytest.fixture
def repository(tmp_path: Path) -> Repository:
    return Repository(tmp_path)


@pytest.mark.criterio("14-C11")
@pytest.mark.parametrize(
    ("messages", "expected"),
    [
        pytest.param(["fix: errore", "feat: funzione", "docs: testo"], "0.3.0", id="feat"),
        pytest.param(["refactor!: nome cambiato"], "0.3.0", id="breaking-mark"),
        pytest.param([BREAKING_FOOTER], "0.3.0", id="breaking-footer"),
        pytest.param(["fix: errore", "docs: testo"], "0.2.1", id="fix"),
        pytest.param(["perf: più veloce"], "0.2.1", id="perf"),
        # La stessa versione di prima: non c'è nulla da rilasciare.
        pytest.param(
            ["docs: a", "chore: b", "build(deps): c", "ci: d", "test: e", "refactor: f"],
            "0.2.0",
            id="nothing",
        ),
    ],
)
def test_next_version_comes_from_the_commits(repository, messages, expected):
    repository.commit(*messages)

    assert repository.semantic_release("--noop", "version", "--print") == expected


@pytest.mark.criterio("14-C11")
def test_version_is_written_on_a_release_branch_without_commit_or_tag(repository):
    repository.commit("feat: funzione")
    repository.git("switch", "--quiet", "-c", "release_0_3_0")
    head = repository.git("rev-parse", "HEAD")

    repository.semantic_release(
        "version",
        "--no-commit",
        "--no-tag",
        "--no-changelog",
        "--no-push",
        "--no-vcs-release",
        "--skip-build",
    )

    assert '__version__ = "0.3.0"' in (repository.root / VERSION_FILE).read_text(encoding="utf-8")
    assert repository.git("rev-parse", "HEAD") == head
    assert repository.git("tag").split() == ["v0.2.0"]


@pytest.mark.criterio("14-C10")
def test_changelog_keeps_only_what_users_need(repository):
    repository.commit(
        "perf: più veloce",
        "fix(cli): errore",
        "feat: funzione",
        "refactor!: nome cambiato",
        BREAKING_FOOTER,
        "docs: escluso",
        "chore: escluso",
        "build(deps): escluso",
        "ci: escluso",
        "test: escluso",
        "refactor: escluso",
        "Messaggio escluso fuori formato",
    )

    text = repository.changelog("v0.3.0")

    assert text.startswith("# Changelog\n")
    assert re.findall(r"^## \[(.+)\] - \d{4}-\d{2}-\d{2}$", text, re.MULTILINE) == [
        "0.3.0",
        "0.2.0",
    ]
    latest = text.split("## [0.3.0]")[1].split("## [0.2.0]")[0]
    lines = [line for line in latest.splitlines() if line.startswith(("###", "-"))]
    assert lines == [
        "### Breaking changes",
        "- Nome cambiato",
        "- Chiave tolta",
        "### Features",
        "- Funzione",
        "### Fixes",
        "- **cli**: Errore",
        "### Performance",
        "- Più veloce",
    ]
    assert "escluso" not in text.lower()


@pytest.mark.criterio("14-C10")
def test_changelog_has_a_section_for_a_patch_without_visible_changes(repository):
    # Una patch chiesta dal maintainer, per esempio per le dipendenze. git-cliff toglie le versioni
    # senza commit: la sezione deve restare, anche quando il file si rigenera più tardi.
    repository.commit("build(deps): escluso", "docs: escluso")
    repository.git("tag", "v0.2.1")
    repository.commit("feat: funzione")

    text = repository.changelog("v0.3.0")

    patch = text.split("## [0.2.1]")[1].split("## [0.2.0]")[0]
    assert patch.partition("\n")[2].strip() == "No user-visible changes."
    assert text.count("No user-visible changes.") == 1
    assert "escluso" not in text.lower()


@pytest.mark.criterio("14-C10")
@pytest.mark.parametrize("last", ["feat: funzione", "docs: escluso"])
def test_changelog_passes_the_whitespace_hooks(repository, last):
    # Il file si committa così com'è: pre-commit rifiuta righe vuote in fondo e spazi a fine riga.
    # Il primo rilascio è anche il caso di una sola sezione.
    repository.git("tag", "-d", "v0.2.0")
    repository.git("commit", "--quiet", "--amend", "-m", last)

    text = repository.changelog("v0.2.0")

    assert text.endswith("\n")
    assert not text.endswith("\n\n")
    assert "\n\n\n" not in text
    assert [line for line in text.splitlines() if line != line.rstrip()] == []
