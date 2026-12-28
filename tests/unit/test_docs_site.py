# SPDX-License-Identifier: Apache-2.0
"""Sito di documentazione: build rigorosa e contenuto pubblicato (spec 01 e seguenti).

Il sito è pubblico. PRD, ADR e spec sono documenti interni del metodo e non devono finirci:
stanno in ``specs/``, fuori dalla cartella che il sito pubblica. Dalla spec 11 il sito è
costruito da Zensical in due lingue, e i controlli valgono anche per le traduzioni.
"""

import re
from pathlib import Path

import pytest
import yaml

from pynteracta_dtm import content, deploy, export_run, exports, materialize, tables, views
from pynteracta_dtm.cli.tasks import SHORT_FIELDS

REPO_ROOT = Path(__file__).resolve().parents[2]
MKDOCS_CONFIG = REPO_ROOT / "mkdocs.yml"
INTERNAL_NAMES = frozenset({"prd", "adr", "specs"})
# Gli id dei requisiti e dei criteri compaiono solo nei documenti del metodo.
INTERNAL_ID = re.compile(r"\bRN?F-\d{3}\b|\b\d{2}-C\d{2}\b")


@pytest.fixture(scope="module")
def site(built_site) -> Path:
    """Il sito costruito da ``docs_site.py build``, con le due lingue, in modalità rigorosa."""
    assert built_site.exit_code == 0, built_site.output
    return built_site.site


def with_translation(page: Path) -> list[Path]:
    """La pagina e, se c'è, la sua traduzione italiana: gli esempi sono gli stessi (spec 11)."""
    italian = page.with_name(page.name.removesuffix(".md") + ".it.md")
    return [page, italian] if italian.exists() else [page]


@pytest.mark.criterio("01-C10")
@pytest.mark.parametrize("page", ["index.html", "getting-started/installation/index.html"])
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
    pages = [*site.rglob("*.html"), *site.rglob("search.json")]
    quoting = [
        str(page.relative_to(site))
        for page in pages
        if INTERNAL_ID.search(page.read_text(encoding="utf-8"))
    ]

    assert quoting == []


CONFIGURATION_PAGE = REPO_ROOT / "docs" / "getting-started" / "configuration.md"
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
@pytest.mark.parametrize(
    "page", ["getting-started/configuration/index.html", "api/config/index.html"]
)
def test_site_has_configuration_and_api_pages(site, page):
    assert (site / page).is_file()


@pytest.mark.criterio("02-C16")
def test_api_page_documents_the_configuration_module(site):
    html = (site / "api" / "config" / "index.html").read_text(encoding="utf-8")

    for name in ("resolve_profile", "ResolvedProfile", "ConfigurationError", "Profile"):
        assert name in html


@pytest.mark.criterio("02-C16")
@pytest.mark.parametrize("page", with_translation(CONFIGURATION_PAGE), ids=lambda p: p.name)
def test_configuration_examples_use_only_fake_values(page):
    blocks = FENCE.findall(page.read_text(encoding="utf-8"))
    values = [
        value for block in blocks for pattern in EXAMPLE_VALUES for value in pattern.findall(block)
    ]

    assert values
    assert [value for value in values if not value.startswith("example")] == []


AUTHENTICATION_PAGE = REPO_ROOT / "docs" / "getting-started" / "authentication.md"
# Valori negli esempi della pagina di autenticazione: profili, percorsi delle sessioni, account,
# id del client, oltre a progetto e dataset.
AUTH_EXAMPLE_VALUES = [
    *EXAMPLE_VALUES,
    re.compile(r"--profile\s+([\w.-]+)"),
    re.compile(r'(?m)^\s*google_client_id\s*=\s*"([^"]+)"'),
    re.compile(r"([\w.+-]+@[\w.-]+)"),
]


@pytest.mark.criterio("03-C18")
@pytest.mark.parametrize(
    "page", ["getting-started/authentication/index.html", "api/auth/index.html"]
)
def test_site_has_authentication_pages(site, page):
    assert (site / page).is_file()


@pytest.mark.criterio("03-C18")
def test_api_page_documents_the_authentication_module(site):
    html = (site / "api" / "auth" / "index.html").read_text(encoding="utf-8")

    for name in ("login", "session_status", "bigquery_client", "AuthenticationError"):
        assert name in html


@pytest.mark.criterio("03-C18")
@pytest.mark.parametrize("page", with_translation(AUTHENTICATION_PAGE), ids=lambda p: p.name)
def test_authentication_examples_use_only_fake_values(page):
    blocks = FENCE.findall(page.read_text(encoding="utf-8"))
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


