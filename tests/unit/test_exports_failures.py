# SPDX-License-Identifier: Apache-2.0
"""Esportazioni che falliscono, sessione rifiutata e interruzione (spec 09)."""

from __future__ import annotations

import errno
import os
from decimal import Decimal

import pytest
from bigquery_fakes import column
from exports_helpers import (
    declaration,
    jobs,
    profile_of,
    program,
    run_exports,
    snapshot,
    view_source,
)
from google.api_core import exceptions as api_exceptions
from structlog.testing import capture_logs
from tables_helpers import COLUMNS

from pynteracta_dtm import _files, auth, export, export_run
from pynteracta_dtm.exceptions import AuthenticationError, DtmError, ExportStoppedError
from pynteracta_dtm.export_run import ExportReport

NAMES = ("example_a", "example_b", "example_c")
PREVIOUS = b"previous content"
SECRET = "Example Secret Value"
ROWS = [{"example_id": n, "example_name": SECRET} for n in range(5)]
BILLED = 10_485_760


def source_of(name):
    return f"{name}_source"


def api(kind=api_exceptions.ServiceUnavailable, message="Example reason", reason="backendError"):
    return kind(message, errors=[{"reason": reason, "message": message}])


def over_limit():
    return api(api_exceptions.BadRequest, "limit", "bytesBilledLimitExceeded")


@pytest.fixture
def out(tmp_path):
    """La cartella dei file esportati, con il file che ``example_b`` ha scritto la volta prima."""
    folder = tmp_path / "out"
    folder.mkdir()
    (folder / "example_b.csv").write_bytes(PREVIOUS)
    return folder


@pytest.fixture
def repo(content_repo, exports_bigquery, clock):
    """Tre esportazioni, ognuna con la sua vista d'origine pubblicata."""
    for name in NAMES:
        view_source(content_repo, exports_bigquery, source_of(name), rows=ROWS)
        content_repo.write_export(name, declaration(source_of(name)))
    return content_repo


def fail(client, name="example_b", **values):
    """Programma il fallimento della lettura dell'origine di ``name``, dopo la prova a secco."""
    return program(client, source_of(name), rows=ROWS, **values)


def outcomes(report):
    return [(item.name, item.outcome, item.failure) for item in report.exports]


def temporary_files(folder):
    return [name for name in snapshot(folder) if name.rsplit("/", 1)[-1].startswith(".")]


def stopped(repo, out):
    """Esegue e restituisce l'eccezione con cui il giro si ferma."""
    with pytest.raises(ExportStoppedError) as raised:
        run_exports(repo, out)
    return raised.value


# --- Una fallisce, le altre si scrivono ------------------------------------------------------

BIGQUERY_FAILURES = {
    "job": ({"job_error": api()}, None),
    "result": ({"result_error": api(api_exceptions.InternalServerError)}, "example-job-2"),
    "page": ({"page_error": (1, api()), "page_size": 2}, "example-job-2"),
    "forbidden": ({"result_error": api(api_exceptions.Forbidden)}, "example-job-2"),
}


@pytest.mark.criterio("09-C10")
@pytest.mark.parametrize("case", BIGQUERY_FAILURES)
def test_a_bigquery_error_fails_that_export_and_the_others_are_written(
    repo, exports_bigquery, out, case
):
    values, job_id = BIGQUERY_FAILURES[case]
    fail(exports_bigquery, **values)

    report = run_exports(repo, out)

    assert isinstance(report, ExportReport)
    assert report.stopped is None
    assert outcomes(report) == [
        ("example_a", "written", None),
        ("example_b", "failed", "bigquery"),
        ("example_c", "written", None),
    ]
    failed = report.exports[1]
    assert failed.reason.startswith("BigQuery ")
    assert "Example reason" not in failed.reason
    assert (failed.job_id, failed.rows) == (job_id, None)
    assert snapshot(out)["example_b.csv"] == PREVIOUS
    assert sorted(snapshot(out)) == ["example_a.csv", "example_b.csv", "example_c.csv"]
    assert [call.method for call in exports_bigquery.calls][-1] == "close"
    assert exports_bigquery.forbidden == []


