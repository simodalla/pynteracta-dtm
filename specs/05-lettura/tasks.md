# Task 05 – Lettura del datamart

Stato: approvati
Spec: [spec.md](spec.md) · Piano: [plan.md](plan.md)

Nota sui controlli: alla fine di ogni task i controlli bloccanti della Configurazione SDD sono
verdi, compresa la soglia di copertura (85 %). I test si scrivono prima del codice e si vedono
fallire. Ogni test porta `@pytest.mark.criterio("<id>")` del criterio che dimostra. Valori finti
del piano: `example-project`, `example_read`, `example_custom`, `EXAMPLE_TABLE`, `EXAMPLE_VIEW`,
colonne `example_*` ed `EXAMPLE_EMAIL`, valori `Example Person`, `person@example.com` (RNF-003).

## Elenco

### [x] T01 – Dipendenze: `sqlglot` ed extra dell'export

- Criteri: preparazione di 05-C02, 05-C11, 05-C12
- Dipende da: nessuno
- Test: `tests/unit/test_packaging.py`: i metadati del pacchetto dichiarano `sqlglot>=30.40,<31`
  tra le dipendenze e gli extra `yaml` (`ruamel.yaml`), `parquet` (`pyarrow`) ed `export` (tutti
  e due).
- Passi:
  1. Scrivere il test e vederlo fallire.
  2. `uv add "sqlglot>=30.40,<31"`; aggiungere a `pyproject.toml` gli extra `yaml`, `parquet`,
     `export` e, nel gruppo `dev`, `ruamel.yaml` e `pyarrow`; `uv lock`.
  3. Controllare che `uv run python -c "import sqlglot, pyarrow, ruamel.yaml"` riesca e che i
     controlli bloccanti restino verdi.

### [x] T02 – Caratterizzazione di `config show` e `config get`

- Criteri: caratterizzazione prevista dal piano, prima di 05-C14
- Dipende da: nessuno
- Test: `tests/unit/test_cli_config.py`: su un profilo con tutti i campi valorizzati, `config show`
  in tabella e in JSON e `config get` di ogni campo danno oggi esattamente i valori e le
  provenienze attesi, campo per campo.
- Passi:
  1. Scrivere i test sul codice di oggi e vederli verdi, senza toccare il codice.

### [x] T03 – Campi del profilo `max_rows` e `hidden_columns`

- Criteri: 05-C14
- Dipende da: T02
- Test: `tests/unit/test_config_reading_fields.py`:
  - predefiniti 100 e `[]` con provenienza `default`;
  - file, `PYNTERACTA_DTM_MAX_ROWS` / `PYNTERACTA_DTM_HIDDEN_COLUMNS` e opzioni globali
    `--max-rows` / `--hidden-columns` con la precedenza di RF-001 e la provenienza in
    `config show`;
  - `config set max_rows abc` e `0` → 3, file identico byte per byte;
  - `config set hidden_columns "a, b"` scrive `["a", "b"]` nel TOML; doppioni senza distinzione
    di maiuscole tolti; in tabella `config show` e `config get` mostrano `a, b`, in JSON un
    elenco.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. Aggiungere i due campi a `Profile`, con i validatori del piano e la docstring.
  3. Aggiungere le opzioni globali in `cli/__init__.py` e la resa in tabella di `hidden_columns`
     in `cli/config.py`; i test di T02 restano verdi per i campi di prima.

### [x] T04 – Eccezioni della lettura e superamento del tetto in `_bigquery`

- Criteri: 05-C15 (famiglia delle eccezioni), 05-C03 (riconoscimento di `bytesBilledLimitExceeded`)
- Dipende da: nessuno
- Test:
  - `tests/unit/test_reading_library.py`: `QueryRejectedError`, `PreviewError`,
    `ExportFormatError` sono sottoclassi di `DtmError` e `ValueError`; `CostLimitError` di
    `DtmError`, con `estimated_bytes` e `limit`;
  - `tests/unit/test_bigquery_errors.py`: `BadRequest` con motivo `bytesBilledLimitExceeded` →
    `CostLimitError`; con `report_reason=True` un `BadRequest` di sintassi dà un messaggio con il
    primo motivo di BigQuery; senza il parametro i messaggi di oggi non cambiano (i test
    esistenti restano verdi).
- Passi:
  1. Scrivere i test e vederli fallire.
  2. Aggiungere le quattro eccezioni a `exceptions.py`, con docstring e `__all__`.
  3. Estendere `bigquery_errors` con il riconoscimento del tetto e `report_reason`.

