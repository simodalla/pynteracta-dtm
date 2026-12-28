# SPDX-License-Identifier: Apache-2.0
"""Sito della documentazione in due lingue: confronto delle lingue, build e indirizzi (spec 11).

I test riprendono quelli di ``tests/unit/test_docs_site.py`` di ``pynteracta`` (spec 22 e 24 di
quel repository). I casi d'errore usano mini-siti in ``tmp_path``; i test sul sito del
repository usano la build condivisa di ``built_site``.
"""

from __future__ import annotations

import json
import re
import textwrap
import threading
import tomllib
import urllib.request
from html.parser import HTMLParser
from http import HTTPStatus
from pathlib import Path
from types import ModuleType

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]

# Estensioni Markdown dei mini-siti: le stesse famiglie di `mkdocs.yml` che toccano titoli,
# blocchi di codice e link.
_MINI_CONFIG = """\
site_name: mini
site_url: https://example.org/mini/
site_description: Mini site.
nav:
{nav}
markdown_extensions:
  - admonition
  - attr_list
  - pymdownx.highlight:
      anchor_linenums: true
  - pymdownx.superfences
  - toc:
      permalink: true
extra:
  i18n:
    it:
      site_description: Mini sito.
      nav:
{it_nav}
"""


def make_site(
    root: Path,
    pages: dict[str, str],
    nav: dict[str, str] | None = None,
    it_nav: dict[str, str] | None = None,
    files: dict[str, str] | None = None,
) -> Path:
    """Scrive un mini-sito: pagine sotto `docs/`, file alla radice e un `mkdocs.yml`."""
    docs = root / "docs"
    for name, text in pages.items():
        path = docs / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(textwrap.dedent(text), encoding="utf-8")
    for name, text in (files or {}).items():
        (root / name).write_text(textwrap.dedent(text), encoding="utf-8")
    if nav is None:
        nav = {
            name.removesuffix(".md").title(): name for name in pages if not name.endswith(".it.md")
        }
    if it_nav is None:
        it_nav = {title: title for title in nav}
    nav_yaml = "\n".join(f"  - {title}: {path}" for title, path in nav.items())
    it_yaml = "\n".join(f"        {title}: {value}" for title, value in it_nav.items())
    (root / "mkdocs.yml").write_text(
        _MINI_CONFIG.format(nav=nav_yaml, it_nav=it_yaml), encoding="utf-8"
    )
    return root


_EN_PAGE = """\
    # Guide

    Intro with [a link](other.md) and [an external one](https://example.org/x).

    ## First section

    ```bash
    uv sync  # install
    ```

    ## Second section

    See [first](#first-section) and [the other page](other.md#top).

    ```python
    print("hi")
    ```
    """

_IT_PAGE = """\
    # Guida { #guide }

    Introduzione con [un link](other.md) e [uno esterno](https://example.org/x).

    ## Prima sezione { #first-section }

    ```bash
    uv sync  # installa
    ```

    ## Seconda sezione { #second-section }

    Vedi [la prima](#first-section) e [l'altra pagina](other.md#top).

    ```python
    print("ciao")
    ```
    """

_OTHER_PAGE = """\
    # Top

    Other page.
    """


def _pair(root: Path, it_text: str) -> Path:
    return make_site(
        root,
        {"guide.md": _EN_PAGE, "guide.it.md": it_text, "other.md": _OTHER_PAGE},
    )


# --- Confronto delle pagine -------------------------------------------------------------------


@pytest.mark.criterio("11-C08")
def test_check_passes_on_matching_pages(docs_site: ModuleType, tmp_path: Path, capsys) -> None:
    root = _pair(tmp_path, _IT_PAGE)

    assert docs_site.main(["check", "--root", str(root)]) == 0
    assert "docs/guide.it.md" not in capsys.readouterr().err


@pytest.mark.criterio("11-C08")
@pytest.mark.parametrize(
    ("it_text", "expected"),
    [
        pytest.param(
            _IT_PAGE.replace("    ## Seconda sezione { #second-section }\n", ""),
            "second-section",
            id="missing",
        ),
        pytest.param(
            _IT_PAGE.replace("## Seconda sezione", "### Seconda sezione"),
            "second-section",
            id="level",
        ),
        pytest.param(
            _IT_PAGE.replace("{ #second-section }", "{ #seconda-sezione }"),
            "second-section",
            id="anchor",
        ),
        pytest.param(
            _IT_PAGE.replace("# Guida { #guide }", "# Guida"),
            "guide",
            id="title-anchor",
        ),
        pytest.param(
            _IT_PAGE.replace("## Prima sezione { #first-section }", "## Tmp { #tmp }")
            .replace(
                "## Seconda sezione { #second-section }", "## Prima sezione { #first-section }"
            )
            .replace("## Tmp { #tmp }", "## Seconda sezione { #second-section }"),
            "first-section",
            id="order",
        ),
    ],
)
def test_check_fails_on_diverging_headings(
    docs_site: ModuleType, tmp_path: Path, capsys, it_text: str, expected: str
) -> None:
    root = _pair(tmp_path, it_text)

    assert docs_site.main(["check", "--root", str(root)]) == 1
    err = capsys.readouterr().err
    assert "docs/guide.it.md" in err
    assert "heading" in err
    assert f"#{expected}" in err