CATALOG_PAGE = REPO_ROOT / "docs" / "usage" / "catalog.md"
# Nomi negli esempi della pagina del catalogo: viste, colonne dei campi, oggetti, profili.
CATALOG_EXAMPLE_NAMES = [
    *EXAMPLE_VALUES,
    re.compile(r"\b(DATAMART_COMM[0-9]+_POST_M)\b"),
    re.compile(r"\b((?:id|wf)_[0-9]+_[\w]+)"),
    re.compile(r"catalog schema\s+([\w.-]+)"),
    re.compile(r"--profile\s+([\w.-]+)"),
    re.compile(r'resolve_profile\("([^"]+)"\)'),
    re.compile(r'"dataset_id":\s*"([^"]+)"'),
]


@pytest.mark.criterio("04-C13")
@pytest.mark.parametrize("page", ["usage/catalog/index.html", "api/catalog/index.html"])
def test_site_has_catalog_pages(site, page):
    assert (site / page).is_file()


@pytest.mark.criterio("04-C13")
def test_catalog_pages_are_in_the_navigation():
    config = yaml.safe_load(MKDOCS_CONFIG.read_text(encoding="utf-8"))
    pages = yaml.safe_dump(config["nav"])

    assert "catalog.md" in pages
    assert "api/catalog.md" in pages


@pytest.mark.criterio("04-C13")
def test_api_page_documents_the_catalog_module(site):
    html = (site / "api" / "catalog" / "index.html").read_text(encoding="utf-8")

    for name in ("list_objects", "table_schema", "field_map", "parse_columns", "ViewNameError"):
        assert name in html


@pytest.mark.criterio("04-C13")
@pytest.mark.parametrize("page", with_translation(CATALOG_PAGE), ids=lambda p: p.name)
def test_catalog_examples_use_only_fake_values(page):
    blocks = FENCE.findall(page.read_text(encoding="utf-8"))
    values = [
        value
        for block in blocks
        for pattern in CATALOG_EXAMPLE_NAMES
        for value in pattern.findall(block)
    ]

    assert values
    fake = ("example", "DATAMART_COMM1234_POST_M")
    assert [
        value for value in values if not value.startswith(fake) and "example" not in value
    ] == []


@pytest.mark.criterio("04-C13")
@pytest.mark.parametrize("page", ["README.md", "docs/index.md"])
def test_readme_and_home_mention_the_catalog(page):
    assert "catalog" in (REPO_ROOT / page).read_text(encoding="utf-8")


READING_PAGE = REPO_ROOT / "docs" / "usage" / "reading.md"
# Nomi negli esempi della pagina della lettura: oggetti, colonne, profili, file, oltre a progetto
# e dataset.
READING_EXAMPLE_NAMES = [
    *EXAMPLE_VALUES,
    re.compile(r"\bFROM\s+`?([\w.-]+)`?"),
    re.compile(r"preview\s+(?:--[\w-]+\s+\S+\s+)*([A-Za-z][\w.-]*)"),
    re.compile(r"--profile\s+([\w.-]+)"),
    re.compile(r"--hidden-columns\s+\"?([\w,]+)"),
    re.compile(r'resolve_profile\("([^"]+)"\)'),
    re.compile(r"(?m)^\s*hidden_columns\s*=\s*\[([^\]]*)\]"),
]


@pytest.mark.criterio("05-C19")
@pytest.mark.parametrize(
    "page", ["usage/reading/index.html", "api/reading/index.html", "api/export/index.html"]
)
def test_site_has_reading_pages(site, page):
    assert (site / page).is_file()


@pytest.mark.criterio("05-C19")
def test_reading_pages_are_in_the_navigation():
    config = yaml.safe_load(MKDOCS_CONFIG.read_text(encoding="utf-8"))
    pages = yaml.safe_dump(config["nav"])

    for page in ("reading.md", "api/reading.md", "api/export.md"):
        assert page in pages


@pytest.mark.criterio("05-C19")
@pytest.mark.parametrize(
    ("page", "names"),
    [
        ("reading", ("run_query", "dry_run", "preview", "iter_query", "ReadResult", "DryRun")),
        ("export", ("export_result", "export_query", "export_format", "EXPORT_FORMATS")),
    ],
)
def test_api_pages_document_the_public_names(site, page, names):
    html = (site / "api" / page / "index.html").read_text(encoding="utf-8")

    for name in names:
        assert name in html


@pytest.mark.criterio("05-C19")
def test_reading_page_covers_commands_limits_and_formats():
    text = READING_PAGE.read_text(encoding="utf-8")

    for item in (
        "query",
        "preview",
        "--dry-run",
        "--file",
        "--export",
        "--export-format",
        "max_bytes_billed",
        "max_rows",
        "hidden_columns",
        "csv",
        "json",
        "yaml",
        "parquet",
        "| 6 |",
    ):
        assert item in text, item


@pytest.mark.criterio("05-C19")
@pytest.mark.parametrize("page", with_translation(READING_PAGE), ids=lambda p: p.name)
def test_reading_examples_use_only_fake_values(page):
    blocks = FENCE.findall(page.read_text(encoding="utf-8"))
    values = [
        value
        for block in blocks
        for pattern in READING_EXAMPLE_NAMES
        for value in pattern.findall(block)
    ]

    assert values
    assert [value for value in values if "example" not in value.lower()] == []


