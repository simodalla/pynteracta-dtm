# SPDX-License-Identifier: Apache-2.0
"""Etichette dei campi da Interacta: ``--labels`` (04-C07, 04-C08)."""

from __future__ import annotations

import pytest
from bigquery_fakes import COMMUNITY_ID, COMMUNITY_VIEW, READ_DATASET, FakeObject, column
from interacta_fakes import PYNTERACTA_PROFILE

from pynteracta_dtm import _labels, catalog
from pynteracta_dtm._labels import FieldInfo

VIEW_COLUMNS = [
    column("ID_EXAMPLE", "INTEGER"),
    column("id_101_example_text"),
    column("id_102_example_list", "RECORD", "REPEATED", fields=[column("value1")]),
    column("id_103_example_note"),
    column("wf_101_example_flag", "BOOLEAN"),
    column("wf_202_example_choice"),
]


@pytest.fixture
def community_view(fake_bigquery):
    fake_bigquery.add(READ_DATASET, COMMUNITY_VIEW, FakeObject(columns=VIEW_COLUMNS))
    return fake_bigquery


def _labelled(mapping):
    return [(f.origin, f.field_id, f.label, f.interacta_type, f.found) for f in mapping.fields]


# --- Libreria --------------------------------------------------------------------------------


@pytest.mark.criterio("04-C07")
def test_fetch_labels_reads_post_and_screen_fields(fake_interacta):
    labels = _labels.fetch_labels(PYNTERACTA_PROFILE, COMMUNITY_ID)

    assert labels == _labels.Labels(
        post={
            101: FieldInfo("Example text", "INT"),
            102: FieldInfo("Example list", "ENUM"),
            103: FieldInfo("Example note", None),
        },
        workflow={202: FieldInfo("Example choice", "ENUM")},
    )
    assert fake_interacta.profiles == [PYNTERACTA_PROFILE]
    assert fake_interacta.requests == [COMMUNITY_ID]
    assert fake_interacta.closed == 1


@pytest.mark.criterio("04-C07")
def test_without_workflow_the_screen_fields_are_empty(fake_interacta):
    from interacta_fakes import post_definition  # noqa: PLC0415

    fake_interacta.definition = post_definition(COMMUNITY_ID, workflow=False)

    labels = _labels.fetch_labels(PYNTERACTA_PROFILE, COMMUNITY_ID)

    assert isinstance(labels, _labels.Labels)
    assert labels.workflow == {}


@pytest.mark.criterio("04-C07")
def test_field_map_with_labels(labels_config, community_view, fake_interacta):
    from pynteracta_dtm.config import resolve_profile  # noqa: PLC0415

    mapping = catalog.field_map(
        resolve_profile("example", config_file=labels_config), COMMUNITY_VIEW, labels=True
    )

    assert mapping.labels == "loaded"
    assert mapping.labels_problem is None
    assert _labelled(mapping) == [
        ("post", 101, "Example text", "INT", True),
        ("post", 102, "Example list", "ENUM", True),
        ("post", 103, "Example note", None, True),
        ("workflow", 101, None, None, False),
        ("workflow", 202, "Example choice", "ENUM", True),
    ]


@pytest.mark.criterio("04-C07")
def test_without_labels_interacta_is_not_contacted(labels_config, community_view, fake_interacta):
    from pynteracta_dtm.config import resolve_profile  # noqa: PLC0415

    mapping = catalog.field_map(
        resolve_profile("example", config_file=labels_config), COMMUNITY_VIEW
    )

    assert mapping.labels == "none"
    assert fake_interacta.profiles == []
