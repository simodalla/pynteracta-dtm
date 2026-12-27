# SPDX-License-Identifier: Apache-2.0
"""Pubblicazione su un dataset personalizzato reale (spec 07 e 13), verifica manuale facoltativa.

È il solo test che **scrive** su BigQuery. Usa le variabili di ``tests/integration/conftest.py``,
compresa ``DTM_IT_CUSTOM_DATASET``, e parte solo con ``DTM_IT_ALLOW_WRITES=1``.

Crea viste con il prefisso riservato ``zz_pynteracta_dtm_test_`` e un nome casuale, che non leggono
dati del datamart; se una vista con quel nome c'è già, si ferma prima di scrivere. Alla fine, anche
dopo un errore, elimina quelle viste e nessun'altra, e fallisce dicendo quante ne restano. Le
asserzioni e i messaggi non riportano nomi o valori reali (RNF-003, RNF-007).

Il test delle colonne non aggiornate (spec 13) aspetta qualche secondo tra un giro e l'altro:
BigQuery rifiuta gli aggiornamenti troppo ravvicinati della stessa vista.
"""

import os
import secrets
import time
from types import SimpleNamespace

import pytest
from google.api_core import exceptions as api_exceptions
from google.cloud import bigquery
from google.cloud.bigquery import DatasetReference

from pynteracta_dtm import auth, content, deploy, views
from pynteracta_dtm.config import resolve_profile
from pynteracta_dtm.exceptions import DeployStoppedError

ENV = (
    "DTM_IT_PROFILE",
    "DTM_IT_PROJECT",
    "DTM_IT_READ_DATASET",
    "DTM_IT_CLIENT_ID",
    "DTM_IT_CUSTOM_DATASET",
)
ALLOW = "DTM_IT_ALLOW_WRITES"
PREFIX = "zz_pynteracta_dtm_test_"
# Secondi tra due giri di aggiornamenti delle stesse viste.
PAUSE = 15


def clean(client, dataset, names):
    """Elimina le viste ``names``, e solo quelle; restituisce quante ne restano."""
    left = 0
    for name in names:
        table = DatasetReference(client.project, dataset).table(name)
        try:
            client.delete_table(table, not_found_ok=True, retry=None)
        except Exception:
            left += 1
    return left


@pytest.fixture
def live(tmp_path):
    """Profilo reale, repository temporaneo e tre nomi liberi, ripuliti alla fine."""
    if os.environ.get(ALLOW) != "1":
        pytest.skip(f"set {ALLOW}=1 to run the live test that writes to the custom dataset")
    missing = [name for name in ENV if not os.environ.get(name)]
    if missing:
        pytest.skip(f"set {', '.join(missing)} to run the live deploy test")
    name, project, dataset, client_id, custom = (os.environ[var] for var in ENV)
    path = tmp_path / "config.toml"
    path.write_text(
        f'[profiles."{name}"]\n'
        f'project = "{project}"\n'
        f'read_dataset = "{dataset}"\n'
        f'custom_dataset = "{custom}"\n'
        f'google_client_id = "{client_id}"\n'
        f"content_dir = '{tmp_path / 'content'}'\n",
        encoding="utf-8",
    )
    profile = resolve_profile(name, config_file=path)
    content.init_content(profile)
    client = auth.bigquery_client(profile)
    run = f"{PREFIX}{secrets.token_hex(8)}"
    names = [f"{run}_{suffix}" for suffix in "abc"]
    if {item.table_id for item in client.list_tables(DatasetReference(project, custom))} & set(
        names
    ):
        client.close()
        pytest.fail("a view with a test name already exists: nothing was written")

    def table(view):
        return client.get_table(DatasetReference(project, custom).table(view))

    def write(view, sql):
        (tmp_path / "content" / "views" / f"{view}.sql").write_text(sql, encoding="utf-8")

    def publish(*views_, **options):
        return deploy.deploy_views(profile, deploy.plan_views(profile, views_, **options))

    try:
        yield SimpleNamespace(
            profile=profile,
            client=client,
            names=names,
            table=table,
            write=write,
            publish=publish,
            place=lambda view: f"`{project}.{custom}.{view}`",
            reference=DatasetReference(project, custom).table,
        )
    finally:
        left = clean(client, custom, names)
        client.close()
        if left:
            pytest.fail(f"{left} test views were not deleted: look for the prefix {PREFIX}")


def outcomes(report):
    return [view.outcome for view in report.views]


def test_create_repeat_replace_and_mark(live):
    """Se il secondo giro non dà "invariata", BigQuery non conserva il SQL così come lo riceve."""
    view = live.names[0]
    header = '/* pynteracta-dtm\ndescription = "Example description"\n*/\n'
    live.write(view, f"{header}-- Example comment\nSELECT  1 AS example_n;\n")

    assert outcomes(live.publish()) == ["created"]
    assert [found.outcome for found in views.diff_views(live.profile, [view])] == ["equal"]
    assert outcomes(live.publish()) == ["unchanged"]

    live.write(view, "SELECT 2 AS example_n")
    assert outcomes(live.publish()) == ["replaced"]
    published = live.table(view)
    assert published.view_query == "SELECT 2 AS example_n"
    assert not published.description

    published.labels = {**dict.fromkeys(published.labels), "example": "kept"}
    live.client.update_table(published, ["labels"], retry=None)
    assert outcomes(live.publish()) == ["marked"]
    assert live.table(view).labels["example"] == "kept"