@pytest.mark.criterio("11-C09")
@pytest.mark.parametrize(
    "it_text",
    [
        pytest.param(
            _IT_PAGE.replace('```python\n    print("ciao")\n    ```\n', ""),
            id="missing-block",
        ),
        pytest.param(_IT_PAGE.replace("```python", "```text"), id="language"),
        pytest.param(
            _IT_PAGE.replace("```bash", "```tmp")
            .replace("```python", "```bash")
            .replace("```tmp", "```python"),
            id="order",
        ),
    ],
)
def test_check_fails_on_diverging_code_blocks(
    docs_site: ModuleType, tmp_path: Path, capsys, it_text: str
) -> None:
    root = _pair(tmp_path, it_text)

    assert docs_site.main(["check", "--root", str(root)]) == 1
    err = capsys.readouterr().err
    assert "docs/guide.it.md" in err
    assert "code block" in err


@pytest.mark.criterio("11-C09")
def test_check_accepts_translated_code_comments(docs_site: ModuleType, tmp_path: Path) -> None:
    en = _EN_PAGE + "\n    ```toml\n    a = 1  # value\n    ```\n"
    it = _IT_PAGE + "\n    ```toml\n    a = 1  # valore\n    ```\n"
    root = make_site(tmp_path, {"guide.md": en, "guide.it.md": it, "other.md": _OTHER_PAGE})

    assert docs_site.main(["check", "--root", str(root)]) == 0


@pytest.mark.criterio("11-C10")
@pytest.mark.parametrize(
    ("it_text", "href"),
    [
        pytest.param(
            _IT_PAGE.replace("https://example.org/x", "https://example.org/it/x"),
            "https://example.org/x",
            id="external",
        ),
        pytest.param(
            _IT_PAGE.replace("[un link](other.md)", "un link"),
            "other.md",
            id="count",
        ),
        pytest.param(
            _IT_PAGE.replace("other.md#top", "other.md#bottom"),
            "other.md#top",
            id="internal",
        ),
    ],
)
def test_check_fails_on_diverging_links(
    docs_site: ModuleType, tmp_path: Path, capsys, it_text: str, href: str
) -> None:
    root = _pair(tmp_path, it_text)

    assert docs_site.main(["check", "--root", str(root)]) == 1
    err = capsys.readouterr().err
    assert "docs/guide.it.md" in err
    assert href in err


@pytest.mark.criterio("11-C10")
def test_check_accepts_links_in_another_order(docs_site: ModuleType, tmp_path: Path) -> None:
    it = _IT_PAGE.replace(
        "Vedi [la prima](#first-section) e [l'altra pagina](other.md#top).",
        "Vedi [l'altra pagina](other.md#top) e [la prima](#first-section).",
    )
    root = _pair(tmp_path, it)

    assert docs_site.main(["check", "--root", str(root)]) == 0


@pytest.mark.criterio("11-C11")
def test_check_fails_on_orphan_translation(docs_site: ModuleType, tmp_path: Path, capsys) -> None:
    root = make_site(tmp_path, {"other.md": _OTHER_PAGE, "gone.it.md": "# Sparita\n"})

    assert docs_site.main(["check", "--root", str(root)]) == 1
    err = capsys.readouterr().err
    assert "docs/gone.it.md" in err
    assert "orphan" in err


@pytest.mark.criterio("11-C11")
def test_check_accepts_untranslated_page(docs_site: ModuleType, tmp_path: Path) -> None:
    root = make_site(tmp_path, {"other.md": _OTHER_PAGE, "sub/api.md": "# API\n\nText.\n"})

    assert docs_site.main(["check", "--root", str(root)]) == 0


# --- Titoli italiani della navigazione --------------------------------------------------------


@pytest.mark.criterio("11-C12")
def test_check_fails_on_missing_italian_nav_title(
    docs_site: ModuleType, tmp_path: Path, capsys
) -> None:
    root = make_site(
        tmp_path,
        {"other.md": _OTHER_PAGE, "guide.md": _EN_PAGE},
        nav={"Other page": "other.md", "Guide": "guide.md"},
        it_nav={"Other page": "Altra pagina"},
    )

    assert docs_site.main(["check", "--root", str(root)]) == 1
    err = capsys.readouterr().err
    assert "Guide" in err
    assert "Other page" not in err


@pytest.mark.criterio("11-C12")
def test_check_accepts_italian_nav_title_equal_to_english(
    docs_site: ModuleType, tmp_path: Path
) -> None:
    root = make_site(
        tmp_path, {"other.md": _OTHER_PAGE}, nav={"config": "other.md"}, it_nav={"config": "config"}
    )

    assert docs_site.main(["check", "--root", str(root)]) == 0


@pytest.mark.criterio("11-C12")
def test_nav_titles_include_sections(docs_site: ModuleType) -> None:
    config = {
        "nav": [
            {"Home": "index.md"},
            "loose.md",
            {"Usage": [{"One": "usage/one.md"}, {"Two": "usage/two.md"}]},
        ],
        "extra": {"i18n": {"it": {"nav": {"Home": "Home", "One": "Uno", "Two": "Due"}}}},
    }

    issues = docs_site.check_nav_titles(config)

    assert len(issues) == 1
    assert "Usage" in issues[0]


