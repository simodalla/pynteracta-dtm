# SPDX-License-Identifier: Apache-2.0
"""Sole letture su BigQuery, file toccati sul disco, rete e valori finti (spec 09).

Ogni scenario gira dalla CLI: il client finto vieta ogni scrittura, e la cartella temporanea si
fotografa prima e dopo.
"""

from __future__ import annotations

import errno
import importlib.util
import os
import re
import subprocess
import sys
from pathlib import Path

import google_fakes as gf
import pytest
from bigquery_fakes import CUSTOM_DATASET, PROJECT, READ_DATASET, FakeObject
from exports_helpers import (
    READ,
    TABLE,
    declaration,
    dry_runs,
    jobs,
    program,
    snapshot,
    table_source,
    view_source,
)
from google.api_core import exceptions as api_exceptions
from tables_helpers import SOURCE, SOURCE_SQL

from pynteracta_dtm import _session_store, export
from pynteracta_dtm.cli._common import EXIT_BIGQUERY
from pynteracta_dtm.exceptions import AuthenticationError

ROOT = Path(__file__).resolve().parents[2]

OLD_FILES = {
    "example_dated_2026-12-01.csv": b"an older day",
    "example_removed.json": b"a declaration that is gone",
    "example_view.csv": b"the previous export",
    "notes/readme.txt": b"not ours",
}
PLANNED = {
    "example_dated_2026-12-18.csv",
    "example_parquet.parquet",
    "example_table.json",
    "example_view.csv",
    "example_yaml.yaml",
}


def api(kind, reason="backendError"):
    return kind("Example reason", errors=[{"reason": reason, "message": "Example reason"}])


def _bigquery(client, monkeypatch):
    program(client, job_error=api(api_exceptions.ServiceUnavailable))


def _page(client, monkeypatch):
    program(client, page_error=(1, api(api_exceptions.InternalServerError)), page_size=1)


def _cost(client, monkeypatch):
    program(client, result_error=api(api_exceptions.BadRequest, "bytesBilledLimitExceeded"))


def _disk(client, monkeypatch):
    real = export._WRITERS["csv"]

    def full_disk(path, schema, pages):
        if "example_view" in path.name:
            path.write_bytes(b"half")
            raise OSError(errno.ENOSPC, "No space left on device", str(path))
        return real(path, schema, pages)

    monkeypatch.setitem(export._WRITERS, "csv", full_disk)


def _session(client, monkeypatch):
    program(client, TABLE, job_error=AuthenticationError("Example expired"))


def _interrupted(client, monkeypatch):
    program(client, TABLE, page_error=(0, KeyboardInterrupt()))


SCENARIOS = {
    "ok": None,
    "bigquery": _bigquery,
    "page": _page,
    "cost": _cost,
    "disk": _disk,
    "session": _session,
    "interrupted": _interrupted,
}


@pytest.fixture
def out(tmp_path):
    """La cartella dei file esportati, con file che il comando non deve toccare."""
    folder = tmp_path / "out"
    (folder / "notes").mkdir(parents=True)
    for name, content in OLD_FILES.items():
        (folder / name).write_bytes(content)
    return folder


@pytest.fixture
def scene(content_repo, exports_bigquery, clock):
    """Esportazioni di una vista e di una tabella, in ogni formato, più oggetti di altri."""
    view_source(content_repo, exports_bigquery)
    table_source(content_repo, exports_bigquery)
    content_repo.write_export("example_view", declaration())
    content_repo.write_export("example_dated", declaration(dated="true", max_bytes_billed=5_000))
    content_repo.write_export("example_table", declaration(TABLE, "json"))
    content_repo.write_export("example_yaml", declaration(fmt="yaml"))
    content_repo.write_export("example_parquet", declaration(TABLE, "parquet"))
    exports_bigquery.add(CUSTOM_DATASET, "example_other", FakeObject("TABLE"))
    exports_bigquery.add(READ_DATASET, "example_read_t", FakeObject("TABLE"))
    return content_repo