### [x] T05 – Controllo locale del SQL

- Criteri: 05-C02 (controllo locale), 05-C16 (logger di `sqlglot`)
- Dipende da: T01, T04
- Test: `tests/unit/test_sql_check.py`:
  - ammessi `SELECT`, `SELECT 1;`, `WITH … SELECT`, `UNION ALL`, `(SELECT 1)`, sintassi a pipe,
    `SELECT AS STRUCT`, `SELECT * EXCEPT(…)`, SQL con commenti;
  - rifiutati con il motivo `INSERT`, `UPDATE`, `DELETE`, `MERGE`, `CREATE TABLE`,
    `CREATE TEMP FUNCTION …; SELECT`, `DROP`, `TRUNCATE`, `ALTER`, `GRANT`, `CALL`,
    `EXECUTE IMMEDIATE`, `BEGIN … END`, `DECLARE`, `EXPORT DATA`, `SELECT 1; SELECT 2`,
    `SELEC 1`, testo vuoto o di soli commenti;
  - con `CALL 'SQL-SECRET-1'` né `caplog` né lo stderr catturato contengono il testo;
  - `quote_identifier` protegge backtick e barre rovesciate.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. Creare `src/pynteracta_dtm/_sql.py` con `check_read_only` (tipi ammessi, filtro sul logger
     `sqlglot` aggiunto e tolto attorno all'analisi) e `quote_identifier`.

### [x] T06 – Client BigQuery finto con le letture

- Criteri: 05-C18 (preparazione), 04-C11 (resta valido)
- Dipende da: nessuno
- Test:
  - `tests/unit/test_catalog_library.py` e `test_catalog_isolation.py` restano verdi senza
    modifiche: con `reads=False` `query` e `list_rows` sono ancora vietati;
  - un test nuovo in `tests/unit/test_reading_isolation.py`: con `reads=True` la prova a secco e
    il job registrano testo e configurazione, `list_rows` registra `selected_fields` e
    `max_results`, le righe sono `Row` veri, i metodi di scrittura restano vietati.
- Passi:
  1. Scrivere il test e vederlo fallire.
  2. Estendere `tests/unit/bigquery_fakes.py` con `reads`, `FakeQuery`, `FakeJob`,
     `FakeRowIterator` (pagine, `total_rows`, `schema`), errori programmabili per prova a secco e
     job.
  3. Aggiungere a `tests/unit/conftest.py` le fixture `reading_bigquery` e `no_extra`.

### [x] T07 – Prova a secco e query nella libreria

- Criteri: 05-C01, 05-C02 (prova a secco), 05-C03, 05-C04 (libreria), 05-C15 (query)
- Dipende da: T03, T04, T05, T06
- Test: `tests/unit/test_reading_query.py`, a livello di libreria:
  - `dry_run` dà tipo, stima, tetto e superamento; con un `DELETE` `QueryRejectedError` senza
    chiamate; con una `SELECT` che la prova a secco finta classifica `SCRIPT`
    `QueryRejectedError` dopo la sola prova a secco;
  - `run_query`: prova a secco poi job, con `maximum_bytes_billed`, `default_dataset`
    `example-project.example_read`, nessuna destinazione né disposizione, `use_query_cache=False`
    solo nella prova a secco; stima oltre il tetto → `CostLimitError` senza job; stima pari al
    tetto → job; job fermato per il tetto → `CostLimitError`;
  - `max_rows=5` su 250 righe → 5 righe, `total_rows` 250, `truncated` vero; senza limite tutte;
  - senza `project` o `read_dataset` → `ConfigurationError` prima di costruire il client.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. Creare `src/pynteracta_dtm/reading.py` con `DryRun`, `ReadResult`, `to_json`, `dry_run`,
     `run_query` come nel piano; log `reading.dry_run` e `reading.query_done`.

### [x] T08 – Anteprima nella libreria

- Criteri: 05-C07, 05-C08 (libreria)
- Dipende da: T07
- Test: `tests/unit/test_reading_preview.py`, a livello di libreria:
  - `TABLE` con `hidden_columns = ["example_email", "missing"]`: `list_rows` con
    `selected_fields` senza `EXAMPLE_EMAIL` e `max_results` 10, nessuna `query`, `total_rows`
    dalla tabella; `max_rows` 3 → 3; `max_rows=5` → 5; `max_rows=500` → 100;
    `dataset="custom"` → `example_custom`;
  - `VIEW`: prova a secco e job con il testo esatto
    ``SELECT * EXCEPT(`EXAMPLE_EMAIL`) FROM `example-project`.`example_read`.`EXAMPLE_VIEW` LIMIT 10``,
    `total_rows` `None`; stima oltre il tetto → `CostLimitError`; nessuna colonna nascosta →
    senza `EXCEPT`;
  - tutte le colonne nascoste → `PreviewError` senza letture di righe; oggetto assente o nome con
    `.` → `BigQueryError` con dataset e oggetto.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. Aggiungere `preview` e `PREVIEW_ROWS` a `reading.py`; log `reading.previewed`.

### [x] T09 – Export in CSV, JSON e YAML

- Criteri: 05-C09 (formato), 05-C10, 05-C13 (libreria), 05-C12 (YAML)
- Dipende da: T04, T07
- Test: `tests/unit/test_export_formats.py`, a livello di libreria:
  - `export_format` sulle cinque estensioni, con override, con `.txt` e con `xml` →
    `ExportFormatError`;
  - `export_result` su un risultato con `STRUCT`, `ARRAY<STRUCT>`, `NULL`, `TIMESTAMP` UTC,
    `DATETIME`, `DATE`, `NUMERIC` a 9 decimali, `BYTES`, `BOOL`: CSV, JSON e YAML riletti uguali
    ai valori attesi della spec; risultato vuoto → sola intestazione, `[]`, `[]`;
  - cartelle create, file sostituito, scrittore che fallisce a metà → file precedente identico e
    nessun temporaneo; con `no_extra("ruamel.yaml")` → `ConfigurationError` con
    `pynteracta-dtm[yaml]`.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. Creare `src/pynteracta_dtm/export.py` con `ExportFormat`, `EXPORT_FORMATS`,
     `export_format`, `require_format_library`, `json_value`, `export_result`, la scrittura
     atomica e gli scrittori CSV, JSON e YAML a pagine; log `export.written`.

### [x] T10 – Export in Parquet

- Criteri: 05-C11, 05-C12 (Parquet)
- Dipende da: T09
- Test: in `tests/unit/test_export_formats.py`: il Parquet dello stesso risultato, riletto, ha
  `struct`, `list_<struct>`, `timestamp[us, tz=UTC]`, `timestamp[us]`, `date32`,
  `decimal128(38, 9)`, `binary`, `bool` e valori uguali; `JSON`, `GEOGRAPHY` come testo;
  risultato vuoto → zero righe con lo stesso schema; con `no_extra("pyarrow")` →
  `ConfigurationError` con `pynteracta-dtm[parquet]`.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. Aggiungere a `export.py` lo schema Arrow dallo schema di BigQuery e lo scrittore Parquet con
     `ParquetWriter` a pagine.

### [x] T11 – Export di una query in streaming

- Criteri: 05-C09 (tutte le righe), 05-C15 (`export_query`)
- Dipende da: T07, T10
- Test: in `tests/unit/test_export_formats.py`: `export_query` con 250 righe su tre pagine finte
  scrive 250 righe in tutti e quattro i formati; il formato si controlla prima di costruire il
  client; il client finto registra la lettura a pagine; un errore alla seconda pagina lascia il
  file precedente identico.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. Aggiungere `iter_query` a `reading.py` (stessi controlli e stesso job di `run_query`) ed
     `export_query` a `export.py`.

### [x] T12 – Comando `query`

- Criteri: 05-C01, 05-C02, 05-C03, 05-C04, 05-C05, 05-C06 (CLI)
- Dipende da: T07
- Test: `tests/unit/test_reading_query.py`, a livello di CLI:
  - righe in tabella e `--output json` come elenco valido, uscita 0;
  - non-letture → 2 con il motivo in stderr e nessuna chiamata; prova a secco `SCRIPT` → 2;
  - oltre il tetto → 6 con stima e tetto in stderr; `--max-bytes-billed` cambia il tetto;
  - `--dry-run` in tabella e JSON, 0 anche oltre il tetto;
  - `--file`, `--file -`, argomento più `--file`, nessuno dei due, file inesistente;
  - 250 righe e `max_rows` 100 → 100 righe e avviso; `--max-rows 5`, `500`, `0`; nessun avviso
    con esattamente 100 righe.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. Aggiungere a `cli/_common.py` `EXIT_COST`, `CostLimitError` in `auth_errors`,
     `read_errors` e `print_rows`.
  3. Creare `src/pynteracta_dtm/cli/reading.py` con `query` (senza `--export`) e registrarlo in
     `cli/__init__.py`.

### [x] T13 – Comando `preview`

- Criteri: 05-C07, 05-C08 (CLI)
- Dipende da: T08, T12
- Test: `tests/unit/test_reading_preview.py`, a livello di CLI: `EXAMPLE_EMAIL` assente da
  tabella e JSON; `--max-rows` entro `max_rows`; `--dataset custom`; tabella vuota → `[]`; vista
  oltre il tetto → 6; tutte le colonne nascoste → 2; oggetto assente → 5 con dataset e oggetto.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. Aggiungere `preview` a `cli/reading.py` e registrarlo.

### [x] T14 – `--export` e `--export-format` su `query` e `preview`

- Criteri: 05-C09, 05-C10 (`--output json`), 05-C12, 05-C13 (CLI)
- Dipende da: T11, T13
- Test: `tests/unit/test_export_formats.py`, a livello di CLI:
  - cinque estensioni e override: file nel formato giusto, stdout vuoto,
    `Wrote N rows to … (fmt)` su stderr;
  - `.txt` e `--export-format xml` → 2 senza chiamate;
  - `query --export` scrive 250 righe oltre `max_rows`; `preview --export` scrive l'anteprima
    senza `EXAMPLE_EMAIL`;
  - extra mancante → 3 senza chiamate e senza client; cartella non scrivibile → 1 con il
    percorso;
  - `--output json` a video con gli stessi valori di 05-C10.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. Aggiungere le due opzioni ai comandi, il controllo del formato e della libreria prima della
     rete, `OSError` → 1 in `read_errors`, il riepilogo su stderr.

### [x] T15 – Segreti, errori comuni e rete chiusa

- Criteri: 05-C15, 05-C16, 05-C17, 05-C18
- Dipende da: T14
- Test:
  - `tests/unit/test_reading_secrets.py`: SQL con `'SQL-SECRET-…'`, righe con `ROW-SECRET-…` e
    `person@example.com`, token `AT-SECRET-…`, su query riuscite, rifiutate (anche `CALL`), oltre
    il tetto, fallite ed export: assenti da `caplog` e `capture_logs`; presenti id del job, byte,
    conteggi;
  - `tests/unit/test_reading_errors.py`: parametrizzato su `query` e `preview`: senza `project` o
    `read_dataset` → 3 senza client; client vero con `invalid_grant` simulato da `respx` → 4 con
    `pynteracta-dtm auth login`; `requests.ConnectionError` → 5; `BadRequest` di sintassi nella
    prova a secco → 5 con il motivo;
  - `tests/unit/test_reading_isolation.py`: client vero con sessione valida fermato dalla guardia
    di rete (5); controllo di repository sui nomi finti dei file nuovi;
  - `tests/unit/test_reading_library.py`: `__all__` di `reading` ed `export`, nessuna scrittura
    su stdout e nessuna lettura di stdin, dataclass congelate.
- Passi:
  1. Scrivere i test; quelli che falliscono indicano un difetto da correggere nel codice dei task
     precedenti.

### [x] T16 – Test di integrazione della lettura

- Criteri: verifica manuale della spec (facoltativa)
- Dipende da: T14
- Test: `tests/integration/test_reading_live.py`, escluso dal giro normale: prova a secco e query
  piccola sul dataset di lettura del profilo `DTM_IT_PROFILE`; anteprima di `DTM_IT_PREVIEW_TABLE`
  e `DTM_IT_PREVIEW_VIEW` se impostate; export nei quattro formati in `tmp_path` e rilettura. Si
  verifica che il giro normale lo salti (`pytest -m "not integration"`).
- Passi:
  1. Scrivere il test e le variabili in `CONTRIBUTING.md`.

### [x] T17 – Documentazione

- Criteri: 05-C19
- Dipende da: T14
- Test: `tests/unit/test_docs_site.py`: pagine `reading/`, `api/reading/`, `api/export/`; nomi
  pubblici nelle pagine API; `configuration` con `max_rows` e `hidden_columns`; README, home e
  installazione con `query`, `preview` e gli extra; `mkdocs build --strict`.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. Scrivere `docs/reading.md` (comandi, controlli, tetti, colonne nascoste, formati con la
     tabella dei valori, distinzione tra `--max-rows` globale e del comando, codici di uscita),
     `docs/api/reading.md`, `docs/api/export.md`.
  3. Aggiornare `docs/configuration.md`, `docs/installation.md`, `docs/index.md`, `README.md`,
     `mkdocs.yml`.

### [x] T18 – Prova sul datamart reale (manuale, facoltativa)

- Criteri: verifica manuale della spec (facoltativa)
- Chi: maintainer
- Cosa fare: con un profilo del proprio ente, eseguire `query --dry-run` e `query` su una
  `SELECT` piccola, una non-lettura (atteso 2), una query oltre un tetto abbassato con
  `--max-bytes-billed` (atteso 6), `preview` di una tabella e di una vista con `hidden_columns`
  impostato, ed export nei quattro formati; oppure `uv run pytest -m integration
  tests/integration/test_reading_live.py` con le variabili `DTM_IT_*`. Riportare solo conteggi,
  codici ed esiti, nessun dato.
- Esito (2026-12-14, eseguita da Claude su richiesta del maintainer, con il profilo e la sessione
  Google del maintainer; solo conteggi, codici ed esiti):
  - `query --dry-run` su una `SELECT` di costanti: 0, tipo `SELECT`, stima 0 byte, sotto il tetto;
  - `query` di 250 righe: 0, 100 righe a video e avviso di troncamento; `--max-rows 5`: 5 righe;
    `--max-rows 500` globale con `max_rows` predefinito: 100 righe (ADR 0001);
  - `DELETE` e due istruzioni: 2;
  - prova a secco su una vista del dataset di lettura: 0, stima di circa 0,5 MB; la stessa query
    con `--max-bytes-billed 1`: 6;
  - `preview` di una vista: 0, 3 righe; con una colonna nascosta (scritta in maiuscolo): la
    colonna non compare; con `--hidden-columns ""`: 0;
  - `preview` delle due tabelle del dataset di lettura: 0, nessuna riga (tabelle vuote);
    `preview --dataset custom` di una tabella con righe: 0, 2 righe e 5 colonne, 4 con una
    colonna nascosta, che non compare;
  - export della query di 250 righe in CSV, JSON, YAML e Parquet: 0, stdout vuoto, 250 righe
    rilette in ogni formato; `preview --export` in Parquet di una tabella: 0.
  - Non provati sul reale: l'avviso di troncamento di `preview` (nessuna tabella con più righe di
    quelle chieste) e il job fermato da BigQuery per il tetto (la stima lo intercetta prima).

