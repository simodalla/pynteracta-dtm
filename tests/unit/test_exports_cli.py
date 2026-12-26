# SPDX-License-Identifier: Apache-2.0
"""I comandi ``export check`` ed ``export run``: uscite, tabelle, JSON e codici (spec 09)."""

from __future__ import annotations

import errno
import json
import os
from decimal import Decimal

import pytest
import requests
from bigquery_fakes import CUSTOM_DATASET, column, table_rows
from exports_helpers import (
    CSV,
    declaration,
    dry_runs,
    jobs,
    program,
    refuse,
    snapshot,
    view_source,
)
from google.api_core import exceptions as api_exceptions
from tables_helpers import COLUMNS, ESTIMATE, ROWS, SOURCE, SOURCE_SQL

from pynteracta_dtm import auth, export
from pynteracta_dtm.cli import export as export_cli
from pynteracta_dtm.cli._common import (
    EXIT_AUTH,
    EXIT_BIGQUERY,
    EXIT_CONFIG,
    EXIT_COST,
    EXIT_GENERIC,
    EXIT_INVALID_VIEWS,
    EXIT_SUCCESS,
    EXIT_USAGE,
)
from pynteracta_dtm.exceptions import AuthenticationError
from pynteracta_dtm.export_run import DeclaredExport, ExportReport

CHECK = ("export", "check")
LIMIT = 500


@pytest.fixture
def repo(content_repo, exports_bigquery, clock):
    view_source(content_repo, exports_bigquery)
    return content_repo


@pytest.fixture
def no_client(monkeypatch):
    """I client chiesti: la lista resta vuota se l'uscita arriva prima della rete."""
    built = []
    monkeypatch.setattr(auth, "bigquery_client", built.append)
    return built


def _without(repo, field):
    """Toglie ``field`` dal primo profilo del file, quello corrente."""
    head, name, rest = repo.config.read_text(encoding="utf-8").partition("[profiles.example]\n")
    lines = rest.split("\n")
    lines.remove(next(line for line in lines if line.startswith(field)))
    repo.config.write_text(head + name + "\n".join(lines), encoding="utf-8")


def named(stdout):
    """Le righe di una tabella che cominciano una voce (le altre continuano una cella)."""
    return [row for row in table_rows(stdout) if row[0]]


# --- export check ----------------------------------------------------------------------------


@pytest.mark.criterio("09-C05")
@pytest.mark.criterio("12-C12")
def test_check_of_valid_declarations_exits_0(repo, exports_bigquery):
    repo.write_export("example_e", CSV)

    result = repo.run(*CHECK)

    assert result.exit_code == EXIT_SUCCESS, result.stderr
    assert table_rows(result.stdout) == [["example_e", "valid", "1000 B", "1.0 GiB", ""]]
    assert result.stderr == ""
    assert jobs(exports_bigquery) == []
    assert exports_bigquery.forbidden == []


@pytest.mark.criterio("09-C05")
def test_check_exits_7_and_shows_every_export(repo, exports_bigquery):
    repo.write_export("example_a", "source = ")
    repo.write_export("example_b", CSV)
    repo.write_export("example_c", declaration("example_missing"))
    repo.write_export("example_d", declaration(fmt="xml"))

    result = repo.run(*CHECK)

    assert result.exit_code == EXIT_INVALID_VIEWS
    assert [row[:2] for row in named(result.stdout)] == [
        ["example_a", "invalid"],
        ["example_b", "valid"],
        ["example_c", "invalid"],
        ["example_d", "invalid"],
    ]
    assert "example_missing" in result.stdout
    assert jobs(exports_bigquery) == []


@pytest.mark.criterio("09-C05")
def test_check_of_a_refused_dry_run_exits_7(repo, exports_bigquery):
    refuse(exports_bigquery)
    repo.write_export("example_e", CSV)

    result = repo.run(*CHECK, output="json")

    assert result.exit_code == EXIT_INVALID_VIEWS
    (item,) = json.loads(result.stdout)["exports"]
    assert (item["name"], item["outcome"]) == ("example_e", "invalid")
    assert item["reason"]


