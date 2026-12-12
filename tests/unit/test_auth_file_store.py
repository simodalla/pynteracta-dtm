# SPDX-License-Identifier: Apache-2.0
"""Custodia della sessione su file, a permessi stretti (spec 03)."""

import json
import os
import stat
import sys

import pytest

from pynteracta_dtm import _session_store
from pynteracta_dtm._session_store import FileStore, StoredSession
from pynteracta_dtm.exceptions import ConfigurationError

CLIENT_ID = "example-client.apps.googleusercontent.com"
SECRET = "CS-SECRET-example"
DIR_MODE = 0o700
FILE_MODE = 0o600
SESSION = StoredSession(
    refresh_token="RT-SECRET-example",
    email="user@example.com",
    login_at="2026-01-01T00:00:00+00:00",
)


def _mode(path):
    return stat.S_IMODE(path.stat().st_mode)


@pytest.fixture
def session_dir(tmp_path):
    return tmp_path / "missing" / "sessions"


@pytest.fixture
def saved(session_dir):
    store = FileStore(session_dir, "example")
    store.save(SESSION, CLIENT_ID, SECRET)
    return store


@pytest.mark.criterio("03-C08")
def test_save_creates_directory_0700_and_file_0600(session_dir, saved):
    path = session_dir / "example.json"

    assert _mode(session_dir) == DIR_MODE
    assert _mode(path) == FILE_MODE
    assert saved.location == str(path)


@pytest.mark.criterio("03-C08")
def test_file_holds_format_client_and_session(session_dir, saved):
    data = json.loads((session_dir / "example.json").read_text(encoding="utf-8"))

    assert data == {
        "format": 1,
        "client_id": CLIENT_ID,
        "client_secret": SECRET,
        "session": {
            "refresh_token": "RT-SECRET-example",
            "email": "user@example.com",
            "login_at": "2026-01-01T00:00:00+00:00",
        },
    }


@pytest.mark.criterio("03-C08")
def test_reads_back_session_and_secret_for_the_same_client(saved):
    assert saved.read_session() == SESSION
    assert saved.read_client_secret(CLIENT_ID) == SECRET
    assert saved.read_client_secret("other-client.apps.googleusercontent.com") is None


@pytest.mark.criterio("03-C08")
def test_failed_replace_keeps_the_previous_file_and_leaves_no_temporary(
    session_dir, saved, monkeypatch
):
    path = session_dir / "example.json"
    before = path.read_bytes()

    def broken_replace(*_):
        raise OSError("disk full")

    monkeypatch.setattr(_session_store.os, "replace", broken_replace)
    new = StoredSession(refresh_token="RT-SECRET-new", email=None, login_at="x")
    with pytest.raises(OSError, match="disk full"):
        saved.save(new, CLIENT_ID, SECRET)

    assert path.read_bytes() == before
    assert sorted(p.name for p in session_dir.iterdir()) == ["example.json"]


@pytest.mark.criterio("03-C08")
def test_delete_session_keeps_the_client_and_delete_client_secret_removes_the_file(
    session_dir, saved
):
    assert saved.delete_session() is True
    assert saved.read_session() is None
    assert saved.read_client_secret(CLIENT_ID) == SECRET
    assert saved.delete_session() is False

    assert saved.delete_client_secret(CLIENT_ID) is True
    assert not (session_dir / "example.json").exists()
    assert saved.delete_client_secret(CLIENT_ID) is False


@pytest.mark.criterio("03-C08")
def test_other_profiles_have_their_own_file(session_dir, saved):
    other = FileStore(session_dir, "other")

    assert other.read_session() is None
    other.save(SESSION, CLIENT_ID, SECRET)
    saved.delete_session()

    assert other.read_session() == SESSION


@pytest.mark.criterio("03-C08")
@pytest.mark.parametrize(
    ("content", "secret"),
    [
        ("not json", None),
        ("[]", None),
        ('{"format": 2, "client_id": "a", "client_secret": "b", "session": null}', None),
        # Client valido, sessione malformata: la sessione manca, il client resta.
        ('{"format": 1, "client_id": "a", "client_secret": "b", "session": {"email": "x"}}', "b"),
    ],
)
def test_unreadable_content_counts_as_no_session(tmp_path, content, secret):
    directory = tmp_path / "sessions"
    directory.mkdir(mode=0o700)
    path = directory / "example.json"
    path.write_text(content, encoding="utf-8")
    path.chmod(0o600)
    store = FileStore(directory, "example")

    assert store.read_session() is None
    assert store.read_client_secret("a") == secret
    # La sessione manca, ma la custodia dice perché: il file c'è e non si legge.
    problem = store.content_problem()
    assert str(path) in problem
    assert "sign in again" in problem
    assert content not in problem


