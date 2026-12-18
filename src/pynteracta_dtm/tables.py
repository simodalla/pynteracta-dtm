# SPDX-License-Identifier: Apache-2.0
"""Tabelle materializzate: dichiarazioni e loro controllo (spec 08).

Una tabella materializzata copia una vista del repository dei contenuti in una tabella del dataset
personalizzato. È dichiarata da un file ``tables/<nome>.toml``. Questo modulo legge e controlla le
dichiarazioni senza scrivere nulla; la copia la fa :mod:`pynteracta_dtm.materialize`.
"""

from __future__ import annotations

from pynteracta_dtm._tables import TableDeclaration

__all__ = ["TableDeclaration"]
