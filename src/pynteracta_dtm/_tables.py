# SPDX-License-Identifier: Apache-2.0
"""Parti comuni delle tabelle materializzate: dichiarazioni, controllo e contrassegno (spec 08).

Le usano :mod:`pynteracta_dtm.tables`, che controlla, e :mod:`pynteracta_dtm.materialize`, che
scrive. Nessuna funzione qui scrive su BigQuery.
"""

from __future__ import annotations

import hashlib
import re
import tomllib
import unicodedata
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import structlog
from google.api_core import exceptions as api_exceptions
from google.cloud.bigquery import SchemaField, TableReference

from pynteracta_dtm import _sql, _views
from pynteracta_dtm._bigquery import READ_RETRY, READ_TIMEOUT, bigquery_errors
from pynteracta_dtm.content import TABLES_DIR, is_view_name, read_view_file
from pynteracta_dtm.exceptions import (
    ConfigurationError,
    DeclarationError,
    QueryRejectedError,
    ViewFileError,
)

if TYPE_CHECKING:
    from pynteracta_dtm.config import ResolvedProfile

"""La cartella delle dichiarazioni nel repository dei contenuti."""

DECLARATION_SUFFIX = ".toml"
"""L'estensione dei file di dichiarazione."""

DEFAULT_DAY_COLUMN = "snapshot_date"
"""La colonna data dello storico, se la dichiarazione non ne nomina un'altra."""

DEFAULT_ZONE = "UTC"
"""Il fuso del giorno dello storico, se la dichiarazione non ne nomina un altro."""

type TableMode = Literal["replace", "history"]
"""Sostituzione completa, oppure storico per data."""

_MODES = ("replace", "history")
_HISTORY_KEYS = ("date_column", "timezone", "retention_days")
_KEYS = ("source", "mode", "description", "max_bytes_billed", *_HISTORY_KEYS)
_COLUMN_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,299}")

_log = structlog.get_logger("pynteracta_dtm.tables")


@dataclass(frozen=True, slots=True)
class TableDeclaration:
    """Una tabella dichiarata nel repository dei contenuti, in ``tables/<nome>.toml``.

    Attributes:
        name: il nome della tabella, cioè quello del file senza ``.toml``.
        source: la vista del repository da copiare.
        mode: ``replace`` (sostituzione completa) o ``history`` (storico per data).
        description: la descrizione della tabella in BigQuery.
        max_bytes_billed: il tetto ai byte di questa tabella; vale solo se più basso del profilo.
        date_column: nello storico, la colonna data come la dichiarazione la nomina.
        timezone: nello storico, il fuso come la dichiarazione lo nomina.
        retention_days: nello storico, per quanti giorni BigQuery tiene ogni giorno.
    """

    name: str
    source: str
    mode: TableMode
    description: str | None = None
    max_bytes_billed: int | None = None
    date_column: str | None = None
    timezone: str | None = None
    retention_days: int | None = None

    @property
    def day_column(self) -> str | None:
        """La colonna data dello storico, con il predefinito; ``None`` in sostituzione."""
        if self.mode != "history":
            return None
        return self.date_column or DEFAULT_DAY_COLUMN

    @property
    def zone(self) -> str | None:
        """Il fuso del giorno dello storico, con il predefinito; ``None`` in sostituzione."""
        if self.mode != "history":
            return None
        return self.timezone or DEFAULT_ZONE


@dataclass(frozen=True, slots=True)
class TableTarget:
    """Dove stanno le tabelle: dataset personalizzato, cartelle e tetto del profilo."""

    views: _views.Target
    directory: Path

    @property
    def project(self) -> str:
        return self.views.project

    @property
    def dataset(self) -> str:
        return self.views.dataset

    @property
    def limit(self) -> int:
        return self.views.limit

    @property
    def place(self) -> str:
        return self.views.place