def test_dependent_views_are_published_together(live):
    """``a`` dipende da ``b``: se fallisce, una vista appena creata non è subito visibile."""
    first, second, _ = live.names
    live.write(first, f"SELECT example_n + 1 AS example_m FROM {live.place(second)}")
    live.write(second, "SELECT 1 AS example_n")

    plan = deploy.plan_views(live.profile)
    assert [view.name == second for view in plan.views] == [True, False]
    assert outcomes(deploy.deploy_views(live.profile, plan)) == ["created", "created"]

    live.write(second, "SELECT 1 AS example_n, 2 AS example_new")
    live.write(first, f"SELECT example_new AS example_m FROM {live.place(second)}")
    assert outcomes(live.publish()) == ["replaced", "replaced"]


def test_changed_views_are_refused(live):
    view = live.names[0]
    live.write(view, "SELECT 1 AS example_n")
    live.publish()

    live.write(view, "SELECT 2 AS example_n")
    plan = deploy.plan_views(live.profile)
    etag = live.table(view).etag
    assert live.table(view).etag == etag, "the etag changes without a write"

    table = live.table(view)
    table.view_query = "SELECT 3 AS example_n"
    live.client.update_table(table, ["view_query"], retry=None)
    with pytest.raises(DeployStoppedError) as raised:
        deploy.deploy_views(live.profile, plan)
    assert raised.value.report.stopped == "refused"
    assert live.table(view).view_query == "SELECT 3 AS example_n"

    edited = deploy.plan_views(live.profile)
    assert [found.action for found in edited.views] == ["refused"]
    assert outcomes(live.publish(view, force=True)) == ["replaced"]


def columns(table):
    return [field.name for field in table.schema]


@pytest.mark.criterio("13-C17")
def test_refresh_updates_the_columns_that_bigquery_lists(live):
    """La seconda vista legge tutto dalla prima: BigQuery non ne ricalcola le colonne da sé.

    I file finiscono con un a capo, come quelli veri: al primo giro il testo inviato è quello del
    file con uno spazio in coda, al secondo torna quello del file. Se un esito è ``stale``, BigQuery
    non ricalcola le colonne con quel testo: ci si ferma e si torna al piano della spec 13.
    """
    source, reader, _ = live.names
    live.write(source, "SELECT 1 AS example_a\n")
    live.write(reader, f"SELECT * FROM {live.place(source)}\n")
    assert outcomes(live.publish()) == ["created", "created"]
    listed = ["example_a"]
    assert columns(live.table(reader)) == listed

    for number, name in enumerate(("example_b", "example_c"), 2):
        time.sleep(PAUSE)
        live.write(source, f"SELECT {number} AS {name}\n")
        assert outcomes(live.publish(source)) == ["replaced"]
        assert columns(live.table(reader)) == listed, "BigQuery updated the columns by itself"
        (checked,) = views.check_views(live.profile, [reader])
        assert (checked.outcome, checked.stale_schema) == ("valid", True)

        plan = deploy.plan_views(live.profile, [reader], refresh=True)
        assert [view.action for view in plan.views] == ["refresh"]
        report = deploy.deploy_views(live.profile, plan)

        assert outcomes(report) == ["refreshed"]
        assert [view.stale_schema for view in report.views] == [False]
        listed = [name]
        assert columns(live.table(reader)) == listed
        assert [found.outcome for found in views.diff_views(live.profile, [reader])] == ["equal"]
        assert outcomes(live.publish(reader, refresh=True)) == ["unchanged"]


def test_what_bigquery_does_not_document(live, capsys):
    """Non asserisce: scrive due esiti da annotare in ``tasks.md``."""
    described, unnamed, _ = live.names
    live.write(described, "SELECT 1 AS example_n")
    live.publish()
    table = live.table(described)
    table.schema = [bigquery.SchemaField("example_n", "INTEGER", description="Example")]
    live.client.update_table(table, ["schema"], retry=None)
    live.write(described, "SELECT 2 AS example_n")
    live.publish()
    kept = live.table(described).schema[0].description == "Example"

    table = bigquery.Table(live.reference(unnamed))
    table.view_query = "SELECT COUNT(*) FROM UNNEST([1])"
    try:
        live.client.create_table(table, retry=None)
        accepted = True
    except api_exceptions.BadRequest:
        accepted = False

    with capsys.disabled():
        print(f"\ncolumn descriptions kept after a replace: {kept}")
        print(f"view with an unnamed column accepted by BigQuery: {accepted}")
