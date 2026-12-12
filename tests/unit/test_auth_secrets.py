# SPDX-License-Identifier: Apache-2.0
"""Segreti mai nelle uscite, nei log o nei messaggi d'errore (spec 03, RNF-001, RNF-007).

Ogni scenario gira dalla CLI con i log al livello ``debug``, così che compaia ogni evento
possibile. I valori riconoscibili (``…-SECRET-…``) e quelli generati durante il login (``state``
e verificatore PKCE, letti dalle richieste simulate) si cercano in standard output, standard
error e log della libreria standard. L'email dell'account è ammessa solo nello standard output
di login e stato.
"""

import dataclasses
import logging
import urllib.parse

import google_fakes as gf
import httpx
import pytest
from pynteracta import google_oauth
from typer.testing import CliRunner

from pynteracta_dtm import _session_store, auth
from pynteracta_dtm.cli import app
from pynteracta_dtm.exceptions import BigQueryError, DtmError

runner = CliRunner()
FIXED_STATE = "STATE-SECRET-0001"
FIXED_REDIRECT = "http://127.0.0.1:53124"
SECRETS = (gf.REFRESH_TOKEN, gf.ACCESS_TOKEN, gf.AUTH_CODE, gf.CLIENT_SECRET, FIXED_STATE)


@pytest.fixture(autouse=True)
def _fixed_manual(monkeypatch):
    real = google_oauth.new_pkce
    monkeypatch.setattr(
        google_oauth, "new_pkce", lambda: dataclasses.replace(real(), state=FIXED_STATE)
    )
    monkeypatch.setattr(google_oauth, "loopback_redirect_uri", lambda port=None: FIXED_REDIRECT)


@pytest.fixture
def stored(resolve):
    store = _session_store.open_store(resolve())
    store.save(
        _session_store.StoredSession(refresh_token=gf.REFRESH_TOKEN, email=gf.EMAIL, login_at="t"),
        gf.CLIENT_ID,
        gf.CLIENT_SECRET,
    )
    return store


def _generated(google):
    """``state`` e verificatore PKCE visti nelle richieste simulate."""
    values = set()
    for call in google.calls:
        form = urllib.parse.parse_qs(call.request.content.decode() or "")
        values.update(form.get("code_verifier", []))
    return values


def _assert_clean(result, google, caplog, *, email_allowed):
    secrets = {*SECRETS, *_generated(google)}
    texts = {"stdout": result.stdout, "stderr": result.stderr, "logs": caplog.text}
    if result.exception is not None and not isinstance(result.exception, SystemExit):
        texts["exception"] = f"{result.exception!s} {result.exception!r}"
    for where, text in texts.items():
        for secret in secrets:
            assert secret not in text, (where, secret)
    for where in ("stderr", "logs"):
        assert gf.EMAIL not in texts[where], where
    if not email_allowed:
        assert gf.EMAIL not in result.stdout


def _cli(config_file, *args, input=None):
    return runner.invoke(
        app, ["--config-file", str(config_file), "--log-level", "debug", *args], input=input
    )


@pytest.mark.criterio("03-C15")
@pytest.mark.parametrize("failure", [None, "scope", "probe", "invalid_client"])
@pytest.mark.usefixtures("memory_keychain")
def test_browser_login_keeps_secrets_out(config_file, fakes, caplog, failure):
    caplog.set_level(logging.DEBUG)
    if failure == "scope":
        fakes.google.post(gf.TOKEN_URL).mock(return_value=gf.token_response(scope="email"))
    elif failure == "probe":
        fakes.probe.error = BigQueryError("BigQuery denied access")
    elif failure == "invalid_client":
        response = gf.error_response("invalid_client", status=401)
        fakes.google.post(gf.TOKEN_URL).mock(return_value=response)

    result = _cli(config_file, "auth", "login", "--timeout", "10", input=f"{gf.CLIENT_SECRET}\n")

    assert (result.exit_code == 0) is (failure is None), result.output
    state = gf.consent_params(fakes.browser.urls[0])["state"]
    assert state not in result.output
    _assert_clean(result, fakes.google, caplog, email_allowed=failure is None)


