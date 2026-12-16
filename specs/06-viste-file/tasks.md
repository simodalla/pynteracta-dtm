# Task 06 – Viste come file: repository dei contenuti, pull, check e diff

Stato: approvati
Spec: [spec.md](spec.md) · Piano: [plan.md](plan.md)

Nota sui controlli: alla fine di ogni task i controlli bloccanti della Configurazione SDD sono
verdi, compresa la soglia di copertura (85 %). I test si scrivono prima del codice e si vedono
fallire. Ogni test porta `@pytest.mark.criterio("<id>")` del criterio che dimostra. Valori finti:
`example-project`, `example_read`, `example_custom`, viste `example_*` (RNF-003). Le docstring dei
moduli pubblici finiscono nel sito: non citano id di requisiti o criteri.

## Elenco

### [x] T01 – Caratterizzazione del motivo di BigQuery

- Criteri: caratterizzazione prevista dal piano, prima di 06-C07
- Dipende da: nessuno
- Test: `tests/unit/test_bigquery_errors.py`: con `report_reason=True`, un `BadRequest` senza elenco
  di errori, o con un errore senza `message`, dà oggi un messaggio con il testo dell'eccezione.
- Passi:
  1. Scrivere i test sul codice di oggi e vederli verdi, senza toccare il codice.

### [x] T02 – Parti comuni: scrittura atomica e motivo di BigQuery

- Criteri: preparazione di 06-C04 e 06-C07
- Dipende da: T01
- Test:
  - `tests/unit/test_export_formats.py` e i test di T01 restano verdi senza modifiche;
  - `tests/unit/test_bigquery_errors.py`: `refusal_reason` dà il primo motivo di BigQuery e, se
    manca, il testo dell'eccezione, per `BadRequest` e `NotFound`.
- Passi:
  1. Scrivere il test di `refusal_reason` e vederlo fallire.
  2. Spostare da `export.py` a `_files.py` la scrittura atomica e le sue funzioni di appoggio, con
     il nome `atomic`; `export.py` la importa.
  3. Estrarre `refusal_reason` da `_translate`, che la usa.

### [x] T03 – Riferimenti e punto e virgola finale nel SQL

- Criteri: 06-C09 (riferimenti), 06-C07 (`;` finale), 06-C14 (logger di `sqlglot`)
- Dipende da: nessuno
- Test: `tests/unit/test_sql_references.py`:
  - `table_references` su nomi con e senza progetto, backtick per parte e per intero, unioni,
    sottoquery, `WITH` con lo stesso nome di una vista, sintassi a pipe, carattere jolly,
    `INFORMATION_SCHEMA`, nomi con trattino, spazio e lettera accentata;
  - un riferimento senza dataset non compare; un testo non analizzabile dà `QueryRejectedError`;
  - `strip_final_semicolon` toglie il `;` finale e lascia quelli in un letterale o in un commento;
  - né i log né lo standard error contengono il testo SQL.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. Aggiungere a `_sql.py` `TableRef`, `table_references` e `strip_final_semicolon`, con il logger
     silenziato.

### [x] T04 – Formato dei file di vista

- Criteri: 06-C06 (motivi del formato), 06-C03 (scrittura), 06-C04 (testi uguali), 06-C16 (lettura
  di un file, eccezioni)
- Dipende da: T03
- Test: `tests/unit/test_content_files.py`:
  - `read_view_file` con e senza intestazione, con BOM, con righe vuote prima dell'intestazione, con
    un commento normale in testa (fa parte del SQL), con `;` finale;
  - `ViewFileError` per TOML non valido, chiave diversa da `description`, `description` non testo,
    intestazione non chiusa, file non UTF-8, nome con `.` o `(`; il motivo non cita il contenuto;
  - nomi con trattino, spazio e lettera accentata validi, anche con l'accento scomposto;
  - `render_view_file` e rilettura danno la stessa descrizione con `*/`, virgolette, barre
    rovesciate, più righe, `\r\n` e caratteri di controllo; descrizione vuota → nessuna
    intestazione; SQL che comincia con l'intestazione → non ripetuta;
  - `same_text` su a capo, spazi a fine riga, righe vuote in testa e in coda; maiuscole, rientri e
    commenti contano.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. Aggiungere `ViewFileError` e `UnknownViewError` a `exceptions.py`.
  3. Creare `content.py` con `ViewFile`, `read_view_file`, `render_view_file`, `same_text` e la
     funzione che toglie l'intestazione da un SQL pubblicato.

