# SPDX-License-Identifier: Apache-2.0
"""Fixture comuni a tutti i test."""

import pytest

TERMINAL_WIDTH = "100"


@pytest.fixture(autouse=True)
def _stable_cli_output(monkeypatch: pytest.MonkeyPatch) -> None:
    """Rende l'output della CLI indipendente dal terminale e dall'ambiente di chi lancia i test.

    Alcune shell e alcuni ambienti di CI esportano ``FORCE_COLOR`` o ``CLICOLOR_FORCE``, e Rich
    tratta ``GITHUB_ACTIONS`` come un terminale a colori anche con ``NO_COLOR``: le sequenze di
    escape spezzano i nomi delle opzioni nell'aiuto e fanno fallire i confronti sul testo. La
    larghezza fissa evita che l'aiuto vada a capo in punti diversi secondo il terminale.
    """
    monkeypatch.delenv("FORCE_COLOR", raising=False)
    monkeypatch.delenv("CLICOLOR_FORCE", raising=False)
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    monkeypatch.setenv("NO_COLOR", "1")
    monkeypatch.setenv("TERM", "dumb")
    monkeypatch.setenv("COLUMNS", TERMINAL_WIDTH)
    monkeypatch.setenv("TERMINAL_WIDTH", TERMINAL_WIDTH)