@pytest.mark.criterio("05-C19")
def test_configuration_page_documents_the_reading_keys():
    text = CONFIGURATION_PAGE.read_text(encoding="utf-8")

    for item in (
        "max_rows",
        "hidden_columns",
        "PYNTERACTA_DTM_MAX_ROWS",
        "PYNTERACTA_DTM_HIDDEN_COLUMNS",
        "--max-rows",
        "--hidden-columns",
    ):
        assert item in text, item


@pytest.mark.criterio("05-C19")
@pytest.mark.parametrize(
    "page", ["README.md", "docs/index.md", "docs/getting-started/installation.md"]
)
def test_readme_home_and_installation_mention_reading_and_extras(page):
    text = (REPO_ROOT / page).read_text(encoding="utf-8")

    for item in ("query", "preview", "[yaml]", "[parquet]", "[export]"):
        assert item in text, item


@pytest.mark.criterio("05-C20")
@pytest.mark.parametrize(
    "page", [CONFIGURATION_PAGE, READING_PAGE], ids=["configuration", "reading"]
)
def test_pages_say_that_the_reading_limits_can_only_be_narrowed(page):
    text = " ".join(page.read_text(encoding="utf-8").split())

    assert "can only make them stricter" in text
    assert "union" in text
    assert "lowest" in text


VIEWS_PAGE = REPO_ROOT / "docs" / "usage" / "views.md"
# Nomi negli esempi della pagina delle viste: oggetti, viste e profili, oltre a progetto e dataset.
VIEWS_EXAMPLE_NAMES = [
    *EXAMPLE_VALUES,
    re.compile(r"\bFROM\s+`?([\w.-]+)`?"),
    re.compile(r"views (?:pull|check|diff|deploy)[ ]+(?:--[\w-]+[ ]+)*([A-Za-z][\w.-]*)"),
    re.compile(r"--content-dir\s+(\S+)"),
    re.compile(r"--profile\s+([\w.-]+)"),
    re.compile(r'resolve_profile\("([^"]+)"\)'),
    re.compile(r'"name":\s*"([^"]+)"'),
]


@pytest.mark.criterio("06-C18")
@pytest.mark.parametrize("page", ["usage/views/index.html", "api/views/index.html"])
def test_site_has_views_pages(site, page):
    assert (site / page).is_file()


@pytest.mark.criterio("06-C18")
def test_views_pages_are_in_the_navigation():
    config = yaml.safe_load(MKDOCS_CONFIG.read_text(encoding="utf-8"))
    pages = yaml.safe_dump(config["nav"])

    assert "- Views: usage/views.md" in pages
    assert "api/views.md" in pages


@pytest.mark.criterio("06-C18")
def test_api_page_documents_content_and_views(site):
    html = (site / "api" / "views" / "index.html").read_text(encoding="utf-8")

    for module in (content, views):
        for name in module.__all__:
            assert f'id="{module.__name__}.{name}"' in html, name


@pytest.mark.criterio("06-C18")
def test_views_page_covers_commands_format_and_exit_codes():
    text = VIEWS_PAGE.read_text(encoding="utf-8")

    for item in (
        "content init",
        "views pull",
        "views check",
        "views diff",
        "pynteracta-dtm guide",
        "--force",
        "--published",
        "--exit-code",
        "/* pynteracta-dtm",
        "AGENTS.md",
        "affected_by",
        "max_bytes_billed",
        "| 7 |",
        "| 8 |",
    ):
        assert item in text, item


@pytest.mark.criterio("06-C18")
@pytest.mark.criterio("06-C17")
@pytest.mark.parametrize("page", with_translation(VIEWS_PAGE), ids=lambda p: p.name)
def test_views_examples_use_only_fake_values(page):
    blocks = FENCE.findall(page.read_text(encoding="utf-8"))
    values = [
        value
        for block in blocks
        for pattern in VIEWS_EXAMPLE_NAMES
        for value in pattern.findall(block)
    ]

    assert values
    assert [value for value in values if "example" not in value.lower()] == []


@pytest.mark.criterio("06-C18")
def test_configuration_page_says_who_uses_content_dir():
    rows = [
        line
        for line in CONFIGURATION_PAGE.read_text(encoding="utf-8").splitlines()
        if line.startswith("| `content_dir`")
    ]

    assert len(rows) == 1
    assert "`content`" in rows[0]
    assert "`views`" in rows[0]


@pytest.mark.criterio("06-C18")
@pytest.mark.parametrize("page", ["README.md", "docs/index.md"])
def test_readme_and_home_mention_the_views(page):
    text = (REPO_ROOT / page).read_text(encoding="utf-8")

    for item in ("content init", "views pull", "views check", "views diff", "guide"):
        assert item in text, item