@pytest.mark.criterio("09-C06")
def test_check_of_two_exports_of_the_same_file(repo, exports_bigquery):
    repo.write_export("example_e", CSV + "dated = true\n")
    repo.write_export("example_e_2026-12-18", CSV)

    both = repo.run(*CHECK, output="json")
    alone = repo.run(*CHECK, "example_e", output="json")

    assert both.exit_code == EXIT_INVALID_VIEWS
    first, second = json.loads(both.stdout)["exports"]
    assert (first["outcome"], second["outcome"]) == ("invalid", "invalid")
    assert "'example_e_2026-12-18'" in first["reason"]
    assert "'example_e'" in second["reason"]
    assert alone.exit_code == EXIT_SUCCESS
    assert json.loads(alone.stdout)["exports"][0]["outcome"] == "valid"


@pytest.mark.criterio("09-C19")
def test_check_as_json_is_one_object(repo):
    repo.write_export("example_b", CSV)
    repo.write_export("example_a", "source = ")

    result = repo.run(*CHECK, output="json")

    assert result.exit_code == EXIT_INVALID_VIEWS
    data = json.loads(result.stdout)
    assert list(data) == ["exports"]
    assert [(item["name"], item["outcome"]) for item in data["exports"]] == [
        ("example_a", "invalid"),
        ("example_b", "valid"),
    ]
    assert all(list(item) == ["name", "outcome", "reason", "warnings"] for item in data["exports"])


@pytest.mark.criterio("09-C08")
def test_check_warns_on_stderr_and_exits_0_over_the_limit(repo):
    repo.write_export("example_e", declaration(max_bytes_billed=999_999_999_999_999))

    result = repo.run("--max-bytes-billed", str(LIMIT), *CHECK, output="json")

    assert result.exit_code == EXIT_SUCCESS
    assert "Warning: 'example_e': the estimate (1000 bytes) is over the limit" in result.stderr
    assert "higher than the limit of the profile" in result.stderr
    (item,) = json.loads(result.stdout)["exports"]
    assert item["outcome"] == "valid"
    assert len(item["warnings"]) == 2  # noqa: PLR2004


@pytest.mark.criterio("09-C08")
def test_check_uses_the_lower_declared_limit(repo, exports_bigquery):
    repo.write_export("example_e", declaration(max_bytes_billed=LIMIT))

    result = repo.run(*CHECK)

    assert result.exit_code == EXIT_SUCCESS
    assert named(result.stdout)[0][2:4] == ["1000 B", "500 B"]
    assert [call.config.maximum_bytes_billed for call in dry_runs(exports_bigquery)] == [LIMIT]
    assert "Warning: 'example_e': the estimate" in result.stderr


@pytest.mark.criterio("09-C12")
def test_check_works_without_an_export_dir(repo):
    repo.write_export("example_e", CSV)
    assert repo.profile().settings.export_dir is None

    result = repo.run(*CHECK)

    assert result.exit_code == EXIT_SUCCESS


@pytest.mark.criterio("09-C21")
@pytest.mark.parametrize("state", ["missing", "empty"])
def test_check_without_declarations_exits_0(repo, exports_bigquery, state):
    if state == "empty":
        repo.exports.mkdir()

    table = repo.run(*CHECK)
    as_json = repo.run(*CHECK, output="json")

    assert (table.exit_code, as_json.exit_code) == (EXIT_SUCCESS, EXIT_SUCCESS)
    assert json.loads(as_json.stdout) == {"exports": []}
    assert exports_bigquery.built == 0


@pytest.mark.criterio("09-C21")
def test_check_of_an_unknown_name_exits_2(repo, exports_bigquery):
    repo.write_export("example_e", CSV)

    result = repo.run(*CHECK, "example_x")

    assert result.exit_code == EXIT_USAGE
    assert "example_x" in result.stderr
    assert result.stdout == ""
    assert exports_bigquery.built == 0


@pytest.mark.criterio("09-C21")
@pytest.mark.parametrize("field", ["project", "custom_dataset", "content_dir"])
def test_check_without_a_field_exits_3(repo, no_client, field):
    repo.write_export("example_e", CSV)
    _without(repo, field)

    result = repo.run(*CHECK)

    assert result.exit_code == EXIT_CONFIG
    assert f"'{field}'" in result.stderr
    assert no_client == []


@pytest.mark.criterio("09-C21")
@pytest.mark.parametrize(("fmt", "library"), [("parquet", "pyarrow"), ("yaml", "ruamel.yaml")])
def test_check_without_the_library_of_a_format_exits_3(repo, no_client, no_extra, fmt, library):
    repo.write_export("example_a", CSV)
    repo.write_export("example_b", declaration(fmt=fmt))
    no_extra(library)

    result = repo.run(*CHECK)

    assert result.exit_code == EXIT_CONFIG
    assert f"pip install 'pynteracta-dtm[{fmt}]'" in result.stderr
    assert result.stdout == ""
    assert no_client == []


