# Piano 01 – Bootstrap

Stato: approvato
Spec: [spec.md](spec.md)

## Panoramica

Si prepara un progetto `uv` con layout `src/`, costruito da `hatchling`, che riprende da
`pynteracta` configurazione di `ruff`, `ty`, `pytest`, copertura, `pre-commit`, sito e CI. Il
pacchetto `pynteracta_dtm` contiene solo la versione e un'app Typer senza sottocomandi, con
l'opzione `--version` e l'aiuto mostrato anche senza argomenti. Le regole del giro dei test (marker
`criterio` obbligatoriamente registrato, cartella `tests/integration` marcata e esclusa, connessioni
verso host esterni bloccate) stanno in `pyproject.toml` e in `tests/conftest.py`, e si provano con
`pytester` lanciando un pytest annidato con la configurazione vera del progetto. I criteri che
dipendono da GitHub o da comandi esterni hanno, oltre alla verifica manuale prevista dalla spec,
test che leggono i file di configurazione (workflow, Dependabot, `pre-commit`, `README.md`,
`CONTRIBUTING.md`, `CLAUDE.md`). Il controllo dei pacchetti costruiti (01-C04) sta in uno script
che usano sia la CI sia `/sddpa:verifica`. In chiusura si aggiornano `CLAUDE.md` e PRD.

## Moduli e file

| File | Nuovo o modificato | Responsabilità |
|---|---|---|
| `pyproject.toml` | nuovo | metadati del pacchetto (nome `pynteracta-dtm`, Python ≥ 3.12, licenza `Apache-2.0`, `license-files`, classificatori 3.12–3.15, URL del repository e del sito), versione dinamica letta da `__init__.py`, contenuto dell'sdist limitato a `src/` (`[tool.hatch.build.targets.sdist] include`), script `pynteracta-dtm = "pynteracta_dtm.cli:app"`, dipendenza di esecuzione `typer`, gruppo `dev`, configurazione di `ruff`, `ty`, `pytest`, `coverage` |
| `uv.lock` | nuovo | lock delle dipendenze, versionato; la CI usa `uv sync --frozen` |
| `.gitignore` | nuovo | `.venv/`, cache di `ruff`/`pytest`/`ty`, `.coverage`, `coverage.xml`, `dist/`, `site/` |
| `LICENSE` | nuovo | testo Apache-2.0, lo stesso di `pynteracta` |
| `README.md` | nuovo | in inglese: cos'è lo strumento, dichiarazione che non è ufficiale né affiliato a Interacta, installazione, rimando al sito e a `CONTRIBUTING.md` |
| `CONTRIBUTING.md` | nuovo | in inglese, come in `pynteracta`: preparazione con `uv sync` e `uv run pre-commit install`, convenzioni di branch e commit, i comandi dei controlli bloccanti, della copertura e dei controlli aggiuntivi scritti uguali alla Configurazione SDD, marker `criterio`, test di integrazione, build e controllo dei pacchetti, aggiornamento delle dipendenze |
| `src/pynteracta_dtm/__init__.py` | nuovo | docstring del pacchetto e `__version__ = "0.1.0"`, unica fonte della versione |
| `src/pynteracta_dtm/py.typed` | nuovo | marcatore PEP 561, come in `pynteracta` |
| `src/pynteracta_dtm/cli/__init__.py` | nuovo | `app` Typer: callback con `--version` (eager) e stampa dell'aiuto quando non c'è un sottocomando |
| `tests/conftest.py` | nuovo | fixture autouse per un output della CLI stabile (niente colori forzati, larghezza fissa), guardia di rete, marcatura automatica dei test in `tests/integration/` |
| `tests/integration/conftest.py` | nuovo | solo docstring: cosa ci andrà e che i test di questa cartella sono esclusi dal giro normale; tiene la cartella nel repository |
| `tests/unit/test_cli.py` | nuovo | 01-C01, 01-C02, 01-C03 |
| `tests/unit/test_packaging.py` | nuovo | versione unica (01-C01), intestazioni SPDX (01-C11) |
| `tests/unit/test_pytest_setup.py` | nuovo | marker `criterio` (01-C06), integrazione e rete (01-C07), copertura (01-C08), con `pytester` |
| `tests/unit/test_docs_site.py` | nuovo | build rigorosa del sito in una cartella temporanea e contenuto (01-C10) |
| `tests/unit/test_repository_files.py` | nuovo | `pre-commit` (01-C09), `README.md` e `CONTRIBUTING.md` (01-C12), workflow (01-C13, 01-C14), Dependabot (01-C15), `CLAUDE.md` (01-C16) |
| `scripts/check_dist.py` | nuovo | controllo di sdist e wheel in `dist/`, contenuto dell'sdist e installazione pulita (01-C04, 01-C17) |
| `.pre-commit-config.yaml` | nuovo | hook `pre-commit-hooks` (toml, yaml, fine file, spazi), `ruff-check --fix`, `ruff-format`, `ty`, `conventional-pre-commit` sullo stadio `commit-msg`; `default_install_hook_types: [pre-commit, commit-msg]` |
| `mkdocs.yml` | nuovo | tema `material` in inglese, `search` e `mkdocstrings` (Python, `paths: [src]`, stile Google) predisposto, navigazione Home e Installation |
| `docs/index.md` | nuovo | home in inglese |
| `docs/installation.md` | nuovo | installazione in inglese: requisiti, installazione dal repository GitHub con `uv tool install` o `pip`, prova con `--version` |
| `.github/workflows/ci.yml` | nuovo | lint, tipi, test con copertura, build con controllo dei pacchetti, build del sito |
| `.github/workflows/docs.yml` | nuovo | build e pubblicazione su GitHub Pages a ogni push su `main` |
| `.github/dependabot.yml` | nuovo | aggiornamenti settimanali per gli ecosistemi `uv`, `github-actions` e `pre-commit`, con la configurazione di `pynteracta`: lunedì alle 06:00 `Europe/Rome`, al massimo 5 PR per ecosistema, gruppi per minori e patch (runtime, dev, sicurezza, azioni, hook), prefissi di commit Conventional Commits (`build` per le dipendenze di esecuzione, `chore` per quelle di sviluppo e per gli hook, `ci` per le azioni), etichette `dependencies` più quella dell'ecosistema |
| `CLAUDE.md` | modificato | sezione Stack al presente, tolte le diciture "(da preparare nella spec 01)" dalla Configurazione SDD |
| `specs/prd.md` | modificato | conferma di RNF-003, RNF-009, RNF-010 e RNF-011 (decisione della spec) e riga nella storia del documento |

