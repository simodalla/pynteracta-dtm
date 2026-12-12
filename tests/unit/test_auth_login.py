# SPDX-License-Identifier: Apache-2.0
"""Login Google verso BigQuery, dalla libreria e dalla CLI (spec 03)."""

import dataclasses
import json
import socket
import urllib.parse
import webbrowser

import google_fakes as gf
import httpx
import pytest
from google.api_core import exceptions as api_exceptions
from google.cloud import bigquery
from pynteracta import google_oauth
from typer.testing import CliRunner

from pynteracta_dtm import _session_store, auth
from pynteracta_dtm.cli import app
from pynteracta_dtm.cli._common import EXIT_AUTH, EXIT_BIGQUERY, EXIT_CONFIG, EXIT_USAGE
from pynteracta_dtm.exceptions import AuthenticationError, BigQueryError, ConfigurationError


def _read_store(resolve):
    store = _session_store.open_store(resolve())
    return store.read_session(), store.read_client_secret(gf.CLIENT_ID)


@pytest.fixture
def ok(google, browser, bigquery_probe):
    """Google, browser e BigQuery che rispondono bene."""
    return google


def _login(resolve, **kwargs):
    kwargs.setdefault("ask_client_secret", lambda: gf.CLIENT_SECRET)
    kwargs.setdefault("timeout", 10)
    return auth.login(resolve(), **kwargs)


# --- 03-C01 ----------------------------------------------------------------------------------


@pytest.mark.criterio("03-C01")
def test_consent_asks_exactly_bigquery_and_email_in_order(resolve, ok, browser):
    _login(resolve)

    params = gf.consent_params(browser.urls[0])
    assert params["scope"] == f"{gf.BIGQUERY_SCOPE} email"
    assert auth.SCOPES == (gf.BIGQUERY_SCOPE, "email")


@pytest.mark.criterio("03-C01")
def test_successful_login_saves_the_session_in_the_profile_entry(resolve, ok, memory_keychain):
    result = _login(resolve)

    raw = memory_keychain.entries[("pynteracta-dtm", "google-session:example")]
    assert json.loads(raw)["refresh_token"] == gf.REFRESH_TOKEN
    assert json.loads(raw)["email"] == gf.EMAIL
    assert result.profile == "example"
    assert result.account == gf.EMAIL
    assert result.store == "keychain"
    assert result.location == "pynteracta-dtm / google-session:example"
    assert gf.EMAIL not in repr(result)


@pytest.mark.criterio("03-C01")
def test_successful_login_with_the_file_store(tmp_path, config_file, ok, monkeypatch):
    from pynteracta_dtm.config import resolve_profile  # noqa: PLC0415

    resolved = resolve_profile(
        "example",
        config_file=config_file,
        overrides={"session_store": "file", "session_dir": str(tmp_path / "s")},
    )

    result = auth.login(resolved, ask_client_secret=lambda: gf.CLIENT_SECRET, timeout=10)

    data = json.loads((tmp_path / "s" / "example.json").read_text(encoding="utf-8"))
    assert data["session"]["refresh_token"] == gf.REFRESH_TOKEN
    assert data["client_secret"] == gf.CLIENT_SECRET
    assert result.store == "file"


# --- 03-C02 ----------------------------------------------------------------------------------


@pytest.mark.criterio("03-C02")
def test_client_file_provides_the_secret(resolve, ok, tmp_path):
    client_file = gf.write_client_file(tmp_path / "client.json")

    _login(resolve, client_file=client_file, ask_client_secret=None)

    form = urllib.parse.parse_qs(ok.calls[0].request.content.decode())
    assert form["client_secret"] == [gf.CLIENT_SECRET]
    assert _read_store(resolve)[1] == gf.CLIENT_SECRET