@pytest.mark.criterio("09-C21")
@pytest.mark.usefixtures("memory_keychain")
def test_check_without_a_session_exits_4(content_repo):
    content_repo.write(SOURCE, SOURCE_SQL)
    content_repo.write_export("example_e", CSV)

    result = content_repo.run(*CHECK)

    assert result.exit_code == EXIT_AUTH, result.stderr
    assert "auth login" in result.stderr
    assert result.stdout == ""


@pytest.mark.criterio("09-C21")
@pytest.mark.parametrize(
    "error",
    [api_exceptions.InternalServerError("no"), requests.ConnectionError("down")],
    ids=["server", "network"],
)
def test_check_with_a_bigquery_error_exits_5(repo, exports_bigquery, error):
    repo.write_export("example_e", CSV)
    exports_bigquery.errors[CUSTOM_DATASET] = error

    result = repo.run(*CHECK, output="json")

    assert result.exit_code == EXIT_BIGQUERY, result.stderr
    assert result.stdout == ""
    assert jobs(exports_bigquery) == []


@pytest.mark.criterio("09-C21")
def test_the_export_group_lists_its_commands(repo):
    result = repo.run("export", "--help")

    assert result.exit_code == EXIT_SUCCESS
    assert "check" in result.stdout
    assert "exports/" in result.stdout


# --- export run ------------------------------------------------------------------------------

RUN = ("export", "run")
NAMES = ("example_a", "example_b", "example_c")
PLAN_COLUMNS = 11
REPORT_COLUMNS = 8
BILLED = 10_485_760


@pytest.fixture
def out(tmp_path):
    """La cartella dei file esportati, che non esiste ancora."""
    return tmp_path / "missing" / "out"


@pytest.fixture
def wide(monkeypatch):
    """Un terminale largo: le tabelle non vanno a capo dentro le celle."""
    monkeypatch.setenv("COLUMNS", "400")


@pytest.fixture
def three(content_repo, exports_bigquery, clock):
    """Tre esportazioni, ognuna con la sua vista d'origine pubblicata."""
    for name in NAMES:
        view_source(content_repo, exports_bigquery, f"{name}_source")
        content_repo.write_export(name, declaration(f"{name}_source"))
    return content_repo


def run(repo, out, *args, **options):
    """Lancia ``export run`` con la cartella dei file esportati data come opzione globale."""
    return repo.run("--export-dir", str(out), *RUN, *args, **options)


def api(kind=api_exceptions.ServiceUnavailable, message="Example reason", reason="backendError"):
    return kind(message, errors=[{"reason": reason, "message": message}])


def over_limit():
    return api(api_exceptions.BadRequest, "limit", "bytesBilledLimitExceeded")


def fail_source(client, name, **values):
    return program(client, f"{name}_source", **values)


def plan_rows(stdout):
    return [row for row in named(stdout) if len(row) == PLAN_COLUMNS]


def report_rows(stdout):
    return [row for row in named(stdout) if len(row) == REPORT_COLUMNS]


# --- Piano e prova ---------------------------------------------------------------------------


@pytest.mark.criterio("09-C15")
@pytest.mark.criterio("12-C12")
@pytest.mark.usefixtures("wide")
def test_dry_run_shows_the_plan_and_touches_nothing(repo, exports_bigquery, out, tmp_path):
    repo.write_export("example_a", CSV)
    repo.write_export("example_b", declaration(fmt="json", dated="true", max_bytes_billed=LIMIT))
    before = snapshot(tmp_path)

    result = run(repo, out, "--dry-run")

    assert result.exit_code == EXIT_COST, result.stderr
    reason = f"the estimate is over the limit of {LIMIT} bytes"
    first, second = plan_rows(result.stdout)
    assert first[:6] == ["1", "example_a", SOURCE, "view", "csv", "example_a.csv"]
    assert first[6:] == ["", "write", "1000 B", "1.0 GiB", ""]
    assert second[:6] == ["2", "example_b", SOURCE, "view", "json", "example_b_2026-12-18.json"]
    assert second[6:] == ["2026-12-18", "over_limit", "1000 B", "500 B", reason]
    assert str(out) in result.stdout
    assert "Warning: 'example_b': the estimate (1000 bytes) is over the limit" in result.stderr
    assert report_rows(result.stdout) == []
    assert {call.method for call in exports_bigquery.calls} <= {
        "list_tables",
        "get_table",
        "dry_run",
        "close",
    }
    assert snapshot(tmp_path) == before
    assert not out.parent.exists()


