# Task 14 – Rilascio del pacchetto su PyPI e GitHub

Stato: approvati
Spec: [spec.md](spec.md) · Piano: [plan.md](plan.md)

## Regole comuni

**Test.**

- Un test nuovo si scrive prima del codice e fallisce per il motivo giusto.
- Ogni test porta `@pytest.mark.criterio("14-Cmm")`.
- Nessun test usa la rete: repository git in `tmp_path`, con un `origin` finto e senza gli hook e la
  configurazione git di chi lancia i test; PyPI simulato.
- I test dei workflow leggono i file YAML: il comportamento su GitHub si vede solo in T11.

**Commit.** Uno per task, con i quattro controlli bloccanti verdi. Messaggi Conventional Commits in
italiano con l'id del task. Questi messaggi entrano nel changelog pubblico solo se sono `feat`, `fix`
o `perf`: strumenti e workflow di rilascio usano `build` o `ci`, i documenti `docs`.

**Nessuna pubblicazione.** Nessun task eseguito da `/sddpa:implementa` crea tag, fa push o cambia
impostazioni su GitHub o PyPI.

## Elenco

### [x] T01 – Strumenti di versione e changelog

- Criteri: 14-C10 (contenuto del changelog), 14-C11
- Dipende da: nessuno
- Test: `tests/unit/test_release_config.py` lancia gli strumenti veri con la configurazione del
  repository. Versione: da `v0.2.0`, `feat` e incompatibilità (con `!` e con `BREAKING CHANGE`) danno
  0.3.0, `fix` e `perf` 0.2.1, gli altri tipi 0.2.0. Changelog: restano solo i quattro gruppi, con i
  titoli e l'ordine attesi, e una sezione per versione.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. `uv add --dev python-semantic-release git-cliff`; controllare che `uv.lock` non cambi le versioni
     già presenti.
  3. `[tool.semantic_release]` e `[tool.uv] cache-keys` in `pyproject.toml`, `cliff.toml`.
  4. Aggiornare il commento di `.github/dependabot.yml` sugli strumenti di rilascio.
  5. Commit `build: versione e changelog dai commit (14-T01)`.

### [x] T02 – Metadati del pacchetto

- Criteri: 14-C12
- Dipende da: nessuno
- Test: `tests/unit/test_packaging.py`, sui metadati installati: `pynteracta[google]>=0.21.0` senza
  limite superiore, stato "3 - Alpha", indirizzo `Changelog`.
- Passi:
  1. Scrivere i test: falliscono stato e indirizzo, passa quello sulla dipendenza, che non cambia.
  2. Aggiornare `pyproject.toml`; `uv build` e `scripts/check_dist.py` su una cartella pulita.
  3. Commit `build: stato Alpha e indirizzo del changelog nei metadati (14-T02)`.

### [x] T03 – `scripts/release.py`: controllo del tag e note

- Criteri: 14-C02, 14-C07 (note), 14-C10 (sezione mancante)
- Dipende da: T01, per la forma del changelog
- Test: `tests/unit/test_release_script.py`. `check-tag`: tutto a posto; numero diverso; commit fuori da
  `origin/main`; sezione mancante; più problemi riportati insieme. `notes`: prima sezione, ultima,
  versione assente, 0.2.1 distinta da 0.2.10.
- Passi:
  1. Scrivere i test e vederli fallire (script assente).
  2. Riga di comando, `check-tag` e `notes`, con messaggi in inglese e uscita 1 sui problemi.
  3. Commit `build: controllo del tag e note di rilascio (14-T03)`.

### [x] T04 – `scripts/release.py`: `pynteracta` minima e confronto con PyPI

- Criteri: 14-C04 (versione minima), 14-C06 (stessi file)
- Dipende da: T03
- Test: stesso file. `min-pynteracta` coincide con i metadati e fallisce senza requisito o senza `>=`.
  `check-pypi`: file uguali; file mancante; contenuto diverso; versione che compare dopo qualche
  lettura; attesa esaurita. Orologio e risposte sono simulati.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. `min-pynteracta` e `check-pypi`, con ripetizione della sola lettura per al più 2 minuti.
  3. Commit `build: versione minima di pynteracta e confronto con PyPI (14-T04)`.

### [x] T05 – Workflow di rilascio: avvio e controlli

