# SPDX-License-Identifier: Apache-2.0
"""Esportazione su file: formati, valori, scrittura atomica (spec 05, da T09 a T11 e T14)."""

from __future__ import annotations

import base64
import csv
import dataclasses
import io
import json
import os
from datetime import UTC, date, datetime
from decimal import Decimal

import bigquery_fakes as bf
import pytest
from ruamel.yaml import YAML
from typer.testing import CliRunner

from pynteracta_dtm import export
from pynteracta_dtm.cli import app
from pynteracta_dtm.exceptions import ConfigurationError, ExportFormatError, QueryRejectedError
from pynteracta_dtm.reading import ReadResult

STRUCT = bf.column(
    "example_struct",
    "RECORD",
    fields=[bf.column("example_a", "INTEGER"), bf.column("example_b")],
)
COLUMNS = [
    STRUCT,
    {**STRUCT, "name": "example_list", "mode": "REPEATED"},
    bf.column("example_null"),
    bf.column("example_ts", "TIMESTAMP"),
    bf.column("example_dt", "DATETIME"),
    bf.column("example_date", "DATE"),
    bf.column("example_num", "NUMERIC"),
    bf.column("example_bytes", "BYTES"),
    bf.column("example_bool", "BOOLEAN"),
]
BYTES = b"\x00\x01example"
ROW = {
    "example_struct": {"example_a": 1, "example_b": "Example Person"},
    "example_list": [{"example_a": 2, "example_b": None}],
    "example_null": None,
    "example_ts": datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC),
    "example_dt": datetime(2026, 1, 2, 3, 4, 5),  # DATETIME non ha fuso
    "example_date": date(2026, 1, 2),
    "example_num": Decimal("12.345678901"),
    "example_bytes": BYTES,
    "example_bool": True,
}
AS_JSON = {
    "example_struct": {"example_a": 1, "example_b": "Example Person"},
    "example_list": [{"example_a": 2, "example_b": None}],
    "example_null": None,
    "example_ts": "2026-01-02T03:04:05+00:00",
    "example_dt": "2026-01-02T03:04:05",
    "example_date": "2026-01-02",
    "example_num": "12.345678901",
    "example_bytes": base64.b64encode(BYTES).decode(),
    "example_bool": True,
}
AS_CSV = {
    "example_struct": '{"example_a":1,"example_b":"Example Person"}',
    "example_list": '[{"example_a":2,"example_b":null}]',
    "example_null": "",
    "example_ts": "2026-01-02T03:04:05+00:00",
    "example_dt": "2026-01-02T03:04:05",
    "example_date": "2026-01-02",
    "example_num": "12.345678901",
    "example_bytes": base64.b64encode(BYTES).decode(),
    "example_bool": "true",
}
NAMES = [c["name"] for c in COLUMNS]


def _result(rows: list[dict[str, object]]) -> ReadResult:
    schema = tuple(bf.schema_fields(COLUMNS))
    return ReadResult(
        columns=(),
        rows=tuple(rows),
        total_rows=len(rows),
        truncated=False,
        job_id=None,
        bytes_processed=None,
        bytes_billed=None,
        source="table",
        schema=schema,
    )


def _read_yaml(text: str) -> object:
    return YAML(typ="safe", pure=True).load(text)


# --- Formato ----------------------------------------------------------------------------------


@pytest.mark.criterio("05-C09")
@pytest.mark.parametrize(
    ("name", "override", "expected"),
    [
        ("out.csv", None, "csv"),
        ("out.json", None, "json"),
        ("out.yaml", None, "yaml"),
        ("out.YML", None, "yaml"),
        ("out.parquet", None, "parquet"),
        ("out.data", "csv", "csv"),
        ("out.json", "parquet", "parquet"),
    ],
)
def test_format_from_extension_or_override(tmp_path, name, override, expected):
    assert export.export_format(tmp_path / name, override) == expected


@pytest.mark.criterio("05-C09")
@pytest.mark.parametrize(("name", "override"), [("out.txt", None), ("out", None), ("o.csv", "xml")])
def test_unknown_format(tmp_path, name, override):
    with pytest.raises(ExportFormatError) as raised:
        export.export_format(tmp_path / name, override)

    assert "csv, json, yaml, parquet" in str(raised.value)


