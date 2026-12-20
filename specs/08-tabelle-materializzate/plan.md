# Piano 08 – Tabelle materializzate: `tables check` e `tables materialize`

Stato: approvato
Spec: [spec.md](spec.md)

## Panoramica

Arrivano due moduli pubblici, organizzati come `views` e `deploy`:

- `pynteracta_dtm.tables` legge e controlla le dichiarazioni. Fa solo letture e prove a secco: è `tables check`.
- `pynteracta_dtm.materialize` fa il piano e la scrittura. Dopo `deploy` è il secondo e ultimo modulo del pacchetto che scrive su BigQuery.

Le parti in comune tra i due (cartella `tables/`, lettura delle dichiarazioni, controllo locale, prova a secco della copia, contrassegno) stanno in un modulo privato, `_tables.py`. Questo riusa da `_views.py` nomi, oggetti pubblicati, prova a secco, contrassegno delle viste e confronto delle colonne.

Le scritture non usano SQL di scrittura:

- **Creazione**: `create_table` con `exists_ok=False`. Lo schema viene dalla prova a secco. Imposta partizione, scadenza, descrizione e contrassegno.
- **Dati**: un job di query con una `SELECT` generata dallo strumento. Il job ha tabella di destinazione, `WRITE_TRUNCATE` e `CREATE_NEVER`, quindi non crea mai una tabella. La destinazione è:
  - in `replace`, la tabella intera;
  - in `history`, la sola partizione del giorno, con il decoratore `tabella$AAAAMMGG` e `ALLOW_FIELD_ADDITION`.
- **Metadati**: `update_table` con l'`etag` letto nel piano, come per le viste.

Ogni richiesta che scrive parte una volta sola: `retry=None` e `job_retry=None`, anche nell'attesa del risultato. Il job riceve un identificativo scelto dallo strumento prima dell'invio, così dopo un esito incerto lo si può rileggere. L'attesa ha un tetto fisso. Si aggiunge una sola dipendenza: `tzdata`.

Controllato in locale con `google-cloud-bigquery` 3.47.1, senza rete:
- `Client.query` accetta `job_id`, `retry` e `job_retry`;
- `QueryJob.result` ha un `job_retry` predefinito, che rilancia la query quando il job fallisce in un modo ritentabile. Per questo va passato `None` in modo esplicito.
- `QueryJobConfig` ha `destination`, `write_disposition`, `create_disposition`, `schema_update_options` e `maximum_bytes_billed`;
- `TimePartitioning` ha `field` ed `expiration_ms`.

## Moduli e file

