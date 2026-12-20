# Piano 09 – Esportazioni dichiarate: `export check` ed `export run`

Stato: approvato
Spec: [spec.md](spec.md)

## Panoramica

Arrivano due moduli pubblici, organizzati come `tables` e `materialize`:

- `pynteracta_dtm.exports` legge e controlla le dichiarazioni. Fa solo letture di metadati e prove a secco: è `export check`.
- `pynteracta_dtm.export_run` fa il piano e l'esecuzione: è `export run`. Lancia job di query senza destinazione e scrive file in `export_dir`.

Le parti in comune (cartella `exports/`, lettura delle dichiarazioni, controllo locale, nome del file, prova a secco della lettura) stanno in un modulo privato, `_exports.py`. Il modulo `export`, che esiste già, resta quello dei formati e della scrittura su file.

Quasi tutto si riusa:

- **Repository e nomi**: `_views` e `_tables` per profilo, cartelle, nomi, oggetti pubblicati, prova a secco, tetto effettivo, contrassegni.
- **Lettura**: il testo `SELECT * FROM …` di `_views.read_text`, lo stesso della copia delle tabelle; le pagine con `reading.QueryPages`.
- **Scrittura su file**: gli scrittori dei quattro formati e la scrittura atomica di `export` e `_files`.

L'esecuzione usa un solo client BigQuery per tutte le esportazioni. Non ripete la prova a secco, già fatta dal piano: ogni job porta comunque il tetto effettivo. Nessuna dipendenza nuova.

Tre spostamenti senza cambio di comportamento rendono riusabile il codice esistente (scelta del maintainer):

- `_source_state` passa da `materialize.py` a `_views.py`;
- la regola del tetto effettivo in `_tables.py` si può chiamare con due interi;
- `_write_atomic` di `export.py` diventa `write_pages`, richiamabile dagli altri moduli.

## Moduli e file

