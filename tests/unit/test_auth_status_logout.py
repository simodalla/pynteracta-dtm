# SPDX-License-Identifier: Apache-2.0
"""Stato e chiusura della sessione, dalla libreria e dalla CLI (spec 03)."""

import json

import google_fakes as gf
import httpx
import pytest
from google.api_core import exceptions as api_exceptions
from typer.testing import CliRunner

from pynteracta_dtm import _session_store, auth
from pynteracta_dtm.cli import app
from pynteracta_dtm.cli._common import EXIT_AUTH, EXIT_BIGQUERY, EXIT_CONFIG
from pynteracta_dtm.config import resolve_profile
from pynteracta_dtm.exceptions import BigQueryError, ConfigurationError


@pytest.fixture(autouse=True)
def _config_file_in_use(config_file, monkeypatch):
    """Il file dei profili di prova è quello in uso anche senza ``--config-file``.

    Così l'invito al login, che ripete ``--config-file`` solo per un file diverso da quello in
    uso, resta ``pynteracta-dtm auth login`` nei test che passano l'opzione.
    """
    monkeypatch.setenv("PYNTERACTA_DTM_CONFIG_FILE", str(config_file))


def _stored(resolve, profile="example"):
    store = _session_store.open_store(resolve(profile))
    store.save(
        _session_store.StoredSession(refresh_token=gf.REFRESH_TOKEN, email=gf.EMAIL, login_at="t"),
        gf.CLIENT_ID,
        gf.CLIENT_SECRET,
    )
    return store


# --- 03-C11: stato senza rete -----------------------------------------------------------------


@pytest.mark.criterio("03-C11")
def test_status_with_a_session_needs_no_network(resolve, store_kind, google):
    store = _stored(resolve)

    info = auth.session_status(resolve())

    assert info.profile == "example"
    assert info.store == store_kind
    assert info.location == store.location
    assert info.session is True
    assert info.account == gf.EMAIL
    assert info.login_at
    assert info.problem is None
    assert info.check is None
    assert gf.EMAIL not in repr(info)
    assert not google.calls


@pytest.mark.criterio("03-C11")
def test_status_without_a_session(resolve, store_kind, google):
    info = auth.session_status(resolve())

    assert info.session is False
    assert info.account is None
    assert info.problem is None
    assert not google.calls


@pytest.mark.criterio("03-C11")
def test_status_reports_an_unusable_keychain_as_a_problem(config_file, google):
    # Nessuna simulazione del portachiavi: resta il backend ``fail`` messo dal conftest.
    info = auth.session_status(resolve_profile("example", config_file=config_file))

    assert info.session is None
    assert info.store == "keychain"
    assert info.location == "pynteracta-dtm / google-session:example"
    assert "session_store" in info.problem
    assert not google.calls


@pytest.mark.criterio("03-C11")
@pytest.mark.parametrize("store_kind", ["file"])
def test_status_reports_wrong_permissions_as_a_problem(resolve, store_kind, tmp_path):
    store = _stored(resolve)
    path = tmp_path / "sessions" / "example.json"
    path.chmod(0o644)

    info = auth.session_status(resolve())

    assert info.session is None
    assert info.location == store.location
    assert "0644" in info.problem


# --- 03-C12: stato con controllo --------------------------------------------------------------


@pytest.mark.criterio("03-C12")
def test_check_renews_and_probes(resolve, store_kind, google, bigquery_probe):
    _stored(resolve)

    info = auth.session_status(resolve(), check=True)

    assert info.check == auth.CheckResult(ok=True, error=None, message=None)
    assert bigquery_probe.calls == [(gf.PROJECT, gf.READ_DATASET, gf.ACCESS_TOKEN)]


@pytest.mark.criterio("03-C12")
def test_check_without_a_session_is_a_session_failure(resolve, store_kind, google, bigquery_probe):
    info = auth.session_status(resolve(), check=True)

    assert info.check.ok is False
    assert info.check.error == "session"
    assert not google.calls
    assert bigquery_probe.calls == []