@pytest.mark.criterio("09-C15")
@pytest.mark.parametrize(
    ("problem", "code"),
    [(None, EXIT_SUCCESS), ("invalid", EXIT_INVALID_VIEWS), ("over_limit", EXIT_COST)],
)
def test_dry_run_exits_0_7_or_6(repo, exports_bigquery, out, problem, code):
    repo.write_export("example_a", CSV)
    options = []
    if problem == "invalid":
        repo.write_export("example_b", "source = ")
    elif problem == "over_limit":
        options = ["--max-bytes-billed", str(ESTIMATE - 1)]

    result = repo.run(*options, "--export-dir", str(out), *RUN, "--dry-run", output="json")

    assert result.exit_code == code, result.stderr
    data = json.loads(result.stdout)
    assert list(data) == ["directory", "exports"]
    assert data["directory"] == str(out)
    assert all(item["outcome"] is None for item in data["exports"])
    assert jobs(exports_bigquery) == []
    assert not out.parent.exists()


@pytest.mark.criterio("09-C07")
def test_a_source_that_differs_from_the_repository_warns_and_is_exported(
    repo, exports_bigquery, out
):
    repo.write(SOURCE, SOURCE_SQL + "-- changed in the repository\n")
    repo.write_export("example_e", CSV)

    result = run(repo, out)
    checked = repo.run(*CHECK)

    assert result.exit_code == EXIT_SUCCESS, result.stderr
    assert f"Warning: 'example_e': the source view '{SOURCE}'" in result.stderr
    assert "views diff" in result.stderr
    assert (out / "example_e.csv").is_file()
    assert checked.exit_code == EXIT_SUCCESS
    assert "Warning" not in checked.stderr


# --- Nessuna conferma ------------------------------------------------------------------------


@pytest.mark.criterio("09-C16")
@pytest.mark.parametrize(
    ("output", "terminal"),
    [("table", True), ("table", False), ("json", True), ("json", False)],
)
def test_run_asks_nothing_with_or_without_a_terminal(repo, exports_bigquery, out, output, terminal):
    repo.write_export("example_e", CSV)

    result = run(repo, out, output=output, terminal=terminal, answer="")

    assert result.exit_code == EXIT_SUCCESS, result.stderr
    assert (out / "example_e.csv").is_file()
    assert "?" not in result.stderr
    assert len(jobs(exports_bigquery)) == 1


@pytest.mark.criterio("09-C16")
def test_there_is_no_yes_option(repo, no_client, out):
    repo.write_export("example_e", CSV)

    result = run(repo, out, "--yes")
    shown = repo.run(*RUN, "--help")

    assert result.exit_code == EXIT_USAGE
    assert no_client == []
    assert not out.parent.exists()
    assert "--yes" not in shown.stdout
    assert "--dry-run" in shown.stdout


@pytest.mark.criterio("09-C16")
@pytest.mark.parametrize("state", ["missing", "empty"])
@pytest.mark.parametrize("output", ["table", "json"])
def test_no_declarations_says_so_and_exits_0(repo, exports_bigquery, out, state, output):
    if state == "empty":
        repo.exports.mkdir()

    result = run(repo, out, output=output)

    assert result.exit_code == EXIT_SUCCESS, result.stderr
    assert "No export is declared in exports/: nothing to do." in result.stderr
    assert exports_bigquery.built == 0
    assert not out.parent.exists()
    if output == "json":
        assert json.loads(result.stdout) == {"directory": str(out), "exports": []}


# --- Piano non eseguibile --------------------------------------------------------------------


