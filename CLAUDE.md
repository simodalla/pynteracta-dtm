# pynteracta-dtm

`pynteracta-dtm` è una libreria Python e un client a riga di comando, non ufficiali, per il datamart
BigQuery che la piattaforma Interacta™ mette a disposizione dei propri clienti. Affianca
[`pynteracta`](https://github.com/simodalla/pynteracta), il client dell'API REST, e ne dipende. La
fonte di verità sui requisiti è [`specs/prd.md`](specs/prd.md).

## Prima di lavorare

Leggere sempre le regole non negoziabili qui sotto. Poi, secondo il lavoro:

- PRD (`specs/prd.md`): l'indice delle sezioni e le parti che toccano i requisiti in gioco
  (`RF-xxx`, `RNF-xxx`); per intero lo leggono da sé `/sddpa:specifica`, `/sddpa:piano`,
  `/sddpa:verifica` e `/sddpa:adr`, insieme agli ADR.
- ADR in `specs/adr/`: quelli il cui titolo riguarda ciò che si tocca.
- Il repository di `pynteracta`, quando si imposta una parte che lì esiste già (profili e
  configurazione, login Google, log, opzioni di output ed export della CLI): se ne riprendono le
  convenzioni, usando solo la sua interfaccia pubblica (RNF-012).
- La spec in corso in `specs/<nn>-<nome>/` (`spec.md`, `plan.md`, `tasks.md`), se ce n'è una.

## Regole non negoziabili

Vincoli che nessuna spec può violare. Ognuna rimanda al requisito del PRD da cui viene.

- **Segreti mai nei log.** Refresh token, access token, codice di autorizzazione, verificatore
  PKCE e client secret non compaiono in log, messaggi di errore o uscite della CLI. (RNF-001)
- **Sessione Google nel portachiavi, o in un file a permessi stretti chiesto in modo esplicito.**
  Sulle postazioni la sessione sta solo nel portachiavi di sistema. Sul server, e solo se il
  profilo lo chiede in modo esplicito, sta in un file `0600` dentro una cartella `0700`, che lo
  strumento si rifiuta di leggere se i permessi sono più larghi. Se il portachiavi manca non c'è
  ripiego silenzioso sul file. (RNF-002)
- **Nulla di un ente nel repository.** Codice, test, esempi, documentazione e documenti del
  metodo (PRD, ADR, spec) non contengono credenziali, client OAuth, id di progetto, id di
  community, nomi di campi o indirizzi reali. I valori di esempio sono finti e riconoscibili.
  I nomi delle viste globali fornite dalla piattaforma e delle loro colonne, uguali per ogni
  cliente, si possono citare; nomi di progetto e dataset, colonne dei campi di un ente e valori
  letti dal datamart no (ADR 0002).
  Unica eccezione: l'indirizzo del marketplace del plugin del metodo in `.claude/settings.json`,
  come in `pynteracta`. (RNF-003)
- **Scritture su BigQuery chiuse.** Le sole scritture possibili sono creare o sostituire una
  vista che corrisponde a un file del repository dei contenuti e scrivere su una tabella
  dichiarata lì, sempre e solo nel dataset personalizzato. Mai nel dataset di lettura, mai SQL di
  scrittura libero, mai eliminazioni automatiche; viste e tabelle non gestite dallo strumento non
  vengono toccate. (RNF-004)
- **Nessuna scrittura ripetuta in automatico.** Una scrittura verso BigQuery dall'esito incerto
  non si ritenta da sola: l'errore risale al chiamante. Solo le letture possono essere ritentate.
  (RNF-005)
- **Tetto ai costi su ogni query.** Nessuna query parte senza un tetto ai byte fatturabili.
  (RNF-006)
- **Dati personali fuori dai log.** Contenuti delle righe, nomi ed email non compaiono nei log,
  che riportano solo identificativi dei job, conteggi, byte ed esiti. (RNF-007)
- **Anteprima limitata.** Ogni anteprima dei dati ha un tetto alle righe e rispetta l'elenco
  delle colonne da non mostrare, perché quando lo strumento è usato da un agente le righe arrivano
  al modello. Variabili d'ambiente e opzioni possono solo stringere questi limiti; si allentano
  solo nel file del profilo. (RNF-008, ADR 0001)
- **Test senza rete.** I test eseguiti normalmente e dai controlli bloccanti non chiamano
  BigQuery, Google o Interacta. I test di integrazione stanno in una cartella separata, sono
  esclusi dal giro normale e prendono progetto e dataset da variabili d'ambiente non versionate.
  (RNF-009)
- **Soglie che non scendono.** La copertura minima, i controlli bloccanti e le regole di lint e
  dei tipi non si allentano senza un ADR. (RNF-010)

## Stack

Python ≥ 3.12, con `typer` (che porta `rich`) per la CLI; `pydantic` v2, `platformdirs` e
`tomlkit` per profili e configurazione (dalla spec 02); `pynteracta` (extra `google`) per il login
Google, `google-auth` e `google-cloud-bigquery` per credenziali e client BigQuery, `structlog` per
i log (dalla spec 03); `pynteracta` ≥ 0.21.0 anche per le etichette dei campi, facoltative, lette
con un suo profilo (dalla spec 04); `sqlglot` per il controllo locale del SQL di sola lettura, ed
extra facoltativi per l'export, `yaml` (`ruamel.yaml`) e `parquet` (`pyarrow`), riuniti in
`export` (dalla spec 05); `tzdata` per i fusi orari delle tabelle storiche, anche dove il sistema
non ha il database dei fusi (dalla spec 08). Gestore delle dipendenze `uv` con
`uv.lock` versionato, build `hatchling`, lint e formato con `ruff`, tipi con `ty` (fissato alla
minore, la stessa dell'hook di `pre-commit`), test con `pytest` e `pytest-cov`, `pre-commit`, sito
con Zensical (bloccato alla minore) e `mkdocstrings`, in inglese e in italiano, con le due build
lanciate da `scripts/docs_site.py` come in `pynteracta`
([ADR 0003](specs/adr/0003-sito-della-documentazione-con-zensical-bilingue.md), spec 11; pubblica
`docs/`: PRD, ADR e spec non vanno lì), CI su GitHub Actions. Rilasci su PyPI e GitHub con
`python-semantic-release` per la versione e `git-cliff` per `CHANGELOG.md`
([ADR 0004](specs/adr/0004-rilasci-su-pypi-e-github-approvati-dal-maintainer.md), dalla spec 14). I
comandi stanno nella Configurazione SDD; `CONTRIBUTING.md` li spiega a chi contribuisce.

Entrano con la spec che le usa, non prima: `pydantic-settings`.

## Metodo

Spec-driven development con il plugin `sddpa` del marketplace interno `ucrls`, abilitato in
`.claude/settings.json`. Ogni modifica di comportamento passa da una spec, con il suo branch, e segue
il ciclo:

`/sddpa:specifica <ambito>` → `/sddpa:piano <nn>` → `/sddpa:task <nn>` → `/sddpa:implementa [<nn>] <task>`
→ `/sddpa:verifica <nn>`, più `/sddpa:adr <titolo>` per le decisioni che cambiano il PRD o questo file.

Le regole del metodo (la spec dice cosa e il piano come, criteri `<nn>-C<mm>` mai riusati, test prima
del codice, approvazione che vale come commit, un commit per task) stanno nel plugin, in
`riferimenti/metodo.md`. Ciò che è proprio del progetto sta nella sezione "Configurazione SDD".

## Configurazione SDD

Plugin: `sddpa` 0.6.1. Regole del metodo in `riferimenti/metodo.md` del plugin.

- Modalità: nuovo
- PRD: `specs/prd.md`; requisiti: RF-xxx, RNF-xxx
- Spec: `specs/<nn>-<nome>/`
- ADR: `specs/adr/`
- Branch principale: `main`
- Branch delle spec: `spec_<nn>_<nome>`
- Deroghe al metodo: messaggi di commit: Conventional Commits, descrizione in italiano; lingua dell'interfaccia della CLI: inglese; lingua della documentazione pubblicata: inglese e italiano (ADR 0003)
- Ambiente dei controlli: nessuno
- Controlli bloccanti: `uv run ruff check .`, `uv run ruff format --check .`, `uv run ty check`, `uv run pytest -m "not integration"`
- Copertura: `uv run pytest -m "not integration" --cov --cov-report=term-missing`; soglie: totale ≥ 85 % (RNF-010), non si abbassa senza ADR
- Marker dei criteri: `@pytest.mark.criterio("<id>")`
- Controlli di verifica aggiuntivi: `uv run python scripts/docs_site.py build`, `uv run pre-commit run --all-files`
- Voci aggiuntive della checklist:
  - la spec tocca le scritture su BigQuery? Restano dentro i limiti di RNF-004 (solo viste da file e tabelle dichiarate, solo nel dataset personalizzato, nessuna eliminazione)?
  - esposizione in CLI con le stesse opzioni di output ed export degli altri comandi (RF-013)?
  - pagine di `docs/` o README da aggiornare? Il sito è pubblico: ogni pagina si aggiorna con la sua traduzione `.it.md`; una pagina spostata vuole il redirect in `mkdocs.yml` e i nuovi indirizzi in `tests/fixtures/docs_site/published_urls.txt`, da cui non si toglie nulla. Lo verifica `scripts/docs_site.py build`, con i test
  - test, esempi o documenti introducono dati di un ente reale (RNF-003)? Nomi di viste e colonne della piattaforma sono ammessi, valori no (ADR 0002)
  - serve una modifica all'interfaccia pubblica di `pynteracta` (RNF-012)? Allora va prima una spec lì

## Lingua

Italiano per comunicazione, documenti del metodo (PRD, ADR, spec), messaggi di commit, commenti e
docstring. Nomi tecnici di classi, funzioni e variabili in inglese. Eccezione, come in
`pynteracta`: l'interfaccia della CLI (help, prompt, messaggi) è in inglese; la documentazione
pubblicata (`README.md` e `docs/`) è in inglese e ha la versione italiana (`pagina.it.md` accanto a
ogni pagina di `docs/`, `README.it.md`), con i termini tecnici in inglese; `CONTRIBUTING.md` è solo
in inglese (ADR 0003), come `SECURITY.md`; `CHANGELOG.md`, generato dai commit, ha i titoli in
inglese e le voci in italiano (ADR 0004).