def table_target(resolved: ResolvedProfile) -> TableTarget:
    """Campi del profilo e cartelle, controllati prima di ogni richiesta di rete."""
    views = _views.target_of(resolved)
    directory = views.directory.parent / TABLES_DIR
    if directory.exists() and not directory.is_dir():
        raise ConfigurationError(f"'{directory}' in content_dir is not a directory")
    return TableTarget(views, directory)


def declaration_paths(target: TableTarget) -> dict[str, Path]:
    """I file di dichiarazione per nome, in ordine di nome; una cartella che manca è vuota."""
    if not target.directory.exists():
        return {}
    files = [
        p for p in target.directory.iterdir() if p.name.endswith(DECLARATION_SUFFIX) and p.is_file()
    ]
    return {_views.composed(p.name.removesuffix(DECLARATION_SUFFIX)): p for p in sorted(files)}


def _positive(values: dict[str, Any], key: str) -> int | None:
    value = values.get(key)
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ValueError(f"'{key}' must be a positive integer")
    return value


def _text(values: dict[str, Any], key: str) -> str | None:
    value = values.get(key)
    if value is not None and not isinstance(value, str):
        raise ValueError(f"'{key}' must be text")
    return value or None


def _zone(values: dict[str, Any]) -> str | None:
    value = values.get("timezone")
    if value is None:
        return None
    try:
        if not isinstance(value, str):
            raise ValueError(value)
        ZoneInfo(value)
    except (ZoneInfoNotFoundError, ValueError):
        raise ValueError("'timezone' is not a known time zone, like 'Europe/Rome'") from None
    return value


def _column(values: dict[str, Any]) -> str | None:
    value = values.get("date_column")
    if value is None:
        return None
    if not isinstance(value, str) or not _COLUMN_NAME.fullmatch(value):
        raise ValueError(
            "'date_column' must be a column name: letters, digits and underscores, "
            "not starting with a digit"
        )
    return value


def _declaration(name: str, values: dict[str, Any]) -> TableDeclaration:
    """La dichiarazione nei valori del TOML; ``ValueError`` con il motivo se non va."""
    if unknown := [key for key in values if key not in _KEYS]:
        allowed = ", ".join(f"'{key}'" for key in _KEYS)
        raise ValueError(f"unknown key '{unknown[0]}': the allowed keys are {allowed}")
    for key in ("source", "mode"):
        if key not in values:
            raise ValueError(f"'{key}' is missing")
    source = values["source"]
    if not isinstance(source, str) or not is_view_name(source):
        raise ValueError("'source' must be the name of a view in views/")
    mode = values["mode"]
    if mode not in _MODES:
        raise ValueError('\'mode\' must be "replace" or "history"')
    if mode == "replace" and (extra := [key for key in _HISTORY_KEYS if key in values]):
        raise ValueError(f"'{extra[0]}' is allowed only with mode = \"history\"")
    return TableDeclaration(
        name=name,
        source=unicodedata.normalize("NFC", source),
        mode=mode,
        description=_text(values, "description"),
        max_bytes_billed=_positive(values, "max_bytes_billed"),
        date_column=_column(values),
        timezone=_zone(values),
        retention_days=_positive(values, "retention_days"),
    )


def read_declaration(path: Path) -> TableDeclaration:
    """Legge un file di dichiarazione e ne controlla le chiavi.

    Non controlla la vista d'origine né il nome rispetto ai file delle viste: lo fa
    :func:`local_problem`.

    Args:
        path: il percorso del file ``<nome>.toml``.

    Raises:
        DeclarationError: il nome non è quello di una tabella, il file non si legge, non è UTF-8 o
            TOML, manca una chiave, ce n'è una sconosciuta o un valore ha la forma sbagliata.
    """
    name = _views.composed(path.name.removesuffix(DECLARATION_SUFFIX))
    if not is_view_name(name):
        raise DeclarationError(name, "the file name is not a valid table name")
    try:
        text = path.read_bytes().decode("utf-8-sig")
    except OSError as exc:
        raise DeclarationError(name, f"it cannot be read ({type(exc).__name__})") from None
    except UnicodeDecodeError:
        raise DeclarationError(name, "it is not UTF-8 text") from None
    try:
        values = tomllib.loads(text)
    except tomllib.TOMLDecodeError:
        raise DeclarationError(name, "the declaration is not valid TOML") from None
    try:
        return _declaration(name, values)
    except ValueError as exc:
        raise DeclarationError(name, str(exc)) from None


