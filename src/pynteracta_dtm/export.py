# SPDX-License-Identifier: Apache-2.0
"""Esportazione su file in CSV, JSON, YAML e Parquet (spec 05).

Il formato si deduce dall'estensione del file o si forza; un formato sconosciuto è
:class:`~pynteracta_dtm.exceptions.ExportFormatError`. YAML e Parquet usano librerie facoltative,
negli extra ``yaml`` (``ruamel.yaml``) e ``parquet`` (``pyarrow``): se manca quella del formato
chiesto, :func:`require_format_library` solleva
:class:`~pynteracta_dtm.exceptions.ConfigurationError` con il comando per installarla.

Gli scrittori ricevono lo schema di BigQuery e le righe a pagine, così lo stesso codice scrive un
risultato già in memoria e, in streaming, tutte le righe di una query. Il file si scrive accanto
alla destinazione con un nome temporaneo e la sostituisce solo alla fine: un errore a metà lascia
il file precedente com'era.

Valori: in JSON e YAML le date in ISO 8601 (``TIMESTAMP`` con fuso), ``NUMERIC`` come stringa,
``BYTES`` in base64, i valori annidati strutturati; in CSV gli stessi valori come testo, gli
annidati come JSON compatto e ``NULL`` come cella vuota. I log riportano formato e righe, mai il
percorso o i valori.
"""

from __future__ import annotations

import base64
import csv
import json
import math
import os
import secrets
from collections.abc import Callable, Generator, Iterable, Sequence
from contextlib import contextmanager
from datetime import date, datetime, time
from decimal import Decimal
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal, TextIO, cast

import structlog

from pynteracta_dtm.exceptions import ConfigurationError, ExportFormatError

if TYPE_CHECKING:
    from google.cloud.bigquery import SchemaField

    from pynteracta_dtm.config import ResolvedProfile
    from pynteracta_dtm.reading import ReadResult

__all__ = [
    "EXPORT_FORMATS",
    "ExportFormat",
    "export_format",
    "export_query",
    "export_result",
    "json_value",
    "require_format_library",
    "text_value",
]

type ExportFormat = Literal["csv", "json", "yaml", "parquet"]
"""Un formato di esportazione."""

EXPORT_FORMATS: tuple[ExportFormat, ...] = ("csv", "json", "yaml", "parquet")
"""I formati di esportazione, nell'ordine dei messaggi."""

_EXTENSIONS: dict[str, ExportFormat] = {
    ".csv": "csv",
    ".json": "json",
    ".yaml": "yaml",
    ".yml": "yaml",
    ".parquet": "parquet",
}
_LIBRARIES: dict[str, tuple[str, str, str]] = {
    "yaml": ("ruamel.yaml", "YAML", "yaml"),
    "parquet": ("pyarrow", "Parquet", "parquet"),
}

type Page = Sequence[dict[str, Any]]
type Writer = Callable[[Path, Sequence[SchemaField], Iterable[Page]], int]

_log = structlog.get_logger("pynteracta_dtm.export")


def export_format(path: Path, override: str | None = None) -> ExportFormat:
    """Il formato di esportazione: ``override`` se dato, altrimenti dall'estensione di ``path``.

    Raises:
        ExportFormatError: ``override`` sconosciuto, o estensione non riconosciuta senza
            ``override``.
    """
    supported = ", ".join(EXPORT_FORMATS)
    if override is not None:
        if override not in EXPORT_FORMATS:
            raise ExportFormatError(f"unknown export format '{override}': use one of {supported}")
        return override
    fmt = _EXTENSIONS.get(path.suffix.lower())
    if fmt is None:
        raise ExportFormatError(
            f"cannot infer the export format from '{path.suffix or '(no extension)'}': "
            f"use --export-format with one of {supported}"
        )
    return fmt