# --- Pubblicazione (spec 07) -----------------------------------------------------------------


@pytest.mark.criterio("07-C23")
def test_api_page_documents_deploy(site):
    html = (site / "api" / "views" / "index.html").read_text(encoding="utf-8")

    for name in deploy.__all__:
        assert f'id="{deploy.__name__}.{name}"' in html, name


@pytest.mark.criterio("07-C23")
def test_views_page_covers_deploy():
    _, _, text = VIEWS_PAGE.read_text(encoding="utf-8").partition("\n## Deploy the files\n")

    for item in (
        "views deploy",
        "--dry-run",
        "--yes",
        "--adopt",
        "--force",
        "downstream",
        "uncertain",
        "not_attempted",
        "bigquery.tables.update",
        "| 9 |",
        "| 10 |",
    ):
        assert item in text, item


@pytest.mark.criterio("07-C23")
def test_views_page_covers_the_news_of_check_and_diff():
    text = VIEWS_PAGE.read_text(encoding="utf-8")

    for item in ("`edited`", "without a name", "change type"):
        assert item in text, item


# Frasi che dicevano, o lasciavano intendere, che lo strumento non pubblica.
NOT_AVAILABLE = re.compile(
    r"not available yet|writes to BigQuery\. They read|does not say who made|only be read"
    r"|planned features — publishing|in later releases, creating views",
)


@pytest.mark.criterio("07-C23")
def test_no_page_says_that_views_cannot_be_published():
    pages = [REPO_ROOT / "README.md", *sorted((REPO_ROOT / "docs").rglob("*.md"))]

    for page in pages:
        text = " ".join(page.read_text(encoding="utf-8").split())
        assert NOT_AVAILABLE.findall(text) == [], page.name


@pytest.mark.criterio("07-C23")
@pytest.mark.parametrize("page", ["README.md", "docs/index.md"])
def test_readme_and_home_mention_deploy(page):
    assert "`views deploy`" in (REPO_ROOT / page).read_text(encoding="utf-8")


# --- Colonne non aggiornate (spec 13) --------------------------------------------------------

STALE_ANCHOR = "columns-that-bigquery-has-not-updated"
REFRESH_ANCHOR = "update-the-columns-of-a-view-that-did-not-change"


def section_of(page, anchor):
    """Il testo della sezione con questa ancora, su una riga sola; nelle pagine inglesi l'ancora
    viene dal titolo.
    """
    text = page.read_text(encoding="utf-8")
    title = anchor.replace("-", " ")
    heading = rf"^##+ (?:.*\{{ #{anchor} \}}|(?i:{title}))$"
    (found,) = re.findall(rf"(?ms){heading}\n(.*?)(?=^##+ |\Z)", text)
    return " ".join(found.split())


@pytest.mark.criterio("13-C16")
@pytest.mark.parametrize("page", with_translation(VIEWS_PAGE), ids=lambda p: p.name)
def test_views_page_explains_the_columns_that_bigquery_does_not_update(page):
    text = section_of(page, STALE_ANCHOR)

    for item in (
        "SELECT * FROM example_custom.example_tasks",
        "`catalog schema`",
        "`preview --fields`",
        "BigQuery still lists the old columns of the published view",
        "views deploy --refresh example_all_tasks",
        f"(#{REFRESH_ANCHOR})",
    ):
        assert item in text, item
    check = section_of(page, "check-the-views")
    for item in ('"columns": null', '"stale_schema": false', "`stale_schema`", "`columns`"):
        assert item in check, item
    assert f"(#{STALE_ANCHOR})" in check


@pytest.mark.criterio("13-C16")
@pytest.mark.parametrize("page", with_translation(VIEWS_PAGE), ids=lambda p: p.name)
def test_views_page_covers_refresh(page):
    text = section_of(page, REFRESH_ANCHOR)

    for item in (
        "views deploy example_all_tasks --refresh",
        "`refresh`",
        "`refreshed`",
        "`stale`",
        "`unchanged`",
        "`--adopt`",
        "`--force`",
        "(#when-two-texts-are-equal)",
        "`views check`",
    ):
        assert item in text, item
    _, _, deploy_text = page.read_text(encoding="utf-8").partition("{ #deploy-the-files }\n")
    if not deploy_text:
        _, _, deploy_text = page.read_text(encoding="utf-8").partition("\n## Deploy the files\n")
    for row in ("| `--refresh` |", "| `refresh` |", "| `refreshed` |", "| `stale` |"):
        assert row in deploy_text, row
    for item in ("`stale_schema`", "`downstream`", "refresh=True"):
        assert item in deploy_text, item


@pytest.mark.criterio("13-C16")
@pytest.mark.parametrize("page", with_translation(VIEWS_PAGE), ids=lambda p: p.name)
def test_views_page_says_what_happens_to_the_views_downstream(page):
    text = section_of(page, "views-that-depend-on-the-replaced-ones")

    for item in ("`stale_schema: true`", "`views deploy --refresh`", "`downstream`"):
        assert item in text, item