# --- Valori -----------------------------------------------------------------------------------


@pytest.mark.criterio("05-C10")
def test_csv_values(tmp_path):
    path = tmp_path / "out.csv"

    written = export.export_result(_result([ROW]), path)

    assert written == 1
    rows = list(csv.DictReader(io.StringIO(path.read_text(encoding="utf-8"))))
    assert rows == [AS_CSV]


@pytest.mark.criterio("05-C10")
def test_json_values(tmp_path):
    path = tmp_path / "out.json"

    export.export_result(_result([ROW, ROW]), path)

    assert json.loads(path.read_text(encoding="utf-8")) == [AS_JSON, AS_JSON]


@pytest.mark.criterio("12-C11")
@pytest.mark.parametrize(
    ("rows", "text"),
    [
        ([], "[]\n"),
        (
            [{"example_null": "Attività"}, {"example_bool": True, "example_list": []}],
            '[\n{\n  "example_null": "Attività"\n},\n'
            '{\n  "example_bool": true,\n  "example_list": []\n}\n]\n',
        ),
    ],
    ids=["empty", "rows"],
)
def test_json_file_byte_for_byte(tmp_path, rows, text):
    path = tmp_path / "out.json"

    export.export_result(_result(rows), path)

    assert path.read_bytes() == text.encode()


@pytest.mark.criterio("05-C10")
def test_yaml_values(tmp_path):
    path = tmp_path / "out.yaml"

    export.export_result(_result([ROW, ROW]), path)

    assert _read_yaml(path.read_text(encoding="utf-8")) == [AS_JSON, AS_JSON]


@pytest.mark.criterio("05-C10")
def test_json_value_conversion_is_recursive():
    value = {"a": [datetime(2026, 1, 2, tzinfo=UTC), Decimal("1.5")], "b": b"x"}

    assert export.json_value(value) == {"a": ["2026-01-02T00:00:00+00:00", "1.5"], "b": "eA=="}


@pytest.mark.criterio("05-C10")
@pytest.mark.parametrize(
    ("fmt", "expected"),
    [("csv", ",".join(NAMES) + "\n"), ("json", "[]\n"), ("yaml", "[]\n")],
)
def test_empty_result(tmp_path, fmt, expected):
    path = tmp_path / f"out.{fmt}"

    assert export.export_result(_result([]), path) == 0
    assert path.read_text(encoding="utf-8").replace("\r\n", "\n") == expected


# --- Scrittura atomica ------------------------------------------------------------------------


@pytest.mark.criterio("05-C13")
def test_missing_directories_are_created_and_files_replaced(tmp_path):
    path = tmp_path / "a" / "b" / "out.json"

    export.export_result(_result([ROW]), path)
    export.export_result(_result([]), path)

    assert path.read_text(encoding="utf-8") == "[]\n"
    assert sorted(p.name for p in path.parent.iterdir()) == ["out.json"]


def _failing_pages():
    yield [ROW]
    raise RuntimeError("broken page")


@pytest.mark.criterio("05-C13")
@pytest.mark.parametrize("fmt", ["csv", "json", "yaml"])
def test_failure_halfway_keeps_the_previous_file(tmp_path, fmt):
    path = tmp_path / f"out.{fmt}"
    path.write_bytes(b"previous content")
    schema = bf.schema_fields(COLUMNS)

    with pytest.raises(RuntimeError):
        export.write_pages(path, fmt, schema, _failing_pages())

    assert path.read_bytes() == b"previous content"
    assert sorted(p.name for p in tmp_path.iterdir()) == [path.name]


# --- Librerie facoltative ---------------------------------------------------------------------


@pytest.mark.criterio("05-C12")
def test_yaml_without_ruamel(tmp_path, no_extra):
    no_extra("ruamel.yaml")

    with pytest.raises(ConfigurationError) as raised:
        export.export_result(_result([ROW]), tmp_path / "out.yaml")

    assert "pynteracta-dtm[yaml]" in str(raised.value)
    assert not (tmp_path / "out.yaml").exists()


@pytest.mark.criterio("05-C12")
def test_libraries_are_not_needed_for_csv_and_json(no_extra):
    no_extra("ruamel.yaml")
    no_extra("pyarrow")

    export.require_format_library("csv")
    export.require_format_library("json")


