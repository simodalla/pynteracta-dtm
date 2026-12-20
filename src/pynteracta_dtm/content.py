# SPDX-License-Identifier: Apache-2.0
"""Repository dei contenuti: i file delle viste personalizzate dell'ente (spec 06).

Il repository è la cartella ``content_dir`` del profilo. Le viste stanno in ``views/``, un file
``<nome>.sql`` per vista: un'intestazione facoltativa ``/* pynteracta-dtm … */`` in TOML, con la
descrizione della vista, e poi l'interrogazione così come BigQuery la pubblica.

Questo modulo lavora solo sul disco: nessuna richiesta di rete. Nessuna funzione scrive sullo
standard output o legge lo standard input; i log non riportano mai il contenuto dei file.
"""

from __future__ import annotations

import re
import tomllib
import unicodedata
from dataclasses import dataclass
from importlib import resources
from pathlib import Path
from typing import TYPE_CHECKING, Any

import structlog
import tomlkit

from pynteracta_dtm._sql import strip_final_semicolon
from pynteracta_dtm.exceptions import ConfigurationError, ViewFileError

if TYPE_CHECKING:
    from pynteracta_dtm.config import ResolvedProfile

__all__ = [
    "EXPORTS_DIR",
    "TABLES_DIR",
    "VIEWS_DIR",
    "InitResult",
    "ViewFile",
    "guide_text",
    "init_content",
    "is_view_name",
    "published_sql",
    "read_view_file",
    "render_view_file",
    "same_text",
    "to_json",
]

VIEWS_DIR = "views"
"""La cartella delle viste nel repository dei contenuti."""

TABLES_DIR = "tables"
"""La cartella delle dichiarazioni delle tabelle materializzate (spec 08)."""

EXPORTS_DIR = "exports"
"""La cartella delle dichiarazioni delle esportazioni su file (spec 09)."""

VIEW_SUFFIX = ".sql"
"""L'estensione dei file di vista."""

_HEADER_START = "/* pynteracta-dtm"
_HEADER = re.compile(r"\s*/\* pynteracta-dtm(?=\s|\*/)")
_BLANK_LINES = re.compile(r"\A(?:[ \t\r]*\n)+")
_NAME_CATEGORIES = frozenset({"Pc", "Pd", "Zs"})
_NAME_MAX_BYTES = 1024

# I file che `content init` crea, con la risorsa del pacchetto da cui vengono. Nel pacchetto hanno
# un altro nome: un CLAUDE.md sotto `src/` varrebbe come istruzioni di questo repository.
_INIT_FILES = {"AGENTS.md": "content_agents.md", "CLAUDE.md": "content_claude.md"}
_INIT_FOLDERS = (VIEWS_DIR, TABLES_DIR, EXPORTS_DIR)

_log = structlog.get_logger("pynteracta_dtm.content")


@dataclass(frozen=True, slots=True)
class InitResult:
    """Cosa ha fatto la preparazione di un repository dei contenuti.

    Attributes:
        directory: la cartella del repository.
        created: ciò che è stato creato, relativo alla cartella.
        skipped: ciò che esisteva già ed è rimasto com'era.
    """

    directory: Path
    created: tuple[str, ...]
    skipped: tuple[str, ...]


def to_json(result: InitResult) -> dict[str, Any]:
    """L'esito della preparazione come dizionario adatto a ``json.dumps``."""
    return {
        "directory": str(result.directory),
        "created": list(result.created),
        "skipped": list(result.skipped),
    }


def _resource(name: str) -> str:
    """Il testo di un file distribuito con il pacchetto."""
    return (resources.files("pynteracta_dtm") / "resources" / name).read_text(encoding="utf-8")


def guide_text() -> str:
    """La guida per gli agenti distribuita con il pacchetto, in Markdown e in inglese.

    Descrive i comandi, il formato dei file e i limiti. Le convenzioni dell'ente non ci sono:
    stanno nell'``AGENTS.md`` del repository dei contenuti.
    """
    return _resource("guide.md")


def init_content(resolved: ResolvedProfile) -> InitResult:
    """Prepara la cartella ``content_dir`` del profilo come repository dei contenuti.

    Crea, se mancano, la cartella, ``views/``, ``tables/``, ``exports/``, ``AGENTS.md`` (la
    traccia delle convenzioni dell'ente) e ``CLAUDE.md`` (che lo richiama). Ciò che esiste già
    resta com'è.

    Args:
        resolved: il profilo risolto; serve solo ``content_dir``.

    Raises:
        ConfigurationError: manca ``content_dir``, o quella, ``views``, ``tables`` o ``exports``
            non è una cartella.
        OSError: una cartella o un file non si può creare.
    """
    directory: Path = resolved.require("content_dir")
    if directory.exists() and not directory.is_dir():
        raise ConfigurationError(f"content_dir '{directory}' is not a directory")
    for folder in _INIT_FOLDERS:
        path = directory / folder
        if (path.exists() or path.is_symlink()) and not path.is_dir():
            raise ConfigurationError(f"'{path}' in content_dir is not a directory")
    directory.mkdir(parents=True, exist_ok=True)
    created: list[str] = []
    skipped: list[str] = []
    for folder in _INIT_FOLDERS:
        try:
            (directory / folder).mkdir()
            created.append(f"{folder}/")
        except FileExistsError:
            if not (directory / folder).is_dir():
                raise ConfigurationError(
                    f"'{directory / folder}' in content_dir is not a directory"
                ) from None
            skipped.append(f"{folder}/")
    for name, resource in _INIT_FILES.items():
        try:
            # "x" crea e basta: un file comparso nel frattempo o un collegamento non si tocca.
            with (directory / name).open("x", encoding="utf-8", newline="\n") as file:
                file.write(_resource(resource))
            created.append(name)
        except FileExistsError:
            skipped.append(name)
    _log.info("content.initialized", created=len(created), skipped=len(skipped))
    return InitResult(directory, tuple(created), tuple(skipped))


