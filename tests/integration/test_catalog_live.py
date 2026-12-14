# SPDX-License-Identifier: Apache-2.0
"""Catalogo su un datamart reale (spec 04), parte ripetibile e facoltativa della verifica.

Usa le variabili di ``tests/integration/conftest.py`` e in più, facoltativa,
``DTM_IT_COMMUNITY_VIEW``: il nome di una vista per community del dataset di lettura. Senza le
variabili ``DTM_IT_*`` del profilo i test saltano; senza ``DTM_IT_COMMUNITY_VIEW`` salta solo la
mappa dei campi. Le asserzioni guardano forme e conteggi, mai nomi o etichette reali (RNF-003).
"""

import os

import pytest

from pynteracta_dtm import catalog
from pynteracta_dtm.config import resolve_profile

ENV = ("DTM_IT_PROFILE", "DTM_IT_PROJECT", "DTM_IT_READ_DATASET", "DTM_IT_CLIENT_ID")
VIEW_ENV = "DTM_IT_COMMUNITY_VIEW"


@pytest.fixture
def live_profile(tmp_path):
    """Il profilo della sessione reale, ricostruito in un file di configurazione temporaneo."""
    missing = [name for name in ENV if not os.environ.get(name)]
    if missing:
        pytest.skip(f"set {', '.join(missing)} to run the live catalog test")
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


def test_read_dataset_lists_objects_and_reads_a_schema(live_profile):
    objects = catalog.list_objects(live_profile, dataset="read")

    assert objects, "the read dataset has no tables or views"
    assert all(o.dataset == "read" for o in objects)
    schema = catalog.table_schema(live_profile, objects[0].name)
    assert schema.columns


def test_community_view_has_fields(live_profile):
    view = os.environ.get(VIEW_ENV)
    if not view:
        pytest.skip(f"set {VIEW_ENV} to map a community view")

    mapping = catalog.field_map(live_profile, view)

    assert mapping.community_id == catalog.community_id(view)
    assert mapping.fields
    assert {f.origin for f in mapping.fields} <= {"post", "workflow"}