| File | Nuovo o modificato | Responsabilità |
|---|---|---|
| `src/pynteracta_dtm/_exports.py` | nuovo, privato | `DECLARATION_SUFFIX`, estensione per formato; `ExportDeclaration`; `ExportTarget` (bersaglio delle tabelle più cartella `exports/`); `export_target()`; elenco e lettura delle dichiarazioni; tipo dell'origine (vista o tabella); controllo locale; nome del file e doppioni; prova a secco della lettura (`try_read`); log degli esiti |
| `src/pynteracta_dtm/exports.py` | nuovo, pubblico | `ExportDeclaration`, `ExportCheck`, `check_exports()`, `to_json()`; `__all__` |
| `src/pynteracta_dtm/export_run.py` | nuovo, pubblico | `plan_exports()`, `run_exports()`, `to_json()`; `ExportPlan`, `ExportReport`, `DeclaredExport`; `__all__` |
| `src/pynteracta_dtm/_views.py` | modificato | riceve `source_state()` da `materialize.py`; nessun cambio di comportamento |
| `src/pynteracta_dtm/materialize.py` | modificato | usa `_views.source_state`; nessun altro cambiamento |
| `src/pynteracta_dtm/_tables.py` | modificato | `lower_limit(limit, asked)` con la regola del tetto, a cui `effective_limit` delega; `source_file_problem(target, source)` estratta da `local_problem`. Testi e firme esistenti restano uguali |
| `src/pynteracta_dtm/export.py` | modificato | `_write_atomic` rinominata `write_pages`, fuori da `__all__` come `tables.selected`; nessun cambio di comportamento |
| `src/pynteracta_dtm/content.py` | modificato | `EXPORTS_DIR`; `init_content` crea anche `exports/`, con le regole di `views/` e `tables/` |
| `src/pynteracta_dtm/config.py` | modificato | campo `export_dir` del profilo, tra i campi percorso (`~` espanso, scrittura con `config set`) |
| `src/pynteracta_dtm/exceptions.py` | modificato | `ExportDeclarationError`, `UnknownExportError`, `ExportPlanError`, `ExportStoppedError` |
| `src/pynteracta_dtm/cli/__init__.py` | modificato | opzione globale `--export-dir`; registra il gruppo `export` |
| `src/pynteracta_dtm/cli/_common.py` | modificato | `export_errors()` per gli errori comuni dei comandi `export`; commento del codice 7 |
| `src/pynteracta_dtm/cli/export.py` | nuovo | gruppo `export` con `check` e `run` |
| `src/pynteracta_dtm/resources/guide.md`, `content_agents.md` | modificato | esportazioni nella guida e nella tabella dei codici; sezione sulle esportazioni nella traccia |
| `tests/unit/conftest.py` | modificato | fixture `exports_bigquery` (client finto con `reads=True` e dataset personalizzato vuoto); `ContentRepo.write_export` ed `exports`; `clock` ferma anche l'orologio di `export_run` e di `exports` |
| `tests/unit/exports_helpers.py` | nuovo | dichiarazioni, origini pubblicate e risultati programmati per i test, sopra `tables_helpers` |
| `tests/unit/test_exports_declarations.py`, `test_exports_check.py` | nuovo | formato e controllo locale; `export check` |
| `tests/unit/test_exports_plan.py`, `test_exports_run.py`, `test_exports_failures.py` | nuovo | piano, avvisi e tetto; file scritti, formati e nomi; fallimenti, sessione e interruzione |
| `tests/unit/test_exports_cli.py`, `test_exports_secrets.py`, `test_exports_library.py`, `test_exports_isolation.py` | nuovo | codici e opzioni; log e uscite; libreria e JSON; sole letture, disco e valori finti |
| `tests/unit/test_config_validation.py`, `test_config_write.py`, `test_cli_config.py` | modificato | `export_dir` negli elenchi dei campi percorso e in `config show`, `get`, `set` |
| `tests/unit/test_content_init.py`, `test_guide.py`, `test_docs_site.py` | modificato | `exports/`; gruppo `export` nei comandi citati dalla guida; pagine nuove |
| `tests/unit/test_export_formats.py` | modificato | le due chiamate a `_write_atomic` usano il nuovo nome; attese invariate |
| `tests/unit/test_reading_library.py` | modificato | test di caratterizzazione di `QueryPages` senza client |
| `tests/integration/test_exports_live.py`, `tests/integration/conftest.py` | nuovo, modificato | facoltativo: esportazione reale di una vista e di una tabella di prova, con la variabile del test che scrive |
| `docs/exports.md`, `docs/api/exports.md` | nuovo | come nella spec; la pagina API documenta `exports` ed `export_run` |
| `mkdocs.yml` | modificato | le due pagine nella navigazione |
| `docs/configuration.md`, `docs/index.md`, `docs/views.md`, `docs/tables.md`, `README.md`, `CONTRIBUTING.md` | modificato | `export_dir`; elenchi di comandi e cartelle; uso dai timer dopo `tables materialize`; il test dal vivo |
| `specs/prd.md` | modificato | in chiusura: requisiti confermati e precisati, storia |

`views.py`, `deploy.py`, `tables.py`, `reading.py`, `_sql.py`, `_files.py`, `_bigquery.py`, `auth.py` e `tests/unit/bigquery_fakes.py` non si toccano.

## Modello dati e migrazioni

Il profilo guadagna un campo:

| Campo | Tipo | Predefinito | Regole |
|---|---|---|---|
| `export_dir` | `Path \| None` | `None` | come `content_dir`: `~` espanso, nessun controllo di esistenza nel profilo; variabile `PYNTERACTA_DTM_EXPORT_DIR` e opzione `--export-dir` nascono dall'elenco dei campi |

Nessuna migrazione: un file di configurazione senza la chiave resta valido.

Come nelle spec precedenti, i tipi sono dataclass congelate con `slots`.

| Tipo | Campi |
|---|---|
| `exports.ExportDeclaration` | `name`, `source`, `format: ExportFormat`, `dated: bool`, `timezone: str \| None`, `max_bytes_billed: int \| None`; proprietà `zone` (`timezone` o `UTC` con `dated`, altrimenti `None`) |
| `exports.ExportCheck` | `name`; `outcome: Literal["valid", "invalid"]`; `reason`; `estimated_bytes`; `limit` (tetto effettivo); `over_limit`; `warnings` |
| `export_run.DeclaredExport` | `name`; `source`; `source_kind: Literal["view", "table"] \| None`; `format`; `file: str \| None` (il nome del file); `day: date \| None`; `action: Literal["write", "invalid", "over_limit"]`; `outcome: Literal["written", "failed", "not_attempted"] \| None` (`None` nel piano); `reason`; `failure: Literal["bigquery", "cost", "file", "format", "interrupted"] \| None`; `estimated_bytes`; `limit`; `rows`; `bytes_billed`; `job_id`; `warnings` |
| `export_run.ExportPlan` | `project`, `dataset`, `directory: Path`, `exports: tuple[DeclaredExport, ...]` in ordine di nome; proprietà `executable` ed `empty`; in un campo privato, fuori da `repr`, per ogni esportazione da scrivere la dichiarazione e il nome dell'origine come lo dà BigQuery |
| `export_run.ExportReport` | `directory`, `exports`, `stopped: Literal["session", "interrupted"] \| None` |

