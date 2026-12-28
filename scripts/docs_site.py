# SPDX-License-Identifier: Apache-2.0
"""Sito della documentazione: confronto delle lingue e build con Zensical (spec 11, ADR 0003).

Il sito è bilingue: le pagine inglesi stanno in `docs/pagina.md`, alla radice del sito, quelle
italiane in `docs/pagina.it.md`, sotto `/it/`. `mkdocs.yml` è l'unica fonte della navigazione e
delle impostazioni; i titoli italiani della navigazione e la descrizione italiana stanno in
`extra.i18n.it`. `README.it.md` è la traduzione di `README.md` e si confronta con le stesse regole.

Ripreso da `scripts/docs_site.py` di `pynteracta` (spec 22 e 24 di quel repository, ultimo
commit `6ee1ff2` del 2026-12-15), con in più il confronto dei README. Le correzioni di là si
riportano qui a mano.

Comandi:

- `check`: confronta ogni pagina italiana con la sua pagina inglese, e `README.it.md` con
  `README.md` (titoli e ancore, blocchi di codice, link), e controlla i titoli italiani della
  navigazione, senza costruire il sito;
- `build` (predefinito): `check` più le due build con `zensical build --strict`;
- `serve`: `build`, poi il sito servito su `127.0.0.1`.

Uso: `uv run python scripts/docs_site.py [check|build|serve]`.
"""

from __future__ import annotations

import argparse
import contextlib
import copy
import re
import shutil
import subprocess
import sys
import tempfile
from collections import Counter
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from functools import partial
from html.parser import HTMLParser
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import markdown
import yaml

ROOT = Path(__file__).resolve().parents[1]
DOCS_DIR = "docs"
SITE_DIR = "site"
IT_SUFFIX = ".it.md"
IT_DIR = "it"
SERVE_HOST = "127.0.0.1"
SERVE_PORT = 8000
README = "README.md"
README_IT = "README.it.md"
# Percorso di pagina negli errori di Zensical: `[ cli.md:58:10 ]`, relativo alle pagine.
_ERROR_PATH = re.compile(r"(?<=\s)(?P<path>[^\s\[\]]+\.md)(?=:\d+(?::\d+)?\s)")


# --- Configurazione -----------------------------------------------------------------------


def load_config(root: Path) -> dict[str, Any]:
    """Legge `mkdocs.yml` della radice del progetto."""
    with (root / "mkdocs.yml").open(encoding="utf-8") as handle:
        return yaml.safe_load(handle)


def italian_settings(config: dict[str, Any]) -> dict[str, Any]:
    """La sezione `extra.i18n.it` di `mkdocs.yml`, vuota se manca."""
    return ((config.get("extra") or {}).get("i18n") or {}).get("it") or {}


def markdown_options(config: dict[str, Any]) -> tuple[list[str], dict[str, Any]]:
    """Estensioni Markdown di `mkdocs.yml`, nella forma di Python-Markdown."""
    names: list[str] = []
    options: dict[str, Any] = {}
    for entry in config.get("markdown_extensions") or []:
        if isinstance(entry, dict):
            for name, conf in entry.items():
                names.append(name)
                options[name] = conf or {}
        else:
            names.append(entry)
    return names, options


def outline_options(config: dict[str, Any]) -> tuple[list[str], dict[str, Any]]:
    """Estensioni per il confronto: quelle di `mkdocs.yml`, con due ritocchi sul codice.

    `pymdownx.highlight` scrive il linguaggio come classe `language-<nome>` del blocco
    (`pygments_lang_class`) e non aggiunge le ancore delle righe (`anchor_linenums`), che
    sarebbero link. Titoli, ancore e link delle pagine non cambiano.
    """
    names, options = markdown_options(config)
    if "pymdownx.highlight" not in names:
        names.append("pymdownx.highlight")
    options["pymdownx.highlight"] = {
        **options.get("pymdownx.highlight", {}),
        "pygments_lang_class": True,
        "anchor_linenums": False,
    }
    return names, options


