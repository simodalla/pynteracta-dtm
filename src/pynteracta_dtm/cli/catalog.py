# SPDX-License-Identifier: Apache-2.0
"""Comandi ``catalog``: oggetti dei dataset, schemi e mappa dei campi (spec 04)."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Annotated

import typer

from pynteracta_dtm import catalog
from pynteracta_dtm.cli._common import OutputFormat, auth_errors, get_state, print_json, print_table

app = typer.Typer(
    help="Explore the datamart: objects, schemas and community view fields.",
    no_args_is_help=True,
)


class DatasetChoice(StrEnum):
    """Il dataset del profilo su cui lavorare."""

    READ = "read"
    CUSTOM = "custom"


def _created(value: datetime | None) -> str | None:
    return None if value is None else value.isoformat()


@app.command("list")
def list_command(
    ctx: typer.Context,
    dataset: Annotated[
        DatasetChoice | None,
        typer.Option(
            "--dataset",
            help="Only this dataset of the profile. Default: both (read only if the profile "
            "has no custom_dataset).",
        ),
    ] = None,
) -> None:
    """List the tables and views of the profile datasets."""
    state = get_state(ctx)
    with auth_errors(state):
        objects = catalog.list_objects(state.resolve(), None if dataset is None else dataset.value)
    if state.output is OutputFormat.JSON:
        print_json([catalog.to_json(o) for o in objects])
        return
    print_table(
        ["Dataset", "Name", "Type", "Created"],
        [(o.dataset_id, o.name, o.type, _created(o.created)) for o in objects],
    )


_DATASET_HELP = "Dataset of the profile to look in. Default: read."


@app.command("schema")
def schema_command(
    ctx: typer.Context,
    name: Annotated[str, typer.Argument(help="Table or view name, without project or dataset.")],
    dataset: Annotated[
        DatasetChoice, typer.Option("--dataset", help=_DATASET_HELP)
    ] = DatasetChoice.READ,
) -> None:
    """Show the columns of a table or view, nested columns included."""
    state = get_state(ctx)
    with auth_errors(state):
        resolved = state.resolve()
        schema = catalog.table_schema(resolved, name, dataset=dataset.value)
    if state.output is OutputFormat.JSON:
        print_json(catalog.to_json(schema))
        return
    print_table(
        ["Column", "Type", "Mode", "Description"],
        [(c.path, c.type, c.mode, c.description) for c in schema.flat()],
        title=f"{resolved.settings.project}.{schema.dataset_id}.{schema.name} ({schema.type})",
    )