`to_json` dei due moduli produce gli oggetti della spec:

- `exports.to_json`: `{"exports": [...]}` con nome, esito, motivo e avvisi, come `tables.to_json`;
- `export_run.to_json`: `{"directory": …, "exports": [...]}`, più `stopped` per un resoconto. Ogni esportazione ha le chiavi della spec; `file` è il nome del file, `day` in ISO 8601, i campi assenti valgono `null`.

`failure` è un attributo del tipo, non una chiave del JSON: serve alla CLI per il codice di uscita, e il JSON resta quello descritto dalla spec.

### Dichiarazioni

Il file si legge con `tomllib` e il controllo è scritto a mano, come in `_tables._declaration`: i messaggi nominano la chiave. Controlli:

- chiavi ammesse: `source`, `format`, `dated`, `timezone`, `max_bytes_billed`;
- `source` e `format` obbligatorie; `source` deve essere un nome valido (`content.is_view_name`);
- `format` uno di `export.EXPORT_FORMATS`;
- `dated` un `bool` esatto;
- `timezone` con `zoneinfo.ZoneInfo`, e solo con `dated = true`;
- `max_bytes_billed` intero maggiore di zero (`bool` non vale);
- il nome dell'esportazione con `content.is_view_name`, composto in NFC.

Il controllo locale aggiunge, senza rete:

- il tipo dell'origine: `view` se esiste `views/<source>.sql`, altrimenti `table` se esiste `tables/<source>.toml`, altrimenti non valida;
- per una vista, `_tables.source_file_problem` (file leggibile e SQL di sola lettura);
- per una tabella, `_tables.read_declaration` e `_tables.local_problem`;
- i doppioni: due dichiarazioni lette nello stesso giro con lo stesso nome di file, confrontato con `casefold()`, sono non valide tutte e due e il motivo nomina l'altra.

### Nome del file

`<nome><_AAAA-MM-GG se dated><estensione>`, con le estensioni `.csv`, `.json`, `.yaml`, `.parquet` in una tabella di `_exports.py`. Il giorno è `now.astimezone(ZoneInfo(zone)).date()`, calcolato una volta per piano. Il percorso è sempre `export_dir / nome_del_file`: il nome non può contenere separatori né punti, quindi non esce dalla cartella.

### Lettura

Il testo è `_views.read_text(target, nome_grezzo)`: `SELECT * FROM `progetto`.`dataset`.`oggetto``, uguale per viste e tabelle. Il nome grezzo viene dall'elenco degli oggetti (`_tables.source_raw_name`). La prova a secco usa `_views.dry_run` con il tetto effettivo (`_tables.lower_limit` e `_tables.limited`).

## Flussi

### Controllo: `check_exports(resolved, names=(), *, now=None)`

```text
export_target(): project, custom_dataset, content_dir, cartelle → ConfigurationError (3)
nome dato senza dichiarazione                  → UnknownExportError (2), prima della rete
per ogni dichiarazione: lettura                → invalid
libreria del formato di ogni dichiarazione letta (export.require_format_library)
                                               → ConfigurationError (3), prima della rete
controllo locale: origine e suo file           → invalid
nomi dei file e doppioni                       → invalid, tutte e due
auth.bigquery_client                           → AuthenticationError (4)
list_tables del dataset personalizzato         → BigQueryError (5)
per ogni dichiarazione valida finora:
  prova a secco di SELECT * FROM origine, con il tetto effettivo
     rifiutata                                 → invalid, con il motivo di BigQuery
     stima oltre il tetto                      → avviso
     tetto dichiarato più alto del profilo     → avviso
```

Se nessuna dichiarazione arriva alla prova a secco, il client non si costruisce. `now` serve ai test; di norma è `datetime.now(UTC)`. `check` non legge `export_dir`.

