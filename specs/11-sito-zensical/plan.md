# Piano 11 – Sito della documentazione con Zensical, in inglese e in italiano

Stato: approvato
Spec: [spec.md](spec.md)

## Panoramica

Il sito passa all'impianto che `pynteracta` ha già chiuso con le sue spec 22 e 24. Sono tre parti.

- **`scripts/docs_site.py`**, ripreso da `pynteracta` (com’è dopo le spec 22 e 24), con i comandi
  `check`, `build` e `serve`. L'unica aggiunta è il confronto di `README.it.md` con
  `README.md`: usa le stesse funzioni delle pagine, con una normalizzazione dei link prima del
  confronto.
- **`overrides/`**, ripresi senza modifiche, per il selettore di lingua e gli `hreflang`.
- **`mkdocs.yml`**, riscritto per Zensical: variante `modern`, niente tab, `exclude_docs`,
  `extra.alternate`, `extra.i18n.it`, `redirects` e menu in sezioni.

Le 9 guide si spostano in `docs/getting-started/` e `docs/usage/`, con i link relativi
riscritti. Poi arrivano le 19 traduzioni `.it.md` e `README.it.md`.

I test della spec 11 stanno in un file nuovo. I test di contenuto delle spec 01–10 restano in
`tests/unit/test_docs_site.py`, ma cambiano in tre punti:

- passano alla build di Zensical, condivisa in una fixture di sessione;
- usano i nuovi percorsi;
- i controlli sui valori finti e sugli id interni si estendono alle traduzioni.

CI, pubblicazione, hook di pre-commit, dipendenze e documenti passano al comando unico.

Il prototipo del 2026-12-21, su una copia del repository con Zensical 0.1.7 e lo script e gli
override di `pynteracta` copiati così come sono, ha confermato quanto segue.

- Dopo lo spostamento delle guide e la riscrittura dei link, le due build `--strict` escono con
  codice 0 in circa 11 secondi in tutto.
- `site/` contiene 58 pagine HTML: 19 per lingua, le due `404.html` e 18 redirect.
- I redirect di Zensical conservano l'ancora. Le pagine sotto `/it/` hanno `lang="it"`, e i
  rimandi API delle pagine italiane restano sotto `/it/`. Il selettore porta alla pagina
  gemella.
- Il blocco `site_meta` e il partial `alternate.html` di `zensical-ui` 0.0.46, la versione
  portata da Zensical 0.1.7, sono uguali a quelli da cui gli override di `pynteracta` sono stati
  copiati: cambia solo l'indentazione.
- Lo script passa `ruff check` e `ty check`.

## Moduli e file