## Modello dati e migrazioni

Nessuna modifica: lo strumento non ha dati né configurazione in questa spec.

## Flussi

```text
pynteracta-dtm [args]
  └─ app()  (Typer, invoke_without_command=True)
       ├─ --version   → callback eager: stampa "pynteracta-dtm <__version__>" su stdout, uscita 0
       ├─ --help      → aiuto di Typer su stdout, uscita 0
       ├─ nessun arg. → callback principale: ctx.invoked_subcommand è None
       │                → stampa ctx.get_help() su stdout, uscita 0
       └─ altro (comando o opzione sconosciuti)
                      → errore d'uso di Click/Typer su stderr, uscita 2
```

Si usa `invoke_without_command=True` con la stampa dell'aiuto nel callback, non
`no_args_is_help=True`: con le versioni correnti di Typer `no_args_is_help` mostra l'aiuto ma esce
con codice 2 (provato durante lo studio), mentre 01-C02 chiede 0.

Giro dei test:

```text
pytest
  ├─ configurazione ([tool.pytest]): strict = true → marker non registrato = errore di raccolta
  ├─ pytest_collection_modifyitems: test sotto tests/integration/ → marker integration
  ├─ -m "not integration": quei test sono deselezionati e non girano
  └─ fixture autouse di guardia (tranne test con marker integration):
       socket.getaddrinfo   con nome non locale          → NetworkAccessBlocked
       socket.socket.connect/connect_ex verso IP non di loopback → NetworkAccessBlocked
```

Controllo dei pacchetti (CI e `/sddpa:verifica`):

```text
uv build
uv run python scripts/check_dist.py dist
  ├─ sdist: contiene LICENSE e PKG-INFO; PKG-INFO dichiara Requires-Python >=3.12 e License-Expression Apache-2.0
  ├─ sdist: ogni file sta sotto src/ oppure è LICENSE, README.md, pyproject.toml, PKG-INFO o .gitignore
  ├─ wheel: METADATA con gli stessi campi, License-File LICENSE e LICENSE fra i file
  ├─ versione di sdist e wheel = __version__ letto (senza importare) da src/pynteracta_dtm/__init__.py
  └─ uv venv <cartella temporanea> + uv pip install <wheel> + <venv>/bin/pynteracta-dtm --version
       → uscita 0 e output "pynteracta-dtm <__version__>"
  errore su uno dei punti → messaggio su stderr, uscita 1
```