### [x] T19 – Chiusura: PRD e documenti

- Criteri: requisiti nuovi della spec
- Dipende da: T17 (e T18, se svolto)
- Test: nessuno; si verifica con i controlli bloccanti e con i controlli di verifica aggiuntivi
  (`mkdocs build --strict`, `pre-commit run --all-files`) verdi.
- Passi:
  1. In `specs/prd.md`: aggiungere RF-023c (codice 6); precisare RF-001 con `max_rows` e
     `hidden_columns`; confermare e precisare RF-010, RF-011, RF-013, RNF-006 e RNF-008;
     aggiornare le righe "Da confermare" e la storia del documento.
  2. In `CLAUDE.md`, sezione Stack: `sqlglot` e gli extra `yaml` (`ruamel.yaml`) e `parquet`
     (`pyarrow`).

### [x] T20 – Correzioni della revisione del codice

- Criteri: 05-C04, 05-C07, 05-C10, 05-C11, 05-C13
- Dipende da: T19
- Fatto prima dell'aggiornamento di spec, piano e task, su richiesta del maintainer dopo la
  revisione del codice: commit `f732fc6`. Qui si registra perché il lavoro resti tracciato.
- Test: in `test_export_formats.py`, `test_reading_preview.py` e `test_reading_query.py`:
  cartella non scrivibile senza job, client chiuso se la scrittura fallisce prima della prima
  pagina, NaN e infiniti come testo e JSON valido, `BIGNUMERIC` fuori tipo → 2 senza il valore,
  `--dry-run` con `--export` → 2, permessi del file sostituito e della umask, avviso di
  `preview` con `query --export`.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. `QueryPages` in `reading.py`; `_atomic`, `_finite`, traduzione degli errori di pyarrow in
     `export.py`; `allow_nan=False` in `print_json`; `--dry-run` con `--export` e avviso di
     `preview` in `cli/reading.py`; `docs/reading.md`.