# --- README -----------------------------------------------------------------------------------

_SITE = "https://example.org/mini"

_README_EN = f"""\
    # mini

    Italian version: [README.it.md](README.it.md).

    ## Status

    See the [guide]({_SITE}/guide/) and [PyPI](https://pypi.org/project/mini/).

    ```bash
    uv add mini  # install
    ```

    ## License

    Apache-2.0.
    """

_README_IT = f"""\
    # mini

    Versione inglese: [README.md](README.md).

    ## Stato

    Vedi la [guida]({_SITE}/it/guide/) e [PyPI](https://pypi.org/project/mini/).

    ```bash
    uv add mini  # installa
    ```

    ## Licenza

    Apache-2.0.
    """


def _readmes(root: Path, it_text: str | None = _README_IT, en_text: str | None = _README_EN):
    files = {}
    if en_text is not None:
        files["README.md"] = en_text
    if it_text is not None:
        files["README.it.md"] = it_text
    return make_site(root, {"other.md": _OTHER_PAGE}, files=files)


@pytest.mark.criterio("11-C13")
def test_check_accepts_italian_readme_with_italian_site_links(
    docs_site: ModuleType, tmp_path: Path, capsys
) -> None:
    root = _readmes(tmp_path)

    assert docs_site.main(["check", "--root", str(root)]) == 0
    assert "README" not in capsys.readouterr().err


@pytest.mark.criterio("11-C13")
@pytest.mark.parametrize(
    ("it_text", "expected"),
    [
        pytest.param(_README_IT.replace("## Licenza", "### Licenza"), "heading", id="level"),
        pytest.param(
            _README_IT.replace("    ## Licenza\n\n    Apache-2.0.\n", ""), "heading", id="missing"
        ),
        pytest.param(
            _README_IT.replace("```bash\n    uv add mini  # installa\n    ```\n", ""),
            "code block",
            id="code-block",
        ),
        pytest.param(
            _README_IT.replace("https://pypi.org/project/mini/", "https://pypi.org/"),
            "https://pypi.org/project/mini/",
            id="external-link",
        ),
        pytest.param(
            _README_IT.replace(f"{_SITE}/it/guide/", f"{_SITE}/it/other/"),
            f"{_SITE}/guide/",
            id="site-link",
        ),
    ],
)
def test_check_fails_on_diverging_italian_readme(
    docs_site: ModuleType, tmp_path: Path, capsys, it_text: str, expected: str
) -> None:
    root = _readmes(tmp_path, it_text)

    assert docs_site.main(["check", "--root", str(root)]) == 1
    err = capsys.readouterr().err
    assert "README.it.md" in err
    assert expected in err


_BLOB = "https://github.com/example/mini/blob/main"


def _absolute_readmes(root: Path, italian_twin: str) -> Path:
    """Coppia di README con i rimandi reciproci assoluti, come li vuole PyPI (spec 14)."""
    site = _readmes(
        root,
        _README_IT.replace("(README.md)", f"({italian_twin})"),
        _README_EN.replace("(README.it.md)", f"({_BLOB}/README.it.md)"),
    )
    config = site / "mkdocs.yml"
    config.write_text(
        config.read_text(encoding="utf-8") + "\nrepo_url: https://github.com/example/mini\n",
        encoding="utf-8",
    )
    return site


@pytest.mark.criterio("14-C13")
def test_check_accepts_readmes_that_link_each_other_with_absolute_addresses(
    docs_site: ModuleType, tmp_path: Path, capsys
) -> None:
    root = _absolute_readmes(tmp_path, f"{_BLOB}/README.md")

    assert docs_site.main(["check", "--root", str(root)]) == 0
    assert "README" not in capsys.readouterr().err


@pytest.mark.criterio("14-C13")
@pytest.mark.parametrize(
    "twin",
    [
        f"{_BLOB}/README.it.md/",
        f"{_BLOB}/LICENSE",
        "https://github.com/other/mini/blob/main/README.md",
    ],
)
def test_check_rejects_a_wrong_absolute_link_to_the_other_readme(
    docs_site: ModuleType, tmp_path: Path, capsys, twin: str
) -> None:
    root = _absolute_readmes(tmp_path, twin)

    assert docs_site.main(["check", "--root", str(root)]) == 1
    assert "README.it.md" in capsys.readouterr().err


@pytest.mark.criterio("11-C13")
def test_check_fails_on_italian_readme_without_english(
    docs_site: ModuleType, tmp_path: Path, capsys
) -> None:
    root = _readmes(tmp_path, en_text=None)

    assert docs_site.main(["check", "--root", str(root)]) == 1
    err = capsys.readouterr().err
    assert "README.it.md" in err
    assert "orphan" in err


@pytest.mark.criterio("11-C13")
def test_check_accepts_english_readme_without_translation(
    docs_site: ModuleType, tmp_path: Path
) -> None:
    root = _readmes(tmp_path, it_text=None)

    assert docs_site.main(["check", "--root", str(root)]) == 0


# --- Hook di pre-commit -----------------------------------------------------------------------


def _docs_languages_hook() -> dict:
    config = yaml.safe_load((REPO_ROOT / ".pre-commit-config.yaml").read_text(encoding="utf-8"))
    hooks = [hook for repo in config["repos"] for hook in repo["hooks"]]
    return next(hook for hook in hooks if hook["id"] == "docs-languages")


