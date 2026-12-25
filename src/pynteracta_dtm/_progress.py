# SPDX-License-Identifier: Apache-2.0
"""Canale dell'avanzamento: le funzioni segnalano la fase, chi vuole mostrarla si mette in ascolto.

Senza ascoltatore :func:`report` non fa nulla: la libreria non scrive mai l'avanzamento da sé. I
parametri sono solo testi fissi, nomi di viste, tabelle, esportazioni e dataset, e numeri: mai
valori delle righe, testo SQL, valori dei filtri, email o segreti (spec 12).
"""

from __future__ import annotations

from collections.abc import Callable, Generator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Step:
    """La fase in corso.

    Attributes:
        phase: che cosa si sta facendo, un testo fisso in inglese.
        item: il nome dell'oggetto su cui si lavora, se è uno.
        position: quale oggetto è, da 1, se sono più di uno.
        total: quanti oggetti sono in tutto.
    """

    phase: str
    item: str | None = None
    position: int | None = None
    total: int | None = None


type Listener = Callable[[Step], None]

_listener: ContextVar[Listener | None] = ContextVar("pynteracta_dtm_progress", default=None)


def report(
    phase: str, item: str | None = None, position: int | None = None, total: int | None = None
) -> None:
    """Segnala l'inizio di una fase a chi è in ascolto, se c'è.

    Un errore dell'ascoltatore non esce mai: durante una scrittura la farebbe sembrare incerta.
    """
    listener = _listener.get()
    if listener is None:
        return
    try:
        listener(Step(phase, item, position, total))
    except Exception:
        return


@contextmanager
def listening(listener: Listener) -> Generator[None]:
    """Manda i passi a ``listener`` finché il contesto è aperto; poi torna quello di prima."""
    token = _listener.set(listener)
    try:
        yield
    finally:
        _listener.reset(token)
