# SPDX-License-Identifier: Apache-2.0
"""Controlli e note del workflow di rilascio (spec 14).

Uso, dalla radice del repository::

    uv run python scripts/release.py check-tag v0.2.0
    uv run python scripts/release.py notes 0.2.0
    uv run python scripts/release.py min-pynteracta
    uv run python scripts/release.py check-pypi 0.2.0 dist

- `check-tag`: il tag coincide con la versione scritta nel sorgente, il commit corrente sta su
  `main` e `CHANGELOG.md` ha la sezione di quella versione. Riporta tutti i problemi insieme.
- `notes`: stampa la sezione di `CHANGELOG.md` di una versione, per la release di GitHub.
- `min-pynteracta`: stampa la versione minima di `pynteracta` dichiarata in `pyproject.toml`.
- `check-pypi`: i file di una cartella sono gli stessi, per nome e contenuto, che PyPI ha per una
  versione. Legge soltanto, e aspetta per al più due minuti i file che compaiono in ritardo.

Lo lancia `.github/workflows/release.yml`; la procedura è in `CONTRIBUTING.md`. Usa solo la
libreria standard, più `git` lanciato come comando.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
import time
import tomllib
import urllib.error
import urllib.request
from http import HTTPStatus
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
VERSION_FILE = Path("src/pynteracta_dtm/__init__.py")
CHANGELOG = "CHANGELOG.md"
MAIN_REF = "origin/main"
# `git merge-base --is-ancestor` esce con 1 per dire "no"; ogni altro codice è un guasto.
NOT_ANCESTOR = 1
PYPI_URL = "https://pypi.org/pypi/pynteracta-dtm/{version}/json"
PYPI_WAIT_SECONDS = 120
PYPI_INTERVAL_SECONDS = 10
PYPI_TIMEOUT_SECONDS = 10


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


def min_pynteracta(root: Path) -> str:
    """Versione minima di ``pynteracta`` dichiarata tra le dipendenze del pacchetto."""
    pyproject = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
    for requirement in pyproject["project"]["dependencies"]:
        match = re.fullmatch(r"pynteracta(?:\[[^\]]*\])?\s*>=\s*([0-9.]+)(?:,.*)?", requirement)
        if match is not None:
            return match.group(1)
    raise ReleaseError("pyproject.toml declares no minimum version of pynteracta")


def published_files(version: str) -> dict[str, str]:
    """File che PyPI ha per ``version``, con il loro SHA-256; vuoto se la versione non c'è."""
    url = PYPI_URL.format(version=version)
    try:
        with urllib.request.urlopen(url, timeout=PYPI_TIMEOUT_SECONDS) as response:
            data = json.load(response)
    except urllib.error.HTTPError as error:
        if error.code == HTTPStatus.NOT_FOUND:
            return {}
        raise ReleaseError(f"cannot read {url}: {error}") from error
    except OSError as error:
        raise ReleaseError(f"cannot read {url}: {error}") from error
    return {item["filename"]: item["digests"]["sha256"] for item in data["urls"]}


def check_pypi(version: str, dist: Path) -> None:
    """Controlla che PyPI abbia per ``version`` proprio i file della cartella ``dist``.

    Un file che manca può comparire in ritardo, e si rilegge; uno diverso è subito un errore.
    """
    local = {
        path.name: hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(dist.iterdir())
        if path.is_file()
    }
    if not local:
        raise ReleaseError(f"no files in {dist}")
    deadline = time.monotonic() + PYPI_WAIT_SECONDS
    while True:
        remote = published_files(version)
        different = [name for name, digest in remote.items() if local.get(name) != digest]
        if different:
            raise ReleaseError(
                "\n".join(f"{name} on PyPI is not the file built here" for name in different)
            )
        missing = [name for name in local if name not in remote]
        if not missing:
            return
        if time.monotonic() + PYPI_INTERVAL_SECONDS > deadline:
            raise ReleaseError("\n".join(f"{name} is not on PyPI" for name in missing))
        time.sleep(PYPI_INTERVAL_SECONDS)


def _check_tag(arguments: argparse.Namespace) -> None:
    problems = tag_problems(arguments.root, arguments.tag)
    if problems:
        raise ReleaseError("\n".join(problems))
    print(f"release: {arguments.tag} can be published")


def _notes(arguments: argparse.Namespace) -> None:
    sys.stdout.write(release_notes(arguments.root, arguments.version))


def _min_pynteracta(arguments: argparse.Namespace) -> None:
    print(min_pynteracta(arguments.root))


def _check_pypi(arguments: argparse.Namespace) -> None:
    check_pypi(arguments.version, arguments.dist)
    print(f"release: PyPI has the files of {arguments.dist} for {arguments.version}")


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

    minimum = commands.add_parser(
        "min-pynteracta", help="print the minimum version of pynteracta declared by the package"
    )
    minimum.set_defaults(run=_min_pynteracta)

    pypi = commands.add_parser("check-pypi", help="check that PyPI has the files of a folder")
    pypi.add_argument("version")
    pypi.add_argument("dist", type=Path)
    pypi.set_defaults(run=_check_pypi)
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
