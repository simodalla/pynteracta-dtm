# SPDX-License-Identifier: Apache-2.0
"""Scritture ammesse di ``views deploy``, rete e valori finti (spec 07).

I primi test fissano il client BigQuery finto che scrive viste: accetta solo ciò che lo strumento
può fare.
"""

from __future__ import annotations

import ast
import importlib.util
import os
import re
import subprocess
import sys
from pathlib import Path

import google_fakes as gf
import pytest
from bigquery_fakes import (
    CUSTOM_DATASET,
    FORBIDDEN_METHODS,
    PROJECT,
    READ_DATASET,
    FakeObject,
    FakeQuery,
    column,
)
from bigquery_fakes import ForbiddenCall as Forbidden
from google.api_core import exceptions as api_exceptions
from google.cloud.bigquery import DatasetReference, QueryJobConfig, Table, TableReference

from pynteracta_dtm import _session_store, _views
from pynteracta_dtm.cli._common import EXIT_BIGQUERY, EXIT_SUCCESS
from pynteracta_dtm.config import DEFAULT_MAX_BYTES_BILLED

ROOT = Path(__file__).resolve().parents[2]
DATASET = DatasetReference(PROJECT, CUSTOM_DATASET)
DRY = QueryJobConfig(dry_run=True)
SQL = "SELECT 1 AS example_n"


def table(name, dataset=CUSTOM_DATASET, sql=SQL):
    found = Table(TableReference(DatasetReference(PROJECT, dataset), name))
    if sql is not None:
        found.view_query = sql
    return found


def read(client, name):
    return client.get_table(TableReference(DATASET, name))


# --- Client finto ----------------------------------------------------------------------------


@pytest.mark.criterio("07-C18")
def test_fake_creates_a_view_and_never_replaces_one(deploy_bigquery):
    new = table("example_a")
    new.description = "Example"
    new.labels = {"example": "x"}

    deploy_bigquery.create_table(new, retry=None, timeout=1)

    found = read(deploy_bigquery, "example_a")
    assert (found.view_query, found.description, found.labels) == (SQL, "Example", {"example": "x"})
    assert found.etag
    with pytest.raises(api_exceptions.Conflict):
        deploy_bigquery.create_table(new, retry=None, timeout=1)
    # Anche la scrittura rifiutata è registrata.
    sent = [("create_table", "example_a")] * 2
    assert [(w.method, w.name) for w in deploy_bigquery.writes] == sent
    assert deploy_bigquery.writes[0].retry is None


@pytest.mark.criterio("07-C18")
def test_fake_updates_only_the_named_fields_of_the_version_read(deploy_bigquery):
    labels = {"example": "x"}
    deploy_bigquery.add(
        CUSTOM_DATASET, "example_a", FakeObject(view_query=SQL, description="Old", labels=labels)
    )
    stale = read(deploy_bigquery, "example_a")
    stale.view_query, stale.description = "SELECT 2", "Ignored"
    stale.labels = {**stale.labels, "other": "y"}

    deploy_bigquery.update_table(stale, ["view_query", "labels"], retry=None, timeout=1)

    found = read(deploy_bigquery, "example_a")
    assert (found.view_query, found.description) == ("SELECT 2", "Old")
    assert found.labels == {"example": "x", "other": "y"}
    assert found.etag != stale.etag
    with pytest.raises(api_exceptions.PreconditionFailed):
        deploy_bigquery.update_table(stale, ["view_query"], retry=None, timeout=1)
    with pytest.raises(api_exceptions.NotFound):
        deploy_bigquery.update_table(table("missing"), ["view_query"], retry=None, timeout=1)


@pytest.mark.criterio("07-C18")
@pytest.mark.parametrize(
    "target",
    [table("example_a", READ_DATASET), table("example_a", sql=None)],
    ids=["read-dataset", "table"],
)
def test_fake_forbids_other_writes(deploy_bigquery, target):
    deploy_bigquery.add(CUSTOM_DATASET, "example_t", FakeObject(type="TABLE"))

    with pytest.raises(Forbidden):
        deploy_bigquery.create_table(target, retry=None)
    with pytest.raises(Forbidden):
        deploy_bigquery.create_table(table("example_b"), exists_ok=True, retry=None)
    with pytest.raises(Forbidden):
        deploy_bigquery.update_table(table("example_t"), ["view_query"], retry=None)
    with pytest.raises(Forbidden):
        deploy_bigquery.update_table(table("example_a"), ["expires"], retry=None)
    with pytest.raises(Forbidden):
        deploy_bigquery.query(SQL)
    for method in ("delete_table", "insert_rows", "copy_table", "update_dataset"):
        with pytest.raises(Forbidden):
            getattr(deploy_bigquery, method)("example")
    assert deploy_bigquery.writes == []


