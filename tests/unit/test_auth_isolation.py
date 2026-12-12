# SPDX-License-Identifier: Apache-2.0
"""I comandi ``auth`` non escono dalla macchina nel giro normale dei test (spec 03, RNF-009).

Con le simulazioni, Google riceve solo le richieste attese e nessuna connessione vera parte;
senza, la guardia di rete del conftest blocca sia ``httpx`` (``pynteracta``) sia ``requests``
(``google-cloud-bigquery``).
"""

import urllib.parse

import google_fakes as gf
import pytest
from google.oauth2.credentials import Credentials
from typer.testing import CliRunner

from pynteracta_dtm import _session_store, auth
from pynteracta_dtm.cli import app
from pynteracta_dtm.exceptions import BigQueryError

runner = CliRunner()
GOOGLE_HOSTS = {
    urllib.parse.urlsplit(url).hostname for url in (gf.TOKEN_URL, gf.USERINFO_URL, gf.REVOKE_URL)
}


def _cli(config_file, *args, input=None):
    return runner.invoke(app, ["--config-file", str(config_file), *args], input=input)


def _blocked(exc):
    """Risale le cause e i contesti cercando ``NetworkAccessBlocked``."""
    seen = set()
    while exc is not None and id(exc) not in seen:
        if type(exc).__name__ == "NetworkAccessBlocked":
            return True
        seen.add(id(exc))
        exc = exc.__cause__ or exc.__context__
    return False


@pytest.mark.criterio("03-C19")
@pytest.mark.usefixtures("memory_keychain")
def test_simulated_commands_reach_only_the_simulated_google(config_file, fakes):
    login = _cli(config_file, "auth", "login", "--timeout", "10", input=f"{gf.CLIENT_SECRET}\n")
    status = _cli(config_file, "auth", "status", "--check")
    logout = _cli(config_file, "auth", "logout", "--revoke")

    for result in (login, status, logout):
        assert result.exit_code == 0, result.output
        assert not _blocked(result.exception)
    hosts = {call.request.url.host for call in fakes.google.calls}
    assert hosts <= GOOGLE_HOSTS
    assert len(fakes.google.calls) >= 3  # noqa: PLR2004  (scambio, userinfo, rinnovo e revoca)
    assert len(fakes.probe.calls) == 2  # noqa: PLR2004  (login e status --check)


@pytest.mark.criterio("03-C19")
@pytest.mark.usefixtures("memory_keychain")
def test_status_check_without_simulation_is_blocked(config_file, resolve):
    _session_store.open_store(resolve()).save(
        _session_store.StoredSession(refresh_token=gf.REFRESH_TOKEN, email=gf.EMAIL, login_at="t"),
        gf.CLIENT_ID,
        gf.CLIENT_SECRET,
    )

    result = _cli(config_file, "auth", "status", "--check")

    assert result.exit_code != 0
    assert _blocked(result.exception)


@pytest.mark.criterio("03-C19")
def test_bigquery_through_requests_is_blocked():
    with pytest.raises(BigQueryError, match="NetworkAccessBlocked"):
        auth._probe_dataset(gf.PROJECT, gf.READ_DATASET, Credentials(token="fake-token"))


@pytest.mark.criterio("03-C19")
def test_test_keyrings_never_change_the_automatic_choice():
    # I backend dei test si impostano solo a mano: se keyring li trovasse da sé, accanto a
    # quello del sistema sceglierebbe il backend a catena, che pynteracta rifiuta, e i test di
    # integrazione (la cui raccolta importa anche i moduli dei test unitari) non vedrebbero il
    # portachiavi.
    import inspect  # noqa: PLC0415
    from pathlib import Path  # noqa: PLC0415

    import keyring.backend  # noqa: PLC0415

    # Per file, non per nome di modulo: pytest importa conftest e test con nomi suoi, e i
    # backend di altri pacchetti installati (per esempio keyrings.alt) non riguardano i test.
    tests_dir = Path(__file__).resolve().parents[1]
    from_tests = [
        type(ring).__name__
        for ring in keyring.backend.get_all_keyring()
        if Path(inspect.getfile(type(ring))).resolve().is_relative_to(tests_dir)
    ]

    assert from_tests == []