# --- Confronto delle lingue ---------------------------------------------------------------


@dataclass
class PageOutline:
    """Ciò che il confronto delle lingue guarda di una pagina."""

    headings: list[tuple[int, str]] = field(default_factory=list)
    code_blocks: list[str] = field(default_factory=list)
    links: Counter[str] = field(default_factory=Counter)


class _HtmlOutline(HTMLParser):
    """Raccoglie i blocchi di codice e i link dall'HTML prodotto da Python-Markdown."""

    def __init__(self) -> None:
        super().__init__()
        self.code_blocks: list[str] = []
        self.links: Counter[str] = Counter()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = dict(attrs)
        classes = (values.get("class") or "").split()
        if tag == "div" and "highlight" in classes:
            # superfences scrive il linguaggio come classe `language-<nome>` del contenitore
            languages = [c.removeprefix("language-") for c in classes if c.startswith("language-")]
            self.code_blocks.append(languages[0] if languages else "")
        elif tag == "a" and values.get("href") is not None and "headerlink" not in classes:
            # i permalink dei titoli (`toc.permalink`) non sono link della pagina
            self.links[values["href"] or ""] += 1


def _flatten_toc(tokens: list[dict[str, Any]]) -> Iterator[tuple[int, str]]:
    for token in tokens:
        yield int(token["level"]), str(token["id"])
        yield from _flatten_toc(token.get("children") or [])


def page_outline(text: str, config: dict[str, Any]) -> PageOutline:
    """Titoli (livello, ancora), linguaggi dei blocchi di codice e link di una pagina.

    Usa Python-Markdown con le estensioni di `mkdocs.yml`, come Zensical: un `{ #id }` o
    un'ancora calcolata dal titolo valgono come nella build.
    """
    names, options = outline_options(config)
    md = markdown.Markdown(extensions=names, extension_configs=options)
    html = md.convert(text)
    parser = _HtmlOutline()
    parser.feed(html)
    headings = list(_flatten_toc(getattr(md, "toc_tokens", [])))
    return PageOutline(headings=headings, code_blocks=parser.code_blocks, links=parser.links)


def _describe_heading(heading: tuple[int, str] | None) -> str:
    if heading is None:
        return "none"
    level, anchor = heading
    return f"h{level} #{anchor}" if anchor else f"h{level}"


def compare_pages(name: str, english: PageOutline, italian: PageOutline) -> list[str]:
    """Problemi della pagina italiana `name` rispetto alla pagina inglese."""
    issues: list[str] = []
    if english.headings != italian.headings:
        size = max(len(english.headings), len(italian.headings))
        for index in range(size):
            en = english.headings[index] if index < len(english.headings) else None
            it = italian.headings[index] if index < len(italian.headings) else None
            if en != it:
                issues.append(
                    f"{name}: heading {index + 1} differs from the English page: "
                    f"expected {_describe_heading(en)}, found {_describe_heading(it)}"
                )
                break
    if english.code_blocks != italian.code_blocks:
        issues.append(
            f"{name}: code blocks differ from the English page: "
            f"expected {_languages(english.code_blocks)}, found {_languages(italian.code_blocks)}"
        )
    for href in sorted(english.links.keys() | italian.links.keys()):
        en_count, it_count = english.links[href], italian.links[href]
        if en_count != it_count:
            issues.append(
                f"{name}: link {href!r} appears {it_count} time(s), {en_count} in the English page"
            )
    return issues


def _languages(blocks: list[str]) -> str:
    return "[" + ", ".join(block or "(none)" for block in blocks) + "]"


def _relative(root: Path, path: Path) -> str:
    return path.relative_to(root).as_posix()


def translation_pairs(root: Path) -> Iterator[tuple[Path, Path]]:
    """Coppie (pagina inglese, pagina italiana) che esistono tutte e due."""
    for italian in sorted((root / DOCS_DIR).rglob(f"*{IT_SUFFIX}")):
        english = italian.with_name(italian.name.removesuffix(IT_SUFFIX) + ".md")
        if english.exists():
            yield english, italian