### [x] T05 – `content init`

- Criteri: 06-C01, 06-C15 (JSON di `content init`), 06-C16 (preparazione)
- Dipende da: T04
- Test: `tests/unit/test_content_init.py`:
  - cartella assente → creata con `views/`, `AGENTS.md`, `CLAUDE.md`; contenuti come nel criterio;
  - secondo giro con `AGENTS.md` modificato → byte identici, saltato, 0; cartella con altri file →
    solo ciò che manca; collegamento simbolico al posto di `AGENTS.md` → non toccato;
  - senza `content_dir` → 3; con la sola `--content-dir` → 0; `content_dir` che è un file → 3;
    cartella non scrivibile → 1;
  - JSON con i due elenchi; nessun client BigQuery costruito; stessi esiti da Python.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. Scrivere `resources/content_agents.md` e `resources/content_claude.md`.
  3. Aggiungere `InitResult`, `init_content` e `to_json` a `content.py`; log `content.initialized`.
  4. Creare `cli/content.py` con il gruppo `content` e registrarlo; `view_errors` in `_common.py`.

### [x] T06 – Client BigQuery finto per le viste

- Criteri: 06-C13 e 06-C17 (preparazione)
- Dipende da: nessuno
- Test: `tests/unit/test_views_isolation.py`:
  - una vista finta restituisce SQL, descrizione e SQL legacy da `get_table`;
  - le prove a secco si programmano per testo, con errore, tipo di istruzione e stima propri;
  - nella modalità `dry_runs_only` una `query` non a secco, `list_rows` e le scritture sono vietate;
  - i test esistenti di catalogo e lettura restano verdi senza modifiche.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. Estendere `FakeObject` e `FakeBigQueryClient` in `tests/unit/bigquery_fakes.py`.
  3. Aggiungere a `tests/unit/conftest.py` le fixture `views_bigquery` e `content_repo`.

### [x] T07 – `pull` nella libreria

- Criteri: 06-C03, 06-C04, 06-C05 (libreria)
- Dipende da: T02, T04, T06
- Test: `tests/unit/test_views_pull.py`, a livello di libreria:
  - i file scritti, i cinque esiti e i casi delle righe 06-C03, 06-C04 e 06-C05 della strategia di
    test del piano, salvo il `diff` successivo, che sta in T11;
  - un errore di BigQuery su una vista → nessun file scritto;
  - i file scritti con nomi particolari si rileggono con `read_view_file`.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. Creare `views.py` con i controlli comuni su profilo e cartelle, la lettura dello stato
     pubblicato, `PullResult`, `pull_views` e `to_json`; log `views.pulled`.

### [x] T08 – `check` dei file nella libreria

- Criteri: 06-C06, 06-C07 (libreria)
- Dipende da: T07
- Test: `tests/unit/test_views_check.py`, a livello di libreria: i casi delle righe 06-C06 e 06-C07
  della strategia di test; `Forbidden` nella prova a secco → `BigQueryError` che nomina la vista;
  nome senza file → `UnknownViewError` prima di costruire il client.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. Aggiungere `ViewCheck`, la prova a secco e `check_views` per i file, ancora senza dipendenze;
     log `views.dry_run` e `views.checked`.

### [x] T09 – Dipendenze e cicli in `check`

- Criteri: 06-C09
- Dipende da: T03, T08
- Test: `tests/unit/test_views_dependencies.py`: i casi della riga 06-C09 della strategia di test,
  salvo il SQL pubblicato non analizzabile (T10); inoltre vista pubblicata senza file → dipendenza
  senza avviso, tabella del dataset personalizzato → non è una dipendenza, ciclo di tre file.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. Ricavare le dipendenze di tutti i file e i cicli.
  3. Estendere le prove alle viste da cui le nominate dipendono, senza elencarle.
  4. Calcolare `affected_by` e gli avvisi sui file diversi dal pubblicato o non pubblicati.

### [x] T10 – `check` delle viste pubblicate nella libreria