@pytest.mark.criterio("07-C18")
@pytest.mark.parametrize("applied", [True, False])
def test_fake_write_errors_say_if_the_write_happened(deploy_bigquery, applied):
    deploy_bigquery.write_errors["example_a"] = (ConnectionError("down"), applied)

    with pytest.raises(ConnectionError):
        deploy_bigquery.create_table(table("example_a"), retry=None)

    assert ("example_a" in deploy_bigquery.datasets[CUSTOM_DATASET]) == applied
    assert len(deploy_bigquery.writes) == 1


@pytest.mark.criterio("07-C07")
def test_fake_dry_runs_can_change_after_a_write(deploy_bigquery):
    deploy_bigquery.dry_runs["example_b"] = FakeQuery(dry_run_error=api_exceptions.BadRequest("x"))
    after = FakeQuery(columns=[column("example_n", "INTEGER")])
    deploy_bigquery.dry_runs_after["example_b"] = {"example_b": after}

    with pytest.raises(api_exceptions.BadRequest):
        deploy_bigquery.query("SELECT 1 FROM example_b", job_config=DRY)
    deploy_bigquery.create_table(table("example_b"), retry=None)
    job = deploy_bigquery.query("SELECT 1 FROM example_b", job_config=DRY)

    assert [field.name for field in job.schema] == ["example_n"]


@pytest.mark.criterio("13-C06")
def test_fake_computes_the_columns_again_when_the_sql_text_changes(deploy_bigquery):
    deploy_bigquery.add(
        CUSTOM_DATASET, "example_a", FakeObject(view_query=SQL, columns=[column("example_old")])
    )
    deploy_bigquery.query_result = FakeQuery(columns=[column("example_new")])
    found = read(deploy_bigquery, "example_a")
    found.view_query = f"{SQL} "

    deploy_bigquery.update_table(found, ["view_query"], retry=None, timeout=1)

    changed = read(deploy_bigquery, "example_a")
    assert changed.view_query == f"{SQL} "
    assert [item.name for item in changed.schema] == ["example_new"]


def stale(client, name="example_a"):
    """Una vista con le colonne vecchie, mentre la prova a secco dà quelle nuove."""
    client.add(CUSTOM_DATASET, name, FakeObject(view_query=SQL, columns=[column("example_old")]))
    client.query_result = FakeQuery(columns=[column("example_new")])
    return read(client, name)


def columns(client, name="example_a"):
    return [item.name for item in read(client, name).schema]


@pytest.mark.criterio("13-C06")
def test_fake_keeps_the_columns_when_the_sql_text_is_the_same(deploy_bigquery):
    found = stale(deploy_bigquery)
    found.view_query, found.description = SQL, "Example"

    deploy_bigquery.update_table(found, ["view_query", "description", "labels"], retry=None)

    assert columns(deploy_bigquery) == ["example_old"]
    assert read(deploy_bigquery, "example_a").description == "Example"


@pytest.mark.criterio("13-C11")
def test_fake_can_keep_the_columns_of_a_view(deploy_bigquery):
    deploy_bigquery.keeps_columns.add("example_a")
    found = stale(deploy_bigquery)
    other = stale(deploy_bigquery, "example_b")
    found.view_query = other.view_query = f"{SQL} "

    deploy_bigquery.update_table(found, ["view_query"], retry=None)
    deploy_bigquery.update_table(other, ["view_query"], retry=None)

    assert read(deploy_bigquery, "example_a").view_query == f"{SQL} "
    assert columns(deploy_bigquery) == ["example_old"]
    assert columns(deploy_bigquery, "example_b") == ["example_new"]


@pytest.mark.criterio("13-C20")
def test_fake_read_errors_start_after_the_write_of_the_view(deploy_bigquery):
    deploy_bigquery.read_errors_after["example_a"] = api_exceptions.ServiceUnavailable("down")
    found = stale(deploy_bigquery)
    other = stale(deploy_bigquery, "example_b")
    other.view_query = found.view_query = f"{SQL} "

    deploy_bigquery.update_table(other, ["view_query"], retry=None)
    assert columns(deploy_bigquery) == ["example_old"]
    deploy_bigquery.update_table(found, ["view_query"], retry=None)

    with pytest.raises(api_exceptions.ServiceUnavailable):
        read(deploy_bigquery, "example_a")
    assert columns(deploy_bigquery, "example_b") == ["example_new"]