@pytest.mark.criterio("09-C10")
@pytest.mark.parametrize("stage", ["job_error", "result_error"])
def test_a_job_stopped_at_the_limit_fails_with_cost(repo, exports_bigquery, out, stage):
    fail(exports_bigquery, **{stage: over_limit()})

    report = run_exports(repo, out)

    assert outcomes(report) == [
        ("example_a", "written", None),
        ("example_b", "failed", "cost"),
        ("example_c", "written", None),
    ]
    limit = repo.profile().settings.max_bytes_billed
    assert f"the limit of {limit} bytes billed" in report.exports[1].reason
    assert snapshot(out)["example_b.csv"] == PREVIOUS
    assert temporary_files(out) == []


@pytest.mark.criterio("09-C10")
@pytest.mark.criterio("09-C14")
def test_a_disk_error_in_the_middle_fails_with_file(repo, exports_bigquery, out, monkeypatch):
    real = export._WRITERS["csv"]

    def full_disk(path, schema, pages):
        if "example_b" in path.name:
            path.write_text("half a file", encoding="utf-8")
            next(iter(pages))
            raise OSError(errno.ENOSPC, "No space left on device", str(path))
        return real(path, schema, pages)

    monkeypatch.setitem(export._WRITERS, "csv", full_disk)

    report = run_exports(repo, out)

    assert outcomes(report) == [
        ("example_a", "written", None),
        ("example_b", "failed", "file"),
        ("example_c", "written", None),
    ]
    failed = report.exports[1]
    assert failed.reason == "cannot write 'example_b.csv' (OSError)"
    assert (failed.job_id, failed.bytes_billed, failed.rows) == ("example-job-2", BILLED, None)
    assert snapshot(out)["example_b.csv"] == PREVIOUS
    assert temporary_files(out) == []
    assert str(out) not in failed.reason


@pytest.mark.criterio("09-C10")
def test_a_temporary_file_that_cannot_be_created_fails_before_the_job(
    repo, exports_bigquery, out, monkeypatch
):
    real = _files._temporary_file

    def denied(path):
        if path.name == "example_b.csv":
            raise PermissionError(errno.EACCES, "Permission denied", str(path))
        return real(path)

    monkeypatch.setattr(_files, "_temporary_file", denied)

    report = run_exports(repo, out)

    failed = report.exports[1]
    assert (failed.outcome, failed.failure) == ("failed", "file")
    assert failed.reason == "cannot write 'example_b.csv' (PermissionError)"
    assert (failed.job_id, failed.bytes_billed) == (None, None)
    assert [job.target.count("example_b") for job in jobs(exports_bigquery)] == [0, 0]
    assert snapshot(out)["example_b.csv"] == PREVIOUS


@pytest.mark.criterio("09-C10")
def test_a_destination_that_is_a_directory_fails_without_a_job(repo, exports_bigquery, out):
    (out / "example_b.csv").unlink()
    (out / "example_b.csv").mkdir()
    (out / "example_b.csv" / "kept.txt").write_bytes(b"kept")

    report = run_exports(repo, out)

    assert outcomes(report) == [
        ("example_a", "written", None),
        ("example_b", "failed", "file"),
        ("example_c", "written", None),
    ]
    assert report.exports[1].reason == "cannot write 'example_b.csv' (not a file)"
    assert len(jobs(exports_bigquery)) == len(NAMES) - 1
    assert snapshot(out)["example_b.csv/kept.txt"] == b"kept"
    assert temporary_files(out) == []


@pytest.mark.criterio("09-C10")
def test_a_value_that_parquet_cannot_hold_fails_with_format(repo, exports_bigquery, out):
    huge = Decimal("5" + "0" * 38)
    columns = [*COLUMNS, column("example_big", "BIGNUMERIC")]
    rows = [{"example_id": 1, "example_name": SECRET, "example_big": huge}]
    program(exports_bigquery, source_of("example_b"), columns=columns, rows=rows)
    repo.write_export("example_b", declaration(source_of("example_b"), "parquet"))
    (out / "example_b.parquet").write_bytes(PREVIOUS)

    report = run_exports(repo, out)

    assert outcomes(report) == [
        ("example_a", "written", None),
        ("example_b", "failed", "format"),
        ("example_c", "written", None),
    ]
    failed = report.exports[1]
    assert "Parquet" in failed.reason
    assert str(huge) not in failed.reason
    assert SECRET not in failed.reason
    assert failed.job_id == "example-job-2"
    assert snapshot(out)["example_b.parquet"] == PREVIOUS
    assert temporary_files(out) == []


