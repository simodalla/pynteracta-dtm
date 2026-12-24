# Task 11 – Sito della documentazione con Zensical, in inglese e in italiano

Stato: approvati
Spec: [spec.md](spec.md) · Piano: [plan.md](plan.md)

## Regole comuni

**Test.**

- Un test nuovo si scrive prima del codice e fallisce per il motivo giusto.
- Ogni test porta `@pytest.mark.criterio("11-Cmm")`.
- I test della spec stanno in `tests/unit/test_docs_languages.py` e caricano lo script per nome
  di file, con la funzione condivisa di `tests/unit/conftest.py`. I casi d'errore usano mini-siti
  in `tmp_path`; i test sul sito del repository usano la fixture di sessione `built_site`.

**Commit.**

- Si committa con i quattro controlli bloccanti verdi; la copertura di `src/` non cambia.
- Messaggi Conventional Commits in italiano, con l'id del task:
  - `build(docs):` per lo script, la configurazione del sito e le dipendenze;
  - `ci:` per i workflow;
  - `test:` per la sola caratterizzazione;
  - `docs:` per pagine, traduzioni, README e documenti.

**Cosa resta acceso fino alla chiusura.** Fino a T03 MkDocs resta installato e
`uv run mkdocs build --strict` funziona. Da T03 il sito si costruisce solo con il comando unico;
il job `docs` della CI torna verde con T04, quindi T03 e T04 si pubblicano insieme.

**Traduzioni (T08–T11).** Si parte dal testo inglese del momento. Ogni titolo ha `{ #id }` con
l'ancora inglese; i blocchi di codice sono copiati, con i soli commenti tradotti; i link sono gli
stessi (nelle pagine italiane i link relativi restano uguali, la build li porta sotto `/it/`).
Lessico del PRD, termini tecnici e nomi di codice in inglese, valori di esempio finti (RNF-003).

## Elenco

### [x] T01 – Caratterizzazione degli indirizzi pubblicati

- Criteri: prepara 11-C18
- Dipende da: nessuno
- Test: nessun test nuovo. Si verifica che `published_urls.txt` abbia 20 righe (19 pagine e
  `404.html`), ordinate, uguali ai `*.html` della build MkDocs di oggi.
- Passi:
  1. Costruire il sito con `uv run mkdocs build --strict -d <tmp>`.
  2. Scrivere l'elenco ordinato dei `*.html`, relativo alla cartella del sito, in
     `tests/fixtures/docs_site/published_urls.txt`, con un commento in testa (le righe `#` sono
     ignorate) che dice che dall'elenco non si toglie nulla.
  3. Commit `test: indirizzi pubblicati dal sito MkDocs (11-T01)`.

### [x] T02 – Confronto delle lingue e hook di pre-commit

- Criteri: 11-C08, 11-C09, 11-C10, 11-C11 (parte `check`), 11-C12, 11-C13, 11-C14
- Dipende da: nessuno
- Test: `test_docs_languages.py` con i test di `check` su coppie in `tmp_path` (titoli, blocchi,
  link, orfani, pagina senza traduzione, titoli del menu, coppia di README con link `/it/` e
  rimandi reciproci) e la lettura di `.pre-commit-config.yaml`.
- Passi:
  1. Funzione condivisa di caricamento dello script in `tests/unit/conftest.py`; scrivere i test
     e vederli fallire (script assente).
  2. Copiare da `pynteracta` la parte di `scripts/docs_site.py` che serve a `check`
     (configurazione, confronto, riga di comando), con intestazione e riferimenti adattati
     (ADR 0003, spec 11, versione di origine); `build` e `serve` arrivano in T03 e T05.
  3. Aggiungere `readme_pair()` e `normalize_readme_links()` e il confronto dei README in
     `check()`.
  4. Hook `docs-languages` in `.pre-commit-config.yaml` (`files` con `README(\.it)?\.md`).
  5. Commit `build(docs): confronto delle lingue del sito e dei README, comando check (11-T02)`.

### [x] T03 – Sito costruito da Zensical in due lingue

- Criteri: 11-C02, 11-C03, 11-C04, 11-C05, 11-C06, 11-C07, 11-C11 (parte build), 11-C15,
  11-C20
