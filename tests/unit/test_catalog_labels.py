# SPDX-License-Identifier: Apache-2.0
"""Etichette dei campi da Interacta: ``--labels`` (04-C07, 04-C08)."""

from __future__ import annotations

import json

import httpx
import pytest
from bigquery_fakes import (
    COMMUNITY_ID,
    COMMUNITY_VIEW,
    READ_DATASET,
    FakeObject,
    column,
    table_rows,
)
from interacta_fakes import PYNTERACTA_PROFILE
from pynteracta import exceptions as pynteracta_exceptions
from pynteracta.client import InteractaClient
from typer.testing import CliRunner

from pynteracta_dtm import _labels, catalog
from pynteracta_dtm._labels import FieldInfo
from pynteracta_dtm.cli import app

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


# --- Etichette non disponibili ---------------------------------------------------------------


UNAVAILABLE = {
    "auth": (
        pynteracta_exceptions.AuthenticationError("INTERACTA-TEXT"),
        f"run 'pynteracta --profile {PYNTERACTA_PROFILE} auth login'",
    ),
    "not-found": (
        pynteracta_exceptions.NotFoundError("INTERACTA-TEXT"),
        f"did not return the post definition of community {COMMUNITY_ID}",
    ),
    "server": (
        pynteracta_exceptions.ServerError("INTERACTA-TEXT"),
        "did not respond (ServerError)",
    ),
    "network": (httpx.ConnectError("INTERACTA-TEXT"), "did not respond (ConnectError)"),
}


@pytest.mark.criterio("04-C08")
@pytest.mark.parametrize("case", sorted(UNAVAILABLE))
def test_interacta_errors_become_a_reason(fake_interacta, case):
    error, reason = UNAVAILABLE[case]
    fake_interacta.error = error

    result = _labels.fetch_labels(PYNTERACTA_PROFILE, COMMUNITY_ID)

    assert isinstance(result, str)
    assert reason in result
    assert "INTERACTA-TEXT" not in result


@pytest.mark.criterio("04-C08")
@pytest.mark.usefixtures("pynteracta_config")
def test_missing_pynteracta_profile_is_a_reason_with_the_real_client():
    result = _labels.fetch_labels("example-missing", COMMUNITY_ID)

    assert result == "the pynteracta profile 'example-missing' is missing or not valid"


# --- CLI -------------------------------------------------------------------------------------


runner = CliRunner()


def _cli(config_file, *args):
    return runner.invoke(app, ["--config-file", str(config_file), *args])


@pytest.mark.criterio("04-C07")
def test_cli_labels_add_label_and_interacta_type(
    labels_config, community_view, fake_interacta, monkeypatch
):
    monkeypatch.setenv("COLUMNS", "240")

    result = _cli(labels_config, "catalog", "fields", COMMUNITY_VIEW, "--labels")

    assert result.exit_code == 0, result.stderr
    assert result.stderr == ""
    header = " ".join(line for line in result.stdout.splitlines() if line.startswith("┃"))
    assert "Label" in header
    assert "Interacta type" in header
    rows = {
        (row[0], row[1]): row for row in table_rows(result.stdout) if row[0] in {"post", "workflow"}
    }
    assert rows["post", "101"][-2:] == ["Example text", "INT"]
    assert rows["workflow", "202"][-2:] == ["Example choice", "ENUM"]
    assert rows["workflow", "101"][-2:] == ["(not found)", ""]


@pytest.mark.criterio("04-C07")
def test_cli_without_labels_does_not_contact_interacta(
    labels_config, community_view, fake_interacta
):
    result = _cli(labels_config, "catalog", "fields", COMMUNITY_VIEW)

    assert result.exit_code == 0, result.stderr
    assert fake_interacta.profiles == []
    assert "Interacta type" not in result.stdout


@pytest.fixture(params=["no-profile", "missing-profile", *sorted(UNAVAILABLE)])
def unavailable(request, catalog_config, labels_config, fake_interacta, monkeypatch):
    """Una configurazione in cui le etichette non arrivano, con il motivo atteso."""
    case = request.param
    if case == "no-profile":
        return catalog_config.read_text(encoding="utf-8").replace(
            f'pynteracta_profile = "{PYNTERACTA_PROFILE}"\n', ""
        ), "has no pynteracta_profile"
    if case == "missing-profile":
        monkeypatch.setattr(_labels, "_client_factory", InteractaClient)
        text = labels_config.read_text(encoding="utf-8").replace(
            PYNTERACTA_PROFILE, "example-missing"
        )
        return text, "the pynteracta profile 'example-missing' is missing or not valid"
    fake_interacta.error, reason = UNAVAILABLE[case]
    return labels_config.read_text(encoding="utf-8"), reason


@pytest.mark.criterio("04-C08")
@pytest.mark.parametrize("output", ["table", "json"])
def test_cli_without_labels_warns_and_exits_0(
    tmp_path, community_view, unavailable, output, monkeypatch
):
    monkeypatch.setenv("COLUMNS", "200")
    text, reason = unavailable
    config = tmp_path / "unavailable.toml"
    config.write_text(text, encoding="utf-8")

    result = runner.invoke(
        app,
        [
            "--config-file",
            str(config),
            "--output",
            output,
            "catalog",
            "fields",
            COMMUNITY_VIEW,
            "--labels",
        ],
    )

    assert result.exit_code == 0, result.stderr
    assert result.stderr.startswith("Warning: labels not available:")
    assert reason in result.stderr.replace("\n", " ")
    if output == "json":
        data = json.loads(result.stdout)
        assert data["labels"] == "unavailable"
        assert reason in data["labels_problem"]
        assert all(f["label"] is None and f["found"] is None for f in data["fields"])
    else:
        assert "Interacta type" not in result.stdout
        assert "id_101_example_text" in result.stdout
