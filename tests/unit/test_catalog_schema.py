# SPDX-License-Identifier: Apache-2.0
"""Schema di un oggetto: ``catalog.table_schema`` e ``catalog schema`` (04-C03, 04-C04)."""

from __future__ import annotations

import json

import pytest
from bigquery_fakes import CUSTOM_DATASET, PROJECT, READ_DATASET, FakeObject, column, table_rows
from google.api_core import exceptions as api_exceptions
from typer.testing import CliRunner

from pynteracta_dtm import catalog
from pynteracta_dtm.cli import app
from pynteracta_dtm.cli._common import EXIT_BIGQUERY, EXIT_CONFIG
from pynteracta_dtm.exceptions import BigQueryError, ConfigurationError

OBJECT = "EXAMPLE_NESTED"
COLUMNS = [
    column("ID_EXAMPLE", "INTEGER", "REQUIRED", description="example id"),
    column(
        "parent",
        "RECORD",
        "REPEATED",
        description="example parent",
        fields=[
            column("child", "RECORD", fields=[column("leaf", "STRING", description="example")]),
            column("sibling", "INTEGER"),
        ],
    ),
]

runner = CliRunner()


@pytest.fixture
def nested(fake_bigquery):
    fake_bigquery.add(READ_DATASET, OBJECT, FakeObject(type="VIEW", columns=COLUMNS))
    fake_bigquery.add(CUSTOM_DATASET, "example_table", FakeObject(type="TABLE", columns=COLUMNS))
    return fake_bigquery


def _cli(config_file, *args, profile=None):
    head = ["--config-file", str(config_file)]
    if profile is not None:
        head += ["--profile", profile]
    return runner.invoke(app, [*head, *args])


# --- Libreria --------------------------------------------------------------------------------


@pytest.mark.criterio("04-C03")
def test_schema_has_nested_columns_and_a_flat_view(catalog_profile, nested):
    schema = catalog.table_schema(catalog_profile(), OBJECT)

    assert (schema.dataset, schema.dataset_id, schema.name, schema.type) == (
        "read",
        READ_DATASET,
        OBJECT,
        "VIEW",
    )
    assert [c.name for c in schema.columns] == ["ID_EXAMPLE", "parent"]
    parent = schema.columns[1]
    assert (parent.type, parent.mode, parent.description) == (
        "RECORD",
        "REPEATED",
        "example parent",
    )
    assert parent.fields[0].fields[0].path == "parent.child.leaf"
    assert [(c.path, c.type, c.mode) for c in schema.flat()] == [
        ("ID_EXAMPLE", "INTEGER", "REQUIRED"),
        ("parent", "RECORD", "REPEATED"),
        ("parent.child", "RECORD", "NULLABLE"),
        ("parent.child.leaf", "STRING", "NULLABLE"),
        ("parent.sibling", "INTEGER", "NULLABLE"),
    ]
    assert nested.methods() == ["get_table", "close"]


@pytest.mark.criterio("04-C03")
def test_custom_dataset_is_asked_for_the_object(catalog_profile, nested):
    schema = catalog.table_schema(catalog_profile(), "example_table", dataset="custom")

    assert (schema.dataset, schema.dataset_id, schema.type) == ("custom", CUSTOM_DATASET, "TABLE")
    assert nested.calls[0].target == f"{CUSTOM_DATASET}.example_table"


@pytest.mark.criterio("04-C04")
@pytest.mark.parametrize(
    ("error", "text"),
    [
        (api_exceptions.NotFound("missing"), "did not find"),
        (api_exceptions.Forbidden("no"), "denied"),
    ],
)
def test_missing_or_denied_object_names_dataset_and_object(catalog_profile, nested, error, text):
    nested.errors[f"{READ_DATASET}.{OBJECT}"] = error

    with pytest.raises(BigQueryError) as raised:
        catalog.table_schema(catalog_profile(), OBJECT)

    message = str(raised.value)
    assert text in message
    assert all(value in message for value in (OBJECT, READ_DATASET, PROJECT))


