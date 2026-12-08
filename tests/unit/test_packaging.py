# SPDX-License-Identifier: Apache-2.0
"""Pacchetto: versione unica e intestazione di licenza dei file sorgente (spec 01)."""

import tomllib
from importlib import metadata
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
SPDX_HEADER = "# SPDX-License-Identifier: Apache-2.0"
SOURCE_DIRS = ("src", "tests", "scripts")


def _python_files() -> list[Path]:
    return sorted(
        path
        for name in SOURCE_DIRS
        if (REPO_ROOT / name).is_dir()
        for path in (REPO_ROOT / name).rglob("*.py")
    )


@pytest.mark.criterio("01-C01")
def test_installed_version_matches_module_version():
    import pynteracta_dtm  # noqa: PLC0415

    assert metadata.version("pynteracta-dtm") == pynteracta_dtm.__version__


@pytest.mark.criterio("01-C11")
def test_python_files_are_found():
    # Senza file il test delle intestazioni passerebbe a vuoto.
    assert _python_files()


@pytest.mark.criterio("01-C11")
@pytest.mark.parametrize("path", _python_files(), ids=lambda p: str(p.relative_to(REPO_ROOT)))
def test_python_file_starts_with_spdx_header(path):
    first_line = path.read_text(encoding="utf-8").splitlines()[0]

    assert first_line == SPDX_HEADER


@pytest.mark.criterio("01-C17")
def test_sdist_is_built_from_the_package_source_only():
    # Un elenco di ciò che entra, non di ciò che resta fuori: i documenti del metodo, `.claude/`
    # e i file non tracciati della cartella di lavoro non finiscono nel pacchetto distribuito.
    # Il contenuto effettivo lo controlla `scripts/check_dist.py` sui pacchetti costruiti.
    pyproject = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    sdist = pyproject["tool"]["hatch"]["build"]["targets"]["sdist"]

    assert sdist == {"include": ["/src"]}
