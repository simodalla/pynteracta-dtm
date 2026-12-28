# SPDX-License-Identifier: Apache-2.0
"""Workflow di rilascio: avvio, ordine dei passi e permessi (spec 14).

Questi test leggono i file YAML. Che cosa succede davvero su GitHub e su PyPI si vede solo con un
rilascio, e la spec 14 lo lascia alla verifica manuale.
"""

import re
from pathlib import Path
from typing import Any

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
WORKFLOWS = REPO_ROOT / ".github" / "workflows"
RELEASE_SCRIPT = "scripts/release.py"
PYPI_ACTION = "pypa/gh-action-pypi-publish"
GITHUB_ACTION = "softprops/action-gh-release"


def _load(name: str) -> dict[Any, Any]:
    return yaml.safe_load((WORKFLOWS / name).read_text(encoding="utf-8"))


def _triggers(workflow: dict[Any, Any]) -> dict[str, Any]:
    # In YAML 1.1 la chiave `on` è un booleano, e PyYAML la legge come `True`.
    return workflow.get("on", workflow.get(True))


def _needs(job: dict[str, Any]) -> set[str]:
    needs = job.get("needs", [])
    return {needs} if isinstance(needs, str) else set(needs)


def _ancestors(jobs: dict[str, Any], name: str) -> set[str]:
    """Tutti i job che devono riuscire prima di ``name``, anche tramite altri."""
    direct = _needs(jobs[name])
    return direct.union(*(_ancestors(jobs, other) for other in direct))


def _runs(job: dict[str, Any]) -> str:
    return "\n".join(step["run"] for step in job.get("steps", []) if "run" in step)


def _uses(job: dict[str, Any], action: str) -> list[dict[str, Any]]:
    return [s for s in job.get("steps", []) if s.get("uses", "").partition("@")[0] == action]


@pytest.fixture(scope="module")
def release() -> dict[Any, Any]:
    return _load("release.yml")


@pytest.fixture(scope="module")
def jobs(release) -> dict[str, Any]:
    return release["jobs"]


# --- Avvio e controlli ------------------------------------------------------------------------


@pytest.mark.criterio("14-C01")
def test_only_the_push_of_a_version_tag_starts_a_release(release):
    assert _triggers(release) == {"push": {"tags": ["v*"]}}


@pytest.mark.criterio("14-C01")
def test_runs_of_the_same_tag_never_overlap(release):
    assert "github.ref" in release["concurrency"]["group"]
    assert release["concurrency"]["cancel-in-progress"] is False


@pytest.mark.criterio("14-C02")
def test_the_tag_is_checked_before_anything_else(jobs):
    checkout = _uses(jobs["tag"], "actions/checkout")[0]

    # Serve tutta la storia, per sapere se il commit sta su main.
    assert checkout["with"]["fetch-depth"] == 0
    assert f'{RELEASE_SCRIPT} check-tag "$GITHUB_REF_NAME"' in _runs(jobs["tag"])
    assert _needs(jobs["tag"]) == set()
    for name in jobs.keys() - {"tag"}:
        assert "tag" in _ancestors(jobs, name), name


@pytest.mark.criterio("14-C02")
def test_no_command_contains_a_value_chosen_by_who_pushes(jobs):
    # Il nome di un tag può contenere caratteri della shell: arriva da una variabile d'ambiente.
    for name, job in jobs.items():
        assert "${{" not in _runs(job), name


@pytest.mark.criterio("14-C03")
def test_a_release_runs_the_same_checks_as_the_ci(jobs):
    assert jobs["ci"]["uses"] == "./.github/workflows/ci.yml"
    assert "workflow_call" in _triggers(_load("ci.yml"))


@pytest.mark.criterio("14-C04")
def test_the_tests_run_with_the_oldest_and_the_newest_pynteracta(jobs):
    compat = jobs["compat"]
    commands = _runs(compat)

    assert compat["strategy"]["matrix"] == {"pynteracta": ["minimum", "latest"]}
    # Un giro fallito non nasconde l'esito dell'altro.
    assert compat["strategy"]["fail-fast"] is False
    assert f"{RELEASE_SCRIPT} min-pynteracta" in commands
    assert '"pynteracta[google]==$minimum"' in commands
    assert "--upgrade-package pynteracta" in commands
    assert "uv pip show pynteracta" in commands
    # Senza `--no-sync` uv rimetterebbe la versione del lock prima dei test.
    assert 'uv run --no-sync pytest -m "not integration"' in commands


@pytest.mark.criterio("14-C03")
@pytest.mark.criterio("14-C04")
@pytest.mark.criterio("14-C09")
def test_checks_can_only_read(release, jobs):
    assert release["permissions"] == {"contents": "read"}
    for name in ("tag", "ci", "compat"):
        assert "permissions" not in jobs[name]
        # Un controllo saltato o ignorato non deve contare come passato.
        assert "if" not in jobs[name]
        assert "continue-on-error" not in jobs[name]