# --- Parquet (T10) ----------------------------------------------------------------------------


def _parquet(path):
    import pyarrow.parquet as pq  # noqa: PLC0415

    return pq.read_table(path)


@pytest.mark.criterio("05-C11")
def test_parquet_keeps_nested_and_typed_values(tmp_path):
    import pyarrow as pa  # noqa: PLC0415

    path = tmp_path / "out.parquet"

    written = export.export_result(_result([ROW, ROW]), path)
    table = _parquet(path)

    assert written == 2  # noqa: PLR2004
    struct = pa.struct([("example_a", pa.int64()), ("example_b", pa.string())])
    assert table.schema.field("example_struct").type == struct
    assert table.schema.field("example_list").type == pa.list_(struct)
    assert table.schema.field("example_null").type == pa.string()
    assert table.schema.field("example_ts").type == pa.timestamp("us", tz="UTC")
    assert table.schema.field("example_dt").type == pa.timestamp("us")
    assert table.schema.field("example_date").type == pa.date32()
    assert table.schema.field("example_num").type == pa.decimal128(38, 9)
    assert table.schema.field("example_bytes").type == pa.binary()
    assert table.schema.field("example_bool").type == pa.bool_()
    assert table.to_pylist() == [ROW, ROW]


@pytest.mark.criterio("05-C11")
def test_parquet_of_an_empty_result_has_the_schema(tmp_path):
    path = tmp_path / "out.parquet"

    assert export.export_result(_result([]), path) == 0
    table = _parquet(path)

    assert table.num_rows == 0
    assert table.schema.names == NAMES


@pytest.mark.criterio("05-C11")
def test_parquet_other_types(tmp_path):
    import pyarrow as pa  # noqa: PLC0415

    columns = [
        bf.column("example_json", "JSON"),
        bf.column("example_geo", "GEOGRAPHY"),
        bf.column("example_big", "BIGNUMERIC"),
        bf.column("example_float", "FLOAT"),
        bf.column("example_time", "TIME"),
        bf.column("example_ids", "INTEGER", "REPEATED"),
    ]
    row = {
        "example_json": {"a": [1, 2]},
        "example_geo": "POINT(1 2)",
        "example_big": Decimal("1.5"),
        "example_float": 2.5,
        "example_time": datetime(2026, 1, 2, 3, 4, 5).time(),
        "example_ids": [1, 2],
    }
    result = ReadResult(
        (), (row,), 1, False, None, None, None, "table", tuple(bf.schema_fields(columns))
    )
    path = tmp_path / "out.parquet"

    export.export_result(result, path)
    table = _parquet(path)

    assert table.schema.field("example_json").type == pa.string()
    assert table.schema.field("example_big").type == pa.decimal256(76, 38)
    assert table.schema.field("example_time").type == pa.time64("us")
    assert table.schema.field("example_ids").type == pa.list_(pa.int64())
    values = table.to_pylist()[0]
    assert json.loads(values["example_json"]) == {"a": [1, 2]}
    assert values["example_geo"] == "POINT(1 2)"
    assert values["example_ids"] == [1, 2]


@pytest.mark.criterio("05-C12")
def test_parquet_without_pyarrow(tmp_path, no_extra):
    no_extra("pyarrow")

    with pytest.raises(ConfigurationError) as raised:
        export.export_result(_result([ROW]), tmp_path / "out.parquet")

    assert "pynteracta-dtm[parquet]" in str(raised.value)


@pytest.mark.criterio("05-C13")
def test_parquet_failure_halfway_keeps_the_previous_file(tmp_path):
    path = tmp_path / "out.parquet"
    path.write_bytes(b"previous content")

    with pytest.raises(RuntimeError):
        export.write_pages(path, "parquet", bf.schema_fields(COLUMNS), _failing_pages())

    assert path.read_bytes() == b"previous content"
    assert sorted(p.name for p in tmp_path.iterdir()) == [path.name]


# --- Export di una query in streaming (T11) ---------------------------------------------------

MANY = 250


def _many(count: int) -> list[dict[str, object]]:
    return [{"example_id": i, "example_name": f"Example Person {i}"} for i in range(count)]