def require_format_library(fmt: ExportFormat) -> None:
    """Controlla che la libreria facoltativa del formato sia installata.

    Raises:
        ConfigurationError: manca ``ruamel.yaml`` per YAML o ``pyarrow`` per Parquet; il
            messaggio dice come installare l'extra.
    """
    if fmt not in _LIBRARIES:
        return
    module, label, extra = _LIBRARIES[fmt]
    try:
        __import__(module)
    except ImportError:
        raise ConfigurationError(
            f"{label} export requires {module}. "
            f"Install it with: pip install 'pynteracta-dtm[{extra}]'"
        ) from None


def json_value(value: Any) -> Any:
    """Un valore di BigQuery in forma adatta a JSON e YAML, ricorsivamente.

    ``datetime``, ``date`` e ``time`` in ISO 8601; ``Decimal`` come stringa; ``bytes`` in base64;
    i ``float`` non finiti come ``"NaN"``, ``"Infinity"`` e ``"-Infinity"`` (come l'export di
    BigQuery: JSON non li ammette come numeri); ``dict`` e ``list`` voce per voce; il resto com'è.
    """
    if isinstance(value, dict):
        return {str(key): json_value(item) for key, item in value.items()}
    if isinstance(value, list | tuple):
        return [json_value(item) for item in value]
    if isinstance(value, datetime | date | time):
        return value.isoformat()
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, bytes):
        return base64.b64encode(value).decode("ascii")
    return _finite(value)


def _finite(value: Any) -> Any:
    """Un ``float`` non finito come testo; ogni altro valore com'è."""
    if isinstance(value, float) and not math.isfinite(value):
        return "NaN" if math.isnan(value) else ("Infinity" if value > 0 else "-Infinity")
    return value


def text_value(value: Any) -> str:
    """Un valore di BigQuery come testo, come in CSV e nelle tabelle a video.

    ``NULL`` è il testo vuoto, i booleani ``true``/``false``, gli annidati JSON compatto; il
    resto come :func:`json_value`.
    """
    converted = json_value(value)
    if converted is None:
        return ""
    if isinstance(converted, bool):
        return "true" if converted else "false"
    if isinstance(converted, dict | list):
        return json.dumps(converted, ensure_ascii=False, separators=(",", ":"))
    return str(converted)


def _write_csv(path: Path, schema: Sequence[SchemaField], pages: Iterable[Page]) -> int:
    names = [field.name for field in schema]
    count = 0
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(names)
        for page in pages:
            for row in page:
                writer.writerow([text_value(row.get(name)) for name in names])
                count += 1
    return count


def _write_json(path: Path, schema: Sequence[SchemaField], pages: Iterable[Page]) -> int:
    del schema
    count = 0
    with path.open("w", encoding="utf-8") as handle:
        handle.write("[")
        for page in pages:
            for row in page:
                handle.write(",\n" if count else "\n")
                text = json.dumps(json_value(row), ensure_ascii=False, indent=2, allow_nan=False)
                handle.write(text)
                count += 1
        handle.write("\n]\n" if count else "]\n")
    return count


def _yaml_dumper() -> Any:
    from ruamel.yaml import YAML  # noqa: PLC0415  (libreria facoltativa)

    yml = YAML(typ="safe", pure=True)
    yml.default_flow_style = False
    yml.allow_unicode = True
    yml.sort_base_mapping_type_on_output = False
    return yml


def _write_yaml(path: Path, schema: Sequence[SchemaField], pages: Iterable[Page]) -> int:
    del schema
    yml = _yaml_dumper()
    count = 0
    with path.open("w", encoding="utf-8") as handle:
        for page in pages:
            for row in page:
                # Ogni riga è un elemento dello stesso elenco: lo streaming dà un solo documento.
                yml.dump([json_value(row)], cast("TextIO", handle))
                count += 1
        if not count:
            handle.write("[]\n")
    return count


# Tipi di BigQuery che in Parquet diventano testo: JSON serializzato, gli altri come ``str``.
_TEXT_TYPES = frozenset({"STRING", "GEOGRAPHY", "JSON", "INTERVAL", "RANGE"})


