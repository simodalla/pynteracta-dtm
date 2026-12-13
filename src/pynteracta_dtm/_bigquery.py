# SPDX-License-Identifier: Apache-2.0
"""Parti comuni delle chiamate a BigQuery: ritentativi delle letture e traduzione degli errori.

Le letture dei metadati si possono ritentare (RNF-005): :data:`READ_RETRY` è il solo criterio di
ritentativo usato. Gli errori di BigQuery e della rete diventano :class:`BigQueryError` con un
testo fisso che nomina il luogo, mai il testo della risposta (RNF-001, RNF-007).
"""

from __future__ import annotations

from collections.abc import Generator
from contextlib import contextmanager

from google.api_core import exceptions as api_exceptions
from google.cloud import bigquery

from pynteracta_dtm.exceptions import AuthenticationError, BigQueryError, ConfigurationError

READ_TIMEOUT = 30.0
"""Secondi di attesa di ogni richiesta di lettura, e tetto dei suoi ritentativi."""

READ_RETRY = bigquery.DEFAULT_RETRY.with_timeout(READ_TIMEOUT)
"""Ritentativi delle sole letture."""


@contextmanager
def bigquery_errors(where: str, *, not_found: str | None = None) -> Generator[None]:
    """Traduce gli errori di BigQuery e della rete in :class:`BigQueryError`.

    Lascia passare :class:`AuthenticationError` (sessione rifiutata al rinnovo) e
    :class:`ConfigurationError`.

    Args:
        where: il luogo, per esempio ``dataset 'd' of project 'p'``.
        not_found: il messaggio per ``NotFound``, se diverso da quello predefinito.
    """
    try:
        yield
    except (AuthenticationError, ConfigurationError):
        raise
    except api_exceptions.Forbidden:
        raise BigQueryError(
            f"BigQuery denied access to the {where}: check that the account can read the datamart"
        ) from None
    except api_exceptions.NotFound:
        raise BigQueryError(not_found or f"BigQuery did not find the {where}") from None
    except Exception as exc:
        raise BigQueryError(
            f"BigQuery did not respond for the {where} ({type(exc).__name__})"
        ) from None