@pytest.fixture
def streaming(reading_bigquery):
    reading_bigquery.query_result = bf.FakeQuery(
        columns=[bf.column("example_id", "INTEGER"), bf.column("example_name")],
        rows=_many(MANY),
        page_size=100,
    )
    return reading_bigquery


def _count(path, fmt):
    text = path.read_text(encoding="utf-8") if fmt != "parquet" else ""
    if fmt == "csv":
        return len(list(csv.DictReader(io.StringIO(text))))
    if fmt == "json":
        return len(json.loads(text))
    if fmt == "yaml":
        return len(_read_yaml(text))
    return _parquet(path).num_rows


@pytest.mark.criterio("05-C09")
@pytest.mark.parametrize("fmt", ["csv", "json", "yaml", "parquet"])
def test_export_query_writes_every_row_page_by_page(streaming, catalog_profile, tmp_path, fmt):
    path = tmp_path / f"out.{fmt}"

    written = export.export_query(catalog_profile(), "SELECT 1", path)

    assert written == MANY
    assert _count(path, fmt) == MANY
    assert streaming.methods() == ["dry_run", "query", "result", "close"]
    assert streaming.calls[2].max_results is None
    assert streaming.jobs[0][1].maximum_bytes_billed is not None


@pytest.mark.criterio("05-C15")
@pytest.mark.parametrize(("name", "fmt"), [("out.txt", None), ("out.csv", "xml")])
def test_export_query_checks_the_format_before_the_client(
    streaming, catalog_profile, tmp_path, name, fmt
):
    with pytest.raises(ExportFormatError):
        export.export_query(catalog_profile(), "SELECT 1", tmp_path / name, fmt)

    assert streaming.built == 0


@pytest.mark.criterio("05-C12")
def test_export_query_checks_the_library_before_the_client(
    streaming, catalog_profile, tmp_path, no_extra
):
    no_extra("pyarrow")

    with pytest.raises(ConfigurationError):
        export.export_query(catalog_profile(), "SELECT 1", tmp_path / "out.parquet")

    assert streaming.built == 0


@pytest.mark.criterio("05-C13")
def test_export_query_error_on_a_page_keeps_the_previous_file(streaming, catalog_profile, tmp_path):
    from google.api_core import exceptions as api_exceptions  # noqa: PLC0415

    from pynteracta_dtm.exceptions import BigQueryError  # noqa: PLC0415

    streaming.query_result.page_error = (1, api_exceptions.ServiceUnavailable("down"))
    path = tmp_path / "out.csv"
    path.write_bytes(b"previous content")

    with pytest.raises(BigQueryError):
        export.export_query(catalog_profile(), "SELECT 1", path)

    assert path.read_bytes() == b"previous content"
    assert sorted(p.name for p in tmp_path.iterdir() if p.suffix != ".toml") == ["out.csv"]
    assert streaming.methods()[-1] == "close"


# --- `--export` e `--export-format` sui comandi (T14) -----------------------------------------

GENERIC_ERROR = 1
USAGE_ERROR = 2
CONFIG_ERROR = 3
runner = CliRunner()
SEVEN = 7


def _cli(config, *args):
    return runner.invoke(app, ["--config-file", str(config), *args])


@pytest.fixture
def table(reading_bigquery):
    reading_bigquery.add(
        bf.READ_DATASET,
        "EXAMPLE_TABLE",
        bf.FakeObject(
            "TABLE",
            columns=[bf.column("example_name"), bf.column("EXAMPLE_EMAIL")],
            rows=[
                {"example_name": f"Example Person {i}", "EXAMPLE_EMAIL": "person@example.com"}
                for i in range(SEVEN)
            ],
        ),
    )
    return reading_bigquery


@pytest.mark.criterio("05-C09")
@pytest.mark.parametrize(
    ("name", "option", "fmt"),
    [
        ("out.csv", [], "csv"),
        ("out.json", [], "json"),
        ("out.yaml", [], "yaml"),
        ("out.yml", [], "yaml"),
        ("out.parquet", [], "parquet"),
        ("out.data", ["--export-format", "json"], "json"),
    ],
)
def test_query_export(streaming, catalog_config, tmp_path, name, option, fmt):  # noqa: PLR0913, PLR0917
    path = tmp_path / name

    result = _cli(catalog_config, "query", "--export", str(path), *option, "SELECT 1")

    assert result.exit_code == 0, result.stderr
    assert result.stdout == ""
    assert result.stderr == f"Wrote {MANY} rows to {path} ({fmt})\n"
    assert _count(path, fmt) == MANY