@pytest.mark.criterio("09-C10")
def test_two_failures_are_both_in_the_report(repo, exports_bigquery, out):
    fail(exports_bigquery, "example_a", job_error=over_limit())
    fail(exports_bigquery, "example_b", job_error=api())

    report = run_exports(repo, out)

    assert outcomes(report) == [
        ("example_a", "failed", "cost"),
        ("example_b", "failed", "bigquery"),
        ("example_c", "written", None),
    ]
    assert sorted(snapshot(out)) == ["example_b.csv", "example_c.csv"]


@pytest.mark.criterio("09-C10")
def test_a_network_error_on_every_export_changes_no_file(repo, exports_bigquery, out):
    for name in NAMES:
        fail(exports_bigquery, name, job_error=ConnectionError("Example network reason"))
    before = snapshot(out)

    report = run_exports(repo, out)

    assert [item.failure for item in report.exports] == ["bigquery"] * 3
    assert all("Example network reason" not in item.reason for item in report.exports)
    assert snapshot(out) == before


@pytest.mark.criterio("09-C10")
@pytest.mark.criterio("09-C18")
def test_a_failure_is_logged_without_its_reason(repo, exports_bigquery, out):
    fail(exports_bigquery, result_error=api())
    resolved = profile_of(repo, out)
    plan = export_run.plan_exports(resolved)

    with capture_logs() as events:
        export_run.run_exports(resolved, plan)

    each = [event for event in events if event["event"] == "exports.export"]
    assert [(e["export"], e["outcome"], e["job_id"]) for e in each] == [
        ("example_a", "written", "example-job-1"),
        ("example_b", "failed", "example-job-2"),
        ("example_c", "written", "example-job-3"),
    ]
    (done,) = [event for event in events if event["event"] == "exports.done"]
    assert (done["count"], done["written"], done["failed"], done["stopped"]) == (3, 2, 1, None)
    text = repr(events)
    assert "Example reason" not in text
    assert "BigQuery did not" not in text
    assert str(out) not in text
    assert SECRET not in text


# --- Sessione --------------------------------------------------------------------------------


@pytest.mark.criterio("09-C11")
@pytest.mark.criterio("09-C20")
@pytest.mark.parametrize("stage", ["job_error", "result_error"])
def test_a_refused_session_stops_the_run(repo, exports_bigquery, out, stage):
    fail(exports_bigquery, **{stage: AuthenticationError("Example session refused")})

    error = stopped(repo, out)

    assert isinstance(error, DtmError)
    assert "session" in str(error)
    report = error.report
    assert isinstance(report, ExportReport)
    assert report.stopped == "session"
    assert report.directory == out
    assert outcomes(report) == [
        ("example_a", "written", None),
        ("example_b", "not_attempted", None),
        ("example_c", "not_attempted", None),
    ]
    assert report.exports[1].reason == "the Google session is not valid any more"
    assert report.exports[2].reason is None
    assert all("example_c_source" not in job.target for job in jobs(exports_bigquery))
    assert snapshot(out)["example_b.csv"] == PREVIOUS
    assert sorted(snapshot(out)) == ["example_a.csv", "example_b.csv"]
    assert [call.method for call in exports_bigquery.calls][-1] == "close"


@pytest.mark.criterio("09-C11")
def test_a_refused_session_after_a_failure_still_stops_with_session(repo, exports_bigquery, out):
    fail(exports_bigquery, "example_a", job_error=api())
    fail(exports_bigquery, "example_b", job_error=AuthenticationError("expired"))

    report = stopped(repo, out).report

    assert report.stopped == "session"
    assert outcomes(report) == [
        ("example_a", "failed", "bigquery"),
        ("example_b", "not_attempted", None),
        ("example_c", "not_attempted", None),
    ]