def _arrow_scalar(pa: Any, field_type: str) -> Any:
    scalars = {
        "INTEGER": pa.int64(),
        "INT64": pa.int64(),
        "FLOAT": pa.float64(),
        "FLOAT64": pa.float64(),
        "NUMERIC": pa.decimal128(38, 9),
        "BIGNUMERIC": pa.decimal256(76, 38),
        "BOOLEAN": pa.bool_(),
        "BOOL": pa.bool_(),
        "BYTES": pa.binary(),
        "DATE": pa.date32(),
        "DATETIME": pa.timestamp("us"),
        "TIMESTAMP": pa.timestamp("us", tz="UTC"),
        "TIME": pa.time64("us"),
    }
    return scalars.get(field_type, pa.string())


def _arrow_type(pa: Any, field: SchemaField) -> Any:
    """Il tipo Arrow di una colonna di BigQuery: annidato per ``RECORD``, elenco se ripetuta."""
    field_type = str(field.field_type).upper()
    if field_type in {"RECORD", "STRUCT"}:
        base = pa.struct([pa.field(sub.name, _arrow_type(pa, sub)) for sub in field.fields])
    else:
        base = _arrow_scalar(pa, field_type)
    return pa.list_(base) if field.mode == "REPEATED" else base


def _arrow_value(field: SchemaField, value: Any, *, item: bool = False) -> Any:
    """Il valore pronto per il tipo di :func:`_arrow_type`."""
    if value is None:
        return None
    if field.mode == "REPEATED" and not item:
        return [_arrow_value(field, element, item=True) for element in value]
    field_type = str(field.field_type).upper()
    if field_type in {"RECORD", "STRUCT"}:
        return {sub.name: _arrow_value(sub, value.get(sub.name)) for sub in field.fields}
    if field_type == "JSON":
        return json.dumps(json_value(value), ensure_ascii=False)
    if field_type in _TEXT_TYPES:
        return str(value)
    return value


def _write_parquet(path: Path, schema: Sequence[SchemaField], pages: Iterable[Page]) -> int:
    import pyarrow as pa  # noqa: PLC0415  (libreria facoltativa)
    import pyarrow.parquet as pq  # noqa: PLC0415

    arrow = pa.schema([pa.field(field.name, _arrow_type(pa, field)) for field in schema])
    count = 0
    with pq.ParquetWriter(path, arrow) as writer:
        for page in pages:
            rows = [{f.name: _arrow_value(f, row.get(f.name)) for f in schema} for row in page]
            try:
                table = pa.Table.from_pylist(rows, schema=arrow)
            except (pa.lib.ArrowException, OverflowError) as exc:
                # Il messaggio di pyarrow può citare un valore: non si riporta (RNF-007).
                raise ExportFormatError(
                    "cannot write the rows as Parquet: a value does not fit the type of its "
                    f"column ({type(exc).__name__}); use another export format"
                ) from None
            writer.write_table(table)
            count += len(rows)
    return count


_WRITERS: dict[str, Writer] = {
    "csv": _write_csv,
    "json": _write_json,
    "yaml": _write_yaml,
    "parquet": _write_parquet,
}


_TEMPORARY_ATTEMPTS = 100


def _temporary_file(path: Path) -> Path:
    """Crea un file temporaneo vuoto accanto a ``path``, con i permessi predefiniti dalla umask.

    Lo si crea con ``0o666`` e lascia al sistema l'applicazione della umask, che così non si
    legge né si cambia: cambiarla, anche per un attimo, varrebbe per tutti i thread.
    """
    for _ in range(_TEMPORARY_ATTEMPTS):
        candidate = path.parent / f".{path.name}.{secrets.token_hex(6)}.tmp"
        try:
            os.close(os.open(candidate, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o666))
        except FileExistsError:
            continue
        return candidate
    raise FileExistsError(f"no free temporary name next to '{path}'")


def _missing_parents(path: Path) -> list[Path]:
    """Le cartelle di ``path`` che non esistono ancora, dalla più vicina alla radice."""
    return [parent for parent in path.parents if not parent.exists()]


