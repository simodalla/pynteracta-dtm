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


def _requirements(extra: str | None = None) -> dict[str, str]:
    """I requisiti dichiarati nei metadati installati, per nome normalizzato."""
    found: dict[str, str] = {}
    for line in metadata.requires("pynteracta-dtm") or []:
        requirement, _, marker = line.partition(";")
        marker = marker.replace('"', "'").strip()
        if marker != ("" if extra is None else f"extra == '{extra}'"):
            continue
        name = requirement.split("[")[0].split(">")[0].split("<")[0].split("=")[0].strip()
        found[name.lower().replace("_", "-").replace(".", "-")] = requirement.strip()
    return found


@pytest.mark.criterio("05-C02")
def test_sqlglot_is_a_direct_dependency_below_the_next_major():
    requirement = _requirements()["sqlglot"]

    assert ">=30.40" in requirement
    assert "<31" in requirement


@pytest.mark.criterio("05-C12")
@pytest.mark.parametrize(
    ("extra", "names"),
    [
        ("yaml", {"ruamel-yaml"}),
        ("parquet", {"pyarrow"}),
        ("export", {"ruamel-yaml", "pyarrow"}),
    ],
)
def test_export_extras_are_declared(extra, names):
    assert set(_requirements(extra)) == names


@pytest.mark.criterio("14-C12")
def test_pynteracta_is_required_with_google_a_minimum_and_no_upper_bound():
    # Senza tetto una minore nuova di pynteracta non chiede un rilascio di questo pacchetto: la
    # compatibilità la prova il workflow di rilascio, con la minima e con l'ultima.
    assert _requirements()["pynteracta"] == "pynteracta[google]>=0.21.0"


@pytest.mark.criterio("14-C12")
def test_metadata_declare_alpha_status_and_the_changelog():
    package = metadata.metadata("pynteracta-dtm")
    statuses = [
        value
        for value in package.get_all("Classifier") or []
        if value.startswith("Development Status")
    ]

    assert statuses == ["Development Status :: 3 - Alpha"]
    assert "Changelog, https://github.com/simodalla/pynteracta-dtm/blob/main/CHANGELOG.md" in (
        package.get_all("Project-URL") or []
    )
