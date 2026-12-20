# SPDX-License-Identifier: Apache-2.0
"""Esecuzione delle esportazioni: file scritti, formati e nomi (spec 09)."""

from __future__ import annotations

import csv
import dataclasses
import io
import json
import os
from datetime import UTC, date, datetime, timedelta

import pytest
from bigquery_fakes import CUSTOM_DATASET
from exports_helpers import (
    CSV,
    READ,
    RICH_COLUMNS,
    RICH_ROWS,
    TABLE,
    as_result,
    declaration,
    dry_runs,
    jobs,
    profile_of,
    program,
    run_exports,
    snapshot,
    table_source,
    view_source,
)
from pyarrow import parquet
from structlog.testing import capture_logs
from tables_helpers import COLUMNS, ROWS, SOURCE

from pynteracta_dtm import _bigquery, export, export_run
from pynteracta_dtm.export_run import DeclaredExport, ExportReport

BILLED = 10_485_760
MANY = 250
LOWER = 5_000


@pytest.fixture
def out(tmp_path):
    """La cartella dei file esportati, che non esiste ancora."""
    return tmp_path / "missing" / "out"


@pytest.fixture
def repo(content_repo, exports_bigquery, clock):
    """Un repository con la vista d'origine pubblicata e la sua lettura programmata."""
    view_source(content_repo, exports_bigquery)
    return content_repo


def read_csv(path):
    return list(csv.reader(io.StringIO(path.read_text(encoding="utf-8"))))


@pytest.mark.criterio("09-C01")
def test_a_csv_export_of_a_view_writes_every_row_and_column(repo, exports_bigquery, out):
    repo.write_export("example_e", CSV)

    report = run_exports(repo, out)

    limit = repo.profile().settings.max_bytes_billed
    assert report == ExportReport(
        out,
        (
            DeclaredExport(
                "example_e",
                SOURCE,
                "view",
                "csv",
                "example_e.csv",
                None,
                "write",
                outcome="written",
                estimated_bytes=1_000,
                limit=limit,
                rows=len(ROWS),
                bytes_billed=BILLED,
                job_id="example-job-1",
            ),
        ),
    )
    assert report.stopped is None
    assert sorted(snapshot(out)) == ["example_e.csv"]
    assert read_csv(out / "example_e.csv") == [
        [c["name"] for c in COLUMNS],
        *([str(row["example_id"]), row["example_name"]] for row in ROWS),
    ]


@pytest.mark.criterio("09-C01")
@pytest.mark.criterio("09-C22")
def test_the_job_reads_the_published_object_with_the_limit_and_no_destination(
    repo, exports_bigquery, out
):
    repo.write_export("example_e", declaration(max_bytes_billed=LOWER))

    run_exports(repo, out)

    (job,) = jobs(exports_bigquery)
    assert job.target == READ.format(SOURCE)
    assert job.config.maximum_bytes_billed == LOWER
    assert job.config.destination is None
    assert job.config.default_dataset is None
    assert not job.config.dry_run
    assert job.config.write_disposition is None
    assert job.retry is _bigquery.READ_RETRY
    assert job.timeout == _bigquery.READ_TIMEOUT
    assert exports_bigquery.forbidden == []
    # La prova a secco è quella del piano: l'esecuzione non la ripete.
    assert len(dry_runs(exports_bigquery)) == 1


@pytest.mark.criterio("09-C01")
def test_one_client_for_the_whole_run_closed_at_the_end(repo, exports_bigquery, out):
    for name in ("example_a", "example_b", "example_c"):
        repo.write_export(name, CSV)
    resolved = profile_of(repo, out)
    plan = export_run.plan_exports(resolved)
    built, calls = exports_bigquery.built, len(exports_bigquery.calls)

    report = export_run.run_exports(resolved, plan)

    assert exports_bigquery.built == built + 1
    methods = [call.method for call in exports_bigquery.calls[calls:]]
    assert methods == ["query", "result"] * 3 + ["close"]
    assert [item.job_id for item in report.exports] == [f"example-job-{n}" for n in (1, 2, 3)]
    assert sorted(snapshot(out)) == ["example_a.csv", "example_b.csv", "example_c.csv"]