@pytest.mark.criterio("03-C02")
def test_client_file_of_another_client_stops_before_the_browser(resolve, ok, browser, tmp_path):
    client_file = gf.write_client_file(
        tmp_path / "client.json", client_id="111111111111-other.apps.googleusercontent.com"
    )

    with pytest.raises(ConfigurationError, match="google_client_id"):
        _login(resolve, client_file=client_file)

    assert browser.urls == []
    assert not ok.calls


@pytest.mark.criterio("03-C02")
def test_secret_is_asked_only_when_missing_or_replaced(resolve, ok):
    asked = []

    def ask():
        asked.append(1)
        return gf.CLIENT_SECRET

    _login(resolve, ask_client_secret=ask)
    _login(resolve, ask_client_secret=ask)
    assert len(asked) == 1

    _login(resolve, ask_client_secret=lambda: "CS-SECRET-0002", replace_client_secret=True)
    assert _read_store(resolve)[1] == "CS-SECRET-0002"


@pytest.mark.criterio("03-C02")
@pytest.mark.parametrize("ask", [None, lambda: "   "], ids=["no-way", "empty"])
def test_missing_secret_is_a_configuration_error(resolve, ok, browser, ask):
    with pytest.raises(ConfigurationError, match="client secret"):
        _login(resolve, ask_client_secret=ask)

    assert browser.urls == []


# --- 03-C03 ----------------------------------------------------------------------------------


@pytest.mark.criterio("03-C03")
@pytest.mark.parametrize(
    "scope",
    [gf.BIGQUERY_SCOPE, "openid https://www.googleapis.com/auth/userinfo.email", "email", None],
    ids=["no-email", "no-bigquery", "email-only", "absent"],
)
def test_missing_granted_scope_fails_and_saves_nothing(resolve, ok, scope, memory_keychain):
    ok.post(gf.TOKEN_URL).mock(return_value=gf.token_response(scope=scope))

    with pytest.raises(AuthenticationError, match="scope"):
        _login(resolve)

    assert memory_keychain.entries == {}


@pytest.mark.criterio("03-C03")
@pytest.mark.parametrize(
    "scope",
    [
        f"email {gf.BIGQUERY_SCOPE}",
        f"{gf.BIGQUERY_SCOPE} openid https://www.googleapis.com/auth/userinfo.email",
    ],
)
def test_granted_scopes_are_compared_as_a_set(resolve, ok, scope):
    ok.post(gf.TOKEN_URL).mock(return_value=gf.token_response(scope=scope))

    assert _login(resolve).account == gf.EMAIL


# --- 03-C04 ----------------------------------------------------------------------------------


@pytest.mark.criterio("03-C04")
@pytest.mark.parametrize(
    "error",
    [
        api_exceptions.Forbidden("denied"),
        api_exceptions.NotFound("missing"),
        api_exceptions.ServiceUnavailable("down"),
        ConnectionError("network"),
    ],
    ids=["forbidden", "not-found", "unavailable", "network"],
)
@pytest.mark.usefixtures("google", "browser")
def test_failed_probe_saves_nothing_and_names_project_and_dataset(
    resolve, monkeypatch, memory_keychain, error
):
    def get_dataset(self, *args, **kwargs):
        raise error

    monkeypatch.setattr(bigquery.Client, "get_dataset", get_dataset)

    with pytest.raises(BigQueryError) as raised:
        _login(resolve)

    assert gf.PROJECT in str(raised.value)
    assert gf.READ_DATASET in str(raised.value)
    assert memory_keychain.entries == {}


@pytest.mark.criterio("03-C04")
def test_probe_reads_the_read_dataset_with_the_exchanged_token(
    resolve, google, browser, monkeypatch
):
    seen = []

    def get_dataset(self, dataset_ref, *args, **kwargs):
        seen.append((self.project, str(dataset_ref), self._credentials.token))

    monkeypatch.setattr(bigquery.Client, "get_dataset", get_dataset)

    _login(resolve)

    assert seen == [(gf.PROJECT, f"{gf.PROJECT}.{gf.READ_DATASET}", gf.ACCESS_TOKEN)]


