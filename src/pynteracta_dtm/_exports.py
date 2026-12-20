# SPDX-License-Identifier: Apache-2.0
"""Parti comuni delle esportazioni dichiarate: dichiarazioni, controllo locale e nome dei file.

Le usano :mod:`pynteracta_dtm.exports`, che controlla, e :mod:`pynteracta_dtm.export_run`, che
scrive i file. Da qui partono solo letture di metadati e prove a secco: nessuna funzione scrive su
BigQuery o sul disco.
"""

from __future__ import annotations

import tomllib
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import structlog

from pynteracta_dtm import _tables, _views
from pynteracta_dtm.content import EXPORTS_DIR, is_view_name
from pynteracta_dtm.exceptions import (
    ConfigurationError,
    DeclarationError,
    ExportDeclarationError,
    UnknownExportError,
)
from pynteracta_dtm.export import EXPORT_FORMATS, ExportFormat, require_format_library

if TYPE_CHECKING:
    from pynteracta_dtm.config import ResolvedProfile

DECLARATION_SUFFIX = ".toml"
"""L'estensione dei file di dichiarazione."""

DEFAULT_ZONE = "UTC"
"""Il fuso del giorno nel nome del file, se la dichiarazione non ne nomina un altro."""

EXTENSIONS: dict[ExportFormat, str] = {
    "csv": ".csv",
    "json": ".json",
    "yaml": ".yaml",
    "parquet": ".parquet",
}
"""L'estensione del file scritto, per formato."""

type SourceKind = Literal["view", "table"]
"""Che cosa il repository dei contenuti dichiara come origine: una vista o una tabella."""

_KEYS = ("source", "format", "dated", "timezone", "max_bytes_billed")

_log = structlog.get_logger("pynteracta_dtm.exports")


@dataclass(frozen=True, slots=True)
class ExportDeclaration:
    """Un'esportazione dichiarata nel repository dei contenuti, in ``exports/<nome>.toml``.

    Attributes:
        name: il nome dell'esportazione, cioè quello del file senza ``.toml``; dà il nome al file
            scritto.
        source: la vista o la tabella del repository di cui si scrivono le righe.
        format: ``csv``, ``json``, ``yaml`` o ``parquet``.
        dated: se il nome del file porta il giorno dell'esecuzione.
        timezone: con ``dated``, il fuso come la dichiarazione lo nomina.
        max_bytes_billed: il tetto ai byte di questa esportazione; vale solo se più basso del
            profilo.
    """

    name: str
    source: str
    format: ExportFormat
    dated: bool = False
    timezone: str | None = None
    max_bytes_billed: int | None = None

    @property
    def zone(self) -> str | None:
        """Il fuso con cui si calcola il giorno, con il predefinito; ``None`` senza ``dated``."""
        if not self.dated:
            return None
        return self.timezone or DEFAULT_ZONE


@dataclass(frozen=True, slots=True)
class ExportTarget:
    """Dove stanno le esportazioni: il bersaglio delle tabelle più la cartella ``exports/``."""

    tables: _tables.TableTarget
    directory: Path

    @property
    def views(self) -> _views.Target:
        return self.tables.views

    @property
    def project(self) -> str:
        return self.tables.project

    @property
    def dataset(self) -> str:
        return self.tables.dataset

    @property
    def limit(self) -> int:
        return self.tables.limit

    @property
    def place(self) -> str:
        return self.tables.place


def export_target(resolved: ResolvedProfile) -> ExportTarget:
    """Campi del profilo e cartelle, controllati prima di ogni richiesta di rete."""
    tables = _tables.table_target(resolved)
    directory = tables.directory.parent / EXPORTS_DIR
    if directory.exists() and not directory.is_dir():
        raise ConfigurationError(f"'{directory}' in content_dir is not a directory")
    return ExportTarget(tables, directory)


def now() -> datetime:
    """L'istante del piano o del controllo; i test lo sostituiscono."""
    return datetime.now(UTC)


# --- Dichiarazioni ---------------------------------------------------------------------------


def declaration_paths(target: ExportTarget) -> dict[str, Path]:
    """I file di dichiarazione per nome, in ordine di nome; una cartella che manca è vuota."""
    if not target.directory.exists():
        return {}
    files = [
        p for p in target.directory.iterdir() if p.name.endswith(DECLARATION_SUFFIX) and p.is_file()
    ]
    return {_views.composed(p.name.removesuffix(DECLARATION_SUFFIX)): p for p in sorted(files)}