@pytest.mark.criterio("09-C09")
@pytest.mark.criterio("09-C08")
@pytest.mark.parametrize(
    "case",
    [
        ({"invalid", "over_limit"}, EXIT_INVALID_VIEWS, "at least one export is not valid"),
        ({"over_limit"}, EXIT_COST, "at least one export would process more bytes"),
    ],
    ids=["invalid-and-over-limit", "over-limit"],
)
def test_a_plan_that_cannot_run_exits_7_then_6(repo, exports_bigquery, out, case):
    problems, code, message = case
    repo.write_export("example_c", declaration(max_bytes_billed=ESTIMATE - 1))
    repo.write_export("example_d", CSV)
    if "invalid" in problems:
        repo.write_export("example_a", "source = ")
        repo.write_export("example_b", declaration("example_missing"))

    result = run(repo, out, output="json")

    assert result.exit_code == code
    data = json.loads(result.stdout)
    assert list(data) == ["directory", "exports"]
    assert {item["action"] for item in data["exports"]} == problems | {"write"}
    assert all(item["reason"] for item in data["exports"] if item["action"] != "write")
    assert f"Nothing was exported: {message}" in result.stderr
    assert jobs(exports_bigquery) == []
    assert not out.parent.exists()


@pytest.mark.criterio("09-C09")
@pytest.mark.usefixtures("wide")
def test_the_table_shows_every_problem_of_the_plan(repo, exports_bigquery, out):
    repo.write_export("example_a", "source = ")
    repo.write_export("example_b", declaration(max_bytes_billed=ESTIMATE - 1))
    repo.write_export("example_c", CSV)

    result = run(repo, out)

    assert result.exit_code == EXIT_INVALID_VIEWS
    assert [(row[1], row[7]) for row in plan_rows(result.stdout)] == [
        ("example_a", "invalid"),
        ("example_b", "over_limit"),
        ("example_c", "write"),
    ]
    assert report_rows(result.stdout) == []
    assert not out.parent.exists()


@pytest.mark.criterio("09-C09")
def test_naming_only_the_good_exports_writes_them(repo, exports_bigquery, out):
    repo.write_export("example_a", "source = ")
    repo.write_export("example_b", declaration(max_bytes_billed=ESTIMATE - 1))
    repo.write_export("example_c", CSV)
    repo.write_export("example_d", declaration(fmt="json"))

    result = run(repo, out, "example_d", "example_c", output="json")

    assert result.exit_code == EXIT_SUCCESS, result.stderr
    data = json.loads(result.stdout)
    assert [(item["name"], item["outcome"]) for item in data["exports"]] == [
        ("example_c", "written"),
        ("example_d", "written"),
    ]
    assert sorted(snapshot(out)) == ["example_c.csv", "example_d.json"]


# --- Resoconto e codici ----------------------------------------------------------------------


@pytest.mark.criterio("09-C01")
@pytest.mark.criterio("09-C19")
@pytest.mark.usefixtures("wide")
def test_the_table_shows_the_plan_and_then_the_report(three, exports_bigquery, out):
    result = run(three, out)

    assert result.exit_code == EXIT_SUCCESS, result.stderr
    assert [row[1] for row in plan_rows(result.stdout)] == list(NAMES)
    rows = len(ROWS)
    assert report_rows(result.stdout) == [
        [str(n), name, "written", f"{name}.csv", str(rows), "10.0 MiB", f"example-job-{n}", ""]
        for n, name in enumerate(NAMES, 1)
    ]
    assert result.stdout.index("Action") < result.stdout.index("Outcome")
    assert result.stderr == ""
    assert sorted(snapshot(out)) == [f"{name}.csv" for name in NAMES]


@pytest.mark.criterio("09-C19")
def test_json_after_a_run_is_only_the_report(three, exports_bigquery, out):
    result = run(three, out, output="json")

    assert result.exit_code == EXIT_SUCCESS, result.stderr
    data = json.loads(result.stdout)
    assert list(data) == ["directory", "exports", "stopped"]
    assert (data["directory"], data["stopped"]) == (str(out), None)
    assert [(item["name"], item["outcome"], item["rows"]) for item in data["exports"]] == [
        (name, "written", len(ROWS)) for name in NAMES
    ]


FAILURES = {
    "bigquery-job": ({"job_error": api(api_exceptions.BadRequest)}, EXIT_BIGQUERY),
    "bigquery-page": ({"page_error": (1, api()), "page_size": 1}, EXIT_BIGQUERY),
    "cost": ({"job_error": over_limit()}, EXIT_COST),
}