@pytest.mark.criterio("09-C02")
@pytest.mark.parametrize("fmt", ["csv", "json", "yaml", "parquet"])
def test_every_format_writes_what_query_export_writes(repo, exports_bigquery, out, tmp_path, fmt):
    program(exports_bigquery, columns=RICH_COLUMNS, rows=RICH_ROWS)
    repo.write_export("example_e", declaration(fmt=fmt))

    (item,) = run_exports(repo, out).exports

    written = out / f"example_e.{fmt}"
    expected = tmp_path / f"expected.{fmt}"
    export.export_result(as_result(RICH_COLUMNS, RICH_ROWS), expected)
    assert (item.outcome, item.file, item.rows) == ("written", written.name, len(RICH_ROWS))
    assert written.read_bytes() == expected.read_bytes()
    assert export.export_format(written) == fmt
    assert sorted(snapshot(out)) == [written.name]


@pytest.mark.criterio("09-C02")
def test_nested_values_dates_numbers_bytes_and_nulls_in_json(repo, exports_bigquery, out):
    program(exports_bigquery, columns=RICH_COLUMNS, rows=RICH_ROWS)
    repo.write_export("example_e", declaration(fmt="json"))

    run_exports(repo, out)

    first, second = json.loads((out / "example_e.json").read_text(encoding="utf-8"))
    assert first["example_struct"] == {"example_a": 1, "example_b": "Example Person"}
    assert first["example_list"] == [{"example_a": 2, "example_b": None}]
    assert first["example_ts"] == "2026-01-02T03:04:05+00:00"
    assert first["example_date"] == "2026-01-02"
    assert first["example_num"] == "12.345678901"
    assert first["example_bytes"] == "AAFleGFtcGxl"
    assert first["example_null"] is None
    assert second["example_struct"] is None


@pytest.mark.criterio("09-C02")
@pytest.mark.parametrize("fmt", ["csv", "json", "yaml", "parquet"])
def test_an_empty_result_gives_the_empty_file_of_the_format(
    repo, exports_bigquery, out, tmp_path, fmt
):
    program(exports_bigquery, rows=[])
    repo.write_export("example_e", declaration(fmt=fmt))

    (item,) = run_exports(repo, out).exports

    expected = tmp_path / f"expected.{fmt}"
    export.export_result(as_result(COLUMNS, []), expected)
    assert (item.outcome, item.rows) == ("written", 0)
    written = out / f"example_e.{fmt}"
    if fmt == "parquet":
        # Un risultato senza pagine e uno con una pagina vuota: stesso schema, nessuna riga.
        table = parquet.read_table(written)
        assert table.num_rows == 0
        assert table.schema == parquet.read_table(expected).schema
    else:
        assert written.read_bytes() == expected.read_bytes()


@pytest.mark.criterio("09-C02")
def test_the_same_source_in_two_formats_writes_two_files(repo, out):
    repo.write_export("example_a", CSV)
    repo.write_export("example_b", declaration(fmt="json"))

    report = run_exports(repo, out)

    assert [item.outcome for item in report.exports] == ["written", "written"]
    assert sorted(snapshot(out)) == ["example_a.csv", "example_b.json"]


@pytest.mark.criterio("09-C02")
def test_the_rows_are_written_page_by_page(repo, exports_bigquery, out):
    rows = [{"example_id": n, "example_name": f"example {n}"} for n in range(MANY)]
    program(exports_bigquery, rows=rows, page_size=100)
    repo.write_export("example_e", CSV)

    (item,) = run_exports(repo, out).exports

    assert item.rows == MANY
    assert len(read_csv(out / "example_e.csv")) == MANY + 1