### Piano: `plan_exports(resolved, names=(), *, now=None)`

```text
resolved.require("export_dir")                 → ConfigurationError (3), prima di tutto
come check_exports fino alla prova a secco
per ogni dichiarazione, in ordine di nome:
  non valida localmente o alla prova a secco   → invalid
  avvisi sull'origine (solo letture di metadati):
     vista:   oggetto di tipo VIEW   → read_published + file → _views.source_state → avviso
              oggetto di altro tipo  → avviso "non è una vista"
     tabella: oggetto di tipo TABLE  → read_table; senza contrassegno t1 → avviso
              oggetto di altro tipo  → avviso "non è una tabella"
  stima oltre il tetto                         → over_limit
  altrimenti                                   → write
```

L'avviso per una vista aggiunge il rimando a `views diff` e `views deploy`. Il piano non tocca il disco: non crea `export_dir` e non controlla che esista. Il client si chiude prima di restituire il piano.

### Esecuzione: `run_exports(resolved, plan)`

```text
piano non eseguibile, o di un altro progetto, dataset o export_dir → ExportPlanError, nessuna richiesta
piano vuoto                                    → resoconto vuoto
export_dir: mkdir(parents=True, exist_ok=True); non è una cartella o non è scrivibile
                                               → OSError, nessun job
auth.bigquery_client
per ogni esportazione del piano, in ordine di nome:
  destinazione che esiste e non è un file      → failed (file), nessun job
  _files.atomic(destinazione):                 file temporaneo creato prima del job
     errore di creazione                       → failed (file), nessun job
     client.query(lettura, QueryJobConfig(maximum_bytes_billed=tetto),
                  retry=READ_RETRY, timeout=READ_TIMEOUT)
     job.result(retry=READ_RETRY)
     export.write_pages(temporaneo, formato, schema, reading.QueryPages(None, job, iterator, tetto))
  riuscita                                     → written: righe, byte fatturati, job
  BigQueryError                                → failed (bigquery)
  CostLimitError                               → failed (cost)
  OSError durante la scrittura                 → failed (file)
  ExportFormatError                            → failed (format)
  AuthenticationError                          → not_attempted questa e le restanti, stop "session"
  KeyboardInterrupt                            → failed (interrupted), restanti not_attempted, stop "interrupted"
stop                                           → ExportStoppedError, con il resoconto
altrimenti                                     → ExportReport
```

Note:

- Le chiamate a BigQuery stanno dentro `bigquery_errors(dove, limit=tetto)`, che lascia passare `AuthenticationError` e `CostLimitError` e traduce il resto in `BigQueryError`. La lettura delle pagine è già protetta così da `QueryPages`; gli errori del disco nascono fuori da quel blocco e restano `OSError`.
- `QueryPages` con `client=None` legge le pagine e lascia l'evento `reading.query_done` senza chiudere nulla: il client condiviso si chiude alla fine del giro, in un `finally`.
- `_files.atomic` elimina il file temporaneo a ogni errore, anche con un'interruzione, e sostituisce la destinazione solo a blocco riuscito, con i permessi del file sostituito.
- Il job non ha `destination`, né dataset predefinito; la cache delle query resta quella predefinita, come in `query`.
- Un errore di sessione alla costruzione del client vale come lo stop per sessione: nessun file, tutte `not_attempted`.
- Dopo il piano l'origine non si rilegge: non c'è nulla da proteggere.

### CLI

```text
check: exports.check_exports → avvisi su stderr, tabella o JSON; 7 se una non è valida
run:
  plan_exports
  tabella: piano sempre; JSON: piano solo con --dry-run, piano vuoto o non eseguibile
  piano non eseguibile                         → 7, poi 6
  nessuna dichiarazione                        → lo dice su stderr, 0
  --dry-run                                    → 0
  run_exports                                  → resoconto (tabella o JSON), codice
```

Il codice dopo l'esecuzione si calcola in una sola funzione, `_run_code`:

1. `stopped == "session"` → 4;
2. altrimenti la prima esportazione con esito `failed`, in ordine di nome: `bigquery` → 5, `cost` → 6, `file` → 1, `format` → 2, `interrupted` → 1;
3. altrimenti 0.

## Interfaccia

```text
pynteracta-dtm export check [NAMES]...
pynteracta-dtm export run [NAMES]... [--dry-run]
```

