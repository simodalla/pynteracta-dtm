# SPDX-License-Identifier: Apache-2.0
"""Esportazioni dichiarate: le dichiarazioni di ``exports/``.

Un'esportazione scrive su file le righe di una vista o di una tabella del repository dei contenuti,
così come è pubblicata nel dataset personalizzato. È dichiarata da un file ``exports/<nome>.toml``;
i file li scrive :mod:`pynteracta_dtm.export_run`.
"""

from __future__ import annotations

from pynteracta_dtm._exports import ExportDeclaration

__all__ = ["ExportDeclaration"]