@pytest.mark.criterio("09-C03")
def test_a_declared_table_is_read_and_written_whole(repo, exports_bigquery, out):
    rows = [{"example_id": n, "example_name": "x"} for n in range(5)]
    table_source(repo, exports_bigquery, rows=rows)
    repo.write_export("example_e", declaration(TABLE, "json"))

    (item,) = run_exports(repo, out).exports

    assert (item.source, item.source_kind, item.outcome) == (TABLE, "table", "written")
    assert [job.target for job in jobs(exports_bigquery)] == [READ.format(TABLE)]
    assert json.loads((out / "example_e.json").read_text(encoding="utf-8")) == rows


# --- Nome con la data ------------------------------------------------------------------------

LATE = datetime(2026, 12, 18, 23, 30, tzinfo=UTC)


@pytest.mark.criterio("09-C04")
def test_the_dated_file_has_the_day_of_the_declared_zone(repo, out, clock):
    clock.now = LATE
    repo.write_export("example_rome", CSV + 'dated = true\ntimezone = "Europe/Rome"\n')
    repo.write_export("example_utc", CSV + "dated = true\n")

    report = run_exports(repo, out)

    assert [(item.file, item.day) for item in report.exports] == [
        ("example_rome_2026-12-19.csv", date(2026, 12, 19)),
        ("example_utc_2026-12-18.csv", date(2026, 12, 18)),
    ]
    assert sorted(snapshot(out)) == ["example_rome_2026-12-19.csv", "example_utc_2026-12-18.csv"]


@pytest.mark.criterio("09-C04")
def test_the_same_day_replaces_the_file_and_the_next_day_writes_a_new_one(
    repo, exports_bigquery, out, clock
):
    repo.write_export("example_e", CSV + "dated = true\n")
    run_exports(repo, out)
    first = (out / "example_e_2026-12-18.csv").read_bytes()

    program(exports_bigquery, rows=[{"example_id": 9, "example_name": "later"}])
    clock.now += timedelta(hours=2)
    run_exports(repo, out)
    second = (out / "example_e_2026-12-18.csv").read_bytes()

    clock.now += timedelta(days=1)
    run_exports(repo, out)

    assert second != first
    assert snapshot(out) == {
        "example_e_2026-12-18.csv": second,
        "example_e_2026-12-19.csv": second,
    }


@pytest.mark.criterio("09-C04")
def test_the_day_is_the_one_of_the_plan_even_after_midnight(repo, out, clock):
    clock.now = datetime(2026, 12, 18, 23, 59, tzinfo=UTC)
    repo.write_export("example_e", CSV + "dated = true\n")
    resolved = profile_of(repo, out)
    plan = export_run.plan_exports(resolved)

    clock.now += timedelta(minutes=5)
    report = export_run.run_exports(resolved, plan)

    assert report.exports[0].file == "example_e_2026-12-18.csv"
    assert sorted(snapshot(out)) == ["example_e_2026-12-18.csv"]


# --- Cartella, sostituzione e permessi -------------------------------------------------------


@pytest.mark.criterio("09-C12")
def test_a_missing_directory_is_created_with_its_parents(repo, out):
    repo.write_export("example_e", CSV)
    assert not out.parent.exists()

    run_exports(repo, out)

    assert out.is_dir()
    assert (out / "example_e.csv").is_file()


@pytest.mark.criterio("09-C12")
def test_an_empty_plan_writes_nothing_and_creates_nothing(repo, exports_bigquery, out):
    resolved = profile_of(repo, out)
    plan = export_run.plan_exports(resolved)

    report = export_run.run_exports(resolved, plan)

    assert report == ExportReport(out, ())
    assert not out.parent.exists()
    assert exports_bigquery.built == 0