@pytest.mark.criterio("03-C04")
def test_probe_receives_profile_values(resolve, ok, bigquery_probe):
    _login(resolve)

    assert bigquery_probe.calls == [(gf.PROJECT, gf.READ_DATASET, gf.ACCESS_TOKEN)]


# --- 03-C05 ----------------------------------------------------------------------------------


@pytest.mark.criterio("03-C05")
@pytest.mark.parametrize("field", ["google_client_id", "project", "read_dataset"])
@pytest.mark.usefixtures("memory_keychain")
def test_missing_profile_field_stops_before_browser_listener_and_network(
    tmp_path, google, browser, monkeypatch, field
):
    from pynteracta_dtm.config import resolve_profile  # noqa: PLC0415

    values = {
        "project": gf.PROJECT,
        "read_dataset": gf.READ_DATASET,
        "google_client_id": gf.CLIENT_ID,
    }
    del values[field]
    path = tmp_path / "config.toml"
    path.write_text(
        "[profiles.example]\n" + "".join(f'{k} = "{v}"\n' for k, v in values.items()), "utf-8"
    )

    def no_bind(*_):
        raise AssertionError("nothing may listen")

    monkeypatch.setattr(socket.socket, "bind", no_bind)

    with pytest.raises(ConfigurationError, match=field):
        auth.login(resolve_profile("example", config_file=path), ask_client_secret=lambda: "x")

    assert browser.urls == []
    assert not google.calls


# --- 03-C06 ----------------------------------------------------------------------------------


@pytest.fixture
def previous(resolve, store_kind):
    """Una sessione A già custodita."""
    store = _session_store.open_store(resolve())
    store.save(
        _session_store.StoredSession(
            refresh_token="RT-SECRET-A", email="a@example.com", login_at="t"
        ),
        gf.CLIENT_ID,
        gf.CLIENT_SECRET,
    )
    return store


def _state(store):
    session = store.read_session()
    return session.refresh_token, session.email, store.read_client_secret(gf.CLIENT_ID)


@pytest.mark.criterio("03-C06")
@pytest.mark.parametrize(
    "failure", ["denied", "scope", "probe", "invalid_client", "interrupt", "timeout"]
)
def test_failed_login_leaves_the_previous_session_untouched(
    resolve, previous, fakes, monkeypatch, failure
):
    before = _state(previous)
    if failure == "denied":
        fakes.browser.query = {"error": "access_denied"}
    elif failure == "scope":
        fakes.google.post(gf.TOKEN_URL).mock(return_value=gf.token_response(scope="email"))
    elif failure == "probe":
        fakes.probe.error = BigQueryError("example")
    elif failure == "invalid_client":
        response = gf.error_response("invalid_client", status=401)
        fakes.google.post(gf.TOKEN_URL).mock(return_value=response)
    elif failure == "timeout":
        fakes.browser.follow = False
    else:

        def interrupt(*_):
            raise KeyboardInterrupt

        monkeypatch.setattr(webbrowser, "open", interrupt)

    with pytest.raises((AuthenticationError, BigQueryError, KeyboardInterrupt)):
        _login(
            resolve,
            replace_client_secret=True,
            ask_client_secret=lambda: "CS-SECRET-NEW",
            timeout=1,
        )

    assert _state(previous) == before


@pytest.mark.criterio("03-C06")
def test_successful_login_replaces_the_previous_session(resolve, previous, ok):
    _login(resolve)

    assert _state(previous) == (gf.REFRESH_TOKEN, gf.EMAIL, gf.CLIENT_SECRET)


@pytest.mark.criterio("03-C06")
def test_network_error_at_the_token_endpoint_is_a_bigquery_error(resolve, ok, memory_keychain):
    ok.post(gf.TOKEN_URL).mock(side_effect=httpx.ConnectError("down"))

    with pytest.raises(BigQueryError):
        _login(resolve)

    assert memory_keychain.entries == {}