| File | Nuovo o modificato | Responsabilità |
|---|---|---|
| `src/pynteracta_dtm/_tables.py` | nuovo, privato | `TABLES_DIR`, `DECLARATION_SUFFIX`; `TableTarget` (dataset personalizzato, cartelle `tables/` e `views/`, tetto del profilo); `table_target()`; elenco e lettura delle dichiarazioni (`read_declaration`); controllo locale; tetto effettivo; prova a secco della copia; testo della copia; contrassegno delle tabelle (`table_marker`, `marker_parts`) |
| `src/pynteracta_dtm/tables.py` | nuovo, pubblico | `TableDeclaration`, `TableCheck`, `check_tables()`, `to_json()`; `__all__` |
| `src/pynteracta_dtm/materialize.py` | nuovo, pubblico | `plan_tables()`, `materialize_tables()`, `to_json()`; `MaterializePlan`, `MaterializeReport`, `TableMaterialize`; `__all__` |
| `src/pynteracta_dtm/_views.py` | modificato | nessun cambiamento di comportamento; `ColumnChanges` passa qui da `deploy.py`, che continua a esporlo con lo stesso nome |
| `src/pynteracta_dtm/_bigquery.py` | modificato | `write_failure` riceve il tipo di oggetto (`view` o `table`) per i testi; il testo per le viste resta identico. Nuova `MATERIALIZE_TIMEOUT` |
| `src/pynteracta_dtm/exceptions.py` | modificato | `DeclarationError`, `UnknownTableError`, `MaterializePlanError`, `MaterializeStoppedError` e la sua derivata `UncertainMaterializeError` |
| `src/pynteracta_dtm/content.py` | modificato | `init_content` crea anche `tables/`, con le stesse regole di `views/` |
| `src/pynteracta_dtm/cli/_common.py` | modificato | `interactive()` e `confirm(question)`, spostate da `cli/views.py`; `table_errors()` per gli errori comuni dei comandi `tables` |
| `src/pynteracta_dtm/cli/views.py` | modificato | usa le funzioni spostate; nessun altro cambiamento |
| `src/pynteracta_dtm/cli/tables.py` | nuovo | gruppo `tables` con `check` e `materialize` |
| `src/pynteracta_dtm/cli/__init__.py` | modificato | registra il gruppo `tables` |
| `src/pynteracta_dtm/resources/guide.md`, `content_agents.md` | modificato | tabelle nella guida; sezione sulle tabelle nella traccia |
| `pyproject.toml`, `uv.lock` | modificato | dipendenza `tzdata` |
| `tests/unit/bigquery_fakes.py` | modificato | `FakeObject` guadagna `time_partitioning`, `num_rows` e il contenuto per partizione. Il client finto ha una modalità `table_writes`: accetta `create_table` e `update_table` sulle tabelle del dataset personalizzato, e job di query con destinazione che simulano sostituzione, partizioni e tetto; poi `get_job`. Senza la modalità i test esistenti restano identici |
| `tests/unit/conftest.py` | modificato | fixture `tables_bigquery`; `ContentRepo` scrive dichiarazioni (`write_table`); `run` sostituisce `_common.interactive`; orologio simulato |
| `tests/unit/test_tables_declarations.py`, `test_tables_check.py` | nuovo | formato e controllo locale; `tables check` |
| `tests/unit/test_materialize_plan.py`, `test_materialize_write.py`, `test_materialize_history.py`, `test_materialize_failures.py` | nuovo | piano e rifiuti; scritture `replace`; storico, giorni e conservazione; interruzioni |
| `tests/unit/test_materialize_cli.py`, `test_materialize_secrets.py`, `test_materialize_library.py`, `test_materialize_isolation.py` | nuovo | conferma e codici; log; libreria e JSON; scritture ammesse e valori finti |
| `tests/unit/test_content_init.py`, `test_deploy_isolation.py`, `test_guide.py`, `test_docs_site.py` | modificato | `tables/`; elenco dei metodi che scrivono, ammesso anche in `materialize.py`; guida e pagine |
| `tests/integration/test_materialize_live.py`, `tests/integration/conftest.py` | nuovo, modificato | facoltativo: materializzazione reale, con la variabile del test che scrive della spec 07 |
| `docs/tables.md`, `docs/api/tables.md` | nuovo | come nella spec; `docs/api/tables.md` documenta `tables` e `materialize` |
| `mkdocs.yml` | modificato | le due pagine nella navigazione |
| `docs/index.md`, `docs/views.md`, `README.md`, `CONTRIBUTING.md` | modificato | come nella spec |
| `specs/prd.md` | modificato | in chiusura: requisiti confermati e precisati, storia |

`views.py`, `deploy.py` (salvo la riesportazione di `ColumnChanges`), `_sql.py`, `auth.py`, `config.py` e `reading.py` non si toccano.

## Modello dati e migrazioni

Il profilo non cambia. Come nelle spec precedenti, i tipi sono dataclass congelate con `slots`.

| Tipo | Campi |
|---|---|
| `tables.TableDeclaration` | `name`, `source`, `mode: Literal["replace", "history"]`, `description: str \| None`, `max_bytes_billed: int \| None`, `date_column: str \| None`, `timezone: str \| None`, `retention_days: int \| None`; proprietà `day_column` (`date_column` o `snapshot_date`) e `zone` (`timezone` o `UTC`). Le chiavi dello storico valgono `None` in `replace` |
| `tables.TableCheck` | `name`; `outcome: Literal["valid", "invalid"]`; `reason`; `estimated_bytes`; `limit` (tetto effettivo); `over_limit`; `columns: ColumnChanges \| None` (rispetto alla tabella esistente); `warnings` |
| `materialize.TableMaterialize` | `name`; `source`; `mode`; `action: Literal["create", "update", "invalid", "refused", "over_limit"]`; `outcome: Literal["created", "updated", "invalid", "refused", "over_limit", "failed", "uncertain", "not_attempted"] \| None` (`None` nel piano); `reason`; `day: date \| None`; `estimated_bytes`; `limit`; `columns: ColumnChanges \| None`; `changes: tuple[str, ...]` (fra `source`, `timezone`, `description`, `retention_days`); `found: Literal["succeeded", "failed", "running", "unknown"] \| None` (la rilettura dopo un esito incerto); `rows`; `bytes_billed`; `job_id`; `warnings` |
| `materialize.MaterializePlan` | `project`, `dataset`, `tables: tuple[TableMaterialize, ...]` in ordine di nome, `warnings`; proprietà `executable` ed `empty`; in un campo privato, fuori da `repr`, per ogni tabella la dichiarazione, lo schema della copia, la risorsa letta con `etag` e l'impronta della vista d'origine |
| `materialize.MaterializeReport` | `tables`, `stopped: Literal["refused", "failed", "cost", "uncertain", "session", "interrupted"] \| None`, `warnings` |