def find_orphans(root: Path) -> list[str]:
    """File `.it.md` senza la pagina inglese corrispondente."""
    issues: list[str] = []
    for italian in sorted((root / DOCS_DIR).rglob(f"*{IT_SUFFIX}")):
        english = italian.with_name(italian.name.removesuffix(IT_SUFFIX) + ".md")
        if not english.exists():
            issues.append(
                f"{_relative(root, italian)}: orphan translation, "
                f"{_relative(root, english)} does not exist"
            )
    return issues


def nav_titles(nav: list[Any]) -> Iterator[str]:
    """Titoli della navigazione, sezioni comprese, in ordine."""
    for entry in nav:
        if not isinstance(entry, dict):
            continue
        for title, value in entry.items():
            yield str(title)
            if isinstance(value, list):
                yield from nav_titles(value)


def check_nav_titles(config: dict[str, Any]) -> list[str]:
    """Voci della navigazione senza il titolo italiano in `extra.i18n.it.nav`."""
    translated = italian_settings(config).get("nav") or {}
    return [
        f"mkdocs.yml: missing Italian nav title for {title!r} (extra.i18n.it.nav)"
        for title in nav_titles(config.get("nav") or [])
        if title not in translated
    ]


# --- README -------------------------------------------------------------------------------


def normalize_readme_links(links: Counter[str], site_url: str, repo_url: str = "") -> Counter[str]:
    """Link di `README.it.md` riportati ai gemelli inglesi, per il confronto.

    Una pagina del sito sotto `/it/` vale come la stessa pagina inglese, e il rimando a
    `README.md` vale come il rimando a `README.it.md` del README inglese. Il rimando può essere
    relativo o l'indirizzo del file su GitHub, che funziona anche su PyPI (spec 14).
    """
    blob = f"{repo_url.rstrip('/')}/blob/main/"
    italian_site = site_url.rstrip("/") + f"/{IT_DIR}/"
    english_site = site_url.rstrip("/") + "/"
    normalized: Counter[str] = Counter()
    for href, count in links.items():
        twin = href
        if site_url and href.startswith(italian_site):
            twin = english_site + href.removeprefix(italian_site)
        elif href == README:
            twin = README_IT
        elif repo_url and href == blob + README:
            twin = blob + README_IT
        normalized[twin] += count
    return normalized


def readme_issues(root: Path, config: dict[str, Any]) -> list[str]:
    """Confronto di `README.it.md` con `README.md`; nulla da dire se manca la traduzione."""
    english, italian = root / README, root / README_IT
    if not italian.exists():
        return []
    if not english.exists():
        return [f"{README_IT}: orphan translation, {README} does not exist"]
    english_outline = page_outline(english.read_text(encoding="utf-8"), config)
    italian_outline = page_outline(italian.read_text(encoding="utf-8"), config)
    italian_outline.links = normalize_readme_links(
        italian_outline.links,
        str(config.get("site_url") or ""),
        str(config.get("repo_url") or ""),
    )
    # GitHub e PyPI non leggono `{ #id }`: i titoli del README italiano hanno ancore italiane e
    # si confrontano solo per numero, livello e ordine
    for outline in (english_outline, italian_outline):
        outline.headings = [(level, "") for level, _ in outline.headings]
    # il README inglese rimanda a quello italiano: il suo gemello è il rimando a `README.md`,
    # già riportato a `README.it.md` qui sopra
    return compare_pages(README_IT, english_outline, italian_outline)


def check(root: Path) -> list[str]:
    """Confronto delle lingue: problemi trovati, lista vuota se tutto va bene."""
    config = load_config(root)
    issues = find_orphans(root) + check_nav_titles(config)
    for english, italian in translation_pairs(root):
        issues += compare_pages(
            _relative(root, italian),
            page_outline(english.read_text(encoding="utf-8"), config),
            page_outline(italian.read_text(encoding="utf-8"), config),
        )
    return issues + readme_issues(root, config)