- Criteri: 14-C01, 14-C02 (dipendenza dal controllo), 14-C03, 14-C04
- Dipende da: T03, T04
- Test: `tests/unit/test_release_workflow.py`. Unico avvio il push di `v*`; job `tag` con tutta la
  storia e il nome del tag passato da variabile d'ambiente; `ci` richiama `ci.yml`, che ammette
  `workflow_call`; `compat` ha i due giri, stampa la versione e usa `--no-sync`; `ci` e `compat`
  dipendono da `tag`; permesso predefinito di sola lettura; esecuzioni dello stesso tag non sovrapposte.
- Passi:
  1. Scrivere i test e vederli fallire; i test 01-C13 su `ci.yml` restano invariati.
  2. `workflow_call` in `ci.yml`; `release.yml` con `tag`, `ci` e `compat`.
  3. Provare in locale i comandi di `compat` in una copia temporanea, con la minima e con l'ultima.
  4. Commit `ci: controlli del rilascio al push del tag (14-T05)`.

### [x] T06 – Workflow di rilascio: pubblicazione

- Criteri: 14-C05, 14-C06, 14-C07, 14-C08, 14-C09
- Dipende da: T05
- Test: stesso file. `pypi` dipende da `ci` e `compat`, usa l'ambiente `pypi`, ha solo
  `id-token: write` e nessun checkout; `skip-existing` vale solo dal secondo tentativo;
  `github-release` dipende da `pypi`, ha solo `contents: write`, esegue `check-pypi` prima di creare la
  release e allega wheel e sdist con le note; nessuna build in `release.yml`; in `ci.yml`
  `check_dist.py` precede il caricamento di `dist`; nessun segreto o password; le due azioni di
  pubblicazione sono fissate a un commit.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. Job `pypi` e `github-release`, con i commit delle azioni riletti da GitHub in quel momento.
  3. Commit `ci: pubblicazione su PyPI e release di GitHub (14-T06)`.

### [x] T07 – README installabile da PyPI, con link assoluti

- Criteri: 14-C13
- Dipende da: nessuno
- Test: in `test_docs_languages.py` il confronto accetta i rimandi assoluti fra i due README e rifiuta
  un indirizzo assoluto sbagliato, mentre i test 11-C13 restano invariati; in `test_repository_files.py`
  nessun link relativo in `README.md` e il comando di installazione.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. Adattare `normalize_readme_links` in `scripts/docs_site.py`.
  3. `README.md` e `README.it.md`: sezione di installazione, link assoluti.
  4. Commit `docs: README con installazione da PyPI e link assoluti (14-T07)`.

### [x] T08 – Guida di installazione nelle due lingue

- Criteri: 14-C14
- Dipende da: T07, per le stesse formulazioni
- Test: in `test_docs_site.py`, per le due lingue: comandi con `uv tool`, `pipx` e `pip`, extra,
  passaggio da git, versione precisa, aggiornamento, ritorno alla precedente; nessuna frase sulla
  mancanza da PyPI. Si verifica anche con `uv run python scripts/docs_site.py build`.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. Provare i comandi di `uv tool` in cartelle temporanee con un pacchetto già pubblicato, per
     scrivere quelli che funzionano davvero, soprattutto il passaggio da git e il ritorno indietro.
  3. `installation.md`, poi `installation.it.md`; `index.md` e `index.it.md` solo se serve. Le ancore
     esistenti restano.
  4. Commit `docs: installazione da PyPI e su un server, nelle due lingue (14-T08)`.

### [x] T09 – Procedura di rilascio e segnalazioni di sicurezza

- Criteri: 14-C15
- Dipende da: T01–T06
- Test: in `test_repository_files.py`: `CONTRIBUTING.md` contiene preparazione iniziale, rilascio,
  ripresa e ritiro, con i comandi del piano; `SECURITY.md` rimanda alla segnalazione privata di GitHub e
  alla minore più recente, senza indirizzi di posta.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. Sezione "Releasing" di `CONTRIBUTING.md`, con il caso della 0.2.0 e la scadenza di 30 giorni.
  3. `SECURITY.md`.
  4. Seguire la procedura in una copia temporanea, con un `origin` finto, fino al tag locale; poi
     `check-tag` su quel tag deve passare.
  5. Commit `docs: procedura di rilascio e segnalazioni di sicurezza (14-T09)`.

### [x] T10 – Preparazione di PyPI e GitHub (manuale)