`to_json` dei due moduli produce gli oggetti della spec. Le date sono in ISO 8601; i campi assenti valgono `null`.

### Dichiarazioni

Il file si legge con `tomllib`, come l'intestazione delle viste. Il controllo è scritto a mano e i messaggi nominano la chiave, come in `content._description`. Controlli:
- i tipi esatti: `bool` non vale come intero;
- `mode` deve essere uno dei due valori;
- il fuso con `zoneinfo.ZoneInfo`: `ZoneInfoNotFoundError` o un nome non valido danno una dichiarazione non valida;
- interi maggiori di zero;
- le chiavi dello storico non sono ammesse con `replace`;
- il nome della tabella con `content.is_view_name`;
- `source` deve essere un nome di vista valido.

Il controllo locale aggiunge:
- `views/<source>.sql` deve esistere e superare `read_view_file`, `is_view_name` e `_sql.check_read_only`;
- il nome della tabella non deve coincidere con un file di `views/` (nomi composti come in `_views.composed`).

### Contrassegno delle tabelle

È la stessa etichetta delle viste, `pynteracta-dtm`, con valore `t1-<modo>-<s>-<z>`:
- `<modo>` vale `replace` o `history`;
- `<s>` e `<z>` sono i primi 8 caratteri esadecimali dello SHA-256 di `source` e del fuso; in `replace` `<z>` vale `0`.

La lunghezza massima è 29 caratteri, dentro i limiti delle etichette. Il valore non rivela nomi. Il prefisso `t1-` non si confonde con `v1-` delle viste.

Il piano usa il contrassegno per tre cose:
- capire se la tabella è gestita;
- leggerne il modo;
- sapere se origine o fuso sono cambiati. Il piano dice "origine cambiata" senza nominare quella vecchia, che non è conservata.

Descrizione, colonna data (`time_partitioning.field`) e scadenza (`time_partitioning.expiration_ms`) si leggono dalla tabella.

Una tabella si considera **rifiutata per modo cambiato** se:
- il contrassegno dice `history`, ma la tabella non è partizionata per giorno sulla colonna dichiarata;
- oppure il contrassegno dice `replace`, ma la dichiarazione dice `history`, o il contrario.

Un valore illeggibile vale come assenza di contrassegno: è un conflitto.

### Copia

Il testo è sempre generato, con `quote_identifier`:
- `replace`: `SELECT * FROM `progetto`.`dataset`.`vista``;
- `history`: `SELECT DATE 'AAAA-MM-GG' AS `colonna`, * FROM …`.

La prova a secco del piano usa `_views.read_text`, cioè la lettura della vista, e `_views.dry_run` con il tetto effettivo. Dallo schema ottenuto il piano ricava:
- le colonne;
- per lo storico, se la colonna data c'è già.

Lo schema della tabella da creare è quello della prova a secco. Nello storico si aggiunge in testa la colonna data, `DATE`.

## Flussi

### Controllo: `check_tables(resolved, names=())`

```text
table_target(): profilo e cartelle            → ConfigurationError (3)
nome dato senza dichiarazione                → UnknownTableError (2), prima della rete
per ogni dichiarazione: lettura e controllo locale → invalid
auth.bigquery_client                         → AuthenticationError (4)
list_tables del dataset personalizzato       → BigQueryError (5)
per ogni dichiarazione valida finora:
  prova a secco di SELECT * FROM origine, con il tetto effettivo
     rifiutata                               → invalid, con il motivo di BigQuery
     colonna data già presente               → invalid
     stima oltre il tetto                    → avviso
  tabella esistente con lo stesso nome       → get_table, colonne cambiate come avviso
```

