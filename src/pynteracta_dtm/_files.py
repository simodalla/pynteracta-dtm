# SPDX-License-Identifier: Apache-2.0
"""Scrittura atomica dei file: compaiono, o sostituiscono quelli di prima, solo se completi."""

from __future__ import annotations

import os
import secrets
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path

_TEMPORARY_ATTEMPTS = 100


def _temporary_file(path: Path) -> Path:
    """Crea un file temporaneo vuoto accanto a ``path``, con i permessi predefiniti dalla umask.

    Lo si crea con ``0o666`` e lascia al sistema l'applicazione della umask, che così non si
    legge né si cambia: cambiarla, anche per un attimo, varrebbe per tutti i thread.
    """
    for _ in range(_TEMPORARY_ATTEMPTS):
        candidate = path.parent / f".{path.name}.{secrets.token_hex(6)}.tmp"
        try:
            os.close(os.open(candidate, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o666))
        except FileExistsError:
            continue
        return candidate
    raise FileExistsError(f"no free temporary name next to '{path}'")


def _missing_parents(path: Path) -> list[Path]:
    """Le cartelle di ``path`` che non esistono ancora, dalla più vicina alla radice."""
    return [parent for parent in path.parents if not parent.exists()]


@contextmanager
def atomic(path: Path) -> Generator[Path]:
    """Un file temporaneo nella cartella di ``path``, che sostituisce ``path`` a blocco riuscito.

    Cartella e file temporaneo si creano subito, prima di ogni lettura: un percorso non
    scrivibile si scopre senza aver avviato query. Se il blocco fallisce, il file temporaneo e
    le cartelle create qui, se vuote, si eliminano. Il file finale ha i permessi del file che
    sostituisce, o quelli predefiniti dalla umask.
    """
    created = _missing_parents(path)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = _temporary_file(path)
    except BaseException:
        _remove_empty(created)
        raise
    try:
        yield temporary
        if path.exists():
            temporary.chmod(path.stat().st_mode & 0o7777)
        os.replace(temporary, path)
    except BaseException:
        temporary.unlink(missing_ok=True)
        _remove_empty(created)
        raise


def _remove_empty(folders: list[Path]) -> None:
    """Elimina le cartelle indicate, dalla più vicina alla radice, finché sono vuote."""
    for folder in folders:
        try:
            folder.rmdir()
        except OSError:
            return
