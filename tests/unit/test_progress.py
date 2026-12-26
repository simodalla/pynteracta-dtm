# SPDX-License-Identifier: Apache-2.0
"""Avanzamento: canale della libreria, fasi e riga sullo standard error (spec 12)."""

from __future__ import annotations

import io
import json
import logging
import re
import sys
from dataclasses import dataclass

import bigquery_fakes as bf
import google_fakes as gf
import pytest
import requests
import structlog
import tasks_helpers as th
from cli_helpers import COMMANDS, prepare
from exports_helpers import CSV, profile_of, program
from google.api_core import exceptions as api_exceptions
from tables_helpers import (
    HISTORY,
    REPLACE,
    SOURCE,
    SOURCE_SQL,
    managed_table,
    program_source,
    publish_source,
)
from terminal_fakes import FakeTerminal

from pynteracta_dtm import (
    _progress,
    _session_store,
    auth,
    catalog,
    deploy,
    export_run,
    exports,
    materialize,
    reading,
    tables,
    tasks,
    views,
)
from pynteracta_dtm._progress import Step
from pynteracta_dtm.cli import _common, app
from pynteracta_dtm.cli import _progress as line
from pynteracta_dtm.cli._common import EXIT_BIGQUERY, EXIT_GENERIC, EXIT_SUCCESS
from pynteracta_dtm.logging import configure_logging

TABLE = "EXAMPLE_TABLE"
VIEW = "EXAMPLE_VIEW"
QUERY_PHASES = ["Estimating the query", "Running the query", "Reading rows"]


@pytest.fixture
def steps():
    """I passi segnalati durante il test."""
    found: list[Step] = []
    with _progress.listening(found.append):
        yield found


def _phases(steps):
    return [step.phase for step in steps]


# --- Canale (T11) -----------------------------------------------------------------------------


@pytest.mark.criterio("12-C15")
def test_without_a_listener_a_report_does_nothing(capsys):
    _progress.report("Reading rows", "EXAMPLE_VIEW", 1, 2)

    assert capsys.readouterr() == ("", "")


@pytest.mark.criterio("12-C15")
def test_the_listener_receives_the_steps_until_it_leaves():
    outer: list[Step] = []
    inner: list[Step] = []

    with _progress.listening(outer.append):
        _progress.report("Connecting")
        with _progress.listening(inner.append):
            _progress.report("Copying", "EXAMPLE_TABLE", 2, 5)
        _progress.report("Reading rows")
    _progress.report("Publishing")

    assert outer == [Step("Connecting"), Step("Reading rows")]
    assert inner == [Step("Copying", "EXAMPLE_TABLE", 2, 5)]


@pytest.mark.criterio("12-C15")
def test_the_previous_listener_is_back_after_an_error():
    found: list[Step] = []

    with _progress.listening(found.append):
        with pytest.raises(RuntimeError), _progress.listening(lambda _: None):
            raise RuntimeError
        _progress.report("Connecting")

    assert found == [Step("Connecting")]


@pytest.mark.criterio("12-C15")
def test_an_error_of_the_listener_stays_inside():
    def broken(step: Step) -> None:
        raise ValueError(step.phase)

    with _progress.listening(broken):
        _progress.report("Copying", "EXAMPLE_TABLE", 1, 1)


# --- Fasi di letture, task, catalogo e sessione (T11) -----------------------------------------


@pytest.fixture
def objects(reading_bigquery):
    columns = [bf.column("example_id", "INTEGER")]
    rows = [{"example_id": 1}]
    for name, kind in ((TABLE, "TABLE"), (VIEW, "VIEW")):
        reading_bigquery.add(bf.READ_DATASET, name, bf.FakeObject(kind, columns=columns, rows=rows))
    reading_bigquery.query_result = bf.FakeQuery(columns=columns, rows=rows)
    return reading_bigquery


@pytest.mark.criterio("12-C15")
@pytest.mark.usefixtures("objects")
def test_phases_of_a_query(catalog_profile, steps):
    resolved = catalog_profile()

    reading.dry_run(resolved, "SELECT 1")
    assert _phases(steps) == QUERY_PHASES[:1]
    steps.clear()

    reading.run_query(resolved, "SELECT 1")
    assert _phases(steps) == QUERY_PHASES
    steps.clear()

    _, pages = reading.iter_query(resolved, "SELECT 1")
    list(pages)
    assert _phases(steps) == QUERY_PHASES
    assert all(step.item is None for step in steps)


