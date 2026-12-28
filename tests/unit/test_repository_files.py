# SPDX-License-Identifier: Apache-2.0
"""File di configurazione del repository: pre-commit, workflow, documenti (spec 01).

Questi test leggono i file e ne controllano il contenuto. Non sostituiscono la prova sul campo
(hook installati, CI e Pages su GitHub), che la spec 01 lascia alla verifica manuale: danno a
ogni criterio un test tracciabile anche prima che il repository sia su GitHub.
"""

import re
from pathlib import Path
from typing import Any

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]


def _load_yaml(relative_path: str) -> Any:
    return yaml.safe_load((REPO_ROOT / relative_path).read_text(encoding="utf-8"))


def _pre_commit_hooks() -> dict[str, dict[str, Any]]:
    """Restituisce gli hook di ``.pre-commit-config.yaml`` indicizzati per id."""
    config = _load_yaml(".pre-commit-config.yaml")
    return {hook["id"]: hook for repo in config["repos"] for hook in repo["hooks"]}


@pytest.mark.criterio("01-C09")
@pytest.mark.parametrize("hook_id", ["ruff-check", "ruff-format", "ty"])
def test_pre_commit_runs_lint_format_and_types(hook_id):
    assert hook_id in _pre_commit_hooks()


@pytest.mark.criterio("01-C09")
def test_pre_commit_checks_the_commit_message():
    hook = _pre_commit_hooks()["conventional-pre-commit"]

    assert hook["stages"] == ["commit-msg"]


@pytest.mark.criterio("01-C09")
def test_pre_commit_installs_both_hook_types():
    config = _load_yaml(".pre-commit-config.yaml")

    assert set(config["default_install_hook_types"]) >= {"pre-commit", "commit-msg"}


PYTHON_VERSIONS = ["3.12", "3.13", "3.14", "3.15"]
CI_COMMANDS = [
    "uv run ruff check .",
    "uv run ruff format --check .",
    "uv run ty check",
    'uv run pytest -m "not integration" --cov --cov-report=term-missing',
    "uv build",
    "uv run python scripts/check_dist.py dist",
    "uv run python scripts/docs_site.py build",
]


def _triggers(workflow: dict[Any, Any]) -> dict[str, Any]:
    """Restituisce gli eventi che attivano un workflow.

    In YAML 1.1 la chiave ``on`` è un booleano, e PyYAML la legge come ``True``.
    """
    return workflow.get("on", workflow.get(True))


def _run_commands(workflow: dict[Any, Any]) -> list[str]:
    """Restituisce i comandi ``run`` di tutti i job, con gli spazi normalizzati."""
    return [
        " ".join(step["run"].split())
        for job in workflow["jobs"].values()
        for step in job["steps"]
        if "run" in step
    ]


def _matrix_jobs(workflow: dict[Any, Any]) -> dict[str, list[str]]:
    """Restituisce, per ogni job con una matrice, le versioni di Python su cui gira."""
    return {
        name: job["strategy"]["matrix"]["python-version"]
        for name, job in workflow["jobs"].items()
        if "strategy" in job
    }


@pytest.mark.criterio("01-C13")
def test_ci_runs_on_every_push_and_pull_request():
    triggers = _triggers(_load_yaml(".github/workflows/ci.yml"))

    assert "pull_request" in triggers
    assert "push" in triggers
    # Nessun filtro: la CI gira al push su qualunque branch, non solo su `main`.
    assert not triggers["push"]


@pytest.mark.criterio("01-C13")
@pytest.mark.parametrize("command", CI_COMMANDS)
def test_ci_runs_every_check(command):
    commands = _run_commands(_load_yaml(".github/workflows/ci.yml"))

    assert any(run.startswith(command) for run in commands)


@pytest.mark.criterio("01-C13")
def test_ci_checks_types_and_tests_on_every_supported_python():
    workflow = _load_yaml(".github/workflows/ci.yml")
    matrices = _matrix_jobs(workflow)

    assert matrices == {"type-check": PYTHON_VERSIONS, "test": PYTHON_VERSIONS}
    type_check_runs = [step.get("run", "") for step in workflow["jobs"]["type-check"]["steps"]]
    assert "uv run ty check --python-version ${{ matrix.python-version }}" in type_check_runs
    test_setup = [step.get("with", {}) for step in workflow["jobs"]["test"]["steps"]]
    assert {"python-version": "${{ matrix.python-version }}"} in [
        {key: value for key, value in options.items() if key == "python-version"}
        for options in test_setup
    ]


