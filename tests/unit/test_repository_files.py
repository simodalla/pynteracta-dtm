# SPDX-License-Identifier: Apache-2.0
"""File di configurazione del repository: pre-commit, workflow, documenti (spec 01).

Questi test leggono i file e ne controllano il contenuto. Non sostituiscono la prova sul campo
(hook installati, CI e Pages su GitHub), che la spec 01 lascia alla verifica manuale: danno a
ogni criterio un test tracciabile anche prima che il repository sia su GitHub.
"""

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