@pytest.mark.criterio("11-C14")
def test_pre_commit_runs_the_language_check() -> None:
    hook = _docs_languages_hook()

    assert hook["entry"] == "uv run python scripts/docs_site.py check"
    assert hook["language"] == "system"
    assert hook["pass_filenames"] is False


@pytest.mark.criterio("11-C14")
@pytest.mark.parametrize(
    ("path", "runs"),
    [
        ("docs/usage/views.it.md", True),
        ("docs/index.md", True),
        ("mkdocs.yml", True),
        ("README.md", True),
        ("README.it.md", True),
        ("src/x.py", False),
        ("docs/x.png", False),
    ],
)
def test_pre_commit_hook_watches_pages_config_and_readmes(path: str, runs: bool) -> None:
    pattern = re.compile(_docs_languages_hook()["files"])

    assert bool(pattern.search(path)) is runs


# --- Sito del repository costruito da Zensical ------------------------------------------------

# Percorso di `site_url` in `mkdocs.yml`.
_SITE_URL = "https://simodalla.github.io/pynteracta-dtm/"
_SITE_PATH = "/pynteracta-dtm/"
# Riga d'errore di Zensical così come esce, con i codici di colore (prototipo di `pynteracta`):
# il percorso è relativo alla cartella delle pagine.
_ZENSICAL_ERROR_LINE = (
    "    \x1b[38;5;246m╭\x1b[0m\x1b[38;5;246m─\x1b[0m\x1b[38;5;246m[\x1b[0m views.md:58:10 "
    "\x1b[38;5;246m]\x1b[0m"
)


def is_redirect(page: Path) -> bool:
    return '<meta http-equiv="refresh"' in page.read_text(encoding="utf-8")


def heading_ids(page: Path) -> list[str]:
    return re.findall(r"<h[1-6][^>]*\bid=\"([^\"]+)\"", page.read_text(encoding="utf-8"))


def selector_target(site: Path, page: str, lang: str) -> str:
    """Pagina, relativa a `site/`, a cui porta il link del selettore per la lingua `lang`."""
    html = (site / page / "index.html").read_text(encoding="utf-8")
    links = re.findall(rf'<a href="([^"]*)" hreflang="{lang}" class="md-select__link"', html)
    assert len(links) == 1, (page, lang, links)
    target = (site / page / links[0]).resolve().relative_to(site.resolve()).as_posix()
    return "" if target == "." else target + "/"


def head_alternate(site: Path, page: str, lang: str) -> str:
    html = (site / page / "index.html").read_text(encoding="utf-8")
    links = re.findall(rf'<link rel="alternate" href="([^"]*)" hreflang="{lang}">', html)
    assert len(links) == 1, (page, lang, links)
    return links[0]


def test_repository_site_builds(built_site) -> None:
    assert built_site.exit_code == 0, built_site.output


@pytest.mark.criterio("11-C02")
def test_italian_pages_are_italian(built_site) -> None:
    site = built_site.site
    config = yaml.safe_load((REPO_ROOT / "mkdocs.yml").read_text(encoding="utf-8"))
    description = config["extra"]["i18n"]["it"]["site_description"]
    # le pagine di redirect non hanno testo: Zensical le scrive uguali nelle due lingue
    pages = [page for page in sorted((site / "it").rglob("*.html")) if not is_redirect(page)]
    assert pages
    for page in pages:
        html = page.read_text(encoding="utf-8")
        assert '<html lang="it"' in html, page
        assert f'<meta name="description" content="{description}">' in html, page


# Parole che il confronto del testo salta: articoli e preposizioni.
_SHORT_WORD = 3


@pytest.mark.criterio("11-C02")
def test_italian_pages_have_the_text_of_their_translation(built_site) -> None:
    site = built_site.site
    for italian in sorted((REPO_ROOT / "docs").rglob("*.it.md")):
        relative = italian.relative_to(REPO_ROOT / "docs").as_posix().removesuffix(".it.md")
        page = "" if relative == "index" else relative.removesuffix("/index") + "/"
        html = (site / "it" / page / "index.html").read_text(encoding="utf-8")
        text = " ".join(re.sub(r"<[^>]+>", " ", html).split())
        # le prime parole della prima riga di testo dopo il titolo, senza il Markdown
        lines = [
            line
            for line in italian.read_text(encoding="utf-8").splitlines()
            if line and not line.startswith(("#", "`", "!", "|", ":::", " "))
        ]
        words = [word for word in re.findall(r"[^\W\d_]+", lines[0]) if len(word) > _SHORT_WORD][:4]
        assert words, italian
        assert [word for word in words if word not in text] == [], (italian, words)


@pytest.mark.criterio("11-C03")
def test_italian_heading_ids_match_english(built_site) -> None:
    site = built_site.site
    for english in sorted(site.rglob("index.html")):
        relative = english.relative_to(site)
        if relative.parts[0] == "it" or is_redirect(english):
            continue
        italian = site / "it" / relative
        assert heading_ids(italian) == heading_ids(english), relative.as_posix()