@pytest.mark.criterio("12-C15")
@pytest.mark.usefixtures("objects")
def test_phases_of_a_preview(catalog_profile, steps):
    resolved = catalog_profile()

    reading.preview(resolved, TABLE)
    assert steps == [Step("Reading metadata", TABLE), Step("Reading rows", TABLE)]
    steps.clear()

    reading.preview(resolved, VIEW)
    assert steps[0] == Step("Reading metadata", VIEW)
    assert _phases(steps[1:]) == QUERY_PHASES


@pytest.mark.criterio("12-C15")
def test_phases_of_the_tasks(tasks_bigquery, catalog_profile, steps):
    tasks_bigquery.query_result = th.result([th.task_row(1)])
    resolved = catalog_profile()
    schemas = [
        Step("Checking schemas", th.FACT, 1, 2),
        Step("Checking schemas", th.STATES, 2, 2),
    ]

    for read in (
        lambda: tasks.list_tasks(resolved),
        lambda: tasks.get_task(resolved, 1),
        lambda: list(tasks.iter_tasks(resolved)),
    ):
        read()
        assert steps[:2] == schemas
        assert _phases(steps[2:]) == QUERY_PHASES
        steps.clear()


@pytest.mark.criterio("12-C15")
@pytest.mark.usefixtures("objects")
def test_phases_of_the_catalog(catalog_profile, steps):
    resolved = catalog_profile()

    catalog.list_objects(resolved)
    assert steps == [
        Step("Listing objects", bf.READ_DATASET, 1, 2),
        Step("Listing objects", bf.CUSTOM_DATASET, 2, 2),
    ]
    steps.clear()

    catalog.list_objects(resolved, "read")
    assert steps == [Step("Listing objects", bf.READ_DATASET, 1, 1)]
    steps.clear()

    catalog.table_schema(resolved, TABLE)
    assert steps == [Step("Reading metadata", TABLE)]


@pytest.mark.criterio("12-C15")
def test_phases_of_the_labels(reading_bigquery, catalog_profile, steps, monkeypatch):
    name = "DATAMART_COMM7_POST_M"
    reading_bigquery.add(bf.READ_DATASET, name, bf.FakeObject("VIEW", columns=[]))
    monkeypatch.setattr(catalog._labels, "fetch_labels", lambda *_: "example reason")

    catalog.field_map(catalog_profile(pynteracta_profile="example"), name, labels=True)

    assert steps == [Step("Reading metadata", name), Step("Reading the labels from Interacta")]


class Probe:
    """Il client della prova sulla sessione: risponde ai soli metadati del dataset."""

    def __init__(self):
        self.calls = []

    def get_dataset(self, name, **_):
        self.calls.append(bf.Call("get_dataset", name))

    def close(self):
        self.calls.append(bf.Call("close"))


@pytest.fixture
def session(resolve):
    """Un profilo con una sessione custodita."""
    resolved = resolve()
    _session_store.open_store(resolved).save(
        _session_store.StoredSession(refresh_token=gf.REFRESH_TOKEN, email=gf.EMAIL, login_at="t"),
        gf.CLIENT_ID,
        gf.CLIENT_SECRET,
    )
    return resolved


@pytest.mark.criterio("12-C15")
def test_phases_of_the_session(session, steps, google, monkeypatch):
    client = Probe()
    monkeypatch.setattr(auth.bigquery, "Client", lambda **_: client)

    auth.bigquery_client(session)
    assert steps == [Step("Connecting")]
    steps.clear()

    auth.session_status(session)
    assert steps == []

    assert auth.session_status(session, check=True).check == auth.CheckResult(ok=True)
    assert steps == [Step("Checking the session"), Step("Reading metadata", gf.READ_DATASET)]


@pytest.mark.criterio("12-C15")
@pytest.mark.usefixtures("objects")
def test_the_library_writes_nothing_by_itself(catalog_profile, capsys):
    configure_logging("error")
    resolved = catalog_profile()

    reading.run_query(resolved, "SELECT 1")
    reading.preview(resolved, TABLE)
    catalog.list_objects(resolved)

    assert capsys.readouterr() == ("", "")


# --- Fasi di viste, tabelle ed esportazioni (T12) ---------------------------------------------

