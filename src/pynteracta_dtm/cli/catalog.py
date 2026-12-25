# SPDX-License-Identifier: Apache-2.0
"""Comandi ``catalog``: oggetti dei dataset, schemi e mappa dei campi (spec 04)."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Annotated

import typer

from pynteracta_dtm import catalog
from pynteracta_dtm.cli._common import (
    OutputFormat,
    OutputOption,
    auth_errors,
    output_state,
    print_json,
    print_table,
)
from pynteracta_dtm.cli._progress import progress
from pynteracta_dtm.exceptions import ViewNameError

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
    output: OutputOption = None,
) -> None:
    """List the tables and views of the profile datasets."""
    state = output_state(ctx, output)
    with auth_errors(state), progress():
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
    output: OutputOption = None,
) -> None:
    """Show the columns of a table or view, nested columns included."""
    state = output_state(ctx, output)
    with auth_errors(state):
        resolved = state.resolve()
        with progress():
            schema = catalog.table_schema(resolved, name, dataset=dataset.value)
    if state.output is OutputFormat.JSON:
        print_json(catalog.to_json(schema))
        return
    print_table(
        ["Column", "Type", "Mode", "Description"],
        [(c.path, c.type, c.mode, c.description) for c in schema.flat()],
        title=f"{resolved.settings.project}.{schema.dataset_id}.{schema.name} ({schema.type})",
    )


def _view(value: str) -> str:
    """Controlla il nome della vista prima di ogni richiesta: un nome sbagliato dà il codice 2."""
    try:
        catalog.community_id(value)
    except ViewNameError:
        raise typer.BadParameter(
            "expected a community view named DATAMART_COMM<id>_POST_M"
        ) from None
    return value


@app.command("fields")
def fields_command(
    ctx: typer.Context,
    view: Annotated[
        str,
        typer.Argument(help="Community view name, DATAMART_COMM<id>_POST_M.", callback=_view),
    ],
    dataset: Annotated[
        DatasetChoice, typer.Option("--dataset", help=_DATASET_HELP)
    ] = DatasetChoice.READ,
    labels: Annotated[
        bool,
        typer.Option(
            "--labels",
            help="Add the Interacta label and type of each field, read with the pynteracta "
            "profile named by pynteracta_profile.",
        ),
    ] = False,
    output: OutputOption = None,
) -> None:
    """Map the Interacta fields of a community view to its columns."""
    state = output_state(ctx, output)
    with auth_errors(state), progress():
        mapping = catalog.field_map(state.resolve(), view, dataset=dataset.value, labels=labels)
    if mapping.labels == "unavailable":
        typer.echo(f"Warning: labels not available: {mapping.labels_problem}", err=True)
    if state.output is OutputFormat.JSON:
        print_json(catalog.to_json(mapping))
        return
    loaded = mapping.labels == "loaded"
    links = any(f.columns.link_label or f.columns.link_url for f in mapping.fields)
    columns = ["Origin", "Field id", "Column label", "Type", "Multiple", "Value", "Plain"]
    columns += ["Formatted", *(["Link label", "Link URL"] if links else [])]
    columns += ["Label", "Interacta type"] if loaded else []
    rows = []
    for f in mapping.fields:
        row: list[object] = [
            f.origin,
            f.field_id,
            f.column_label,
            f.type,
            "yes" if f.multiple else None,
            f.columns.value,
            f.columns.plain,
            f.columns.formatted,
        ]
        if links:
            row += [f.columns.link_label, f.columns.link_url]
        if loaded:
            row += [f.label if f.found else "(not found)", f.interacta_type]
        rows.append(row)
    print_table(columns, rows, title=f"Fields of {mapping.view} (community {mapping.community_id})")
    print_table(
        ["Column", "Type", "Mode"],
        [(c.name, c.type, c.mode) for c in mapping.fixed_columns],
        title="Fixed columns",
    )
