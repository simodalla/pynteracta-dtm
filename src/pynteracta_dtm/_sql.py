# SPDX-License-Identifier: Apache-2.0
"""Controllo locale del SQL: una sola istruzione di lettura, senza rete (spec 05).

Il testo si analizza con ``sqlglot`` nel dialetto di BigQuery. Si accetta solo un elenco chiuso
di tipi di lettura; tutto il resto, compreso ciò che ``sqlglot`` non sa leggere, è rifiutato. È il
primo dei due controlli: il secondo è la prova a secco di BigQuery.

``sqlglot`` scrive sul suo logger avvisi che citano il testo SQL, che può contenere dati
personali nei letterali (RNF-007): durante l'analisi un filtro li scarta tutti.
"""

from __future__ import annotations

import logging
from collections.abc import Generator
from contextlib import contextmanager

import sqlglot
from sqlglot import exp
from sqlglot.errors import SqlglotError

from pynteracta_dtm.exceptions import QueryRejectedError

_READS = (exp.Select, exp.SetOperation)
_NAMES = {"truncatetable": "TRUNCATE"}
_SQLGLOT_LOGGER = "sqlglot"


def _drop_all(_: logging.LogRecord) -> bool:
    return False


@contextmanager
def _silenced() -> Generator[None]:
    """Scarta ogni record del logger di ``sqlglot`` finché dura il blocco."""
    logger = logging.getLogger(_SQLGLOT_LOGGER)
    logger.addFilter(_drop_all)
    try:
        yield
    finally:
        logger.removeFilter(_drop_all)


def _statement_name(statement: exp.Expr) -> str:
    if isinstance(statement, exp.Command):
        return str(statement.this).split()[0].upper()
    return _NAMES.get(statement.key, statement.key.upper())


def check_read_only(sql: str) -> None:
    """Controlla che ``sql`` sia una sola istruzione di lettura.

    Sono letture ``SELECT`` (anche con ``WITH``, ``AS STRUCT`` e la sintassi a pipe), le
    operazioni di insieme e una lettura tra parentesi.

    Raises:
        QueryRejectedError: testo vuoto, più istruzioni, un'istruzione che non è una lettura, o
            un testo che non si analizza. Il motivo non contiene il testo SQL.
    """
    try:
        with _silenced():
            parsed = sqlglot.parse(sql, read="bigquery")
    except SqlglotError:
        raise QueryRejectedError("the SQL cannot be parsed as a BigQuery read") from None
    statements = [statement for statement in parsed if statement is not None]
    if not statements:
        raise QueryRejectedError("the SQL contains no statement")
    if len(statements) > 1:
        raise QueryRejectedError("the SQL contains more than one statement")
    statement = statements[0]
    while isinstance(statement, exp.Subquery):
        statement = statement.this
    if not isinstance(statement, _READS):
        raise QueryRejectedError(f"only reads are allowed, not {_statement_name(statement)}")


def quote_identifier(name: str) -> str:
    """``name`` tra backtick, con backtick e barre rovesciate protetti."""
    escaped = name.replace("\\", "\\\\").replace("`", "\\`")
    return f"`{escaped}`"