@pytest.mark.criterio("13-C21")
@pytest.mark.parametrize("field", ["schema", "expires", "friendly_name", "view_use_legacy_sql"])
def test_fake_still_refuses_every_other_field(deploy_bigquery, field):
    found = stale(deploy_bigquery)

    with pytest.raises(Forbidden):
        deploy_bigquery.update_table(found, ["view_query", field], retry=None)

    assert deploy_bigquery.writes == []
    assert columns(deploy_bigquery) == ["example_old"]


# --- Scritture ammesse -----------------------------------------------------------------------


def mark(sql):
    return {_views.MARKER_LABEL: _views.fingerprint(sql, None)}


@pytest.fixture
def repo(deploy_bigquery, content_repo):
    """Un caso per azione del piano, più viste e oggetti senza file e uno nel dataset di lettura."""
    old = "SELECT 2 AS example_n"
    for name, options in {
        "example_managed": {"view_query": old, "labels": mark(old)},
        "example_equal": {"view_query": SQL},
        "example_unchanged": {"view_query": SQL, "labels": mark(SQL)},
        "example_unmanaged": {
            "view_query": f"SELECT 1 AS example_n FROM {CUSTOM_DATASET}.example_managed"
        },
        "example_legacy": {"view_query": "x", "legacy": True},
        "example_table": {"type": "TABLE"},
    }.items():
        deploy_bigquery.add(CUSTOM_DATASET, name, FakeObject(**options))
    deploy_bigquery.add(READ_DATASET, "example_new", FakeObject(view_query=old))
    for name in ("example_managed", "example_equal", "example_unchanged", "example_new"):
        content_repo.write(name, SQL)
    return content_repo


ERRORS = {
    "success": None,
    "failed": api_exceptions.BadRequest("no"),
    "uncertain": api_exceptions.ServiceUnavailable("no"),
    "interrupted": KeyboardInterrupt(),
}


def assert_only_allowed_writes(client, repo, never):
    """Solo creazioni e aggiornamenti di viste con un file, una volta l'una; prove con il tetto."""
    assert client.forbidden == []
    files = {name.removesuffix(".sql") for name in repo.files()}
    written = [write.name for write in client.writes]
    assert len(written) == len(set(written))
    assert set(written) <= files - never
    assert {w.method for w in client.writes} <= {"create_table", "update_table"}
    for write in client.writes:
        assert write.retry is None
        assert set(write.resource) <= {"tableReference", "view", "description", "labels"}
    assert set(client.methods()) <= {
        "list_tables",
        "get_table",
        "dry_run",
        "create_table",
        "update_table",
        "close",
    }
    tried = [call for call in client.calls if call.method == "dry_run"]
    assert tried
    for call in tried:
        assert call.config.dry_run is True
        assert call.config.maximum_bytes_billed == DEFAULT_MAX_BYTES_BILLED
        assert call.config.destination is None


@pytest.mark.criterio("07-C18")
@pytest.mark.parametrize("error", ERRORS.values(), ids=ERRORS)
def test_only_views_with_a_file_are_written(deploy_bigquery, repo, error):
    if error is not None:
        deploy_bigquery.write_errors["example_managed"] = (error, False)
    before = dict(deploy_bigquery.datasets[READ_DATASET])

    repo.run("views", "deploy", "--yes")

    assert_only_allowed_writes(deploy_bigquery, repo, never={"example_unchanged"})
    assert deploy_bigquery.datasets[READ_DATASET] == before


@pytest.fixture
def stale_repo(deploy_bigquery, repo):
    """Il repository di prima, in cui ogni vista pubblicata ha le colonne non aggiornate."""
    for view in deploy_bigquery.datasets[CUSTOM_DATASET].values():
        view.columns = [column("example_old")]
    deploy_bigquery.query_result = FakeQuery(columns=[column("example_new")])
    return repo


REFRESH = ["example_unchanged", "example_equal", "--refresh"]


