# SPDX-License-Identifier: Apache-2.0
"""Dichiarazioni, origini pubblicate e risultati programmati per le esportazioni (spec 09).

Sta sopra :mod:`tables_helpers`: l'origine di un'esportazione è una vista pubblicata come farebbe
``views deploy`` o una tabella creata come farebbe ``tables materialize``.
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal

from bigquery_fakes import FakeQuery, column, schema_fields
from google.api_core import exceptions as api_exceptions
from tables_helpers import (
    COLUMNS,
    ESTIMATE,
    REPLACE,
    ROWS,
    SOURCE,
    SOURCE_SQL,
    managed_table,
    publish_source,
)

from pynteracta_dtm import export_run
from pynteracta_dtm.reading import ReadResult

TABLE = "example_table"
CSV = f'source = "{SOURCE}"\nformat = "csv"\n'
READ = "SELECT * FROM `example-project`.`example_custom`.`{}`"


def declaration(source=SOURCE, fmt="csv", **keys):
    """Il testo di una dichiarazione; le altre chiavi come valori TOML già scritti."""
    lines = [f'source = "{source}"', f'format = "{fmt}"', *(f"{k} = {v}" for k, v in keys.items())]
    return "\n".join(lines) + "\n"


def program(client, name=SOURCE, **values):
    """Programma prova a secco, job e righe della lettura dell'oggetto ``name``."""
    values = {"columns": COLUMNS, "rows": ROWS, "estimated_bytes": ESTIMATE, **values}
    query = FakeQuery(**values)
    # Con gli apici: un nome non deve valere per un altro che comincia allo stesso modo.
    client.dry_runs[f"`{name}`"] = query
    return query


def refuse(client, name=SOURCE, message="Not found: Table example"):
    """Fa rifiutare a BigQuery la prova a secco della lettura di ``name``."""
    error = api_exceptions.NotFound(message, errors=[{"reason": "notFound", "message": message}])
    return program(client, name, dry_run_error=error)


def view_source(repo, client, name=SOURCE, sql=SOURCE_SQL, **values):
    """Una vista del repository, pubblicata uguale al file e con le sue righe programmate."""
    repo.write(name, sql)
    publish_source(client, name, sql)
    return program(client, name, **values)


def table_source(repo, client, name=TABLE, view=SOURCE, **values):
    """Una tabella dichiarata in ``tables/``, creata dallo strumento, con le sue righe."""
    if not (repo.views / f"{view}.sql").exists():
        repo.write(view, SOURCE_SQL)
    text = REPLACE.replace(SOURCE, view)
    repo.write_table(name, text)
    managed_table(client, name, text)
    return program(client, name, **values)


def dry_runs(client):
    return [call for call in client.calls if call.method == "dry_run"]


def by_name(results):
    return {result.name: result for result in results}


# --- Risultati con ogni tipo di valore -------------------------------------------------------

_STRUCT = column(
    "example_struct", "RECORD", fields=[column("example_a", "INTEGER"), column("example_b")]
)
RICH_COLUMNS = [
    _STRUCT,
    {**_STRUCT, "name": "example_list", "mode": "REPEATED"},
    column("example_null"),
    column("example_ts", "TIMESTAMP"),
    column("example_date", "DATE"),
    column("example_num", "NUMERIC"),
    column("example_bytes", "BYTES"),
    column("example_bool", "BOOLEAN"),
]
RICH_ROWS = [
    {
        "example_struct": {"example_a": 1, "example_b": "Example Person"},
        "example_list": [{"example_a": 2, "example_b": None}],
        "example_null": None,
        "example_ts": datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC),
        "example_date": date(2026, 1, 2),
        "example_num": Decimal("12.345678901"),
        "example_bytes": b"\x00\x01example",
        "example_bool": True,
    },
    {
        "example_struct": None,
        "example_list": [],
        "example_null": "Example text",
        "example_ts": None,
        "example_date": None,
        "example_num": None,
        "example_bytes": None,
        "example_bool": False,
    },
]


def as_result(columns, rows):
    """Lo stesso risultato come lo darebbe ``query``, da scrivere con ``export.export_result``."""
    schema = tuple(schema_fields(columns))
    return ReadResult(
        columns=(),
        rows=tuple(rows),
        total_rows=len(rows),
        truncated=False,
        job_id=None,
        bytes_processed=None,
        bytes_billed=None,
        source="query",
        schema=schema,
    )


# --- Piano ed esecuzione ---------------------------------------------------------------------


def profile_of(repo, out, **overrides):
    """Il profilo del repository con la cartella dei file esportati."""
    return repo.profile(export_dir=str(out), **overrides)


def run_exports(repo, out, *names, **overrides):
    """Fa il piano e lo esegue, come ``export run``."""
    resolved = profile_of(repo, out, **overrides)
    return export_run.run_exports(resolved, export_run.plan_exports(resolved, names))


def jobs(client):
    """Le chiamate che hanno lanciato un job di lettura."""
    return [call for call in client.calls if call.method == "query"]


def snapshot(folder):
    """Ogni file sotto ``folder``, con il contenuto: per vedere che cosa cambia sul disco."""
    if not folder.exists():
        return {}
    return {
        str(path.relative_to(folder)): path.read_bytes() if path.is_file() else None
        for path in sorted(folder.rglob("*"))
    }
