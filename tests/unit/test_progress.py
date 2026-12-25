# SPDX-License-Identifier: Apache-2.0
"""Avanzamento: canale della libreria, fasi e riga sullo standard error (spec 12)."""

from __future__ import annotations

import bigquery_fakes as bf
import google_fakes as gf
import pytest
import tasks_helpers as th

from pynteracta_dtm import _progress, _session_store, auth, catalog, reading, tasks
from pynteracta_dtm._progress import Step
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
    client = bf.FakeBigQueryClient()
    client.datasets[gf.READ_DATASET] = {}
    monkeypatch.setattr(auth.bigquery, "Client", lambda **_: client)

    auth.bigquery_client(session)
    assert steps == [Step("Connecting")]
    steps.clear()

    auth.session_status(session)
    assert steps == []

    auth.session_status(session, check=True)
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