- Criteri: 14-C05 (impostazioni), 14-C09 (nessun token)
- Dipende da: T06, T09
- Chi: maintainer
- Cosa fare, prima del primo tag, seguendo `CONTRIBUTING.md`:
  - su PyPI, registrare il publisher in attesa per `pynteracta-dtm`: proprietario `simodalla`,
    repository `pynteracta-dtm`, workflow `release.yml`, ambiente `pypi`;
  - su GitHub, creare l'ambiente `pypi` con il maintainer come approvatore e i soli tag `v*` ammessi;
  - su GitHub, attivare le segnalazioni private di sicurezza.
- Esito: fatta dal maintainer il 2026-12-28. Su GitHub, riletto con l'API: ambiente `pypi` con il
  maintainer come unico approvatore, "Prevent self-review" spento, nessuno scavalcamento per gli
  amministratori e la sola regola per i tag `v*`; nessun segreto nell'ambiente né nel repository;
  segnalazioni private attive. Al primo controllo mancavano l'approvatore e il divieto di
  scavalcare, poi impostati. Il publisher in attesa su PyPI è confermato dal maintainer: da fuori non
  si vede, lo proverà il primo rilascio (T11).

### [x] T11 – Primo rilascio, 0.2.0 (manuale, dopo il merge)

- Criteri: 14-C16; parte sul campo di 14-C01, 14-C05, 14-C06, 14-C07, 14-C09
- Dipende da: T10, T12 e il merge della spec su `main`
- Chi: maintainer
- Cosa fare: seguire "Releasing" di `CONTRIBUTING.md`. Controllare che il workflow aspetti
  l'approvazione e che prima non ci sia nulla su PyPI né tra le release; dopo, che i file siano gli
  stessi nei due posti e che un'installazione pulita stampi `pynteracta-dtm 0.2.0`. Conviene farlo
  subito dopo il merge: il sito si pubblica al push su `main` e da quel momento propone
  un'installazione che funziona solo a rilascio avvenuto.
- Esito: superato il 2026-12-28, al primo tentativo. Merge, branch di rilascio e tag preparati su
  indicazione del maintainer, che ha approvato la pubblicazione su GitHub. Con i controlli verdi il
  workflow si è fermato sull'ambiente `pypi`: in quel momento la versione non era su PyPI e non c'era
  nessuna release. I test sono passati con `pynteracta` 0.21.0 e 0.22.6. Dopo l'approvazione, wheel e
  sdist hanno gli stessi SHA-256 su PyPI e nella release di GitHub, le cui note sono la sezione del
  changelog. Fuori dal repository e senza cache, `uv tool install pynteracta-dtm` riesce e
  `pynteracta-dtm --version` stampa `pynteracta-dtm 0.2.0`; lo stesso con `pipx` e, con l'extra
  `export` e la versione esatta, con `pip`.

### [x] T12 – Chiusura: PRD e documenti

- Criteri: nessuno nuovo
- Dipende da: T01–T09
- Test: i quattro controlli bloccanti, la copertura, `scripts/docs_site.py build`,
  `pre-commit run --all-files`, `uv build` con `check_dist.py`.
- Passi:
  1. `specs/prd.md`: RNF-013 e RNF-014 confermati e, se serve, precisati; attore "gestore del server"
     confermato per questo ambito; riga nella storia. Nessun requisito nuovo.
  2. `CLAUDE.md`: Stack allineato a ciò che la spec ha introdotto; voce della checklist su documenti e
     commit che finiscono nel changelog, solo se serve.
  3. Rileggere README, guida e `CONTRIBUTING.md` contro il comportamento finale.
  4. Commit `docs: PRD e documenti allineati ai rilasci (14-T12)`.

## Copertura dei criteri

| Criterio | Task |
|---|---|
| 14-C01 | T05, T11 |
| 14-C02 | T03, T05 |
| 14-C03 | T05 |
| 14-C04 | T04, T05 |
| 14-C05 | T06, T10, T11 |
| 14-C06 | T04, T06, T11 |
| 14-C07 | T03, T06, T11 |
| 14-C08 | T06 |
| 14-C09 | T06, T10, T11 |
| 14-C10 | T01, T03 |
| 14-C11 | T01 |
| 14-C12 | T02 |
| 14-C13 | T07 |
| 14-C14 | T08 |
| 14-C15 | T09 |
| 14-C16 | T11 |
