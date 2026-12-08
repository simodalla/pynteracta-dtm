# Task 01 – Bootstrap

Stato: approvati
Spec: [spec.md](spec.md) · Piano: [plan.md](plan.md)

Nota sui controlli: finché la spec 01 non è chiusa, i controlli della Configurazione SDD sono "da
preparare". Ogni task esegue quelli che esistono già a quel punto, e alla fine del task devono
essere verdi.

## Elenco

### [x] T01 – Pacchetto, licenza e configurazione degli strumenti

- Criteri: 01-C01 (versione unica, parte dei metadati), 01-C11
- Dipende da: nessuno
- Test: `tests/unit/test_packaging.py`: `importlib.metadata.version("pynteracta-dtm")` è uguale a
  `pynteracta_dtm.__version__`; ogni `.py` sotto `src/`, `tests/` e `scripts/` comincia con
  `# SPDX-License-Identifier: Apache-2.0`.
- Passi:
  1. Scrivere `tests/unit/test_packaging.py` con i due test, marcati `criterio`.
  2. Creare `pyproject.toml`: metadati (nome, descrizione, Python ≥ 3.12, `Apache-2.0`,
     `license-files`, classificatori 3.12–3.15, URL), versione dinamica da `hatchling`, build del
     wheel da `src/pynteracta_dtm`, gruppo `dev` con `ruff`, `ty` (fissato alla minore corrente),
     `pytest`; configurazione di `ruff` e `ty` come nel piano; `[tool.pytest]` con `testpaths`,
     `strict = true`, `addopts` (`--import-mode=importlib`, `-p pytester`), marker `criterio(id)` e
     `integration`.
  3. Creare `LICENSE` (testo Apache-2.0 di `pynteracta`), `.gitignore`,
     `src/pynteracta_dtm/__init__.py` con `__version__ = "0.1.0"` e `src/pynteracta_dtm/py.typed`.
  4. `uv sync` (nasce `uv.lock`, da versionare); `uv run ruff check .`,
     `uv run ruff format --check .`, `uv run ty check`, `uv run pytest -m "not integration"` verdi.

### [x] T02 – Comando `pynteracta-dtm` con `--version` e aiuto

- Criteri: 01-C01, 01-C02, 01-C03
- Dipende da: T01
- Test: `tests/unit/test_cli.py`: `--version` esce con 0 e stampa `pynteracta-dtm {__version__}`;
  il comando installato nel venv dà lo stesso output (sottoprocesso); `--help` esce con 0 con
  `Usage`, `--version` e la descrizione in inglese; senza argomenti output identico a `--help` e
  uscita 0; comando `foo` e opzione `--bogus` escono con 2, stdout vuoto, messaggio su stderr.
- Passi:
  1. In `tests/conftest.py`, fixture autouse che rendono stabile l'output della CLI (tolgono
     `FORCE_COLOR`, `CLICOLOR_FORCE`, `GITHUB_ACTIONS`; impostano `NO_COLOR`, `TERM=dumb` e una
     larghezza fissa), come in `pynteracta`.
  2. Scrivere `tests/unit/test_cli.py` e vederlo fallire.
  3. Creare `src/pynteracta_dtm/cli/__init__.py`: `app` Typer con `invoke_without_command=True`,
     callback con `--version` eager e stampa di `ctx.get_help()` senza sottocomando; testi in
     inglese.
  4. Aggiungere la dipendenza `typer` e lo script `pynteracta-dtm = "pynteracta_dtm.cli:app"`;
     `uv sync`; i quattro controlli verdi.

### [x] T03 – Regole del giro dei test: marker, integrazione, rete

- Criteri: 01-C06, 01-C07
- Dipende da: T02 (`tests/conftest.py`)
- Test: `tests/unit/test_pytest_setup.py`, con `pytester` in sottoprocesso e
  `-c <pyproject.toml del progetto>`: un test con `criterio("01-C99")` passa senza avvisi, uno con
  `criteri(...)` fa fallire la raccolta; con una copia di `tests/conftest.py`, sotto
  `-m "not integration"` il test in `tests/integration/` è deselezionato e una connessione a
  `192.0.2.1` fallisce con `NetworkAccessBlocked`, sotto `-m integration` il test di integrazione
  è selezionato. Nel giro normale `socket.create_connection(("192.0.2.1", 443))` e
  `socket.getaddrinfo("example.com", 443)` sollevano `NetworkAccessBlocked`.
