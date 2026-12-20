# SPDX-License-Identifier: Apache-2.0
"""Test di integrazione: usano un progetto BigQuery reale e non fanno parte del giro normale.

Ogni test di questa cartella riceve da solo il marker ``integration`` (lo assegna
``tests/conftest.py``), quindi ``pytest -m "not integration"`` non lo raccoglie e la guardia di
rete non lo riguarda. Si lanciano solo su richiesta esplicita, con ``pytest -m integration``, e
prendono progetto e dataset da variabili d'ambiente non versionate (RNF-009).

Variabili d'ambiente (senza, i test saltano). Non hanno il prefisso ``PYNTERACTA_DTM_``, che
``tests/conftest.py`` toglie dall'ambiente di ogni test:

- ``DTM_IT_PROFILE``: nome del profilo con la sessione Google già aperta nel portachiavi
  (``pynteracta-dtm --profile <nome> auth login``);
- ``DTM_IT_PROJECT``: progetto BigQuery del profilo;
- ``DTM_IT_READ_DATASET``: dataset di lettura del profilo;
- ``DTM_IT_CLIENT_ID``: id del client OAuth con cui è stata aperta la sessione.
- ``DTM_IT_COMMUNITY_VIEW`` (facoltativa, spec 04): una vista per community del dataset di
  lettura, per la mappa dei campi.
- ``DTM_IT_PREVIEW_TABLE`` e ``DTM_IT_PREVIEW_VIEW`` (facoltative, spec 05): una tabella e una
  vista del dataset di lettura, per l'anteprima.
- ``DTM_IT_CUSTOM_DATASET`` (facoltativa, spec 06): il dataset personalizzato, per le viste come
  file. Anche lì si legge soltanto, salvo il test qui sotto.
- ``DTM_IT_ALLOW_WRITES`` (facoltativa, spec 07): con ``1`` autorizza i soli test che scrivono
  (``test_deploy_live.py``, ``test_materialize_live.py`` e ``test_exports_live.py``) a creare ed
  eliminare viste e tabelle di prova nel dataset personalizzato. Il test delle esportazioni
  (spec 09) le crea per avere qualcosa da esportare: i file li scrive in una cartella temporanea.

I test ricostruiscono il profilo in un file di configurazione temporaneo, perché la
configurazione di chi li lancia è isolata; la sessione invece si legge dal portachiavi reale.
Per questo qui l'isolamento lascia ``HOME`` com'è: su macOS il portachiavi dell'utente si
trova a partire da ``HOME``, e con una cartella temporanea la sessione non si vedrebbe.
"""

import os

import pytest


@pytest.fixture(autouse=True)
def _isolated_config(
    tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Come in ``tests/conftest.py``, ma senza spostare ``HOME``: serve al portachiavi reale."""
    for name in [name for name in os.environ if name.startswith("PYNTERACTA_DTM_")]:
        monkeypatch.delenv(name)
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path_factory.mktemp("config")))