@pytest.mark.criterio("03-C12")
def test_check_with_a_rejected_session(resolve, store_kind, google, bigquery_probe):
    _stored(resolve)
    google.post(gf.TOKEN_URL).mock(return_value=gf.error_response("invalid_grant"))

    info = auth.session_status(resolve(), check=True)

    assert info.check.error == "session"
    assert "invalid_grant" in info.check.message


@pytest.mark.criterio("03-C12")
@pytest.mark.parametrize("failure", ["forbidden", "network"])
def test_check_with_bigquery_or_network_failure(
    resolve, store_kind, google, bigquery_probe, failure
):
    _stored(resolve)
    if failure == "forbidden":
        bigquery_probe.error = BigQueryError("BigQuery denied access")
    else:
        google.post(gf.TOKEN_URL).mock(side_effect=httpx.ConnectError("down"))

    info = auth.session_status(resolve(), check=True)

    assert info.check.ok is False
    assert info.check.error == "bigquery"


@pytest.mark.criterio("03-C12")
def test_check_probe_through_the_real_client(resolve, google, monkeypatch):
    from google.cloud import bigquery  # noqa: PLC0415

    _stored(resolve)

    def get_dataset(self, *args, **kwargs):
        raise api_exceptions.Forbidden("denied")

    monkeypatch.setattr(bigquery.Client, "get_dataset", get_dataset)

    info = auth.session_status(resolve(), check=True)

    assert info.check.error == "bigquery"
    assert gf.READ_DATASET in info.check.message


@pytest.mark.criterio("03-C09")
@pytest.mark.parametrize("store_kind", ["file"])
def test_check_with_wrong_permissions_is_a_configuration_error(resolve, store_kind, tmp_path):
    _stored(resolve)
    (tmp_path / "sessions").chmod(0o750)
    try:
        with pytest.raises(ConfigurationError, match="0750"):
            auth.session_status(resolve(), check=True)
    finally:
        (tmp_path / "sessions").chmod(0o700)


# --- 03-C13: chiusura -------------------------------------------------------------------------


@pytest.mark.criterio("03-C13")
def test_logout_removes_the_session_without_network_and_keeps_the_secret(
    resolve, store_kind, google
):
    store = _stored(resolve)
    other = _stored(resolve, "other")

    result = auth.logout(resolve())

    assert result == auth.LogoutResult(
        profile="example", removed=True, revoked=False, client_secret_removed=False
    )
    assert store.read_session() is None
    assert store.read_client_secret(gf.CLIENT_ID) == gf.CLIENT_SECRET
    assert other.read_session() is not None
    assert not google.calls


@pytest.mark.criterio("03-C13")
def test_logout_can_forget_the_client_secret(resolve, store_kind, google):
    store = _stored(resolve)

    result = auth.logout(resolve(), forget_client_secret=True)

    assert result.client_secret_removed is True
    assert store.read_client_secret(gf.CLIENT_ID) is None
    assert not google.calls


@pytest.mark.criterio("03-C13")
def test_logout_with_revoke_calls_google_and_removes_the_session(resolve, store_kind, google):
    store = _stored(resolve)

    result = auth.logout(resolve(), revoke=True)

    assert result.revoked is True
    assert result.removed is True
    assert store.read_session() is None
    revoke = [call for call in google.calls if str(call.request.url).startswith(gf.REVOKE_URL)]
    assert len(revoke) == 1


@pytest.mark.criterio("03-C13")
@pytest.mark.parametrize(
    "response",
    [httpx.Response(500), httpx.ConnectError("down")],
    ids=["server-error", "network"],
)
def test_failed_revocation_still_removes_the_session(resolve, store_kind, google, response):
    store = _stored(resolve)
    if isinstance(response, Exception):
        google.post(gf.REVOKE_URL).mock(side_effect=response)
    else:
        google.post(gf.REVOKE_URL).mock(return_value=response)

    with pytest.raises(BigQueryError, match="revocation"):
        auth.logout(resolve(), revoke=True, forget_client_secret=True)

    assert store.read_session() is None
    assert store.read_client_secret(gf.CLIENT_ID) is None


