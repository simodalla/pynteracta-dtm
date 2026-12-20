# SPDX-License-Identifier: Apache-2.0
"""Dichiarazioni, origini pubblicate e risultati programmati per le esportazioni (spec 09).

Sta sopra :mod:`tables_helpers`: l'origine di un'esportazione è una vista pubblicata come farebbe
``views deploy`` o una tabella creata come farebbe ``tables materialize``.
"""

from __future__ import annotations

from bigquery_fakes import FakeQuery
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
