# Piano 10 – Letture tipizzate: i task

Stato: approvato
Spec: [spec.md](spec.md)

## Panoramica

Arriva un modulo pubblico, `pynteracta_dtm.tasks`, con il modello `Task`, il filtro `TaskFilter`
e le funzioni `list_tasks`, `iter_tasks`, `get_task` ed `export_tasks`. La parte che servirà anche
alle letture tipizzate successive (post, storico degli stati) sta in un modulo privato,
`_typed_views.py`:

- descrizione delle viste e delle colonne attese;
- campi nascosti da `hidden_columns`;
- controllo degli schemi dai metadati;
- conversione delle righe in modelli senza riportare valori negli errori;
- fuso di visualizzazione.

I comandi `tasks list` e `tasks get` stanno in `cli/tasks.py`.

Quasi tutto si riusa dalla spec 05:

- **Query**: prova a secco, tetto, job senza destinazione, ritentativi e traduzione degli errori di `reading`. Ci sono due aggiunte senza cambio di comportamento: i parametri della query arrivano fino al job, e `QueryPages` si riusa per le pagine.
- **Export**: gli scrittori e la scrittura atomica di `export` e `_files`. L'aggiunta è un fuso facoltativo per le colonne `TIMESTAMP` del Parquet.
- **CLI**: `rows_shown`, l'avviso di troncamento e le opzioni `--export` di `cli/reading.py`.

Nessuna dipendenza nuova: `pydantic` e `tzdata` ci sono già. Il fuso della macchina si ottiene con `datetime.astimezone()` senza argomenti.

## Moduli e file