- Dipende da: T02
- Test: in `test_docs_languages.py` i test su `built_site` (lingua e descrizione, id dei titoli,
  rimandi API, selettore e `hreflang` su home e `api/views/`), i mini-siti con link rotti, ancora
  rotta in `.it.md`, pagina senza traduzione e redirect verso un file inesistente, la lettura di
  `pyproject.toml` e `mkdocs.yml`. In `test_docs_site.py` la fixture `site` passa a `built_site`,
  `search.json` sostituisce `search/search_index.json`, e i controlli sui valori finti, sugli id
  interni e sui documenti del metodo valgono anche per le `.it.md`, `README.it.md` e `site/it/`.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. `pyproject.toml` e `uv.lock`: via `mkdocs-material`, dentro `zensical~=0.1.7`.
  3. `mkdocs.yml` come il prototipo, ma con il menu e gli URL di oggi e senza redirect; titoli
     italiani di oggi in `extra.i18n.it`.
  4. Parte `build` dello script da `pynteracta` (assemblaggio italiano, configurazione
     italiana, riscrittura dei percorsi); `overrides/` con il commento su Zensical 0.1.7;
     fixture `built_site` in `tests/unit/conftest.py`.
  5. Commit `build(docs): sito costruito da Zensical in due lingue (11-T03)`.

### [x] T04 – CI e pubblicazione con il comando unico

- Criteri: 11-C16
- Dipende da: T03
- Test: `test_docs_languages.py` legge il job `docs` di `ci.yml` e `docs.yml`;
  `test_repository_files.py` aggiorna `CI_COMMANDS` e il test di `docs.yml`.
- Passi:
  1. Aggiornare i test e vederli fallire.
  2. `uv run python scripts/docs_site.py build` al posto di `uv run mkdocs build --strict` nei
     due workflow, con un commento che rimanda alla spec 11.
  3. Commit `ci: sito costruito con il comando unico in CI e nella pubblicazione (11-T04)`.

### [x] T05 – Anteprima delle due lingue

- Criteri: 11-C17
- Dipende da: T03
- Test: `serve()` su un mini-sito, porta 0 in un thread, GET `/` e `/it/`.
- Passi:
  1. Scrivere il test e vederlo fallire.
  2. Parte `serve` dello script da `pynteracta`.
  3. Commit `build(docs): anteprima locale delle due lingue, comando serve (11-T05)`.

### [x] T06 – Guide in sezioni, con i redirect

- Criteri: 11-C01, 11-C18, 11-C19, 11-C21, 11-C22, 11-C23; 11-C05 sulle pagine spostate
- Dipende da: T01, T03
- Test: su `built_site` l'elenco esatto delle pagine e dei redirect, gli indirizzi pubblicati,
  le destinazioni dei redirect con l'ancora, sitemap e ricerca, i titoli del menu contro
  `nav_en.txt` e `nav_it.txt`, le sezioni aperte; `missing_urls()` su una cartella con un
  indirizzo in meno. Il test di 11-C05 aggiunge `getting-started/configuration/` e
  `usage/views/`.
- Passi:
  1. Scrivere i test, `nav_en.txt`, `nav_it.txt` e le righe nuove di `published_urls.txt` (le 9
     guide ai nuovi URL e tutte le pagine sotto `it/`); vederli fallire.
  2. `git mv` delle 9 guide in `docs/getting-started/` e `docs/usage/`, con la riscrittura dei
     link relativi in tutte le pagine.
  3. `mkdocs.yml`: menu della spec, redirect, titoli italiani delle sezioni e delle voci API.
  4. Percorsi nuovi in `test_docs_site.py` e nei test `*_isolation.py`.
  5. Commit `build(docs): guide in sezioni con i redirect dai vecchi indirizzi (11-T06)`.

### [x] T07 – README in due lingue

- Criteri: 11-C24; 11-C13 sul repository
- Dipende da: T06
- Test: su `built_site` i link dei due README al sito (pagine costruite, non redirect, ancore
  esistenti, `README.it.md` sotto `it/`), nessun `blob/main/docs/`, rimando reciproco prima del
  primo `## `; `check` sul repository passa con la coppia dei README.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. `README.md`: rimando a `README.it.md` e link alle guide ai nuovi URL.
  3. `README.it.md`: traduzione, link al sito sotto `/it/`, rimando a `README.md`.
  4. Commit `docs: README in italiano e link alle guide nelle sezioni (11-T07)`.

### [x] T08 – Traduzione: home e "Per iniziare"

- Criteri: 11-C02, 11-C03 e 11-C08–C10 sulle pagine tradotte
- Dipende da: T06
- Test: il comando unico sul repository (test di `built_site`) e i test di contenuto estesi in
  T03 passano con le nuove `.it.md`; il test di 11-C02 cerca una frase di
  `getting-started/configuration.it.md` sotto `it/`.