## Interfaccia

CLI, in inglese:

- `pynteracta-dtm --version` → `pynteracta-dtm 0.1.0` su una riga.
- `pynteracta-dtm --help` e `pynteracta-dtm` → aiuto di Typer con la descrizione
  "Unofficial command-line client for the Interacta™ BigQuery datamart." e l'opzione `--version`
  ("Show the pynteracta-dtm version and exit.").
- Comando o opzione sconosciuti → messaggio d'errore di Typer ("No such command …",
  "No such option …") su stderr, codice 2.

Nessuna opzione corta `-V`: la spec nomina solo `--version`.

L'aiuto elenca anche `--install-completion` e `--show-completion`: sono le opzioni di
completamento della shell che Typer aggiunge a ogni app (`add_completion`, attivo per
impostazione predefinita) e che la spec ammette così come sono. Non hanno codice né test propri.

Sito: due pagine in inglese, `Home` e `Installation`; `mkdocstrings` configurato ma non usato.

## Configurazione

Nessuna variabile d'ambiente dello strumento. Il progetto non ha un file di esempio dell'ambiente;
quello dei test di integrazione nasce con la spec che scrive il primo test vero.

Configurazione degli strumenti in `pyproject.toml`:

- `ruff`: `target-version = "py312"`, `line-length = 100`, stesse regole di `pynteracta`
  (`E F W I B UP SIM RUF N PT PL ANN`, `ANN401` ignorata, `ANN` ignorata in `tests/` e `scripts/`),
  formato che esclude il Markdown.
