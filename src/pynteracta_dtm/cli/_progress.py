# SPDX-License-Identifier: Apache-2.0
"""La riga di avanzamento sullo standard error, solo se è un terminale (spec 12)."""

from __future__ import annotations

import sys
import time
from collections.abc import Callable, Generator
from contextlib import contextmanager

from rich.console import Console
from rich.live import Live
from rich.text import Text

from pynteracta_dtm import _progress
from pynteracta_dtm._progress import Step


def _elapsed(seconds: float) -> str:
    """Il tempo trascorso, in secondi o in minuti e secondi: ``7s``, ``1m12s``."""
    minutes, left = divmod(int(seconds), 60)
    return f"{minutes}m{left:02}s" if minutes else f"{left}s"


class _Line:
    """La riga con l'ultima fase segnalata e il tempo dalla prima."""

    def __init__(self, clock: Callable[[], float]) -> None:
        self._clock = clock
        self._started: float | None = None
        self._step: Step | None = None

    def update(self, step: Step) -> None:
        if self._started is None:
            self._started = self._clock()
        self._step = step

    def __rich__(self) -> Text:
        """Il testo alla lettera, senza markup, accorciato se è più largo del terminale."""
        step = self._step
        if step is None or self._started is None:
            return Text()
        parts = [step.phase]
        if step.item is not None:
            parts.append(step.item)
        if step.position is not None and step.total is not None:
            parts.append(f"({step.position} of {step.total})")
        parts.append(_elapsed(self._clock() - self._started))
        return Text(" ".join(parts), no_wrap=True, overflow="ellipsis")


@contextmanager
def progress(*, clock: Callable[[], float] = time.monotonic) -> Generator[Live | None]:
    """Mostra sullo standard error la fase in corso, finché il contesto è aperto.

    La riga si aggiorna da sola e sparisce all'uscita, anche per un errore o un'interruzione. Ciò
    che si scrive nel frattempo sullo standard error compare intero sopra la riga; lo standard
    output non si tocca. Se lo standard error non è un terminale, o è un terminale che non sa
    cancellare, non scrive nulla.
    """
    if not sys.stderr.isatty():
        yield None
        return
    console = Console(file=sys.stderr, force_terminal=True)
    if console.is_dumb_terminal:
        yield None
        return
    line = _Line(clock)
    # Senza redirect_stdout=False i dati del comando finirebbero sullo standard error.
    live = Live(line, console=console, transient=True, redirect_stdout=False)

    def show(step: Step) -> None:
        line.update(step)
        live.refresh()

    with live, _progress.listening(show):
        yield live