@pytest.mark.criterio("03-C13")
@pytest.mark.parametrize("revoke", [False, True])
def test_logout_without_a_session(resolve, store_kind, google, revoke):
    result = auth.logout(resolve(), revoke=revoke)

    assert result.removed is False
    assert result.revoked is False
    assert not google.calls


# --- Dalla CLI --------------------------------------------------------------------------------


runner = CliRunner()
STATUS_KEYS = {"profile", "store", "location", "session", "account", "login_at", "problem", "check"}


def _cli(config_file, *args):
    return runner.invoke(app, ["--config-file", str(config_file), *args])


@pytest.mark.criterio("03-C11")
def test_cli_status_table(config_file, resolve, store_kind, google):
    store = _stored(resolve)
    extra = _store_options(store_kind, config_file)

    result = _cli(config_file, *extra, "auth", "status")

    assert result.exit_code == 0, result.output
    for text in ("example", store_kind, gf.EMAIL, "yes"):
        assert text in result.stdout
    # Un percorso lungo va a capo nella tabella: la posizione si controlla nel JSON.
    if store_kind == "keychain":
        assert store.location in result.stdout
    assert not google.calls


@pytest.mark.criterio("03-C11")
def test_cli_status_json(config_file, resolve, store_kind, google):
    store = _stored(resolve)
    extra = _store_options(store_kind, config_file)

    result = _cli(config_file, *extra, "--output", "json", "auth", "status")

    assert result.exit_code == 0, result.output
    data = json.loads(result.stdout)
    assert set(data) == STATUS_KEYS
    assert data["session"] is True
    assert data["account"] == gf.EMAIL
    assert data["location"] == store.location
    assert data["check"] is None


@pytest.mark.criterio("03-C11")
def test_cli_status_with_unusable_keychain_exits_0(config_file, google):
    result = _cli(config_file, "--output", "json", "auth", "status")

    assert result.exit_code == 0, result.output
    data = json.loads(result.stdout)
    assert data["session"] is None
    assert "session_store" in data["problem"]


@pytest.mark.criterio("03-C09")
@pytest.mark.parametrize("store_kind", ["file"])
def test_cli_status_with_wrong_permissions(config_file, resolve, store_kind, tmp_path):
    _stored(resolve)
    (tmp_path / "sessions" / "example.json").chmod(0o644)
    extra = _store_options(store_kind, config_file)

    plain = _cli(config_file, *extra, "auth", "status")
    checked = _cli(config_file, *extra, "auth", "status", "--check")

    assert plain.exit_code == 0
    assert "0644" in plain.stdout
    assert checked.exit_code == EXIT_CONFIG
    assert "0644" in checked.stderr


@pytest.mark.criterio("03-C12")
def test_cli_status_check_ok(config_file, resolve, google, bigquery_probe):
    _stored(resolve)

    table = _cli(config_file, "auth", "status", "--check")
    as_json = _cli(config_file, "--output", "json", "auth", "status", "--check")

    assert table.exit_code == 0, table.output
    assert "ok" in table.stdout
    assert json.loads(as_json.stdout)["check"] == {"ok": True, "error": None, "message": None}


