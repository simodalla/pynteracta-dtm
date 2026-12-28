# SPDX-License-Identifier: Apache-2.0
"""Workflow di rilascio: avvio, ordine dei passi e permessi (spec 14).

Questi test leggono i file YAML. Che cosa succede davvero su GitHub e su PyPI si vede solo con un
rilascio, e la spec 14 lo lascia alla verifica manuale.
"""

from pathlib import Path
from typing import Any

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
WORKFLOWS = REPO_ROOT / ".github" / "workflows"
RELEASE_SCRIPT = "scripts/release.py"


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