- Criteri: 06-C08, 06-C09 (viste pubblicate)
- Dipende da: T09
- Test: `tests/unit/test_views_check.py` e `test_views_dependencies.py`: i casi della riga 06-C08;
  viste toccate anche tra le pubblicate; SQL pubblicato non analizzabile → vista provata lo stesso,
  con avviso; viste materializzate e in SQL legacy non elencate.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. Aggiungere `published=True` a `check_views`, riusando prove e dipendenze di T08 e T09.

### [x] T11 – `diff` nella libreria

- Criteri: 06-C10, 06-C11 (nome sconosciuto), 06-C04 (`diff` dopo `pull`)
- Dipende da: T07
- Test: `tests/unit/test_views_diff.py`, a livello di libreria: i casi della riga 06-C10 della
  strategia di test; `pull` seguito da `diff` → tutto uguale, anche con l'intestazione nel SQL
  pubblicato e con un SQL che `sqlglot` non sa leggere; nome che non è né file né vista →
  `UnknownViewError`.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. Aggiungere `ViewDiff` e `diff_views`, con l'uguaglianza controllata prima della validità; log
     `views.diffed`.

### [x] T12 – Comando `views pull`

- Criteri: 06-C03, 06-C04, 06-C05 (CLI), 06-C15 (`pull`)
- Dipende da: T05, T07
- Test: `tests/unit/test_views_pull.py`, dalla CLI: tabella e JSON con le chiavi del piano; codici 0,
  1 e 2; avvisi su standard error per viste diverse e saltate, con `--force` e `views diff`
  suggeriti; un nome con parentesi quadre come argomento → messaggio intero.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. Creare `cli/views.py` con il gruppo `views` e `pull`; registrarlo. Motivi e nomi passano da
     `rich.markup.escape`, salvo che nel frattempo `print_table` lo faccia da sé.

### [x] T13 – Comandi `views check` e `views diff`

- Criteri: 06-C06, 06-C07, 06-C08, 06-C09, 06-C10, 06-C11 (CLI), 06-C15, 06-C16
- Dipende da: T10, T11, T12
- Test:
  - `tests/unit/test_views_check.py`: 0 e 7, per i file e con `--published`; `check A` con C non
    valida → 0; stima oltre il tetto segnalata; motivo con parentesi quadre intero in tabella;
  - `tests/unit/test_views_diff.py`: 0 con differenze, 8 con `--exit-code`, 0 se tutto uguale;
    differenza unificata in tabella e nel campo del JSON;
  - `tests/unit/test_views_library.py`: JSON della CLI uguale a `to_json` dei risultati da Python.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. Aggiungere `EXIT_INVALID_VIEWS = 7` ed `EXIT_DIFFERENCES = 8` a `_common.py`.
  3. Aggiungere `check` e `diff` a `cli/views.py`.

### [x] T14 – Guida per l'agente e comando `guide`

- Criteri: 06-C02, 06-C16 (guida)
- Dipende da: T13 (la guida cita solo comandi che esistono)
- Test: `tests/unit/test_guide.py`: i casi della riga 06-C02 della strategia di test.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. Scrivere `resources/guide.md` con i contenuti chiesti dalla spec.
  3. Aggiungere `guide_text` a `content.py` e il comando `guide` a `cli/content.py`.

### [x] T15 – Errori comuni, scritture vietate, segreti e isolamento

- Criteri: 06-C12, 06-C13, 06-C14, 06-C16, 06-C17
- Dipende da: T13, T14
- Test:
  - `tests/unit/test_views_errors.py`: i casi delle righe 06-C12 e 06-C13 della strategia di test;
  - `tests/unit/test_views_secrets.py`: i casi della riga 06-C14;
  - `tests/unit/test_views_library.py`: niente su standard output dalla libreria, `__all__` dei due
    moduli, eccezioni derivate da `DtmError`;
  - `tests/unit/test_views_isolation.py`: guardia di rete attiva; guida e tracce senza valori
    diversi da quelli finti.
- Passi:
  1. Scrivere i test; correggere il codice dove falliscono.

### [x] T16 – Test di integrazione delle viste

- Criteri: verifica manuale della spec (facoltativa)
- Dipende da: T13
- Test: `tests/integration/test_views_live.py`, escluso dal giro normale; senza
  `DTM_IT_CUSTOM_DATASET` salta. Fa `pull` in una cartella temporanea, `check`,
  `check --published` e `diff`, che deve dare tutto uguale. Una prova a secco con un tetto di 1 byte
  controlla se BigQuery dà comunque la stima.