| File | Nuovo o modificato | Responsabilità |
|---|---|---|
| `scripts/docs_site.py` | nuovo | Copia dello script di `pynteracta` (ultimo commit che lo tocca: `6ee1ff2`, spec 22). Riferimenti alle spec e agli ADR adattati (ADR 0003, spec 11). Aggiunta: `readme_issues()` e `normalize_readme_links()`, che riportano un link `…/pynteracta-dtm/it/<pagina>` a `…/pynteracta-dtm/<pagina>` e `README.it.md` a `README.md`; `check()` confronta anche la coppia dei README con `compare_pages()`, con i titoli ridotti al solo livello (le ancore del README italiano sono italiane: GitHub e PyPI non leggono `{ #id }`). Messaggi in inglese, commenti e docstring in italiano, intestazione SPDX. |
| `overrides/main.html`, `overrides/partials/alternate.html` | nuovi | Copia da `pynteracta`; il commento dice "Zensical 0.1.7" e cita ADR 0003 e spec 11. |
| `mkdocs.yml` | modificato | Come il prototipo: `theme.variant: modern`, `custom_dir: overrides`, `features: [content.code.copy]` (via `navigation.sections`), `validation.anchors: warn`, `exclude_docs: "*.it.md"`, plugin `redirects` (9 voci), `autorefs` con `resolve_closest: true`, `mkdocstrings` invariato, `extra.alternate` (en, it), `extra.i18n.it` (descrizione e i 22 titoli del menu), `nav` della spec, estensioni con `attr_list` e `toc.permalink` in più. Commenti in italiano che rimandano allo script e alla regola dei redirect. |
| `docs/getting-started/{installation,configuration,authentication}.md` | spostati (`git mv`) | Dalla radice di `docs/`; link relativi riscritti. |
| `docs/usage/{catalog,reading,tasks,views,tables,exports}.md` | spostati (`git mv`) | Come sopra. |
| `docs/index.md`, `docs/api/*.md` | modificati | Solo i link verso le pagine spostate. |
| `docs/**/*.it.md` (19 file) | nuovi | Traduzioni, con l'ancora inglese `{ #id }` su ogni titolo e i blocchi di codice identici, tranne i commenti. |
| `README.md` | modificato | Rimando a `README.it.md` prima del primo titolo `##`; link alle guide verso i nuovi URL; anteprima e comando del sito, se citati. |
| `README.it.md` | nuovo | Traduzione del README, con i link al sito sotto `/it/` e il rimando a `README.md`. |
| `tests/unit/test_docs_languages.py` | nuovo | Test dei criteri della spec 11, ripresi da `tests/unit/test_docs_site.py` di `pynteracta` con il marker `@pytest.mark.criterio`, mini-siti in `tmp_path` e la build condivisa. |
| `tests/unit/conftest.py` | modificato | Fixture di sessione `built_site`: copia `docs/`, `overrides/`, `src/`, `mkdocs.yml` e i README in una cartella temporanea, lancia `docs_site.py build` una volta, restituisce la cartella `site/` e l'output. Il caricamento dello script per nome di file sta in una funzione condivisa. |
| `tests/unit/test_docs_site.py` | modificato | La fixture `site` usa `built_site` al posto di `mkdocs build`; percorsi `getting-started/…` e `usage/…`; `search.json` al posto di `search/search_index.json`; i controlli sui valori finti, sugli id interni e sui documenti del metodo valgono anche per le `.it.md`, per `README.it.md` e per `site/it/`. Le frasi inglesi cercate restano sulle pagine inglesi. |
| `tests/unit/test_{catalog,reading,views,deploy,materialize,exports,tasks}_isolation.py` | modificati | Percorsi delle pagine spostate nei controlli dei valori finti, più le loro `.it.md`. |
| `tests/unit/test_repository_files.py` | modificato | `CI_COMMANDS` e il test di `docs.yml` con il comando unico; il conteggio dei comandi della Configurazione SDD resta 7, perché il controllo del sito ne sostituisce uno. |
| `tests/fixtures/docs_site/published_urls.txt` | nuovo | Gli indirizzi pubblicati: i 20 della build MkDocs di oggi (19 pagine e `404.html`) più le 9 guide ai nuovi URL e tutte le pagine sotto `it/`. Non se ne toglie mai niente. |
| `tests/fixtures/docs_site/nav_en.txt`, `nav_it.txt` | nuovi | I 22 titoli del menu nelle due lingue, nell'ordine della spec. |
| `pyproject.toml`, `uv.lock` | modificati | Via `mkdocs-material`, dentro `zensical~=0.1.7`; `mkdocstrings[python]` resta. |
| `.pre-commit-config.yaml` | modificato | Hook `repo: local` `docs-languages`: `uv run python scripts/docs_site.py check`, `language: system`, `pass_filenames: false`, `files: ^(docs/.*\.md\|mkdocs\.yml\|README(\.it)?\.md)$`. |
| `.github/workflows/ci.yml`, `.github/workflows/docs.yml` | modificati | `uv run python scripts/docs_site.py build` al posto di `uv run mkdocs build --strict`; `docs.yml` carica sempre `site/`. |
| `CONTRIBUTING.md` | modificato | Comando unico, `check`, `serve` e `zensical serve`; regola delle traduzioni e dei redirect. |
| `CLAUDE.md` | modificato (chiusura) | Stack con Zensical realizzato; Configurazione SDD: controllo di verifica col comando unico, voce della checklist sulle pagine di `docs/` con la traduzione, il redirect e `published_urls.txt`; deroga e sezione Lingua senza "dalla spec 11". |
| `specs/prd.md` | modificato (chiusura) | RNF-011: la parte dell'ADR 0003 è realizzata; riga nella storia. |

## Modello dati e migrazioni

Non ci sono dati. Gli spostamenti dei file:

```
docs/installation.md    → docs/getting-started/installation.md
docs/configuration.md   → docs/getting-started/configuration.md
docs/authentication.md  → docs/getting-started/authentication.md
docs/catalog.md         → docs/usage/catalog.md
docs/reading.md         → docs/usage/reading.md
docs/tasks.md           → docs/usage/tasks.md
docs/views.md           → docs/usage/views.md
docs/tables.md          → docs/usage/tables.md
docs/exports.md         → docs/usage/exports.md
```

La mappa dei redirect in `mkdocs.yml` è la stessa, con i percorsi relativi a `docs/`. I link
relativi si riscrivono in modo meccanico: ogni destinazione `.md` si risolve sulla posizione
vecchia della pagina, si sostituisce con la posizione nuova e si ricalcola rispetto alla nuova
cartella della pagina. Le ancore restano. È la riscrittura provata nel prototipo.

