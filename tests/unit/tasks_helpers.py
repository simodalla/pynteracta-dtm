# SPDX-License-Identifier: Apache-2.0
"""Viste, righe e risultati finti per le letture tipizzate dei task (spec 10).

Le viste e le loro colonne hanno i nomi reali della piattaforma, uguali per ogni cliente (ADR
0002); progetto, dataset e ogni valore delle righe sono finti e riconoscibili (RNF-003).
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from bigquery_fakes import READ_DATASET, FakeObject, FakeQuery, column

FACT = "FACT_TASK"
STATES = "DATAMART_STATI_ACTUAL_CORE"
USERS = "DIM_UTENTE"
GROUPS = "DIM_GROUP"

SCHEMAS: dict[str, list[dict[str, Any]]] = {
    FACT: [
        column("ID_POST", "INTEGER"),
        column("ID_TASK", "INTEGER"),
        column("NOME_TASK"),
        column("ID_USER", "INTEGER"),
        column("ID_GROUP", "INTEGER"),
        column("DATA_ASSEGNAZIONE", "DATETIME"),
        column("DATA_EVSIONE", "DATETIME"),
        column("CANCELLATO", "INTEGER"),
        column("TYPE_ID", "INTEGER"),
        column("ULTIMA_MODIFICA", "DATETIME"),
    ],
    STATES: [
        column("ID_POST", "INTEGER"),
        column("TITOLO_POST"),
        column("ID_COMMUNITY", "INTEGER"),
        column("NOME_COMMUNITY"),
    ],
    USERS: [
        column("UUID"),
        column("ID_UTENTE", "INTEGER"),
        column("NOME_UTENTE"),
        column("COGNOME_UTENTE"),
        column("EMAIL"),
        column("PHONE"),
    ],
    GROUPS: [
        column("UUID"),
        column("ID_GROUP", "INTEGER"),
        column("NOME_GROUP"),
    ],
}

# Tipi BigQuery dei campi del task, come li restituisce la query con gli alias.
FIELD_TYPES: dict[str, str] = {
    "task_id": "INTEGER",
    "post_id": "INTEGER",
    "title": "STRING",
    "due_at": "DATETIME",
    "completed_at": "DATETIME",
    "modified_at": "DATETIME",
    "deleted": "INTEGER",
    "type_id": "INTEGER",
    "assignee_user_id": "INTEGER",
    "assignee_group_id": "INTEGER",
    "community_id": "INTEGER",
    "community_name": "STRING",
    "assignee_first_name": "STRING",
    "assignee_last_name": "STRING",
    "assignee_email": "STRING",
    "assignee_group_name": "STRING",
}
NAME_FIELDS = ("assignee_first_name", "assignee_last_name", "assignee_email", "assignee_group_name")
BASE_FIELDS = tuple(f for f in FIELD_TYPES if f not in NAME_FIELDS)
# I campi di un task senza nomi, nell'ordine del modello: lo stato si ricava, non si legge.
TASK_FIELDS = (*BASE_FIELDS[:3], "state", *BASE_FIELDS[3:])

DUE = datetime(2030, 1, 31, 9, 30)
DONE = datetime(2030, 1, 30, 8, 15, 1, 123000)
MODIFIED = datetime(2030, 1, 30, 8, 15, 2)


def add_views(client: Any, schemas: dict[str, list[dict[str, Any]]] | None = None) -> None:
    """Aggiunge al dataset di lettura le quattro viste, con gli schemi dati o quelli attesi."""
    for name, columns in (schemas or SCHEMAS).items():
        client.add(READ_DATASET, name, FakeObject("VIEW", columns=columns))


def without(view: str, name: str) -> dict[str, list[dict[str, Any]]]:
    """Gli schemi attesi senza una colonna di una vista."""
    changed = {key: list(value) for key, value in SCHEMAS.items()}
    changed[view] = [c for c in changed[view] if c["name"] != name]
    return changed


def retyped(view: str, name: str, type_: str) -> dict[str, list[dict[str, Any]]]:
    """Gli schemi attesi con il tipo di una colonna cambiato."""
    changed = {key: list(value) for key, value in SCHEMAS.items()}
    changed[view] = [{**c, "type": type_} if c["name"] == name else c for c in changed[view]]
    return changed


def task_row(task_id: int = 1, **values: Any) -> dict[str, Any]:
    """Una riga del risultato della query, con i nomi dei campi come alias."""
    row: dict[str, Any] = {
        "task_id": task_id,
        "post_id": 100 + task_id,
        "title": f"Example task {task_id}",
        "due_at": DUE,
        "completed_at": DONE,
        "modified_at": MODIFIED,
        "deleted": 0,
        "type_id": 1,
        "assignee_user_id": 10 + task_id,
        "assignee_group_id": None,
        "community_id": 7,
        "community_name": "Example community",
        "assignee_first_name": "Example",
        "assignee_last_name": f"Example Person {task_id}",
        "assignee_email": f"person{task_id}@example.com",
        "assignee_group_name": None,
    }
    row.update(values)
    return row


def result(
    rows: list[dict[str, Any]], fields: tuple[str, ...] = BASE_FIELDS, **options: Any
) -> FakeQuery:
    """Il risultato programmato della query, con le sole colonne ``fields``."""
    return FakeQuery(
        columns=[column(name, FIELD_TYPES[name]) for name in fields],
        rows=[{name: row.get(name) for name in fields} for row in rows],
        **options,
    )