@pytest.mark.criterio("03-C08")
def test_missing_or_valid_file_has_no_content_problem(session_dir, saved):
    assert saved.content_problem() is None
    saved.delete_session()
    assert saved.content_problem() is None
    saved.delete_client_secret(CLIENT_ID)
    assert saved.content_problem() is None


@pytest.mark.criterio("03-C13")
def test_forgetting_the_secret_of_another_client_keeps_the_file(session_dir, saved):
    other = "111111111111-other.apps.googleusercontent.com"

    assert saved.delete_client_secret(other) is False
    assert (session_dir / "example.json").exists()
    assert saved.read_client_secret(CLIENT_ID) == SECRET
    assert saved.read_session() == SESSION


@pytest.mark.criterio("03-C13")
def test_forgetting_the_secret_removes_an_unreadable_file(tmp_path):
    directory = tmp_path / "sessions"
    directory.mkdir(mode=0o700)
    path = directory / "example.json"
    path.write_text("not json", encoding="utf-8")
    path.chmod(0o600)

    assert FileStore(directory, "example").delete_client_secret(CLIENT_ID) is True
    assert not path.exists()


def _assert_refused(action, path, found):
    with pytest.raises(ConfigurationError) as raised:
        action()
    message = str(raised.value)
    assert str(path) in message
    assert found in message


@pytest.mark.criterio("03-C09")
@pytest.mark.parametrize("mode", [0o750, 0o701, 0o755, 0o777])
def test_directory_with_wider_permissions_is_refused(session_dir, saved, mode):
    path = session_dir / "example.json"
    before = path.read_bytes()
    session_dir.chmod(mode)
    try:
        for action in (saved.read_session, lambda: saved.save(SESSION, CLIENT_ID, SECRET)):
            _assert_refused(action, session_dir, f"{mode:04o}")
        assert _mode(session_dir) == mode
    finally:
        session_dir.chmod(0o700)
    assert path.read_bytes() == before


@pytest.mark.criterio("03-C09")
@pytest.mark.parametrize("mode", [0o644, 0o640, 0o604, 0o700])
def test_file_with_wider_permissions_is_refused(session_dir, saved, mode):
    path = session_dir / "example.json"
    before = path.read_bytes()
    path.chmod(mode)

    for action in (
        saved.read_session,
        lambda: saved.read_client_secret(CLIENT_ID),
        saved.delete_session,
        lambda: saved.save(SESSION, CLIENT_ID, SECRET),
    ):
        _assert_refused(action, path, f"{mode:04o}")
    assert _mode(path) == mode
    assert path.read_bytes() == before


@pytest.mark.criterio("03-C09")
def test_read_only_file_is_accepted(session_dir, saved):
    (session_dir / "example.json").chmod(0o400)

    assert saved.read_session() == SESSION


@pytest.mark.criterio("03-C09")
def test_files_of_another_user_are_refused(session_dir, saved, monkeypatch):
    monkeypatch.setattr(_session_store.os, "getuid", lambda: os.stat(session_dir).st_uid + 1)

    _assert_refused(saved.read_session, session_dir, "another user")


@pytest.mark.criterio("03-C09")
def test_session_dir_that_is_a_file_is_refused(tmp_path):
    not_a_directory = tmp_path / "sessions"
    not_a_directory.write_text("", encoding="utf-8")
    store = FileStore(not_a_directory, "example")

    _assert_refused(store.read_session, not_a_directory, "not a directory")
    _assert_refused(lambda: store.save(SESSION, CLIENT_ID, SECRET), not_a_directory, "directory")


@pytest.mark.criterio("03-C09")
def test_file_store_is_not_available_on_windows(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "platform", "win32")

    with pytest.raises(ConfigurationError, match="Windows"):
        FileStore(tmp_path, "example")


@pytest.mark.criterio("03-C13")
def test_forgetting_the_secret_keeps_a_file_of_another_format(tmp_path):
    # Un file scritto da una versione con un altro formato non si legge, ma non è da buttare.
    directory = tmp_path / "sessions"
    directory.mkdir(mode=0o700)
    path = directory / "example.json"
    content = {"format": 2, "client_id": CLIENT_ID, "client_secret": SECRET, "session": None}
    path.write_text(json.dumps(content), encoding="utf-8")
    path.chmod(0o600)

    assert FileStore(directory, "example").delete_client_secret(CLIENT_ID) is False
    assert path.exists()


@pytest.mark.criterio("03-C08")
def test_file_store_without_session_dir_is_a_configuration_error():
    from types import SimpleNamespace  # noqa: PLC0415

    resolved = SimpleNamespace(
        name="example", settings=SimpleNamespace(session_store="file", session_dir=None)
    )

    with pytest.raises(ConfigurationError, match="session_dir"):
        _session_store.open_store(resolved)