@pytest.mark.criterio("13-C16")
@pytest.mark.parametrize(
    ("page", "anchor"),
    [
        (path, anchor)
        for english, anchor in (
            (CATALOG_PAGE, "show-the-columns-of-a-table-or-view"),
            (READING_PAGE, "choose-the-columns"),
        )
        for path in with_translation(english)
    ],
    ids=lambda value: value.name if isinstance(value, Path) else "",
)
def test_catalog_and_reading_pages_point_to_the_views_page(page, anchor):
    text = section_of(page, anchor)

    assert f"(views.md#{STALE_ANCHOR})" in text
    assert "BigQuery" in text


@pytest.mark.criterio("13-C16")
def test_translations_of_the_views_page_keep_the_anchors():
    english = VIEWS_PAGE.read_text(encoding="utf-8")
    (italian,) = with_translation(VIEWS_PAGE)[1:]
    anchors = re.findall(r"(?m)^##+ .*\{ #([\w-]+) \}$", italian.read_text(encoding="utf-8"))

    titles = re.findall(r"(?m)^##+ (.+)$", english)
    assert len(anchors) == len(titles)
    assert {STALE_ANCHOR, REFRESH_ANCHOR} <= set(anchors)
    # Il titolo che c'era resta, per non cambiare l'ancora.
    assert "### Views that depend on the replaced ones\n" in english


# --- Tabelle materializzate (spec 08) --------------------------------------------------------


TABLES_PAGE = REPO_ROOT / "docs" / "usage" / "tables.md"
TABLES_EXAMPLE_NAMES = [
    *EXAMPLE_VALUES,
    re.compile(r"\bFROM\s+`?([\w.-]+)`?"),
    re.compile(r"tables (?:check|materialize)[ ]+(?:--[\w-]+[ ]+)*([A-Za-z][\w.-]*)"),
    re.compile(r'(?m)^source\s*=\s*"([^"]+)"'),
    re.compile(r"--profile\s+([\w.-]+)"),
    re.compile(r'resolve_profile\("([^"]+)"\)'),
    re.compile(r'"(?:name|source)":\s*"([^"]+)"'),
    re.compile(r"tables/([\w.-]+)\.toml"),
]


@pytest.mark.criterio("08-C23")
@pytest.mark.parametrize("page", ["usage/tables/index.html", "api/tables/index.html"])
def test_site_has_tables_pages(site, page):
    assert (site / page).is_file()


@pytest.mark.criterio("08-C23")
def test_tables_pages_are_in_the_navigation():
    config = yaml.safe_load(MKDOCS_CONFIG.read_text(encoding="utf-8"))
    pages = yaml.safe_dump(config["nav"])

    assert "- Tables: usage/tables.md" in pages
    assert "api/tables.md" in pages


@pytest.mark.criterio("08-C23")
def test_api_page_documents_tables_and_materialize(site):
    html = (site / "api" / "tables" / "index.html").read_text(encoding="utf-8")

    for module in (tables, materialize):
        for name in module.__all__:
            assert f'id="{module.__name__}.{name}"' in html, name


@pytest.mark.criterio("08-C23")
def test_tables_page_covers_commands_keys_modes_and_exit_codes():
    text = TABLES_PAGE.read_text(encoding="utf-8")

    for item in (
        "content init",
        "tables check",
        "tables materialize",
        "--dry-run",
        "--yes",
        "source",
        "mode",
        "description",
        "max_bytes_billed",
        "date_column",
        "timezone",
        "retention_days",
        '"replace"',
        '"history"',
        "bigquery.tables.create",
        "bigquery.tables.updateData",
        "bigquery.jobs.create",
        "default expiration",
        "systemd",
        "uncertain",
        "not_attempted",
        "| 6 |",
        "| 7 |",
        "| 9 |",
        "| 10 |",
    ):
        assert item in text, item


@pytest.mark.criterio("08-C24")
@pytest.mark.parametrize("page", with_translation(TABLES_PAGE), ids=lambda p: p.name)
def test_tables_examples_use_only_fake_values(page):
    blocks = FENCE.findall(page.read_text(encoding="utf-8"))
    values = [
        value
        for block in blocks
        for pattern in TABLES_EXAMPLE_NAMES
        for value in pattern.findall(block)
    ]

    assert values
    assert [value for value in values if "example" not in value.lower()] == []


@pytest.mark.criterio("08-C23")
@pytest.mark.parametrize("page", ["README.md", "docs/index.md"])
def test_readme_and_home_mention_the_tables(page):
    text = (REPO_ROOT / page).read_text(encoding="utf-8")

    assert "`tables check`" in text
    assert "`tables materialize`" in text


