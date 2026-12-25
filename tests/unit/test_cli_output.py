# SPDX-License-Identifier: Apache-2.0
"""Formato e resa dell'uscita a video della CLI (spec 12)."""

from __future__ import annotations

import pytest
from bigquery_fakes import table_rows

from pynteracta_dtm.cli._common import print_json, print_table

NARROW = 80

# --- Resa a terminale -------------------------------------------------------------------------


@pytest.mark.criterio("12-C11")
def test_json_on_a_terminal_is_indented_and_readable(capsys):
    print_json({"title": "Attività d'esempio", "rows": [1, None], "empty": []})

    assert capsys.readouterr().out == (
        "{\n"
        '  "title": "Attività d\'esempio",\n'
        '  "rows": [\n'
        "    1,\n"
        "    null\n"
        "  ],\n"
        '  "empty": []\n'
        "}\n"
    )


@pytest.mark.criterio("12-C10")
def test_a_long_value_wraps_in_its_cell_on_a_terminal(capsys, monkeypatch):
    monkeypatch.setenv("COLUMNS", str(NARROW))
    value = "example " * 20

    print_table(["Id", "Title"], [[1, value]])

    out = capsys.readouterr().out
    rows = table_rows(out)
    assert len(rows) > 1
    assert [row[0] for row in rows] == ["1", *[""] * (len(rows) - 1)]
    assert " ".join(row[1] for row in rows) == value.strip()
    assert max(len(line) for line in out.splitlines()) <= NARROW
