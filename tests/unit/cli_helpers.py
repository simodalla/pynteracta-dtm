# SPDX-License-Identifier: Apache-2.0
"""Un profilo, un repository e un datamart finti su cui ogni comando di lettura riesce (spec 12)."""

from __future__ import annotations

import tasks_helpers
from bigquery_fakes import COMMUNITY_VIEW, READ_DATASET, FakeObject, FakeQuery, column
from exports_helpers import declaration, view_source
from tables_helpers import REPLACE

TABLE = "EXAMPLE_TABLE"

# I comandi in cui il formato ha effetto, con gli argomenti di una chiamata che riesce.
COMMANDS: dict[str, list[str]] = {
    "config show": [],
    "config get": ["project"],
    "config list": [],
    "auth status": [],
    "catalog list": [],
    "catalog schema": [TABLE],
    "catalog fields": [COMMUNITY_VIEW],
    "content init": [],
    "guide": [],
    "query": ["SELECT 1"],
    "preview": [TABLE],
    "tasks list": [],
    "tasks get": ["1"],
    "views pull": [],
    "views check": [],
    "views diff": [],
    "views deploy": ["--dry-run"],
    "tables check": [],
    "tables materialize": ["--dry-run"],
    "export check": [],
    "export run": ["--dry-run"],
}


def prepare(repo, client, export_dir):
    """Riempie il datamart finto e il repository dei contenuti, e completa il profilo."""
    columns = [column("example_id", "INTEGER"), column("example_name")]
    rows = [{"example_id": 1, "example_name": "Example Person"}]
    client.add(READ_DATASET, TABLE, FakeObject("TABLE", columns=columns, rows=rows))
    client.add(READ_DATASET, COMMUNITY_VIEW, FakeObject(columns=[column("id_7")]))
    client.query_result = FakeQuery(columns=columns, rows=rows)
    tasks_helpers.add_views(client)
    client.dry_runs[tasks_helpers.FACT] = tasks_helpers.result([tasks_helpers.task_row(1)])
    view_source(repo, client)
    repo.write_table("example_table", REPLACE)
    repo.write_export("example_export", declaration())
    text = repo.config.read_text(encoding="utf-8")
    exports = f"[profiles.example]\nexport_dir = '{export_dir}'\n"
    repo.config.write_text(text.replace("[profiles.example]\n", exports, 1), encoding="utf-8")