### [x] T21 – Limiti del profilo che si possono solo stringere (ADR 0001)

- Criteri: 05-C20, 05-C14
- Dipende da: T03, T20
- Test: in `tests/unit/test_config_reading_fields.py`, con `resolve_profile` e dalla CLI:
  - `hidden_columns = ["a"]` nel file più `--hidden-columns b` o
    `PYNTERACTA_DTM_HIDDEN_COLUMNS=B` → `("a", "b")` con provenienza `cli` o `env`;
  - `--hidden-columns ""` e variabile `,` → `("a",)` con provenienza `file`; `preview` di
    una tabella finta non chiede la colonna `a`;
  - `max_rows = 50` nel file più opzione o variabile `500` → 50 (`file`), `20` → 20; senza
    `max_rows` nel file `500` → 100 (`default`);
  - valore non valido nella variabile → 3 con il nome della variabile; override da Python come
    l'opzione; `config show` in tabella e JSON con queste provenienze.
  - I test di T03 che si basavano sulla sostituzione si adattano a 05-C20.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. In `config.resolve_profile`, raccogliere per sorgente `max_rows` e `hidden_columns`,
     convalidare ogni valore da solo e combinarli (minimo, unione) con la provenienza del piano;
     docstring di `resolve_profile` e di `Profile`.
  3. Aiuto delle opzioni globali `--max-rows` e `--hidden-columns` che dice che possono solo
     stringere.