def assert_only_reads(client, before):
    """Solo metadati, prove a secco e job di lettura senza destinazione, tutti con il tetto."""
    assert client.forbidden == []
    assert client.writes == []
    assert set(client.methods()) <= {
        "list_tables",
        "get_table",
        "dry_run",
        "query",
        "result",
        "close",
    }
    reads = {READ.format(SOURCE), READ.format(TABLE)}
    for call in jobs(client):
        assert call.target in reads
        assert call.config.destination is None
        assert call.config.write_disposition is None
        assert call.config.maximum_bytes_billed is not None
    for call in dry_runs(client):
        assert call.target in reads
        assert call.config.maximum_bytes_billed is not None
    assert {name: dict(objects) for name, objects in client.datasets.items()} == before


def assert_only_planned_files(folder, before, outside):
    """Cambiano solo i file del piano, direttamente nella cartella; nessuno è eliminato."""
    after = snapshot(folder)
    assert set(before) <= set(after)
    changed = {name for name in after if after[name] != before.get(name)}
    assert changed <= PLANNED
    assert all("/" not in name for name in changed)
    untouched = set(OLD_FILES) - {"example_view.csv"}
    assert {name: after[name] for name in untouched} == {
        name: OLD_FILES[name] for name in untouched
    }
    assert not [name for name in after if name.rsplit("/", 1)[-1].startswith(".")]
    assert snapshot(folder.parent / "content") == outside


def photograph(client, folder):
    datasets = {name: dict(objects) for name, objects in client.datasets.items()}
    return datasets, snapshot(folder), snapshot(folder.parent / "content")


@pytest.mark.criterio("09-C13")
@pytest.mark.criterio("09-C22")
@pytest.mark.parametrize("scenario", SCENARIOS)
@pytest.mark.parametrize("output", ["table", "json"])
def test_a_run_only_reads_and_only_writes_its_files(  # noqa: PLR0913, PLR0917
    scene, exports_bigquery, out, monkeypatch, scenario, output
):
    if SCENARIOS[scenario] is not None:
        SCENARIOS[scenario](exports_bigquery, monkeypatch)
    datasets, files, content = photograph(exports_bigquery, out)

    result = scene.run("--export-dir", str(out), "export", "run", output=output)

    assert result.exit_code in {0, 1, 4, 5, 6}, result.stderr
    assert_only_reads(exports_bigquery, datasets)
    assert_only_planned_files(out, files, content)
    if scenario == "ok":
        assert result.exit_code == 0
        assert set(snapshot(out)) == PLANNED | set(OLD_FILES) | {"notes"}
        assert len(jobs(exports_bigquery)) == len(PLANNED)
    else:
        assert result.exit_code != 0
        assert snapshot(out)["example_view.csv"] is not None


@pytest.mark.criterio("09-C13")
def test_files_of_removed_or_changed_declarations_stay(scene, exports_bigquery, out, clock):
    run = ("--export-dir", str(out), "export", "run")
    assert scene.run(*run).exit_code == 0
    first = snapshot(out)

    (scene.exports / "example_yaml.toml").unlink()
    scene.write_export("example_table", declaration(TABLE, "csv"))
    scene.write_export("example_view", declaration(dated="true"))
    clock.now = clock.now.replace(day=19)
    assert scene.run(*run).exit_code == 0

    second = snapshot(out)
    assert set(first) <= set(second)
    kept = ("example_yaml.yaml", "example_table.json", "example_view.csv")
    assert all(second[name] == first[name] for name in kept)
    assert set(second) - set(first) == {
        "example_dated_2026-12-19.csv",
        "example_table.csv",
        "example_view_2026-12-19.csv",
    }


