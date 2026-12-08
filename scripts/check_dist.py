# SPDX-License-Identifier: Apache-2.0
"""Controlla i pacchetti costruiti da ``uv build`` (spec 01, criterio 01-C04).

Uso, dalla radice del repository::

    uv build
    uv run python scripts/check_dist.py dist

Verifica che la cartella contenga un sdist e un wheel, che entrambi portino ``LICENSE`` e
dichiarino Python >= 3.12, licenza Apache-2.0 e la versione scritta in
``src/pynteracta_dtm/__init__.py``, e che l'sdist contenga solo il sorgente del pacchetto e i
file di metadati (criterio 01-C17); poi installa il wheel in un ambiente virtuale temporaneo e
controlla che ``pynteracta-dtm --version`` risponda con quella versione.

Lo usano la CI e ``/sddpa:verifica``. Non è un test di pytest: l'installazione scarica le
dipendenze del wheel, e i test del giro normale non usano la rete. Usa solo la libreria standard,
più ``uv`` lanciato come comando.
"""

from __future__ import annotations

import re
import subprocess
import sys
import tarfile
import tempfile
import zipfile
from email.message import Message
from email.parser import Parser
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
VERSION_FILE = REPO_ROOT / "src" / "pynteracta_dtm" / "__init__.py"
DIST_NAME = "pynteracta_dtm"
COMMAND = "pynteracta-dtm"
REQUIRES_PYTHON = ">=3.12"
LICENSE_EXPRESSION = "Apache-2.0"
LICENSE_FILE = "LICENSE"
# Tutto ciò che un sdist può contenere fuori da `src/`. I documenti del metodo, `.claude/` e i
# file non tracciati della cartella di lavoro non ci devono finire (RNF-003).
SDIST_SOURCE_DIR = "src"
SDIST_TOP_LEVEL_FILES = frozenset(
    {LICENSE_FILE, "README.md", "pyproject.toml", "PKG-INFO", ".gitignore"}
)


class CheckError(Exception):
    """Un controllo sui pacchetti non è passato; il messaggio dice quale."""


def read_version() -> str:
    """Legge ``__version__`` dal sorgente senza importare il pacchetto.

    Importarlo darebbe la versione del pacchetto installato nell'ambiente, che può essere più
    vecchia dei file appena costruiti.
    """
    match = re.search(
        r'^__version__ = "([^"]+)"$', VERSION_FILE.read_text(encoding="utf-8"), re.MULTILINE
    )
    if match is None:
        raise CheckError(f"no __version__ found in {VERSION_FILE}")
    return match.group(1)


def single_file(dist_dir: Path, pattern: str) -> Path:
    """Restituisce l'unico file della cartella che corrisponde a ``pattern``."""
    found = sorted(dist_dir.glob(pattern))
    if len(found) != 1:
        names = ", ".join(path.name for path in found) or "none"
        raise CheckError(f"expected exactly one {pattern} in {dist_dir}, found: {names}")
    return found[0]


def check_metadata(text: str, version: str, origin: str) -> Message:
    """Controlla versione, Python richiesto e licenza nei metadati di un pacchetto."""
    metadata = Parser().parsestr(text)
    expected = {
        "Version": version,
        "Requires-Python": REQUIRES_PYTHON,
        "License-Expression": LICENSE_EXPRESSION,
    }
    for field, value in expected.items():
        if metadata[field] != value:
            raise CheckError(f"{origin}: {field} is {metadata[field]!r}, expected {value!r}")
    return metadata


def is_expected_in_sdist(name: str, root: str) -> bool:
    """Dice se un file dell'sdist è sorgente del pacchetto o uno dei file di metadati ammessi."""
    prefix, _, relative = name.partition("/")
    if prefix != root:
        return False
    return relative in SDIST_TOP_LEVEL_FILES or relative.startswith(f"{SDIST_SOURCE_DIR}/")


def check_sdist(sdist: Path, version: str) -> None:
    root = f"{DIST_NAME}-{version}"
    with tarfile.open(sdist) as archive:
        names = set(archive.getnames())
        for required in (f"{root}/{LICENSE_FILE}", f"{root}/PKG-INFO"):
            if required not in names:
                raise CheckError(f"{sdist.name}: {required} is missing")
        member = archive.extractfile(f"{root}/PKG-INFO")
        if member is None:
            raise CheckError(f"{sdist.name}: {root}/PKG-INFO is not a regular file")
        check_metadata(member.read().decode("utf-8"), version, sdist.name)
        files = [member.name for member in archive.getmembers() if not member.isdir()]
    unexpected = sorted(name for name in files if not is_expected_in_sdist(name, root))
    if unexpected:
        raise CheckError(
            f"{sdist.name}: {len(unexpected)} unexpected file(s), only {SDIST_SOURCE_DIR}/ and "
            f"{', '.join(sorted(SDIST_TOP_LEVEL_FILES))} may be included: {', '.join(unexpected)}"
        )


def check_wheel(wheel: Path, version: str) -> None:
    dist_info = f"{DIST_NAME}-{version}.dist-info"
    with zipfile.ZipFile(wheel) as archive:
        names = set(archive.namelist())
        for required in (f"{dist_info}/METADATA", f"{dist_info}/licenses/{LICENSE_FILE}"):
            if required not in names:
                raise CheckError(f"{wheel.name}: {required} is missing")
        metadata = check_metadata(
            archive.read(f"{dist_info}/METADATA").decode("utf-8"), version, wheel.name
        )
    if LICENSE_FILE not in (metadata.get_all("License-File") or []):
        raise CheckError(f"{wheel.name}: License-File does not list {LICENSE_FILE}")


def run(command: list[str]) -> subprocess.CompletedProcess[str]:
    """Lancia un comando e trasforma un'uscita diversa da zero in un errore del controllo."""
    completed = subprocess.run(command, capture_output=True, text=True, check=False)
    if completed.returncode != 0:
        raise CheckError(
            f"`{' '.join(command)}` exited with {completed.returncode}:\n{completed.stderr}"
        )
    return completed


def check_clean_install(wheel: Path, version: str) -> None:
    """Installa il wheel in un ambiente pulito e prova il comando."""
    with tempfile.TemporaryDirectory(prefix="pynteracta-dtm-check-") as temporary:
        venv = Path(temporary) / "venv"
        run(["uv", "venv", "--quiet", str(venv)])
        run(["uv", "pip", "install", "--quiet", "--python", str(venv), str(wheel)])
        bin_dir = venv / ("Scripts" if sys.platform == "win32" else "bin")
        output = run([str(bin_dir / COMMAND), "--version"]).stdout
    expected = f"{COMMAND} {version}\n"
    if output != expected:
        raise CheckError(f"`{COMMAND} --version` printed {output!r}, expected {expected!r}")


def main(argv: list[str]) -> int:
    dist_dir = Path(argv[1]) if len(argv) > 1 else REPO_ROOT / "dist"
    try:
        if not dist_dir.is_dir():
            raise CheckError(f"{dist_dir} is not a directory: run `uv build` first")
        version = read_version()
        sdist = single_file(dist_dir, "*.tar.gz")
        wheel = single_file(dist_dir, "*.whl")
        check_sdist(sdist, version)
        check_wheel(wheel, version)
        check_clean_install(wheel, version)
    except CheckError as error:
        print(f"check_dist: {error}", file=sys.stderr)
        return 1
    print(f"check_dist: {sdist.name} and {wheel.name} are fine ({COMMAND} {version})")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
