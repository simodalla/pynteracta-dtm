# SPDX-License-Identifier: Apache-2.0
"""Un terminale simulato per la riga di avanzamento (spec 12).

Tiene il testo a video interpretando le poche sequenze che Rich usa per ridisegnare una riga: così
un test vede ciò che vedrebbe una persona, e non solo i caratteri scritti.
"""

from __future__ import annotations

import io
import re

_TOKEN = re.compile(r"\x1b\[(\??[0-9;]*)([A-Za-z])|([\r\n])|([^\x1b\r\n]+)")


class FakeTerminal(io.StringIO):
    """Uno standard error che dice di essere un terminale; ``seen`` ha ogni testo scritto."""

    def isatty(self) -> bool:
        return True

    def screen(self) -> list[str]:
        """Le righe a video, senza spazi in fondo e senza righe vuote alla fine."""
        lines = [""]
        row = column = 0
        for code, command, control, text in _TOKEN.findall(self.getvalue()):
            if control == "\r":
                column = 0
            elif control == "\n":
                row, column = row + 1, 0
                lines += [""] * (row + 1 - len(lines))
            elif text:
                line = lines[row].ljust(column)
                lines[row] = line[:column] + text + line[column + len(text) :]
                column += len(text)
            elif command == "A":
                row = max(0, row - int(code or 1))
            elif command == "K":
                lines[row] = ""
            elif command not in {"m", "h", "l"}:
                raise AssertionError(f"unexpected control sequence {code}{command}")
        while lines and not lines[-1].strip():
            lines.pop()
        return [line.rstrip() for line in lines]

    def cursor_visible(self) -> bool:
        """Se l'ultima sequenza sul cursore lo mostra, o se nessuna lo ha nascosto."""
        found = re.findall(r"\x1b\[\?25([hl])", self.getvalue())
        return not found or found[-1] == "h"