@pytest.mark.criterio("11-C04")
def test_italian_api_references_stay_italian(built_site) -> None:
    site = built_site.site
    api_links = 0
    for page in sorted((site / "it").rglob("*.html")):
        html = page.read_text(encoding="utf-8")
        for tag, href in re.findall(r'(<a\b[^>]*?href="([^"#]*api/[^"#]*)[^>]*>)', html):
            # il selettore di lingua porta apposta all'altra lingua (11-C05)
            if "://" in href or "hreflang=" in tag:
                continue
            if href.startswith("/"):
                # link assoluti (pagina 404): relativi al percorso di `site_url`
                target = Path(href.removeprefix(_SITE_PATH))
            else:
                target = (page.parent / href).resolve().relative_to(site.resolve())
            assert target.parts[0] == "it", (page, href)
            api_links += 1
    assert api_links > 0
    for page in site.rglob("*.html"):
        assert "<autoref" not in page.read_text(encoding="utf-8"), page


_TWIN_PAGES = [
    ("", "it", "it/"),
    ("it/", "en", ""),
    ("api/views/", "it", "it/api/views/"),
    ("it/api/views/", "en", "api/views/"),
]


@pytest.mark.criterio("11-C05")
@pytest.mark.parametrize(("page", "other_lang", "twin"), _TWIN_PAGES)
def test_language_selector_and_hreflang_point_to_twin_page(
    built_site, page: str, other_lang: str, twin: str
) -> None:
    site = built_site.site
    own_lang = "it" if page.startswith("it/") else "en"
    assert selector_target(site, page, other_lang) == twin
    assert selector_target(site, page, own_lang) == page
    assert not is_redirect(site / twin / "index.html")
    assert head_alternate(site, page, other_lang) == _SITE_URL + twin
    assert head_alternate(site, page, own_lang) == _SITE_URL + page


# --- Build di mini-siti -----------------------------------------------------------------------

_EN_BROKEN = """\
    # Guide

    A [missing page](nowhere.md) and [a missing anchor](other.md#nothing-here).
    """

_IT_BROKEN = """\
    # Guida { #guide }

    Riga due.

    Un [link](other.md#solo-in-italiano).
    """

_MINI_BUILD_CONFIG = """\
theme:
  name: material
  variant: modern
exclude_docs: |
  *.it.md
"""


def make_build_site(root: Path, pages: dict[str, str]) -> Path:
    make_site(root, pages)
    config = root / "mkdocs.yml"
    config.write_text(config.read_text(encoding="utf-8") + _MINI_BUILD_CONFIG, encoding="utf-8")
    return root


@pytest.mark.criterio("11-C06")
def test_build_fails_on_broken_english_link(docs_site: ModuleType, tmp_path: Path, capsys) -> None:
    root = make_build_site(tmp_path, {"guide.md": _EN_BROKEN, "other.md": _OTHER_PAGE})

    assert docs_site.main(["build", "--root", str(root)]) == 1
    err = capsys.readouterr().err
    assert "guide.md:3" in err
    assert "English build failed" in err


@pytest.mark.criterio("11-C07")
def test_build_reports_italian_source_path(docs_site: ModuleType, tmp_path: Path, capsys) -> None:
    en = """\
    # Guide

    Line two.

    A [link](other.md#top).
    """
    root = make_build_site(
        tmp_path, {"guide.md": en, "guide.it.md": _IT_BROKEN, "other.md": _OTHER_PAGE}
    )

    assert docs_site.main(["build", "--root", str(root)]) == 1
    err = capsys.readouterr().err
    assert "docs/guide.it.md:5" in err
    assert "English build ok" in err
    assert "Italian build failed" in err


@pytest.mark.criterio("11-C07")
def test_rewrite_paths_points_to_source(docs_site: ModuleType) -> None:
    mapping = {"views.md": "docs/views.it.md", "api/views.md": "docs/api/views.md"}

    line = docs_site.rewrite_paths(_ZENSICAL_ERROR_LINE, mapping)

    assert " docs/views.it.md:58:10 " in line
    assert line.startswith("    \x1b[38;5;246m╭")
    untouched = "Build finished in 2.95s"
    assert docs_site.rewrite_paths(untouched, mapping) == untouched


@pytest.mark.criterio("11-C11")
def test_untranslated_page_is_english_under_it(docs_site: ModuleType, tmp_path: Path) -> None:
    root = make_build_site(
        tmp_path,
        {"guide.md": _EN_PAGE, "guide.it.md": _IT_PAGE, "other.md": "# Top\n\nOnly in English.\n"},
    )

    assert docs_site.main(["build", "--root", str(root)]) == 0
    site = root / "site"
    assert "Only in English." in (site / "it" / "other" / "index.html").read_text(encoding="utf-8")
    assert "Introduzione con" in (site / "it" / "guide" / "index.html").read_text(encoding="utf-8")


@pytest.mark.criterio("11-C20")
@pytest.mark.parametrize(("target", "exit_code"), [("other.md", 0), ("nowhere.md", 1)])
def test_build_fails_on_redirect_to_missing_page(
    docs_site: ModuleType, tmp_path: Path, capsys, target: str, exit_code: int
) -> None:
    root = make_build_site(tmp_path, {"guide.md": "# Guide\n\nText.\n", "other.md": _OTHER_PAGE})
    config = root / "mkdocs.yml"
    config.write_text(
        config.read_text(encoding="utf-8")
        + f"plugins:\n  - redirects:\n      redirect_maps:\n        old.md: {target}\n",
        encoding="utf-8",
    )

    assert docs_site.main(["build", "--root", str(root)]) == exit_code
    err = capsys.readouterr().err
    assert ("English build failed" in err) is bool(exit_code)
    assert (root / "site" / "old" / "index.html").is_file() is not bool(exit_code)