@pytest.mark.criterio("08-C23")
def test_views_page_says_that_content_init_creates_tables():
    assert "`tables/`" in VIEWS_PAGE.read_text(encoding="utf-8")


@pytest.mark.criterio("08-C23")
def test_configuration_page_says_that_tables_use_content_dir():
    (row,) = [
        line
        for line in CONFIGURATION_PAGE.read_text(encoding="utf-8").splitlines()
        if line.startswith("| `content_dir`")
    ]

    assert "`tables`" in row


# --- Esportazioni dichiarate (spec 09) -------------------------------------------------------


EXPORTS_PAGE = REPO_ROOT / "docs" / "usage" / "exports.md"
EXPORTS_EXAMPLE_NAMES = [
    *EXAMPLE_VALUES,
    re.compile(r"\bFROM\s+`?([\w.-]+)`?"),
    re.compile(r"export (?:check|run)[ ]+(?:--[\w-]+[ ]+)*([A-Za-z][\w.-]*)"),
    re.compile(r'(?m)^source\s*=\s*"([^"]+)"'),
    re.compile(r"--profile\s+([\w.-]+)"),
    re.compile(r"(?:--export-dir|export_dir)\s+(\S+)"),
    re.compile(r'resolve_profile\("([^"]+)"\)'),
    re.compile(r'"(?:name|source|file|directory)":\s*"([^"]+)"'),
    re.compile(r"exports/([\w.-]+)\.toml"),
]


@pytest.mark.criterio("09-C24")
@pytest.mark.parametrize("page", ["usage/exports/index.html", "api/exports/index.html"])
def test_site_has_exports_pages(site, page):
    assert (site / page).is_file()


@pytest.mark.criterio("09-C24")
def test_exports_pages_are_in_the_navigation():
    config = yaml.safe_load(MKDOCS_CONFIG.read_text(encoding="utf-8"))
    pages = yaml.safe_dump(config["nav"])

    assert "- Exports: usage/exports.md" in pages
    assert "api/exports.md" in pages


@pytest.mark.criterio("09-C24")
def test_api_page_documents_exports_and_export_run(site):
    html = (site / "api" / "exports" / "index.html").read_text(encoding="utf-8")

    for module in (exports, export_run):
        for name in module.__all__:
            assert f'id="{module.__name__}.{name}"' in html, name
    for name in ("check_exports", "plan_exports", "run_exports", "ExportPlanError"):
        assert name in html


@pytest.mark.criterio("09-C24")
def test_exports_page_covers_declarations_commands_and_exit_codes():
    text = EXPORTS_PAGE.read_text(encoding="utf-8")

    for item in (
        "content init",
        "exports/<export name>.toml",
        "export check",
        "export run",
        "--dry-run",
        "`source`",
        "`format`",
        "`dated`",
        "`timezone`",
        "`max_bytes_billed`",
        '"csv"',
        '"json"',
        '"yaml"',
        '"parquet"',
        "<name>.<extension>",
        "<name>_<YYYY-MM-DD>.<extension>",
        "`export_dir`",
        "PYNTERACTA_DTM_EXPORT_DIR",
        "--export-dir",
        "views diff",
        "systemd",
        "tables materialize",
        "bigquery.jobs.create",
        "over_limit",
        "not_attempted",
        "| 1 |",
        "| 2 |",
        "| 3 |",
        "| 4 |",
        "| 5 |",
        "| 6 |",
        "| 7 |",
    ):
        assert item in text, item


@pytest.mark.criterio("09-C24")
def test_exports_page_speaks_of_personal_data_and_retention():
    text = " ".join(EXPORTS_PAGE.read_text(encoding="utf-8").split())

    assert "## Personal data in the files" in EXPORTS_PAGE.read_text(encoding="utf-8")
    assert "can contain personal data" in text
    assert "never deletes a file" in text
    assert "your organisation decides how long the files are kept" in text
    assert "`hidden_columns` and `max_rows` do not apply" in text
    assert "umask" in text


@pytest.mark.criterio("09-C25")
@pytest.mark.parametrize("page", with_translation(EXPORTS_PAGE), ids=lambda p: p.name)
def test_exports_examples_use_only_fake_values(page):
    blocks = FENCE.findall(page.read_text(encoding="utf-8"))
    values = [
        value
        for block in blocks
        for pattern in EXPORTS_EXAMPLE_NAMES
        for value in pattern.findall(block)
    ]

    assert values
    assert [value for value in values if "example" not in value.lower()] == []


@pytest.mark.criterio("09-C24")
def test_configuration_page_describes_export_dir():
    text = CONFIGURATION_PAGE.read_text(encoding="utf-8")
    (row,) = [line for line in text.splitlines() if line.startswith("| `export_dir`")]

    assert "`export run`" in row
    assert "exports.md" in row
    for item in ("PYNTERACTA_DTM_EXPORT_DIR", "--export-dir", 'export_dir = "~/example-exports"'):
        assert item in text, item
    (content_row,) = [line for line in text.splitlines() if line.startswith("| `content_dir`")]
    assert "`export`" in content_row


