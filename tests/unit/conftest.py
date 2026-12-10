# SPDX-License-Identifier: Apache-2.0
"""Fixture dei test unitari che riguardano il portachiavi (spec 03).

Ogni test parte con un portachiavi che non si può usare: ``keyring`` ha come backend quello
``fail``, che ``pynteracta`` rifiuta. Così un test che dimentica di simulare il portachiavi non
legge né scrive mai quello vero di chi lancia i test. I test che servono un portachiavi usano
``memory_keychain``.
"""

from __future__ import annotations

from collections.abc import Iterator

import keyring
import keyring.backend
import keyring.backends.fail
import pytest
from pynteracta import keychain as pynteracta_keychain
from pynteracta.keychain import Keychain


class MemoryBackend:
    """Backend di ``keyring`` in memoria: voci per ``(servizio, voce)``."""

    def __init__(self) -> None:
        self.entries: dict[tuple[str, str], str] = {}

    def get_password(self, service: str, username: str) -> str | None:
        return self.entries.get((service, username))

    def set_password(self, service: str, username: str, password: str) -> None:
        self.entries[(service, username)] = password

    def delete_password(self, service: str, username: str) -> None:
        self.entries.pop((service, username), None)


class RecordingKeyring(keyring.backend.KeyringBackend):
    """Backend di ``keyring`` che registra ogni accesso e non conserva nulla."""

    priority = 1

    def __init__(self) -> None:
        super().__init__()
        self.calls: list[str] = []

    def get_password(self, service: str, username: str) -> str | None:
        self.calls.append(f"get {service}")
        return None

    def set_password(self, service: str, username: str, password: str) -> None:
        self.calls.append(f"set {service}")

    def delete_password(self, service: str, username: str) -> None:
        self.calls.append(f"delete {service}")


@pytest.fixture(autouse=True)
def _no_system_keychain() -> Iterator[None]:
    """Mette ``keyring`` sul backend ``fail`` per la durata del test, poi ripristina."""
    previous = keyring.get_keyring()
    keyring.set_keyring(keyring.backends.fail.Keyring())
    try:
        yield
    finally:
        keyring.set_keyring(previous)


@pytest.fixture
def memory_keychain(monkeypatch: pytest.MonkeyPatch) -> MemoryBackend:
    """Un portachiavi in memoria al posto di quello di sistema, per ogni servizio."""
    backend = MemoryBackend()

    def open_service_keychain(service: str, **_: object) -> Keychain:
        return Keychain(backend, service)

    monkeypatch.setattr(pynteracta_keychain, "open_service_keychain", open_service_keychain)
    return backend


@pytest.fixture
def recording_keyring() -> RecordingKeyring:
    """Un backend di ``keyring`` che registra gli accessi, al posto di quello ``fail``."""
    backend = RecordingKeyring()
    keyring.set_keyring(backend)
    return backend