@pytest.mark.criterio("03-C15")
@pytest.mark.parametrize("valid", [True, False])
@pytest.mark.usefixtures("memory_keychain", "bigquery_probe")
def test_manual_login_keeps_the_pasted_url_out(config_file, google, caplog, valid):
    caplog.set_level(logging.DEBUG)
    state = FIXED_STATE if valid else "other-STATE-SECRET"
    pasted = gf.pasted_redirect(FIXED_REDIRECT, state=state)

    result = _cli(
        config_file, "auth", "login", "--no-browser", input=f"{gf.CLIENT_SECRET}\n{pasted}\n"
    )

    assert (result.exit_code == 0) is valid, result.output
    assert pasted not in result.output
    assert "other-STATE-SECRET" not in result.output
    # L'indirizzo di consenso, con lo state, compare solo dove la persona deve leggerlo.
    clean_stderr = result.stderr.replace(FIXED_STATE, "")
    result_view = dataclasses.make_dataclass("R", ["stdout", "stderr", "exception"])(
        result.stdout, clean_stderr, result.exception
    )
    _assert_clean(result_view, google, caplog, email_allowed=valid)


@pytest.mark.criterio("03-C15")
@pytest.mark.parametrize("outcome", ["ok", "invalid_grant", "network"])
@pytest.mark.usefixtures("stored", "bigquery_probe")
def test_status_check_keeps_secrets_out(config_file, google, caplog, outcome):
    caplog.set_level(logging.DEBUG)
    if outcome == "invalid_grant":
        google.post(gf.TOKEN_URL).mock(return_value=gf.error_response("invalid_grant"))
    elif outcome == "network":
        # Il testo di un errore di rete viene dal sistema, mai dal corpo della richiesta.
        google.post(gf.TOKEN_URL).mock(side_effect=httpx.ConnectError("Connection refused"))

    result = _cli(config_file, "auth", "status", "--check")

    _assert_clean(result, google, caplog, email_allowed=True)


@pytest.mark.criterio("03-C15")
@pytest.mark.parametrize("revocation", [200, 500])
@pytest.mark.usefixtures("stored")
def test_logout_keeps_secrets_out(config_file, google, caplog, revocation):
    caplog.set_level(logging.DEBUG)
    google.post(gf.REVOKE_URL).mock(return_value=httpx.Response(revocation))

    result = _cli(config_file, "auth", "logout", "--revoke", "--forget-client-secret")

    _assert_clean(result, google, caplog, email_allowed=False)


@pytest.mark.criterio("03-C15")
def test_library_exceptions_carry_no_secret(resolve, fakes):
    fakes.google.post(gf.TOKEN_URL).mock(return_value=gf.token_response(scope="email"))
    errors = []
    try:
        auth.login(resolve(), ask_client_secret=lambda: gf.CLIENT_SECRET, timeout=10)
    except DtmError as exc:
        errors.append(exc)
    manual = auth.begin_manual_login(resolve(), ask_client_secret=lambda: gf.CLIENT_SECRET)
    try:
        pasted = gf.pasted_redirect(FIXED_REDIRECT, state="other-STATE-SECRET")
        auth.complete_manual_login(resolve(), manual, pasted)
    except DtmError as exc:
        errors.append(exc)

    assert len(errors) == 2  # noqa: PLR2004
    for error in errors:
        text = f"{error!s} {error!r}"
        for secret in (*SECRETS, "other-STATE-SECRET", gf.EMAIL):
            assert secret not in text
        assert error.__cause__ is None
    assert gf.CLIENT_SECRET not in repr(manual)
    assert FIXED_STATE not in repr(manual)