listing = Step("Listing objects", bf.CUSTOM_DATASET)
names_ab = ("example_a", "example_b")


def _counted(phase, names=names_ab):
    """Un passo per nome, con posizione e totale."""
    return [Step(phase, name, position, len(names)) for position, name in enumerate(names, 1)]


@pytest.fixture
def published(views_bigquery, content_repo):
    """Due viste pubblicate, con il loro file."""
    for name in names_ab:
        content_repo.write(name, SOURCE_SQL)
        publish_source(views_bigquery, name)
        views_bigquery.dry_runs[f"`{name}`"] = bf.FakeQuery()
    return content_repo


@pytest.mark.criterio("12-C14")
@pytest.mark.parametrize("read", [views.pull_views, views.diff_views], ids=["pull", "diff"])
def test_phases_of_pull_and_diff(published, steps, read):
    read(published.profile())

    assert steps == [listing, *_counted("Reading views")]


@pytest.mark.criterio("12-C14")
def test_phases_of_check(published, steps):
    views.check_views(published.profile())
    assert steps == [listing, *_counted("Checking views")]
    steps.clear()

    views.check_views(published.profile(), published=True)
    assert steps == [listing, *_counted("Reading views"), *_counted("Checking views")]


@pytest.mark.criterio("12-C14")
def test_published_dependencies_add_to_the_count(views_bigquery, content_repo, steps):
    publish_source(
        views_bigquery,
        "example_a",
        f"SELECT 1 AS n FROM `{bf.PROJECT}.{bf.CUSTOM_DATASET}.example_b`",
    )
    publish_source(views_bigquery, "example_b")

    views.check_views(content_repo.profile(), ["example_a"], published=True)

    assert steps[1:3] == [
        Step("Reading views", "example_a", 1, 1),
        Step("Reading views", "example_b", 2, 2),
    ]


@pytest.mark.criterio("12-C14")
def test_phases_of_deploy(deploy_bigquery, content_repo, steps):
    old = "SELECT 0 AS example_id"
    content_repo.write("example_a", SOURCE_SQL)
    content_repo.write("example_b", SOURCE_SQL)
    content_repo.write("example_c", SOURCE_SQL)
    publish_source(deploy_bigquery, "example_b", old)
    publish_source(deploy_bigquery, "example_c")
    reader = f"SELECT 1 AS n FROM `{bf.PROJECT}.{bf.CUSTOM_DATASET}.example_b`"
    publish_source(deploy_bigquery, "example_reader", reader)
    resolved = content_repo.profile()

    plan = deploy.plan_views(resolved)

    considered = ("example_a", "example_b", "example_c")
    assert steps == [
        listing,
        Step("Reading views", "example_reader", 1, 1),
        *_counted("Checking views", considered),
    ]
    steps.clear()

    deploy.deploy_views(resolved, plan)

    # La vista già uguale non si scrive e non si conta.
    assert steps == [
        *_counted("Publishing"),
        Step("Checking dependent views", "example_reader", 1, 1),
    ]


@pytest.fixture
def declared(tables_bigquery, content_repo, clock):
    """Due tabelle dichiarate sulla stessa vista d'origine."""
    content_repo.write(SOURCE, SOURCE_SQL)
    publish_source(tables_bigquery)
    program_source(tables_bigquery)
    content_repo.write_table("example_a", REPLACE)
    content_repo.write_table("example_b", HISTORY)
    return content_repo


@pytest.mark.criterio("12-C14")
def test_phases_of_tables(declared, steps):
    resolved = declared.profile()

    tables.check_tables(resolved)
    assert steps == [listing, *_counted("Checking tables")]
    steps.clear()

    plan = materialize.plan_tables(resolved)
    assert steps == [listing, *_counted("Checking tables")]
    steps.clear()

    materialize.materialize_tables(resolved, plan)
    assert steps == _counted("Copying")


@pytest.mark.criterio("12-C14")
def test_phases_of_exports(exports_bigquery, content_repo, clock, tmp_path, steps):
    content_repo.write(SOURCE, SOURCE_SQL)
    publish_source(exports_bigquery)
    program(exports_bigquery)
    for name in names_ab:
        content_repo.write_export(name, CSV)
    resolved = profile_of(content_repo, tmp_path / "out")

    exports.check_exports(resolved)
    assert steps == [listing, *_counted("Checking exports")]
    steps.clear()

    plan = export_run.plan_exports(resolved)
    assert steps == [listing, *_counted("Checking exports")]
    steps.clear()

    export_run.run_exports(resolved, plan)
    assert steps == _counted("Exporting")