@pytest.mark.criterio("04-C04")
@pytest.mark.parametrize(
    "name", [f"{READ_DATASET}.{OBJECT}", f"{PROJECT}.{READ_DATASET}.{OBJECT}", ""]
)
def test_qualified_or_empty_name_is_not_found_without_requests(catalog_profile, nested, name):
    with pytest.raises(BigQueryError, match="did not find"):
        catalog.table_schema(catalog_profile(), name)

    assert nested.calls == []


@pytest.mark.criterio("04-C04")
def test_custom_without_custom_dataset_is_a_configuration_error(catalog_profile, nested):
    with pytest.raises(ConfigurationError, match="custom_dataset"):
        catalog.table_schema(catalog_profile("nocustom"), OBJECT, dataset="custom")

    assert nested.calls == []


# --- CLI -------------------------------------------------------------------------------------


@pytest.mark.criterio("04-C03")
def test_cli_schema_prints_one_row_per_column_with_dotted_paths(catalog_config, nested):
    result = _cli(catalog_config, "catalog", "schema", OBJECT)

    assert result.exit_code == 0, result.stderr
    assert f"{PROJECT}.{READ_DATASET}.{OBJECT} (VIEW)" in result.stdout.replace("\n", "")
    header = next(line for line in result.stdout.splitlines() if "Column" in line)
    assert all(name in header for name in ("Column", "Type", "Mode", "Description"))
    assert table_rows(result.stdout) == [
        ["ID_EXAMPLE", "INTEGER", "REQUIRED", "example id"],
        ["parent", "RECORD", "REPEATED", "example parent"],
        ["parent.child", "RECORD", "NULLABLE", ""],
        ["parent.child.leaf", "STRING", "NULLABLE", "example"],
        ["parent.sibling", "INTEGER", "NULLABLE", ""],
    ]


@pytest.mark.criterio("04-C03")
def test_cli_schema_json_keeps_columns_nested(catalog_config, nested):
    result = _cli(catalog_config, "--output", "json", "catalog", "schema", OBJECT)

    assert result.exit_code == 0, result.stderr
    data = json.loads(result.stdout)
    assert (data["dataset"], data["dataset_id"], data["name"], data["type"]) == (
        "read",
        READ_DATASET,
        OBJECT,
        "VIEW",
    )
    leaf = data["columns"][1]["fields"][0]["fields"][0]
    assert leaf == {
        "name": "leaf",
        "path": "parent.child.leaf",
        "type": "STRING",
        "mode": "NULLABLE",
        "description": "example",
        "fields": [],
    }


@pytest.mark.criterio("04-C03")
def test_cli_schema_custom_dataset(catalog_config, nested):
    result = _cli(catalog_config, "catalog", "schema", "example_table", "--dataset", "custom")

    assert result.exit_code == 0, result.stderr
    assert nested.calls[0].target == f"{CUSTOM_DATASET}.example_table"


@pytest.mark.criterio("04-C04")
@pytest.mark.parametrize("error", [api_exceptions.NotFound("x"), api_exceptions.Forbidden("x")])
def test_cli_missing_or_denied_object_exits_5(catalog_config, nested, error):
    nested.errors[f"{READ_DATASET}.{OBJECT}"] = error

    result = _cli(catalog_config, "catalog", "schema", OBJECT)

    assert result.exit_code == EXIT_BIGQUERY
    assert OBJECT in result.stderr
    assert READ_DATASET in result.stderr
    assert result.stdout == ""


@pytest.mark.criterio("04-C04")
def test_cli_dotted_name_exits_5_without_requests(catalog_config, nested):
    result = _cli(catalog_config, "catalog", "schema", f"{READ_DATASET}.{OBJECT}")

    assert result.exit_code == EXIT_BIGQUERY
    assert nested.calls == []


@pytest.mark.criterio("04-C04")
def test_cli_custom_without_custom_dataset_exits_3(catalog_config, nested):
    result = _cli(
        catalog_config, "catalog", "schema", OBJECT, "--dataset", "custom", profile="nocustom"
    )

    assert result.exit_code == EXIT_CONFIG
    assert "custom_dataset" in result.stderr