- Passi:
  1. Scrivere i test di 01-C06 (passano già grazie a T01: fissano la configurazione).
  2. Scrivere i test di 01-C07 e vederli fallire.
  3. In `tests/conftest.py`: eccezione `NetworkAccessBlocked`, fixture autouse di guardia su
     `socket.getaddrinfo`, `socket.socket.connect` e `connect_ex` (loopback libero, test con marker
     `integration` esenti), hook `pytest_collection_modifyitems` che marca `integration` i test
     sotto `tests/integration/`.
  4. Creare `tests/integration/conftest.py` con la sola docstring che spiega la cartella.
  5. I quattro controlli verdi; `uv run pytest -m integration` non esegue nulla.

### [x] T04 – Misura della copertura con soglia

- Criteri: 01-C08
- Dipende da: T03
- Test: in `tests/unit/test_pytest_setup.py`, `pytester` in sottoprocesso in una cartella con una
  copia del `pyproject.toml` e un finto `src/pynteracta_dtm` (moduli caricati per percorso): con un
  file mai importato il report lo elenca al 0 % e l'uscita è diversa da 0; senza, l'uscita è 0.
- Passi:
  1. Scrivere il test e vederlo fallire.
  2. Aggiungere `pytest-cov` al gruppo `dev` e `[tool.coverage]` (`run.source`,
     `report.fail_under = 85`).
  3. `uv run pytest -m "not integration" --cov --cov-report=term-missing` esce con 0 e stampa il
     dettaglio per file; i quattro controlli verdi.

### [x] T05 – `pre-commit` con lint, formato, tipi e messaggi di commit

- Criteri: 01-C09
- Dipende da: T04
- Test: `tests/unit/test_repository_files.py`: `.pre-commit-config.yaml` ha gli hook `ruff-check`,
  `ruff-format`, `ty` e `conventional-pre-commit` sullo stadio `commit-msg`, e
  `default_install_hook_types` con `pre-commit` e `commit-msg`.
- Passi:
  1. Aggiungere `pre-commit` e `pyyaml` al gruppo `dev`; scrivere il test e vederlo fallire.
  2. Creare `.pre-commit-config.yaml` come in `pynteracta`, con `rev` correnti e quella di `ty`
     uguale alla minore fissata nel gruppo `dev`.
  3. `uv run pre-commit run --all-files` esce con 0.
  4. `uv run pre-commit install`; prova con `git commit --allow-empty -m "messaggio non conforme"`:
     deve essere rifiutato e nessun commit deve nascere. Annotare l'esito nel messaggio del commit
     del task.
  5. I quattro controlli verdi.

### [x] T06 – Sito di documentazione

- Criteri: 01-C10
- Dipende da: T05
- Test: `tests/unit/test_docs_site.py`: `mkdocs build --strict -d <tmp>` in sottoprocesso esce con
  0, esistono `index.html` e `installation/index.html`, nessun percorso contiene `prd`, `adr` o
  `specs`, `theme.language` è `en`.
- Passi:
  1. Aggiungere `mkdocs-material` e `mkdocstrings[python]` al gruppo `dev`; scrivere il test e
     vederlo fallire.
  2. Creare `mkdocs.yml` (tema `material` in inglese, `search`, `mkdocstrings` predisposto, nav
     Home e Installation, URL del repository e del sito).
  3. Scrivere `docs/index.md` e `docs/installation.md` in inglese, senza dati di un ente.
  4. `uv run mkdocs build --strict` esce con 0; i quattro controlli verdi.

### [x] T07 – Controllo dei pacchetti costruiti