# --- 03-C07: login senza browser --------------------------------------------------------------


def _begin(resolve):
    return auth.begin_manual_login(resolve(), ask_client_secret=lambda: gf.CLIENT_SECRET)


@pytest.mark.criterio("03-C07")
def test_begin_manual_login_makes_no_request_and_hides_the_url(resolve, google, monkeypatch):
    def no_bind(*_):
        raise AssertionError("nothing may listen")

    monkeypatch.setattr(socket.socket, "bind", no_bind)

    manual = _begin(resolve)

    params = gf.consent_params(manual.auth_url)
    assert params["scope"] == f"{gf.BIGQUERY_SCOPE} email"
    assert params["redirect_uri"].startswith("http://127.0.0.1:")
    assert manual.auth_url not in repr(manual)
    assert params["state"] not in repr(manual)
    assert not google.calls


@pytest.mark.criterio("03-C07")
def test_valid_pasted_url_completes_the_login(resolve, store_kind, google, bigquery_probe):
    manual = _begin(resolve)
    params = gf.consent_params(manual.auth_url)
    pasted = gf.pasted_redirect(params["redirect_uri"], state=params["state"])

    result = auth.complete_manual_login(resolve(), manual, f"  {pasted}\n")

    assert result.account == gf.EMAIL
    assert result.store == store_kind
    assert _read_store(resolve)[0].refresh_token == gf.REFRESH_TOKEN
    form = urllib.parse.parse_qs(google.calls[0].request.content.decode())
    assert form["code"] == [gf.AUTH_CODE]
    assert form["redirect_uri"] == [params["redirect_uri"]]


@pytest.mark.criterio("03-C07")
@pytest.mark.parametrize("case", ["state", "port", "error", "text", "code-only"])
def test_invalid_pasted_url_fails_without_requests_or_echo(
    resolve, store_kind, google, bigquery_probe, case
):
    manual = _begin(resolve)
    params = gf.consent_params(manual.auth_url)
    redirect = params["redirect_uri"]
    pasted = {
        "state": gf.pasted_redirect(redirect, state="other-state-SECRET"),
        "port": gf.pasted_redirect("http://127.0.0.1:1", state=params["state"]),
        "error": gf.pasted_redirect(
            redirect, state=params["state"], code=None, error="access_denied"
        ),
        "text": "PASTED-SECRET-anything",
        "code-only": gf.AUTH_CODE,
    }[case]

    with pytest.raises(AuthenticationError) as raised:
        auth.complete_manual_login(resolve(), manual, pasted)

    assert pasted not in str(raised.value)
    assert "SECRET" not in str(raised.value)
    assert not google.calls
    assert _read_store(resolve)[0] is None
    assert bigquery_probe.calls == []


# --- Dalla CLI ------------------------------------------------------------------------------


runner = CliRunner()
FIXED_STATE = "STATE-SECRET-0001"
FIXED_REDIRECT = "http://127.0.0.1:53124"


def _cli(config_file, *args, input=None):
    return runner.invoke(app, ["--config-file", str(config_file), *args], input=input)


@pytest.fixture
def fixed_manual(monkeypatch):
    """Rende prevedibili ``state`` e indirizzo di ritorno del login senza browser."""
    real = google_oauth.new_pkce

    def new_pkce():
        return dataclasses.replace(real(), state=FIXED_STATE)

    monkeypatch.setattr(google_oauth, "new_pkce", new_pkce)
    monkeypatch.setattr(google_oauth, "loopback_redirect_uri", lambda port=None: FIXED_REDIRECT)


