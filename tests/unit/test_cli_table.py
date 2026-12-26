# SPDX-License-Identifier: Apache-2.0
"""Tabelle a video: celle, intestazioni e titolo stampati alla lettera, senza markup di Rich."""

from __future__ import annotations

import io

import pytest
from bigquery_fakes import table_rows
from rich.console import Console

from pynteracta_dtm.cli import _common
from pynteracta_dtm.cli._common import print_table

LITERALS = ["x [/b] y", "a [foo] b", "[bold]c[/bold]", r"d \[foo] e", ":smile:"]


@pytest.mark.criterio("05-C01")
@pytest.mark.parametrize("text", LITERALS)
def test_cells_headers_and_title_are_literal(capsys, text):
    print_table([f"H {text}"], [[text]], title=f"T {text}")

    out = capsys.readouterr().out
    assert out.splitlines()[0].strip() == f"T {text}"
    assert f"H {text}" in out
    assert [text] in table_rows(out)


def test_none_is_an_empty_cell_and_other_values_are_text(capsys):
    print_table(["A", "B"], [[None, 1]])

    assert ["", "1"] in table_rows(capsys.readouterr().out)


def test_title_and_headers_keep_their_style(monkeypatch):
    stream = io.StringIO()
    console = Console(
        file=stream, force_terminal=True, color_system="standard", no_color=False, width=40
    )
    monkeypatch.setattr(_common, "Console", lambda: console)
    monkeypatch.setattr(_common, "stdout_is_terminal", lambda: True)

    print_table(["Header"], [["cell"]], title="Title")

    title, _, header, *_ = stream.getvalue().splitlines()
    assert "\x1b[3m" in title  # corsivo
    assert "\x1b[1m" in header  # grassetto