@pytest.mark.criterio("03-C12")
@pytest.mark.parametrize(
    ("failure", "code"),
    [
        ("missing", EXIT_AUTH),
        ("invalid_grant", EXIT_AUTH),
        ("forbidden", EXIT_BIGQUERY),
        ("network", EXIT_BIGQUERY),
    ],
)
def test_cli_status_check_failures(config_file, resolve, fakes, failure, code):
    google, bigquery_probe = fakes.google, fakes.probe
    if failure != "missing":
        _stored(resolve)
    if failure == "invalid_grant":
        google.post(gf.TOKEN_URL).mock(return_value=gf.error_response("invalid_grant"))
    elif failure == "forbidden":
        bigquery_probe.error = BigQueryError("BigQuery denied access")
    elif failure == "network":
        google.post(gf.TOKEN_URL).mock(side_effect=httpx.ConnectError("down"))

    result = _cli(config_file, "--output", "json", "auth", "status", "--check")

    assert result.exit_code == code
    assert json.loads(result.stdout)["check"]["ok"] is False
    if code == EXIT_AUTH:
        assert "Run 'pynteracta-dtm auth login'" in result.stderr


@pytest.mark.criterio("03-C14")
def test_cli_session_error_names_a_profile_that_is_not_the_current_one(
    config_file, resolve, google, bigquery_probe
):
    result = _cli(config_file, "--profile", "other", "auth", "status", "--check")

    assert result.exit_code == EXIT_AUTH
    assert "pynteracta-dtm --profile other auth login" in result.stderr


@pytest.mark.criterio("03-C14")
def test_cli_session_error_for_the_current_profile_has_no_profile_option(
    config_file, resolve, google, bigquery_probe
):
    result = _cli(config_file, "--profile", "example", "auth", "status", "--check")

    assert result.exit_code == EXIT_AUTH
    assert "Run 'pynteracta-dtm auth login'" in result.stderr


@pytest.mark.criterio("03-C13")
def test_cli_logout(config_file, resolve, store_kind, google):
    store = _stored(resolve)
    extra = _store_options(store_kind, config_file)

    result = _cli(config_file, *extra, "auth", "logout")
    again = _cli(config_file, *extra, "auth", "logout")

    assert result.exit_code == 0, result.output
    assert "Signed out of profile 'example'." in result.stdout
    assert store.read_session() is None
    assert store.read_client_secret(gf.CLIENT_ID) == gf.CLIENT_SECRET
    assert again.exit_code == 0
    assert "No session for profile 'example'." in again.stdout
    assert not google.calls


@pytest.mark.criterio("03-C13")
def test_cli_logout_revoke_and_forget(config_file, resolve, store_kind, google):
    store = _stored(resolve)
    extra = _store_options(store_kind, config_file)

    result = _cli(config_file, *extra, "auth", "logout", "--revoke", "--forget-client-secret")

    assert result.exit_code == 0, result.output
    assert "Session revoked at Google." in result.stdout
    assert "Client secret removed." in result.stdout
    assert store.read_client_secret(gf.CLIENT_ID) is None


@pytest.mark.criterio("03-C13")
def test_cli_failed_revocation_exits_5(config_file, resolve, store_kind, google):
    store = _stored(resolve)
    google.post(gf.REVOKE_URL).mock(return_value=httpx.Response(500))
    extra = _store_options(store_kind, config_file)

    result = _cli(config_file, *extra, "auth", "logout", "--revoke")

    assert result.exit_code == EXIT_BIGQUERY
    assert "revocation" in result.stderr
    assert store.read_session() is None


@pytest.mark.criterio("03-C09")
@pytest.mark.parametrize("store_kind", ["file"])
def test_cli_logout_with_wrong_permissions_exits_3(config_file, resolve, store_kind, tmp_path):
    _stored(resolve)
    (tmp_path / "sessions").chmod(0o750)
    try:
        result = _cli(config_file, *_store_options(store_kind, config_file), "auth", "logout")
    finally:
        (tmp_path / "sessions").chmod(0o700)

    assert result.exit_code == EXIT_CONFIG
    assert "0750" in result.stderr


@pytest.mark.criterio("03-C13")
def test_cli_revoke_help_warns_about_other_sessions():
    result = runner.invoke(app, ["auth", "logout", "--help"])

    assert result.exit_code == 0
    text = " ".join(result.stdout.split())
    assert "pynteracta" in text
    assert "same OAuth client" in text