@pytest.mark.criterio("09-C14")
@pytest.mark.skipif(os.name != "posix", reason="POSIX permissions")
def test_a_replaced_file_keeps_its_mode_and_a_new_one_follows_the_umask(repo, out):
    out.mkdir(parents=True)
    existing = out / "example_a.csv"
    existing.write_text("old", encoding="utf-8")
    existing.chmod(0o600)
    repo.write_export("example_a", CSV)
    repo.write_export("example_b", CSV)
    old_umask = os.umask(0o027)
    try:
        run_exports(repo, out)
    finally:
        os.umask(old_umask)

    assert existing.stat().st_mode & 0o777 == 0o600  # noqa: PLR2004
    assert (out / "example_b.csv").stat().st_mode & 0o777 == 0o640  # noqa: PLR2004
    assert existing.read_text(encoding="utf-8") != "old"


@pytest.mark.criterio("09-C14")
def test_the_previous_file_is_there_until_the_new_one_is_complete(repo, out, monkeypatch):
    out.mkdir(parents=True)
    existing = out / "example_e.csv"
    existing.write_bytes(b"previous content")
    repo.write_export("example_e", CSV)
    real = export._WRITERS["csv"]
    seen = {}

    def watching(path, schema, pages):
        count = real(path, schema, pages)
        seen["during"] = existing.read_bytes()
        seen["temporary"] = [p.name for p in out.iterdir() if p.name != existing.name]
        seen["elsewhere"] = path.parent == out and path != existing
        return count

    monkeypatch.setitem(export._WRITERS, "csv", watching)

    run_exports(repo, out)

    assert seen["during"] == b"previous content"
    assert seen["elsewhere"]
    assert all(name.startswith(".") and name.endswith(".tmp") for name in seen["temporary"])
    assert existing.read_bytes() != b"previous content"
    assert sorted(snapshot(out)) == ["example_e.csv"]


@pytest.mark.criterio("09-C13")
def test_other_files_in_the_directory_are_left_alone(repo, out):
    out.mkdir(parents=True)
    (out / "example_old_2026-12-01.csv").write_bytes(b"old day")
    (out / "example_removed.json").write_bytes(b"removed declaration")
    (out / "sub").mkdir()
    (out / "sub" / "note.txt").write_bytes(b"ours")
    before = snapshot(out)
    repo.write_export("example_e", CSV)

    run_exports(repo, out)

    after = snapshot(out)
    assert {name: after[name] for name in before} == before
    assert sorted(set(after) - set(before)) == ["example_e.csv"]


# --- Log -------------------------------------------------------------------------------------


@pytest.mark.criterio("09-C18")
def test_every_export_leaves_an_event_and_the_run_the_counts(repo, exports_bigquery, out):
    repo.write_export("example_a", CSV)
    repo.write_export("example_b", declaration(fmt="json"))
    resolved = profile_of(repo, out)
    plan = export_run.plan_exports(resolved)

    with capture_logs() as events:
        export_run.run_exports(resolved, plan)

    each = [event for event in events if event["event"] == "exports.export"]
    assert [
        {key: event[key] for key in ("export", "format", "outcome", "job_id", "rows")}
        for event in each
    ] == [
        {"export": "example_a", "format": "csv", "outcome": "written", "job_id": "example-job-1"}
        | {"rows": len(ROWS)},
        {"export": "example_b", "format": "json", "outcome": "written", "job_id": "example-job-2"}
        | {"rows": len(ROWS)},
    ]
    assert all(event["bytes_billed"] == BILLED for event in each)
    (done,) = [event for event in events if event["event"] == "exports.done"]
    assert (done["count"], done["written"], done["stopped"]) == (2, 2, None)
    assert done["dataset"] == CUSTOM_DATASET
    assert {"reading.query_done", "export.written"} <= {event["event"] for event in events}
    text = repr(events)
    assert str(out) not in text
    assert "SELECT" not in text
    assert "example_a.csv" not in text


@pytest.mark.criterio("09-C20")
def test_the_report_is_a_frozen_dataclass():
    assert dataclasses.is_dataclass(ExportReport)
    assert ExportReport.__dataclass_params__.frozen