def load_declarations(
    paths: dict[str, Path],
) -> tuple[dict[str, TableDeclaration], dict[str, str]]:
    """Le dichiarazioni che si leggono e, per le altre, il motivo."""
    declarations: dict[str, TableDeclaration] = {}
    unreadable: dict[str, str] = {}
    for name, path in paths.items():
        try:
            declarations[name] = read_declaration(path)
        except DeclarationError as exc:
            unreadable[name] = exc.reason
    return declarations, unreadable


def source_file_problem(target: TableTarget, source: str) -> str | None:
    """Perché il file della vista d'origine non va, senza rete; ``None`` se va."""
    path = _views.view_paths(target.views).get(source)
    if path is None:
        return f"the source view '{source}' has no file in views/"
    try:
        _sql.check_read_only(read_view_file(path).sql)
    except ViewFileError as exc:
        return f"the file of the source view '{source}' is not valid: {exc.reason}"
    except QueryRejectedError as exc:
        return f"the file of the source view '{source}' is not valid: {exc.reason}"
    return None


def local_problem(target: TableTarget, declaration: TableDeclaration) -> str | None:
    """Perché la dichiarazione non va rispetto ai file delle viste, senza rete; ``None`` se va."""
    if declaration.name in _views.view_paths(target.views):
        return (
            "a view file has the same name: in the custom dataset a table and a view "
            "cannot have the same name"
        )
    return source_file_problem(target, declaration.source)


def lower_limit(limit: int, asked: int | None) -> tuple[int, str | None]:
    """Il minore tra il tetto del profilo e quello chiesto e, se è chiesto più alto, un avviso."""
    if asked is None or asked == limit:
        return limit, None
    if asked < limit:
        return asked, None
    return limit, (
        f"'max_bytes_billed' of the declaration ({asked}) is higher than the limit of the "
        f"profile ({limit}): the limit of the profile applies"
    )


def effective_limit(target: TableTarget, declaration: TableDeclaration) -> tuple[int, str | None]:
    """Il tetto ai byte della tabella e, se la dichiarazione ne chiede uno più alto, un avviso."""
    return lower_limit(target.limit, declaration.max_bytes_billed)


def limited(target: TableTarget, limit: int) -> _views.Target:
    """Il bersaglio delle viste con il tetto di una tabella, per la sua prova a secco."""
    return replace(target.views, limit=limit)


# --- Prova a secco della copia ---------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Tried:
    """L'esito della prova a secco di una copia, con il tetto della tabella."""

    dry_run: _views.DryRun
    limit: int
    reason: str | None
    warnings: tuple[str, ...]


def source_raw_name(objects: _views.Objects, source: str) -> str:
    """Il nome della vista d'origine come lo dà BigQuery, o quello dichiarato se non c'è."""
    found = objects.get(source)
    return source if found is None else found.raw_name


def day_field(name: str) -> SchemaField:
    """La colonna data dello storico."""
    return SchemaField(name, "DATE")


def copy_schema(declaration: TableDeclaration, schema: tuple[SchemaField, ...]) -> list[Any]:
    """Le colonne della tabella: quelle della vista e, nello storico, la colonna data in testa."""
    day = declaration.day_column
    return list(schema) if day is None else [day_field(day), *schema]