# --- Dipendenze e configurazione --------------------------------------------------------------


@pytest.mark.criterio("11-C15")
def test_dependencies_and_site_config() -> None:
    pyproject = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    dev = pyproject["dependency-groups"]["dev"]
    names = [re.split(r"[\s<>=~!\[]", requirement, maxsplit=1)[0] for requirement in dev]
    assert "mkdocs-material" not in names
    assert "zensical~=0.1.7" in dev
    config = yaml.safe_load((REPO_ROOT / "mkdocs.yml").read_text(encoding="utf-8"))
    plugins = [next(iter(p)) if isinstance(p, dict) else p for p in config["plugins"]]
    assert "i18n" not in plugins
    assert config["theme"]["variant"] == "modern"
    navigation = {"navigation.tabs", "navigation.sections", "navigation.expand"}
    assert navigation.isdisjoint(config["theme"]["features"])


# --- CI e pubblicazione -----------------------------------------------------------------------

_BUILD_COMMAND = "uv run python scripts/docs_site.py build"


def _workflow_steps(name: str, job: str) -> list[dict]:
    path = REPO_ROOT / ".github" / "workflows" / name
    return yaml.safe_load(path.read_text(encoding="utf-8"))["jobs"][job]["steps"]


@pytest.mark.criterio("11-C16")
@pytest.mark.parametrize(("workflow", "job"), [("ci.yml", "docs"), ("docs.yml", "build")])
def test_workflows_build_the_site_with_the_single_command(workflow: str, job: str) -> None:
    steps = _workflow_steps(workflow, job)
    runs = [str(step.get("run", "")) for step in steps]

    assert _BUILD_COMMAND in runs
    assert not [run for run in runs if "mkdocs" in run]


@pytest.mark.criterio("11-C16")
def test_docs_workflow_publishes_the_whole_site() -> None:
    uploads = [
        step
        for step in _workflow_steps("docs.yml", "build")
        if "upload-pages-artifact" in str(step.get("uses", ""))
    ]

    # `site/` contiene anche `it/`, scritto dalla build italiana
    assert [step["with"]["path"] for step in uploads] == ["site/"]


# --- Anteprima --------------------------------------------------------------------------------


@pytest.mark.criterio("11-C17")
def test_serve_builds_and_serves_both_languages(docs_site: ModuleType, tmp_path: Path) -> None:
    root = make_build_site(
        tmp_path,
        {"index.md": "# Home\n\nWelcome.\n", "index.it.md": "# Home { #home }\n\nBenvenuti.\n"},
    )
    servers: list = []
    ready = threading.Event()

    def on_ready(server) -> None:
        servers.append(server)
        ready.set()

    results: list[int] = []
    worker = threading.Thread(
        target=lambda: results.append(docs_site.serve(root, port=0, on_ready=on_ready))
    )
    worker.start()
    try:
        assert ready.wait(timeout=120)
        host, port = servers[0].server_address[:2]
        assert host == "127.0.0.1"
        base = f"http://127.0.0.1:{port}"
        with urllib.request.urlopen(f"{base}/", timeout=10) as response:
            assert response.status == HTTPStatus.OK
            assert "Welcome." in response.read().decode("utf-8")
        with urllib.request.urlopen(f"{base}/it/", timeout=10) as response:
            assert response.status == HTTPStatus.OK
            assert "Benvenuti." in response.read().decode("utf-8")
    finally:
        if servers:
            servers[0].shutdown()
        worker.join(timeout=30)
    assert not worker.is_alive()
    assert results == [0]


# --- Sezioni, redirect e indirizzi pubblicati -------------------------------------------------

_FIXTURES = REPO_ROOT / "tests" / "fixtures" / "docs_site"
# Guide spostate in sezioni dalla spec 11: ogni vecchio indirizzo porta al nuovo, nelle due lingue.
_MOVED_PAGES = {
    "installation/": "getting-started/installation/",
    "configuration/": "getting-started/configuration/",
    "authentication/": "getting-started/authentication/",
    "catalog/": "usage/catalog/",
    "reading/": "usage/reading/",
    "tasks/": "usage/tasks/",
    "views/": "usage/views/",
    "tables/": "usage/tables/",
    "exports/": "usage/exports/",
}
_REDIRECTS = {
    prefix + old: prefix + new for prefix in ("", "it/") for old, new in _MOVED_PAGES.items()
}


class _NavTitles(HTMLParser):
    """Titoli del menu principale di una pagina, senza l'indice della pagina corrente."""

    def __init__(self) -> None:
        super().__init__()
        self.stack: list[tuple[str, list[str]]] = []
        self.titles: list[str] = []
        self.current: list[str] | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        classes = (dict(attrs).get("class") or "").split()
        self.stack.append((tag, classes))
        if tag == "span" and "md-ellipsis" in classes:
            self.current = []

    def handle_endtag(self, tag: str) -> None:
        while self.stack:
            name, _ = self.stack.pop()
            if name == tag:
                break
        if tag == "span" and self.current is not None:
            navs = [classes for name, classes in self.stack if name == "nav"]
            primary = any("md-nav--primary" in classes for classes in navs)
            secondary = any("md-nav--secondary" in classes for classes in navs)
            if primary and not secondary:
                self.titles.append(" ".join("".join(self.current).split()))
            self.current = None

    def handle_data(self, data: str) -> None:
        if self.current is not None:
            self.current.append(data)