@pytest.mark.criterio("01-C13")
def test_ci_has_read_only_permissions():
    workflow = _load_yaml(".github/workflows/ci.yml")

    assert workflow["permissions"] == {"contents": "read"}


@pytest.mark.criterio("01-C14")
def test_docs_workflow_runs_on_push_to_main_only():
    triggers = _triggers(_load_yaml(".github/workflows/docs.yml"))

    assert triggers["push"] == {"branches": ["main"]}
    assert "pull_request" not in triggers


@pytest.mark.criterio("01-C14")
def test_docs_workflow_builds_strictly_and_deploys_to_pages():
    workflow = _load_yaml(".github/workflows/docs.yml")
    actions = [
        step["uses"].partition("@")[0]
        for job in workflow["jobs"].values()
        for step in job["steps"]
        if "uses" in step
    ]

    assert "uv run python scripts/docs_site.py build" in _run_commands(workflow)
    assert "actions/upload-pages-artifact" in actions
    assert "actions/deploy-pages" in actions


def _job_actions(job: dict[str, Any]) -> list[str]:
    return [step["uses"].partition("@")[0] for step in job["steps"] if "uses" in step]


@pytest.mark.criterio("01-C14")
def test_docs_workflow_uploads_and_deploys_in_separate_jobs():
    """Upload e deploy in due job: nello stesso job ``deploy-pages`` a volte non vede
    l'artefatto appena caricato (actions/deploy-pages#451), e rilanciare non basta."""
    jobs = _load_yaml(".github/workflows/docs.yml")["jobs"]
    uploading = [
        name for name, job in jobs.items() if "actions/upload-pages-artifact" in _job_actions(job)
    ]
    deploying = [name for name, job in jobs.items() if "actions/deploy-pages" in _job_actions(job)]

    assert len(uploading) == 1
    assert len(deploying) == 1
    assert uploading != deploying
    deploy_job = jobs[deploying[0]]
    assert deploy_job["needs"] in (uploading[0], uploading)
    assert deploy_job["environment"]["name"] == "github-pages"


@pytest.mark.criterio("01-C14")
def test_docs_workflow_has_only_the_permissions_pages_needs():
    workflow = _load_yaml(".github/workflows/docs.yml")

    assert workflow["permissions"] == {"contents": "read", "pages": "write", "id-token": "write"}


@pytest.mark.criterio("01-C15")
def test_dependabot_updates_every_ecosystem_weekly():
    updates = _load_yaml(".github/dependabot.yml")["updates"]
    intervals = {update["package-ecosystem"]: update["schedule"]["interval"] for update in updates}

    assert intervals == {"uv": "weekly", "github-actions": "weekly", "pre-commit": "weekly"}


@pytest.mark.criterio("01-C15")
def test_dependabot_commits_follow_conventional_commits():
    # Senza prefisso i commit di Dependabot non passerebbero il controllo dei messaggi.
    updates = _load_yaml(".github/dependabot.yml")["updates"]
    prefixes = {update["package-ecosystem"]: update["commit-message"] for update in updates}

    assert prefixes["uv"]["prefix"] == "build"
    assert prefixes["uv"]["prefix-development"] == "chore"
    assert prefixes["github-actions"]["prefix"] == "ci"
    assert prefixes["pre-commit"]["prefix"] == "chore"


SDD_CHECK_KEYS = ("Controlli bloccanti", "Copertura", "Controlli di verifica aggiuntivi")


def _sdd_commands() -> list[str]:
    """Restituisce i comandi dei controlli scritti nella Configurazione SDD del ``CLAUDE.md``."""
    lines = (REPO_ROOT / "CLAUDE.md").read_text(encoding="utf-8").splitlines()
    return [
        command
        for line in lines
        if line.startswith(tuple(f"- {key}:" for key in SDD_CHECK_KEYS))
        for command in re.findall(r"`([^`]+)`", line)
    ]


