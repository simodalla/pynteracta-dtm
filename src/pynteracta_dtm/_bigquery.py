# SPDX-License-Identifier: Apache-2.0
"""Parti comuni delle chiamate a BigQuery: ritentativi delle letture ed esito degli errori.

Le letture dei metadati si possono ritentare (RNF-005): :data:`READ_RETRY` è il solo criterio di
ritentativo usato. Gli errori di BigQuery e della rete diventano :class:`BigQueryError` con un
testo fisso che nomina il luogo, mai il testo della risposta (RNF-001, RNF-007).

Le scritture non si ritentano mai: :func:`write_failure` dice se una scrittura andata in errore non
è avvenuta di certo o se non si sa.
"""

from __future__ import annotations

from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import dataclass
from http import HTTPStatus
from typing import Literal

from google.api_core import exceptions as api_exceptions
from google.cloud import bigquery

from pynteracta_dtm.exceptions import (
    AuthenticationError,
    BigQueryError,
    ConfigurationError,
    CostLimitError,
    DtmError,
)

READ_TIMEOUT = 30.0
"""Secondi di attesa di ogni richiesta di lettura, e tetto dei suoi ritentativi."""

READ_RETRY = bigquery.DEFAULT_RETRY.with_timeout(READ_TIMEOUT)
"""Ritentativi delle sole letture."""

WRITE_TIMEOUT = 60.0
"""Secondi di attesa di una scrittura, che si invia una volta sola."""

MATERIALIZE_TIMEOUT = 30 * 60.0
"""Secondi di attesa della fine di un job di copia; oltre, l'esito è incerto."""


BYTES_BILLED_LIMIT = "bytesBilledLimitExceeded"
"""Il motivo con cui BigQuery ferma un job che supera ``maximum_bytes_billed``."""


def _reasons(exc: api_exceptions.GoogleAPICallError) -> list[dict[str, object]]:
    return [error for error in (exc.errors or []) if isinstance(error, dict)]


def over_bytes_limit(exc: api_exceptions.GoogleAPICallError) -> bool:
    """Se BigQuery ha rifiutato la richiesta perché supera il tetto ai byte."""
    return any(r.get("reason") == BYTES_BILLED_LIMIT for r in _reasons(exc))


def refusal_reason(exc: api_exceptions.GoogleAPICallError) -> str:
    """Il primo motivo dato da BigQuery per una richiesta rifiutata, o il testo dell'eccezione.

    Può citare un letterale del SQL: va solo a chi ha lanciato il comando, mai nei log.
    """
    reasons = _reasons(exc)
    detail = str(reasons[0].get("message") or "") if reasons else ""
    return detail or str(exc.message)


@contextmanager
def bigquery_errors(
    where: str,
    *,
    not_found: str | None = None,
    limit: int | None = None,
    report_reason: bool = False,
) -> Generator[None]:
    """Traduce gli errori di BigQuery e della rete in :class:`BigQueryError`.

    Lascia passare :class:`AuthenticationError` (sessione rifiutata al rinnovo),
    :class:`ConfigurationError` e :class:`CostLimitError`.

    Args:
        where: il luogo, per esempio ``dataset 'd' of project 'p'``.
        not_found: il messaggio per ``NotFound``, se diverso da quello predefinito.
        limit: il tetto ai byte del job; con il motivo ``bytesBilledLimitExceeded`` l'errore
            diventa :class:`CostLimitError` con questo tetto.
        report_reason: per una richiesta rifiutata (``BadRequest``), aggiunge al messaggio il
            primo motivo dato da BigQuery. Solo per la prova a secco del SQL dell'utente: il
            motivo può citarne un letterale, e va all'utente, mai nei log.
    """
    try:
        yield
    except (AuthenticationError, ConfigurationError, CostLimitError):
        raise
    except Exception as exc:
        raise _translate(
            exc, where, not_found=not_found, limit=limit, report_reason=report_reason
        ) from None