@pytest.mark.criterio("09-C13")
@pytest.mark.criterio("09-C22")
@pytest.mark.parametrize(
    "command",
    [["check"], ["run", "--dry-run"], ["run", "example_view", "--dry-run"]],
    ids=" ".join,
)
def test_check_and_dry_run_start_no_job_and_touch_no_file(scene, exports_bigquery, out, command):
    datasets, files, content = photograph(exports_bigquery, out)

    result = scene.run("--export-dir", str(out), "export", *command)

    assert result.exit_code == 0, result.stderr
    assert_only_reads(exports_bigquery, datasets)
    assert jobs(exports_bigquery) == []
    assert set(exports_bigquery.methods()) <= {"list_tables", "get_table", "dry_run", "close"}
    assert snapshot(out) == files
    assert snapshot(out.parent / "content") == content


@pytest.mark.criterio("09-C13")
@pytest.mark.criterio("09-C22")
@pytest.mark.parametrize("problem", ["invalid", "over_limit"])
def test_a_plan_that_cannot_run_starts_no_job_and_touches_no_file(
    scene, exports_bigquery, out, problem
):
    if problem == "invalid":
        scene.write_export("example_bad", declaration("example_missing"))
    else:
        scene.write_export("example_costly", declaration(max_bytes_billed=1))
    datasets, files, _ = photograph(exports_bigquery, out)

    result = scene.run("--export-dir", str(out), "export", "run")

    assert result.exit_code in {6, 7}
    assert_only_reads(exports_bigquery, datasets)
    assert jobs(exports_bigquery) == []
    assert snapshot(out) == files


EXPORT_MODULES = ["_exports.py", "exports.py", "export_run.py", "cli/export.py"]
WRITING = (
    "create_table",
    "update_table",
    "delete_table",
    "insert_rows",
    "load_table",
    "copy_table",
)
DELETING = (".unlink(", ".rmdir(", "rmtree", "os.remove", "os.rmdir")


@pytest.mark.criterio("09-C22")
@pytest.mark.criterio("09-C13")
@pytest.mark.parametrize("module", EXPORT_MODULES)
def test_the_export_modules_name_no_write_and_no_deletion(module):
    text = (ROOT / "src" / "pynteracta_dtm" / module).read_text(encoding="utf-8")

    assert not [name for name in (*WRITING, *DELETING) if name in text]
    assert "destination=" not in text
    assert "write_disposition" not in text


# --- Rete e valori finti ---------------------------------------------------------------------


@pytest.mark.criterio("09-C25")
@pytest.mark.usefixtures("memory_keychain", "google")
@pytest.mark.parametrize("command", [["check"], ["run"]], ids=" ".join)
def test_the_command_without_the_fake_is_stopped_by_the_network_guard(
    content_repo, tmp_path, command
):
    content_repo.write(SOURCE, SOURCE_SQL)
    content_repo.write_export("example_e", declaration())
    _session_store.open_store(content_repo.profile()).save(
        _session_store.StoredSession(refresh_token=gf.REFRESH_TOKEN, email=gf.EMAIL, login_at="t"),
        gf.CLIENT_ID,
        gf.CLIENT_SECRET,
    )

    result = content_repo.run("--export-dir", str(tmp_path / "out"), "export", *command)

    assert result.exit_code == EXIT_BIGQUERY, result.stderr
    assert "NetworkAccessBlocked" in result.stderr
    assert not (tmp_path / "out").exists()


QUOTED_PROJECT = re.compile(r"`([a-z][a-z0-9-]{4,28}[a-z0-9])`?\.`?\w")
DOMAIN = re.compile(r"[\w.+-]+@([\w-]+(?:\.[\w-]+)+)")
PLACE = re.compile(r"\b(?:FROM|JOIN)\s+`?(?:[\w-]+\.)?(\w+)\.\w+")
SPEC_FILES = [
    *sorted((ROOT / "tests" / "unit").glob("test_exports_*.py")),
    ROOT / "tests" / "unit" / "exports_helpers.py",
    ROOT / "tests" / "integration" / "test_exports_live.py",
    ROOT / "docs" / "usage" / "exports.md",
    ROOT / "docs" / "api" / "exports.md",
    # le traduzioni italiane delle pagine (spec 11)
    *sorted((ROOT / "docs").rglob("exports.it.md")),
    ROOT / "src" / "pynteracta_dtm" / "resources" / "guide.md",
    ROOT / "src" / "pynteracta_dtm" / "resources" / "content_agents.md",
]


