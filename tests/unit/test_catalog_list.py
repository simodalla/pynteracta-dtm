# SPDX-License-Identifier: Apache-2.0
"""Elenco degli oggetti: ``catalog.list_objects`` e ``catalog list`` (04-C01, 04-C02)."""

from __future__ import annotations

import json
from datetime import UTC, datetime

import pytest
from bigquery_fakes import CUSTOM_DATASET, PROJECT, READ_DATASET, FakeObject
from google.api_core import exceptions as api_exceptions
from typer.testing import CliRunner

from pynteracta_dtm import catalog
from pynteracta_dtm.cli import app
from pynteracta_dtm.cli._common import EXIT_BIGQUERY, EXIT_CONFIG
from pynteracta_dtm.exceptions import BigQueryError, ConfigurationError

OLD = datetime(2025, 5, 6, 7, 8, 9, tzinfo=UTC)


@pytest.fixture
def two_datasets(fake_bigquery):
    """Oggetti in ordine sparso, di tre tipi, nei due dataset."""
    fake_bigquery.add(READ_DATASET, "EXAMPLE_ZETA", FakeObject(type="VIEW"))
    fake_bigquery.add(READ_DATASET, "EXAMPLE_ALPHA", FakeObject(type="TABLE", created=OLD))
    fake_bigquery.add(CUSTOM_DATASET, "example_mat", FakeObject(type="MATERIALIZED_VIEW"))
    fake_bigquery.add(CUSTOM_DATASET, "example_base", FakeObject(type="VIEW"))
    return fake_bigquery


def _names(objects):
    return [(o.dataset, o.name, o.type) for o in objects]


# --- Libreria --------------------------------------------------------------------------------


@pytest.mark.criterio("04-C01")
def test_lists_both_datasets_sorted_by_role_and_name(catalog_profile, two_datasets):
    objects = catalog.list_objects(catalog_profile())

    assert _names(objects) == [
        ("read", "EXAMPLE_ALPHA", "TABLE"),
        ("read", "EXAMPLE_ZETA", "VIEW"),
        ("custom", "example_base", "VIEW"),
        ("custom", "example_mat", "MATERIALIZED_VIEW"),
    ]
    assert objects[0].dataset_id == READ_DATASET
    assert objects[2].dataset_id == CUSTOM_DATASET
    assert objects[0].created == OLD
    assert objects[0].created.tzinfo is not None
    assert two_datasets.methods() == ["list_tables", "list_tables", "close"]


@pytest.mark.criterio("04-C01")
@pytest.mark.parametrize(("role", "expected"), [("read", READ_DATASET), ("custom", CUSTOM_DATASET)])
def test_dataset_option_filters(catalog_profile, two_datasets, role, expected):
    objects = catalog.list_objects(catalog_profile(), dataset=role)

    assert {o.dataset for o in objects} == {role}
    assert [c.target for c in two_datasets.calls if c.method == "list_tables"] == [expected]


@pytest.mark.criterio("04-C02")
def test_without_custom_dataset_only_the_read_dataset_is_listed(catalog_profile, two_datasets):
    objects = catalog.list_objects(catalog_profile("nocustom"))

    assert {o.dataset for o in objects} == {"read"}


@pytest.mark.criterio("04-C02")
def test_custom_without_custom_dataset_is_a_configuration_error(catalog_profile, fake_bigquery):
    with pytest.raises(ConfigurationError, match="custom_dataset"):
        catalog.list_objects(catalog_profile("nocustom"), dataset="custom")

    assert fake_bigquery.calls == []
    assert fake_bigquery.built == 0


@pytest.mark.criterio("04-C02")
@pytest.mark.parametrize(
    "error", [api_exceptions.NotFound("missing"), api_exceptions.Forbidden("denied")]
)
def test_failing_custom_dataset_fails_the_whole_list(catalog_profile, two_datasets, error):
    two_datasets.errors[CUSTOM_DATASET] = error

    with pytest.raises(BigQueryError) as raised:
        catalog.list_objects(catalog_profile())

    assert PROJECT in str(raised.value)
    assert CUSTOM_DATASET in str(raised.value)
    assert two_datasets.methods()[-1] == "close"