### [x] T22 – Chiusura: documentazione dei limiti

- Criteri: 05-C19, 05-C20
- Dipende da: T21
- Test: in `tests/unit/test_docs_site.py`, `configuration.md` dice che variabile e opzione
  possono solo stringere `max_rows` e `hidden_columns`; `mkdocs build --strict`; controlli di
  verifica aggiuntivi verdi.
- Passi:
  1. Scrivere il test e vederlo fallire.
  2. Aggiornare `docs/configuration.md` (tabella dei campi, precedenza, opzioni globali) e
     `docs/reading.md` (righe a video, colonne nascoste: unione e minimo, limiti aggirabili con
     `config set`, `--config-file`, `--profile` e le query libere).
  3. PRD e `CLAUDE.md` sono già aggiornati dall'ADR 0001: controllare che restino coerenti.

### [x] T23 – Seconda revisione del codice: umask e cartelle dell'export

- Criteri: 05-C13
- Dipende da: T20
- Fatto dopo la seconda revisione del codice, su richiesta del maintainer.
- Test: in `test_export_formats.py`, l'export non chiama mai `os.umask`; una query respinta non
  lascia le cartelle create per l'export né costruisce il client.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. In `export._atomic`, file temporaneo creato con `os.open(…, 0o666)` invece di leggere la
     umask con `os.umask`, che vale per tutti i thread; cartelle create eliminate, se vuote,
     quando il blocco fallisce; `docs/reading.md`.