@pytest.mark.criterio("12-C15")
def test_a_broken_listener_does_not_change_the_outcome_of_a_write(
    declared, tables_bigquery, monkeypatch
):
    def broken(step: Step) -> None:
        raise RuntimeError(step.phase)

    managed_table(tables_bigquery, "example_a", REPLACE)
    resolved = declared.profile()

    with _progress.listening(broken):
        report = materialize.materialize_tables(resolved, materialize.plan_tables(resolved))

    assert [table.outcome for table in report.tables] == ["updated", "created"]
    assert report.stopped is None


@pytest.mark.criterio("12-C15")
def test_a_broken_listener_does_not_change_the_outcome_of_a_deploy(deploy_bigquery, content_repo):
    def broken(step: Step) -> None:
        raise RuntimeError(step.phase)

    content_repo.write("example_a", SOURCE_SQL)
    resolved = content_repo.profile()

    with _progress.listening(broken):
        report = deploy.deploy_views(resolved, deploy.plan_views(resolved))

    assert [view.outcome for view in report.views] == ["created"]


# --- Riga sullo standard error (T13) ----------------------------------------------------------


@dataclass
class Seconds:
    """Un orologio che avanza solo a mano."""

    now: float = 100.0

    def __call__(self) -> float:
        return self.now


@pytest.fixture
def seconds():
    return Seconds()


@pytest.fixture
def open_terminal(monkeypatch):
    """Mette lo standard error su un terminale simulato di 60 colonne.

    Lo fa il test e non la fixture: tra la preparazione e il test pytest rimette il suo.
    """

    def _open():
        found = FakeTerminal()
        monkeypatch.setattr(sys, "stderr", found)
        monkeypatch.setenv("TERM", "xterm-256color")
        monkeypatch.setenv("COLUMNS", "60")
        return found

    return _open


@pytest.mark.criterio("12-C14")
def test_the_line_shows_phase_item_count_and_time(open_terminal, seconds):
    terminal = open_terminal()
    with line.progress(clock=seconds):
        assert terminal.screen() == []
        _progress.report("Connecting")
        assert terminal.screen() == ["Connecting 0s"]
        seconds.now += 7.9
        _progress.report("Copying", "example_table", 2, 5)
        assert terminal.screen() == ["Copying example_table (2 of 5) 7s"]
        seconds.now += 65
        _progress.report("Listing objects", "example_read")
        assert terminal.screen() == ["Listing objects example_read 1m12s"]
    assert terminal.screen() == []
    assert terminal.cursor_visible()


@pytest.mark.criterio("12-C14")
def test_the_time_moves_without_new_steps(open_terminal, seconds):
    terminal = open_terminal()
    with line.progress(clock=seconds) as live:
        _progress.report("Copying", "example_table", 1, 1)
        seconds.now += 3
        live.refresh()
        assert terminal.screen() == ["Copying example_table (1 of 1) 3s"]


@pytest.mark.criterio("12-C14")
def test_a_long_line_is_shortened_and_names_are_literal(open_terminal, seconds):
    terminal = open_terminal()
    with line.progress(clock=seconds):
        _progress.report("Checking views", "[b]example[/b] :smile:", 1, 2)
        assert terminal.screen() == ["Checking views [b]example[/b] :smile: (1 of 2) 0s"]
        _progress.report("Checking views", "example_" + "x" * 100, 2, 2)
        (shown,) = terminal.screen()
        assert len(shown) <= 60  # noqa: PLR2004
        assert shown.startswith("Checking views example_xxx")
        assert shown.endswith("…")
    assert terminal.screen() == []


@pytest.mark.criterio("12-C14")
@pytest.mark.parametrize("error", [ValueError, KeyboardInterrupt])
def test_the_line_goes_away_after_an_error(open_terminal, seconds, error):
    terminal = open_terminal()

    def copy() -> None:
        with line.progress(clock=seconds):
            _progress.report("Copying", "example_table", 1, 2)
            assert terminal.screen() != []
            raise error

    with pytest.raises(error):
        copy()

    assert terminal.screen() == []
    assert terminal.cursor_visible()
    assert sys.stderr is terminal
    _progress.report("Copying")
    assert terminal.screen() == []