@pytest.mark.criterio("04-C01")
def test_to_json_gives_iso_dates_with_time_zone(catalog_profile, two_datasets):
    data = [catalog.to_json(o) for o in catalog.list_objects(catalog_profile(), dataset="read")]

    assert data[0] == {
        "dataset": "read",
        "dataset_id": READ_DATASET,
        "name": "EXAMPLE_ALPHA",
        "type": "TABLE",
        "created": "2025-05-06T07:08:09+00:00",
    }


# --- CLI -------------------------------------------------------------------------------------


runner = CliRunner()


def _cli(config_file, *args, profile=None):
    head = ["--config-file", str(config_file)]
    if profile is not None:
        head += ["--profile", profile]
    return runner.invoke(app, [*head, *args])


@pytest.mark.criterio("04-C01")
def test_cli_list_prints_one_row_per_object_in_order(catalog_config, two_datasets):
    result = _cli(catalog_config, "catalog", "list")

    assert result.exit_code == 0, result.stderr
    lines = result.stdout.splitlines()
    header = next(line for line in lines if "Dataset" in line)
    assert all(name in header for name in ("Dataset", "Name", "Type", "Created"))
    rows = [line for line in lines if "EXAMPLE_" in line or "example_" in line]
    assert [row.split("│")[2].strip() for row in rows] == [
        "EXAMPLE_ALPHA",
        "EXAMPLE_ZETA",
        "example_base",
        "example_mat",
    ]
    assert "2025-05-06T07:08:09+00:00" in rows[0]
    assert "MATERIALIZED_VIEW" in rows[3]


@pytest.mark.criterio("04-C01")
@pytest.mark.parametrize(
    ("role", "present", "absent"),
    [("read", "EXAMPLE_", "example_"), ("custom", "example_", "EXAMPLE_")],
)
def test_cli_dataset_option_filters(catalog_config, two_datasets, role, present, absent):
    result = _cli(catalog_config, "catalog", "list", "--dataset", role)

    assert result.exit_code == 0, result.stderr
    assert present in result.stdout
    assert absent not in result.stdout.replace(READ_DATASET, "").replace(CUSTOM_DATASET, "")


@pytest.mark.criterio("04-C01")
def test_cli_list_json(catalog_config, two_datasets):
    result = _cli(catalog_config, "--output", "json", "catalog", "list")

    assert result.exit_code == 0, result.stderr
    data = json.loads(result.stdout)
    assert [item["name"] for item in data] == [
        "EXAMPLE_ALPHA",
        "EXAMPLE_ZETA",
        "example_base",
        "example_mat",
    ]
    assert set(data[0]) == {"dataset", "dataset_id", "name", "type", "created"}
    assert data[0]["created"].endswith("+00:00")


@pytest.mark.criterio("04-C02")
def test_cli_without_custom_dataset_lists_only_read(catalog_config, two_datasets):
    result = _cli(catalog_config, "--output", "json", "catalog", "list", profile="nocustom")

    assert result.exit_code == 0, result.stderr
    assert {item["dataset"] for item in json.loads(result.stdout)} == {"read"}


@pytest.mark.criterio("04-C02")
def test_cli_custom_without_custom_dataset_exits_3(catalog_config, fake_bigquery):
    result = _cli(catalog_config, "catalog", "list", "--dataset", "custom", profile="nocustom")

    assert result.exit_code == EXIT_CONFIG
    assert "custom_dataset" in result.stderr
    assert result.stdout == ""
    assert fake_bigquery.calls == []


@pytest.mark.criterio("04-C02")
@pytest.mark.parametrize(
    "error", [api_exceptions.NotFound("missing"), api_exceptions.Forbidden("denied")]
)
def test_cli_failing_custom_dataset_exits_5_without_partial_output(
    catalog_config, two_datasets, error
):
    two_datasets.errors[CUSTOM_DATASET] = error

    result = _cli(catalog_config, "catalog", "list")

    assert result.exit_code == EXIT_BIGQUERY
    assert PROJECT in result.stderr
    assert CUSTOM_DATASET in result.stderr
    assert result.stdout == ""