@pytest.mark.criterio("09-C24")
@pytest.mark.parametrize("page", ["README.md", "docs/index.md"])
def test_readme_and_home_mention_the_exports(page):
    text = (REPO_ROOT / page).read_text(encoding="utf-8")

    assert "`export check`" in text
    assert "`export run`" in text


@pytest.mark.criterio("09-C24")
def test_views_and_tables_pages_point_to_the_exports():
    assert "`exports/`" in VIEWS_PAGE.read_text(encoding="utf-8")
    assert "exports.md" in VIEWS_PAGE.read_text(encoding="utf-8")
    assert "exports.md" in TABLES_PAGE.read_text(encoding="utf-8")
    assert "export run" in TABLES_PAGE.read_text(encoding="utf-8")


# --- Letture tipizzate dei task (spec 10) ----------------------------------------------------

TASKS_PAGE = REPO_ROOT / "docs" / "usage" / "tasks.md"


@pytest.mark.criterio("10-C16")
@pytest.mark.parametrize("page", ["usage/tasks/index.html", "api/tasks/index.html"])
def test_site_has_tasks_pages(site, page):
    assert (site / page).is_file()


@pytest.mark.criterio("10-C16")
def test_tasks_pages_are_in_the_navigation():
    config = yaml.safe_load(MKDOCS_CONFIG.read_text(encoding="utf-8"))
    pages = yaml.safe_dump(config["nav"])

    assert "- Tasks: usage/tasks.md" in pages
    assert "api/tasks.md" in pages


@pytest.mark.criterio("10-C12")
@pytest.mark.criterio("10-C16")
def test_api_page_documents_the_tasks_module(site):
    from pynteracta_dtm import tasks  # noqa: PLC0415

    html = (site / "api" / "tasks" / "index.html").read_text(encoding="utf-8")

    for name in tasks.__all__:
        assert f'id="pynteracta_dtm.tasks.{name}"' in html, name
    for name in ("ViewSchemaError", "TaskNotFoundError", "TaskFilterError", "HiddenFieldsError"):
        assert name in html


@pytest.mark.criterio("10-C16")
def test_tasks_page_covers_fields_filters_zones_and_exit_codes():
    text = TASKS_PAGE.read_text(encoding="utf-8")

    for item in (
        "tasks list",
        "tasks get",
        "FACT_TASK",
        "DATAMART_STATI_ACTUAL_CORE",
        "DIM_UTENTE",
        "DIM_GROUP",
        "`due_at`",
        "`DATA_ASSEGNAZIONE`",
        "`state`",
        "`community_id`",
        "--names",
        "hidden_columns",
        "max_rows",
        "--timezone",
        "UTC",
        "--state",
        "--community",
        "--assignee-user",
        "--assignee-group",
        "--post",
        "--due-from",
        "--due-to",
        "--modified-since",
        "--include-deleted",
        "--export",
        "list_tasks",
        "iter_tasks",
        "get_task",
        "export_tasks",
        "| 1 |",
        "| 2 |",
        "| 3 |",
        "| 4 |",
        "| 5 |",
        "| 6 |",
        "| 7 |",
    ):
        assert item in text, item
    assert "same ids as the Interacta API" in " ".join(text.split())


TASKS_EXAMPLE_NAMES = [
    re.compile(r"--profile\s+([\w.-]+)"),
    re.compile(r'resolve_profile\("([^"]+)"\)'),
    re.compile(r"--export\s+(\S+)"),
    re.compile(r'"(?:title|community_name|assignee_\w+)":\s*"([^"]+)"'),
]


@pytest.mark.criterio("10-C16")
@pytest.mark.parametrize("page", with_translation(TASKS_PAGE), ids=lambda p: p.name)
def test_tasks_examples_use_only_fake_values(page):
    blocks = FENCE.findall(page.read_text(encoding="utf-8"))
    values = [
        value
        for block in blocks
        for pattern in TASKS_EXAMPLE_NAMES
        for value in pattern.findall(block)
    ]

    assert values
    assert [value for value in values if "example" not in value.lower()] == []


@pytest.mark.criterio("10-C16")
@pytest.mark.parametrize("page", ["README.md", "docs/index.md"])
def test_readme_and_home_mention_the_tasks(page):
    text = (REPO_ROOT / page).read_text(encoding="utf-8")

    assert "`tasks list`" in text
    assert "`tasks get`" in text


@pytest.mark.criterio("10-C16")
def test_reading_page_points_to_the_tasks():
    assert "tasks.md" in READING_PAGE.read_text(encoding="utf-8")


# --- Opzioni, uscita e avanzamento (spec 12) -------------------------------------------------