Se il client non serve (nessuna dichiarazione valida localmente, o nessuna dichiarazione), non lo si costruisce.

### Piano: `plan_tables(resolved, names=(), *, now=None)`

`now` serve ai test; per impostazione predefinita è `datetime.now(UTC)`. Il giorno è `now.astimezone(ZoneInfo(zone)).date()` e resta quello del piano.

```text
come check_tables fino all'elenco degli oggetti
per ogni dichiarazione, in ordine di nome:
  non valida localmente o alla prova a secco → invalid
  origine: read_published della vista; non pubblicata, diversa dal file
           (same_text su SQL e descrizione), senza contrassegno o modificata → refused
  nome occupato:
     non è una tabella, o senza contrassegno t1 → refused (conflitto)
     modo o colonna data diversi             → refused
     storico con colonne tolte o tipo cambiato → refused
     altrimenti                              → update, con colonne e cambiamenti
  nome libero                                → create
  stima oltre il tetto (e non già bloccata)  → over_limit
```

Come nella spec 07, la prova a secco si fa anche quando un rifiuto è già deciso. Se la dichiarazione non va, la tabella è non valida e il rifiuto diventa un avviso.

Il piano conserva, per ogni tabella da scrivere:
- la risorsa letta, con `etag`;
- l'impronta della vista d'origine letta;
- lo schema della copia.

Il client si chiude prima di restituire il piano.

### Scrittura: `materialize_tables(resolved, plan)`

```text
piano non eseguibile, o di un altro progetto o dataset → MaterializePlanError, nessuna richiesta
auth.bigquery_client
per ogni tabella del piano, in ordine di nome:
  vista d'origine: get_table (lettura); contrassegno diverso da quello del piano → refused, stop
  create: create_table(schema, partizione, scadenza, descrizione, contrassegno), retry=None
          Conflict                           → refused, stop
  update con metadati da cambiare: update_table(campi cambiati + labels) con etag, retry=None
          PreconditionFailed, NotFound       → refused, stop
  update senza metadati da cambiare: get_table; etag diverso dal piano → refused, stop
  job: client.query(copia, job_config, job_id=<prefisso>_<uuid4>, retry=None, job_retry=None)
       job.result(max_results=0, retry=READ_RETRY, job_retry=None, timeout=MATERIALIZE_TIMEOUT)
          errore del job (error_result)      → failed; con bytesBilledLimitExceeded → cost
          altro errore, tempo scaduto, interruzione → uncertain: get_job una volta, found
  riuscito                                   → created / updated, righe, byte, job
stop                                         → MaterializeStoppedError o UncertainMaterializeError, con il resoconto
```

Configurazione del job:
- `destination`: la tabella o il decoratore del giorno;
- `write_disposition=WRITE_TRUNCATE`;
- `create_disposition=CREATE_NEVER`;
- `maximum_bytes_billed` uguale al tetto effettivo;
- `use_query_cache=False`;
- per lo storico, `schema_update_options=[ALLOW_FIELD_ADDITION]`;
- nessun dataset predefinito.

Dal job si leggono:
- le righe, con `total_rows` del risultato;
- i byte, con `total_bytes_billed`;
- l'identificativo.

Classificazione degli errori:

| Errore | Esito | Uscita |
|---|---|---|
| `Conflict` su `create_table`; `PreconditionFailed` o `NotFound` su `update_table`; `etag` o contrassegno della vista cambiati | `refused` | 9 |
| una risposta da 400 a 499 (escluso 408) a `create_table`, `update_table` o all'invio del job | `failed` | 5 |
| il job è finito con un errore (`job.error_result`), cioè i dati non sono cambiati | `failed` | 5, o 6 se il motivo è il tetto |
| `AuthenticationError`, `BigQueryError` dal rinnovo del token, prima dell'invio | `not_attempted` / `failed` | 4 / 5 |
| tutto il resto: rete, 408, 5xx, risposta illeggibile, tempo dell'attesa scaduto, interruzione durante una scrittura o l'attesa | `uncertain` | 10 |

I primi casi passano da `write_failure`, esteso con il tipo di oggetto. "Il job è finito con un errore" si capisce dal job: `done()` con `error_result`, già nella risposta di `result`.