@pytest.mark.criterio("09-C10")
@pytest.mark.parametrize("case", FAILURES)
def test_a_failed_export_gives_its_code_after_the_report(three, exports_bigquery, out, case):
    values, code = FAILURES[case]
    fail_source(exports_bigquery, "example_b", **values)
    out.mkdir(parents=True)
    (out / "example_b.csv").write_bytes(b"previous")

    result = run(three, out, output="json")

    assert result.exit_code == code, result.stderr
    data = json.loads(result.stdout)
    assert [item["outcome"] for item in data["exports"]] == ["written", "failed", "written"]
    assert data["exports"][1]["reason"]
    assert "1 of 3 exports failed" in result.stderr
    assert snapshot(out)["example_b.csv"] == b"previous"
    assert sorted(snapshot(out)) == [f"{name}.csv" for name in NAMES]


@pytest.mark.criterio("09-C10")
@pytest.mark.usefixtures("wide")
def test_a_destination_that_is_a_directory_exits_1(three, exports_bigquery, out):
    (out / "example_b.csv").mkdir(parents=True)

    result = run(three, out)

    assert result.exit_code == EXIT_GENERIC, result.stderr
    assert [row[1:3] for row in report_rows(result.stdout)] == [
        ["example_a", "written"],
        ["example_b", "failed"],
        ["example_c", "written"],
    ]
    assert "cannot write 'example_b.csv' (not a file)" in result.stdout
    assert "1 of 3 exports failed" in result.stderr


@pytest.mark.criterio("09-C10")
def test_a_disk_error_exits_1(three, exports_bigquery, out, monkeypatch):
    real = export._WRITERS["csv"]

    def full_disk(path, schema, pages):
        if "example_b" in path.name:
            raise OSError(errno.ENOSPC, "No space left on device", str(path))
        return real(path, schema, pages)

    monkeypatch.setitem(export._WRITERS, "csv", full_disk)

    result = run(three, out, output="json")

    assert result.exit_code == EXIT_GENERIC, result.stderr
    failed = json.loads(result.stdout)["exports"][1]
    assert (failed["outcome"], failed["reason"]) == (
        "failed",
        "cannot write 'example_b.csv' (OSError)",
    )
    assert sorted(snapshot(out)) == ["example_a.csv", "example_c.csv"]


@pytest.mark.criterio("09-C10")
def test_a_value_that_parquet_cannot_hold_exits_2(three, exports_bigquery, out):
    columns = [*COLUMNS, column("example_big", "BIGNUMERIC")]
    rows = [{"example_id": 1, "example_name": "x", "example_big": Decimal("5" + "0" * 38)}]
    fail_source(exports_bigquery, "example_b", columns=columns, rows=rows)
    three.write_export("example_b", declaration("example_b_source", "parquet"))

    result = run(three, out, output="json")

    assert result.exit_code == EXIT_USAGE, result.stderr
    data = json.loads(result.stdout)
    assert [item["outcome"] for item in data["exports"]] == ["written", "failed", "written"]
    assert "Parquet" in data["exports"][1]["reason"]
    assert sorted(snapshot(out)) == ["example_a.csv", "example_c.csv"]


@pytest.mark.criterio("09-C10")
@pytest.mark.parametrize(
    "case",
    [
        ({"job_error": over_limit()}, {"job_error": api()}, EXIT_COST),
        ({"job_error": api()}, {"job_error": over_limit()}, EXIT_BIGQUERY),
    ],
    ids=["cost-first", "bigquery-first"],
)
def test_with_two_failures_the_first_by_name_gives_the_code(three, exports_bigquery, out, case):
    first, second, code = case
    fail_source(exports_bigquery, "example_a", **first)
    fail_source(exports_bigquery, "example_c", **second)

    result = run(three, out)

    assert result.exit_code == code, result.stderr
    assert "2 of 3 exports failed" in result.stderr
    assert sorted(snapshot(out)) == ["example_b.csv"]


def report_of(stopped, *failures):
    items = tuple(
        DeclaredExport(
            f"example_{n}",
            SOURCE,
            "view",
            "csv",
            f"example_{n}.csv",
            None,
            "write",
            outcome="written" if failure is None else "failed",
            failure=failure,
        )
        for n, failure in enumerate(failures)
    )
    return ExportReport(None, items, stopped)