@pytest.mark.criterio("05-C09")
def test_preview_export_writes_the_preview_without_hidden_columns(table, catalog_config, tmp_path):
    path = tmp_path / "out.json"

    result = _cli(
        catalog_config,
        "--hidden-columns",
        "example_email",
        "preview",
        "--export",
        str(path),
        "--max-rows",
        "3",
        "EXAMPLE_TABLE",
    )

    assert result.exit_code == 0, result.stderr
    assert result.stdout == ""
    rows = json.loads(path.read_text(encoding="utf-8"))
    assert rows == [{"example_name": f"Example Person {i}"} for i in range(3)]
    assert "person@example.com" not in path.read_text(encoding="utf-8")
    assert result.stderr == f"Wrote 3 rows to {path} (json)\n"


@pytest.mark.criterio("05-C09")
@pytest.mark.parametrize(
    ("name", "option"), [("out.txt", []), ("out.csv", ["--export-format", "xml"])]
)
@pytest.mark.parametrize("command", [["query", "SELECT 1"], ["preview", "EXAMPLE_TABLE"]])
def test_unknown_export_format_is_a_usage_error(  # noqa: PLR0913, PLR0917
    streaming, catalog_config, tmp_path, name, option, command
):
    result = _cli(catalog_config, command[0], "--export", str(tmp_path / name), *option, command[1])

    assert result.exit_code == USAGE_ERROR
    assert "csv, json, yaml, parquet" in result.stderr
    assert streaming.built == 0


@pytest.mark.criterio("05-C09")
def test_export_format_without_export_is_ignored(streaming, catalog_config):
    result = _cli(catalog_config, "--output", "json", "query", "--export-format", "xml", "SELECT 1")

    assert result.exit_code == 0, result.stderr
    assert len(json.loads(result.stdout)) == 100  # noqa: PLR2004


@pytest.mark.criterio("05-C10")
def test_output_json_on_screen_uses_the_export_values(reading_bigquery, catalog_config):
    reading_bigquery.query_result = bf.FakeQuery(columns=COLUMNS, rows=[ROW])

    result = _cli(catalog_config, "--output", "json", "query", "SELECT 1")

    assert json.loads(result.stdout) == [AS_JSON]


@pytest.mark.criterio("05-C10")
def test_table_on_screen_uses_the_csv_text(reading_bigquery, catalog_config):
    reading_bigquery.query_result = bf.FakeQuery(
        columns=[bf.column("example_ts", "TIMESTAMP"), bf.column("example_null")],
        rows=[{"example_ts": ROW["example_ts"], "example_null": None}],
    )

    result = _cli(catalog_config, "query", "SELECT 1")

    assert result.exit_code == 0, result.stderr
    assert bf.table_rows(result.stdout) == [[AS_CSV["example_ts"], ""]]


@pytest.mark.criterio("05-C12")
@pytest.mark.parametrize(
    ("command", "name", "extra", "blocked"),
    [
        (["query", "SELECT 1"], "out.parquet", "parquet", "pyarrow"),
        (["preview", "EXAMPLE_TABLE"], "out.yaml", "yaml", "ruamel.yaml"),
    ],
)
def test_missing_library_exits_with_3_before_the_client(  # noqa: PLR0913, PLR0917
    table, catalog_config, tmp_path, no_extra, command, name, extra, blocked
):
    no_extra(blocked)

    result = _cli(catalog_config, command[0], "--export", str(tmp_path / name), command[1])

    assert result.exit_code == CONFIG_ERROR
    assert f"pynteracta-dtm[{extra}]" in result.stderr
    assert table.built == 0


@pytest.mark.criterio("05-C13")
def test_export_creates_directories_and_replaces_files(streaming, catalog_config, tmp_path):
    path = tmp_path / "a" / "b" / "out.csv"

    first = _cli(catalog_config, "query", "--export", str(path), "SELECT 1")
    second = _cli(catalog_config, "query", "--export", str(path), "SELECT 1")

    assert (first.exit_code, second.exit_code) == (0, 0)
    assert _count(path, "csv") == MANY