@pytest.mark.criterio("09-C11")
def test_a_session_that_expired_after_the_plan_writes_nothing(
    repo, exports_bigquery, out, monkeypatch
):
    resolved = profile_of(repo, out)
    plan = export_run.plan_exports(resolved)
    before = snapshot(out)

    def expired(_resolved):
        raise AuthenticationError("Example session expired")

    monkeypatch.setattr(auth, "bigquery_client", expired)
    with capture_logs() as events, pytest.raises(ExportStoppedError) as raised:
        export_run.run_exports(resolved, plan)

    report = raised.value.report
    assert report.stopped == "session"
    assert [item.outcome for item in report.exports] == ["not_attempted"] * 3
    assert snapshot(out) == before
    assert jobs(exports_bigquery) == []
    (done,) = [event for event in events if event["event"] == "exports.done"]
    assert (done["not_attempted"], done["stopped"]) == (3, "session")


# --- Interruzione ----------------------------------------------------------------------------


@pytest.mark.criterio("09-C14")
@pytest.mark.parametrize(
    "values",
    [
        {"page_error": (1, KeyboardInterrupt()), "page_size": 2},
        {"job_error": KeyboardInterrupt()},
        {"result_error": KeyboardInterrupt()},
    ],
    ids=["page", "job", "result"],
)
def test_an_interruption_fails_that_export_and_stops(repo, exports_bigquery, out, values):
    fail(exports_bigquery, **values)

    error = stopped(repo, out)

    report = error.report
    assert "interrupted" in str(error)
    assert report.stopped == "interrupted"
    assert outcomes(report) == [
        ("example_a", "written", None),
        ("example_b", "failed", "interrupted"),
        ("example_c", "not_attempted", None),
    ]
    assert report.exports[1].reason == "interrupted while the file was being written"
    assert snapshot(out)["example_b.csv"] == PREVIOUS
    assert sorted(snapshot(out)) == ["example_a.csv", "example_b.csv"]
    assert temporary_files(out) == []
    assert [call.method for call in exports_bigquery.calls][-1] == "close"


# --- Cartella dei file esportati -------------------------------------------------------------


@pytest.mark.criterio("09-C12")
def test_an_export_dir_that_is_a_file_is_an_error_without_jobs(repo, exports_bigquery, tmp_path):
    target = tmp_path / "taken"
    target.write_bytes(b"a file")
    resolved = profile_of(repo, target)
    plan = export_run.plan_exports(resolved)
    built = exports_bigquery.built

    with pytest.raises(OSError, match="taken"):
        export_run.run_exports(resolved, plan)

    assert target.read_bytes() == b"a file"
    assert exports_bigquery.built == built
    assert jobs(exports_bigquery) == []


@pytest.mark.criterio("09-C12")
def test_an_export_dir_under_a_file_cannot_be_created(repo, exports_bigquery, tmp_path):
    (tmp_path / "taken").write_bytes(b"a file")
    resolved = profile_of(repo, tmp_path / "taken" / "out")
    plan = export_run.plan_exports(resolved)

    with pytest.raises(OSError, match="taken"):
        export_run.run_exports(resolved, plan)

    assert jobs(exports_bigquery) == []


@pytest.mark.criterio("09-C12")
@pytest.mark.skipif(not hasattr(os, "geteuid") or os.geteuid() == 0, reason="needs a non-root user")
def test_an_export_dir_that_is_not_writable_is_an_error_without_jobs(repo, exports_bigquery, out):
    resolved = profile_of(repo, out)
    plan = export_run.plan_exports(resolved)
    built = exports_bigquery.built
    before = snapshot(out)
    out.chmod(0o500)
    try:
        with pytest.raises(PermissionError, match="not writable"):
            export_run.run_exports(resolved, plan)
    finally:
        out.chmod(0o700)

    assert exports_bigquery.built == built
    assert jobs(exports_bigquery) == []
    assert snapshot(out) == before