@pytest.mark.criterio("13-C21")
@pytest.mark.parametrize("error", ERRORS.values(), ids=ERRORS)
@pytest.mark.parametrize("options", [[], ["--adopt"]], ids=["refresh", "adopt"])
def test_refresh_writes_only_the_named_views_with_a_file(
    deploy_bigquery, stale_repo, error, options
):
    if error is not None:
        deploy_bigquery.write_errors["example_unchanged"] = (error, False)
    before = dict(deploy_bigquery.datasets[READ_DATASET])

    stale_repo.run("views", "deploy", "--yes", *REFRESH, *options)

    named = {"example_unchanged", "example_equal"}
    never = {name.removesuffix(".sql") for name in stale_repo.files()} - named
    assert_only_allowed_writes(deploy_bigquery, stale_repo, never)
    assert deploy_bigquery.datasets[READ_DATASET] == before
    # Il SQL si riscrive solo per aggiornare le colonne di una vista nominata.
    again = {write.name for write in deploy_bigquery.writes if "view" in write.resource}
    assert again <= (named if options else {"example_unchanged"})
    if error is None:
        assert again
        assert columns(deploy_bigquery, "example_unchanged") == ["example_new"]
    for name in ("example_managed", "example_unmanaged", "example_legacy"):
        assert columns(deploy_bigquery, name) == ["example_old"]


@pytest.mark.criterio("13-C21")
@pytest.mark.parametrize(
    "command",
    [
        ["check"],
        ["check", "--published"],
        ["deploy", "--dry-run"],
        ["deploy", "--dry-run", *REFRESH],
        ["deploy", "--dry-run", *REFRESH, "--adopt"],
        ["deploy", "--yes", "example_unchanged"],
    ],
    ids=" ".join,
)
def test_commands_that_do_not_refresh_write_nothing(deploy_bigquery, stale_repo, command):
    result = stale_repo.run("views", *command)

    assert result.exit_code == EXIT_SUCCESS, result.stderr
    assert (deploy_bigquery.writes, deploy_bigquery.forbidden) == ([], [])
    tried = [call for call in deploy_bigquery.calls if call.method == "dry_run"]
    assert tried
    assert all(c.config.maximum_bytes_billed == DEFAULT_MAX_BYTES_BILLED for c in tried)


@pytest.mark.criterio("07-C18")
@pytest.mark.parametrize(
    "command",
    [["pull", "--force"], ["check"], ["check", "--published"], ["diff"], ["deploy", "--dry-run"]],
    ids=" ".join,
)
def test_other_commands_write_nothing(deploy_bigquery, repo, command):
    result = repo.run("views", *command)

    assert result.exit_code == EXIT_SUCCESS, result.stderr
    assert (deploy_bigquery.writes, deploy_bigquery.forbidden) == ([], [])


WRITING = {m for m in FORBIDDEN_METHODS if m.startswith(("create_", "update_", "delete_"))} | {
    m for m in FORBIDDEN_METHODS if m.startswith(("insert_", "load_", "copy_", "extract_"))
}