@pytest.mark.criterio("09-C10")
@pytest.mark.criterio("09-C11")
@pytest.mark.parametrize(
    ("stopped", "failures", "code"),
    [
        (None, (None, None), EXIT_SUCCESS),
        (None, (None, "bigquery"), EXIT_BIGQUERY),
        (None, ("cost", "bigquery"), EXIT_COST),
        (None, ("file", "format"), EXIT_GENERIC),
        (None, ("format", "file"), EXIT_USAGE),
        ("interrupted", (None, "interrupted"), EXIT_GENERIC),
        ("interrupted", ("bigquery", "interrupted"), EXIT_BIGQUERY),
        ("session", (None, None), EXIT_AUTH),
        ("session", ("bigquery", None), EXIT_AUTH),
    ],
)
def test_the_exit_code_after_the_run(stopped, failures, code):
    assert export_cli._run_code(report_of(stopped, *failures)) == code


@pytest.mark.criterio("09-C11")
@pytest.mark.parametrize("output", ["table", "json"])
def test_a_refused_session_exits_4_with_the_report(three, exports_bigquery, out, output):
    fail_source(exports_bigquery, "example_b", job_error=AuthenticationError("Example expired"))

    result = run(three, out, output=output)

    assert result.exit_code == EXIT_AUTH, result.stderr
    assert "the Google session is not valid any more" in result.stderr
    assert "auth login" in result.stderr
    assert "Example expired" not in result.stderr + result.stdout
    assert sorted(snapshot(out)) == ["example_a.csv"]
    if output == "json":
        data = json.loads(result.stdout)
        assert data["stopped"] == "session"
        assert [item["outcome"] for item in data["exports"]] == [
            "written",
            "not_attempted",
            "not_attempted",
        ]
    else:
        assert result.stdout.count("not_attempted") == len(NAMES) - 1


@pytest.mark.criterio("09-C11")
def test_a_refused_session_after_another_failure_still_exits_4(three, exports_bigquery, out):
    fail_source(exports_bigquery, "example_a", job_error=api())
    fail_source(exports_bigquery, "example_b", job_error=AuthenticationError("expired"))

    result = run(three, out, output="json")

    assert result.exit_code == EXIT_AUTH
    data = json.loads(result.stdout)
    assert [item["outcome"] for item in data["exports"]] == [
        "failed",
        "not_attempted",
        "not_attempted",
    ]
    assert snapshot(out) == {}


@pytest.mark.criterio("09-C14")
def test_an_interruption_shows_the_report_and_exits_1(three, exports_bigquery, out):
    fail_source(exports_bigquery, "example_b", page_error=(0, KeyboardInterrupt()))

    result = run(three, out, output="json")

    assert result.exit_code == EXIT_GENERIC, result.stderr
    data = json.loads(result.stdout)
    assert data["stopped"] == "interrupted"
    assert [item["outcome"] for item in data["exports"]] == ["written", "failed", "not_attempted"]
    assert "interrupted" in result.stderr
    assert sorted(snapshot(out)) == ["example_a.csv"]


# --- Cartella dei file esportati -------------------------------------------------------------


@pytest.mark.criterio("09-C12")
@pytest.mark.parametrize("options", [(), ("--dry-run",)], ids=["run", "dry-run"])
def test_run_without_an_export_dir_exits_3(repo, no_client, options):
    repo.write_export("example_e", CSV)

    result = repo.run(*RUN, *options)

    assert result.exit_code == EXIT_CONFIG
    assert "export_dir" in result.stderr
    assert result.stdout == ""
    assert no_client == []


@pytest.mark.criterio("09-C12")
def test_a_missing_export_dir_is_created_with_its_parents(repo, out):
    repo.write_export("example_e", CSV)
    assert not out.parent.exists()

    result = run(repo, out)

    assert result.exit_code == EXIT_SUCCESS, result.stderr
    assert (out / "example_e.csv").is_file()


@pytest.mark.criterio("09-C12")
def test_the_export_dir_also_comes_from_the_environment(repo, out, monkeypatch):
    repo.write_export("example_e", CSV)
    monkeypatch.setenv("PYNTERACTA_DTM_EXPORT_DIR", str(out))

    result = repo.run(*RUN)

    assert result.exit_code == EXIT_SUCCESS, result.stderr
    assert (out / "example_e.csv").is_file()


@pytest.mark.criterio("09-C12")
@pytest.mark.parametrize("output", ["table", "json"])
def test_an_export_dir_that_is_a_file_exits_1_without_jobs(
    repo, exports_bigquery, tmp_path, output
):
    repo.write_export("example_e", CSV)
    taken = tmp_path / "taken"
    taken.write_bytes(b"a file")

    result = run(repo, taken, output=output)

    assert result.exit_code == EXIT_GENERIC, result.stderr
    assert "cannot write" in result.stderr
    assert "(FileExistsError)" in result.stderr
    assert jobs(exports_bigquery) == []
    assert taken.read_bytes() == b"a file"
    if output == "json":
        assert result.stdout == ""