## Flussi

```
docs_site.py build [--root .]
  1. check(root)
       find_orphans, check_nav_titles, compare_pages su ogni (x.md, x.it.md)  ← come pynteracta
       + se esistono README.md e README.it.md:
           compare_pages("README.it.md",
                         page_outline(README.md),
                         page_outline(README.it.md) con normalize_readme_links)
         titoli confrontati solo per livello: ancore tolte dalle due liste
         README.it.md senza README.md → orphan translation
  2. zensical build --strict su mkdocs.yml                                  → site/
  3. build italiana in TemporaryDirectory, copia in site/it/, percorsi riscritti verso docs/…it.md
  4. riepilogo; exit 0 solo se tutto è ok

docs_site.py check  → solo il passo 1 (hook di pre-commit)
docs_site.py serve [--port 8000] → build, poi http.server su 127.0.0.1
```

`normalize_readme_links()` lavora sul `Counter` dei link della pagina italiana. Il prefisso del
sito viene da `site_url` di `mkdocs.yml`. Un link esterno al sito resta com'è.

## Interfaccia

- `uv run python scripts/docs_site.py build` è il comando unico, e senza argomenti vale `build`.
  `check` fa solo il confronto; `serve [--port N]` costruisce e serve su `127.0.0.1:N`, 8000 di
  default. `uv run zensical serve` serve l'inglese con la ricarica automatica.
- Messaggi in inglese su stderr, uno per riga, con il percorso del file all'inizio, e una riga di
  riepilogo alla fine (`docs site: N language issue(s), English build ok, Italian build ok`).
- Sito: menu, URL e redirect della spec. Le sezioni sono le caselle del tema. Accessibilità:
  `lang` per lingua, `hreflang` e `aria-label` del selettore sono quelli del tema.

## Configurazione

Nessuna variabile d'ambiente. La porta dell'anteprima è un argomento. Le dipendenze cambiano in
`pyproject.toml`: `markdown`, `pymdown-extensions` e `pyyaml`, usate dallo script, arrivano con
Zensical, e `pyyaml` è già nel gruppo dev.

## Sicurezza e dati personali

- Lo script non legge credenziali né dati personali e non scrive log.
- L'anteprima ascolta solo su `127.0.0.1`. Il test di `serve` usa la porta 0 su loopback, che la
  chiusura della rete di `conftest.py` ammette (RNF-009).
- RNF-003: i test sui valori finti coprono anche le traduzioni e il sito italiano.
- RNF-010: le build `--strict` e il confronto delle lingue sono bloccanti in CI e nell'hook. La
  copertura resta quella di `src/pynteracta_dtm`, che la spec non tocca.

## Test di caratterizzazione

| Codice esistente | Comportamento da fissare | Test previsto |
|---|---|---|
| Build MkDocs di oggi | Elenco delle pagine pubblicate | Prima di toccare `mkdocs.yml` si costruisce il sito con MkDocs e si scrive l'elenco ordinato dei `*.html` all'inizio di `published_urls.txt`. Il test di 11-C18 lo usa da subito. |
| Contenuto delle pagine (test delle spec 01–10) | Frasi, valori finti, id interni, pagine nel menu | I test esistono già. Si adattano, nello stesso task dello spostamento, solo ai percorsi e alla build di Zensical, senza cambiare le frasi cercate. Si vede che passano prima e dopo. |
| `test_repository_files.py` | Comandi della CI e di `docs.yml`, comandi della Configurazione SDD citati in `CONTRIBUTING.md` | Esistono già; si aggiornano insieme ai workflow e alla chiusura. |

## Strategia di test

I test della spec stanno in `tests/unit/test_docs_languages.py`, con
`@pytest.mark.criterio("11-Cxx")`. I test sul sito del repository usano la fixture di sessione
`built_site`, una build per sessione di circa 11 secondi. Quelli sui casi d'errore usano
mini-siti in `tmp_path`, con due o tre pagine e senza mkdocstrings. Le funzioni di supporto
(`html_pages()`, `is_redirect()`, `redirect_target()`, `missing_urls()`, `heading_ids()`,
`nav_titles_of()`, `open_sections()`) si riprendono da `pynteracta`.