### [x] T24 – Colonne nascoste nel risultato delle viste

- Criteri: 05-C08
- Dipende da: T08
- Fatto dopo la revisione di sicurezza, su richiesta del maintainer: lo schema salvato di una
  vista può non elencare colonne aggiunte dopo alle tabelle sottostanti, che `EXCEPT` non
  esclude.
- Test: in `test_reading_preview.py`, vista finta con lo schema senza la colonna nascosta e il
  risultato con la colonna: assente da libreria, JSON ed export CSV; risultato con sole colonne
  nascoste → `PreviewError`, senza il valore nel messaggio.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. `_without_hidden` in `reading.py`, applicato al risultato della query sulla vista;
     `docs/reading.md`.

## Copertura dei criteri

| Criterio | Task |
|---|---|
| 05-C01 | T07, T12 |
| 05-C02 | T05, T07, T12 |
| 05-C03 | T04, T07, T12 |
| 05-C04 | T07, T12, T20 |
| 05-C05 | T12 |
| 05-C06 | T07, T12 |
| 05-C07 | T08, T13, T20 |
| 05-C08 | T08, T13, T24 |
| 05-C09 | T09, T11, T14 |
| 05-C10 | T09, T14, T20 |
| 05-C11 | T10, T20 |
| 05-C12 | T09, T10, T14 |
| 05-C13 | T09, T11, T14, T20, T23 |
| 05-C14 | T03, T21 |
| 05-C15 | T04, T07, T11, T15 |
| 05-C16 | T05, T15 |
| 05-C17 | T15 |
| 05-C18 | T06, T15 |
| 05-C19 | T17, T22 |
| 05-C20 | T21, T22 |