| Parte | Contenuto in tabella |
|---|---|
| `check` | Export, Outcome, Estimate, Limit, Reason; avvisi su standard error |
| Piano | titolo con la cartella; `#`, Export, Source, Type, Format, File, Day, Action, Estimate, Limit, Reason; avvisi su standard error |
| Resoconto | `#`, Export, Outcome, File, Rows, Billed, Job, Reason |

- Azioni ed esiti in parole, mai solo con il colore; celle alla lettera con `print_table`.
- Con un piano non eseguibile: `Nothing was exported: at least one export is not valid` (7) o `… would process more bytes than its limit` (6).
- Dopo un'esecuzione con fallimenti il messaggio conta quante sono fallite su quante; per la sessione aggiunge il comando di login (`login_command`).
- Il motivo di un file non scritto nomina il file e il tipo dell'errore, non il contenuto.
- `export_errors` traduce `UnknownExportError` in 2 e `OSError` in 1, sopra `auth_errors` (3, 4, 5, 6).

Superficie pubblica della libreria:

```python
exports.check_exports(resolved, names=(), *, now=None) -> list[ExportCheck]
export_run.plan_exports(resolved, names=(), *, now=None) -> ExportPlan
export_run.run_exports(resolved, plan) -> ExportReport
```

## Configurazione

Una variabile nuova, che nasce dal campo del profilo:

| Variabile | Predefinito | Uso |
|---|---|---|
| `PYNTERACTA_DTM_EXPORT_DIR` | nessuno | cartella dei file scritti da `export run` |

Il progetto non ha un file di esempio dell'ambiente: la variabile si documenta in `docs/configuration.md`, con le altre.

Il test di integrazione riusa `DTM_IT_ALLOW_WRITES` e `DTM_IT_CUSTOM_DATASET` delle spec 07 e 08.

## Sicurezza e dati personali

- **RNF-004**: i moduli nuovi non nominano nessun metodo di scrittura di BigQuery. Il controllo statico di `test_deploy_isolation.py` (scritture ammesse solo in `deploy.py` e `materialize.py`) li copre senza modifiche. Ogni job è una `SELECT` generata, senza `destination`.
- **RNF-005**: sono tutte letture, con `READ_RETRY`. Lo strumento non rilancia da sé un'esportazione fallita.
- **RNF-006**: ogni prova a secco e ogni job porta il tetto effettivo, il minore tra profilo e dichiarazione.
- **RNF-001, RNF-007**:
  - eventi `exports.checked` e `exports.planned` (conteggi), `exports.export` (uno per esportazione: nome, formato, esito, job, righe, byte) ed `exports.done` (conteggi e motivo dello stop);
  - gli eventi riusati (`views.dry_run`, `reading.query_done`, `export.written`) riportano già solo identificativi, byte e conteggi;
  - mai SQL, valori, percorsi dei file o motivi di BigQuery. Il motivo di un fallimento va nel resoconto, a chi ha lanciato il comando.
- **RNF-008**: nessuna riga arriva a video; `max_rows` e `hidden_columns` non si leggono.
- **Disco**: si scrive solo in `export_dir`, con nomi ricavati dal nome della dichiarazione; i file temporanei stanno nella stessa cartella e si eliminano sempre. Nessun'altra eliminazione.
- **RNF-003**: valori `example_*`, cartelle temporanee.
- **RNF-009**: il client finto rifiuta ogni scrittura; la guardia di rete resta attiva.
- **Test di integrazione**: crea una vista di righe finte e una tabella con il prefisso riservato, come `test_materialize_live.py`, le esporta in una cartella temporanea ed elimina solo ciò che ha creato.

## Test di caratterizzazione

