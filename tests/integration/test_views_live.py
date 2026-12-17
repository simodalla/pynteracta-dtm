# SPDX-License-Identifier: Apache-2.0
"""Viste come file su un datamart reale (spec 06), parte facoltativa della verifica.

Usa le variabili di ``tests/integration/conftest.py`` e in più ``DTM_IT_CUSTOM_DATASET``, il
dataset personalizzato: senza, i test saltano. È tutto in sola lettura: metadati e prove a secco su
BigQuery, file solo in una cartella temporanea. Le asserzioni guardano esiti e conteggi; i messaggi
di errore non riportano nomi o SQL reali (RNF-003, RNF-007).
"""

import os
from collections import Counter

import pytest

from pynteracta_dtm import content, views
from pynteracta_dtm.config import resolve_profile

ENV = (
    "DTM_IT_PROFILE",
    "DTM_IT_PROJECT",
    "DTM_IT_READ_DATASET",
    "DTM_IT_CLIENT_ID",
    "DTM_IT_CUSTOM_DATASET",
)


@pytest.fixture
def live(tmp_path):
    """Il profilo della sessione reale, con un repository dei contenuti temporaneo."""
    missing = [name for name in ENV if not os.environ.get(name)]
    if missing:
        pytest.skip(f"set {', '.join(missing)} to run the live views test")
    name, project, dataset, client_id, custom = (os.environ[var] for var in ENV)
    path = tmp_path / "config.toml"
    path.write_text(
        f'[profiles."{name}"]\n'
        f'project = "{project}"\n'
        f'read_dataset = "{dataset}"\n'
        f'custom_dataset = "{custom}"\n'
        f'google_client_id = "{client_id}"\n'
        f"content_dir = '{tmp_path / 'content'}'\n",
        encoding="utf-8",
    )

    def _profile(**overrides):
        return resolve_profile(name, config_file=path, overrides=overrides)

    content.init_content(_profile())
    return _profile


def _outcomes(results):
    return Counter(result.outcome for result in results)


def test_pull_check_and_diff(live):
    pulled = _outcomes(views.pull_views(live()))
    again = _outcomes(views.pull_views(live()))
    files = views.check_views(live())
    published = views.check_views(live(), published=True)
    compared = _outcomes(views.diff_views(live()))

    assert set(pulled) <= {"written", "skipped"}
    assert again["unchanged"] == pulled["written"]
    assert len(files) == len(published) == pulled["written"]
    assert set(compared) <= {"equal"}


def test_dry_run_over_the_cap_still_gives_the_estimate(live):
    """Con un tetto di 1 byte BigQuery può dare la stima o rifiutare la prova.

    Se questo test fallisce, la prova a secco oltre il tetto viene rifiutata: le viste restano
    valide, ma senza i byte stimati.
    """
    views.pull_views(live())

    over = [r for r in views.check_views(live(max_bytes_billed=1)) if r.over_limit]

    if not over:
        pytest.skip("no view of the custom dataset reads more than 1 byte")
    assert sum(r.estimated_bytes is None for r in over) == 0


def test_duplicate_columns_are_found_and_suffixes_are_not(live, tmp_path):
    """BigQuery rinomina le colonne doppie di una query, ma rifiuta una vista che le ha."""
    folder = tmp_path / "content" / "views"
    (folder / "example_double.sql").write_text("SELECT 1 AS a, 2 AS A, 3 AS a_1", encoding="utf-8")
    (folder / "example_suffix.sql").write_text("SELECT 1 AS a, 2 AS a_1", encoding="utf-8")

    double, suffix = views.check_views(live())

    assert (double.outcome, suffix.outcome) == ("invalid", "valid")
