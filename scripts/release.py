# SPDX-License-Identifier: Apache-2.0
"""Controlli e note del workflow di rilascio (spec 14).

Uso, dalla radice del repository::

    uv run python scripts/release.py check-tag v0.2.0
    uv run python scripts/release.py notes 0.2.0

- `check-tag`: il tag coincide con la versione scritta nel sorgente, il commit corrente sta su
  `main` e `CHANGELOG.md` ha la sezione di quella versione. Riporta tutti i problemi insieme.
- `notes`: stampa la sezione di `CHANGELOG.md` di una versione, per la release di GitHub.

Lo lancia `.github/workflows/release.yml`; la procedura è in `CONTRIBUTING.md`. Usa solo la
libreria standard, più `git` lanciato come comando.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
VERSION_FILE = Path("src/pynteracta_dtm/__init__.py")
CHANGELOG = "CHANGELOG.md"
MAIN_REF = "origin/main"
# `git merge-base --is-ancestor` esce con 1 per dire "no"; ogni altro codice è un guasto.
NOT_ANCESTOR = 1


class ReleaseError(Exception):
    """Il rilascio non può proseguire; il messaggio dice perché."""


def read_version(root: Path) -> str:
    """Legge ``__version__`` dal sorgente, non dal pacchetto installato nell'ambiente."""
    text = (root / VERSION_FILE).read_text(encoding="utf-8")
    match = re.search(r'^__version__ = "([^"]+)"$', text, re.MULTILINE)
    if match is None:
        raise ReleaseError(f"no __version__ found in {VERSION_FILE}")
    return match.group(1)


def release_notes(root: Path, version: str) -> str:
    """Restituisce la sezione di ``version`` di ``CHANGELOG.md``, senza il titolo."""
    path = root / CHANGELOG
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    # Le sezioni cominciano con "## [X.Y.Z]": il primo pezzo è l'intestazione del file.
    for section in re.split(r"^## ", text, flags=re.MULTILINE)[1:]:
        heading, _, body = section.partition("\n")
        if heading.startswith(f"[{version}]"):
            return body.strip() + "\n"
    raise ReleaseError(f"{CHANGELOG} has no section for {version}")


def is_on_main(root: Path) -> bool:
    """Dice se il commit corrente appartiene a ``origin/main``."""
    command = ["git", "merge-base", "--is-ancestor", "HEAD", MAIN_REF]
    completed = subprocess.run(command, cwd=root, capture_output=True, text=True, check=False)
    if completed.returncode not in (0, NOT_ANCESTOR):
        raise ReleaseError(f"`{' '.join(command)}` failed: {completed.stderr.strip()}")
    return completed.returncode == 0


def tag_problems(root: Path, tag: str) -> list[str]:
    """Problemi che impediscono di pubblicare ``tag``; lista vuota se tutto va bene."""
    version = read_version(root)
    problems = []
    if tag != f"v{version}":
        problems.append(f"tag {tag} does not match version {version} in {VERSION_FILE}")
    if not is_on_main(root):
        problems.append(f"the commit of tag {tag} is not on main")
    try:
        release_notes(root, version)
    except ReleaseError as error:
        problems.append(str(error))
    return problems


def _check_tag(arguments: argparse.Namespace) -> None:
    problems = tag_problems(arguments.root, arguments.tag)
    if problems:
        raise ReleaseError("\n".join(problems))
    print(f"release: {arguments.tag} can be published")


def _notes(arguments: argparse.Namespace) -> None:
    sys.stdout.write(release_notes(arguments.root, arguments.version))


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="release.py", description="Checks of the release workflow."
    )
    parser.add_argument("--root", type=Path, default=REPO_ROOT, help="repository root")
    commands = parser.add_subparsers(required=True, metavar="COMMAND")

    check_tag = commands.add_parser("check-tag", help="check that a tag can be published")
    check_tag.add_argument("tag")
    check_tag.set_defaults(run=_check_tag)

    notes = commands.add_parser("notes", help="print the changelog section of a version")
    notes.add_argument("version")
    notes.set_defaults(run=_notes)
    return parser


def main(argv: list[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    try:
        arguments.run(arguments)
    except ReleaseError as error:
        for line in str(error).splitlines():
            print(f"release: {line}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
