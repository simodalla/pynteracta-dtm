# SPDX-License-Identifier: Apache-2.0
"""Stato e chiusura della sessione, dalla libreria e dalla CLI (spec 03)."""

import google_fakes as gf
import httpx
import pytest
from google.api_core import exceptions as api_exceptions

from pynteracta_dtm import _session_store, auth
from pynteracta_dtm.config import resolve_profile
from pynteracta_dtm.exceptions import BigQueryError, ConfigurationError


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