| Codice esistente | Comportamento da fissare | Test previsto |
|---|---|---|
| `materialize._source_state`, spostata in `_views` | testi dei quattro casi dell'origine | già fissati da `test_materialize_plan.py` (08-C10): restano verdi senza modifiche |
| `_tables.effective_limit` | tetto e avviso | già fissati da `test_tables_declarations.py` e `test_tables_check.py` (08-C11): firma e attese invariate, perché delega a `lower_limit` |
| `_tables.local_problem` | motivi per l'origine senza file o non valida | già fissati da `test_tables_declarations.py` (08-C07): restano verdi senza modifiche |
| `export._write_atomic`, rinominata `write_pages` | scrittura atomica, file temporaneo, permessi, evento | già fissati da `test_export_formats.py` (05-C13): cambia solo il nome nelle due chiamate, nello stesso task della rinomina |
| `reading.QueryPages` con `client=None` | legge le pagine, lascia `reading.query_done`, non chiude nulla | **nuovo**, in `test_reading_library.py`, scritto e verde prima di usarlo |
| `content.init_content` | voci create e saltate, errori | già fissati da `test_content_init.py`; si aggiorna il solo elenco atteso con `exports/` |
| `config.Profile` e `config set` sui campi percorso | espansione di `~`, provenienza, scrittura | già fissati da `test_config_validation.py`, `test_config_write.py`, `test_cli_config.py`; si aggiunge `export_dir` agli elenchi |
| `conftest.clock` | orologio fermo per la materializzazione | la suite della spec 08, verde senza modifiche |
| `bigquery_fakes.py`, modalità `reads` | letture e prove a secco programmate | la suite esistente; il file non si tocca |

## Strategia di test