@pytest.mark.criterio("03-C01")
@pytest.mark.usefixtures("memory_keychain", "ok")
def test_cli_login_prints_account_and_profile(config_file):
    result = _cli(config_file, "auth", "login", "--timeout", "10", input=f"{gf.CLIENT_SECRET}\n")

    assert result.exit_code == 0, result.output
    assert gf.EMAIL in result.stdout
    assert "'example'" in result.stdout
    assert "pynteracta-dtm / google-session:example" in result.stdout


@pytest.mark.criterio("03-C02")
@pytest.mark.usefixtures("memory_keychain", "ok")
def test_cli_prompted_secret_is_not_echoed(config_file):
    result = _cli(config_file, "auth", "login", "--timeout", "10", input=f"{gf.CLIENT_SECRET}\n")

    assert result.exit_code == 0, result.output
    assert gf.CLIENT_SECRET not in result.output
    assert "Client secret" in result.stderr


@pytest.mark.criterio("03-C02")
@pytest.mark.usefixtures("memory_keychain")
def test_cli_client_file_of_another_client_exits_3(config_file, ok, browser, tmp_path):
    other = gf.write_client_file(
        tmp_path / "client.json", client_id="111111111111-other.apps.googleusercontent.com"
    )

    result = _cli(config_file, "auth", "login", "--client-file", str(other))

    assert result.exit_code == EXIT_CONFIG
    assert "google_client_id" in result.stderr
    assert browser.urls == []


@pytest.mark.criterio("03-C02")
@pytest.mark.usefixtures("ok")
def test_cli_replace_client_secret_asks_again(config_file, memory_keychain):
    _cli(config_file, "auth", "login", "--timeout", "10", input=f"{gf.CLIENT_SECRET}\n")
    again = _cli(config_file, "auth", "login", "--timeout", "10")
    replaced = _cli(
        config_file,
        "auth",
        "login",
        "--replace-client-secret",
        "--timeout",
        "10",
        input="CS-SECRET-0002\n",
    )

    assert again.exit_code == 0, again.output
    assert "Client secret" not in again.stderr
    assert replaced.exit_code == 0, replaced.output
    key = ("pynteracta-dtm", f"google-client-secret:{gf.CLIENT_ID}")
    assert memory_keychain.entries[key] == "CS-SECRET-0002"


@pytest.mark.criterio("03-C03")
@pytest.mark.usefixtures("memory_keychain")
def test_cli_insufficient_scopes_exit_4_and_say_what_to_allow(config_file, ok):
    ok.post(gf.TOKEN_URL).mock(return_value=gf.token_response(scope="email"))

    result = _cli(config_file, "auth", "login", "--timeout", "10", input=f"{gf.CLIENT_SECRET}\n")

    assert result.exit_code == EXIT_AUTH
    assert "scope" in result.stderr
    assert "allow access to BigQuery" in result.stderr
    # Chi ha appena lanciato il login non riceve l'invito a lanciarlo.
    assert "Run 'pynteracta-dtm" not in result.stderr


@pytest.mark.criterio("03-C04")
@pytest.mark.usefixtures("memory_keychain", "ok")
def test_cli_failed_probe_exits_5(config_file, bigquery_probe):
    bigquery_probe.error = BigQueryError(
        f"BigQuery denied access to the dataset '{gf.READ_DATASET}' of project '{gf.PROJECT}'"
    )

    result = _cli(config_file, "auth", "login", "--timeout", "10", input=f"{gf.CLIENT_SECRET}\n")

    assert result.exit_code == EXIT_BIGQUERY
    assert gf.PROJECT in result.stderr


@pytest.mark.criterio("03-C05")
@pytest.mark.usefixtures("memory_keychain")
def test_cli_missing_field_exits_3_before_the_browser(tmp_path, google, browser):
    path = tmp_path / "config.toml"
    path.write_text(f'[profiles.default]\nproject = "{gf.PROJECT}"\n', "utf-8")

    result = _cli(path, "auth", "login")

    assert result.exit_code == EXIT_CONFIG
    assert "google_client_id" in result.stderr
    assert browser.urls == []
    assert not google.calls