@pytest.mark.criterio("12-C14")
def test_a_log_during_the_wait_is_whole(open_terminal, seconds):
    terminal = open_terminal()
    configure_logging("info")

    with line.progress(clock=seconds):
        _progress.report("Copying", "example_table", 1, 2)
        logging.getLogger("example").warning("first [b]message[/b]")
        structlog.get_logger("example").info("second.event", count=3)
        shown = terminal.screen()
        assert shown[0] == "WARNING example: first [b]message[/b]"
        assert shown[-1] == "Copying example_table (1 of 2) 0s"
        # Più largo del terminale: va a capo, senza perdere nulla.
        assert "event='second.event' count=3" in " ".join(shown[1:-1])

    assert terminal.screen() == shown[:-1]


@pytest.mark.criterio("12-C15")
def test_standard_output_stays_where_it_is(open_terminal, seconds, capsys):
    terminal = open_terminal()
    with line.progress(clock=seconds):
        _progress.report("Copying")
        print("example row")

    assert capsys.readouterr().out == "example row\n"
    assert "example row" not in terminal.getvalue()


@pytest.mark.criterio("12-C15")
@pytest.mark.parametrize("term", ["dumb", "unknown"])
def test_nothing_on_a_dumb_terminal(open_terminal, seconds, monkeypatch, term):
    terminal = open_terminal()
    monkeypatch.setenv("TERM", term)

    with line.progress(clock=seconds):
        _progress.report("Copying")

    assert terminal.getvalue() == ""


@pytest.mark.criterio("12-C15")
def test_nothing_without_a_terminal_whatever_the_environment(seconds, monkeypatch, capsys):
    monkeypatch.setenv("TERM", "xterm-256color")
    monkeypatch.setenv("FORCE_COLOR", "1")

    with line.progress(clock=seconds):
        _progress.report("Copying")

    assert capsys.readouterr() == ("", "")


# --- Comandi (T14) ----------------------------------------------------------------------------

shown_line = re.compile(r"(\S.*) (\d+m)?\d+s")
waiting_commands = {
    name: args
    for name, args in COMMANDS.items()
    if name.split()[0] not in {"config", "auth", "content", "guide"}
}


class Spy(io.StringIO):
    """Lo standard output: a ogni testo annota che cosa c'è sullo standard error."""

    def __init__(self, terminal):
        super().__init__()
        self.terminal = terminal
        self.seen = []

    def write(self, text):
        self.seen += self.terminal.screen()
        return super().write(text)


class Typed(io.StringIO):
    """Ciò che la persona scrive: il suo Invio va a capo anche a video, come in un terminale."""

    def __init__(self, text, terminal):
        super().__init__(text)
        self.terminal = terminal

    def readline(self, *args):
        self.terminal.write("\n")
        return super().readline(*args)


class Watched(list):
    """Le chiamate al client finto, con ciò che si vede a video al momento di ognuna."""

    def __init__(self):
        super().__init__()
        self.terminal = None
        self.seen = []

    def append(self, call):
        super().append(call)
        if self.terminal is not None:
            self.seen.append((call.method, self.terminal.screen()))


@dataclass
class Outcome:
    exit_code: int
    stdout: str
    stderr: str
    screen: list[str]
    before_output: list[str]


@pytest.fixture
def launch(monkeypatch, content_repo):
    """Lancia la CLI con lo standard error a terminale o no, senza ``CliRunner``.

    ``CliRunner`` metterebbe il suo standard error, che non è un terminale.
    """

    def _launch(*args, client=None, tty=True, answer=""):
        terminal = FakeTerminal() if tty else io.StringIO()
        screen = terminal.screen if tty else list
        out = Spy(terminal) if tty else io.StringIO()
        with monkeypatch.context() as patch:
            patch.setenv("TERM", "xterm-256color")
            patch.setenv("COLUMNS", "200")
            patch.setattr(sys, "stderr", terminal)
            patch.setattr(sys, "stdout", out)
            patch.setattr(sys, "stdin", Typed(answer, terminal))
            if client is not None:
                client.calls = Watched()
                client.calls.terminal = terminal if tty else None
            with pytest.raises(SystemExit) as raised:
                app(["--config-file", str(content_repo.config), *args])
        code = raised.value.code or 0
        seen = out.seen if tty else []
        return Outcome(int(code), out.getvalue(), terminal.getvalue(), screen(), seen)

    return _launch


