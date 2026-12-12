# SPDX-License-Identifier: Apache-2.0
"""Configurazione dei log della CLI (spec 03).

La libreria non configura i log all'importazione: lo fa la CLI, chiamando
:func:`configure_logging` dal callback radice. I log vanno sullo standard error, così lo
standard output resta per i dati (per esempio il documento JSON di ``--output json``).

Vale per gli eventi di ``structlog`` (quelli di ``pynteracta-dtm`` e di ``pynteracta``) e per
quelli del modulo ``logging`` della libreria standard (le librerie di Google).
"""

from __future__ import annotations

import logging
import sys
from typing import TextIO

import structlog

__all__ = ["LOG_LEVELS", "configure_logging"]

LOG_LEVELS: tuple[str, ...] = ("debug", "info", "warning", "error", "critical")
"""I livelli ammessi, dal più al meno dettagliato."""


class _StderrHandler(logging.Handler):
    """Un gestore che scrive sullo standard error del momento, non su quello della creazione."""

    def emit(self, record: logging.LogRecord) -> None:
        try:
            stream: TextIO = sys.stderr
            stream.write(self.format(record) + "\n")
            stream.flush()
        except Exception:
            self.handleError(record)


class _StderrLoggerFactory:
    """Crea un ``PrintLogger`` sullo standard error del momento a ogni richiesta."""

    def __call__(self, *args: object) -> structlog.PrintLogger:
        return structlog.PrintLogger(file=sys.stderr)


_handler: _StderrHandler | None = None


_GOOGLE_LOGGER = "google"


def configure_logging(level: str = "warning") -> None:
    """Manda i log sullo standard error, dal livello ``level`` in su.

    Si può chiamare più volte: ogni chiamata sostituisce la configurazione precedente.

    Args:
        level: uno di :data:`LOG_LEVELS`.

    Raises:
        ValueError: ``level`` non è tra :data:`LOG_LEVELS`.
    """
    if level not in LOG_LEVELS:
        raise ValueError(f"invalid log level {level!r}: use one of {', '.join(LOG_LEVELS)}")
    numeric = logging.getLevelNamesMapping()[level.upper()]

    global _handler  # noqa: PLW0603  (un solo gestore, sostituito a ogni chiamata)
    root = logging.getLogger()
    if _handler is not None:
        root.removeHandler(_handler)
    _handler = _StderrHandler()
    _handler.setLevel(numeric)
    _handler.setFormatter(logging.Formatter("%(levelname)s %(name)s: %(message)s"))
    root.addHandler(_handler)
    root.setLevel(numeric)
    # Al primo uso, google-api-core toglie la propagazione al logger "google" se lo trova
    # senza configurazione, e i suoi avvisi non arriverebbero più qui: lo si configura prima.
    google = logging.getLogger(_GOOGLE_LOGGER)
    google.setLevel(numeric)
    google.propagate = True

    structlog.configure(
        processors=[
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            structlog.processors.KeyValueRenderer(key_order=["timestamp", "level", "event"]),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(numeric),
        logger_factory=_StderrLoggerFactory(),
        cache_logger_on_first_use=False,
    )
