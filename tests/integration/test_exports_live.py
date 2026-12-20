# SPDX-License-Identifier: Apache-2.0
"""Esportazioni su file da un dataset personalizzato reale (spec 09), verifica manuale facoltativa.

Per avere qualcosa da esportare scrive su BigQuery come ``test_materialize_live.py``: usa le stesse
variabili di ``tests/integration/conftest.py``, compresa ``DTM_IT_CUSTOM_DATASET``, e parte solo
con ``DTM_IT_ALLOW_WRITES=1``. Le esportazioni in sé leggono soltanto, e scrivono i file in una
cartella temporanea.

Crea due viste d'origine e una tabella con il prefisso riservato ``zz_pynteracta_dtm_test_`` e un
nome casuale. Le viste non leggono dati del datamart: le loro righe sono finte e vengono da
``UNNEST``. Se un oggetto con quei nomi c'è già, si ferma prima di scrivere. Alla fine, anche dopo
un errore, elimina quegli oggetti e nessun altro, e fallisce dicendo quanti ne restano. Le
asserzioni e i messaggi non riportano nomi o valori reali (RNF-003, RNF-007).
"""

import csv
import io
import json
import os
import secrets
from types import SimpleNamespace

import pytest
from google.cloud.bigquery import DatasetReference
from pyarrow import parquet
from ruamel.yaml import YAML

from pynteracta_dtm import auth, content, deploy, export_run, exports, materialize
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
FORMATS = ("csv", "json", "yaml", "parquet")
COLUMNS = ["example_id", "example_name"]
ROWS = [{"example_id": 1, "example_name": "a"}, {"example_id": 2, "example_name": "b"}]
SOURCE_SQL = "SELECT * FROM UNNEST([STRUCT(1 AS example_id, 'a' AS example_name), STRUCT(2, 'b')])"
ORDERED_IDS = [3, 2, 1]
ORDERED_SQL = (
    "SELECT * FROM UNNEST([STRUCT(1 AS example_id, 'a' AS example_name), STRUCT(2, 'b'), "
    "STRUCT(3, 'c')]) ORDER BY example_id DESC"
)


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


def read_rows(path, fmt):
    """Le righe di un file esportato, come dizionari, con le colonne nell'ordine del file."""
    if fmt == "parquet":
        return parquet.read_table(path).to_pylist()
    text = path.read_text(encoding="utf-8")
    if fmt == "csv":
        return [
            {"example_id": int(row["example_id"]), "example_name": row["example_name"]}
            for row in csv.DictReader(io.StringIO(text))
        ]
    if fmt == "json":
        return json.loads(text)
    return [dict(row) for row in YAML(typ="safe", pure=True).load(text)]