def selected(target: ExportTarget, names: Sequence[str]) -> dict[str, Path]:
    """I file delle dichiarazioni scelte; un nome senza dichiarazione è un errore d'uso."""
    paths = declaration_paths(target)
    wanted = _views.unique_names(names)
    if missing := [name for name in wanted if name not in paths]:
        raise UnknownExportError(missing)
    return {name: paths[name] for name in sorted(wanted)} if wanted else paths


def _zone(values: dict[str, Any]) -> str | None:
    value = values.get("timezone")
    if value is None:
        return None
    try:
        if not isinstance(value, str):
            raise ValueError(value)
        ZoneInfo(value)
    except (ZoneInfoNotFoundError, ValueError, OSError):
        raise ValueError("'timezone' is not a known time zone, like 'Europe/Rome'") from None
    return value


def _limit(values: dict[str, Any]) -> int | None:
    value = values.get("max_bytes_billed")
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ValueError("'max_bytes_billed' must be a positive integer")
    return value


def _declaration(name: str, values: dict[str, Any]) -> ExportDeclaration:
    """La dichiarazione nei valori del TOML; ``ValueError`` con il motivo se non va."""
    if unknown := [key for key in values if key not in _KEYS]:
        allowed = ", ".join(f"'{key}'" for key in _KEYS)
        raise ValueError(f"unknown key '{unknown[0]}': the allowed keys are {allowed}")
    for key in ("source", "format"):
        if key not in values:
            raise ValueError(f"'{key}' is missing")
    source = values["source"]
    if not isinstance(source, str) or not is_view_name(source):
        raise ValueError(
            "'source' must be the name of a view in views/ or of a table declared in tables/"
        )
    fmt = values["format"]
    if fmt not in EXPORT_FORMATS:
        allowed = ", ".join(f'"{known}"' for known in EXPORT_FORMATS)
        raise ValueError(f"'format' must be one of {allowed}")
    dated = values.get("dated", False)
    if not isinstance(dated, bool):
        raise ValueError("'dated' must be true or false")
    zone = _zone(values)
    if zone is not None and not dated:
        raise ValueError("'timezone' is allowed only with dated = true")
    return ExportDeclaration(
        name=name,
        source=_views.composed(source),
        format=fmt,
        dated=dated,
        timezone=zone,
        max_bytes_billed=_limit(values),
    )


def read_declaration(path: Path) -> ExportDeclaration:
    """Legge un file di dichiarazione e ne controlla le chiavi.

    Non controlla l'origine né il nome del file che si scriverà: lo fa :func:`local_checks`.

    Args:
        path: il percorso del file ``<nome>.toml``.

    Raises:
        ExportDeclarationError: il nome non è quello di un'esportazione, il file non si legge, non
            è UTF-8 o TOML, manca una chiave, ce n'è una sconosciuta o un valore ha la forma
            sbagliata.
    """
    name = _views.composed(path.name.removesuffix(DECLARATION_SUFFIX))
    if not is_view_name(name):
        raise ExportDeclarationError(name, "the file name is not a valid export name")
    try:
        text = path.read_bytes().decode("utf-8-sig")
    except OSError as exc:
        raise ExportDeclarationError(name, f"it cannot be read ({type(exc).__name__})") from None
    except UnicodeDecodeError:
        raise ExportDeclarationError(name, "it is not UTF-8 text") from None
    try:
        values = tomllib.loads(text)
    except tomllib.TOMLDecodeError:
        raise ExportDeclarationError(name, "the declaration is not valid TOML") from None
    try:
        return _declaration(name, values)
    except ValueError as exc:
        raise ExportDeclarationError(name, str(exc)) from None


# --- Controllo locale ------------------------------------------------------------------------


def _source(target: ExportTarget, source: str) -> tuple[SourceKind | None, str | None]:
    """Il tipo dell'origine nel repository e perché il suo file non va; senza rete.

    Se c'è sia il file di una vista sia la dichiarazione di una tabella, vale la vista.
    """
    if source in _views.view_paths(target.views):
        return "view", _tables.source_file_problem(target.tables, source)
    path = _tables.declaration_paths(target.tables).get(source)
    if path is None:
        return None, (
            f"the source '{source}' has neither a file in views/ nor a declaration in tables/"
        )
    try:
        problem = _tables.local_problem(target.tables, _tables.read_declaration(path))
    except DeclarationError as exc:
        problem = exc.reason
    if problem is None:
        return "table", None
    return "table", f"the declaration of the source table '{source}' is not valid: {problem}"


def day_of(declaration: ExportDeclaration, instant: datetime) -> date | None:
    """Il giorno nel nome del file: quello di ``instant`` nel fuso dichiarato, con ``dated``."""
    zone = declaration.zone
    return None if zone is None else instant.astimezone(ZoneInfo(zone)).date()