- Criteri: 01-C04
- Dipende da: T02
- Test: nessun test di pytest (lo script scarica dipendenze). Si verifica con `uv build` e
  `uv run python scripts/check_dist.py dist`, che escono con 0, e facendolo fallire una volta su un
  caso costruito apposta (per esempio una cartella senza wheel) per vedere il messaggio e
  l'uscita 1. 01-C11 copre l'intestazione dello script.
- Passi:
  1. Scrivere `scripts/check_dist.py` (solo libreria standard più `uv` in sottoprocesso): contenuto
     e metadati di sdist e wheel, versione uguale a `__version__` letto senza importare,
     installazione del wheel in un venv temporaneo e `pynteracta-dtm --version`.
  2. `uv build` e lo script: uscita 0; prova del caso di errore.
  3. I quattro controlli verdi.

### [x] T08 – CI su GitHub Actions

- Criteri: 01-C13, 01-C05
- Dipende da: T06, T07
- Test: in `tests/unit/test_repository_files.py`: `ci.yml` si attiva su `push` senza filtro di
  branch e su `pull_request`; matrice `3.12`–`3.15` per tipi e test; presenti i comandi di lint,
  formato, tipi, test con copertura, `uv build`, `scripts/check_dist.py`, `mkdocs build --strict`.
- Passi:
  1. Scrivere il test e vederlo fallire.
  2. Creare `.github/workflows/ci.yml` con i job lint, tipi (matrice), test con copertura
     (matrice), build con `check_dist.py`, sito; `permissions: contents: read`; versioni delle
     azioni correnti.
  3. I quattro controlli e `uv run pre-commit run --all-files` verdi (`check-yaml` valida il file).

### [x] T09 – Pubblicazione del sito e Dependabot

- Criteri: 01-C14, 01-C15
- Dipende da: T08
- Test: in `tests/unit/test_repository_files.py`: `docs.yml` si attiva su `push` del solo `main`,
  fa la build rigorosa e `actions/deploy-pages`, con permessi `pages: write` e `id-token: write`;
  `dependabot.yml` ha gli ecosistemi `uv`, `github-actions` e `pre-commit`, tutti settimanali.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. Creare `.github/workflows/docs.yml`.
  3. Creare `.github/dependabot.yml` copiando la configurazione di `pynteracta` (orari, gruppi,
     prefissi, etichette).
  4. I quattro controlli e `uv run pre-commit run --all-files` verdi.

### [x] T10 – README e CONTRIBUTING

- Criteri: 01-C12
- Dipende da: T09
- Test: in `tests/unit/test_repository_files.py`: `README.md` contiene la dichiarazione
  "unofficial"; i comandi tra backtick delle righe "Controlli bloccanti", "Copertura" e "Controlli
  di verifica aggiuntivi" del `CLAUDE.md` compaiono uguali in `CONTRIBUTING.md`.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. Scrivere `README.md` in inglese: cos'è, non ufficiale né affiliato a Interacta, installazione,
     rimandi al sito e a CONTRIBUTING.
  3. Scrivere `CONTRIBUTING.md` in inglese: preparazione, branch e commit, controlli, marker
     `criterio`, test di integrazione, build e `check_dist.py`, Dependabot e regola sulla minore di
     `ty`.
  4. I quattro controlli verdi; rilettura della lingua.

### [x] T11 – Primo push e prove su GitHub (manuale)

- Criteri: 01-C13, 01-C14, 01-C15 (parte manuale)
- Chi: maintainer
- Cosa fare: creare il repository su GitHub (nome previsto `simodalla/pynteracta-dtm`; se diverso,
  correggere gli indirizzi prima del push), impostare Pages con sorgente "GitHub Actions", fare il
  primo push. Poi: la CI gira e passa su una pull request di prova, e fallisce se nella PR si
  introduce apposta un errore di lint; dopo il push su `main` il sito risponde all'indirizzo di
  Pages; nelle impostazioni Dependabot risulta attivo per `uv`, `github-actions` e `pre-commit`.
  Fino ad allora la verifica della spec dichiara che questi criteri sono coperti solo dai test sui
  file.