| Criterio | Test previsto | Tipo |
|---|---|---|
| 09-C01 | `test_exports_run.py`: dichiarazione csv su una vista → `<export_dir>/<nome>.csv` con tutte le righe e colonne programmate; job con il testo della lettura sull'oggetto del dataset personalizzato, `maximum_bytes_billed` uguale al tetto, `destination` assente; esito "written" con righe, byte e job; 0 | unitario |
| 09-C02 | `test_exports_run.py`, parametrizzato su `json`, `yaml`, `parquet`: nome del file ed estensione; contenuto uguale, byte per byte, a quello che `export.export_result` scrive dello stesso risultato con annidati, date, `NUMERIC`, `BYTES` e `NULL`; risultato vuoto → file vuoto del formato, zero righe | unitario |
| 09-C03 | `test_exports_plan.py` e `test_exports_run.py`: `source` di una dichiarazione in `tables/` → `source_kind` "table" nel piano, lettura della tabella, tutte le righe scritte | unitario |
| 09-C04 | `test_exports_run.py`: orologio alle 23:30 UTC con `Europe/Rome` e senza `timezone`; rilancio nello stesso giorno → stesso file sostituito; giorno dopo → file nuovo, quello di prima identico; `--help` di `export run` senza opzioni di data | unitario |
| 09-C05 | `test_exports_declarations.py` (parametrizzato su ogni caso di non validità, motivo atteso) e `test_exports_check.py` (stessi casi → 7 in `check` e in `run`, nessun job e nessun file; le valide restano valide; file non `.toml` e sottocartelle ignorati) | unitario |
| 09-C06 | `test_exports_check.py`: una `dated` e una con il nome che finisce con la stessa data; due nomi che differiscono per maiuscole → tutte e due non valide, motivo con il nome dell'altra; una sola per nome → valida | unitario |
| 09-C07 | `test_exports_plan.py`, parametrizzato: vista diversa dal file, senza contrassegno, modificata a mano; tabella senza contrassegno; tipo dell'oggetto diverso → avviso atteso (per la vista con `views diff` e `views deploy`), azione "write", esecuzione riuscita, 0; `export check` sugli stessi casi senza quell'avviso | unitario |
| 09-C08 | `test_exports_check.py` e `test_exports_plan.py`: stima oltre il tetto → avviso e 0 in `check`, 6 in `run` senza job né file; tetto dichiarato più basso nella prova a secco e nel job; più alto → avviso e tetto del profilo | unitario |
| 09-C09 | `test_exports_plan.py`: combinazioni di non valida e oltre il tetto → 7 o 6, tutti i problemi elencati, nessun job né file; con i nomi delle sole esportazioni a posto → scritte | unitario |
| 09-C10 | `test_exports_failures.py`, parametrizzato sulla seconda di tre: `BadRequest` al job, errore a una pagina, `bytesBilledLimitExceeded`, destinazione che è una cartella, scrittore che solleva `OSError` a metà, valore fuori dal tipo Parquet → prima e terza scritte, file precedente della seconda identico, nessun `.tmp`, codici 5, 5, 6, 1, 1, 2; due fallite → codice della prima per nome; resoconto atteso | unitario |
| 09-C11 | `test_exports_failures.py`: `AuthenticationError` al job della seconda, dopo un fallimento della prima e senza → restanti "not_attempted", resoconto stampato, 4 con il comando di login | unitario |
| 09-C12 | `test_cli_config.py`, `test_config_validation.py`, `test_config_write.py`: `export_dir` da file, variabile e opzione, `config set`, `config show`; `test_exports_cli.py`: senza `export_dir` → `run` e `run --dry-run` 3 senza client, `check` funziona; cartella mancante creata con le sue superiori; cartella non scrivibile o che è un file → 1 senza job | unitario |
| 09-C13 | `test_exports_isolation.py`: su ogni scenario, fotografia della cartella temporanea prima e dopo → cambiano solo i file previsti dal piano, direttamente in `export_dir`; file di giorni precedenti e di dichiarazioni tolte ancora presenti | unitario |
| 09-C14 | `test_exports_run.py` e `test_exports_failures.py`: file esistente con permessi `0600` sostituito e ancora `0600`; file nuovo secondo la umask; durante la scrittura il file di prima è ancora quello vecchio; `KeyboardInterrupt` a una pagina → "failed", restanti "not_attempted", resoconto, nessun `.tmp` | unitario |
| 09-C15 | `test_exports_cli.py`: `--dry-run` → piano con tutti i campi; chiamate del client solo `list_tables`, `get_table` e prove a secco; `export_dir` non creata; esiti 0, 7, 6 | unitario |
| 09-C16 | `test_exports_cli.py`: senza terminale e con `--output json` come in un terminale; `--yes` non esiste (2 di Typer); `exports/` assente o vuota → messaggio e 0 | unitario |
| 09-C17 | `test_exports_secrets.py`: profilo con `hidden_columns` e `max_rows = 1` → file con tutte le colonne e le righe; valori riconoscibili delle righe assenti da standard output ed error, in tabella e JSON, riuscita e fallita | unitario |
| 09-C18 | `test_exports_secrets.py`: log `DEBUG` con segnaposto in SQL, valori, percorso della cartella, motivi di BigQuery, token ed email → assenti; evento `exports.export` con nome, formato, esito, job, righe e byte | unitario |
| 09-C19 | `test_exports_library.py` e `test_exports_cli.py`: un solo oggetto JSON per `check`, piano, resoconto, fallimento e stop per sessione, con le chiavi esatte e le esportazioni in ordine di nome | unitario |
| 09-C20 | `test_exports_library.py`: le tre funzioni da Python uguali alla CLI, niente su standard output; il piano non crea cartelle; piano non eseguibile o di un altro dataset o cartella → `ExportPlanError` senza richieste; fallimento come esito del resoconto restituito; sessione → `ExportStoppedError` con il resoconto | unitario |
| 09-C21 | `test_exports_cli.py`: campi mancanti → 3; libreria del formato assente (`no_extra`) → 3 con il comando di installazione, senza client; sessione assente → 4; errore di `list_tables` → 5 senza job né file; nome senza dichiarazione → 2 | unitario |
| 09-C22 | `test_exports_isolation.py`: su ogni scenario `forbidden` vuoto e nessun job con `destination`; ogni prova a secco e ogni job con `maximum_bytes_billed`; i moduli nuovi non nominano metodi di scrittura (controllo statico esistente) | unitario |
| 09-C23 | `test_content_init.py`: `exports/` in cartella nuova e in una con `views/` e `tables/` già presenti; saltata se c'è; `exports` file → 3; sezione della traccia | unitario |
| 09-C24 | `test_guide.py`, `test_docs_site.py`: comandi, chiavi, formati, nome dei file, `export_dir`, codici; regola per l'agente; dati personali e conservazione in `docs/exports.md`; `export_dir` in `docs/configuration.md`; pagine nella navigazione; costruzione rigorosa; l'esempio della guida è una dichiarazione valida | unitario |
| 09-C25 | `test_exports_isolation.py`: guardia di rete attiva; valori finti nei file della spec e negli esempi; il test dal vivo salta senza la sua variabile | unitario |

Fuori dal giro normale, `tests/integration/test_exports_live.py` esporta una vista e una tabella di prova nei quattro formati e controlla righe e colonne dei file, come dice la sezione "Verifica manuale" della spec.

## Scelte tecniche