@pytest.fixture
def waiting(launch, content_repo, exports_bigquery, clock, tmp_path):
    """La CLI su cui riesce ogni comando che attende BigQuery."""
    prepare(content_repo, exports_bigquery, tmp_path / "out")
    return lambda *args, **options: launch(*args, client=exports_bigquery, **options)


def _no_progress(lines):
    return [text for text in lines if shown_line.fullmatch(text)] == []


@pytest.mark.criterio("12-C14")
@pytest.mark.parametrize("name", waiting_commands)
def test_every_command_that_waits_shows_the_line(waiting, exports_bigquery, name):
    result = waiting(*name.split(), *waiting_commands[name])

    assert result.exit_code == EXIT_SUCCESS, result.stderr
    seen = exports_bigquery.calls.seen
    assert seen
    for method, screen in seen:
        assert screen, method
        assert shown_line.fullmatch(screen[-1]), (method, screen)
    assert _no_progress(result.before_output)
    assert _no_progress(result.screen)


@pytest.mark.criterio("12-C14")
@pytest.mark.parametrize("args", [["query", "SELECT 1"], ["tasks", "list"]], ids=" ".join)
def test_the_line_during_an_export_to_file(waiting, exports_bigquery, tmp_path, args):
    path = tmp_path / "rows.csv"

    result = waiting(*args, "--export", str(path))

    assert result.exit_code == EXIT_SUCCESS, result.stderr
    assert all(shown_line.fullmatch(screen[-1]) for _, screen in exports_bigquery.calls.seen)
    assert result.screen == [f"Wrote 1 rows to {path} (csv)"]


@pytest.mark.criterio("12-C14")
def test_the_line_of_the_exports_has_name_and_count(waiting, exports_bigquery):
    result = waiting("export", "run")

    assert result.exit_code == EXIT_SUCCESS, result.stderr
    during = [screen[-1] for method, screen in exports_bigquery.calls.seen if method == "query"]
    assert during == ["Exporting example_export (1 of 1) 0s"]


@pytest.mark.criterio("12-C14")
def test_the_line_of_the_session(launch, content_repo, memory_keychain, google, monkeypatch):
    resolved = content_repo.profile()
    _session_store.open_store(resolved).save(
        _session_store.StoredSession(refresh_token=gf.REFRESH_TOKEN, email=gf.EMAIL, login_at="t"),
        gf.CLIENT_ID,
        gf.CLIENT_SECRET,
    )
    client = Probe()
    monkeypatch.setattr(auth.bigquery, "Client", lambda **_: client)

    checked = launch("auth", "status", "--check", client=client)
    plain = launch("auth", "status")

    assert checked.exit_code == plain.exit_code == EXIT_SUCCESS, checked.stderr
    assert client.calls.seen[0] == (
        "get_dataset",
        [f"Reading metadata {bf.READ_DATASET} 0s"],
    )
    assert _no_progress([*checked.screen, *checked.before_output])
    assert plain.stderr == ""


@pytest.mark.criterio("12-C14")
@pytest.mark.parametrize("answer", ["y", "n"])
def test_the_line_goes_away_before_the_question_of_deploy(
    launch, deploy_bigquery, content_repo, monkeypatch, answer
):
    content_repo.write("example_a", SOURCE_SQL)
    asked = []
    monkeypatch.setattr(_common, "interactive", lambda: True)
    confirm = _common.confirm
    monkeypatch.setattr(
        _common, "confirm", lambda text: asked.append(sys.stderr.screen()) or confirm(text)
    )

    result = launch("views", "deploy", client=deploy_bigquery, answer=f"{answer}\n")

    assert asked == [[]]
    assert "Publish 1 view" in result.screen[0]
    assert _no_progress([*result.screen, *result.before_output])
    if answer == "n":
        assert result.exit_code == EXIT_GENERIC
        return
    assert result.exit_code == EXIT_SUCCESS, result.stderr
    during = dict(deploy_bigquery.calls.seen)
    assert during["create_table"][-1] == "Publishing example_a (1 of 1) 0s"