| Criterio | Test previsto | Tipo |
|---|---|---|
| 11-C01 | Le pagine HTML di `built_site` sono esattamente quelle di `published_urls.txt` più `it/404.html`; i redirect sono esattamente i 18 vecchi indirizzi; nessun percorso, né le sitemap né i `search.json`, contiene `.it/`. | unitario (build reale) |
| 11-C02 | Ogni pagina non di redirect sotto `site/it/` ha `lang="it"` e la descrizione italiana; `it/usage/views/` contiene una frase di `views.it.md`. | unitario (build reale) |
| 11-C03 | Per ogni pagina, gli `id` dei titoli `h1`–`h6` sotto `it/` sono uguali, in ordine, a quelli inglesi. | unitario (build reale) |
| 11-C04 | Ogni link verso `api/` in una pagina di `site/it/` resta sotto `it/`; nessuna pagina contiene la marca dei riferimenti non risolti di autorefs. | unitario (build reale) |
| 11-C05 | Parametrico su home, `getting-started/configuration/`, `usage/views/` e `api/views/`: il selettore e l'`hreflang` dell'head portano alla gemella nell'altra lingua, che non è un redirect. | unitario (build reale) |
| 11-C06 | Mini-sito con un link a una pagina inesistente e uno a un'ancora inesistente: `main(["build"])` ritorna 1 e l'output nomina la pagina. | unitario (mini-sito) |
| 11-C07 | Mini-sito con un'ancora rotta solo nella `.it.md`: exit 1 e `docs/<pagina>.it.md:<riga>` nell'output; `rewrite_paths()` su una riga registrata di Zensical. | unitario (mini-sito) |
| 11-C08 | `main(["check"])` su coppie in `tmp_path`: titolo mancante, livello diverso, ancora diversa, titoli scambiati → exit 1 con pagina e titolo; coppia uguale → exit 0. | unitario |
| 11-C09 | Blocco in meno, linguaggio diverso, ordine scambiato → exit 1; solo un commento tradotto → exit 0. | unitario |
| 11-C10 | Link esterno diverso, indirizzo ripetuto una volta in meno, link interno diverso → exit 1 con pagina e indirizzo; stesso insieme in altro ordine → exit 0. | unitario |
| 11-C11 | `.it.md` orfano → exit 1 e nome del file; pagina senza traduzione → `check` a 0 e, sul mini-sito costruito, `site/it/<pagina>/` col testo inglese. | unitario (mini-sito) |
| 11-C12 | Voce del menu senza titolo italiano → exit 1 e nome della voce; titolo uguale all'inglese → exit 0; le sezioni contano come voci. | unitario |
| 11-C13 | Coppia di README in `tmp_path`: titolo diverso, blocco in meno, link esterno diverso → exit 1 e `README.it.md` nell'output; link al sito sotto `/it/` al posto dell'inglese e rimandi reciproci → exit 0; `README.it.md` senza `README.md` → exit 1. | unitario |
| 11-C14 | `.pre-commit-config.yaml` ha l'hook `docs-languages` col comando `check`, `pass_filenames: false`, e `files` corrisponde a `docs/usage/views.it.md`, `mkdocs.yml`, `README.md` e `README.it.md` ma non a `src/x.py`. Il commit bloccato davvero si prova a mano alla verifica (vedi Rischi). | unitario + manuale |
| 11-C15 | Lettura di `pyproject.toml` e `mkdocs.yml`: niente `mkdocs-material`, `zensical~=0.1.7` nel gruppo dev, niente plugin `i18n`, `variant == "modern"`, nessuna delle tre `navigation.*`. | unitario |
| 11-C16 | Job `docs` di `ci.yml` e `docs.yml`: uno step lancia il comando unico, nessuno contiene `mkdocs build`, `upload-pages-artifact` ha `path: site/`. | unitario |
| 11-C17 | `serve()` su un mini-sito, porta 0 in un thread: GET `/` e `/it/` → 200 con la home della lingua; poi il server si ferma. | unitario (mini-sito) |
| 11-C18 | Nessun indirizzo di `published_urls.txt` manca da `built_site`; `missing_urls()` su una cartella con un indirizzo in meno lo nomina. | unitario (build reale) + unitario |
| 11-C19 | Parametrico sui 18 redirect: la destinazione risolta è la pagina nuova nella stessa lingua, esiste e non è un redirect; lo script della pagina aggiunge `window.location.hash`. | unitario (build reale) |
| 11-C20 | Mini-sito con un redirect verso un file inesistente → `main(["build"])` ritorna 1; con la destinazione giusta → 0. | unitario (mini-sito) |
| 11-C21 | Le due `sitemap.xml` e i due `search.json` non contengono i 9 vecchi indirizzi e contengono i 9 nuovi. | unitario (build reale) |
| 11-C22 | I titoli del menu di `index.html` e `it/index.html` sono quelli di `nav_en.txt` e `nav_it.txt`. | unitario (build reale) |
| 11-C23 | In una pagina di ogni sezione, nelle due lingue, è aperta solo la casella della sua sezione; nella home nessuna. | unitario (build reale) |
| 11-C24 | Nessun `blob/main/docs/` nei due README; ogni link a `https://simodalla.github.io/pynteracta-dtm/…` di `README.md` è una pagina inglese costruita che non è un redirect, e quelli di `README.it.md` sono pagine sotto `it/`, con le ancore esistenti; il rimando all'altro README sta prima del primo `## `. | unitario (build reale) |
| 11-C25 | Ogni `docs/**/*.md` non `.it.md` ha la sua `.it.md` ed esiste `README.it.md`; `built_site` è stata costruita con exit 0. | unitario (build reale) |

