# SPDX-License-Identifier: Apache-2.0
"""Eccezioni del pacchetto.

Tutte derivano da :class:`DtmError`, così chi usa la libreria può catturare con una sola
clausola ogni errore che viene da ``pynteracta-dtm``.
"""

__all__ = [
    "AuthenticationError",
    "BigQueryError",
    "ConfigurationError",
    "DtmError",
    "ViewNameError",
]


class DtmError(Exception):
    """Base di tutte le eccezioni di ``pynteracta-dtm``."""


class ConfigurationError(DtmError):
    """Configurazione illeggibile, non valida o incompleta.

    Il messaggio dice cosa correggere: il file e, quando si conoscono, il profilo, la chiave, la
    variabile d'ambiente o l'opzione della CLI da cui viene il valore sbagliato. La CLI la
    traduce nel codice di uscita 3.
    """


class AuthenticationError(DtmError):
    """Login non riuscito, oppure sessione Google assente, scaduta o revocata.

    Comprende il consenso negato, lo ``state`` diverso, il tempo scaduto, gli scope concessi
    insufficienti e il client rifiutato da Google. Il rimedio è un nuovo login; non c'è ripiego
    su altre credenziali. La CLI la traduce nel codice di uscita 4.
    """


class BigQueryError(DtmError):
    """BigQuery ha rifiutato la richiesta, oppure la rete verso Google o BigQuery non risponde.

    Il messaggio nomina progetto e dataset quando si conoscono, mai token o dati personali. La
    CLI la traduce nel codice di uscita 5.
    """


class ViewNameError(DtmError, ValueError):
    """Il nome dato non è quello di una vista per community (``DATAMART_COMM<id>_POST_M``).

    È un errore d'uso, riconosciuto senza richieste a BigQuery: la CLI lo traduce nel codice di
    uscita 2.
    """