@pytest.mark.criterio("12-C14")
def test_the_line_goes_away_before_the_question_of_materialize(
    launch, declared, tables_bigquery, monkeypatch
):
    asked = []
    monkeypatch.setattr(_common, "interactive", lambda: True)
    confirm = _common.confirm
    monkeypatch.setattr(
        _common, "confirm", lambda text: asked.append(sys.stderr.screen()) or confirm(text)
    )

    result = launch("tables", "materialize", client=tables_bigquery, answer="y\n")

    assert result.exit_code == EXIT_SUCCESS, result.stderr
    assert _no_progress([*asked[0], *result.screen, *result.before_output])
    copies = [screen[-1] for method, screen in tables_bigquery.calls.seen if method == "query"]
    assert copies == ["Copying example_a (1 of 2) 0s", "Copying example_b (2 of 2) 0s"]


@pytest.mark.criterio("12-C14")
def test_the_line_goes_away_before_an_error_or_an_interruption(waiting, exports_bigquery):
    exports_bigquery.errors[f"{bf.CUSTOM_DATASET}.{SOURCE}"] = requests.ConnectionError("down")
    failed = waiting("views", "check")
    exports_bigquery.errors[f"{bf.CUSTOM_DATASET}.{SOURCE}"] = KeyboardInterrupt()
    interrupted = waiting("views", "diff")

    assert failed.exit_code == EXIT_BIGQUERY
    assert len(failed.screen) == 1
    assert failed.screen[0].startswith("Error: ")
    assert "ConnectionError" in failed.screen[0]
    assert interrupted.exit_code != EXIT_SUCCESS
    assert _no_progress(interrupted.screen)
    for result in (failed, interrupted):
        assert result.stdout == ""
        assert result.stderr.rindex("\x1b[?25h") > result.stderr.rindex("\x1b[?25l")


@pytest.mark.criterio("12-C15")
@pytest.mark.parametrize("output", ["table", "json"])
@pytest.mark.parametrize("name", waiting_commands)
def test_the_output_is_the_same_with_and_without_the_line(waiting, name, output):
    args = [*name.split(), *waiting_commands[name], "--output", output]

    with_line = waiting(*args)
    without = waiting(*args, tty=False)

    assert with_line.exit_code == without.exit_code == EXIT_SUCCESS
    assert with_line.stdout == without.stdout
    assert "\x1b" not in without.stderr
    assert with_line.screen == without.stderr.splitlines()
    if output == "json":
        json.loads(without.stdout)


# --- Valori e segreti (T15) -------------------------------------------------------------------

secret_id = "987654321"
secret_text = "SECRET-VALUE-0001"
secret_email = "secret.person@example.com"
secret_query = f"SELECT '{secret_text}' AS example_id"
never = (
    secret_id,
    secret_text,
    secret_email,
    gf.ACCESS_TOKEN,
    gf.REFRESH_TOKEN,
    gf.CLIENT_SECRET,
    gf.EMAIL,
    # Frammenti del SQL: quello di chi lancia il comando e quello dello strumento.
    "SELECT ",
    "ORDER BY",
    "UNNEST(",
)
read_commands = {
    "query": ["query", secret_query],
    "query-dry-run": ["query", secret_query, "--dry-run"],
    "preview": ["preview", "EXAMPLE_TABLE", "--fields", "example_name"],
    "tasks-list": ["tasks", "list", "--names", "--community", secret_id, "--post", secret_id],
    "tasks-get": ["tasks", "get", secret_id, "--names"],
    "views-check": ["views", "check"],
    "views-published": ["views", "check", "--published"],
    "views-diff": ["views", "diff"],
    "tables-check": ["tables", "check"],
    "export-check": ["export", "check"],
    "export-run": ["export", "run"],
}


@pytest.fixture
def secret_datamart(launch, content_repo, exports_bigquery, clock, tmp_path):
    """Un datamart in cui ogni valore è riconoscibile, letto con i log al dettaglio massimo."""
    client = exports_bigquery
    prepare(content_repo, client, tmp_path / "out")
    row = {"example_id": secret_text, "example_name": secret_text}
    columns = [bf.column("example_id"), bf.column("example_name")]
    client.add(
        bf.READ_DATASET, "EXAMPLE_TABLE", bf.FakeObject("TABLE", columns=columns, rows=[row])
    )
    client.query_result = bf.FakeQuery(columns=columns, rows=[row])
    client.dry_runs[th.FACT] = th.result(
        [
            th.task_row(
                1,
                title=secret_text,
                assignee_first_name=secret_text,
                assignee_last_name=secret_text,
                assignee_email=secret_email,
            )
        ],
        (*th.BASE_FIELDS, *th.NAME_FIELDS),
    )
    sql = f"SELECT '{secret_text}' AS example_id, 'x' AS example_name"
    content_repo.write(SOURCE, sql)
    publish_source(client, SOURCE, sql)
    program(client, rows=[{"example_id": 1, "example_name": secret_text}])

    def _run(*args):
        return launch("--log-level", "debug", *args, client=client)

    return _run


