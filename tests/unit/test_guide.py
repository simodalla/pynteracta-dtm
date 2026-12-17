# SPDX-License-Identifier: Apache-2.0
"""La guida per gli agenti: ``guide`` (spec 06)."""

from __future__ import annotations

import json
import re

import pytest
from typer.main import get_command
from typer.testing import CliRunner

from pynteracta_dtm import __version__, content
from pynteracta_dtm.cli import _common, app
from pynteracta_dtm.cli._common import EXIT_SUCCESS

# I comandi citati stanno in codice: "`views check …`" o "pynteracta-dtm views check …".
GROUPS = {"auth", "catalog", "config", "content", "views"}
CITED = re.compile(r"(?:pynteracta-dtm |`)((?:auth|catalog|config|content|views) [a-z]+)\b")
CITED_ROOT = re.compile(r"pynteracta-dtm (?:--output json )?([a-z]+)\b")

runner = CliRunner()


def known_commands():
    root = get_command(app).commands
    nested = {f"{g} {name}" for g in GROUPS for name in root[g].commands}
    return nested | set(root)


@pytest.fixture
def unreadable_config(tmp_path, monkeypatch, fake_bigquery):
    """Un file di configurazione non valido: chi lo leggesse uscirebbe con un errore."""
    path = tmp_path / "broken.toml"
    path.write_text("not toml [", encoding="utf-8")
    yield ["--config-file", str(path)]
    assert fake_bigquery.built == 0


@pytest.mark.criterio("06-C02")
def test_prints_the_guide_without_reading_the_profile(unreadable_config):
    result = runner.invoke(app, [*unreadable_config, "guide"])

    assert result.exit_code == EXIT_SUCCESS, result.stderr
    assert result.stdout == content.guide_text()
    assert result.stdout.startswith("# ")
    assert result.stderr == ""


@pytest.mark.criterio("06-C02")
@pytest.mark.criterio("06-C15")
def test_json_has_the_version_and_the_text(unreadable_config):
    result = runner.invoke(app, [*unreadable_config, "--output", "json", "guide"])

    assert result.exit_code == EXIT_SUCCESS
    assert json.loads(result.stdout) == {"version": __version__, "guide": content.guide_text()}


@pytest.mark.criterio("06-C02")
@pytest.mark.parametrize(
    "item",
    [
        "catalog list",
        "catalog schema",
        "catalog fields",
        "query",
        "preview",
        "content init",
        "views pull",
        "views check",
        "views diff",
        "AGENTS.md",
        "/* pynteracta-dtm",
        "description",
        "max_rows",
        "hidden_columns",
        "max_bytes_billed",
    ],
)
def test_guide_covers(item):
    assert item in content.guide_text()


@pytest.mark.criterio("06-C02")
def test_every_command_in_the_guide_exists():
    text = content.guide_text()
    cited = set(CITED.findall(text)) | set(CITED_ROOT.findall(text))

    assert cited
    assert cited <= known_commands()
    assert "views deploy" not in text


@pytest.mark.criterio("06-C02")
def test_guide_lists_every_exit_code():
    codes = {v for name, v in vars(_common).items() if name.startswith("EXIT_")}
    rows = re.findall(r"(?m)^\| (\d+) \|", content.guide_text())

    assert [int(row) for row in rows] == sorted(codes)


@pytest.mark.criterio("06-C02")
def test_the_example_in_the_guide_is_a_valid_view_file(tmp_path):
    (example,) = re.findall(r"```sql\n(.*?)```", content.guide_text(), re.DOTALL)
    path = tmp_path / "example_open_tasks.sql"
    path.write_text(example, encoding="utf-8")

    view = content.read_view_file(path)

    assert view.description
    assert view.sql.startswith("SELECT")
