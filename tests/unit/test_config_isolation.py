# SPDX-License-Identifier: Apache-2.0
"""La configurazione non usa la rete né il portachiavi (spec 02).

La rete è chiusa dalla guardia del ``conftest.py``: un tentativo di connessione o di
risoluzione dei nomi fa fallire il test con ``NetworkAccessBlocked``. Il portachiavi è
raggiungibile solo attraverso ``keyring`` o ``pynteracta``: nessuno dei due deve essere
importato.
"""

import ast
import sys
from pathlib import Path

import pytest
from typer.testing import CliRunner

from pynteracta_dtm.cli import app
from pynteracta_dtm.config import resolve_profile

SRC = Path(__file__).resolve().parents[2] / "src"
FORBIDDEN = frozenset({"keyring", "pynteracta"})

runner = CliRunner()


def _imported_roots(path: Path) -> set[str]:
    roots: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            roots.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            roots.add(node.module.split(".")[0])
    return roots


@pytest.mark.criterio("02-C15")
def test_every_config_command_runs_without_network_or_keychain(tmp_path):
    path = tmp_path / "config.toml"
    commands = [
        ["config", "add-profile", "example"],
        ["config", "use-profile", "example"],
        ["config", "set", "project", "example-project-123"],
        ["config", "set", "session_dir", "~/example-sessions"],
        ["config", "set", "session_store", "file"],
        ["config", "get", "project"],
        ["--output", "json", "config", "list"],
        ["config", "list"],
        ["--output", "json", "config", "show"],
        ["config", "show"],
        ["config", "add-profile", "other"],
        ["config", "remove-profile", "other"],
    ]
    for command in commands:
        result = runner.invoke(app, ["--config-file", str(path), *command])
        assert result.exit_code == 0, (command, result.output, result.exception)

    assert resolve_profile(config_file=path).settings.project == "example-project-123"
    assert not FORBIDDEN & set(sys.modules)


@pytest.mark.criterio("02-C15")
def test_no_source_file_imports_the_keychain_or_pynteracta():
    offending = {
        str(path.relative_to(SRC)): sorted(_imported_roots(path) & FORBIDDEN)
        for path in sorted(SRC.rglob("*.py"))
        if _imported_roots(path) & FORBIDDEN
    }

    assert offending == {}
