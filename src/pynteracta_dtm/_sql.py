# SPDX-License-Identifier: Apache-2.0
"""Controllo locale del SQL: una sola istruzione di lettura, senza rete (spec 05).

Da qui vengono anche i riferimenti a tabelle e viste di un SQL e il taglio del punto e virgola
finale, usati dalle viste come file (spec 06).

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
from dataclasses import dataclass

import sqlglot
from sqlglot import exp
from sqlglot.dialects.dialect import Dialect
from sqlglot.errors import SqlglotError
from sqlglot.tokens import TokenType

from pynteracta_dtm.exceptions import QueryRejectedError

_READS = (exp.Select, exp.SetOperation)
_NAMES = {"truncatetable": "TRUNCATE"}
_SQLGLOT_LOGGER = "sqlglot"
_DIALECT = "bigquery"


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


def _parse(sql: str) -> list[exp.Expr]:
    """Le istruzioni di ``sql``, senza quelle vuote; ``QueryRejectedError`` se non si analizza.

    Un commento dopo il punto e virgola finale per ``sqlglot`` è un'istruzione: qui non conta.
    """
    try:
        with _silenced():
            parsed = sqlglot.parse(sql, read=_DIALECT)
    except SqlglotError:
        raise QueryRejectedError("the SQL cannot be parsed as a BigQuery read") from None
    return [s for s in parsed if s is not None and not isinstance(s, exp.Semicolon)]


def check_read_only(sql: str) -> None:
    """Controlla che ``sql`` sia una sola istruzione di lettura.

    Sono letture ``SELECT`` (anche con ``WITH``, ``AS STRUCT`` e la sintassi a pipe), le
    operazioni di insieme e una lettura tra parentesi.

    Raises:
        QueryRejectedError: testo vuoto, più istruzioni, un'istruzione che non è una lettura, o
            un testo che non si analizza. Il motivo non contiene il testo SQL.
    """
    statements = _parse(sql)
    if not statements:
        raise QueryRejectedError("the SQL contains no statement")
    if len(statements) > 1:
        raise QueryRejectedError("the SQL contains more than one statement")
    statement = statements[0]
    while isinstance(statement, exp.Subquery):
        statement = statement.this
    if not isinstance(statement, _READS):
        raise QueryRejectedError(f"only reads are allowed, not {_statement_name(statement)}")


@dataclass(frozen=True, slots=True)
class TableRef:
    """Un riferimento a una tabella o vista, qualificato almeno con il dataset.

    Attributes:
        project: il progetto, se il riferimento lo ha.
        dataset: il dataset.
        name: il nome dell'oggetto; può avere un carattere jolly o essere una vista di
            ``INFORMATION_SCHEMA``.
    """

    project: str | None
    dataset: str
    name: str


def table_references(sql: str) -> frozenset[TableRef]:
    """Le tabelle e le viste citate da ``sql`` con il loro dataset.

    I nomi senza dataset, come quelli di una ``WITH``, non ci sono.

    Raises:
        QueryRejectedError: il testo non si analizza; il motivo non lo contiene.
    """
    return frozenset(
        TableRef(table.catalog or None, table.db, table.name)
        for statement in _parse(sql)
        for table in statement.find_all(exp.Table)
        if table.db
    )


def strip_final_semicolon(sql: str) -> str:
    """``sql`` senza il punto e virgola che lo chiude e gli spazi in coda.

    I commenti dopo il punto e virgola restano. Un punto e virgola in un letterale o in un
    commento non conta. Un testo che non si divide in simboli resta com'è: lo rifiuterà il
    controllo locale.
    """
    text = sql.rstrip()
    if ";" not in text:
        return sql
    try:
        with _silenced():
            tokens = Dialect.get_or_raise(_DIALECT).tokenize(text)
    except SqlglotError:
        return sql
    last = tokens[-1] if tokens else None
    if last is None or last.token_type != TokenType.SEMICOLON:
        return sql
    return text[: last.end] + text[last.end + 1 :]


def quote_identifier(name: str) -> str:
    """``name`` tra backtick, con backtick e barre rovesciate protetti."""
    escaped = name.replace("\\", "\\\\").replace("`", "\\`")
    return f"`{escaped}`"
