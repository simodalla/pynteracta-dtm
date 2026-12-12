# SPDX-License-Identifier: Apache-2.0
"""Credenziali, rinnovo e client BigQuery di un profilo (spec 03)."""

import sys
import urllib.parse
from datetime import UTC, datetime, timedelta

import google.auth
import google.auth._default
import google_fakes as gf
import httpx
import pytest
from google.auth.transport.requests import Request

from pynteracta_dtm import _session_store, auth
from pynteracta_dtm.exceptions import AuthenticationError, BigQueryError, DtmError
from pynteracta_dtm.logging import configure_logging


@pytest.mark.criterio("03-C17")
@pytest.mark.parametrize("error", [AuthenticationError, BigQueryError])
def test_auth_errors_derive_from_the_package_base(error):
    assert issubclass(error, DtmError)


# --- 03-C14: credenziali e rinnovo ------------------------------------------------------------


def _stored(resolve):
    store = _session_store.open_store(resolve())
    store.save(
        _session_store.StoredSession(refresh_token=gf.REFRESH_TOKEN, email=gf.EMAIL, login_at="t"),
        gf.CLIENT_ID,
        gf.CLIENT_SECRET,
    )
    return store


@pytest.fixture
def no_default_credentials(monkeypatch):
    """``google.auth.default`` non deve mai essere chiamato: nessun ripiego."""
    calls = []

    def default(*args, **kwargs):
        calls.append(1)
        raise AssertionError("google.auth.default must not be used")

    monkeypatch.setattr(google.auth, "default", default)
    monkeypatch.setattr(google.auth._default, "default", default)
    return calls


@pytest.mark.criterio("03-C14")
def test_credentials_without_a_session_fail_without_requests(resolve, store_kind, google):
    with pytest.raises(AuthenticationError, match="session"):
        auth.credentials(resolve())

    assert not google.calls


@pytest.mark.criterio("03-C14")
def test_credentials_refresh_through_the_saved_session(resolve, store_kind, google):
    _stored(resolve)
    credentials = auth.credentials(resolve())

    assert credentials.refresh_token is None
    assert credentials.token is None
    credentials.refresh(Request())

    assert credentials.token == gf.ACCESS_TOKEN
    assert credentials.valid
    form = urllib.parse.parse_qs(google.calls[0].request.content.decode())
    assert form["grant_type"] == ["refresh_token"]
    assert form["refresh_token"] == [gf.REFRESH_TOKEN]
    assert form["client_secret"] == [gf.CLIENT_SECRET]


@pytest.mark.criterio("03-C14")
def test_rejected_session_raises_the_session_error(resolve, store_kind, google):
    _stored(resolve)
    google.post(gf.TOKEN_URL).mock(return_value=gf.error_response("invalid_grant"))
    credentials = auth.credentials(resolve())

    with pytest.raises(AuthenticationError, match="invalid_grant"):
        credentials.refresh(Request())


@pytest.mark.criterio("03-C14")
def test_network_error_during_refresh_is_a_bigquery_error(resolve, store_kind, google):
    _stored(resolve)
    google.post(gf.TOKEN_URL).mock(side_effect=httpx.ConnectError("down"))

    with pytest.raises(BigQueryError):
        auth.credentials(resolve()).refresh(Request())


@pytest.mark.criterio("03-C14")
def test_rotated_refresh_token_is_saved(resolve, store_kind, google):
    store = _stored(resolve)
    rotated = gf.token_response(refresh_token="RT-SECRET-ROTATED")
    google.post(gf.TOKEN_URL).mock(return_value=rotated)

    auth.credentials(resolve()).refresh(Request())

    session = store.read_session()
    assert session.refresh_token == "RT-SECRET-ROTATED"
    assert session.email == gf.EMAIL


@pytest.mark.criterio("03-C14")
def test_bigquery_client_uses_profile_project_and_session(
    resolve, store_kind, google, no_default_credentials
):
    _stored(resolve)

    client = auth.bigquery_client(resolve())

    assert client.project == gf.PROJECT
    assert client._credentials.refresh_handler is not None
    assert no_default_credentials == []


@pytest.mark.criterio("03-C14")
def test_bigquery_client_without_session_does_not_fall_back(resolve, no_default_credentials):
    with pytest.raises(AuthenticationError):
        auth.bigquery_client(resolve())

    assert no_default_credentials == []


# --- 03-C17: interfaccia pubblica senza standard input e output -------------------------------


@pytest.mark.criterio("03-C17")
def test_public_names_are_declared():
    assert {
        "SCOPES",
        "KEYCHAIN_SERVICE",
        "LoginResult",
        "ManualLogin",
        "login",
        "begin_manual_login",
        "complete_manual_login",
        "credentials",
        "bigquery_client",
    } <= set(auth.__all__)


class _NoStdin:
    def __getattr__(self, name):
        raise AssertionError("the library must not read standard input")


@pytest.mark.criterio("03-C17")
def test_library_never_writes_stdout_nor_reads_stdin(resolve, fakes, capsys, monkeypatch):
    # I log non sono scritture delle funzioni: seguono la configurazione di chi chiama, e
    # structlog senza configurazione li stampa sullo standard output. Qui vanno su stderr.
    configure_logging("debug")
    monkeypatch.setattr(sys, "stdin", _NoStdin())

    auth.login(resolve(), ask_client_secret=lambda: gf.CLIENT_SECRET, timeout=10)
    manual = auth.begin_manual_login(resolve())
    params = gf.consent_params(manual.auth_url)
    pasted = gf.pasted_redirect(params["redirect_uri"], state=params["state"])
    auth.complete_manual_login(resolve(), manual, pasted)
    auth.credentials(resolve()).refresh(Request())
    auth.bigquery_client(resolve())

    assert capsys.readouterr().out == ""


# --- Scadenza breve e secret mancante -----------------------------------------------------------


@pytest.mark.criterio("03-C14")
@pytest.mark.parametrize("expires_in", [120, 290])
def test_too_short_token_lifetime_is_a_bigquery_error(resolve, store_kind, google, expires_in):
    _stored(resolve)
    google.post(gf.TOKEN_URL).mock(return_value=gf.token_response(expires_in=expires_in))

    with pytest.raises(BigQueryError, match="expires too soon"):
        auth.credentials(resolve()).refresh(Request())


@pytest.mark.criterio("03-C14")
def test_missing_expiry_uses_one_hour(resolve, google):
    _stored(resolve)
    google.post(gf.TOKEN_URL).mock(return_value=gf.token_response(expires_in=None))
    credentials = auth.credentials(resolve())

    credentials.refresh(Request())

    remaining = credentials.expiry - datetime.now(tz=UTC).replace(tzinfo=None)
    assert timedelta(minutes=55) < remaining <= timedelta(hours=1)


@pytest.mark.criterio("03-C14")
def test_missing_client_secret_is_not_called_a_missing_session(resolve, store_kind, google):
    store = _stored(resolve)
    if store_kind == "keychain":
        store.delete_client_secret(gf.CLIENT_ID)
        resolved = resolve()
    else:
        resolved = resolve(google_client_id=gf.OTHER_CLIENT_ID)

    with pytest.raises(AuthenticationError) as raised:
        auth.credentials(resolved)

    assert "client secret" in str(raised.value)
    assert "No saved Google session" not in str(raised.value)
    assert not google.calls