@dataclass(frozen=True, slots=True)
class ViewFile:
    """Un file di vista letto dal repository dei contenuti.

    Attributes:
        name: il nome della vista, cioè quello del file senza ``.sql``.
        path: il percorso del file.
        sql: l'interrogazione, senza intestazione e senza punto e virgola finale.
        description: la descrizione nell'intestazione; ``None`` se manca o è vuota.
        header_lines: le righe del file che precedono l'interrogazione.
    """

    name: str
    path: Path
    sql: str
    description: str | None
    header_lines: int


def is_view_name(name: str) -> bool:
    """Se BigQuery ammette ``name`` come nome di vista.

    Sono ammessi lettere, segni e cifre di ogni alfabeto, trattini bassi, trattini e spazi, fino
    a 1024 byte in UTF-8.
    """
    if not name or len(name.encode("utf-8", "surrogatepass")) > _NAME_MAX_BYTES:
        return False
    categories = (unicodedata.category(char) for char in name)
    return all(c[0] in "LMN" or c in _NAME_CATEGORIES for c in categories)


def _split_header(text: str) -> tuple[str | None, str]:
    """L'intestazione (il solo contenuto) e il resto del testo.

    Senza intestazione il primo valore è ``None`` e il testo resta intero.

    Raises:
        ValueError: l'intestazione non è chiusa.
    """
    match = _HEADER.match(text)
    if match is None:
        return None, text
    end = text.find("*/", match.end())
    if end < 0:
        raise ValueError("the header is not closed")
    rest = text[end + 2 :].lstrip(" \t\r")
    return text[match.end() : end], _BLANK_LINES.sub("", rest)


def _description(header: str) -> str | None:
    """La descrizione nel TOML dell'intestazione; ``ValueError`` con il motivo se non va."""
    try:
        values = tomllib.loads(header.lstrip(" \t"))
    except tomllib.TOMLDecodeError:
        raise ValueError("the header is not valid TOML") from None
    if set(values) - {"description"}:
        raise ValueError("the header allows only 'description'")
    description = values.get("description")
    if description is None:
        return None
    if not isinstance(description, str):
        raise ValueError("'description' in the header must be text")
    return description or None


def read_view_file(path: Path) -> ViewFile:
    """Legge un file di vista: nome, intestazione e interrogazione.

    Non controlla che l'interrogazione sia una lettura valida: lo fa il controllo delle viste.

    Args:
        path: il percorso del file ``<nome>.sql``.

    Raises:
        ViewFileError: il nome non è quello di una vista, il file non si legge o non è UTF-8,
            l'intestazione non è chiusa, non è TOML o ha altro oltre a ``description``.
    """
    # macOS e git possono dare le lettere accentate scomposte: il nome si ricompone.
    name = unicodedata.normalize("NFC", path.name.removesuffix(VIEW_SUFFIX))
    if not is_view_name(name):
        raise ViewFileError(name, "the file name is not a valid view name")
    try:
        text = path.read_bytes().decode("utf-8-sig")
    except OSError as exc:
        raise ViewFileError(name, f"it cannot be read ({type(exc).__name__})") from None
    except UnicodeDecodeError:
        raise ViewFileError(name, "it is not UTF-8 text") from None
    try:
        header, body = _split_header(text)
        description = None if header is None else _description(header)
    except ValueError as exc:
        raise ViewFileError(name, str(exc)) from None
    return ViewFile(
        name=name,
        path=path,
        sql=strip_final_semicolon(body),
        description=description,
        header_lines=text[: len(text) - len(body)].count("\n"),
    )


def published_sql(query: str) -> str:
    """Il SQL di una vista pubblicata, senza intestazione e senza punto e virgola finale.

    L'intestazione c'è se qualcuno ha pubblicato la vista incollando il file intero.
    """
    try:
        _, body = _split_header(query)
    except ValueError:
        body = query
    return strip_final_semicolon(body)


def _header(description: str) -> str:
    # Su più righe, per leggibilità, solo se non ci sono ritorni a capo che TOML normalizza.
    multiline = "\n" in description and "\r" not in description
    value = tomlkit.string(description, multiline=multiline).as_string()
    # Un `*/` chiuderebbe il commento: in TOML `/` è la stessa barra.
    value = value.replace("*/", "*\\u002F")
    return f"{_HEADER_START}\ndescription = {value}\n*/\n"


def render_view_file(sql: str, description: str | None) -> str:
    """Il testo del file di una vista pubblicata: intestazione, se serve, e interrogazione.

    Args:
        sql: il SQL pubblicato; un'intestazione al suo inizio non si ripete.
        description: la descrizione della vista; vuota o ``None``, niente intestazione.
    """
    body = published_sql(sql)
    if not body.endswith("\n"):
        body += "\n"
    return (_header(description) if description else "") + body


def visible_lines(text: str | None) -> list[str]:
    """Le righe di ``text`` senza le differenze che non contano nel confronto."""
    lines = [line.rstrip(" \t") for line in (text or "").replace("\r\n", "\n").split("\n")]
    while lines and not lines[0]:
        lines.pop(0)
    while lines and not lines[-1]:
        lines.pop()
    return lines


def same_text(first: str | None, second: str | None) -> bool:
    """Se due SQL, o due descrizioni, sono uguali per il confronto delle viste.

    Non contano il tipo di a capo, gli spazi e le tabulazioni a fine riga e le righe vuote in
    testa e in coda; ``None`` vale come testo vuoto. Tutto il resto conta.
    """
    return visible_lines(first) == visible_lines(second)
