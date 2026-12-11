# SPDX-License-Identifier: Apache-2.0
"""Custodia della sessione nel portachiavi di sistema e scelta della custodia (spec 03)."""

import json
import os

import keyring
import keyring.backend
import pytest

from pynteracta_dtm._session_store import (
    FileStore,
    KeychainStore,
    StoredSession,
    open_store,
)
from pynteracta_dtm.config import resolve_profile
from pynteracta_dtm.exceptions import ConfigurationError

SERVICE = "pynteracta-dtm"
CLIENT_ID = "example-client.apps.googleusercontent.com"
SECRET = "CS-SECRET-example"
SESSION = StoredSession(refresh_token="RT-SECRET-example", email="user@example.com", login_at="")


class UnknownKeyring(keyring.backend.KeyringBackend):
    """Un backend di un modulo che ``pynteracta`` non accetta.

    Non è ``viable``: si imposta solo a mano, e ``keyring`` non deve sceglierlo da sé (vedi
    ``RecordingKeyring`` nel conftest).
    """

    priority = 1
    viable = False

    def get_password(self, service, username):
        return None

    def set_password(self, service, username, password):
        raise AssertionError("must not be written")

    def delete_password(self, service, username):
        raise AssertionError("must not be deleted")


def _resolved(tmp_path, **overrides):
    return resolve_profile("example", config_file=tmp_path / "config.toml", overrides=overrides)


@pytest.fixture
def config(tmp_path):
    (tmp_path / "config.toml").write_text("[profiles.example]\n[profiles.other]\n", "utf-8")


@pytest.mark.criterio("03-C10")
def test_keychain_store_uses_its_own_service_and_profile_entry(memory_keychain):
    store = KeychainStore("example")
    store.save(SESSION, CLIENT_ID, SECRET)

    raw = memory_keychain.entries[(SERVICE, "google-session:example")]
    assert json.loads(raw)["refresh_token"] == "RT-SECRET-example"
    assert memory_keychain.entries[(SERVICE, f"google-client-secret:{CLIENT_ID}")] == SECRET
    assert store.location == "pynteracta-dtm / google-session:example"
    read = store.read_session()
    assert read is not None
    assert (read.refresh_token, read.email) == ("RT-SECRET-example", "user@example.com")
    assert read.login_at
    assert store.read_client_secret(CLIENT_ID) == SECRET


@pytest.mark.criterio("03-C13")
def test_deleting_a_profile_session_leaves_other_profiles_and_the_secret(memory_keychain):
    example, other = KeychainStore("example"), KeychainStore("other")
    example.save(SESSION, CLIENT_ID, SECRET)
    other.save(SESSION, CLIENT_ID, SECRET)

    assert example.delete_session() is True
    assert example.read_session() is None
    assert other.read_session() is not None
    assert example.read_client_secret(CLIENT_ID) == SECRET
    assert example.delete_session() is False

    assert example.delete_client_secret(CLIENT_ID) is True
    assert example.read_client_secret(CLIENT_ID) is None


@pytest.mark.criterio("03-C10")
def test_open_store_follows_session_store(tmp_path, config, memory_keychain):
    assert isinstance(open_store(_resolved(tmp_path)), KeychainStore)
    store = open_store(
        _resolved(tmp_path, session_store="file", session_dir=str(tmp_path / "sessions"))
    )
    assert isinstance(store, FileStore)
    assert store.location == str(tmp_path / "sessions" / "example.json")


@pytest.mark.criterio("03-C10")
@pytest.mark.parametrize("backend", [None, UnknownKeyring], ids=["fail", "unknown"])
def test_unusable_keychain_is_refused_without_falling_back_to_a_file(tmp_path, config, backend):
    if backend is not None:
        keyring.set_keyring(backend())
    before = sorted(os.walk(tmp_path))

    with pytest.raises(ConfigurationError) as raised:
        open_store(_resolved(tmp_path))

    assert "session_store" in str(raised.value)
    assert sorted(os.walk(tmp_path)) == before
    home = os.environ["HOME"]
    assert not [name for _, _, names in os.walk(home) for name in names if name.endswith(".json")]