@pytest.mark.criterio("01-C12")
def test_sdd_configuration_lists_the_seven_check_commands():
    # Senza comandi il confronto con CONTRIBUTING.md passerebbe a vuoto.
    assert len(_sdd_commands()) == len(set(_sdd_commands())) == 7  # noqa: PLR2004


@pytest.mark.criterio("01-C12")
def test_readme_declares_the_tool_unofficial():
    readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")

    assert "unofficial" in readme.lower()
    assert "not affiliated" in readme.lower()


@pytest.mark.criterio("01-C12")
@pytest.mark.parametrize("command", _sdd_commands())
def test_contributing_reports_the_check_commands_verbatim(command):
    contributing = (REPO_ROOT / "CONTRIBUTING.md").read_text(encoding="utf-8")

    assert command in contributing


@pytest.mark.criterio("01-C16")
def test_claude_md_has_nothing_left_to_prepare_in_spec_01():
    claude_md = (REPO_ROOT / "CLAUDE.md").read_text(encoding="utf-8")

    assert "da preparare nella spec 01" not in claude_md
    assert "da preparare con la spec 01" not in claude_md


# --- README su PyPI (spec 14) -------------------------------------------------------------------


@pytest.mark.criterio("14-C13")
@pytest.mark.parametrize("name", ["README.md", "README.it.md"])
def test_readme_has_no_relative_links(name):
    # PyPI mostra README.md come descrizione, e lì un link relativo non porta a nulla.
    readme = (REPO_ROOT / name).read_text(encoding="utf-8")
    targets = re.findall(r"\]\(([^)\s]+)", readme) + re.findall(
        r"^\[[^\]]+\]:\s*(\S+)", readme, re.M
    )

    assert targets
    assert [target for target in targets if not target.startswith("https://")] == []


@pytest.mark.criterio("14-C13")
@pytest.mark.parametrize("name", ["README.md", "README.it.md"])
def test_readme_shows_how_to_install_from_pypi(name):
    readme = (REPO_ROOT / name).read_text(encoding="utf-8")

    assert "https://pypi.org/project/pynteracta-dtm/" in readme
    assert "\nuv tool install pynteracta-dtm\n" in readme


# --- Procedura di rilascio e sicurezza (spec 14) ------------------------------------------------


def _section(text: str, title: str) -> str:
    """Il contenuto di una sezione Markdown, fino al titolo successivo dello stesso livello."""
    level = title.partition(" ")[0]
    after = text.split(f"\n{title}\n", maxsplit=1)[1]
    return re.split(rf"^{level} ", after, maxsplit=1, flags=re.MULTILINE)[0]


@pytest.fixture(scope="module")
def releasing() -> str:
    return _section((REPO_ROOT / "CONTRIBUTING.md").read_text(encoding="utf-8"), "## Releasing")


@pytest.mark.criterio("14-C15")
@pytest.mark.parametrize(
    ("title", "expected"),
    [
        (
            "### One-time setup",
            ["`release.yml`", "`pypi`", "`v*`", "required reviewer", "vulnerability reporting"],
        ),
        (
            "### Making a release",
            [
                "uv run semantic-release --noop version --print",
                "uv run semantic-release version --no-commit --no-tag --no-changelog --no-push "
                "--no-vcs-release --skip-build",
                "uv run git-cliff --tag v0.3.0 -o CHANGELOG.md",
                "git merge --no-ff release_0_3_0",
                "git tag -a v0.3.0",
                "git push origin v0.3.0",
                "--patch",
                "0.2.0",
                "uv tool install",
            ],
        ),
        ("### When a release stops halfway", ["Re-run failed jobs", "30 days", "never moved"]),
        ("### Withdrawing a version", ["yank", "patch"]),
    ],
)
def test_contributing_describes_each_part_of_a_release(releasing, title, expected):
    section = _section(releasing, title)

    assert [text for text in expected if text not in section] == []


@pytest.mark.criterio("14-C15")
def test_security_policy_is_private_and_covers_the_latest_minor():
    policy = (REPO_ROOT / "SECURITY.md").read_text(encoding="utf-8")

    assert "https://github.com/simodalla/pynteracta-dtm/security/advisories/new" in policy
    assert "latest minor version" in policy
    # La segnalazione passa da GitHub: nessun indirizzo di posta (RNF-003).
    assert not re.search(r"[\w.+-]+@[\w-]+\.\w+", policy)