def nav_titles_of(page: Path) -> list[str]:
    """Titoli del menu, con le voci ripetute di fila contate una volta (la pagina attiva)."""
    parser = _NavTitles()
    parser.feed(page.read_text(encoding="utf-8"))
    titles: list[str] = []
    for title in parser.titles:
        if not titles or titles[-1] != title:
            titles.append(title)
    return titles


def open_sections(page: Path) -> list[str]:
    """Titoli delle sezioni del menu aperte quando la pagina si carica."""
    html = page.read_text(encoding="utf-8")
    toggles = re.findall(
        r'<input class="(md-nav__toggle[^"]*)"[^>]*id="(__nav_[\d_]+)"([^>]*)>', html
    )
    assert toggles, page
    titles = []
    for classes, toggle, state in toggles:
        if "checked" in state or "indeterminate" in classes:
            title = re.search(
                rf'<label class="md-nav__title" for="{toggle}">.*?</span>([^<]+)</label>',
                html,
                flags=re.DOTALL,
            )
            assert title is not None, (page, toggle)
            titles.append(title[1].strip())
    return titles


def html_pages(site: Path) -> list[str]:
    return sorted(path.relative_to(site).as_posix() for path in site.rglob("*.html"))


def redirect_target(site: Path, page: str) -> str:
    """Pagina, relativa a `site/`, a cui porta il redirect all'indirizzo `page`."""
    html = (site / page / "index.html").read_text(encoding="utf-8")
    links = re.findall(r'<meta http-equiv="refresh" content="0; url=([^"]+)">', html)
    assert len(links) == 1, (page, links)
    return (site / page / links[0]).resolve().relative_to(site.resolve()).as_posix() + "/"


def published_urls() -> list[str]:
    """Pagine pubblicate, relative a `site/`: l'elenco cresce e non perde mai righe."""
    lines = (_FIXTURES / "published_urls.txt").read_text(encoding="utf-8").splitlines()
    return [line for line in lines if line and not line.startswith("#")]


def missing_urls(site: Path, urls: list[str]) -> list[str]:
    """Indirizzi pubblicati che il sito costruito non ha più, né come pagina né come redirect."""
    return [url for url in urls if not (site / url).is_file()]


@pytest.mark.criterio("11-C01")
def test_site_has_exactly_the_published_pages(built_site) -> None:
    site = built_site.site
    pages = html_pages(site)

    assert pages == published_urls()
    redirects = [page for page in pages if is_redirect(site / page)]
    assert redirects == sorted(f"{old}index.html" for old in _REDIRECTS)


@pytest.mark.criterio("11-C01")
def test_english_site_has_no_italian_source_pages(built_site) -> None:
    site = built_site.site
    assert not [path for path in site.rglob("*") if ".it/" in path.as_posix() + "/"]
    for prefix in ("", "it/"):
        sitemap = (site / prefix / "sitemap.xml").read_text(encoding="utf-8")
        locations = re.findall(r"<loc>([^<]+)</loc>", sitemap)
        assert locations
        assert not [url for url in locations if ".it/" in url]
        search = json.loads((site / prefix / "search.json").read_text(encoding="utf-8"))
        items = [item["location"] for item in search["items"]]
        assert items
        assert not [location for location in items if ".it/" in location]


@pytest.mark.criterio("11-C18")
def test_published_urls_still_exist(built_site) -> None:
    assert missing_urls(built_site.site, published_urls()) == []


@pytest.mark.criterio("11-C18")
def test_missing_published_url_is_named(tmp_path: Path) -> None:
    (tmp_path / "views").mkdir()
    (tmp_path / "views" / "index.html").write_text("<html></html>", encoding="utf-8")

    missing = missing_urls(tmp_path, ["views/index.html", "it/views/index.html"])

    assert missing == ["it/views/index.html"]


@pytest.mark.criterio("11-C19")
@pytest.mark.parametrize(("old", "new"), _REDIRECTS.items())
def test_redirect_reaches_the_moved_page(built_site, old: str, new: str) -> None:
    site = built_site.site
    assert redirect_target(site, old) == new
    assert not is_redirect(site / new / "index.html")
    # con JavaScript il redirect porta con sé l'ancora richiesta
    html = (site / old / "index.html").read_text(encoding="utf-8")
    script = re.findall(r"<script>(.*?)</script>", html, flags=re.DOTALL)
    assert len(script) == 1
    assert "window.location.hash" in script[0]
    links = re.findall(r'"((?:\.\./)+[^"]*)"', script[0])
    assert links
    for link in links:
        target = (site / old / link).resolve().relative_to(site.resolve()).as_posix() + "/"
        assert target == new


