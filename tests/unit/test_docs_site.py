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


CONFIGURATION_PAGE = REPO_ROOT / "docs" / "configuration.md"
FENCE = re.compile(r"```[a-z]*\n(.*?)```", re.DOTALL)
_KEYS = r"(?:project|read_dataset|custom_dataset)"
# Valori di progetto e dataset negli esempi: assegnazioni TOML o di shell, opzioni della CLI,
# argomenti di `config set` e coppie JSON.
EXAMPLE_VALUES = [
    re.compile(rf'(?m)^\s*(?:export\s+PYNTERACTA_DTM_)?{_KEYS}\s*=\s*"?([\w.-]+)"?\s*$', re.I),
    re.compile(r"--(?:project|read-dataset|custom-dataset)\s+([\w.-]+)"),
    re.compile(rf"config set {_KEYS}\s+([\w.-]+)"),
    re.compile(rf'"{_KEYS}":\s*(?:\{{"value":\s*)?"([^"]+)"'),
]


@pytest.mark.criterio("02-C16")
@pytest.mark.parametrize("page", ["configuration/index.html", "api/config/index.html"])
def test_site_has_configuration_and_api_pages(site, page):
    assert (site / page).is_file()


@pytest.mark.criterio("02-C16")
def test_api_page_documents_the_configuration_module(site):
    html = (site / "api" / "config" / "index.html").read_text(encoding="utf-8")

    for name in ("resolve_profile", "ResolvedProfile", "ConfigurationError", "Profile"):
        assert name in html


@pytest.mark.criterio("02-C16")
def test_configuration_examples_use_only_fake_values():
    blocks = FENCE.findall(CONFIGURATION_PAGE.read_text(encoding="utf-8"))
    values = [
        value for block in blocks for pattern in EXAMPLE_VALUES for value in pattern.findall(block)
    ]

    assert values
    assert [value for value in values if not value.startswith("example")] == []


AUTHENTICATION_PAGE = REPO_ROOT / "docs" / "authentication.md"
# Valori negli esempi della pagina di autenticazione: profili, percorsi delle sessioni, account,
# id del client, oltre a progetto e dataset.
AUTH_EXAMPLE_VALUES = [
    *EXAMPLE_VALUES,
    re.compile(r"--profile\s+([\w.-]+)"),
    re.compile(r'(?m)^\s*google_client_id\s*=\s*"([^"]+)"'),
    re.compile(r"([\w.+-]+@[\w.-]+)"),
]


@pytest.mark.criterio("03-C18")
@pytest.mark.parametrize("page", ["authentication/index.html", "api/auth/index.html"])
def test_site_has_authentication_pages(site, page):
    assert (site / page).is_file()


@pytest.mark.criterio("03-C18")
def test_api_page_documents_the_authentication_module(site):
    html = (site / "api" / "auth" / "index.html").read_text(encoding="utf-8")

    for name in ("login", "session_status", "bigquery_client", "AuthenticationError"):
        assert name in html


@pytest.mark.criterio("03-C18")
def test_authentication_examples_use_only_fake_values():
    blocks = FENCE.findall(AUTHENTICATION_PAGE.read_text(encoding="utf-8"))
    values = [
        value
        for block in blocks
        for pattern in AUTH_EXAMPLE_VALUES
        for value in pattern.findall(block)
    ]

    assert values
    fake = ("example", "000000000000-example.apps.googleusercontent.com", "user@example.com")
    assert [value for value in values if not value.startswith(fake)] == []


@pytest.mark.criterio("03-C18")
@pytest.mark.parametrize("page", ["README.md", "docs/index.md"])
def test_readme_and_home_mention_the_login(page):
    assert "auth login" in (REPO_ROOT / page).read_text(encoding="utf-8")