@pytest.mark.criterio("07-C18")
@pytest.mark.criterio("08-C17")
def test_the_code_names_the_writing_methods_only_in_the_writing_functions():
    found = set()
    for path in sorted((ROOT / "src").rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for function in ast.walk(tree):
            if isinstance(function, ast.FunctionDef):
                found |= {
                    (path.name, function.name, node.attr)
                    for node in ast.walk(function)
                    if isinstance(node, ast.Attribute) and node.attr in WRITING
                }
        writers = {"deploy.py", "materialize.py"}
        outside = path.read_text(encoding="utf-8") if path.name not in writers else ""
        assert not [m for m in WRITING if f"{m}(" in outside], path.name

    assert found == {
        ("deploy.py", "_create", "create_table"),
        ("deploy.py", "_update", "update_table"),
        ("materialize.py", "_create", "create_table"),
        ("materialize.py", "_update", "update_table"),
    }


# --- Rete e valori finti ---------------------------------------------------------------------


@pytest.mark.criterio("07-C24")
@pytest.mark.usefixtures("memory_keychain", "google")
def test_the_command_without_the_fake_is_stopped_by_the_network_guard(content_repo):
    content_repo.write("example_a", SQL)
    _session_store.open_store(content_repo.profile()).save(
        _session_store.StoredSession(refresh_token=gf.REFRESH_TOKEN, email=gf.EMAIL, login_at="t"),
        gf.CLIENT_ID,
        gf.CLIENT_SECRET,
    )

    result = content_repo.run("views", "deploy", "--yes")

    assert result.exit_code == EXIT_BIGQUERY, result.stderr
    assert "NetworkAccessBlocked" in result.stderr


QUOTED_PROJECT = re.compile(r"`([a-z][a-z0-9-]{4,28}[a-z0-9])`?\.`?\w")
DOMAIN = re.compile(r"[\w.+-]+@([\w-]+(?:\.[\w-]+)+)")
PLACE = re.compile(r"\b(?:FROM|JOIN)\s+`?(?:[\w-]+\.)?(\w+)\.\w+")
SPEC_13 = ROOT / "specs" / "13-schema-viste-invariate"
SPEC_FILES = [
    *sorted((ROOT / "tests" / "unit").glob("test_deploy_*.py")),
    ROOT / "tests" / "integration" / "test_deploy_live.py",
    ROOT / "tests" / "unit" / "test_views_columns.py",
    ROOT / "docs" / "usage" / "views.md",
    # le traduzioni italiane delle pagine (spec 11)
    *sorted((ROOT / "docs").rglob("views.it.md")),
    ROOT / "src" / "pynteracta_dtm" / "resources" / "guide.md",
    # colonne non aggiornate (spec 13): anche i documenti del metodo
    *(SPEC_13 / name for name in ("spec.md", "plan.md", "tasks.md")),
]
# I documenti del metodo nominano file e moduli del repository, tra apici inversi come i progetti.
OWN_NAMES = (
    {path.stem for path in (ROOT / "src" / "pynteracta_dtm").glob("*.py")}
    | {path.stem for path in (ROOT / "docs" / "usage").glob("*.md")}
    | {"pyproject", "mkdocs"}
)


@pytest.mark.criterio("07-C24")
@pytest.mark.criterio("13-C22")
@pytest.mark.parametrize("path", SPEC_FILES, ids=lambda p: str(p.relative_to(ROOT)))
def test_spec_files_use_only_fake_values(path):
    text = path.read_text(encoding="utf-8")

    # `dataset.object` e `project.dataset.object` sono i segnaposto con cui la guida spiega i nomi.
    placeholders = {"dataset", "project"}
    quoted = set(QUOTED_PROJECT.findall(text)) - placeholders
    if path.parent == SPEC_13:
        quoted -= OWN_NAMES
    assert quoted <= {"example-project", "other-project"}
    assert set(DOMAIN.findall(text)) <= {"example.com"}
    assert set(PLACE.findall(text)) <= {"example_read", "example_custom"}


# --- Test di integrazione che scrive ---------------------------------------------------------


LIVE = ROOT / "tests" / "integration" / "test_deploy_live.py"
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


@pytest.mark.criterio("07-C24")
@pytest.mark.criterio("13-C22")
@pytest.mark.parametrize("values", [{}, {"DTM_IT_ALLOW_WRITES": "0"}], ids=["missing", "not-1"])
def test_live_test_is_skipped_without_its_variable(values):
    result = run_live("integration", **values)

    assert result.returncode == 0, result.stdout
    assert "DTM_IT_ALLOW_WRITES=1" in result.stdout
    assert "skipped" in result.stdout
    assert not re.search(r"\d+ (?:passed|failed|error)", result.stdout)


@pytest.mark.criterio("07-C24")
@pytest.mark.criterio("13-C22")
def test_live_test_is_not_in_the_normal_run():
    result = run_live("not integration", DTM_IT_ALLOW_WRITES="1")

    assert result.returncode == pytest.ExitCode.NO_TESTS_COLLECTED, result.stdout


class Leftovers:
    """Il poco di un client che serve alla pulizia: alcune viste ci sono, una non si elimina."""

    project = PROJECT

    def __init__(self, names, stuck=()):
        self.names, self.stuck, self.deleted = set(names), stuck, []

    def delete_table(self, table, **_):
        self.deleted.append(table.table_id)
        if table.table_id in self.stuck:
            raise api_exceptions.Forbidden("no")
        self.names.discard(table.table_id)


@pytest.mark.criterio("07-C24")
def test_cleanup_of_the_live_test_deletes_only_its_views():
    spec = importlib.util.spec_from_file_location("deploy_live", LIVE)
    assert spec is not None
    assert spec.loader is not None
    live = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(live)
    client = Leftovers({"example_other", "example_1", "example_2", "example_3"}, {"example_1"})

    left = live.clean(client, CUSTOM_DATASET, ["example_1", "example_2"])

    assert left == 1
    assert client.deleted == ["example_1", "example_2"]
    assert client.names == {"example_other", "example_1", "example_3"}