def _assert_clean(result, client):
    for value in never:
        assert value not in result.stderr
    assert client.forbidden == []


@pytest.mark.criterio("12-C16")
@pytest.mark.criterio("12-C19")
@pytest.mark.parametrize("args", read_commands.values(), ids=read_commands)
def test_no_value_in_the_line_or_in_the_logs(secret_datamart, exports_bigquery, args):
    result = secret_datamart(*args)

    assert result.exit_code == EXIT_SUCCESS, result.stderr
    assert any(shown_line.fullmatch(screen[-1]) for _, screen in exports_bigquery.calls.seen)
    _assert_clean(result, exports_bigquery)


@pytest.mark.criterio("12-C16")
@pytest.mark.criterio("12-C19")
@pytest.mark.parametrize(
    "error",
    [api_exceptions.ServiceUnavailable("down"), KeyboardInterrupt()],
    ids=["unavailable", "interrupted"],
)
@pytest.mark.parametrize("name", ["query", "tasks-list", "tasks-get", "export-run"])
def test_no_value_when_the_command_fails(secret_datamart, exports_bigquery, name, error):
    exports_bigquery.query_result.result_error = error
    for programmed in exports_bigquery.dry_runs.values():
        programmed.result_error = error

    result = secret_datamart(*read_commands[name])

    assert result.exit_code != EXIT_SUCCESS
    _assert_clean(result, exports_bigquery)


@pytest.mark.criterio("12-C16")
@pytest.mark.parametrize("command", [["tasks", "list"], ["tasks", "get", secret_id]])
def test_a_refused_choice_names_fields_and_never_values(secret_datamart, exports_bigquery, command):
    result = secret_datamart(*command, "--fields", "assignee_email,x")

    assert "field 'assignee_email': it needs --names" in result.stderr
    _assert_clean(result, exports_bigquery)
    assert exports_bigquery.calls == []


@pytest.mark.criterio("12-C16")
@pytest.mark.criterio("12-C19")
def test_no_sql_while_writing_views(launch, deploy_bigquery, content_repo):
    content_repo.write("example_a", secret_query)

    result = launch("--log-level", "debug", "views", "deploy", "-y", client=deploy_bigquery)

    assert result.exit_code == EXIT_SUCCESS, result.stderr
    _assert_clean(result, deploy_bigquery)


@pytest.mark.criterio("12-C16")
@pytest.mark.criterio("12-C19")
def test_no_value_while_writing_tables(launch, declared, tables_bigquery):
    program_source(tables_bigquery, rows=[{"example_id": 1, "example_name": secret_text}])

    result = launch("--log-level", "debug", "tables", "materialize", "-y", client=tables_bigquery)

    assert result.exit_code == EXIT_SUCCESS, result.stderr
    _assert_clean(result, tables_bigquery)


@pytest.mark.criterio("12-C16")
@pytest.mark.criterio("12-C19")
@pytest.mark.parametrize("rejected", [False, True])
def test_no_secret_while_checking_the_session(  # noqa: PLR0913, PLR0917
    launch, content_repo, memory_keychain, google, monkeypatch, rejected
):
    _session_store.open_store(content_repo.profile()).save(
        _session_store.StoredSession(refresh_token=gf.REFRESH_TOKEN, email=gf.EMAIL, login_at="t"),
        gf.CLIENT_ID,
        gf.CLIENT_SECRET,
    )
    if rejected:
        google.post(gf.TOKEN_URL).mock(return_value=gf.error_response("invalid_grant"))
    client = Probe()
    monkeypatch.setattr(auth.bigquery, "Client", lambda **_: client)

    result = launch("--log-level", "debug", "auth", "status", "--check", client=client)

    assert (result.exit_code == EXIT_SUCCESS) is not rejected
    assert "Checking the session" in result.stderr
    for value in never:
        assert value not in result.stderr