def _texts(*names: str) -> list[tuple[str, str]]:
    """Ogni pagina con la sua traduzione, su una riga sola."""
    pages = [page for name in names for page in with_translation(REPO_ROOT / name)]
    assert len(pages) == 2 * len(names)
    return [(page.name, " ".join(page.read_text(encoding="utf-8").split())) for page in pages]


@pytest.mark.criterio("12-C18")
def test_the_configuration_page_describes_output_and_progress():
    for name, text in _texts("docs/getting-started/configuration.md"):
        for item in (
            "`PYNTERACTA_DTM_OUTPUT`",
            "pynteracta-dtm config show --output json",
            "`-o`",
            "`-h`",
            "`-V`",
            "`-y`",
            "`1.0 GiB`",
            "Copying example_table (2 of 5) 1m12s",
        ):
            assert item in text, (name, item)


@pytest.mark.criterio("12-C18")
def test_the_configuration_page_says_what_changes(site):
    for page in ("getting-started/configuration", "it/getting-started/configuration"):
        html = (site / page / "index.html").read_text(encoding="utf-8")
        for anchor in ("output-format", "tables-and-json", "progress", "what-changed"):
            assert f'id="{anchor}"' in html, (page, anchor)


@pytest.mark.criterio("12-C18")
def test_the_reading_and_tasks_pages_describe_the_fields():
    for name, text in _texts("docs/usage/reading.md", "docs/usage/tasks.md"):
        assert "`--fields`" in text, name
        assert re.search(r"pynteracta-dtm [^`]*--fields \w+,\w+", text), name
        assert 'fields=("' in text, name
        assert "FieldSelectionError" in text, name


@pytest.mark.criterio("12-C18")
def test_the_tasks_page_lists_the_fields_of_the_table():
    for name, text in _texts("docs/usage/tasks.md"):
        listed = ", ".join(f"`{field}`" for field in SHORT_FIELDS[:8])
        assert listed in text, name


@pytest.mark.criterio("12-C18")
@pytest.mark.parametrize("page", ["docs/usage/views.md", "docs/usage/tables.md"])
def test_the_pages_of_the_writes_name_the_short_form_of_yes(page):
    for name, text in _texts(page):
        assert "`--yes`, `-y`" in text, name


@pytest.mark.criterio("12-C18")
@pytest.mark.parametrize("page", ["docs/index.md", "README.md"])
def test_the_presentations_name_output_and_fields(page):
    for name, text in _texts(page):
        assert "`PYNTERACTA_DTM_OUTPUT`" in text, name
        assert "`--fields`" in text, name


# --- Installazione da PyPI (spec 14) ------------------------------------------------------------

INSTALLATION = REPO_ROOT / "docs" / "getting-started" / "installation.md"
INSTALL_COMMANDS = [
    # per nome, con i tre strumenti
    "uv tool install pynteracta-dtm",
    "pipx install pynteracta-dtm",
    "python -m pip install pynteracta-dtm",
    # con gli extra
    'uv tool install "pynteracta-dtm[export]"',
    'pipx install "pynteracta-dtm[export]"',
    'python -m pip install "pynteracta-dtm[parquet]"',
    # da git a PyPI: senza `--upgrade` uv terrebbe la versione installata da git
    "uv tool install --upgrade pynteracta-dtm",
    # una versione precisa, quella successiva, il ritorno alla precedente
    'uv tool install "pynteracta-dtm==0.2.0"',
    'uv tool install "pynteracta-dtm==0.2.1"',
]


@pytest.mark.criterio("14-C14")
@pytest.mark.parametrize("page", with_translation(INSTALLATION), ids=lambda page: page.name)
@pytest.mark.parametrize("command", INSTALL_COMMANDS)
def test_installation_guide_has_the_command(page, command):
    assert command in page.read_text(encoding="utf-8").splitlines()


@pytest.mark.criterio("14-C14")
def test_installation_guide_is_translated():
    assert len(with_translation(INSTALLATION)) == len(["en", "it"])


@pytest.mark.criterio("14-C14")
@pytest.mark.parametrize("page", with_translation(INSTALLATION), ids=lambda page: page.name)
def test_installation_guide_goes_back_to_the_previous_version(page):
    lines = page.read_text(encoding="utf-8").splitlines()
    pins = [line for line in lines if line.startswith('uv tool install "pynteracta-dtm==')]

    # installa la 0.2.0, passa alla 0.2.1, torna alla 0.2.0
    assert [line.split("==")[1].rstrip('"') for line in pins] == ["0.2.0", "0.2.1", "0.2.0"]


@pytest.mark.criterio("14-C14")
@pytest.mark.parametrize("page", with_translation(INSTALLATION), ids=lambda page: page.name)
def test_installation_guide_no_longer_installs_from_git(page):
    text = page.read_text(encoding="utf-8")

    assert "git+https" not in text
    assert "not published on PyPI" not in text
    assert "non è ancora pubblicato" not in text
    assert "https://pypi.org/project/pynteracta-dtm/" in text