# --- Build -------------------------------------------------------------------------------


def assemble_italian(root: Path, target: Path) -> dict[str, str]:
    """Copia in `target` le pagine del sito italiano: `x.it.md` se c'è, altrimenti `x.md`.

    Ritorna la mappa "percorso assemblato → file sorgente" (`cli.md` → `docs/cli.it.md`), che
    serve a riportare gli errori della build italiana sul file giusto.
    """
    docs = root / DOCS_DIR
    sources: dict[str, str] = {}
    for english in sorted(docs.rglob("*.md")):
        if english.name.endswith(IT_SUFFIX):
            continue
        italian = english.with_name(english.name.removesuffix(".md") + IT_SUFFIX)
        source = italian if italian.exists() else english
        relative = english.relative_to(docs)
        destination = target / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, destination)
        sources[relative.as_posix()] = _relative(root, source)
    # i file che non sono pagine (immagini, css) servono anche al sito italiano
    for other in sorted(docs.rglob("*")):
        if other.is_file() and other.suffix != ".md":
            destination = target / other.relative_to(docs)
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(other, destination)
    return sources


def _translate_nav(nav: list[Any], titles: dict[str, str]) -> list[Any]:
    translated: list[Any] = []
    for entry in nav:
        if not isinstance(entry, dict):
            translated.append(entry)
            continue
        item: dict[str, Any] = {}
        for title, value in entry.items():
            children = _translate_nav(value, titles) if isinstance(value, list) else value
            item[titles.get(str(title), str(title))] = children
        translated.append(item)
    return translated


def italian_config(config: dict[str, Any], root: Path) -> dict[str, Any]:
    """Configurazione della build italiana, ricavata da `mkdocs.yml`.

    Gira in una cartella temporanea con le pagine in `docs/` e il sito in `site/`: i percorsi
    del progetto (tema personalizzato, sorgenti per mkdocstrings) diventano assoluti.
    """
    result = copy.deepcopy(config)
    settings = italian_settings(config)
    result["docs_dir"] = DOCS_DIR
    result["site_dir"] = SITE_DIR
    result.pop("exclude_docs", None)
    if result.get("site_url"):
        result["site_url"] = result["site_url"].rstrip("/") + f"/{IT_DIR}/"
    if settings.get("site_description"):
        result["site_description"] = settings["site_description"]
    theme = result.get("theme") or {}
    theme = {"name": theme} if isinstance(theme, str) else dict(theme)
    theme["language"] = IT_DIR
    if theme.get("custom_dir"):
        theme["custom_dir"] = str(root / theme["custom_dir"])
    result["theme"] = theme
    result["nav"] = _translate_nav(config.get("nav") or [], settings.get("nav") or {})
    extra = dict(result.get("extra") or {})
    extra.pop("i18n", None)
    # selettore di lingua: i link sono relativi alla radice della build, che per l'italiano
    # è `it/` del sito inglese
    extra["alternate"] = [
        {**alt, "link": "" if alt.get("lang") == IT_DIR else "../" + str(alt.get("link") or "")}
        for alt in extra.get("alternate") or []
    ]
    if not extra["alternate"]:
        extra.pop("alternate")
    result["extra"] = extra
    for plugin in result.get("plugins") or []:
        if isinstance(plugin, dict) and "mkdocstrings" in plugin:
            handlers = (plugin["mkdocstrings"] or {}).get("handlers") or {}
            for handler in handlers.values():
                if handler and handler.get("paths"):
                    handler["paths"] = [str(root / path) for path in handler["paths"]]
    return result


def rewrite_paths(line: str, sources: dict[str, str]) -> str:
    """Riporta i percorsi delle pagine assemblate sul file sorgente (`docs/cli.it.md`)."""

    def replace(match: re.Match[str]) -> str:
        path = match.group("path")
        return sources.get(path, path)

    return _ERROR_PATH.sub(replace, line)