@pytest.fixture
def live(tmp_path):
    """Profilo reale, repository e cartella temporanei, due viste pubblicate e una tabella."""
    if os.environ.get(ALLOW) != "1":
        pytest.skip(f"set {ALLOW}=1 to run the live test that writes to the custom dataset")
    missing = [name for name in ENV if not os.environ.get(name)]
    if missing:
        pytest.skip(f"set {', '.join(missing)} to run the live export test")
    name, project, dataset, client_id, custom = (os.environ[var] for var in ENV)
    path = tmp_path / "config.toml"
    path.write_text(
        f'[profiles."{name}"]\n'
        f'project = "{project}"\n'
        f'read_dataset = "{dataset}"\n'
        f'custom_dataset = "{custom}"\n'
        f'google_client_id = "{client_id}"\n'
        f"content_dir = '{tmp_path / 'content'}'\n"
        f"export_dir = '{tmp_path / 'out'}'\n",
        encoding="utf-8",
    )
    profile = resolve_profile(name, config_file=path)
    content.init_content(profile)
    client = auth.bigquery_client(profile)
    run = f"{PREFIX}{secrets.token_hex(8)}"
    source, ordered, table = (f"{run}_{suffix}" for suffix in ("src", "ord", "t"))
    names = [table, source, ordered]
    existing = {item.table_id for item in client.list_tables(DatasetReference(project, custom))}
    if existing & set(names):
        client.close()
        pytest.fail("an object with a test name already exists: nothing was written")
    repo = tmp_path / "content"

    def declare(export, origin, fmt):
        text = f'source = "{origin}"\nformat = "{fmt}"\n'
        (repo / "exports" / f"{export}.toml").write_text(text, encoding="utf-8")

    def exported(*exports_):
        return export_run.run_exports(profile, export_run.plan_exports(profile, exports_))

    try:
        (repo / "views" / f"{source}.sql").write_text(SOURCE_SQL, encoding="utf-8")
        (repo / "views" / f"{ordered}.sql").write_text(ORDERED_SQL, encoding="utf-8")
        deploy.deploy_views(profile, deploy.plan_views(profile, [source, ordered]))
        declared = f'source = "{source}"\nmode = "replace"\n'
        (repo / "tables" / f"{table}.toml").write_text(declared, encoding="utf-8")
        materialize.materialize_tables(profile, materialize.plan_tables(profile, [table]))
        yield SimpleNamespace(
            profile=profile,
            client=client,
            repo=repo,
            out=tmp_path / "out",
            source=source,
            ordered=ordered,
            table=table,
            declare=declare,
            exported=exported,
        )
    finally:
        left = clean(client, custom, names)
        client.close()
        if left:
            pytest.fail(f"{left} test objects were not deleted: look for the prefix {PREFIX}")


def by_id(rows):
    return sorted(rows, key=lambda row: row["example_id"])


@pytest.mark.parametrize("origin", ["source", "table"])
def test_a_view_and_a_table_are_exported_in_the_four_formats(live, origin):
    """Righe e colonne di ogni file sono quelle dell'origine, per la vista e per la tabella."""
    for fmt in FORMATS:
        live.declare(f"example_{origin}_{fmt}", getattr(live, origin), fmt)

    checked = exports.check_exports(live.profile)
    report = live.exported()

    assert [result.outcome for result in checked] == ["valid"] * len(FORMATS)
    assert [item.outcome for item in report.exports] == ["written"] * len(FORMATS)
    assert [item.rows for item in report.exports] == [len(ROWS)] * len(FORMATS)
    assert {item.source_kind for item in report.exports} == {
        "view" if origin == "source" else "table"
    }
    assert all(item.warnings == () for item in report.exports)
    for item in report.exports:
        rows = read_rows(live.out / item.file, item.format)
        assert [list(row) for row in rows] == [COLUMNS] * len(ROWS)
        assert by_id(rows) == ROWS
    assert sorted(path.name for path in live.out.iterdir()) == sorted(
        item.file for item in report.exports
    )


def test_a_dated_export_has_the_day_in_its_name(live):
    text = f'source = "{live.source}"\nformat = "csv"\ndated = true\n'
    (live.repo / "exports" / "example_dated.toml").write_text(text, encoding="utf-8")

    (item,) = live.exported().exports

    assert item.day is not None
    assert item.file == f"example_dated_{item.day.isoformat()}.csv"
    assert (live.out / item.file).is_file()


def test_what_bigquery_does_not_document(live, capsys):
    """Non asserisce: scrive gli esiti da annotare in ``tasks.md``."""
    live.declare("example_ordered", live.ordered, "csv")
    (item,) = live.exported().exports
    found = [row["example_id"] for row in read_rows(live.out / item.file, "csv")]
    settings = live.profile.settings
    reference = DatasetReference(settings.project, settings.custom_dataset)
    try:
        # Un job si ritrova solo nella sua località, che è quella del dataset letto.
        dataset = live.client.get_dataset(reference)
        billed = live.client.get_job(item.job_id, location=dataset.location).total_bytes_billed
    except Exception as exc:
        billed = f"not read ({type(exc).__name__})"
    kept = found == ORDERED_IDS

    with capsys.disabled():
        print(f"\nrows of a view with ORDER BY keep their order in the file: {kept}")
        print(f"bytes billed reported: {item.bytes_billed}; of the job: {billed}")
