# SPDX-License-Identifier: Apache-2.0
"""Eccezioni del pacchetto.

Tutte derivano da :class:`DtmError`, così chi usa la libreria può catturare con una sola
clausola ogni errore che viene da ``pynteracta-dtm``.
"""

__all__ = ["ConfigurationError", "DtmError"]


class DtmError(Exception):
    """Base di tutte le eccezioni di ``pynteracta-dtm``."""


class ConfigurationError(DtmError):
    """Configurazione illeggibile, non valida o incompleta.

    Il messaggio dice cosa correggere: il file e, quando si conoscono, il profilo, la chiave, la
    variabile d'ambiente o l'opzione della CLI da cui viene il valore sbagliato. La CLI la
    traduce nel codice di uscita 3.
    """