def _store_options(store_kind, config_file):
    if store_kind == "file":
        return ["--session-store", "file", "--session-dir", str(config_file.parent / "sessions")]
    return []


# --- Secret condiviso fra profili e profilo del suggerimento di login ---------------------------


@pytest.fixture
def shared_config(config_file):
    """Tre profili: ``example`` e ``shared`` con lo stesso client, ``other`` con un altro."""
    with config_file.open("a", encoding="utf-8") as handle:
        handle.write(
            f'\n[profiles.shared]\nproject = "{gf.PROJECT}"\n'
            f'read_dataset = "{gf.READ_DATASET}"\ngoogle_client_id = "{gf.CLIENT_ID}"\n'
        )
    return config_file


@pytest.mark.criterio("03-C13")
@pytest.mark.usefixtures("google")
def test_forget_keeps_a_keychain_secret_shared_with_another_profile(shared_config, resolve):
    store = _stored(resolve)
    shared = _stored(resolve, "shared")

    result = auth.logout(resolve(), forget_client_secret=True)

    assert result.removed is True
    assert result.client_secret_removed is False
    assert result.client_secret_shared_with == ("shared",)
    assert store.read_session() is None
    assert shared.read_session() is not None
    assert shared.read_client_secret(gf.CLIENT_ID) == gf.CLIENT_SECRET


@pytest.mark.criterio("03-C13")
@pytest.mark.parametrize("store_kind", ["file"])
@pytest.mark.usefixtures("google")
def test_forget_removes_a_file_secret_even_if_another_profile_has_the_same_client(
    shared_config, resolve, store_kind
):
    store = _stored(resolve)

    result = auth.logout(resolve(), forget_client_secret=True)

    assert result.client_secret_removed is True
    assert result.client_secret_shared_with == ()
    assert store.read_client_secret(gf.CLIENT_ID) is None


@pytest.mark.criterio("03-C13")
@pytest.mark.usefixtures("google")
def test_cli_forget_says_the_shared_secret_was_kept(shared_config, resolve):
    _stored(resolve)

    result = _cli(shared_config, "auth", "logout", "--forget-client-secret")

    assert result.exit_code == 0, result.output
    assert "Client secret kept" in result.stdout
    assert "'shared'" in result.stdout
    assert "Client secret removed." not in result.stdout


@pytest.mark.criterio("03-C14")
@pytest.mark.usefixtures("resolve", "google", "bigquery_probe")
def test_cli_login_hint_names_the_profile_when_the_environment_picks_another(
    config_file, monkeypatch
):
    monkeypatch.setenv("PYNTERACTA_DTM_PROFILE", "other")

    chosen = _cli(config_file, "--profile", "example", "auth", "status", "--check")
    from_env = _cli(config_file, "auth", "status", "--check")

    assert chosen.exit_code == EXIT_AUTH
    assert "pynteracta-dtm --profile example auth login" in chosen.stderr
    assert from_env.exit_code == EXIT_AUTH
    assert "Run 'pynteracta-dtm auth login'" in from_env.stderr


# --- Contenuto non leggibile e chiusura dei client ------------------------------------------


@pytest.mark.criterio("03-C11")
def test_status_says_why_an_unreadable_session_is_missing(resolve, store_kind, tmp_path):
    store = _stored(resolve)
    if store_kind == "file":
        (tmp_path / "sessions" / "example.json").write_text("not json", encoding="utf-8")
    else:
        store.keychain.set(store.entry, "not json")

    info = auth.session_status(resolve())

    assert info.session is False
    assert "sign in again" in info.problem
    assert "not json" not in info.problem