Una `create_table` riuscita seguita da un job fallito lascia una tabella vuota e contrassegnata. È voluto: un nuovo lancio la trova "da aggiornare".

Dopo un esito incerto, `get_job(job_id, retry=READ_RETRY)` dà `found`:
- `succeeded`: `DONE` senza errore;
- `failed`: `DONE` con errore;
- `running`: `PENDING` o `RUNNING`;
- `unknown`: `NotFound` o un altro errore.

Se l'esito incerto riguarda `create_table` o `update_table`, `found` vale `unknown`: lì non c'è un job da rileggere, e la spec non chiede di rileggere la tabella. Il motivo lo dice.

`KeyboardInterrupt` durante una scrittura o l'attesa dà un esito incerto. Tra una tabella e l'altra dà `stopped="interrupted"` (uscita 1). In tutti e due i casi c'è il resoconto.

### CLI

```text
check: tables.check_tables → tabella o JSON; 7 se una non è valida
materialize:
  --yes con --dry-run                         → 2
  né --yes né --dry-run, e JSON o senza terminale → 2, prima di risolvere il profilo
  plan_tables
  piano non eseguibile                        → piano, 7, poi 9, poi 6
  --dry-run                                   → piano, 0
  nessuna dichiarazione                       → lo dice, 0
  senza --yes                                 → piano, _common.confirm(domanda)
  materialize_tables                          → resoconto, codice
```

Il codice dopo le scritture si calcola in una sola funzione, `_materialize_code`. Prevale il primo di: 10, 4, 5, 6, 9, 1. È l'ordine della spec (10, 5, 6, 9) con la sessione e l'interruzione dove le mette `views deploy`.

## Interfaccia

```text
pynteracta-dtm tables check [NAMES]...
pynteracta-dtm tables materialize [NAMES]... [--dry-run] [--yes]
```

| Parte | Contenuto in tabella |
|---|---|
| `check` | Table, Outcome, Estimate, Limit, Reason; avvisi su standard error |
| Piano | `#`, Table, Source, Mode, Action, Day, Estimate, Limit, Reason; poi colonne cambiate e cambiamenti di metadati per tabella |
| Resoconto | `#`, Table, Outcome, Day, Rows, Billed, Job, Reason |

- La domanda conta le tabelle da creare e da aggiornare, per esempio: `Materialize 3 tables in dataset 'example_custom' (1 new, 2 updated)?`.
- Azioni ed esiti si scrivono in parole, mai solo con il colore. Byte in forma leggibile, come in `views check`.
- Per un permesso negato il messaggio dice che servono, nel dataset personalizzato, i permessi di creare e aggiornare tabelle e di eseguire job di query.
- Dopo un'uscita 10 il messaggio invita a guardare il job e la tabella prima di rilanciare.

Superficie pubblica della libreria:

```python
tables.check_tables(resolved, names=()) -> list[TableCheck]
materialize.plan_tables(resolved, names=(), *, now=None) -> MaterializePlan
materialize.materialize_tables(resolved, plan) -> MaterializeReport
```

## Configurazione

Lo strumento non ha variabili nuove. `MATERIALIZE_TIMEOUT` è una costante di `_bigquery.py`, 30 minuti, che limita l'attesa di un job.

Il test di integrazione riusa `DTM_IT_ALLOW_WRITES` e `DTM_IT_CUSTOM_DATASET` della spec 07.

## Sicurezza e dati personali

- **RNF-004**:
  - `create_table`, `update_table` e la query con destinazione compaiono solo in tre funzioni private di `materialize.py`. Ricevono il dataset dal profilo, e nome e copia dalla dichiarazione tramite il piano.
  - La copia è generata, non letta da un file.
  - `CREATE_NEVER` impedisce al job di creare tabelle.
  - Il test di isolamento ammette i metodi di scrittura solo in `deploy.py` e in `materialize.py`, e controlla che nessun job abbia una destinazione fuori dal dataset personalizzato o diversa da una tabella dichiarata.
  - Nessun metodo di eliminazione.
