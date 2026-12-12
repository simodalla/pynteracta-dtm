# SPDX-License-Identifier: Apache-2.0
"""Fixture e regole comuni a tutti i test.

Cinque cose, valide per ogni test del progetto:

- l'output della CLI non dipende dal terminale di chi lancia i test;
- nessun test legge o scrive la configurazione vera di chi lo lancia: ``HOME`` e
  ``XDG_CONFIG_HOME`` puntano a cartelle temporanee e le variabili ``PYNTERACTA_DTM_*`` sono tolte;
- la configurazione dei log fatta dalla CLI (``structlog`` e gestore sullo standard error) non
  passa da un test all'altro;
- i test sotto ``tests/integration/`` ricevono da soli il marker ``integration``, così il giro
  normale (``-m "not integration"``) li esclude anche se chi li scrive dimentica il marker;
- nel giro normale la rete è chiusa: un test che risolve un nome non locale o si connette a un
  indirizzo che non è di loopback fallisce con ``NetworkAccessBlocked`` (RNF-009).
"""

import ipaddress
import logging
import os
import socket
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
import structlog

from pynteracta_dtm import logging as dtm_logging

TERMINAL_WIDTH = "100"
INTEGRATION_DIR = Path(__file__).parent / "integration"
LOCAL_NAMES = frozenset({"localhost"})
IP_FAMILIES = frozenset({socket.AF_INET, socket.AF_INET6})


class NetworkAccessBlocked(RuntimeError):  # noqa: N818  (nome fissato dal piano della spec 01)
    """Un test del giro normale ha provato a raggiungere un host esterno.

    Non deriva da ``OSError``: il codice che ritenta o ignora gli errori di rete non deve poterla
    assorbire.
    """


def _as_text(host: object) -> str:
    return host.decode("ascii", "replace") if isinstance(host, bytes) else str(host)


def _ip_address(host: str) -> ipaddress.IPv4Address | ipaddress.IPv6Address | None:
    try:
        # Un indirizzo IPv6 può portare la zona (``fe80::1%en0``): non fa parte dell'indirizzo.
        return ipaddress.ip_address(host.partition("%")[0])
    except ValueError:
        return None


def _is_local(host: object) -> bool:
    """Dice se ``host`` è la macchina locale: nessun nome, ``localhost`` o un IP di loopback."""
    if host is None:
        return True
    text = _as_text(host)
    if text == "" or text.lower() in LOCAL_NAMES:
        return True
    address = _ip_address(text)
    return address is not None and address.is_loopback


def _needs_resolution(host: object) -> bool:
    """Dice se risolvere ``host`` interroga un servizio dei nomi fuori dalla macchina."""
    return not _is_local(host) and _ip_address(_as_text(host)) is None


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


@pytest.fixture(autouse=True)
def _isolated_config(
    tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Isola la configurazione di ``pynteracta-dtm`` dall'ambiente di chi lancia i test."""
    for name in [name for name in os.environ if name.startswith("PYNTERACTA_DTM_")]:
        monkeypatch.delenv(name)
    home = tmp_path_factory.mktemp("home")
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(home / ".config"))


@pytest.fixture(autouse=True)
def _reset_logging() -> Iterator[None]:
    """Annulla dopo ogni test la configurazione dei log fatta dalla CLI."""
    root = logging.getLogger()
    google = logging.getLogger("google")
    level, google_level, google_propagate = root.level, google.level, google.propagate
    yield
    google.setLevel(google_level)
    google.propagate = google_propagate
    structlog.reset_defaults()
    if dtm_logging._handler is not None:
        root.removeHandler(dtm_logging._handler)
        dtm_logging._handler = None
    root.setLevel(level)


@pytest.hookimpl(tryfirst=True)
def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    """Marca ``integration`` ogni test raccolto sotto ``tests/integration/``."""
    for item in items:
        if INTEGRATION_DIR in item.path.parents:
            item.add_marker(pytest.mark.integration)


@pytest.fixture(autouse=True)
def _network_guard(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> None:
    """Chiude la rete ai test del giro normale; i test di integrazione sono esenti.

    Copre la risoluzione dei nomi e le connessioni dei socket IPv4 e IPv6, che sono la strada di
    HTTP e delle librerie client. Il loopback e i socket di altro tipo (per esempio Unix) restano
    liberi.
    """
    if request.node.get_closest_marker("integration") is not None:
        return

    real_getaddrinfo = socket.getaddrinfo
    real_connect = socket.socket.connect
    real_connect_ex = socket.socket.connect_ex

    def check_address(sock: socket.socket, address: object) -> None:
        if sock.family in IP_FAMILIES and isinstance(address, tuple) and not _is_local(address[0]):
            raise NetworkAccessBlocked(
                f"connection to {_as_text(address[0])} blocked: only integration tests "
                "may use the network"
            )

    def guarded_getaddrinfo(host: object, *args: Any, **kwargs: Any) -> Any:
        if _needs_resolution(host):
            raise NetworkAccessBlocked(
                f"name resolution of {_as_text(host)} blocked: only integration tests "
                "may use the network"
            )
        return real_getaddrinfo(host, *args, **kwargs)

    def guarded(real: Callable[..., Any]) -> Callable[..., Any]:
        def method(sock: socket.socket, address: object, *args: Any) -> Any:
            check_address(sock, address)
            return real(sock, address, *args)

        return method

    monkeypatch.setattr(socket, "getaddrinfo", guarded_getaddrinfo)
    monkeypatch.setattr(socket.socket, "connect", guarded(real_connect))
    monkeypatch.setattr(socket.socket, "connect_ex", guarded(real_connect_ex))