def file_name(declaration: ExportDeclaration, day: date | None) -> str:
    """Il nome del file scritto: nome dell'esportazione, giorno se c'è ed estensione."""
    dated = "" if day is None else f"_{day.isoformat()}"
    return f"{declaration.name}{dated}{EXTENSIONS[declaration.format]}"


def duplicates(files: dict[str, str]) -> dict[str, str]:
    """Il motivo per ogni esportazione il cui file è anche quello di un'altra.

    Args:
        files: per ogni esportazione, il nome del file che scriverebbe.

    Returns:
        Per ogni esportazione in conflitto, un motivo che nomina le altre. I nomi dei file si
        confrontano senza distinguere maiuscole e minuscole: su molti dischi sono lo stesso file.
    """
    writers: dict[str, list[str]] = {}
    for name, file in files.items():
        writers.setdefault(file.casefold(), []).append(name)
    found: dict[str, str] = {}
    for names in writers.values():
        for name in names if len(names) > 1 else ():
            others = ", ".join(f"'{other}'" for other in names if other != name)
            found[name] = (
                f"the export {others} would write the same file '{files[name]}': two exports "
                "cannot write the same file, even when the names differ only by case"
            )
    return found


@dataclass(frozen=True, slots=True)
class Local:
    """Un'esportazione dopo il controllo locale.

    ``declaration`` manca se il file non si legge; ``reason`` dice perché non è valida.
    """

    name: str
    declaration: ExportDeclaration | None = None
    kind: SourceKind | None = None
    file: str | None = None
    day: date | None = None
    reason: str | None = None


def local_checks(target: ExportTarget, names: Sequence[str], instant: datetime) -> list[Local]:
    """Le esportazioni scelte dopo il controllo locale, in ordine di nome; senza rete.

    Legge le dichiarazioni, guarda l'origine e il suo file, calcola il nome del file con il giorno
    di ``instant`` e cerca chi scriverebbe lo stesso file.

    Raises:
        UnknownExportError: un nome non ha una dichiarazione.
        ConfigurationError: manca la libreria facoltativa del formato di una dichiarazione.
    """
    found: dict[str, Local] = {}
    for name, path in selected(target, names).items():
        try:
            declaration = read_declaration(path)
        except ExportDeclarationError as exc:
            found[name] = Local(name, reason=exc.reason)
            continue
        require_format_library(declaration.format)
        kind, reason = _source(target, declaration.source)
        day = day_of(declaration, instant)
        found[name] = Local(name, declaration, kind, file_name(declaration, day), day, reason)
    files = {name: local.file for name, local in found.items() if local.file is not None}
    for name, reason in duplicates(files).items():
        if found[name].reason is None:
            local = found[name]
            found[name] = Local(name, local.declaration, local.kind, local.file, local.day, reason)
    return [found[name] for name in sorted(found)]


# --- Prova a secco della lettura -------------------------------------------------------------


def try_read(
    client: Any, target: ExportTarget, declaration: ExportDeclaration, objects: _views.Objects
) -> tuple[_tables.Tried, str]:
    """La prova a secco della lettura dell'origine pubblicata, con il tetto dell'esportazione.

    Restituisce l'esito e il nome dell'origine come lo dà BigQuery. Il rifiuto di BigQuery, per
    esempio perché l'origine non è pubblicata, è il motivo dell'esito; ogni altro errore sale al
    chiamante.
    """
    limit, warning = _tables.lower_limit(target.limit, declaration.max_bytes_billed)
    warnings = [warning] if warning else []
    raw_name = _tables.source_raw_name(objects, declaration.source)
    text = _views.read_text(target.views, raw_name)
    limited = _tables.limited(target.tables, limit)
    tried = _views.dry_run(client, limited, declaration.source, text)
    if tried.reason is None and tried.over_limit:
        estimate = "" if tried.estimated_bytes is None else f" ({tried.estimated_bytes} bytes)"
        warnings.append(f"the estimate{estimate} is over the limit of {limit} bytes")
    return _tables.Tried(tried, limit, tried.reason, tuple(warnings)), raw_name


def log_outcomes(event: str, target: ExportTarget, results: Sequence[Any], key: str) -> None:
    """Un evento per esportazione con il valore di ``key``, e uno con i conteggi; mai i motivi."""
    for result in results:
        _log.debug(f"{event}.export", export=result.name, **{key: getattr(result, key)})
    counts = Counter(str(getattr(result, key)) for result in results)
    _log.info(event, dataset=target.dataset, count=len(results), **counts)