- Passi:
  1. `docs/index.it.md`, `docs/getting-started/installation.it.md`, `configuration.it.md`,
     `authentication.it.md`.
  2. `uv run python scripts/docs_site.py build` a 0.
  3. Commit `docs: traduzione italiana della home e delle pagine per iniziare (11-T08)`.

### [x] T09 – Traduzione: catalogo, lettura e task

- Criteri: come T08
- Dipende da: T06
- Test: come T08.
- Passi:
  1. `docs/usage/catalog.it.md`, `reading.it.md`, `tasks.it.md`.
  2. `uv run python scripts/docs_site.py build` a 0.
  3. Commit `docs: traduzione italiana di catalogo, lettura e task (11-T09)`.

### [x] T10 – Traduzione: viste, tabelle ed esportazioni

- Criteri: come T08
- Dipende da: T06
- Test: come T08; il test di 11-C02 cerca una frase di `usage/views.it.md` sotto `it/`.
- Passi:
  1. `docs/usage/views.it.md`, `tables.it.md`, `exports.it.md`.
  2. `uv run python scripts/docs_site.py build` a 0.
  3. Commit `docs: traduzione italiana di viste, tabelle ed esportazioni (11-T10)`.

### [x] T11 – Traduzione: introduzioni del riferimento API

- Criteri: 11-C25; come T08
- Dipende da: T08, T09, T10
- Test: il test di 11-C25 (ogni pagina di `docs/` ha la sua `.it.md`, `README.it.md` esiste,
  `built_site` costruita con exit 0) si scrive prima e fallisce finché mancano le pagine API.
- Passi:
  1. Scrivere il test e vederlo fallire.
  2. Le 9 `docs/api/*.it.md`: testo introduttivo tradotto, direttive `:::` identiche.
  3. Commit `docs: traduzione italiana delle introduzioni API (11-T11)`.

### [x] T12 – Rilettura delle traduzioni (manuale)

- Criteri: verifica manuale della spec (correttezza dell'italiano, lessico, nessun dato di un ente)
- Chi: maintainer
- Cosa fare: rileggere le 19 `.it.md` e `README.it.md` sul sito in anteprima
  (`uv run python scripts/docs_site.py serve`), segnalare le correzioni; le correzioni le applica
  un commit `docs: correzioni alle traduzioni (11-T12)`.
- Esito: rilettura conclusa dal maintainer il 2026-12-24. Restano in inglese anche "session store",
  "report", "coding agent" e "AI agent", prima tradotti; nessun'altra correzione richiesta.

### [ ] T13 – Chiusura

- Criteri: nessuno nuovo; aggiorna i documenti
- Dipende da: T01–T12
- Test: `test_repository_files.py` (comandi della Configurazione SDD citati alla lettera in
  `CONTRIBUTING.md`, sempre 7); controlli bloccanti e di verifica aggiuntivi verdi.
- Passi:
  1. `CONTRIBUTING.md`: comando unico, `check`, `serve`, `zensical serve`, regola delle traduzioni
     e dei redirect.
  2. `CLAUDE.md`: stack con Zensical realizzato; controllo di verifica col comando unico; voce
     della checklist su `docs/` (traduzione, redirect, `published_urls.txt`); deroga e sezione
     Lingua senza "dalla spec 11".
  3. `specs/prd.md`: RNF-011 realizzato dalla spec 11, riga nella storia.
  4. Commit `docs: Chiusura: PRD e documenti (11-T13)`.

## Copertura dei criteri

| Criterio | Task |
|---|---|
| 11-C01 | T06 |
| 11-C02 | T03, T08, T10 |
| 11-C03 | T03 |
| 11-C04 | T03 |
| 11-C05 | T03, T06 |
| 11-C06 | T03 |
| 11-C07 | T03 |
| 11-C08 | T02 |
| 11-C09 | T02 |
| 11-C10 | T02 |
| 11-C11 | T02, T03 |
| 11-C12 | T02 |
| 11-C13 | T02, T07 |
| 11-C14 | T02 (configurazione); commit bloccato provato alla verifica |
| 11-C15 | T03 |
| 11-C16 | T04 |
| 11-C17 | T05 |
| 11-C18 | T01, T06 |
| 11-C19 | T06 |
| 11-C20 | T03 |
| 11-C21 | T06 |
| 11-C22 | T06 |
| 11-C23 | T06 |
| 11-C24 | T07 |
| 11-C25 | T11 |
