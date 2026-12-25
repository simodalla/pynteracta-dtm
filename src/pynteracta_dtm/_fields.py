# SPDX-License-Identifier: Apache-2.0
"""Scelta dei campi da leggere e mostrare: nomi, ordine e rifiuti (spec 12).

La stessa regola vale per i campi dei task e per le colonne dell'anteprima: i nomi si confrontano
senza distinguere maiuscole e minuscole, come in ``hidden_columns``, e la scelta non allarga mai ciò
che si può vedere.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence

from pynteracta_dtm.exceptions import FieldSelectionError

HIDDEN = "it is hidden by hidden_columns"
NEEDS_NAMES = "it needs --names"
_UNKNOWN = "it does not exist"


def requested(fields: Iterable[str]) -> tuple[str, ...]:
    """I nomi chiesti senza spazi attorno, vuoti e ripetizioni, nell'ordine dato.

    Raises:
        FieldSelectionError: non resta nessun nome.
    """
    names: dict[str, str] = {}
    for field in fields:
        if name := field.strip():
            names.setdefault(name.casefold(), name)
    if not names:
        raise FieldSelectionError(
            "no field given: use --fields with one or more comma-separated names"
        )
    return tuple(names.values())


def refusal(problems: Mapping[str, str], available: Sequence[str] = ()) -> FieldSelectionError:
    """L'errore che nomina ogni campo rifiutato con il suo motivo.

    ``available`` sono i campi ammessi, da elencare se uno di quelli chiesti non esiste.
    """
    message = "cannot show " + "; ".join(f"field '{n}': {why}" for n, why in problems.items())
    if available and _UNKNOWN in problems.values():
        message += f"; available fields: {', '.join(available)}"
    return FieldSelectionError(message)


def choose(
    wanted: Sequence[str], available: Sequence[str], refused: Mapping[str, str]
) -> tuple[str, ...]:
    """I nomi propri dei campi ``wanted``, nell'ordine in cui sono chiesti.

    Args:
        wanted: i nomi chiesti, già passati da :func:`requested`.
        available: i nomi propri dei campi ammessi.
        refused: per i campi che esistono e non si possono mostrare, il motivo.

    Raises:
        FieldSelectionError: almeno un campo non esiste o è tra i rifiutati; li nomina tutti.
    """
    own = {name.casefold(): name for name in (*refused, *available)}
    problems = {
        own.get(name.casefold(), name): refused.get(own.get(name.casefold(), ""), _UNKNOWN)
        for name in wanted
        if own.get(name.casefold()) not in available
    }
    if problems:
        raise refusal(problems, available)
    return tuple(own[name.casefold()] for name in wanted)