Ogni test si scrive prima della modifica che lo fa passare e si vede fallire. Per 11-C18 e
11-C24, che difendono anche il futuro, si prova a mano che falliscano togliendo un redirect e
sbagliando un link.

## Scelte tecniche

| Scelta | Alternative scartate | Motivo |
|---|---|---|
| Script e override copiati da `pynteracta`, con un'aggiunta minima per i README | Riscriverli; dipendere da `pynteracta` per lo script | RNF-011 chiede le stesse convenzioni. Lo script è provato e testato, e una copia vicina all'originale si riallinea a mano facilmente. `pynteracta` non espone lo script come interfaccia pubblica (RNF-012). |
| README confrontati con le funzioni delle pagine, normalizzando solo i link | Un confronto a parte per i README | Stesse regole di 11-C08–C10, senza codice nuovo oltre la normalizzazione. |
| Test della spec in `test_docs_languages.py`; i test di contenuto restano in `test_docs_site.py` (deciso con il maintainer) | Un solo file; rinominare il file esistente | La storia dei test delle spec 01–10 resta intatta e i file restano leggibili. |
| Una build del sito per sessione, nella suite unitaria, condivisa da tutti i test (deciso con il maintainer) | Marker a parte; una build per modulo come oggi | Nessun controllo nuovo nella Configurazione SDD; la suite fa già una build MkDocs. |
| Controlli sui valori finti e sugli id interni estesi alle traduzioni e a `site/it/` (deciso con il maintainer) | Solo pagine inglesi | RNF-003 vale per tutta la documentazione pubblicata. |
| Spostamento delle pagine, riscrittura dei link, menu, redirect e adattamento dei test di contenuto in un solo task | Un task per sezione | Con `--strict` gli stati intermedi sono rossi. |
| `git mv` per le pagine spostate | Copia e cancellazione | Git segue la storia delle pagine. |
| Traduzioni scritte a partire dal testo inglese di oggi, con i titoli `{ #id }` e i blocchi copiati | Traduzione libera, sistemata dopo il confronto | Il confronto delle lingue e la build guidano la scrittura; la rilettura del maintainer resta (verifica manuale). |

## Rischi

- **Sito pubblicato rotto tra il merge e il deploy**: i link del README puntano ai nuovi indirizzi,
  che esistono solo dopo il deploy di `docs.yml`, che parte da solo sul push di `main`. È una
  finestra di pochi minuti. Non ci sono rilasci su PyPI da riallineare.
- **Divergenza dallo script di `pynteracta`**: le correzioni future di là non arrivano da sole.
  Il commento in testa allo script dice da quale versione è copiato, e la spec lo mette fuori
  ambito.
- **Una minore nuova di Zensical** può cambiare il blocco `site_meta`, il formato dei percorsi
  negli errori o i redirect. La minore è bloccata, e 11-C05, 11-C07, 11-C19 e 11-C20 se ne
  accorgono.
- **Suite più lenta** di circa 11 secondi per la build condivisa più i mini-siti (meno di un
  secondo ciascuno). Oggi la suite fa già una build MkDocs.
- **Mole delle traduzioni**: circa 2.200 righe di Markdown più il README. Il confronto delle lingue
  blocca gli errori di struttura, non quelli di senso: per quelli c'è la rilettura del maintainer.
  Le traduzioni si dividono in più task, uno per gruppo di pagine.
- **11-C14 dimostra in automatico solo la configurazione dell'hook**: il commit bloccato si prova
  alla verifica con una modifica a una `.it.md` e `pre-commit run`.
- **Python 3.15 nel prototipo**: la CI gira anche su 3.12–3.14; Zensical ha wheel per tutte. Il job
  `docs` usa la versione di default di `uv`, come oggi.