def try_copy(
    client: Any, target: TableTarget, declaration: TableDeclaration, objects: _views.Objects
) -> Tried:
    """La prova a secco della lettura della vista d'origine, con il tetto della tabella.

    Il rifiuto di BigQuery, o una colonna data che la vista restituisce già, sono il motivo
    dell'esito; ogni altro errore sale al chiamante.
    """
    limit, warning = effective_limit(target, declaration)
    warnings = [warning] if warning else []
    text = _views.read_text(target.views, source_raw_name(objects, declaration.source))
    tried = _views.dry_run(client, limited(target, limit), declaration.name, text)
    reason = tried.reason
    day = declaration.day_column
    if reason is None and day and any(f.name.lower() == day.lower() for f in tried.schema):
        reason = (
            f"the source view already returns a column named '{day}': choose another 'date_column'"
        )
    if reason is None and tried.over_limit:
        estimate = "" if tried.estimated_bytes is None else f" ({tried.estimated_bytes} bytes)"
        warnings.append(f"the estimate{estimate} is over the limit of {limit} bytes")
    return Tried(tried, limit, reason, tuple(warnings))


def read_table(client: Any, target: TableTarget, raw_name: str, *, missing_ok: bool = False) -> Any:
    """La tabella del dataset personalizzato, con schema, etichette, partizione ed ``etag``.

    Con ``missing_ok`` una tabella che non c'è dà ``None`` invece di un errore.
    """
    with bigquery_errors(f"table '{raw_name}' in {target.place}"):
        try:
            return client.get_table(
                TableReference(target.views.reference, raw_name),
                retry=READ_RETRY,
                timeout=READ_TIMEOUT,
            )
        except api_exceptions.NotFound:
            if missing_ok:
                return None
            raise


def log_outcomes(event: str, target: TableTarget, results: Sequence[Any]) -> None:
    """Un evento per tabella con il suo esito, e uno con i conteggi; mai motivi o colonne."""
    for result in results:
        _log.debug(f"{event}.table", table=result.name, outcome=result.outcome)
    counts = Counter(str(result.outcome) for result in results)
    _log.info(event, dataset=target.dataset, count=len(results), **counts)


# --- Contrassegno ----------------------------------------------------------------------------


_MARKER_VERSION = "t1"
_HASH_LENGTH = 8
_NO_ZONE = "0"


@dataclass(frozen=True, slots=True)
class MarkerParts:
    """Il contenuto del contrassegno di una tabella: modo, impronta di origine e di fuso."""

    mode: TableMode
    source: str
    zone: str


def _short_hash(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:_HASH_LENGTH]


def marker_of(declaration: TableDeclaration) -> MarkerParts:
    """Il contrassegno che la tabella di una dichiarazione deve portare."""
    zone = declaration.zone
    return MarkerParts(
        declaration.mode,
        _short_hash(declaration.source),
        _NO_ZONE if zone is None else _short_hash(zone),
    )


def table_marker(declaration: TableDeclaration) -> str:
    """Il valore dell'etichetta dello strumento per la tabella di una dichiarazione."""
    parts = marker_of(declaration)
    return f"{_MARKER_VERSION}-{parts.mode}-{parts.source}-{parts.zone}"


_MARKER = re.compile(r"t1-(replace|history)-([0-9a-f]{8})-([0-9a-f]{8}|0)")


def marker_parts(value: str | None) -> MarkerParts | None:
    """Il contenuto di un contrassegno di tabella; ``None`` se manca o non si riconosce."""
    match = _MARKER.fullmatch(value or "")
    if match is None:
        return None
    mode: TableMode = "replace" if match[1] == "replace" else "history"
    return MarkerParts(mode, match[2], match[3])


def copy_text(target: TableTarget, declaration: TableDeclaration, raw_source: str, day: Any) -> str:
    """La copia generata dallo strumento: le colonne della vista e, nello storico, il giorno."""
    read = _views.read_text(target.views, raw_source)
    column = declaration.day_column
    if column is None:
        return read
    selected = f"DATE '{day.isoformat()}' AS {_sql.quote_identifier(column)}, *"
    return read.replace("SELECT *", f"SELECT {selected}", 1)