@contextmanager
def _atomic(path: Path) -> Generator[Path]:
    """Un file temporaneo nella cartella di ``path``, che sostituisce ``path`` a blocco riuscito.

    Cartella e file temporaneo si creano subito, prima di ogni lettura: un percorso non
    scrivibile si scopre senza aver avviato query. Se il blocco fallisce, il file temporaneo e
    le cartelle create qui, se vuote, si eliminano. Il file finale ha i permessi del file che
    sostituisce, o quelli predefiniti dalla umask.
    """
    created = _missing_parents(path)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = _temporary_file(path)
    except BaseException:
        _remove_empty(created)
        raise
    try:
        yield temporary
        if path.exists():
            temporary.chmod(path.stat().st_mode & 0o7777)
        os.replace(temporary, path)
    except BaseException:
        temporary.unlink(missing_ok=True)
        _remove_empty(created)
        raise


def _remove_empty(folders: list[Path]) -> None:
    """Elimina le cartelle indicate, dalla più vicina alla radice, finché sono vuote."""
    for folder in folders:
        try:
            folder.rmdir()
        except OSError:
            return


def _write_atomic(
    path: Path, fmt: ExportFormat, schema: Sequence[SchemaField], pages: Iterable[Page]
) -> int:
    """Scrive le pagine in ``path`` attraverso un file temporaneo (vedi :func:`_atomic`)."""
    with _atomic(path) as temporary:
        count = _WRITERS[fmt](temporary, schema, pages)
    _log.info("export.written", format=fmt, rows=count)
    return count


def export_result(result: ReadResult, path: Path, fmt: str | None = None) -> int:
    """Scrive su file le righe di un risultato di query o anteprima.

    Args:
        result: il risultato da scrivere, con il suo schema.
        path: il file di destinazione; le cartelle mancanti si creano, un file esistente si
            sostituisce.
        fmt: il formato; ``None`` lo deduce dall'estensione.

    Returns:
        Il numero di righe scritte.

    Raises:
        ExportFormatError: formato sconosciuto o non deducibile, o un valore che il formato non
            può rappresentare (Parquet).
        ConfigurationError: manca la libreria facoltativa del formato.
        OSError: il file non si scrive; il file precedente resta com'era.
    """
    chosen = export_format(path, fmt)
    require_format_library(chosen)
    return _write_atomic(path, chosen, result.schema, [result.rows])


def export_query(resolved: ResolvedProfile, sql: str, path: Path, fmt: str | None = None) -> int:
    """Esegue una query di sola lettura e ne scrive tutte le righe su file, a pagine.

    La query segue le regole di :func:`pynteracta_dtm.reading.run_query`, tetto ai byte
    compreso. Le righe si scrivono mentre arrivano: la memoria resta costante. Formato e
    libreria facoltativa si controllano prima di ogni richiesta di rete.

    Args:
        resolved: il profilo risolto; servono ``project`` e ``read_dataset``.
        sql: il testo della query.
        path: il file di destinazione; cartelle mancanti e file temporaneo si creano prima della
            query, un file esistente si sostituisce solo a scrittura finita.
        fmt: il formato; ``None`` lo deduce dall'estensione.

    Returns:
        Il numero di righe scritte.

    Raises:
        ExportFormatError: formato sconosciuto o non deducibile, o un valore che il formato non
            può rappresentare (Parquet).
        ConfigurationError: manca la libreria del formato, o un campo del profilo.
        QueryRejectedError, CostLimitError, AuthenticationError, BigQueryError: come
            :func:`pynteracta_dtm.reading.run_query`; il file precedente resta com'era.
        OSError: il file non si scrive; il file precedente resta com'era.
    """
    from pynteracta_dtm import reading  # noqa: PLC0415  (reading usa json_value di qui)

    chosen = export_format(path, fmt)
    require_format_library(chosen)
    with _atomic(path) as temporary:
        schema, pages = reading.iter_query(resolved, sql)
        try:
            count = _WRITERS[chosen](temporary, schema, pages)
        finally:
            pages.close()
    _log.info("export.written", format=chosen, rows=count)
    return count