- Passi:
  1. Scrivere il test e controllare che il giro normale non lo raccolga e che senza variabili salti.
  2. Aggiungere la variabile a `tests/integration/conftest.py` e a `CONTRIBUTING.md`.

### [x] T17 – Documentazione pubblicata

- Criteri: 06-C18, 06-C17 (valori finti)
- Dipende da: T14
- Test: `tests/unit/test_docs_site.py`: i casi della riga 06-C18 della strategia di test;
  `uv run mkdocs build --strict`.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. Scrivere `docs/views.md` e `docs/api/views.md`; aggiungerle a `mkdocs.yml`.
  3. Aggiornare `docs/configuration.md`, `docs/index.md` e `README.md`.

### [x] T18 – Prova sul datamart reale (manuale, facoltativa)

- Criteri: verifica manuale della spec (facoltativa)
- Dipende da: T16
- Chi: maintainer
- Cosa fare: con la sessione aperta, lanciare i test di integrazione delle viste con le variabili
  `DTM_IT_*`, compresa `DTM_IT_CUSTOM_DATASET`. È tutto in sola lettura. Annotare se la prova a secco
  con il tetto di 1 byte dà la stima o viene rifiutata: nel secondo caso il criterio 06-C07 va
  precisato prima di T19. Nell'esito non riportare nomi o valori reali.
- Esito: fatta dal maintainer il 2026-12-16, 2 test passati su 2. Le viste importate in una cartella
  temporanea risultano tutte uguali alle pubblicate, e `check` dà un esito per ogni vista importata,
  sia dai file sia con `--published`. Con il tetto di 1 byte la prova a secco non viene rifiutata e
  dà comunque la stima: il criterio 06-C07 non va precisato.

### [x] T19 – Chiusura: PRD e documenti

- Criteri: requisiti nuovi della spec
- Dipende da: T15, T17; se T18 è stato fatto, dal suo esito
- Test: nessuno; si verifica rileggendo il PRD contro la sezione "Requisiti nuovi" della spec e con
  i controlli bloccanti, `uv run mkdocs build --strict` e `uv run pre-commit run --all-files`.
- Passi:
  1. In `specs/prd.md` confermare e precisare RF-015…RF-018 e RF-024, precisare RF-020 per la parte
     usata da `check`, aggiungere RF-023d; aggiornare l'introduzione del §3 e la storia.
  2. Controllare che `CLAUDE.md` non vada aggiornato: nessuna dipendenza nuova nello Stack.

### [x] T20 – Correzioni della revisione del codice

- Criteri: 06-C01, 06-C03, 06-C04, 06-C07, 06-C08, 06-C09, 06-C10, 06-C12
- Dipende da: T19
- Test: `test_views_dependencies.py`, `test_views_names.py`, `test_views_pull.py`,
  `test_views_errors.py`, `test_content_init.py`, `test_sql_references.py`, `test_sql_check.py`
- Fatto prima dell'aggiornamento di spec e task, nei commit `3719b89` (unione di `main`, senza più
  l'`escape` di Rich) e `542daf2`: dipendenze attraverso viste pubblicate senza file, nomi con accenti
  scomposti, commento dopo il `;` finale, `content init` con un file di nome `views`, messaggi per
  percorsi che non sono file e cartelle illeggibili.

## Copertura dei criteri

| Criterio | Task |
|---|---|
| 06-C01 | T05 |
| 06-C02 | T14 |
| 06-C03 | T04, T07, T12 |
| 06-C04 | T04, T07, T11, T12 |
| 06-C05 | T07, T12 |
| 06-C06 | T04, T08, T13 |
| 06-C07 | T03, T08, T13 |
| 06-C08 | T10, T13 |
| 06-C09 | T03, T09, T10, T13 |
| 06-C10 | T11, T13 |
| 06-C11 | T11, T13 |
| 06-C12 | T15 |
| 06-C13 | T06, T15 |
| 06-C14 | T03, T15 |
| 06-C15 | T05, T12, T13 |
| 06-C16 | T04, T05, T13, T14, T15 |
| 06-C17 | T06, T15, T17 |
| 06-C18 | T17 |