# --- Pubblicazione ----------------------------------------------------------------------------


@pytest.mark.criterio("14-C03")
@pytest.mark.criterio("14-C04")
@pytest.mark.criterio("14-C05")
def test_nothing_is_published_before_checks_and_approval(jobs):
    assert {"tag", "ci", "compat"} <= _ancestors(jobs, "pypi")
    # L'approvazione è una regola dell'ambiente `pypi`, impostata su GitHub.
    assert jobs["pypi"]["environment"]["name"] == "pypi"
    assert [name for name, job in jobs.items() if _uses(job, PYPI_ACTION)] == ["pypi"]
    assert [name for name, job in jobs.items() if _uses(job, GITHUB_ACTION)] == ["github-release"]


@pytest.mark.criterio("14-C05")
@pytest.mark.criterio("14-C07")
def test_the_github_release_comes_after_pypi(jobs):
    assert _needs(jobs["github-release"]) == {"pypi"}
    for name in ("pypi", "github-release"):
        # Un `if` sul job, per esempio `always()`, lo farebbe partire anche dopo un errore.
        assert "if" not in jobs[name]


@pytest.mark.criterio("14-C06")
def test_what_is_published_is_what_the_ci_built_and_checked(jobs):
    build = _load("ci.yml")["jobs"]["build"]
    steps = [step.get("run") or step["uses"].partition("@")[0] for step in build["steps"]]
    check = steps.index("uv run python scripts/check_dist.py dist")

    assert steps.index("uv build") < check < steps.index("actions/upload-artifact")
    assert _uses(build, "actions/upload-artifact")[0]["with"]["name"] == "dist"
    for name, job in jobs.items():
        assert "uv build" not in _runs(job), name
        assert not _uses(job, "actions/upload-artifact"), name
    for name in ("pypi", "github-release"):
        download = _uses(jobs[name], "actions/download-artifact")[0]
        assert download["with"] == {"name": "dist", "path": "dist"}


@pytest.mark.criterio("14-C06")
@pytest.mark.criterio("14-C07")
def test_the_github_release_has_the_files_of_pypi_and_the_notes(jobs):
    job = jobs["github-release"]
    commands = _runs(job)
    steps = job["steps"]
    publish = _uses(job, GITHUB_ACTION)[0]
    compare = next(step for step in steps if "check-pypi" in step.get("run", ""))

    assert f'{RELEASE_SCRIPT} check-pypi "${{GITHUB_REF_NAME#v}}" dist' in commands
    assert f'{RELEASE_SCRIPT} notes "${{GITHUB_REF_NAME#v}}" > notes.md' in commands
    assert steps.index(compare) < steps.index(publish)
    assert publish["with"]["body_path"] == "notes.md"
    assert publish["with"]["files"].split() == ["dist/*.whl", "dist/*.tar.gz"]
    assert publish["with"]["fail_on_unmatched_files"] is True


@pytest.mark.criterio("14-C08")
def test_files_already_on_pypi_are_accepted_only_when_a_person_reruns(jobs):
    publish = _uses(jobs["pypi"], PYPI_ACTION)[0]

    assert publish["with"]["skip-existing"] == "${{ github.run_attempt > 1 }}"


@pytest.mark.criterio("14-C08")
def test_publishing_never_retries_by_itself(jobs):
    for name in ("pypi", "github-release"):
        text = yaml.safe_dump(jobs[name])
        assert "retry" not in text.lower()
        assert "continue-on-error" not in text


@pytest.mark.criterio("14-C09")
def test_each_publishing_job_has_only_its_own_permission(jobs):
    assert jobs["pypi"]["permissions"] == {"id-token": "write"}
    assert jobs["github-release"]["permissions"] == {"contents": "write"}
    # Il job che ottiene la credenziale di PyPI non esegue codice del repository.
    assert not _uses(jobs["pypi"], "actions/checkout")
    assert _runs(jobs["pypi"]) == ""


@pytest.mark.criterio("14-C09")
@pytest.mark.parametrize("name", sorted(path.name for path in WORKFLOWS.glob("*.yml")))
def test_no_workflow_uses_a_stored_credential(name):
    text = (WORKFLOWS / name).read_text(encoding="utf-8")

    assert "secrets." not in text
    assert "secrets: inherit" not in text
    assert not re.search(r"^\s*(password|user|token):", text, re.MULTILINE)


@pytest.mark.criterio("14-C09")
def test_publishing_actions_are_pinned_to_a_commit(jobs):
    for name, action in (("pypi", PYPI_ACTION), ("github-release", GITHUB_ACTION)):
        assert re.fullmatch(rf"{action}@[0-9a-f]{{40}}", _uses(jobs[name], action)[0]["uses"])
