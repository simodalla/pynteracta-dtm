# SPDX-License-Identifier: Apache-2.0
"""Lettura su un datamart reale (spec 05), parte ripetibile e facoltativa della verifica.

Usa le variabili di ``tests/integration/conftest.py`` e in più, facoltative,
``DTM_IT_PREVIEW_TABLE`` e ``DTM_IT_PREVIEW_VIEW``: una tabella e una vista del dataset di
lettura per l'anteprima. Senza le variabili ``DTM_IT_*`` del profilo i test saltano; senza le
due facoltative salta solo la relativa anteprima. La query è piccola (``SELECT`` di costanti) e
le asserzioni guardano forme e conteggi, mai valori reali (RNF-003, RNF-007).
"""

import csv
import json
import os

import pytest

from pynteracta_dtm import export, reading
from pynteracta_dtm.config import resolve_profile

ENV = ("DTM_IT_PROFILE", "DTM_IT_PROJECT", "DTM_IT_READ_DATASET", "DTM_IT_CLIENT_ID")
TABLE_ENV = "DTM_IT_PREVIEW_TABLE"
VIEW_ENV = "DTM_IT_PREVIEW_VIEW"
SQL = (
    "SELECT n AS example_n, CONCAT('row-', CAST(n AS STRING)) AS example_text "
    "FROM UNNEST(GENERATE_ARRAY(1, 25)) AS n"
)
ROWS = 25
PREVIEW = 3


@pytest.fixture
def live_profile(tmp_path):
    """Il profilo della sessione reale, ricostruito in un file di configurazione temporaneo."""
    missing = [name for name in ENV if not os.environ.get(name)]
    if missing:
        pytest.skip(f"set {', '.join(missing)} to run the live reading test")
    name, project, dataset, client_id = (os.environ[var] for var in ENV)
    path = tmp_path / "config.toml"
    path.write_text(
        f'[profiles."{name}"]\n'
        f'project = "{project}"\n'
        f'read_dataset = "{dataset}"\n'
        f'google_client_id = "{client_id}"\n',
        encoding="utf-8",
    )
    return resolve_profile(name, config_file=path)


def test_dry_run_and_small_query(live_profile):
    plan = reading.dry_run(live_profile, SQL)
    result = reading.run_query(live_profile, SQL, max_rows=10)

    assert plan.statement_type == "SELECT"
    assert plan.over_limit is False
    assert [c.name for c in result.columns] == ["example_n", "example_text"]
    assert len(result.rows) == 10  # noqa: PLR2004
    assert result.total_rows == ROWS
    assert result.truncated is True
    assert result.job_id


@pytest.mark.parametrize("env", [TABLE_ENV, VIEW_ENV])
def test_preview(live_profile, env):
    name = os.environ.get(env)
    if not name:
        pytest.skip(f"set {env} to preview an object of the read dataset")

    result = reading.preview(live_profile, name, max_rows=PREVIEW)

    assert len(result.rows) <= PREVIEW
    assert result.columns
    assert result.source == ("table" if env == TABLE_ENV else "query")


@pytest.mark.parametrize("fmt", ["csv", "json", "yaml", "parquet"])
def test_export_in_every_format(live_profile, tmp_path, fmt):
    path = tmp_path / f"out.{fmt}"

    written = export.export_query(live_profile, SQL, path)

    assert written == ROWS
    if fmt == "csv":
        with path.open(encoding="utf-8", newline="") as handle:
            assert len(list(csv.DictReader(handle))) == ROWS
    elif fmt == "json":
        assert len(json.loads(path.read_text(encoding="utf-8"))) == ROWS
    elif fmt == "yaml":
        from ruamel.yaml import YAML  # noqa: PLC0415

        assert len(YAML(typ="safe", pure=True).load(path.read_text(encoding="utf-8"))) == ROWS
    else:
        import pyarrow.parquet as pq  # noqa: PLC0415

        assert pq.read_table(path).num_rows == ROWS