@pytest.mark.criterio("05-C13")
@pytest.mark.skipif(not hasattr(os, "geteuid") or os.geteuid() == 0, reason="needs a non-root user")
def test_unwritable_directory_exits_with_1(streaming, catalog_config, tmp_path):
    folder = tmp_path / "locked"
    folder.mkdir()
    (folder / "out.csv").write_bytes(b"previous content")
    folder.chmod(0o500)
    try:
        result = _cli(catalog_config, "query", "--export", str(folder / "out.csv"), "SELECT 1")
    finally:
        folder.chmod(0o700)

    assert result.exit_code == GENERIC_ERROR
    assert str(folder / "out.csv") in result.stderr
    assert (folder / "out.csv").read_bytes() == b"previous content"


# --- Correzioni dopo la revisione --------------------------------------------------------------


@pytest.mark.criterio("05-C13")
@pytest.mark.skipif(not hasattr(os, "geteuid") or os.geteuid() == 0, reason="needs a non-root user")
def test_unwritable_directory_starts_no_query(streaming, catalog_profile, tmp_path):
    folder = tmp_path / "locked"
    folder.mkdir()
    folder.chmod(0o500)
    try:
        with pytest.raises(OSError):  # noqa: PT011
            export.export_query(catalog_profile(), "SELECT 1", folder / "out.csv")
    finally:
        folder.chmod(0o700)

    assert streaming.built == 0
    assert streaming.jobs == []


@pytest.mark.criterio("05-C13")
def test_writer_failing_before_the_first_page_closes_the_client(
    streaming, catalog_profile, tmp_path, monkeypatch
):
    def broken(path, schema, pages):
        raise RuntimeError("writer broken")

    monkeypatch.setitem(export._WRITERS, "csv", broken)

    with pytest.raises(RuntimeError):
        export.export_query(catalog_profile(), "SELECT 1", tmp_path / "out.csv")

    assert streaming.methods().count("close") == 1
    assert streaming.methods()[-1] == "close"
    assert list(tmp_path.glob(".out.csv.*")) == []


@pytest.mark.criterio("05-C10")
@pytest.mark.parametrize(
    ("value", "text"),
    [(float("nan"), "NaN"), (float("inf"), "Infinity"), (float("-inf"), "-Infinity")],
)
def test_non_finite_floats_are_valid_json(tmp_path, value, text):
    path = tmp_path / "out.json"
    result = _result([{"example_null": value}])

    export.export_result(result, path)

    rows = json.loads(path.read_text(encoding="utf-8"), parse_constant=pytest.fail)
    assert rows[0]["example_null"] == text
    assert export.text_value(value) == text


@pytest.mark.criterio("05-C10")
def test_non_finite_floats_on_screen_are_valid_json(reading_bigquery, catalog_config):
    reading_bigquery.query_result = bf.FakeQuery(
        columns=[bf.column("example_x", "FLOAT")], rows=[{"example_x": float("nan")}]
    )

    result = _cli(catalog_config, "--output", "json", "query", "SELECT 1")

    assert result.exit_code == 0, result.stderr
    assert json.loads(result.stdout, parse_constant=pytest.fail) == [{"example_x": "NaN"}]


@pytest.mark.criterio("05-C11")
def test_parquet_value_out_of_range_is_an_export_error(tmp_path):
    path = tmp_path / "out.parquet"
    path.write_bytes(b"previous content")
    schema = tuple(bf.schema_fields([bf.column("example_big", "BIGNUMERIC")]))
    result = dataclasses.replace(_result([{"example_big": Decimal("5" + "0" * 38)}]), schema=schema)

    with pytest.raises(ExportFormatError) as raised:
        export.export_result(result, path)

    assert "Parquet" in str(raised.value)
    assert "500000" not in str(raised.value)
    assert path.read_bytes() == b"previous content"


