# SPDX-License-Identifier: Apache-2.0
"""Tabelle materializzate: dichiarazioni e loro controllo (spec 08).

Una tabella materializzata copia una vista del repository dei contenuti in una tabella del dataset
personalizzato. È dichiarata da un file ``tables/<nome>.toml``. Questo modulo legge e controlla le
dichiarazioni senza scrivere nulla e senza costi; la copia la fa :mod:`pynteracta_dtm.materialize`.

I log riportano nomi delle tabelle, conteggi ed esiti: mai il testo SQL, le descrizioni, i nomi
delle colonne o i motivi di BigQuery.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Literal

from pynteracta_dtm import _progress, _tables, _views, auth
from pynteracta_dtm._tables import TableDeclaration
from pynteracta_dtm._views import ColumnChanges
from pynteracta_dtm.exceptions import UnknownTableError

if TYPE_CHECKING:
    from pynteracta_dtm.config import ResolvedProfile

__all__ = ["ColumnChanges", "TableCheck", "TableDeclaration", "check_tables", "to_json"]

type CheckOutcome = Literal["valid", "invalid"]
"""L'esito del controllo di una dichiarazione."""


@dataclass(frozen=True, slots=True)
class TableCheck:
    """L'esito del controllo di una tabella dichiarata.

    Attributes:
        name: il nome della tabella.
        outcome: ``valid`` o ``invalid``.
        reason: perché non è valida; quello della prova a secco è il motivo di BigQuery.
        estimated_bytes: i byte che la copia leggerebbe; ``None`` se non si conoscono.
        limit: il tetto ai byte della tabella, il minore tra profilo e dichiarazione.
        over_limit: se la stima supera il tetto. Non rende la dichiarazione non valida.
        columns: le colonne che cambiano rispetto alla tabella esistente; ``None`` se non
            cambiano o non si conoscono.
        warnings: stima oltre il tetto, tetto della dichiarazione ignorato, colonne che cambiano.
    """

    name: str
    outcome: CheckOutcome
    reason: str | None = None
    estimated_bytes: int | None = None
    limit: int | None = None
    over_limit: bool = False
    columns: ColumnChanges | None = None
    warnings: tuple[str, ...] = ()


def selected(target: _tables.TableTarget, names: Sequence[str]) -> dict[str, Any]:
    """I file delle dichiarazioni scelte; un nome senza dichiarazione è un errore d'uso."""
    paths = _tables.declaration_paths(target)
    wanted = _views.unique_names(names)
    if missing := [name for name in wanted if name not in paths]:
        raise UnknownTableError(missing)
    return {name: paths[name] for name in wanted} if wanted else paths


def existing_changes(
    client: Any,
    target: _tables.TableTarget,
    declaration: TableDeclaration,
    objects: _views.Objects,
    schema: tuple[Any, ...],
) -> ColumnChanges | None:
    """Le colonne che cambiano rispetto alla tabella con lo stesso nome, se ce n'è una."""
    found = objects.get(declaration.name)
    if found is None or found.kind != "TABLE" or not schema:
        return None
    table = _tables.read_table(client, target, found.raw_name)
    changes = _views.column_changes(
        table.schema or (), _tables.copy_schema(declaration, tuple(schema))
    )
    return None if changes is None else ColumnChanges(*changes)


def _check(
    client: Any,
    target: _tables.TableTarget,
    declaration: TableDeclaration,
    objects: _views.Objects,
) -> TableCheck:
    tried = _tables.try_copy(client, target, declaration, objects)
    if tried.reason is not None:
        return TableCheck(
            declaration.name, "invalid", tried.reason, limit=tried.limit, warnings=tried.warnings
        )
    columns = existing_changes(client, target, declaration, objects, tried.dry_run.schema)
    warnings = list(tried.warnings)
    if columns is not None:
        warnings.append(
            "the columns change from the existing table: "
            + _views.column_text((columns.removed, columns.added, columns.retyped))
        )
    return TableCheck(
        declaration.name,
        "valid",
        estimated_bytes=tried.dry_run.estimated_bytes,
        limit=tried.limit,
        over_limit=tried.dry_run.over_limit,
        columns=columns,
        warnings=tuple(warnings),
    )


def check_tables(resolved: ResolvedProfile, names: Sequence[str] = ()) -> list[TableCheck]:
    """Controlla le dichiarazioni di ``tables/``, senza scrivere e senza costi.

    Ogni dichiarazione passa dal controllo locale (chiavi, vista d'origine con il suo file, nome
    diverso da quello di una vista) e poi dalla prova a secco della lettura della vista d'origine
    pubblicata, con il tetto ai byte della tabella. Non guarda se la tabella o la vista d'origine
    sono protette: lo fa il piano della materializzazione.

    Args:
        resolved: il profilo risolto; servono ``project``, ``custom_dataset`` e ``content_dir``.
        names: le tabelle da controllare; nessun nome le controlla tutte.

    Returns:
        Un esito per tabella, in ordine di nome. Una dichiarazione non valida è un esito, non un
        errore.

    Raises:
        ConfigurationError: campo mancante o cartella del repository assente.
        UnknownTableError: un nome non ha una dichiarazione, prima di ogni richiesta di rete.
        AuthenticationError: sessione Google assente o rifiutata.
        BigQueryError: errore di BigQuery o della rete diverso dal rifiuto della prova a secco.
    """
    target = _tables.table_target(resolved)
    declarations, unreadable = _tables.load_declarations(selected(target, names))
    results = {name: TableCheck(name, "invalid", reason) for name, reason in unreadable.items()}
    to_try: list[TableDeclaration] = []
    for name, declaration in declarations.items():
        if reason := _tables.local_problem(target, declaration):
            results[name] = TableCheck(name, "invalid", reason)
        else:
            to_try.append(declaration)
    if to_try:
        client = auth.bigquery_client(resolved)
        try:
            objects = _views.list_objects(client, target.views)
            for position, declaration in enumerate(to_try, 1):
                _progress.report("Checking tables", declaration.name, position, len(to_try))
                results[declaration.name] = _check(client, target, declaration, objects)
        finally:
            client.close()
    checked = [results[name] for name in sorted(results)]
    _tables.log_outcomes("tables.checked", target, checked)
    return checked


def to_json(results: Sequence[TableCheck]) -> dict[str, Any]:
    """Gli esiti del controllo come dizionario adatto a ``json.dumps``.

    Ogni tabella ha nome, esito, motivo e avvisi.
    """
    return {
        "tables": [
            {
                "name": result.name,
                "outcome": result.outcome,
                "reason": result.reason,
                "warnings": list(result.warnings),
            }
            for result in results
        ]
    }
