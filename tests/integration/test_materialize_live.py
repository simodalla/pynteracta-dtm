# SPDX-License-Identifier: Apache-2.0
"""Materializzazione su un dataset personalizzato reale (spec 08), verifica manuale facoltativa.

Scrive su BigQuery come ``test_deploy_live.py``: usa le stesse variabili di
``tests/integration/conftest.py``, compresa ``DTM_IT_CUSTOM_DATASET``, e parte solo con
``DTM_IT_ALLOW_WRITES=1``.

Crea una vista d'origine e due tabelle con il prefisso riservato ``zz_pynteracta_dtm_test_`` e un
nome casuale. La vista non legge dati del datamart: le sue righe sono finte e vengono da
``UNNEST``. Se un oggetto con quei nomi c'è già, si ferma prima di scrivere. Alla fine, anche dopo
un errore, elimina quegli oggetti e nessun altro, e fallisce dicendo quanti ne restano. Le
asserzioni e i messaggi non riportano nomi o valori reali (RNF-003, RNF-007).
"""

import os
import secrets
from types import SimpleNamespace

import pytest
from google.cloud import bigquery
from google.cloud.bigquery import DatasetReference

from pynteracta_dtm import _views, auth, content, deploy, materialize
from pynteracta_dtm.config import resolve_profile

ENV = (
    "DTM_IT_PROFILE",
    "DTM_IT_PROJECT",
    "DTM_IT_READ_DATASET",
    "DTM_IT_CLIENT_ID",
    "DTM_IT_CUSTOM_DATASET",
)
ALLOW = "DTM_IT_ALLOW_WRITES"
PREFIX = "zz_pynteracta_dtm_test_"
DAY_MS = 24 * 60 * 60 * 1000
ROWS = 2
SOURCE_SQL = "SELECT * FROM UNNEST([STRUCT(1 AS example_id, 'a' AS example_name), STRUCT(2, 'b')])"


def clean(client, dataset, names):
    """Elimina gli oggetti ``names``, e solo quelli; restituisce quanti ne restano."""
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
    """Profilo reale, repository temporaneo, una vista d'origine pubblicata e due nomi liberi."""
    if os.environ.get(ALLOW) != "1":
        pytest.skip(f"set {ALLOW}=1 to run the live test that writes to the custom dataset")
    missing = [name for name in ENV if not os.environ.get(name)]
    if missing:
        pytest.skip(f"set {', '.join(missing)} to run the live materialization test")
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
    source, replaced, history = (f"{run}_{suffix}" for suffix in ("src", "r", "h"))
    names = [replaced, history, source]
    existing = {item.table_id for item in client.list_tables(DatasetReference(project, custom))}
    if existing & set(names):
        client.close()
        pytest.fail("an object with a test name already exists: nothing was written")
    repo = tmp_path / "content"

    def declare(table, text):
        (repo / "tables" / f"{table}.toml").write_text(text, encoding="utf-8")

    def materialized(*tables):
        return materialize.materialize_tables(profile, materialize.plan_tables(profile, tables))

    def table(object_name):
        return client.get_table(DatasetReference(project, custom).table(object_name))

    try:
        (repo / "views" / f"{source}.sql").write_text(SOURCE_SQL, encoding="utf-8")
        deploy.deploy_views(profile, deploy.plan_views(profile, [source]))
        yield SimpleNamespace(
            profile=profile,
            reference=DatasetReference(project, custom).table,
            client=client,
            source=source,
            replaced=replaced,
            history=history,
            declare=declare,
            materialized=materialized,
            table=table,
        )
    finally:
        left = clean(client, custom, names)
        client.close()
        if left:
            pytest.fail(f"{left} test objects were not deleted: look for the prefix {PREFIX}")


def outcomes(report):
    return [table.outcome for table in report.tables]


def test_replace_keeps_the_metadata_of_the_table(live):
    """Se fallisce, ``WRITE_TRUNCATE`` non conserva i metadati: spec e piano vanno corretti."""
    live.declare(live.replaced, f'source = "{live.source}"\nmode = "replace"\ndescription = "Ex"\n')

    report = live.materialized(live.replaced)
    assert outcomes(report) == ["created"]
    assert report.tables[0].rows == ROWS
    table = live.table(live.replaced)
    assert table.num_rows == ROWS
    assert table.description == "Ex"
    assert _views.MARKER_LABEL in table.labels

    table.labels = {**table.labels, "example": "kept"}
    live.client.update_table(table, ["labels"], retry=None)
    assert outcomes(live.materialized(live.replaced)) == ["updated"]
    table = live.table(live.replaced)
    assert table.num_rows == ROWS
    assert table.description == "Ex"
    assert table.labels["example"] == "kept"
    assert _views.MARKER_LABEL in table.labels


def test_history_replaces_only_the_day_and_sets_the_retention(live):
    declared = f'source = "{live.source}"\nmode = "history"\n'
    live.declare(live.history, declared + "retention_days = 3\n")

    first = live.materialized(live.history)
    assert outcomes(first) == ["created"]
    table = live.table(live.history)
    assert table.time_partitioning.field == "snapshot_date"
    assert table.time_partitioning.expiration_ms == 3 * DAY_MS
    assert table.num_rows == ROWS

    assert outcomes(live.materialized(live.history)) == ["updated"]
    assert live.table(live.history).num_rows == ROWS, "a run on the same day duplicated rows"

    live.declare(live.history, declared)
    plan = materialize.plan_tables(live.profile, [live.history])
    assert plan.tables[0].changes == ("retention_days",)
    materialize.materialize_tables(live.profile, plan)
    assert not live.table(live.history).time_partitioning.expiration_ms


def test_a_table_not_created_by_the_tool_is_refused(live):
    schema = [bigquery.SchemaField("example_id", "INTEGER")]
    live.client.create_table(bigquery.Table(live.reference(live.replaced), schema), retry=None)
    live.declare(live.replaced, f'source = "{live.source}"\nmode = "replace"\n')

    (table,) = materialize.plan_tables(live.profile, [live.replaced]).tables
    assert table.action == "refused"
    assert live.table(live.replaced).num_rows == 0


def test_what_bigquery_does_not_document(live, capsys):
    """Non asserisce: scrive gli esiti da annotare in ``tasks.md``."""
    live.declare(live.history, f'source = "{live.source}"\nmode = "history"\n')
    report = live.materialized(live.history)
    table = live.table(live.history)
    dataset = live.client.get_dataset(DatasetReference(table.project, table.dataset_id))

    with capsys.disabled():
        print(f"\nrows reported for a history: {report.tables[0].rows} (copied: {ROWS})")
        print(f"table expires: {table.expires is not None}")
        print(f"partitions expire: {bool(table.time_partitioning.expiration_ms)}")
        print(
            "dataset defaults: "
            f"tables {dataset.default_table_expiration_ms is not None}, "
            f"partitions {dataset.default_partition_expiration_ms is not None}"
        )
