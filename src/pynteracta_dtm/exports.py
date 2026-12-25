# SPDX-License-Identifier: Apache-2.0
"""Esportazioni dichiarate: le dichiarazioni di ``exports/`` e il loro controllo.

Un'esportazione scrive su file le righe di una vista o di una tabella del repository dei contenuti,
così come è pubblicata nel dataset personalizzato. È dichiarata da un file ``exports/<nome>.toml``.
Questo modulo legge e controlla le dichiarazioni senza scrivere nulla e senza costi; i file li
scrive :mod:`pynteracta_dtm.export_run`.

I log riportano nomi delle esportazioni, conteggi ed esiti: mai il testo SQL, i nomi delle colonne
o i motivi di BigQuery.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING, Any, Literal

from pynteracta_dtm import _exports, _progress, _views, auth
from pynteracta_dtm._exports import ExportDeclaration

if TYPE_CHECKING:
    from pynteracta_dtm.config import ResolvedProfile

__all__ = ["ExportCheck", "ExportDeclaration", "check_exports", "to_json"]

type CheckOutcome = Literal["valid", "invalid"]
"""L'esito del controllo di una dichiarazione."""


@dataclass(frozen=True, slots=True)
class ExportCheck:
    """L'esito del controllo di un'esportazione dichiarata.

    Attributes:
        name: il nome dell'esportazione.
        outcome: ``valid`` o ``invalid``.
        reason: perché non è valida; quello della prova a secco è il motivo di BigQuery.
        estimated_bytes: i byte che la lettura elaborerebbe; ``None`` se non si conoscono.
        limit: il tetto ai byte dell'esportazione, il minore tra profilo e dichiarazione.
        over_limit: se la stima supera il tetto. Non rende la dichiarazione non valida.
        warnings: stima oltre il tetto, tetto della dichiarazione ignorato.
    """

    name: str
    outcome: CheckOutcome
    reason: str | None = None
    estimated_bytes: int | None = None
    limit: int | None = None
    over_limit: bool = False
    warnings: tuple[str, ...] = ()


def _check(
    client: Any,
    target: _exports.ExportTarget,
    declaration: ExportDeclaration,
    objects: _views.Objects,
) -> ExportCheck:
    tried, _ = _exports.try_read(client, target, declaration, objects)
    if tried.reason is not None:
        return ExportCheck(
            declaration.name, "invalid", tried.reason, limit=tried.limit, warnings=tried.warnings
        )
    return ExportCheck(
        declaration.name,
        "valid",
        estimated_bytes=tried.dry_run.estimated_bytes,
        limit=tried.limit,
        over_limit=tried.dry_run.over_limit,
        warnings=tried.warnings,
    )


def check_exports(
    resolved: ResolvedProfile, names: Sequence[str] = (), *, now: datetime | None = None
) -> list[ExportCheck]:
    """Controlla le dichiarazioni di ``exports/``, senza scrivere file e senza costi.

    Ogni dichiarazione passa dal controllo locale (chiavi, origine con il suo file nel repository,
    nome del file diverso da quello delle altre) e poi dalla prova a secco della lettura
    dell'origine pubblicata, con il tetto ai byte dell'esportazione. Non guarda se l'origine
    pubblicata corrisponde al repository: lo fa il piano dell'esportazione. Non usa la cartella
    dei file esportati.

    Args:
        resolved: il profilo risolto; servono ``project``, ``custom_dataset`` e ``content_dir``.
        names: le esportazioni da controllare; nessun nome le controlla tutte.
        now: l'istante da cui si calcola il giorno nel nome dei file, che serve a trovare due
            esportazioni con lo stesso file; di norma adesso.

    Returns:
        Un esito per esportazione, in ordine di nome. Una dichiarazione non valida è un esito, non
        un errore.

    Raises:
        ConfigurationError: campo mancante, cartella del repository assente, o libreria
            facoltativa del formato di una dichiarazione non installata; prima di ogni richiesta
            di rete.
        UnknownExportError: un nome non ha una dichiarazione, prima di ogni richiesta di rete.
        AuthenticationError: sessione Google assente o rifiutata.
        BigQueryError: errore di BigQuery o della rete diverso dal rifiuto della prova a secco.
    """
    target = _exports.export_target(resolved)
    local = _exports.local_checks(target, names, now or _exports.now())
    results = {
        found.name: ExportCheck(found.name, "invalid", found.reason)
        for found in local
        if found.reason is not None
    }
    to_try = [found.declaration for found in local if found.reason is None and found.declaration]
    if to_try:
        client = auth.bigquery_client(resolved)
        try:
            objects = _views.list_objects(client, target.views)
            for position, declaration in enumerate(to_try, 1):
                _progress.report("Checking exports", declaration.name, position, len(to_try))
                results[declaration.name] = _check(client, target, declaration, objects)
        finally:
            client.close()
    checked = [results[name] for name in sorted(results)]
    _exports.log_outcomes("exports.checked", target, checked, "outcome")
    return checked


def to_json(results: Sequence[ExportCheck]) -> dict[str, Any]:
    """Gli esiti del controllo come dizionario adatto a ``json.dumps``.

    Ogni esportazione ha nome, esito, motivo e avvisi.
    """
    return {
        "exports": [
            {
                "name": result.name,
                "outcome": result.outcome,
                "reason": result.reason,
                "warnings": list(result.warnings),
            }
            for result in results
        ]
    }
