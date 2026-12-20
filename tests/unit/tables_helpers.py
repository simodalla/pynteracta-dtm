# SPDX-License-Identifier: Apache-2.0
"""Repository e dataset finti per i test della materializzazione (spec 08)."""

from __future__ import annotations

from bigquery_fakes import CUSTOM_DATASET, FakeObject, FakeQuery, column

from pynteracta_dtm import _tables, _views
from pynteracta_dtm._tables import TableDeclaration

SOURCE = "example_source"
SOURCE_SQL = "SELECT 1 AS example_id FROM `example-project`.`example_read`.`example_x`"
COLUMNS = [column("example_id", "INTEGER"), column("example_name")]
ROWS = [{"example_id": 1, "example_name": "a"}, {"example_id": 2, "example_name": "b"}]
ESTIMATE = 1_000
REPLACE = f'source = "{SOURCE}"\nmode = "replace"\n'
HISTORY = f'source = "{SOURCE}"\nmode = "history"\n'


def publish_source(client, name=SOURCE, sql=SOURCE_SQL, description=None, *, marked=True):
    """Pubblica la vista d'origine come l'avrebbe pubblicata ``views deploy``."""
    labels = {_views.MARKER_LABEL: _views.fingerprint(sql, description)} if marked else {}
    client.add(
        CUSTOM_DATASET,
        name,
        FakeObject("VIEW", view_query=sql, description=description, labels=labels),
    )


def program_source(client, columns=None, rows=None, estimated=ESTIMATE, name=SOURCE):
    client.dry_runs[name] = FakeQuery(
        columns=COLUMNS if columns is None else columns,
        rows=ROWS if rows is None else rows,
        estimated_bytes=estimated,
    )


def managed_table(client, name, text, *, columns=None, **values):
    """Una tabella creata dallo strumento per la dichiarazione ``text``."""
    import tomllib  # noqa: PLC0415

    declaration = TableDeclaration(name, **tomllib.loads(text))
    labels = {_views.MARKER_LABEL: _tables.table_marker(declaration)}
    partitioning = None
    default = list(COLUMNS)
    if declaration.mode == "history":
        partitioning = {"type": "DAY", "field": declaration.day_column}
        if declaration.retention_days:
            partitioning["expirationMs"] = str(declaration.retention_days * 86_400_000)
        default = [column(declaration.day_column, "DATE"), *COLUMNS]
    obj = FakeObject(
        "TABLE",
        columns=default if columns is None else columns,
        labels=labels,
        time_partitioning=partitioning,
        description=declaration.description,
        **values,
    )
    return client.add(CUSTOM_DATASET, name, obj)