def run_build(config_file: Path, sources: dict[str, str] | None = None) -> bool:
    """`zensical build --strict` su `config_file`; l'output va su stderr, intero.

    Con `sources` i percorsi delle pagine nell'output sono riportati al file sorgente.
    """
    command = [sys.executable, "-m", "zensical", "build", "--strict", "-f", str(config_file)]
    result = subprocess.run(
        command,
        cwd=config_file.parent,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    for line in result.stdout.splitlines():
        print(rewrite_paths(line, sources) if sources else line, file=sys.stderr)
    return result.returncode == 0


def build_italian(root: Path, config: dict[str, Any]) -> bool:
    """Build italiana in una cartella temporanea, copiata poi in `site/it/`."""
    with tempfile.TemporaryDirectory(prefix="docs-it-") as folder:
        work = Path(folder)
        sources = assemble_italian(root, work / DOCS_DIR)
        config_file = work / "mkdocs.yml"
        with config_file.open("w", encoding="utf-8") as handle:
            yaml.safe_dump(
                italian_config(config, root), handle, allow_unicode=True, sort_keys=False
            )
        ok = run_build(config_file, sources)
        built = work / SITE_DIR
        if built.is_dir():
            target = root / SITE_DIR / IT_DIR
            shutil.rmtree(target, ignore_errors=True)
            shutil.copytree(built, target)
    return ok


def build(root: Path) -> int:
    """Il comando unico: confronto delle lingue, build inglese, build italiana."""
    config = load_config(root)
    issues = check(root)
    _report(issues)
    # la build inglese pulisce `site/`: la italiana va dopo
    english_ok = run_build(root / "mkdocs.yml")
    italian_ok = build_italian(root, config)
    print(
        f"docs site: {len(issues)} language issue(s), "
        f"English build {'ok' if english_ok else 'failed'}, "
        f"Italian build {'ok' if italian_ok else 'failed'}",
        file=sys.stderr,
    )
    return 0 if not issues and english_ok and italian_ok else 1


# --- Anteprima ----------------------------------------------------------------------------


class _QuietHandler(SimpleHTTPRequestHandler):
    """Serve i file del sito senza una riga di log per ogni richiesta."""

    def log_message(self, format: str, *args: Any) -> None:
        pass


def serve(
    root: Path,
    port: int = SERVE_PORT,
    on_ready: Callable[[ThreadingHTTPServer], None] | None = None,
) -> int:
    """`build`, poi `site/` servito su `127.0.0.1` finché non lo si ferma (Ctrl+C).

    Il sito è servito anche se la build ha trovato problemi, per guardarli; l'esito resta
    quello della build. `on_ready` riceve il server appena è in ascolto.
    """
    outcome = build(root)
    handler = partial(_QuietHandler, directory=str(root / SITE_DIR))
    with ThreadingHTTPServer((SERVE_HOST, port), handler) as server:
        host, bound_port = server.server_address[:2]
        print(f"docs site: serving http://{host}:{bound_port}/ (Ctrl+C to stop)", file=sys.stderr)
        if on_ready is not None:
            on_ready(server)
        with contextlib.suppress(KeyboardInterrupt):
            server.serve_forever()
    return outcome


# --- Riga di comando ----------------------------------------------------------------------


def _report(issues: list[str]) -> None:
    for issue in issues:
        print(issue, file=sys.stderr)


def _cmd_check(root: Path) -> int:
    issues = check(root)
    _report(issues)
    print(f"docs site: {len(issues)} language issue(s)", file=sys.stderr)
    return 1 if issues else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("command", nargs="?", default="build", choices=["check", "build", "serve"])
    parser.add_argument("--root", type=Path, default=ROOT, help="project root (default: repo)")
    parser.add_argument("--port", type=int, default=SERVE_PORT, help="port for serve")
    args = parser.parse_args(argv)
    root = args.root.resolve()
    if args.command == "check":
        return _cmd_check(root)
    if args.command == "serve":
        return serve(root, args.port)
    return build(root)


if __name__ == "__main__":
    sys.exit(main())