@pytest.mark.criterio("03-C12")
def test_check_closes_the_http_session_and_the_bigquery_client(resolve, google, monkeypatch):
    import requests  # noqa: PLC0415
    from google.cloud import bigquery  # noqa: PLC0415

    _stored(resolve)
    closed = []
    monkeypatch.setattr(bigquery.Client, "get_dataset", lambda self, *a, **k: None)
    monkeypatch.setattr(bigquery.Client, "close", lambda self: closed.append("bigquery"))
    real_close = requests.Session.close

    def session_close(self):
        closed.append("requests")
        real_close(self)

    monkeypatch.setattr(requests.Session, "close", session_close)

    info = auth.session_status(resolve(), check=True)

    assert info.check.ok is True
    assert "bigquery" in closed
    assert "requests" in closed


@pytest.mark.criterio("03-C14")
@pytest.mark.usefixtures("resolve", "google", "bigquery_probe")
def test_cli_login_hint_repeats_the_config_file_and_the_profile_options(config_file, tmp_path):
    # Il comando suggerito deve agire sulla stessa configurazione del comando fallito: file di
    # configurazione e override del profilo dati sulla riga di comando si ripetono.
    elsewhere = tmp_path / "elsewhere.toml"
    elsewhere.write_text(config_file.read_text(encoding="utf-8"), encoding="utf-8")
    sessions = tmp_path / "my sessions"

    result = _cli(
        elsewhere,
        "--session-store",
        "file",
        "--session-dir",
        str(sessions),
        "auth",
        "status",
        "--check",
    )

    assert result.exit_code == EXIT_AUTH
    hint = result.stderr.split("Run '", 1)[1].split("'.", 1)[0]
    assert hint.startswith(f"pynteracta-dtm --config-file {elsewhere} ")
    assert "--session-store file" in hint
    assert f"--session-dir '{sessions}'" in hint
    assert hint.endswith(" auth login")


@pytest.mark.criterio("03-C14")
@pytest.mark.usefixtures("resolve", "google", "bigquery_probe")
def test_cli_login_hint_omits_the_config_file_when_it_is_the_one_in_use(config_file):
    result = _cli(config_file, "auth", "status", "--check")

    assert result.exit_code == EXIT_AUTH
    assert "Run 'pynteracta-dtm auth login'" in result.stderr


@pytest.mark.criterio("03-C13")
def test_logout_removes_a_session_that_is_not_valid(resolve, store_kind, tmp_path, google):
    # Lo stato invita a rifare il login; la chiusura deve comunque poter togliere la voce.
    store = _stored(resolve)
    if store_kind == "file":
        path = tmp_path / "sessions" / "example.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        data["session"] = {"refresh_token": 42}
        path.write_text(json.dumps(data), encoding="utf-8")
    else:
        store.keychain.set(store.entry, "not json")

    result = auth.logout(resolve())
    info = auth.session_status(resolve())

    assert result.removed is True
    assert info.session is False
    assert info.problem is None
    assert store.read_client_secret(gf.CLIENT_ID) == gf.CLIENT_SECRET
    assert not google.calls


@pytest.mark.criterio("03-C13")
@pytest.mark.parametrize("store_kind", ["file"])
def test_failed_revocation_is_reported_even_if_removing_the_file_fails(
    resolve, store_kind, google, monkeypatch
):
    _stored(resolve)
    google.post(gf.REVOKE_URL).mock(return_value=httpx.Response(500))

    def refuse(self):
        raise ConfigurationError("example.json: permissions 0644, expected 0600")

    monkeypatch.setattr(_session_store.FileStore, "delete_session", refuse)

    with pytest.raises(ConfigurationError) as raised:
        auth.logout(resolve(), revoke=True)

    assert "permissions 0644" in str(raised.value)
    assert "revocation" in str(raised.value)


@pytest.mark.criterio("03-C11")
def test_status_reports_a_store_that_fails_while_explaining_the_content(
    resolve, store_kind, monkeypatch
):
    store_class = _session_store.FileStore if store_kind == "file" else _session_store.KeychainStore

    def broken(self):
        raise ConfigurationError("the keychain is locked")

    monkeypatch.setattr(store_class, "content_problem", broken)

    info = auth.session_status(resolve())

    assert info.session is None
    assert info.problem == "the keychain is locked"
