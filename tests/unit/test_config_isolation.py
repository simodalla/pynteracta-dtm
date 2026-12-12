# SPDX-License-Identifier: Apache-2.0
"""La configurazione non usa la rete né il portachiavi (spec 02).

La rete è chiusa dalla guardia del ``conftest.py``: un tentativo di connessione o di
risoluzione dei nomi fa fallire il test con ``NetworkAccessBlocked``. Il portachiavi è
sostituito da un backend di ``keyring`` che registra ogni accesso: dopo i comandi ``config``
l'elenco degli accessi deve essere vuoto.

Fino alla spec 02 il test controllava anche che ``keyring`` e ``pynteracta`` non fossero
importati. Con la spec 03 il pacchetto li importa per l'autenticazione; il criterio 02-C15,
che parla di accessi e non di import, si prova con il backend che registra (piano 03).
"""

import pytest
from typer.testing import CliRunner

from pynteracta_dtm.cli import app
from pynteracta_dtm.config import resolve_profile

runner = CliRunner()


@pytest.mark.criterio("02-C15")
def test_every_config_command_runs_without_network_or_keychain(tmp_path, recording_keyring):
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
    assert recording_keyring.calls == []
