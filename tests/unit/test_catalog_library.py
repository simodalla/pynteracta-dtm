# SPDX-License-Identifier: Apache-2.0
"""Il catalogo come libreria: interfaccia pubblica, eccezioni, nessuna stampa (04-C10)."""

from __future__ import annotations

import dataclasses
import sys

import pytest
from bigquery_fakes import COMMUNITY_VIEW, READ_DATASET, FakeObject, column
from pynteracta import exceptions as pynteracta_exceptions

from pynteracta_dtm import catalog
from pynteracta_dtm.config import resolve_profile
from pynteracta_dtm.exceptions import BigQueryError, ConfigurationError, DtmError, ViewNameError
from pynteracta_dtm.logging import configure_logging


@pytest.mark.criterio("04-C10")
def test_view_name_error_is_a_dtm_error_and_a_value_error():
    assert issubclass(ViewNameError, DtmError)
    assert issubclass(ViewNameError, ValueError)


PUBLIC = {
    "COMMUNITY_VIEW_PATTERN",
    "CatalogObject",
    "Column",
    "DatasetRole",
    "Field",
    "FieldColumns",
    "FieldMap",
    "FieldOrigin",
    "TableSchema",
    "community_id",
    "field_map",
    "list_objects",
    "parse_columns",
    "table_schema",
    "to_json",
}


class NoStdin:
    """Uno standard input che fa fallire il test se viene letto."""

    def __getattr__(self, name):
        raise AssertionError(f"the catalog read the standard input ({name})")


@pytest.fixture
def library(catalog_profile, fake_bigquery, fake_interacta, labels_config, monkeypatch):
    """BigQuery e Interacta simulati, standard input chiuso; restituisce il profilo."""
    fake_bigquery.add(
        READ_DATASET,
        COMMUNITY_VIEW,
        FakeObject(columns=[column("ID_EXAMPLE"), column("id_101_example_text")]),
    )
    monkeypatch.setattr(sys, "stdin", NoStdin())
    # I log seguono la configurazione di chi chiama (come in 03-C17): qui vanno su stderr.
    configure_logging("debug")
    return catalog_profile()


@pytest.mark.criterio("04-C10")
def test_public_names():
    assert set(catalog.__all__) == PUBLIC
    assert all(hasattr(catalog, name) for name in catalog.__all__)


@pytest.mark.criterio("04-C10")
def test_functions_return_typed_objects_and_print_nothing(library, capsys):
    objects = catalog.list_objects(library)
    schema = catalog.table_schema(library, COMMUNITY_VIEW)
    mapping = catalog.field_map(library, COMMUNITY_VIEW, labels=True)
    fields, fixed = catalog.parse_columns(schema.columns)

    assert all(isinstance(o, catalog.CatalogObject) for o in objects)
    assert isinstance(schema, catalog.TableSchema)
    assert isinstance(mapping, catalog.FieldMap)
    assert mapping.labels == "loaded"
    assert all(isinstance(f, catalog.Field) for f in fields)
    assert all(isinstance(c, catalog.Column) for c in fixed)
    assert capsys.readouterr().out == ""


@pytest.mark.criterio("04-C10")
def test_unavailable_labels_are_a_result_not_an_exception(library, fake_interacta, capsys):
    fake_interacta.error = pynteracta_exceptions.ServerError("INTERACTA-TEXT")

    mapping = catalog.field_map(library, COMMUNITY_VIEW, labels=True)

    assert mapping.labels == "unavailable"
    assert mapping.labels_problem == "Interacta did not respond (ServerError)"
    assert all(f.label is None and f.found is None for f in mapping.fields)
    assert capsys.readouterr().out == ""


@pytest.mark.criterio("04-C10")
@pytest.mark.parametrize(
    ("call", "error"),
    [
        (lambda p: catalog.field_map(p, "EXAMPLE_VIEW"), ViewNameError),
        (
            lambda p: catalog.list_objects(resolve_profile("noproject", config_file=p.config_file)),
            ConfigurationError,
        ),
        (lambda p: catalog.table_schema(p, "EXAMPLE_MISSING"), BigQueryError),
        (lambda p: catalog.community_id("EXAMPLE_VIEW"), ViewNameError),
    ],
    ids=["view-name", "configuration", "bigquery", "community-id"],
)
def test_errors_derive_from_the_package_base(library, call, error):
    with pytest.raises(error) as raised:
        call(library)

    assert isinstance(raised.value, DtmError)


@pytest.mark.criterio("04-C10")
@pytest.mark.parametrize(
    "kind",
    [
        catalog.CatalogObject,
        catalog.Column,
        catalog.TableSchema,
        catalog.FieldColumns,
        catalog.Field,
        catalog.FieldMap,
    ],
)
def test_types_are_frozen_dataclasses(kind):
    assert dataclasses.is_dataclass(kind)
    assert kind.__dataclass_params__.frozen


@pytest.mark.criterio("04-C10")
def test_to_json_rejects_other_values():
    with pytest.raises(TypeError):
        catalog.to_json({"not": "a catalog object"})