@pytest.mark.criterio("11-C21")
@pytest.mark.parametrize("prefix", ["", "it/"])
def test_sitemap_and_search_have_only_the_new_addresses(built_site, prefix: str) -> None:
    root = built_site.site / prefix
    sitemap = re.findall(r"<loc>([^<]+)</loc>", (root / "sitemap.xml").read_text(encoding="utf-8"))
    search = json.loads((root / "search.json").read_text(encoding="utf-8"))
    locations = {item["location"].split("#")[0] for item in search["items"]}
    for old, new in _MOVED_PAGES.items():
        assert _SITE_URL + prefix + new in sitemap
        assert _SITE_URL + prefix + old not in sitemap
        assert new in locations
        assert old not in locations


@pytest.mark.criterio("11-C22")
@pytest.mark.parametrize(
    ("page", "fixture"), [("index.html", "nav_en.txt"), ("it/index.html", "nav_it.txt")]
)
def test_menu_has_the_sections_in_order(built_site, page: str, fixture: str) -> None:
    expected = (_FIXTURES / fixture).read_text(encoding="utf-8").splitlines()

    assert nav_titles_of(built_site.site / page) == expected


@pytest.mark.criterio("11-C23")
@pytest.mark.parametrize(
    ("page", "section", "italian_section"),
    [
        ("getting-started/installation/", "Getting started", "Per iniziare"),
        ("usage/views/", "Usage", "Uso"),
        ("api/config/", "API reference", "Riferimento API"),
        ("", None, None),
    ],
)
def test_only_the_current_section_is_open(
    built_site, page: str, section: str | None, italian_section: str | None
) -> None:
    site = built_site.site

    assert open_sections(site / page / "index.html") == ([section] if section else [])
    italian = [italian_section] if italian_section else []
    assert open_sections(site / "it" / page / "index.html") == italian


@pytest.mark.criterio("11-C05")
@pytest.mark.parametrize(
    ("page", "other_lang", "twin"),
    [
        ("getting-started/configuration/", "it", "it/getting-started/configuration/"),
        ("it/usage/views/", "en", "usage/views/"),
    ],
)
def test_moved_pages_point_to_their_twin(built_site, page: str, other_lang: str, twin: str) -> None:
    site = built_site.site
    assert selector_target(site, page, other_lang) == twin
    assert not is_redirect(site / twin / "index.html")
    assert head_alternate(site, page, other_lang) == _SITE_URL + twin


# --- README in due lingue ---------------------------------------------------------------------

_READMES = [("README.md", "", "README.it.md"), ("README.it.md", "it/", "README.md")]


@pytest.mark.criterio("11-C24")
@pytest.mark.parametrize(("name", "prefix", "other"), _READMES)
def test_readme_links_reach_the_published_site(
    built_site, name: str, prefix: str, other: str
) -> None:
    site = built_site.site
    readme = (REPO_ROOT / name).read_text(encoding="utf-8")
    on_github = r"https://github\.com/simodalla/pynteracta-dtm/(?:blob|tree)/[^/\s)]+/docs/"
    assert re.findall(on_github, readme) == []
    assert re.findall(r"\]\((?:\./)?docs/[^)]*\)", readme) == []
    links = re.findall(rf"{re.escape(_SITE_URL)}([^)\s#>\"]*)(?:#([^)\s>\"]+))?", readme)
    assert [page for page, _ in links if page], "no link to a documentation page"
    for page, anchor in links:
        assert page.startswith(prefix), f"{name} links to the other language: {page}"
        target = site / page / "index.html"
        assert target.is_file(), f"{name} links to a missing page: {page}"
        assert not is_redirect(target), f"{name} links to a redirect: {page}"
        if anchor:
            html = target.read_text(encoding="utf-8")
            assert f'id="{anchor}"' in html, f"{name} links to a missing anchor: {page}#{anchor}"


@pytest.mark.criterio("11-C24")
@pytest.mark.parametrize(("name", "prefix", "other"), _READMES)
def test_readmes_point_to_each_other_before_the_first_section(
    name: str, prefix: str, other: str
) -> None:
    readme = (REPO_ROOT / name).read_text(encoding="utf-8")
    head, _, _ = readme.partition("\n## ")

    # Indirizzo assoluto: README.md è anche la descrizione su PyPI (spec 14, 14-C13).
    assert f"](https://github.com/simodalla/pynteracta-dtm/blob/main/{other})" in head


@pytest.mark.criterio("11-C13")
def test_repository_readmes_match(docs_site: ModuleType) -> None:
    config = docs_site.load_config(REPO_ROOT)

    assert (REPO_ROOT / "README.it.md").is_file()
    assert docs_site.readme_issues(REPO_ROOT, config) == []


# --- Stato alla chiusura ----------------------------------------------------------------------


@pytest.mark.criterio("11-C25")
@pytest.mark.criterio("11-C03")
def test_every_page_has_its_translation_and_the_site_builds(docs_site: ModuleType, built_site):
    docs = REPO_ROOT / "docs"
    english = sorted(page for page in docs.rglob("*.md") if not page.name.endswith(".it.md"))
    untranslated = [
        page.relative_to(REPO_ROOT).as_posix()
        for page in english
        if not page.with_name(page.name.removesuffix(".md") + ".it.md").exists()
    ]

    assert untranslated == []
    assert (REPO_ROOT / "README.it.md").is_file()
    assert docs_site.check(REPO_ROOT) == []
    assert built_site.exit_code == 0, built_site.output
