# SPDX-License-Identifier: Apache-2.0
"""Sessione reale: rinnovo presso Google e prova sul dataset di lettura (spec 03).

Automatizza la parte ripetibile della verifica manuale della spec: con la sessione del profilo
già aperta nel portachiavi (``pynteracta-dtm --profile <nome> auth login``), il controllo con la
rete deve riuscire. Senza le variabili ``DTM_IT_*`` il test salta.
"""

import os

import pytest

from pynteracta_dtm import auth
from pynteracta_dtm.config import resolve_profile

ENV = ("DTM_IT_PROFILE", "DTM_IT_PROJECT", "DTM_IT_READ_DATASET", "DTM_IT_CLIENT_ID")


@pytest.fixture
def live_profile(tmp_path):
    """Il profilo della sessione reale, ricostruito in un file di configurazione temporaneo."""
    missing = [name for name in ENV if not os.environ.get(name)]
    if missing:
        pytest.skip(f"set {', '.join(missing)} to run the live authentication test")
    name, project, dataset, client_id = (os.environ[var] for var in ENV)
    path = tmp_path / "config.toml"
    path.write_text(
        f'[profiles."{name}"]\n'
        f'project = "{project}"\n'
        f'read_dataset = "{dataset}"\n'
        f'google_client_id = "{client_id}"\n',
        encoding="utf-8",
    )
    return resolve_profile(name, config_file=path)


def test_status_check_with_an_open_session(live_profile):
    info = auth.session_status(live_profile, check=True)

    assert info.session is True, info.problem
    assert info.check is not None
    assert info.check.ok, info.check.message