@pytest.mark.criterio("09-C12")
@pytest.mark.skipif(not hasattr(os, "geteuid") or os.geteuid() == 0, reason="needs a non-root user")
def test_an_export_dir_that_is_not_writable_exits_1_without_jobs(repo, exports_bigquery, tmp_path):
    repo.write_export("example_e", CSV)
    folder = tmp_path / "locked"
    folder.mkdir()
    folder.chmod(0o500)
    try:
        result = run(repo, folder)
    finally:
        folder.chmod(0o700)

    assert result.exit_code == EXIT_GENERIC, result.stderr
    assert "(PermissionError)" in result.stderr
    assert jobs(exports_bigquery) == []
    assert snapshot(folder) == {}


# --- Errori prima di cominciare --------------------------------------------------------------


@pytest.mark.criterio("09-C21")
@pytest.mark.parametrize("field", ["project", "custom_dataset", "content_dir"])
def test_run_without_a_field_exits_3(repo, no_client, out, field):
    repo.write_export("example_e", CSV)
    _without(repo, field)

    result = run(repo, out)

    assert result.exit_code == EXIT_CONFIG
    assert f"'{field}'" in result.stderr
    assert no_client == []
    assert not out.parent.exists()


@pytest.mark.criterio("09-C21")
def test_run_without_the_library_of_a_format_exits_3(repo, no_client, no_extra, out):
    repo.write_export("example_a", CSV)
    repo.write_export("example_b", declaration(fmt="parquet"))
    no_extra("pyarrow")

    result = run(repo, out)

    assert result.exit_code == EXIT_CONFIG
    assert "pip install 'pynteracta-dtm[parquet]'" in result.stderr
    assert result.stdout == ""
    assert no_client == []
    assert not out.parent.exists()


@pytest.mark.criterio("09-C21")
def test_only_the_libraries_of_the_exports_considered_count(repo, exports_bigquery, no_extra, out):
    repo.write_export("example_a", CSV)
    repo.write_export("example_b", declaration(fmt="parquet"))
    no_extra("pyarrow")

    result = run(repo, out, "example_a")

    assert result.exit_code == EXIT_SUCCESS, result.stderr
    assert sorted(snapshot(out)) == ["example_a.csv"]


@pytest.mark.criterio("09-C21")
@pytest.mark.usefixtures("memory_keychain")
def test_run_without_a_session_exits_4(content_repo, out):
    content_repo.write(SOURCE, SOURCE_SQL)
    content_repo.write_export("example_e", CSV)

    result = run(content_repo, out)

    assert result.exit_code == EXIT_AUTH, result.stderr
    assert "auth login" in result.stderr
    assert result.stdout == ""
    assert not out.parent.exists()


@pytest.mark.criterio("09-C21")
def test_run_with_a_bigquery_error_in_the_plan_exits_5(repo, exports_bigquery, out):
    repo.write_export("example_e", CSV)
    exports_bigquery.errors[CUSTOM_DATASET] = requests.ConnectionError("down")

    result = run(repo, out, output="json")

    assert result.exit_code == EXIT_BIGQUERY
    assert result.stdout == ""
    assert jobs(exports_bigquery) == []
    assert not out.parent.exists()


@pytest.mark.criterio("09-C21")
def test_run_of_an_unknown_name_exits_2(repo, exports_bigquery, out):
    repo.write_export("example_e", CSV)

    result = run(repo, out, "example_x")

    assert result.exit_code == EXIT_USAGE
    assert "example_x" in result.stderr
    assert exports_bigquery.built == 0
    assert not out.parent.exists()


# --- Byte leggibili (spec 12) ----------------------------------------------------------------


@pytest.mark.criterio("12-C12")
@pytest.mark.usefixtures("wide")
def test_billed_bytes_have_a_unit_in_the_report_and_are_an_integer_in_json(repo, out):
    repo.write_export("example_e", CSV)

    shown = run(repo, out)
    as_json = run(repo, out, output="json")

    ((*_, billed, _job, _reason),) = report_rows(shown.stdout)
    assert billed == "10.0 MiB"
    assert json.loads(as_json.stdout)["exports"][0]["bytes_billed"] == BILLED