- **RNF-005**: `retry=None` e `job_retry=None` in ogni invio e nell'attesa; `job_id` scelto prima dell'invio. Le sole riletture (`get_table` della vista d'origine, `get_job`) usano `READ_RETRY`.
- **RNF-006**: ogni prova a secco e ogni job porta il tetto effettivo, il minore tra profilo e dichiarazione.
- **RNF-001, RNF-007**:
  - eventi `tables.checked` (conteggi), `tables.planned` (conteggi), `tables.write` e `tables.materialized` (conteggi e motivo dello stop);
  - `tables.write` riporta dataset, tabella, azione, giorno, esito, job, righe e byte, uno per tabella scritta;
  - mai SQL, descrizioni, nomi di colonne, valori o motivi di BigQuery.
- **RNF-003**: valori `example_*`.
- **RNF-009**: il client finto accetta solo le scritture ammesse; la guardia di rete resta attiva.
- **Test di integrazione**:
  - crea una vista `zz_pynteracta_dtm_test_<casuale>_source`, che produce righe finte con `UNNEST` di letterali, e due tabelle con lo stesso prefisso;
  - prima di scrivere, si ferma se un nome esiste già;
  - la pulizia sta in un `finally` ed elimina solo i nomi creati in quella esecuzione.

## Test di caratterizzazione

| Codice esistente | Comportamento da fissare | Test previsto |
|---|---|---|
| `_bigquery.write_failure` | testi e classi per le viste | già fissati da `test_deploy_failures.py` e `test_bigquery_errors.py`: restano verdi senza modifiche dopo l'aggiunta del tipo di oggetto |
| `cli/views.py`, conferma e terminale | domanda, risposte, assenza di terminale | già fissati da `test_deploy_cli.py`; cambia solo il punto in cui `conftest.run` sostituisce il terminale, nello stesso task dello spostamento |
| `content.init_content` | voci create e saltate, errori | già fissati da `test_content_init.py`; si aggiorna il solo elenco atteso con `tables/` |
| `deploy.ColumnChanges` | nome e campi pubblici | già fissati da `test_deploy_library.py`, che lo importa da `deploy` |
| `bigquery_fakes.py` | catalogo, lettura, viste e pubblicazione | la suite esistente, verde senza modifiche |

## Strategia di test

| Criterio | Test previsto | Tipo |
|---|---|---|
| 08-C01 | `test_materialize_write.py`: `create_table` con descrizione, contrassegno, schema e senza partizione; poi un job con destinazione la tabella, `WRITE_TRUNCATE`, `CREATE_NEVER` e tetto effettivo; esito "creata", 0 | unitario |
| 08-C02 | `test_materialize_write.py`: seconda esecuzione senza `create_table`, job sulla tabella intera; etichetta altrui intatta; schema cambiato → avviso nel piano, nessun rifiuto; nessuna eliminazione | unitario |
| 08-C03 | `test_materialize_history.py`: partizione su `snapshot_date` e su una `date_column` dichiarata; destinazione `tabella$AAAAMMGG`; orologio alle 23:30 UTC con `Europe/Rome` e con UTC; giorno del cambio dell'ora legale | unitario |
| 08-C04 | `test_materialize_history.py`: client finto con le partizioni D-1 e D; rilancio in D → D sostituita, D-1 intatta, nessun duplicato; in D+1 → nuova partizione; nessuna opzione `--date` in `--help` | unitario |
| 08-C05 | `test_materialize_history.py`: colonna aggiunta → avviso e `ALLOW_FIELD_ADDITION`; tolta, tipo cambiato, annidata → 9 senza scritture; ordine e maiuscole → nessun avviso | unitario |
| 08-C06 | `test_materialize_history.py`: `expiration_ms` a 30 giorni alla creazione; 60 → `update_table` con `time_partitioning` e cambiamento nel piano; tolta → scadenza tolta; nessuna eliminazione | unitario |
| 08-C07 | `test_tables_declarations.py` (parametrizzato su ogni caso di non validità, motivo atteso) e `test_tables_check.py` (stessi casi → 7 in `check` e in `materialize`, nessuna scrittura; le valide restano valide; file non `.toml` e sottocartelle ignorati) | unitario |
| 08-C08 | `test_materialize_plan.py`: nome occupato da una tabella senza contrassegno, da una con contrassegno illeggibile, da una vista, da una vista materializzata → 9 senza scritture, motivo "conflict"; nessuna opzione `--adopt` | unitario |
| 08-C09 | `test_materialize_plan.py`: contrassegno `replace` con dichiarazione `history`, e il contrario, colonna data diversa → 9; `source`, `timezone`, `description` cambiati → `changes` nel piano, `update_table` con descrizione; descrizione tolta | unitario |
| 08-C10 | `test_materialize_plan.py`: origine non pubblicata, diversa nel SQL o nella descrizione, senza contrassegno, modificata a mano → 9, motivo con `views diff` e `views deploy` | unitario |
| 08-C11 | `test_tables_check.py` e `test_materialize_plan.py`: stima oltre il tetto → avviso e 0 in `check`, 6 in `materialize` senza scritture; tetto dichiarato più basso nel job e nella prova; più alto → avviso e tetto del profilo; job fermato con `bytesBilledLimitExceeded` → "fallita", 6 | unitario |
| 08-C12 | `test_materialize_plan.py`: combinazioni di non valida, rifiutata e oltre il tetto → 7, 9, 6 e tutti i problemi elencati; con i nomi delle sole tabelle a posto → scritte | unitario |
| 08-C13 | `test_materialize_cli.py`: terminale simulato con sì, no, invio, fine dell'input, interruzione; senza terminale e con JSON → 2 e nessun client costruito; `--dry-run` nei quattro esiti senza scritture; con `--yes` → 2; `tables/` assente o vuota → 0 senza domanda | unitario |
| 08-C14 | `test_materialize_failures.py`: `BadRequest` e `Forbidden` sulla seconda di tre, alla creazione e all'invio del job; job finito con errore → una richiesta, terza "non tentata", 5; rilancio → nessun duplicato nella prima | unitario |
| 08-C15 | `test_materialize_failures.py`: parametrizzato su errore di rete all'invio e nell'attesa, 500, 503, 408, risposta illeggibile, tempo dell'attesa scaduto, interruzione; `get_job` che dà riuscito, fallito, in corso, `NotFound` ed errore → un solo invio, `found` atteso, 10. Un test con il client vero e un trasporto finto conta le richieste `jobs.insert` e verifica che `job_retry` non rilanci | unitario |
| 08-C16 | `test_materialize_failures.py`: oggetto comparso prima di `create_table` (`Conflict`), `etag` cambiato, contrassegno tolto, vista d'origine cambiata dopo il piano → 9 con il resoconto, nessun job; piano alle 23:59, scrittura dopo mezzanotte → decoratore del giorno del piano | unitario |
| 08-C17 | `test_materialize_isolation.py`: su ogni scenario, scritture solo nel dataset personalizzato, su tabelle dichiarate, con copia generata e tetto; nessuna eliminazione; `check` e `--dry-run` senza scritture; metodi di scrittura nominati solo in `deploy.py` e `materialize.py` (aggiornando `test_deploy_isolation.py`) | unitario |
| 08-C18 | `test_materialize_secrets.py`: log `DEBUG` con segnaposto in SQL, descrizioni, colonne, valori e motivi, nei casi riusciti e falliti; evento `tables.write` con i campi attesi | unitario |
| 08-C19 | `test_materialize_library.py`: un solo oggetto JSON per `check`, piano, resoconto e interruzione, con le chiavi esatte e le date ISO | unitario |
| 08-C20 | `test_materialize_library.py`: le tre funzioni da Python uguali alla CLI, niente su standard output; piano non eseguibile o di un altro dataset → errore senza richieste; eccezioni con il resoconto, quella incerta distinta | unitario |
| 08-C21 | `test_materialize_cli.py`: campi mancanti → 3; sessione assente → 4; errore nel piano o in `check` → 5 senza scritture; nome senza dichiarazione → 2; sessione scaduta alla seconda tabella → 4 con il resoconto; permesso negato → messaggio | unitario |
| 08-C22 | `test_content_init.py`: `tables/` in cartella nuova e in una con `views/` già presente; saltata se c'è; `tables` file → 3; sezione della traccia | unitario |
| 08-C23 | `test_guide.py`, `test_docs_site.py`: comandi, chiavi, modi, conservazione, opzioni, codici, regola su `--yes`; pagina nella navigazione; costruzione rigorosa | unitario |
| 08-C24 | `test_materialize_isolation.py`: guardia di rete, valori finti nei file della spec; il test dal vivo salta senza la sua variabile | unitario |

Fuori dal giro normale, `tests/integration/test_materialize_live.py` prova le scritture come dice la sezione "Verifica manuale" della spec.

## Scelte tecniche

| Scelta | Alternative scartate | Motivo |
|---|---|---|
| `create_table` esplicita, poi job con `WRITE_TRUNCATE` e `CREATE_NEVER` | Job con `CREATE_IF_NEEDED`; CTAS o DML | Scelta del maintainer: nessun SQL di scrittura, sostituzione atomica, il job non crea mai una tabella non contrassegnata |
| Storico sul decoratore di partizione `tabella$AAAAMMGG` | `DELETE` più `INSERT` del giorno | Atomico e rilanciabile; senza SQL di scrittura |
| Attesa del job con tetto fisso (30 minuti), poi esito incerto | Senza limite; tetto nel profilo | Scelta del maintainer: un timer non resta appeso; il profilo non cambia |
| `job_id` scelto prima dell'invio, `retry=None`, `job_retry=None` anche in `result` | Identificativo dato da BigQuery | Dopo una risposta persa il job si rilegge; la libreria altrimenti rilancerebbe la query |
| `tables.py` in sola lettura, `materialize.py` che scrive, comune in `_tables.py` | Un solo modulo | Scelta del maintainer, come `views` e `deploy` |
| Contrassegno `t1-<modo>-<origine>-<fuso>` | Impronta unica della dichiarazione; etichette separate | Dice il modo e quale parte è cambiata, senza rivelare nomi, in un'etichetta sola |
| Controllo delle dichiarazioni scritto a mano | Modello `pydantic` | Messaggi che nominano la chiave come nelle intestazioni delle viste; `tomllib` basta |
| `tzdata` sempre | Solo su Windows; nessuna | Scelta del maintainer: stesso database dei fusi ovunque |
| Conferma e terminale spostati in `cli/_common.py` | Copia in `cli/tables.py` | Una sola regola per le due conferme |
| Prima di ogni job, verifica di tabella (`etag`) e vista d'origine | Nessuna verifica; solo `update_table` | La spec chiede il rifiuto se qualcosa cambia dopo il piano |
| `ColumnChanges` spostato in `_views.py` e riesportato | Un tipo nuovo per le tabelle | Stesso confronto, stesse chiavi JSON |

## Rischi

- **Intervallo tra la verifica dell'`etag` e il job**: una modifica lì non si vede. È coperto in parte da `CREATE_NEVER`, perché il job fallisce se la tabella è stata eliminata. Le altre modifiche in quell'intervallo sono possibili. Il resoconto dice ciò che è stato scritto.
- **Scadenza predefinita del dataset**: se il dataset personalizzato ha una scadenza predefinita delle tabelle o delle partizioni, BigQuery la applica alla creazione. Senza `retention_days` lo storico scadrebbe lo stesso, contro quanto dice la spec. Il test dal vivo controlla la tabella creata e `docs/tables.md` lo segnala. Non si corregge da sé: sarebbe una regola dell'ente. Dopo la review del codice, la scadenza predefinita delle partizioni si legge dal dataset (`get_dataset`, una lettura) e vale come quella attesa per uno storico senza `retention_days`: il piano non la segnala come cambiamento e l'aggiornamento non la toglie.
- **`WRITE_TRUNCATE` e i metadati**: non è chiaro se conservi descrizione, etichette e permessi della tabella in `replace`. La documentazione lo lascia intendere per i metadati della tabella. Lo verifica il test dal vivo; se non li conserva, si ferma il lavoro e si torna alla spec.
- **Togliere la scadenza delle partizioni**: aggiornando `time_partitioning` con `expiration_ms=None` potrebbe non bastare. Lo verifica il test dal vivo; in alternativa si invia la scadenza esplicitamente nulla nel corpo.
- **Righe scritte nello storico**: `total_rows` potrebbe dare le righe della tabella intera invece che della copia. Lo verifica il test dal vivo; in caso contrario si leggono dalle statistiche del job.
- **Rilassamento delle colonne** (`REQUIRED` → `NULLABLE`): la spec non lo prevede, e BigQuery può rifiutare il job → `failed` (5), con il motivo; un nuovo lancio non scrive nulla di parziale.
- **Job lunghi**: oltre i 30 minuti l'esito è incerto anche se il job finirà bene. Il resoconto dice `running` e il messaggio lo spiega; rilanciare dopo non duplica.