| File | Nuovo o modificato | Responsabilità |
|---|---|---|
| `src/pynteracta_dtm/_typed_views.py` | nuovo, privato | `SourceColumn` (vista, colonna, tipo atteso, campo, obbligatoria, gruppo di join); `hidden_fields(columns, hidden_columns)`; `check_schemas(client, target, views)` → `ViewSchemaError` con tutte le colonne in difetto; `to_models(model, rows, required)` che converte le righe e traduce `ValidationError` senza valori; `display_zone(name)` e `in_zone(value, zone)`; `export_schema(model, fields)` con i `SchemaField` sintetici per l'export |
| `src/pynteracta_dtm/tasks.py` | nuovo, pubblico | `Task`, `TaskState`, `TaskFilter`, `TaskList`, `TaskPages`; `list_tasks`, `iter_tasks`, `get_task`, `export_tasks`; colonne delle quattro viste; costruzione del SQL e dei parametri; log `tasks.*`; `__all__` |
| `src/pynteracta_dtm/reading.py` | modificato | `_Target.config`, `_dry_run`, `_start` e `_run` accettano `parameters` (vuoti di norma) e li mettono in `query_parameters` della prova a secco e del job; nessun cambio per `query`, `preview` ed export |
| `src/pynteracta_dtm/export.py` | modificato | `write_pages(..., *, timezone=None)`: lo passa allo scrittore Parquet, che lo usa per le colonne `TIMESTAMP` (predefinito `UTC`, com'è oggi); gli altri scrittori non cambiano |
| `src/pynteracta_dtm/exceptions.py` | modificato | `ViewSchemaError` (vista, colonna, atteso, trovato; uscita 7), `TaskNotFoundError` (uscita 1), `TaskFilterError` (uso, 2), `HiddenFieldsError` (uso, 2) |
| `src/pynteracta_dtm/cli/tasks.py` | nuovo | gruppo `tasks` con `list` e `get`; opzioni dei filtri, `--names`, `--timezone`, `--max-rows`, `--export`, `--export-format`; tabella e JSON nel fuso scelto; `task_errors()` |
| `src/pynteracta_dtm/cli/_common.py` | modificato | `EXIT_INVALID_VIEWS` commentato anche per `tasks` |
| `src/pynteracta_dtm/cli/__init__.py` | modificato | registra il gruppo `tasks` |
| `src/pynteracta_dtm/resources/guide.md` | modificato | sezione "Tasks", regola su `--names`, codici 1 e 7 nella tabella |
| `tests/unit/tasks_helpers.py` | nuovo | viste finte con gli schemi attesi (nomi reali, ADR 0002), righe finte, risultati programmati, profilo con `hidden_columns` |
| `tests/unit/conftest.py` | modificato | fixture `tasks_bigquery` sulla modalità `reads` del client finto, con le quattro viste nel dataset di lettura |
| `tests/unit/test_tasks_model.py` | nuovo | modello, filtro, conversione delle righe, valori vuoti |
| `tests/unit/test_tasks_query.py` | nuovo | SQL, parametri, join, campi nascosti, controllo degli schemi |
| `tests/unit/test_tasks_cli.py` | nuovo | `list` e `get`: uscita, filtri, fuso, righe, export, codici |
| `tests/unit/test_tasks_library.py`, `test_tasks_secrets.py`, `test_tasks_isolation.py` | nuovo | interfaccia pubblica ed eccezioni; log senza valori; rete, scritture e valori finti |
| `tests/unit/test_reading_query.py`, `test_export_formats.py` | modificato | test di caratterizzazione (sotto) |
| `tests/unit/test_guide.py`, `test_docs_site.py` | modificato | gruppo `tasks` tra i comandi della guida; pagine nuove; modulo `tasks` nel riferimento API |
| `tests/integration/test_tasks_live.py` | nuovo | facoltativo, sola lettura: `list_tasks` con un filtro stretto e `get_task` su un progetto reale |
| `docs/tasks.md`, `docs/api/tasks.md` | nuovo | come nella spec |
| `mkdocs.yml`, `docs/index.md`, `README.md`, `docs/reading.md` | modificato | navigazione; superficie del pacchetto; rimando da `query` ai task |
| `specs/prd.md` | modificato | in chiusura: le precisazioni elencate nei "Requisiti nuovi" della spec, storia |

## Modello dati e migrazioni

Nessuna modifica al profilo né migrazioni. Tipi nuovi, tutti pydantic v2 con
`ConfigDict(frozen=True, extra="forbid")`:

| Tipo | Campi |
|---|---|
| `TaskState` | `Literal["open", "done"]` |
| `Task` | i diciassette campi della spec, nell'ordine della sua tabella. `task_id` e `post_id` sono `int \| None` solo perché un campo nascosto è vuoto: la conversione li pretende quando sono letti. Date `datetime \| None` con fuso. `deleted: bool \| None`; `state: TaskState \| None`. Validatori `mode="before"`: data senza fuso → UTC; `deleted` da 0/1. `state` si ricava da `completed_at` con un `model_validator`, salvo quando `completed_at` è nascosto (allora resta `None`) |
| `TaskFilter` | `state: Literal["open", "done", "all"] = "all"`; `community_ids`, `assignee_user_ids`, `assignee_group_ids`, `post_ids: tuple[int, ...] = ()` senza doppioni; `due_from`, `due_to`, `modified_since: datetime \| None` con fuso obbligatorio (una data senza fuso è un errore); `include_deleted: bool = False`; controllo `due_from <= due_to`. Una `ValidationError` diventa `TaskFilterError`, senza valori |
| `TaskList` | `tasks: tuple[Task, ...]`, `total_rows: int \| None`, `truncated: bool`, `hidden_fields: tuple[str, ...]` (nascosti o senza nomi), `job_id`, `bytes_processed`, `bytes_billed` |
| `TaskPages` | come `reading.QueryPages`: iterabile di `list[Task]`, `close()`, una volta sola; ha anche `hidden_fields` |

Colonne attese, in `tasks.py` come tuple di `SourceColumn`:

| Vista | Alias | Colonna → campo | Tipo | Join |
|---|---|---|---|---|
| `FACT_TASK` | `t` | `ID_TASK`→`task_id`, `ID_POST`→`post_id` (obbligatorie); `NOME_TASK`→`title`; `DATA_EVSIONE`→`completed_at`; `DATA_ASSEGNAZIONE`→`due_at`; `ULTIMA_MODIFICA`→`modified_at`; `CANCELLATO`→`deleted`; `TYPE_ID`→`type_id`; `ID_USER`→`assignee_user_id`; `ID_GROUP`→`assignee_group_id` | `INTEGER`, `STRING`, `DATETIME` come in schema | base |
| `DATAMART_STATI_ACTUAL_CORE` | `s` | `ID_POST` (chiave), `ID_COMMUNITY`→`community_id`, `NOME_COMMUNITY`→`community_name` | `INTEGER`, `STRING` | `community` |
| `DIM_UTENTE` | `u` | `ID_UTENTE` (chiave), `NOME_UTENTE`, `COGNOME_UTENTE`, `EMAIL` → campi dei nomi | `INTEGER`, `STRING` | `names` |
| `DIM_GROUP` | `g` | `ID_GROUP` (chiave), `NOME_GROUP`→`assignee_group_name` | `INTEGER`, `STRING` | `names` |

I tipi si confrontano dopo la normalizzazione dei sinonimi legacy di BigQuery (`INT64`→`INTEGER`).
Le colonne chiave delle join si controllano sempre quando la vista si unisce, anche se nessun
campo ne viene.

## Flussi

### Lettura: `list_tasks(resolved, task_filter=TaskFilter(), *, names=False, limit=None)`

1. `reading._target(resolved)`, che dà 3 per `project` o `read_dataset` mancanti, senza rete.
2. Campi letti: tutti, meno i campi dei nomi senza `names`, meno i nascosti. Un campo è nascosto se `hidden_columns`, confrontato con `casefold()`, contiene il nome del campo o quello della sua colonna. Nessun campo letto → `HiddenFieldsError`, senza rete.
3. Join necessarie:
   - `community` se si legge un suo campo o se il filtro ha `community_ids`;
   - `names` per `DIM_UTENTE` o `DIM_GROUP` se si legge un loro campo.
4. Client (`auth.bigquery_client`). `check_schemas` chiama `get_table` sulle viste necessarie, con `READ_RETRY`:
   - vista assente o negata → `BigQueryError` (5);
   - colonne mancanti o di tipo diverso, tra quelle lette, le chiavi e le colonne dei filtri → `ViewSchemaError` (7) con l'elenco completo, senza query.
5. SQL costruito dallo strumento, con nomi qualificati come `reading._view_sql` (`_sql.quote_identifier`):
   - colonne con alias uguali ai campi; `LEFT JOIN` per le viste unite;
   - `WHERE` con le condizioni del filtro; `ORDER BY t.ID_TASK`;
   - parametri `ScalarQueryParameter` e `ArrayQueryParameter` (`IN UNNEST(@community_ids)`). Le date diventano `DATETIME` UTC senza fuso, perché la vista è in UTC;
   - i cancellati sono esclusi con `(t.CANCELLATO IS NULL OR t.CANCELLATO != 1)`;
   - lo stato è `t.DATA_EVSIONE IS NULL` (open) o `IS NOT NULL` (done).

   Il SQL non contiene mai valori.
6. `reading._run(client, sql, target, limit, user_sql=False, parameters=...)`: prova a secco che deve dire `SELECT`, stima confrontata con il tetto (6), job con il tetto e il dataset di lettura.
7. `to_models(Task, rows, required={"task_id", "post_id"} letti)`:
   - un obbligatorio vuoto, o una `ValidationError`, → `ViewSchemaError` (7). Il messaggio nomina vista, colonna e problema, mai il valore (`ValidationError` riporta l'input: si usano solo `loc` e `type`);
   - i campi non letti restano `None`.
8. Log `tasks.listed` con id del job, byte, righe, totale e nomi dei filtri usati; poi `client.close()` in `finally`.

`iter_tasks` fa i passi 1–6 come `reading.iter_query`, con `job.result()` senza limite, e
restituisce `TaskPages` sopra `QueryPages`, che converte pagina per pagina.

`get_task(resolved, task_id, *, names=False)` usa lo stesso giro con
`WHERE t.ID_TASK = @task_id` e senza il filtro dei cancellati. Zero righe → `TaskNotFoundError`;
due righe → `ViewSchemaError` (la vista non ha più una riga per task).

`export_tasks(resolved, path, fmt=None, task_filter=..., *, names=False, timezone=None)` fa questo:

1. `export.export_format` e `require_format_library` prima di ogni richiesta.
2. Apre `_files.atomic(path)`, poi `iter_tasks`.
3. `export.write_pages(..., timezone=zona)`, con lo schema sintetico dei campi letti:
   - `INTEGER`, `STRING`, `BOOLEAN`, `TIMESTAMP`;
   - `state` come `STRING`;
   - le righe dai modelli con `model_dump()`, date convertite con `in_zone` nel fuso dato o in UTC.
4. Restituisce il numero di task scritti.

### CLI

- `tasks list`:
  1. convalida le opzioni e costruisce il `TaskFilter`. Le date si leggono con `date.fromisoformat` o `datetime.fromisoformat`; senza fuso valgono nel fuso di visualizzazione; un giorno in `--due-to` diventa la fine di quel giorno;
  2. con `--export`: `export_tasks` e riepilogo `Wrote N rows to PATH (fmt)`, come `cli/reading._write`;
  3. senza: `list_tasks(limit=rows_shown(...))`, poi stampa come `cli/reading.print_result`, con le date convertite con `in_zone` nel fuso di `--timezone` o della macchina. JSON con `export.json_value` e avviso di troncamento con il suggerimento di `--export`.
- `tasks get ID`: `get_task`, poi una tabella `Field`/`Value` o un oggetto JSON.
- `task_errors(state)`, sopra `read_errors`:
  - `ViewSchemaError` → 7;
  - `TaskNotFoundError` → 1 con `task ID not found`;
  - `TaskFilterError` e `HiddenFieldsError` → 2.

  Un `--timezone` sconosciuto è un `typer.BadParameter` (2), controllato prima del profilo.

## Interfaccia

Comandi e messaggi in inglese:

```text
pynteracta-dtm tasks list [--state open|done|all] [--community ID]... [--assignee-user ID]...
    [--assignee-group ID]... [--post ID]... [--due-from DATE] [--due-to DATE]
    [--modified-since DATE] [--include-deleted] [--names] [--timezone NAME] [--max-rows N]
    [--export PATH] [--export-format FMT]
pynteracta-dtm tasks get ID [--names] [--timezone NAME]
```

Messaggi nuovi:

- `the view 'FACT_TASK' does not have the expected schema: column 'DATA_EVSIONE' missing (expected DATETIME); …`
- `task 42 not found`
- `all the task fields are hidden by hidden_columns`
- `invalid filter: --due-from is after --due-to`

L'aiuto del gruppo dice che i nomi arrivano solo con `--names`.

## Configurazione

Nessuna variabile o campo nuovo. Viste e colonne sono costanti di `tasks.py`; il dataset è
`read_dataset`. Il fuso di visualizzazione viene da `--timezone` o dalla macchina.

## Sicurezza e dati personali

- **RNF-004**: solo `get_table`, prove a secco e job di query senza destinazione. `test_tasks_isolation.py` controlla `forbidden` vuoto, l'assenza di `destination` e `maximum_bytes_billed` su ogni job.
- **RNF-006**: tetto su prova a secco e job, come la spec 05.
- **RNF-007 e RNF-001**: il SQL non contiene valori (parametri). I log hanno solo id, byte, conteggi e nomi dei filtri. `ViewSchemaError` e `TaskFilterError` sono costruiti senza l'input di pydantic.
- **RNF-008**:
  - senza `--names` le viste di utenti e gruppi non si leggono;
  - i campi nascosti non si selezionano;
  - `max_rows` vale a video e solo al ribasso (ADR 0001);
  - l'export, come `query --export`, scrive tutte le righe ma rispetta i nascosti.
- **RNF-003**: test e documenti usano i nomi reali di viste e colonne (ADR 0002) con progetti, dataset e valori finti.

## Test di caratterizzazione

| Codice esistente | Comportamento da fissare | Test previsto |
|---|---|---|
| `reading._start`/`_run`/`_dry_run` con i parametri nuovi | prova a secco e job di `query` e `preview` senza `query_parameters`, con tetto e dataset predefinito come oggi | **nuovo**, in `test_reading_query.py`: `query_parameters` vuoto nella configurazione di prova a secco e job; scritto e verde prima della modifica |
| `export.write_pages` con `timezone` | Parquet con `TIMESTAMP` a `tz="UTC"`, CSV/JSON/YAML invariati | già fissati da `test_export_formats.py` (05-C10, 05-C11), che restano senza modifiche; si aggiunge un test della nuova opzione nel task dell'export |
| `reading.QueryPages` riusata da `TaskPages` | chiusura del client, evento `reading.query_done` | già fissati da `test_reading_library.py` (05-C15, 09) |
| `cli/_common.read_errors` | codici 2–6 | già fissati dalla suite della spec 05; `task_errors` lo avvolge senza cambiarlo |
| `resources/guide.md` | sezioni e comandi citati | già fissati da `test_guide.py`; si aggiunge `tasks` a `GROUPS` |

## Strategia di test

| Criterio | Test previsto | Tipo |
|---|---|---|
| 10-C01 | `test_tasks_cli.py` e `test_tasks_query.py`:<br>• chiamate nell'ordine `get_table` ×2, prova a secco, job;<br>• job con `maximum_bytes_billed`, `default_dataset` di lettura, senza `destination`;<br>• JSON con le chiavi senza nomi, ordine per `task_id`, `due_at` dalla colonna della scadenza, `state` e `deleted` attesi;<br>• zero righe → `[]` e 0 | unitario |
| 10-C02 | `test_tasks_query.py`, parametrizzato su ogni filtro:<br>• condizione attesa nel SQL e valori solo in `query_parameters`;<br>• ripetuti → un solo parametro array;<br>• combinazioni con `AND`;<br>• cancellati esclusi di norma e inclusi con `include_deleted`, righe con `CANCELLATO` 0, 1 e `NULL` | unitario |
| 10-C03 | `test_tasks_cli.py` e `test_tasks_model.py`:<br>• giorno e istante senza fuso con `--timezone Europe/Rome` e con il fuso della macchina forzato (`TZ` e `time.tzset`) → parametri UTC attesi;<br>• `--due-to` giorno → fine del giorno;<br>• data illeggibile, intervallo rovesciato, id non intero, fuso sconosciuto → 2 senza client | unitario |
| 10-C04 | `test_tasks_query.py`: senza `names` il SQL non nomina `DIM_UTENTE`/`DIM_GROUP` e nessuna `get_table` le legge; con `names` `LEFT JOIN` per id e i quattro campi; `test_tasks_cli.py` con `--names` | unitario |
| 10-C05 | `test_tasks_query.py` e `test_tasks_cli.py`, parametrizzati su nome del campo e della colonna, in maiuscole e minuscole:<br>• colonna assente dal SQL e campo assente da tabella, JSON, CSV e `get`;<br>• tutti i campi di `DIM_UTENTE` nascosti → nessuna join;<br>• filtro su `community_id` nascosto applicato;<br>• tutti nascosti → 2 senza client;<br>• `hidden_fields` del risultato | unitario |
| 10-C06 | `test_tasks_query.py`:<br>• colonna mancante, tipo diverso (anche `DATETIME`→`TIMESTAMP`), più colonne in difetto → 7, messaggio con vista, colonna, tipi, nessuna prova a secco;<br>• colonna in più → 0;<br>• colonna nascosta mancante → 0;<br>• vista assente → 5;<br>• riga senza `task_id` o `post_id` → 7, valore assente dal messaggio | unitario |
| 10-C07 | `test_tasks_cli.py`: più righe di `max_rows` → `max_results` del job uguale al tetto, avviso con mostrate e totali e `--export`, JSON valido; `--max-rows` più basso e più alto | unitario |
| 10-C08 | `test_tasks_cli.py`, parametrizzato sui quattro formati:<br>• tutte le righe oltre `max_rows`, colonne con i nomi dei campi, standard output vuoto, riepilogo su stderr;<br>• Parquet riletto con `int64`, `string`, `bool`, `timestamp[us, tz=UTC]` anche vuoto;<br>• `no_extra` → 3 senza client | unitario |
| 10-C09 | `test_tasks_model.py` e `test_tasks_cli.py`:<br>• `Task` con `tzinfo=UTC` uguale al valore della vista;<br>• a video con `--timezone` e con il fuso della macchina forzato, ISO con offset;<br>• export in UTC e, con `--timezone`, con l'offset e il `tz` del Parquet di quel fuso | unitario |
| 10-C10 | `test_tasks_model.py` e `test_tasks_query.py`: riga con tutti i facoltativi `NULL` e community assente → campi `None`, `null` in JSON, cella vuota in CSV, `state` "open"; `--community` → condizione che la esclude; nessun duplicato né riga persa nella conversione | unitario |
| 10-C11 | `test_tasks_cli.py` e `test_tasks_library.py`: `get` con una riga cancellata → tabella `Field`/`Value` e oggetto JSON; zero righe → 1 e `task 42 not found`, `TaskNotFoundError` da Python; SQL senza filtro dei cancellati; `--names`/`--timezone` | unitario |
| 10-C12 | `test_tasks_library.py`:<br>• `__all__` e nomi pubblici;<br>• `Task` immutabile, che rifiuta tipi sbagliati e campi in più;<br>• `TaskList` con totale, troncamento, nascosti, job e byte; senza limite tutte le righe;<br>• `iter_tasks` a pagine e `close()`;<br>• `capsys` vuoto e `stdin` non letto;<br>• `ViewSchemaError` e `TaskNotFoundError` derivate da `DtmError` e distinte, con gli attributi | unitario |
| 10-C13 | `test_tasks_cli.py`: campi del profilo mancanti → 3 senza client; sessione assente e `invalid_grant` → 4; `NotFound` di rete e `ServiceUnavailable` → 5; stima oltre il tetto e `bytesBilledLimitExceeded` → 6 senza o con job | unitario |
| 10-C14 | `test_tasks_secrets.py`: log `DEBUG` con titoli, nomi, email, id dei filtri e token riconoscibili, su riuscite, 7 e 5 → nessuno nei log, SQL assente; evento `tasks.listed` con id del job, byte, righe e nomi dei filtri | unitario |
| 10-C15 | `test_tasks_isolation.py`: guardia di rete attiva; `forbidden` vuoto su ogni scenario; i nomi delle viste nei test sono quelli reali e i valori sono finti (prefisso `example`) | unitario |
| 10-C16 | `test_guide.py`: sezione con `tasks list`, `tasks get` e la regola su `--names`; `test_docs_site.py`: pagine nella navigazione, modulo nel riferimento API, nessun id interno, build rigorosa | unitario |

Fuori dal giro normale, `tests/integration/test_tasks_live.py` legge con un filtro stretto (pochi
task modificati di recente) e un `get_task`, senza stampare valori: prova gli schemi reali e la
prova a secco, come dice la "Verifica manuale" della spec.

## Scelte tecniche

| Scelta | Alternative scartate | Motivo |
|---|---|---|
| `tasks.py` pubblico, `_typed_views.py` privato | Tutto in `tasks.py`; pacchetto `typed/` | Scelta del maintainer: la parte comune è pronta per post e storico senza livelli di import nuovi |
| Filtri in un modello `TaskFilter` | Parametri con nome | Scelta del maintainer: una convalida sola, condivisa da elenco, pagine ed export |
| SQL con alias uguali ai campi; derivati (UTC, `deleted`, `state`) nel modello | Tutto in SQL | Scelta del maintainer: query semplice, logica provata senza BigQuery |
| Parquet con il `tz` del fuso scelto, tramite `write_pages(timezone=…)` | Sempre UTC | Scelta del maintainer: `--timezone` vale anche per l'export, come dice la spec |
| Parametri della query fino a `reading._start` | Un secondo giro di job in `tasks.py` | Prova a secco, tetto, ritentativi ed errori restano in un posto solo |
| `TaskPages` sopra `QueryPages` | Un lettore di pagine nuovo | Chiusura del client e log già provati dalla spec 05 |
| Controllo degli schemi con `get_table` sullo stesso client, prima della prova a secco | `catalog.table_schema` | Quella apre un client per vista e chiede il nome solo come argomento; qui servono 2–4 viste in un giro |
| `task_id`/`post_id` facoltativi nel tipo, obbligatori nella conversione | Sempre obbligatori nel tipo | La spec vuole i campi nascosti vuoti anche per questi due; la regola "obbligatorio se letto" sta in `to_models` |
| Date dei filtri come `DATETIME` UTC senza fuso | `TIMESTAMP` con `DATETIME(...)` in SQL | La vista è in UTC: confronto diretto, nessuna funzione per riga |
| Fuso della macchina con `datetime.astimezone()` | Dipendenza `tzlocal` | Già nella libreria standard e corretto per l'ora legale istante per istante |
| `export_tasks` pubblico | Export solo nella CLI | RF-014: le stesse funzioni della CLI da Python |
| Quattro eccezioni nuove | Riusare `PreviewError` e `BigQueryError` | Testi e codici di uscita propri (1, 2, 7) e catturabili da Python |
| Fixture `tasks_bigquery` sulla modalità `reads` del client finto | Modalità nuova di `bigquery_fakes.py` | `get_table`, prova a secco, job, righe e configurazione registrata ci sono già |

## Rischi

- **Il client finto non esegue SQL.** I filtri si provano sul testo e sui parametri, non sulle righe. → Test sulle condizioni esatte; la prova a secco reale nel test dal vivo; esempi di SQL in `docs/tasks.md` costruiti dagli stessi frammenti.
- **Parametri `ARRAY<INT64>` con elenco vuoto.** Non devono comparire. → Un filtro vuoto non aggiunge né condizione né parametro; test dedicato.
- **`ValidationError` di pydantic riporta l'input.** → `to_models` costruisce il messaggio solo da `loc` e `type`; `test_tasks_secrets.py` lo prova con un valore riconoscibile.
- **Fuso della macchina nei test.** Varia con l'ambiente. → I test lo forzano con `TZ` e `time.tzset` (macOS e Linux); i casi indipendenti usano `--timezone`.
- **La vista degli stati cambia granularità** (più righe per post) e la `LEFT JOIN` duplica i task. → `get_task` lo vede come due righe (7). Per l'elenco si aggiunge un controllo sui `task_id` ripetuti nella conversione, con la stessa uscita 7, in test.
- **I sinonimi dei tipi di BigQuery** (`INT64`/`INTEGER`) cambiano con la versione della libreria. → Normalizzazione esplicita e test con tutti e due.
- **Colonne dei filtri nascoste.** Il controllo degli schemi deve guardarle lo stesso. → Le colonne dei filtri usati entrano nell'elenco da controllare.
