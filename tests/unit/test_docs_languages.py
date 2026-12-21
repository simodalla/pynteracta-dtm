# SPDX-License-Identifier: Apache-2.0
"""Sito della documentazione in due lingue: confronto delle lingue, build e indirizzi (spec 11).

I test riprendono quelli di ``tests/unit/test_docs_site.py`` di ``pynteracta`` (spec 22 e 24 di
quel repository). I casi d'errore usano mini-siti in ``tmp_path``; i test sul sito del
repository usano la build condivisa di ``built_site``.
"""

from __future__ import annotations

import re
import textwrap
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