@pytest.mark.criterio("05-C11")
def test_parquet_value_out_of_range_exits_with_2(reading_bigquery, catalog_config, tmp_path):
    reading_bigquery.query_result = bf.FakeQuery(
        columns=[bf.column("example_big", "BIGNUMERIC")],
        rows=[{"example_big": Decimal("5" + "0" * 38)}],
    )

    result = _cli(catalog_config, "query", "--export", str(tmp_path / "o.parquet"), "SELECT 1")

    assert result.exit_code == USAGE_ERROR
    assert "Parquet" in result.stderr
    assert "Traceback" not in result.stderr


@pytest.mark.criterio("05-C09")
@pytest.mark.parametrize("extra", [[], ["--export-format", "xml"]])
def test_dry_run_with_export_is_a_usage_error(streaming, catalog_config, tmp_path, extra):
    out = tmp_path / "out.csv"

    result = _cli(catalog_config, "query", "--dry-run", "--export", str(out), *extra, "SELECT 1")

    assert result.exit_code == USAGE_ERROR
    assert "--dry-run" in result.stderr
    assert streaming.built == 0
    assert not out.exists()


GROUP_READ = 0o640
UMASK_022 = 0o644


@pytest.mark.criterio("05-C13")
@pytest.mark.skipif(os.name != "posix", reason="POSIX permissions")
def test_export_keeps_the_mode_of_the_replaced_file_or_follows_the_umask(tmp_path):
    existing = tmp_path / "existing.csv"
    existing.write_text("old", encoding="utf-8")
    existing.chmod(GROUP_READ)
    fresh = tmp_path / "fresh.csv"
    old_umask = os.umask(0o022)
    try:
        export.export_result(_result([ROW]), existing)
        export.export_result(_result([ROW]), fresh)
    finally:
        os.umask(old_umask)

    assert existing.stat().st_mode & 0o777 == GROUP_READ
    assert fresh.stat().st_mode & 0o777 == UMASK_022


@pytest.mark.criterio("05-C13")
@pytest.mark.skipif(os.name != "posix", reason="POSIX permissions")
def test_export_never_changes_the_umask_of_the_process(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(os, "umask", lambda mask: calls.append(mask) or 0o022)

    export.export_result(_result([ROW]), tmp_path / "fresh.csv")

    assert calls == []


@pytest.mark.criterio("05-C13")
def test_rejected_query_leaves_no_new_directories(streaming, catalog_profile, tmp_path):
    target = tmp_path / "new" / "deeper" / "out.csv"

    with pytest.raises(QueryRejectedError):
        export.export_query(catalog_profile(), "DELETE FROM example WHERE TRUE", target)

    assert not (tmp_path / "new").exists()
    assert streaming.built == 0


# --- Fuso delle colonne TIMESTAMP (spec 10, T02) ------------------------------------------------

ROME = "Europe/Rome"


@pytest.mark.criterio("10-C09")
def test_parquet_timestamp_columns_take_the_given_timezone(tmp_path):
    import pyarrow as pa  # noqa: PLC0415

    path = tmp_path / "out.parquet"

    export.write_pages(path, "parquet", bf.schema_fields(COLUMNS), [[ROW]], timezone=ROME)
    table = _parquet(path)

    assert table.schema.field("example_ts").type == pa.timestamp("us", tz=ROME)
    assert table.schema.field("example_dt").type == pa.timestamp("us")
    (read,) = table.to_pylist()
    assert read["example_ts"] == ROW["example_ts"]
    assert read["example_ts"].utcoffset() is not None


@pytest.mark.criterio("10-C09")
def test_parquet_timestamp_columns_default_to_utc(tmp_path):
    import pyarrow as pa  # noqa: PLC0415

    path = tmp_path / "out.parquet"

    export.write_pages(path, "parquet", bf.schema_fields(COLUMNS), [[ROW]])

    assert _parquet(path).schema.field("example_ts").type == pa.timestamp("us", tz="UTC")


@pytest.mark.criterio("10-C09")
@pytest.mark.parametrize("fmt", ["csv", "json", "yaml"])
def test_the_timezone_does_not_change_text_formats(tmp_path, fmt):
    schema = bf.schema_fields(COLUMNS)
    plain = tmp_path / f"plain.{fmt}"
    zoned = tmp_path / f"zoned.{fmt}"

    export.write_pages(plain, fmt, schema, [[ROW]])
    export.write_pages(zoned, fmt, schema, [[ROW]], timezone=ROME)

    assert zoned.read_bytes() == plain.read_bytes()