@pytest.mark.criterio("03-C06")
@pytest.mark.usefixtures("memory_keychain")
def test_cli_denied_consent_exits_4(config_file, ok, browser):
    browser.query = {"error": "access_denied"}

    result = _cli(config_file, "auth", "login", "--timeout", "10", input=f"{gf.CLIENT_SECRET}\n")

    assert result.exit_code == EXIT_AUTH


@pytest.mark.criterio("03-C01")
@pytest.mark.usefixtures("memory_keychain", "ok")
def test_cli_prints_the_consent_url_when_the_browser_does_not_open(config_file, browser):
    browser.opens = False

    result = _cli(config_file, "auth", "login", "--timeout", "10", input=f"{gf.CLIENT_SECRET}\n")

    assert result.exit_code == 0, result.output
    assert "https://accounts.google.com/" in result.stderr
    assert "accounts.google.com" not in result.stdout


@pytest.mark.criterio("03-C07")
@pytest.mark.parametrize("store_kind", ["keychain", "file"])
@pytest.mark.usefixtures("fixed_manual", "bigquery_probe")
def test_cli_no_browser_login(config_file, google, tmp_path, store_kind, request):
    args = ["auth", "login", "--no-browser"]
    if store_kind == "keychain":
        request.getfixturevalue("memory_keychain")
    else:
        args = ["--session-store", "file", "--session-dir", str(tmp_path / "s"), *args]
    pasted = gf.pasted_redirect(FIXED_REDIRECT, state=FIXED_STATE)

    result = _cli(config_file, *args, input=f"{gf.CLIENT_SECRET}\n{pasted}\n")

    assert result.exit_code == 0, result.output
    assert "https://accounts.google.com/" in result.stderr
    assert pasted not in result.output
    assert gf.EMAIL in result.stdout


@pytest.mark.criterio("03-C07")
@pytest.mark.parametrize(
    "pasted",
    [
        gf.pasted_redirect(FIXED_REDIRECT, state="other-state"),
        "PASTED-SECRET-anything",
    ],
    ids=["state", "text"],
)
@pytest.mark.usefixtures("fixed_manual", "memory_keychain", "bigquery_probe")
def test_cli_no_browser_with_an_invalid_url_exits_4(config_file, google, pasted):
    result = _cli(
        config_file, "auth", "login", "--no-browser", input=f"{gf.CLIENT_SECRET}\n{pasted}\n"
    )

    assert result.exit_code == EXIT_AUTH
    assert pasted not in result.output
    assert not google.calls


@pytest.mark.criterio("03-C09")
@pytest.mark.usefixtures("ok")
def test_cli_login_with_wrong_permissions_exits_3(config_file, tmp_path):
    sessions = tmp_path / "s"
    sessions.mkdir(mode=0o755)
    sessions.chmod(0o755)

    result = _cli(
        config_file,
        "--session-store",
        "file",
        "--session-dir",
        str(sessions),
        "auth",
        "login",
    )

    assert result.exit_code == EXIT_CONFIG
    assert "0755" in result.stderr


@pytest.mark.criterio("03-C10")
def test_cli_login_with_an_unusable_keychain_exits_3(config_file, google, browser, tmp_path):
    result = _cli(config_file, "auth", "login")

    assert result.exit_code == EXIT_CONFIG
    assert "session_store" in result.stderr
    assert browser.urls == []
    assert not list(tmp_path.rglob("*.json"))


@pytest.mark.criterio("03-C07")
@pytest.mark.usefixtures("resolve", "google")
def test_cli_timeout_is_refused_without_a_browser(config_file):
    # Il tempo di attesa vale per il ritorno dal browser: senza browser si aspetta la persona.
    result = _cli(config_file, "auth", "login", "--no-browser", "--timeout", "60")

    assert result.exit_code == EXIT_USAGE
    assert "--timeout" in result.stderr