@pytest.mark.criterio("09-C25")
@pytest.mark.parametrize("path", SPEC_FILES, ids=lambda p: str(p.relative_to(ROOT)))
def test_spec_files_use_only_fake_values(path):
    text = path.read_text(encoding="utf-8")

    # `dataset.object` e `project.dataset.object` sono i segnaposto con cui la guida spiega i nomi.
    placeholders = {"dataset", "project"}
    quoted = set(QUOTED_PROJECT.findall(text)) - placeholders
    assert quoted <= {"example-project", "other-project"}
    assert set(DOMAIN.findall(text)) <= {"example.com"}
    assert set(PLACE.findall(text)) <= {"example_read", "example_custom"}


# --- Test di integrazione che scrive ---------------------------------------------------------


LIVE = ROOT / "tests" / "integration" / "test_exports_live.py"
LIVE_ENV = {
    "DTM_IT_PROFILE": "example",
    "DTM_IT_PROJECT": PROJECT,
    "DTM_IT_READ_DATASET": READ_DATASET,
    "DTM_IT_CUSTOM_DATASET": CUSTOM_DATASET,
    "DTM_IT_CLIENT_ID": "000000000000-example.apps.googleusercontent.com",
}


def run_live(marker, **values):
    """Lancia il solo file dal vivo in un altro processo, con le sole variabili indicate."""
    inherited = {k: v for k, v in os.environ.items() if not k.startswith("DTM_IT_")}
    command = [sys.executable, "-m", "pytest", "-m", marker, str(LIVE)]
    return subprocess.run(
        [*command, "-rs", "--no-cov", "-p", "no:cacheprovider"],
        cwd=ROOT,
        env={**inherited, **LIVE_ENV, **values},
        capture_output=True,
        text=True,
        check=False,
    )


@pytest.mark.criterio("09-C25")
@pytest.mark.parametrize("values", [{}, {"DTM_IT_ALLOW_WRITES": "0"}], ids=["missing", "not-1"])
def test_live_test_is_skipped_without_its_variable(values):
    result = run_live("integration", **values)

    assert result.returncode == 0, result.stdout
    assert "DTM_IT_ALLOW_WRITES=1" in result.stdout
    assert "skipped" in result.stdout
    assert not re.search(r"\d+ (?:passed|failed|error)", result.stdout)


@pytest.mark.criterio("09-C25")
def test_live_test_is_not_in_the_normal_run():
    result = run_live("not integration", DTM_IT_ALLOW_WRITES="1")

    assert result.returncode == pytest.ExitCode.NO_TESTS_COLLECTED, result.stdout


class Leftovers:
    """Il poco di un client che serve alla pulizia: alcuni oggetti ci sono, uno non si elimina."""

    project = PROJECT

    def __init__(self, names, stuck=()):
        self.names, self.stuck, self.deleted = set(names), stuck, []

    def delete_table(self, table, **_):
        self.deleted.append(table.table_id)
        if table.table_id in self.stuck:
            raise api_exceptions.Forbidden("no")
        self.names.discard(table.table_id)


@pytest.mark.criterio("09-C25")
def test_cleanup_of_the_live_test_deletes_only_its_objects():
    spec = importlib.util.spec_from_file_location("exports_live", LIVE)
    assert spec is not None
    assert spec.loader is not None
    live = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(live)
    client = Leftovers({"example_other", "example_t", "example_src", "example_ord"}, {"example_t"})

    left = live.clean(client, CUSTOM_DATASET, ["example_t", "example_src"])

    assert left == 1
    assert client.deleted == ["example_t", "example_src"]
    assert client.names == {"example_other", "example_t", "example_ord"}