- `ty`: `python-version = "3.12"`, `include = ["src"]`, stesse regole rese errori di `pynteracta`
  ed `error-on-warning = true`. Versione fissata alla minore corrente (`ty~=<minore>` nel gruppo
  `dev` e la stessa `rev` dell'hook), come in `pynteracta`.
- `pytest` (tabella `[tool.pytest]`, pytest ≥ 9): `testpaths = ["tests"]`,
  `strict = true`, `addopts = ["--import-mode=importlib", "-p", "pytester"]`, marker
  `criterio(id)` e `integration`.
- `coverage`: `run.source = ["src/pynteracta_dtm"]` (riporta anche i file mai importati),
  `report.fail_under = 85`.

Gruppo `dev`: `ruff`, `ty`, `pytest`, `pytest-cov`, `pre-commit`, `pyyaml` (letto dai test dei file
di configurazione), `mkdocs-material`, `mkdocstrings[python]`. Versioni minime quelle correnti al
momento del task, risolte da `uv add`.

## Sicurezza e dati personali

- **RNF-003.** README, CONTRIBUTING, pagine del sito, test e configurazione non contengono dati di
  un ente: gli unici indirizzi sono quelli del repository pubblico e del sito su GitHub. Nei test
  della guardia di rete l'host esterno è un indirizzo di documentazione (`192.0.2.1`, TEST-NET-1)
  o un nome riservato (`example.com`), mai raggiunto davvero.
- **RNF-009.** La guardia di rete fa fallire ogni test del giro normale che risolve un nome non
  locale o si connette a un indirizzo che non è di loopback. Il loopback resta libero, perché la
  spec non lo vincola. I test che costruiscono il sito o lanciano pytest annidati girano in locale
  senza rete; `check_dist.py`, che installa il wheel e scarica le dipendenze, non è un test di
  pytest ma un comando di CI e di verifica.
- **RNF-010.** Le soglie e le regole sono quelle della Configurazione SDD e di `pynteracta`; la
  soglia di copertura sta in `fail_under`, così il comando della Configurazione SDD fallisce senza
  opzioni in più, in locale come in CI.
- **Segreti nella CI.** Nessun segreto: `ci.yml` ha `permissions: contents: read`; `docs.yml` ha
  solo `pages: write` e `id-token: write` per il token che GitHub fornisce a Pages.
- Dati personali: non pertinente, lo strumento non legge né scrive dati.

## Test di caratterizzazione

| Codice esistente | Comportamento da fissare | Test previsto |
|---|---|---|

Nessuno: il repository non contiene codice. `CLAUDE.md` e PRD cambiano solo nel testo.

## Strategia di test

| Criterio | Test previsto | Tipo |
|---|---|---|
| 01-C01 | `CliRunner`: `--version` esce con 0 e stampa `pynteracta-dtm {__version__}`; `importlib.metadata.version("pynteracta-dtm") == __version__`; il comando installato nell'ambiente (`<bin del venv>/pynteracta-dtm --version`, via `subprocess`) dà lo stesso output | unitario |
| 01-C02 | `CliRunner`: `--help` esce con 0, contiene `Usage`, `--version` e la descrizione in inglese; senza argomenti esce con 0 e l'output è identico a quello di `--help` | unitario |
| 01-C03 | `CliRunner`, parametrizzato su un comando (`foo`) e un'opzione (`--bogus`) inesistenti: uscita 2, stdout vuoto, stderr con "No such command"/"No such option" | unitario |
| 01-C04 | `uv build` e `uv run python scripts/check_dist.py dist` escono con 0 (contenuto e metadati dei due pacchetti, installazione pulita, `--version`) | comando, in CI e in `/sddpa:verifica` |
| 01-C05 | i quattro controlli bloccanti escono con 0 | comando, in CI e in `/sddpa:verifica` |
| 01-C06 | `pytester` (sottoprocesso) con `-c <pyproject.toml del progetto>`: un test marcato `criterio("01-C99")` passa e l'esito non riporta avvisi; un test marcato `criteri(...)` fa fallire la raccolta con il messaggio di marker non trovato | unitario |
| 01-C07 | `pytester` (sottoprocesso) con la configurazione del progetto e una copia di `tests/conftest.py`: con `-m "not integration"` il test in `tests/integration/` è deselezionato e un test che si connette a `192.0.2.1` fallisce con `NetworkAccessBlocked`; con `-m integration` lo stesso test di integrazione viene selezionato. In più, nel giro normale, `socket.create_connection(("192.0.2.1", 443))` e `socket.getaddrinfo("example.com", 443)` sollevano `NetworkAccessBlocked` | unitario |
| 01-C08 | `pytester` (sottoprocesso) in una cartella con una copia del `pyproject.toml` del progetto e un finto `src/pynteracta_dtm` con un file coperto e uno mai importato (i moduli si caricano per percorso, non si importa il pacchetto installato): il report elenca entrambi i file, quello non importato al 0 %, ed esce con codice diverso da 0; senza il file non coperto esce con 0 | unitario |
| 01-C09 | lettura di `.pre-commit-config.yaml`: hook `ruff-check`, `ruff-format`, `ty` e `conventional-pre-commit` sullo stadio `commit-msg`, `default_install_hook_types` con `pre-commit` e `commit-msg`; `uv run pre-commit run --all-files` esce con 0; commit di prova con messaggio non conforme rifiutato | unitario + comando + manuale |
| 01-C10 | build del sito con `mkdocs build --strict -d <tmp>` in sottoprocesso: uscita 0, esistono `index.html` e `installation/index.html`, nessun percorso del sito contiene `prd`, `adr` o `specs`; `theme.language` è `en`. La lingua del testo si controlla rileggendolo | unitario + manuale |
| 01-C11 | ogni `.py` sotto `src/`, `tests/` e `scripts/` comincia con `# SPDX-License-Identifier: Apache-2.0` | unitario |
| 01-C12 | `README.md` contiene la dichiarazione "unofficial"; i comandi tra backtick delle righe "Controlli bloccanti", "Copertura" e "Controlli di verifica aggiuntivi" del `CLAUDE.md` compaiono uguali in `CONTRIBUTING.md`. La lingua inglese si controlla rileggendo | unitario + manuale |
| 01-C13 | lettura di `ci.yml`: trigger `push` senza filtro di branch e `pull_request`; matrice `3.12`, `3.13`, `3.14`, `3.15` per tipi e test; presenti i comandi di lint, formato, tipi, test con copertura, `uv build`, `scripts/check_dist.py` e `mkdocs build --strict`. Al primo push: la CI passa su una PR di prova e fallisce con un errore di lint introdotto apposta | unitario + manuale |
| 01-C14 | lettura di `docs.yml`: trigger `push` sul solo `main`, build rigorosa, `actions/deploy-pages`, permessi `pages: write` e `id-token: write`. Al primo push su `main` il sito risponde all'indirizzo di Pages | unitario + manuale |
| 01-C15 | lettura di `dependabot.yml`: ecosistemi `uv`, `github-actions` e `pre-commit`, tutti con `interval: weekly`. Al primo push Dependabot risulta attivo per i tre ecosistemi nelle impostazioni | unitario + manuale |
| 01-C16 | `CLAUDE.md` non contiene "(da preparare nella spec 01)"; i comandi della Configurazione SDD si eseguono così come sono scritti | unitario + comando in `/sddpa:verifica` |
| 01-C17 | lettura di `pyproject.toml`: `[tool.hatch.build.targets.sdist] include` è `["/src"]`; `scripts/check_dist.py` fallisce se l'sdist contiene un file fuori da `src/` che non sia `LICENSE`, `README.md`, `pyproject.toml`, `PKG-INFO` o `.gitignore` | unitario + comando, in CI e in `/sddpa:verifica` |

Ogni test porta `@pytest.mark.criterio("01-Cxx")`. Il test di 01-C16 nasce con il task che
aggiorna il `CLAUDE.md`, che è l'ultimo.

## Scelte tecniche

| Scelta | Alternative scartate | Motivo |
|---|---|---|
| Aiuto senza argomenti con `invoke_without_command=True` e stampa di `ctx.get_help()` nel callback. | `no_args_is_help=True` come in `pynteracta`. | Con Typer corrente `no_args_is_help` esce con codice 2; 01-C02 chiede 0. |
| Completamento della shell di Typer lasciato attivo (`add_completion` predefinito). Precisato in fase di verifica. | `add_completion=False`. | La spec ammette le due opzioni, come in `pynteracta`. |
| CLI come pacchetto `pynteracta_dtm/cli/`. | Modulo unico `cli.py`. | Come in `pynteracta`; i sottocomandi delle spec successive entrano come moduli accanto senza spostare file. |
| Versione in `__init__.py`, letta da `hatchling` (`[tool.hatch.version]`), iniziale `0.1.0`. | Versione in `pyproject.toml`; versione da tag git. | Una sola fonte, come in `pynteracta`; è anche quella che userà la spec dei rilasci. |
| Sola dipendenza di esecuzione `typer` (che porta `rich`). | Dichiarare già `pydantic`, `rich` e il resto dello stack. | La spec fa entrare ogni dipendenza con la spec che la usa; lo scheletro importa solo `typer`. |
| Guardia di rete in `tests/conftest.py`, scritta a mano (scelta del maintainer). | `pytest-socket`. | Nessuna dipendenza in più, comportamento esatto e provabile, esenzione dei test di integrazione semplice. |
| Test di integrazione riconosciuti dalla cartella e marcati in automatico da un hook. | `pytestmark` in ogni file, come in `pynteracta`. | Un test messo nella cartella non può finire nel giro normale perché manca il marker. |
| `strict = true` di pytest 9 nella tabella nativa `[tool.pytest]`. | `--strict-markers` in `addopts` di `[tool.pytest.ini_options]`. | Copre marker, configurazione e `xfail` insieme; provato durante lo studio che un marker non registrato fa fallire la raccolta. |
| `--import-mode=importlib`. | Modalità `prepend` predefinita. | Consigliata da pytest per i progetti nuovi; evita conflitti tra file di test con lo stesso nome in cartelle diverse. |
| Test delle regole di pytest con `pytester` in sottoprocesso e la configurazione vera (`-c pyproject.toml`). | Controllare solo i valori in `pyproject.toml`. | Prova il comportamento richiesto (raccolta che fallisce, deselezione, blocco) e non solo la sua dichiarazione; il sottoprocesso isola guardia e copertura del pytest esterno. |
| Soglia di copertura in `[tool.coverage.report] fail_under`. | `--cov-fail-under=85` in CI e nei comandi. | Il comando della Configurazione SDD resta quello scritto e fallisce da sé sotto l'85 %; provato durante lo studio con `pytest-cov`. |
| Test che leggono workflow, Dependabot, `pre-commit`, README, CONTRIBUTING e CLAUDE.md (scelta del maintainer), con `pyyaml` nel gruppo `dev`. | Solo verifica con comandi e a mano. | Tracciabilità automatica criterio → test anche prima che il repository sia su GitHub. |
| Controllo dei pacchetti in `scripts/check_dist.py`, solo libreria standard più `uv` in sottoprocesso (scelta del maintainer). | Passi shell nel job di build. | Stesso controllo in CI e in locale con un comando breve. |
| `ty` limitato a `src/`. | Controllare anche `tests/` e `scripts/`. | Come in `pynteracta` (le annotazioni sono obbligatorie solo in `src/`). |
| CI con job separati: lint, tipi (matrice), test con copertura (matrice), build con `check_dist.py`, sito. `on: push` senza filtro di branch più `pull_request`. | Un job unico; `push` solo su `main` come in `pynteracta`. | Esiti leggibili per passo; la spec chiede la CI a ogni push, non solo su `main`. |
| `dependabot.yml` copiato da `pynteracta`: tre ecosistemi, stessi orari, gruppi, prefissi ed etichette (scelta del maintainer, riportata nella spec). | Solo `uv` e `github-actions`, hook aggiornati a mano. | Gli hook restano aggiornati senza passi manuali; i prefissi fanno passare i commit di Dependabot dal controllo Conventional Commits e serviranno alla spec dei rilasci. |
| Sdist costruito da un elenco di inclusione (`include = ["/src"]`; `hatchling` aggiunge da sé `pyproject.toml`, `PKG-INFO`, `.gitignore`, README e licenza). Corretto dopo T07. | Contenuto predefinito di `hatchling`; elenco di esclusioni (`specs`, `.claude`, `CLAUDE.md`…). | Il predefinito porta nell'sdist documenti del metodo, `.claude/settings.json` e, in locale, cartelle non tracciate che il `.gitignore` del progetto non nomina; un elenco di esclusioni va aggiornato a ogni file nuovo e si dimentica. I test non entrano nell'sdist: dipendono da file del repository (workflow, `CLAUDE.md`, `mkdocs.yml`) e fuori da lì non girano. |
| Indirizzi del repository e del sito: `github.com/simodalla/pynteracta-dtm` e `simodalla.github.io/pynteracta-dtm`. | Nessun URL finché il repository non esiste. | Accanto a `pynteracta`; servono a `pyproject.toml`, `mkdocs.yml`, README e pagina d'installazione. |

## Rischi

- Il repository GitHub non esiste ancora e potrebbe avere un nome diverso → gli indirizzi stanno
  in `pyproject.toml`, `mkdocs.yml`, README e `docs/installation.md`; se il maintainer sceglie un
  altro nome li si corregge prima del primo push.
- Python 3.15 nella matrice: alcune dipendenze di sviluppo potrebbero non avere ancora wheel per
  3.15 → la matrice resta quella della spec; se un job fallisce per questo si registra il problema
  e si decide con il maintainer, senza togliere la versione in silenzio.
- Typer ha cambiato più volte il comportamento di `no_args_is_help` e il formato degli errori →
  i test di 01-C02 e 01-C03 controllano codice di uscita, canale e un frammento del messaggio, non
  l'output intero; il lock fissa la versione e Dependabot ne propone gli aggiornamenti con la CI.
- Dependabot aggiorna la `rev` dell'hook di `ty` alla nuova minore senza toccare `ty~=` nel gruppo
  `dev` → come in `pynteracta`, CONTRIBUTING dice che il salto di minore di `ty` si fa a mano,
  hook e gruppo `dev` insieme, e una PR di Dependabot che cambia solo uno dei due non si accetta.
- MkDocs 2 non è compatibile con `mkdocs-material` → si tiene `mkdocs` 1.x come lo vincola
  `mkdocs-material`; se Dependabot propone il salto lo si rifiuta e lo si annota.
- La guardia di rete non copre tutto (per esempio `sendto` UDP o librerie in C che aprono socket
  da sé) → copre risoluzione dei nomi e connessioni TCP, che sono la via di HTTP e delle librerie
  Google; i test di integrazione restano l'unico posto dove la rete è ammessa.
- I test con `pytester` in sottoprocesso e la build del sito allungano il giro dei test di qualche
  secondo → accettabile; se diventa un problema si valuta con il maintainer.
- `uv run pre-commit run --all-files` scarica gli hook alla prima esecuzione → è un comando di
  verifica, non un test del giro normale; RNF-009 non è toccato.
- `check_dist.py` scarica le dipendenze del wheel per l'installazione pulita → gira solo in CI e
  in `/sddpa:verifica`, mai in pytest.
