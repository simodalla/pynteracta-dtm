# SPDX-License-Identifier: Apache-2.0
"""Sito di documentazione: build rigorosa e contenuto pubblicato (spec 01).

Il sito è pubblico. PRD, ADR e spec sono documenti interni del metodo e non devono finirci:
stanno in ``specs/``, fuori dalla cartella che MkDocs pubblica.
"""

import re
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
MKDOCS_CONFIG = REPO_ROOT / "mkdocs.yml"
INTERNAL_NAMES = frozenset({"prd", "adr", "specs"})
# Gli id dei requisiti e dei criteri compaiono solo nei documenti del metodo.
INTERNAL_ID = re.compile(r"\bRN?F-\d{3}\b|\b\d{2}-C\d{2}\b")


@pytest.fixture(scope="module")
def site(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Costruisce il sito in una cartella temporanea, in modalità rigorosa."""
    output = tmp_path_factory.mktemp("site")
    command = [sys.executable, "-m", "mkdocs", "build", "--strict"]
    command += ["-f", str(MKDOCS_CONFIG), "-d", str(output)]
    completed = subprocess.run(command, cwd=REPO_ROOT, capture_output=True, text=True, check=False)
    assert completed.returncode == 0, completed.stderr
    return output


@pytest.mark.criterio("01-C10")
@pytest.mark.parametrize("page", ["index.html", "installation/index.html"])
def test_site_has_home_and_installation(site, page):
    assert (site / page).is_file()


@pytest.mark.criterio("01-C10")
def test_site_is_declared_in_english(site):
    config = yaml.safe_load(MKDOCS_CONFIG.read_text(encoding="utf-8"))

    assert config["theme"]["language"] == "en"
    assert '<html lang="en"' in (site / "index.html").read_text(encoding="utf-8")


@pytest.mark.criterio("01-C10")
def test_site_does_not_publish_method_documents(site):
    published = [path.relative_to(site) for path in site.rglob("*") if path.is_file()]
    internal = [
        str(path)
        for path in published
        if INTERNAL_NAMES & set(re.split(r"[^a-z0-9]+", str(path).lower()))
    ]

    assert published
    assert internal == []


@pytest.mark.criterio("01-C10")
def test_site_pages_do_not_quote_requirements_or_criteria(site):
    pages = [*site.rglob("*.html"), site / "search" / "search_index.json"]
    quoting = [
        str(page.relative_to(site))
        for page in pages
        if INTERNAL_ID.search(page.read_text(encoding="utf-8"))
    ]

    assert quoting == []