| Scelta | Alternative scartate | Motivo |
|---|---|---|
| Due moduli pubblici, `exports` (controllo) ed `export_run` (piano ed esecuzione), comune in `_exports.py` | Un solo modulo `exports`; tutto dentro `export.py` | Scelta del maintainer: come `tables` e `materialize` |
| Spostare e riusare `source_state`, la regola del tetto e la scrittura a pagine | Riscriverle nel modulo nuovo | Scelta del maintainer: una sola versione di testi e regole; i test delle spec 05 e 08 le fissano già |
| `effective_limit` resta e delega a `lower_limit(limit, asked)` | Cambiarne la firma | I test esistenti la chiamano con bersaglio e dichiarazione: restano invariati |
| Un client per tutto il giro, job lanciato dal modulo nuovo | `export.export_query` per ogni esportazione | Quella chiede `read_dataset`, usa il tetto del profilo, ripete la prova a secco e apre un client per file |
| `reading.QueryPages` con `client=None` | Un secondo lettore di pagine; un parametro nuovo | Già previsto dal codice (`_close_client` salta un client assente); un test di caratterizzazione lo fissa |
| Nessuna seconda prova a secco prima del job | Ripeterla come `query --export` | Il piano l'ha appena fatta; il job porta comunque il tetto, e se BigQuery lo ferma l'esito è "failed" con 6 |
| `export_dir`: `mkdir` e `os.access` prima del primo job | File di prova creato ed eliminato; nessun controllo | Nessuna eliminazione in più; ogni esportazione crea comunque il suo file temporaneo prima del job, quindi una cartella non scrivibile non costa byte |
| Destinazione che esiste e non è un file → fallita prima del job | Scoprirlo alla sostituzione | Altrimenti il job girerebbe a vuoto |
| `failure` come attributo, fuori dal JSON | Chiave in più nel JSON | La spec elenca le chiavi; alla CLI serve per il codice di uscita |
| Eccezioni nuove (`ExportDeclarationError`, `UnknownExportError`, `ExportPlanError`, `ExportStoppedError`) | Riusare quelle delle tabelle | I loro testi parlano di tabelle; stessa forma, nomi propri |
| Controllo delle dichiarazioni scritto a mano | Modello `pydantic` | Come `_tables`: messaggi che nominano la chiave |
| Estensioni per formato in `_exports.py` | Funzione nuova in `export.py` | `export.py` cambia il meno possibile; un test controlla che `export.export_format` del file dia il formato dichiarato |
| `now` anche in `check_exports` | Doppioni cercati solo nel piano | La spec vuole le stesse non valide in `check` e in `run`, e i doppioni dipendono dal giorno |
| Fixture `exports_bigquery` sulla modalità `reads` del client finto | Modalità nuova in `bigquery_fakes.py` | Metadati, prove a secco e job con righe ci sono già; ogni scrittura è già rifiutata |
| Test dal vivo in un file nuovo, con la variabile del test che scrive | Estendere `test_materialize_live.py`; solo test simulati | Scelta del maintainer: la prova reale del giro dichiarazione → file, senza toccare il test della 08 |

## Rischi

- **`os.access` non vede tutto** (disco in sola lettura, quote): la cartella passa il controllo e poi ogni esportazione fallisce. → Il file temporaneo si crea prima del job: nessun byte fatturato, esito "failed" e uscita 1.
- **Disco pieno a metà di un file**: il job è già stato fatturato. → Non evitabile; il file precedente resta e il resoconto riporta job e byte.
- **Ordine delle righe**: `SELECT *` su una vista con `ORDER BY` non garantisce l'ordine. → La spec lo dichiara; `docs/exports.md` lo dice. Il test dal vivo annota che cosa si osserva.
- **Tabella storica grande**: l'esportazione legge tutta la tabella e può superare il tetto. → È l'esito "over_limit" del piano, prima di ogni job; la documentazione rimanda a una vista che filtra.
- **Giro lungo e sessione**: con molte esportazioni il token si rinnova a metà. → Lo fa già il client; se il rinnovo è rifiutato il giro si ferma con 4 e il resoconto.
- **Job lunghi**: `job.result` aspetta senza limite, come `query`. → Comportamento già accettato dalla spec 05; il timer del server ha il suo tempo massimo.
- **Nomi con maiuscole su dischi che le distinguono**: due file diversi solo per maiuscole sono rifiutati anche dove potrebbero convivere. → Voluto dalla spec; il motivo lo spiega.
- **`QueryPages` senza client**: usa un ramo del codice finora mai esercitato. → Il test di caratterizzazione va scritto e reso verde prima del resto.