- Esito: fatto, 2026-12-08, eseguito da Claude su incarico del maintainer.
  - Repository pubblico `simodalla/pynteracta-dtm` creato, con `main` come branch predefinito;
    Pages impostato con sorgente "GitHub Actions".
  - 01-C13, verificato: sulla pull request di prova n. 1 (branch `prova_ci_01`, uguale a
    `spec_01_bootstrap`) la CI è passata con tutti gli undici job verdi: lint, tipi e test su
    3.12, 3.13, 3.14 e 3.15, build dei pacchetti con `check_dist.py`, build del sito. Dopo un
    commit con un import inutilizzato messo apposta, la CI è fallita sul solo job Lint (`F401`,
    uscita 1). La pull request è stata chiusa senza unirla e il branch di prova eliminato. La CI
    è passata anche sui push di `spec_01_bootstrap` e, dopo il merge, di `main`.
  - 01-C14, verificato: dopo il merge della spec e il push di `main` (commit `1854857`) il
    workflow Docs è terminato con successo e il sito risponde all'indirizzo di Pages, con la home
    e la pagina di installazione (HTTP 200).
  - 01-C15, verificato: dopo lo stesso push Dependabot ha avviato da sé un aggiornamento per
    ciascuno dei tre ecosistemi (`uv`, `github_actions`, `pre_commit`).

### [x] T12 – Chiusura: CLAUDE.md e PRD

- Criteri: 01-C16, 01-C05
- Dipende da: T10
- Test: in `tests/unit/test_repository_files.py`: `CLAUDE.md` non contiene "(da preparare nella
  spec 01)".
- Passi:
  1. Scrivere il test e vederlo fallire.
  2. `CLAUDE.md`: sezione Stack al presente con le dipendenze effettive (e quelle che entreranno
     con le spec successive); tolte le diciture "(da preparare nella spec 01)".
  3. `specs/prd.md`: RNF-003, RNF-009, RNF-010 e RNF-011 annotati come confermati con la spec 01;
     riga nella storia del documento. Requisiti nuovi: nessuno.
  4. Eseguire così come sono scritti tutti i comandi della Configurazione SDD (controlli bloccanti,
     copertura, controlli aggiuntivi): tutti con uscita 0.

### [x] T13 – Contenuto dell'sdist

Aggiunto dopo l'implementazione di T07, che ha mostrato cosa finisce nell'sdist con il contenuto
predefinito di `hatchling`.

- Criteri: 01-C17
- Dipende da: T07, T10
- Test: `tests/unit/test_packaging.py`: `[tool.hatch.build.targets.sdist] include` di
  `pyproject.toml` è `["/src"]`. Il contenuto effettivo si verifica con `uv build` e
  `uv run python scripts/check_dist.py dist`, come 01-C04.
- Passi:
  1. Scrivere il test e aggiungere a `scripts/check_dist.py` il controllo del contenuto dell'sdist
     (solo `src/`, `LICENSE`, `README.md`, `pyproject.toml`, `PKG-INFO`, `.gitignore`); vedere
     fallire il test e, sui pacchetti costruiti prima della modifica, lo script.
  2. Limitare l'sdist in `pyproject.toml`; `uv build` e lo script escono con 0.
  3. Aggiornare la descrizione dello script in `CONTRIBUTING.md`.
  4. I quattro controlli verdi.

## Copertura dei criteri

| Criterio | Task |
|---|---|
| 01-C01 | T01, T02 |
| 01-C02 | T02 |
| 01-C03 | T02 |
| 01-C04 | T07 |
| 01-C05 | T08, T12 (e ogni task) |
| 01-C06 | T03 |
| 01-C07 | T03 |
| 01-C08 | T04 |
| 01-C09 | T05 |
| 01-C10 | T06 |
| 01-C11 | T01 |
| 01-C12 | T10 |
| 01-C13 | T08, T11 |
| 01-C14 | T09, T11 |
| 01-C15 | T09, T11 |
| 01-C16 | T12 |
| 01-C17 | T13 |