def _translate(
    exc: Exception,
    where: str,
    *,
    not_found: str | None,
    limit: int | None,
    report_reason: bool,
) -> DtmError:
    """L'eccezione del pacchetto per ``exc``: testi fissi, salvo il motivo chiesto."""
    if (
        limit is not None
        and isinstance(exc, api_exceptions.GoogleAPICallError)
        and over_bytes_limit(exc)
    ):
        return CostLimitError(None, limit)
    if isinstance(exc, api_exceptions.Forbidden):
        return BigQueryError(
            f"BigQuery denied access to the {where}: check that the account can read the datamart"
        )
    if isinstance(exc, api_exceptions.NotFound):
        return BigQueryError(not_found or f"BigQuery did not find the {where}")
    if report_reason and isinstance(exc, api_exceptions.BadRequest):
        return BigQueryError(f"BigQuery refused the {where}: {refusal_reason(exc)}")
    return BigQueryError(f"BigQuery did not respond for the {where} ({type(exc).__name__})")


type WrittenKind = Literal["view", "table"]
"""Che cosa scrive la richiesta: una vista o una tabella."""

type WriteFailureKind = Literal["refused", "failed", "session", "uncertain"]
"""Come è andata una scrittura in errore.

``refused``: l'oggetto è cambiato dopo il piano; ``failed``: BigQuery ha detto di no, o la richiesta
non è partita; ``session``: la sessione non vale più; ``uncertain``: non si sa se è avvenuta.
"""


@dataclass(frozen=True, slots=True)
class WriteFailure:
    """L'esito di una scrittura in errore; il motivo va all'utente, mai nei log."""

    kind: WriteFailureKind
    reason: str


_ACCESS_DENIED = "accessDenied"


_SUBJECTS: dict[WrittenKind, str] = {"view": "the published view", "table": "the table"}

_PERMISSIONS: dict[WrittenKind, str] = {
    "view": "the permission to create and update views in the custom dataset",
    "table": (
        "the permissions to create and update tables and run query jobs in the custom dataset"
    ),
}


def _changed_after_plan(
    exc: api_exceptions.GoogleAPICallError, *, creating: bool, kind: WrittenKind
) -> str | None:
    """Che cosa è successo all'oggetto dopo il piano, se BigQuery ha rifiutato per questo."""
    if isinstance(exc, (api_exceptions.Conflict, api_exceptions.PreconditionFailed)):
        if creating:
            return "an object with this name appeared after the plan"
        return f"{_SUBJECTS[kind]} changed after the plan"
    if isinstance(exc, api_exceptions.NotFound) and not creating:
        return f"{_SUBJECTS[kind]} was deleted after the plan"
    return None


def _write_denied(exc: api_exceptions.GoogleAPICallError) -> bool:
    """Se mancano i permessi; BigQuery risponde 403 anche per i limiti di frequenza."""
    reasons = {r.get("reason") for r in _reasons(exc)}
    return isinstance(exc, api_exceptions.Forbidden) and (not reasons or _ACCESS_DENIED in reasons)


def _answered_no(exc: api_exceptions.GoogleAPICallError) -> bool:
    code = exc.code or 0
    refused = HTTPStatus.BAD_REQUEST <= code < HTTPStatus.INTERNAL_SERVER_ERROR
    return refused and code != HTTPStatus.REQUEST_TIMEOUT


def write_failure(
    exc: BaseException, where: str, *, creating: bool, kind: WrittenKind = "view"
) -> WriteFailure:
    """Che cosa si sa di una scrittura finita con ``exc``.

    Solo una risposta di BigQuery che dice di no vale come scrittura non avvenuta: ogni altro
    errore, anche sconosciuto, dà un esito incerto.

    Args:
        exc: l'errore della richiesta.
        where: l'oggetto, per esempio ``view 'v' in dataset 'd' of project 'p'``.
        creating: se la scrittura crea l'oggetto invece di aggiornarlo.
        kind: se l'oggetto è una vista o una tabella; cambia solo i testi.
    """
    if isinstance(exc, AuthenticationError):
        return WriteFailure("session", str(exc))
    if isinstance(exc, BigQueryError):
        # Viene dal rinnovo del token, che precede l'invio.
        return WriteFailure("failed", str(exc))
    if isinstance(exc, api_exceptions.GoogleAPICallError):
        if changed := _changed_after_plan(exc, creating=creating, kind=kind):
            return WriteFailure("refused", changed)
        if _answered_no(exc):
            denied = (
                f"BigQuery denied the write of the {where}: the account needs {_PERMISSIONS[kind]}"
            )
            return WriteFailure("failed", denied if _write_denied(exc) else refusal_reason(exc))
    return WriteFailure(
        "uncertain", f"BigQuery gave no clear answer for the {where} ({type(exc).__name__})"
    )
