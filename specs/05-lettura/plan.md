# Piano 05 – Lettura del datamart

Stato: approvato
Spec: [spec.md](spec.md)

## Panoramica

La lettura vive in due moduli pubblici:

- `pynteracta_dtm.reading`: prova a secco, query e anteprima;
- `pynteracta_dtm.export`: formati e scrittura su file.

Il controllo locale del SQL sta nel modulo privato `_sql`, che usa `sqlglot` con il dialetto
`bigquery`. Silenzia il logger di `sqlglot`, perché i suoi avvisi riportano il testo SQL.

`reading` prende il client da `auth.bigquery_client` (spec 03) e la traduzione degli errori da
`_bigquery` (spec 04), che guadagna il riconoscimento del superamento del tetto ai byte. Una query
passa da quattro passi:

1. controllo locale;
2. prova a secco (`QueryJobConfig(dry_run=True)`), che deve dire `SELECT`;
3. confronto della stima con `max_bytes_billed`;
4. job con `maximum_bytes_billed` e `default_dataset` = dataset di lettura.

L'anteprima legge prima i metadati dell'oggetto:

- per una `TABLE`, `list_rows` con le sole colonne visibili, senza job;
- per ogni altro tipo, una query costruita dallo strumento (`SELECT * EXCEPT(…) … LIMIT n`) che
  passa dagli stessi quattro passi.

Le righe si leggono **a pagine**. A video si prendono solo le righe da mostrare. L'export di
`query` scrive pagina per pagina su un file temporaneo, poi lo sposta al suo posto: la memoria
resta costante. Gli scrittori dei quattro formati ricevono lo schema di BigQuery e una sequenza
di pagine, così lo stesso codice serve l'export di un risultato già in memoria (una pagina sola)
e quello in streaming della query. YAML e Parquet caricano `ruamel.yaml` e `pyarrow` solo quando
servono, dagli extra nuovi.

Il profilo guadagna `max_rows` e `hidden_columns`. La CLI aggiunge i comandi di primo livello
`query` e `preview`, con il codice di uscita 6. In chiusura si aggiornano PRD, `CLAUDE.md` (Stack)
e documentazione.

## Moduli e file

| File | Nuovo o modificato | Responsabilità |
|---|---|---|
| `pyproject.toml`, `uv.lock` | modificato | dipendenza `sqlglot>=30.40,<31`; extra `yaml = ["ruamel.yaml>=0.19"]`, `parquet = ["pyarrow>=26"]`, `export` con tutti e due; `pyarrow` e `ruamel.yaml` anche nel gruppo `dev`, per i test |
| `src/pynteracta_dtm/config.py` | modificato | campi `max_rows: int = 100` (> 0, stesso validatore intero di `max_bytes_billed`) e `hidden_columns: tuple[str, ...] = ()` (validatore `before`: testo separato da virgole o elenco; nomi ripuliti dagli spazi, vuoti scartati, doppioni tolti senza distinguere maiuscole e minuscole); docstring di `Profile`. In `resolve_profile`, per questi due campi le sorgenti non si sostituiscono ma si combinano (ADR 0001, 05-C20): minimo per `max_rows`, unione per `hidden_columns`, con la provenienza della sorgente che determina il valore |
| `src/pynteracta_dtm/exceptions.py` | modificato | `QueryRejectedError(DtmError, ValueError)` (con `reason`); `CostLimitError(DtmError)` (con `estimated_bytes: int \| None`, `limit: int`); `PreviewError(DtmError, ValueError)` (tutte le colonne nascoste); `ExportFormatError(DtmError, ValueError)` (formato sconosciuto o non deducibile) |
| `src/pynteracta_dtm/_bigquery.py` | modificato | `bigquery_errors` riconosce l'errore con motivo `bytesBilledLimitExceeded` e solleva `CostLimitError`; nuovo parametro `report_reason: bool = False`, che aggiunge al messaggio di `BadRequest` il primo motivo dato da BigQuery (solo per la prova a secco dell'SQL dell'utente); senza il parametro i messaggi restano quelli di oggi |
| `src/pynteracta_dtm/_sql.py` | nuovo, privato | `check_read_only(sql: str) -> None`: `sqlglot.parse(sql, read="bigquery")` con il logger `sqlglot` silenziato durante l'analisi; accetta una sola istruzione non vuota di tipo `exp.Select`, `exp.SetOperation` o `exp.Subquery` che ne contiene una; altrimenti `QueryRejectedError` con il motivo (`empty`, `multiple statements`, `not a read: <Tipo>`, `cannot be parsed`); `quote_identifier(name) -> str` (backtick, con i backtick e le barre rovesciate protetti) |
| `src/pynteracta_dtm/reading.py` | nuovo, pubblico | tipi `DryRun`, `ReadResult`, `QueryPages` (pagine per lo streaming, con `close()` che chiude il client anche se nessuna pagina è stata letta); funzioni `dry_run()`, `run_query()`, `preview()`, `iter_query()` (usato da `export.export_query`), `to_json()`; costante `PREVIEW_ROWS = 10`; `__all__` |
| `src/pynteracta_dtm/export.py` | nuovo, pubblico | `ExportFormat = Literal["csv", "json", "yaml", "parquet"]`, `EXPORT_FORMATS`, `export_format(path, override) -> ExportFormat`, `require_format_library(fmt)`, `export_result(result, path, fmt=None) -> int`, `export_query(resolved, sql, path, fmt=None) -> int`, `json_value(value)` (conversione dei valori per JSON e YAML, `float` non finiti come testo), `text_value(value)` (CSV e tabella a video); scrittori privati per formato; schema Arrow dallo schema di BigQuery, errori di pyarrow tradotti in `ExportFormatError`; scrittura atomica con `_atomic(path)`, che crea cartella e file temporaneo prima della query (il file con `os.open(…, 0o666)`, così la umask si applica senza leggerla né cambiarla), elimina le cartelle create se il blocco fallisce e dà al file i permessi del file sostituito o della umask |
| `src/pynteracta_dtm/catalog.py` | modificato | nessun cambio di comportamento: `_column` e `_dataset_id` diventano usati anche da `reading` (stesso pacchetto) |
| `src/pynteracta_dtm/cli/_common.py` | modificato | `EXIT_COST = 6`; `auth_errors` traduce `CostLimitError` in 6; nuovo `read_errors(state)` che aggiunge a `auth_errors` `QueryRejectedError`, `PreviewError` ed `ExportFormatError` → 2 e `OSError` dell'export → 1 con il percorso; `print_rows(columns, rows)` per la tabella delle righe |
| `src/pynteracta_dtm/cli/reading.py` | nuovo | comandi `query` e `preview` registrati sull'app radice; opzioni `--file`, `--dry-run`, `--max-rows` (`min=1`), `--dataset`, `--export`, `--export-format`; `--dry-run` con `--export` → 2; avviso di troncamento (per `preview` suggerisce `query --export`) e riepilogo dell'export su stderr |
| `src/pynteracta_dtm/cli/__init__.py` | modificato | registra `query` e `preview`; opzioni globali `--max-rows` e `--hidden-columns` (pannello "Profile overrides"), come gli altri campi |
| `src/pynteracta_dtm/cli/config.py` | modificato | in `config show` e `config get`, in tabella, `hidden_columns` si mostra come nomi separati da virgola; in JSON resta un elenco |
| `tests/unit/bigquery_fakes.py` | modificato | `FakeBigQueryClient(reads=False)`; con `reads=True` sono permessi `query` e `list_rows`: `FakeQuery` (testo, configurazione registrata, tipo di istruzione, byte stimati, righe, errori programmabili per prova a secco e job) e `FakeJob`/`FakeRowIterator` con `Row` e `SchemaField` veri; le scritture restano vietate in tutte e due le modalità; il valore predefinito lascia identici i test del catalogo |
| `tests/unit/conftest.py` | modificato | fixture `reading_bigquery` (client finto con `reads=True` al posto di `reading.auth.bigquery_client`); fixture `no_extra(name)` che rende non importabile `pyarrow` o `ruamel.yaml` |
| `tests/unit/test_sql_check.py` | nuovo | 05-C02 (controllo locale), casi limite del SQL |
| `tests/unit/test_reading_query.py` | nuovo | 05-C01, 05-C03, 05-C04, 05-C05, 05-C06 |
| `tests/unit/test_reading_preview.py` | nuovo | 05-C07, 05-C08 |
| `tests/unit/test_export_formats.py` | nuovo | 05-C09, 05-C10, 05-C11, 05-C12, 05-C13 |
| `tests/unit/test_config_reading_fields.py` | nuovo | 05-C14, 05-C20 |
| `tests/unit/test_reading_library.py` | nuovo | 05-C15 |
| `tests/unit/test_reading_secrets.py` | nuovo | 05-C16 |
| `tests/unit/test_reading_errors.py` | nuovo | 05-C17 |
| `tests/unit/test_reading_isolation.py` | nuovo | 05-C18 |
| `tests/unit/test_docs_site.py` | modificato | 05-C19 |
| 05-C20 | `test_config_reading_fields.py`, con `resolve_profile` e dalla CLI: file `hidden_columns = ["a"]` più `--hidden-columns b` o `PYNTERACTA_DTM_HIDDEN_COLUMNS=B` → `("a", "b")`, provenienza `cli` o `env`; `--hidden-columns ""` e variabile `,` → `("a",)`, provenienza `file`, e `preview` di una tabella finta non chiede la colonna `a`; file `max_rows = 50` più opzione o variabile `500` → 50 (`file`), `20` → 20 (`cli`/`env`); senza `max_rows` nel file `500` → 100 (`default`); valore non valido nella variabile: 3 con il nome della variabile; override da Python come l'opzione; `config show` in tabella e JSON con queste provenienze | unitario |
| `tests/integration/test_reading_live.py` | nuovo | facoltativo: prova a secco, query piccola, anteprima di una tabella e di una vista, export nei quattro formati |
| `docs/reading.md`, `docs/api/reading.md`, `docs/api/export.md` | nuovo | pagina "Reading" e riferimento API |
| `docs/configuration.md`, `docs/installation.md`, `docs/index.md`, `README.md`, `mkdocs.yml` | modificato | campi nuovi, extra, superficie del pacchetto, navigazione; in `configuration.md` e `reading.md` i due campi che variabile e opzione possono solo stringere |
| `CONTRIBUTING.md` | modificato | variabili dei test di integrazione della lettura (`DTM_IT_PREVIEW_TABLE`, `DTM_IT_PREVIEW_VIEW`) |
| `specs/prd.md`, `CLAUDE.md` | modificato | in chiusura: RF-001, RF-010, RF-011, RF-013, RNF-006, RNF-008 confermati e precisati, RF-023c, storia; Stack con `sqlglot` e gli extra |

## Modello dati e migrazioni

Due campi nuovi nel profilo, con predefinito: i file di configurazione esistenti restano validi
senza migrazione.

| Campo | Tipo | Predefinito | Nel file TOML |
|---|---|---|---|
| `max_rows` | `int`, > 0 | 100 | intero |
| `hidden_columns` | `tuple[str, ...]` | `()` | array di stringhe; da `config set`, variabile e opzione: testo con virgole |

Tipi pubblici di `reading`: dataclass congelate con `slots`, come in `catalog`.

| Tipo | Campi |
|---|---|
| `DryRun` | `statement_type: str`, `estimated_bytes: int`, `limit: int`, `over_limit: bool` |
| `ReadResult` | `columns: tuple[catalog.Column, ...]` (schema del risultato, con sottocampi), `rows: tuple[dict[str, Any], ...]` (valori Python di `google-cloud-bigquery`: `datetime`, `date`, `time`, `Decimal`, `bytes`, `dict`, `list`), `total_rows: int \| None`, `truncated: bool`, `job_id: str \| None` (`None` per `list_rows`), `bytes_processed: int \| None`, `bytes_billed: int \| None`, `source: Literal["query", "table"]` |

`ReadResult` tiene anche, fuori dal confronto e dalla rappresentazione, lo schema originale di
BigQuery (`SchemaField`). Lo usa l'export Parquet per i tipi.

Conversione dei valori per JSON e YAML (`export.json_value`), ricorsiva:

- `datetime` → `isoformat()`, con fuso per `TIMESTAMP`, senza per `DATETIME`;
- `date` e `time` → `isoformat()`;
- `Decimal` → `str`;
- `bytes` → base64;
- `dict` e `list` → convertiti voce per voce;
- tutto il resto resta com'è (`int`, `float`, `bool`, `str`, `None`).

In CSV si parte dagli stessi valori:

- `dict` e `list` → `json.dumps(…, separators=(",", ":"))`;
- `None` → cella vuota;
- `bool` → `true` / `false`.

Schema Arrow dallo schema di BigQuery, per il Parquet:

| BigQuery | Arrow |
|---|---|
| `STRING`, `GEOGRAPHY`, `JSON`, `INTERVAL`, `RANGE` | `string` (`JSON` serializzato, gli altri `str()`) |
| `INTEGER`/`INT64` | `int64` |
| `FLOAT`/`FLOAT64` | `float64` |
| `NUMERIC` | `decimal128(38, 9)` |
| `BIGNUMERIC` | `decimal256(76, 38)` |
| `BOOLEAN`/`BOOL` | `bool_` |
| `BYTES` | `binary` |
| `DATE` | `date32` |
| `DATETIME` | `timestamp("us")` |
| `TIMESTAMP` | `timestamp("us", tz="UTC")` |
| `TIME` | `time64("us")` |
| `RECORD`/`STRUCT` | `struct` dei sottocampi, ricorsivo |
| modo `REPEATED` | `list_` del tipo |

## Flussi

Limiti del profilo (ADR 0001), dentro `resolve_profile`, prima della convalida d'insieme:

```text
per max_rows e hidden_columns, raccolti per sorgente in ordine (file, env, cli):
  ogni valore si convalida da solo con le regole del campo; un errore nomina la sua sorgente
  base = valore del file, altrimenti il predefinito (provenienza "file" o "default")
  max_rows       = min(base, env, cli)     provenienza: la sorgente del minimo; a parità la più debole
  hidden_columns = base ∪ env ∪ cli         senza doppioni (casefold), nell'ordine di arrivo
                                             provenienza: la più forte che ha aggiunto un nome nuovo, altrimenti base
  un elenco vuoto da env o cli non aggiunge nulla e non cambia la provenienza
gli altri campi restano con la precedenza di RF-001 (l'ultimo vince)
```

Controllo locale:

```text
_sql.check_read_only(sql)
  con un filtro che scarta ogni record sul logger "sqlglot" (aggiunto e tolto attorno all'analisi):
    statements = [s for s in sqlglot.parse(sql, read="bigquery") if s is not None]
  ParseError/TokenError → QueryRejectedError("the SQL cannot be parsed as a BigQuery read")
  len == 0 → QueryRejectedError("the SQL contains no statement")
  len > 1  → QueryRejectedError("the SQL contains more than one statement")
  stmt = statements[0]; mentre è Subquery: stmt = stmt.this
  isinstance(stmt, (exp.Select, exp.SetOperation)) → ok
  altrimenti → QueryRejectedError(f"only reads are allowed, not {type(stmt).__name__.upper()}")
  # Command (CALL, EXECUTE IMMEDIATE, BEGIN…), Insert, Merge, Create, Export, Grant, Declare… → rifiutati
```

Prova a secco e query:

```text
dry_run(resolved, sql) -> DryRun
  project = require("project"); read = require("read_dataset")     # 3, prima della rete
  limit = resolved.settings.max_bytes_billed
  _sql.check_read_only(sql)                                         # 2, prima della rete
  client = auth.bigquery_client(resolved)                           # 4
  try: plan = _dry_run(client, sql, project, read, limit)
  finally: client.close()

_dry_run(client, sql, project, read, limit) -> DryRun
  config = QueryJobConfig(dry_run=True, use_query_cache=False, default_dataset=DatasetReference(project, read))
  with bigquery_errors("query", report_reason=True):
    job = client.query(sql, job_config=config, retry=READ_RETRY, timeout=READ_TIMEOUT)
  job.statement_type != "SELECT" → QueryRejectedError(...)          # 2
  log reading.dry_run(statement_type, estimated_bytes, limit)
  return DryRun(job.statement_type, job.total_bytes_processed or 0, limit, estimated > limit)

run_query(resolved, sql, *, max_rows=None) -> ReadResult
  come dry_run fino al client; poi:
  plan = _dry_run(...); plan.over_limit → CostLimitError(plan.estimated_bytes, limit)   # 6, nessun job
  config = QueryJobConfig(maximum_bytes_billed=limit, default_dataset=…)            # nessuna destinazione
  with bigquery_errors("query"):                                     # bytesBilledLimitExceeded → CostLimitError (6)
    job = client.query(sql, job_config=config, retry=READ_RETRY, timeout=READ_TIMEOUT)
    rows = job.result(max_results=max_rows, retry=READ_RETRY, timeout=…)            # RowIterator
    materializza al massimo max_rows righe (tutte se None)
  ReadResult(columns da rows.schema, rows=tuple(dict(r.items())), total_rows=rows.total_rows,
             truncated=len(rows) < total_rows, job_id, bytes_processed, bytes_billed, source="query")
  log reading.query_done(job_id, bytes_processed, bytes_billed, rows=n, total_rows)

iter_query(resolved, sql) -> (schema, Iterator[list[dict]])        # stessi controlli e stesso job; pagine di RowIterator.pages
```

Anteprima:

```text
preview(resolved, name, *, dataset="read", max_rows=None) -> ReadResult
  project, read come sopra; dataset_id = catalog._dataset_id(resolved, dataset)          # 3
  n = min(max_rows or PREVIEW_ROWS, settings.max_rows)
  nome vuoto o con "." → BigQueryError non trovato, senza rete (come catalog)
  client = auth.bigquery_client(resolved)
  with bigquery_errors(where, not_found=…): table = client.get_table(ref, retry, timeout)   # 5
  hidden = {h.casefold() for h in settings.hidden_columns}
  visible = [f for f in table.schema if f.name.casefold() not in hidden]
  visible vuoto → PreviewError("all the columns of '<name>' are hidden")                     # 2
  table.table_type == "TABLE":
    rows = client.list_rows(table, selected_fields=visible, max_results=n, retry, timeout)
    ReadResult(source="table", total_rows=rows.total_rows, job_id=None, bytes=None)
  altrimenti:
    excluded = [f.name for f in table.schema if f not in visible]
    sql = f"SELECT * {'EXCEPT(' + ', '.join(quote(e)) + ')' if excluded else ''} FROM {quote(project)}.{quote(dataset_id)}.{quote(name)} LIMIT {n}"
    stessi passi di run_query, senza il controllo locale (il testo è dello strumento)
    dal risultato si tolgono le colonne nascoste rimaste (schema salvato della vista non aggiornato);
    se non ne resta nessuna → PreviewError
    total_rows non noto → None (nessun avviso di troncamento)
  log reading.previewed(dataset, object, source, rows)
```

Export:

```text
export_format(path, override) -> ExportFormat
  override in EXPORT_FORMATS → override; override sconosciuto → ExportFormatError
  suffisso .csv .json .yaml .yml .parquet → formato; altro → ExportFormatError

export_result(result, path, fmt=None) -> int
  fmt = export_format(path, fmt); require_format_library(fmt)      # ConfigurationError (3)
  _write_atomic(path, fmt, schema, [list(result.rows)])

export_query(resolved, sql, path, fmt=None) -> int
  fmt = export_format(path, fmt); require_format_library(fmt)      # prima della rete
  schema, pages = reading.iter_query(resolved, sql)
  _write_atomic(path, fmt, schema, pages)

_write_atomic(path, fmt, schema, pages) -> int
  path.parent.mkdir(parents=True, exist_ok=True)
  create = cartelle mancanti di path; mkdir(path.parent, parents=True)
  temporaneo = os.open(path.parent / f".{path.name}.<casuale>.tmp", O_CREAT | O_EXCL, 0o666)
  try: n = scrittore[fmt](temporaneo, schema, pages); chmod come path se esiste; os.replace(temporaneo, path)
  except BaseException: unlink(temporaneo); rmdir delle cartelle create, se vuote; raise
  log export.written(format=fmt, rows=n)                            # mai il percorso né i valori

scrittori, pagina per pagina:
  csv:     intestazione dai nomi dello schema; una riga per record
  json:    "[" + record separati da "," + "]"; json.dumps(json_value(r), ensure_ascii=False)
  yaml:    per ogni record un documento di un solo elemento dello stesso elenco ("- …"); nessun record → "[]"
  parquet: pq.ParquetWriter(temporaneo, arrow_schema); write_table(pa.Table.from_pylist(pagina, schema)) per pagina; nessuna pagina → tabella vuota con lo schema
```

CLI:

```text
query [SQL] [--file PATH|-] [--dry-run] [--max-rows N] [--export PATH] [--export-format F]
  SQL e --file insieme, o nessuno → typer.BadParameter (2); --file non leggibile → BadParameter (2)
  --export: export.export_format(...) e require_format_library(...) prima di tutto (2 / 3)
  with read_errors(state):
    resolved = state.resolve()
    --dry-run con --export → typer.BadParameter (2), prima di tutto
    --dry-run → DryRun in tabella (Key, Value) o JSON; 0
    --export  → n = export.export_query(...); stderr "Wrote n rows to PATH (fmt)"; stdout vuoto
    altrimenti → r = reading.run_query(resolved, sql, max_rows=min(--max-rows or max_rows, max_rows))
                 stampa righe; se r.truncated: stderr "Warning: showing k of N rows; use --export to write them all"

preview NAME [--dataset read|custom] [--max-rows N] [--export PATH] [--export-format F]
  come sopra, con reading.preview(...); --export usa export.export_result(r, ...)
  l'avviso di troncamento dice "use query --export to write them all"

read_errors: QueryRejectedError, PreviewError, ExportFormatError → 2; CostLimitError → 6 con
  "estimated N bytes, limit M: raise max_bytes_billed in the profile or use --max-bytes-billed";
  ConfigurationError → 3; AuthenticationError → 4; BigQueryError → 5; OSError dell'export → 1
```

## Interfaccia

| Comando | Argomenti e opzioni | Uscita |
|---|---|---|
| `query [SQL]` | `--file PATH` (`-` = stdin), `--dry-run`, `--max-rows N`, `--export PATH`, `--export-format csv\|json\|yaml\|parquet` | table: una colonna per colonna del risultato, valori come in CSV; json: elenco di oggetti con i valori di `json_value`; `--dry-run`: tabella `Key`/`Value` con `statement_type`, `estimated_bytes`, `limit`, `over_limit` o il documento JSON con gli stessi campi |
| `preview NAME` | `--dataset read\|custom` (predefinito `read`), `--max-rows N`, `--export PATH`, `--export-format …` | come `query` |

Messaggi in inglese:

- `Warning: showing 100 of 2345 rows; use --export to write them all`
- `Wrote 2345 rows to out.parquet (parquet)`
- `Error: the query was refused: only reads are allowed, not INSERT`
- `Error: the query would process 5368709120 bytes, over the limit of 1073741824: raise max_bytes_billed in the profile or use --max-bytes-billed`
- `Error: Parquet export requires pyarrow. Install it with: pip install 'pynteracta-dtm[parquet]'`

Interfaccia pubblica nuova, nella pagina di riferimento API:

- `pynteracta_dtm.reading.__all__`;
- `pynteracta_dtm.export.__all__`;
- le quattro eccezioni nuove in `pynteracta_dtm.exceptions`.

## Configurazione

| Variabile | Uso | Predefinito |
|---|---|---|
| `PYNTERACTA_DTM_MAX_ROWS` | tetto alle righe a video (campo del profilo) | 100 |
| `PYNTERACTA_DTM_HIDDEN_COLUMNS` | colonne nascoste dell'anteprima, separate da virgola | nessuna |
| `DTM_IT_PREVIEW_TABLE`, `DTM_IT_PREVIEW_VIEW` | solo per i test di integrazione: una tabella e una vista del dataset di lettura del progetto di prova | nessuno: senza, la parte corrispondente salta |

## Sicurezza e dati personali

- **RNF-004**: il SQL dell'utente passa dal controllo locale e dalla prova a secco. Nessun
  `QueryJobConfig` ha `destination`, `write_disposition` o `create_disposition`. Il client finto
  registra la configurazione di ogni job e i test controllano che quei campi siano vuoti. Le
  scritture del finto restano vietate.
- **RNF-005**: prova a secco, job e lettura delle righe usano `READ_RETRY`. Sono letture.
- **RNF-006**: ogni job non a secco ha `maximum_bytes_billed = max_bytes_billed`. La stima si
  confronta prima del job. L'anteprima delle viste passa dallo stesso percorso; quella delle
  tabelle non crea job.
- **RNF-008**: a video `max_rows` e `--max-rows` (solo al ribasso). Le colonne nascoste sono
  escluse già nella richiesta: `selected_fields` per le tabelle, `EXCEPT` per le viste, più un filtro sul risultato della
  vista, perché il suo schema salvato può non elencare colonne aggiunte dopo. Il
  controllo è sui nomi di primo livello, senza distinguere maiuscole e minuscole.
- **RNF-001, RNF-007**:
  - gli eventi `reading.dry_run`, `reading.query_done`, `reading.previewed` ed `export.written`
    portano tipo di istruzione, id del job, byte, conteggi, ruolo del dataset, nome dell'oggetto e
    formato. Mai il SQL, i valori o il percorso del file;
  - il logger `sqlglot` è silenziato durante l'analisi, perché i suoi avvisi citano il SQL;
  - il motivo di BigQuery entra solo nel messaggio d'errore della prova a secco (stderr, non log),
    come chiede la spec;
  - `from None` su ogni traduzione.
- **RNF-003**: fixture e documentazione usano `example-project`, `example_read`,
  `EXAMPLE_TABLE`, `EXAMPLE_VIEW`, colonne `example_*` e valori come `Example Person`,
  `person@example.com`.
- **RNF-009**: BigQuery finto; la guardia di rete autouse resta attiva.

## Test di caratterizzazione

| Codice esistente | Comportamento da fissare | Test previsto |
|---|---|---|
| `_bigquery.bigquery_errors` | messaggi per `Forbidden`, `NotFound`, altro; `AuthenticationError` che passa | già fissati da `test_bigquery_errors.py` e 03-C04; restano verdi con i parametri nuovi a valore predefinito |
| `FakeBigQueryClient` | con il valore predefinito `query` e `list_rows` sono vietati (04-C11) | già fissato da `test_catalog_library.py`; resta verde con `reads=False` predefinito |
| `Profile`, `resolve_profile`, `set_profile_value`, `config show` | campi, predefiniti e provenienze attuali; scrittura degli interi | `test_config_*` esistenti. Prima di toccare `config show` si aggiunge un test che fissa la tabella e il JSON di oggi su un profilo completo, campo per campo, poi lo si estende ai due campi nuovi |
| `cli/__init__.py`, opzioni globali e gruppi | `--help`, gruppi `auth`, `catalog`, `config` | coperti da `test_cli.py`; restano verdi con i comandi nuovi |

## Strategia di test

I test della CLI usano `CliRunner` con stdout e stderr separati, il `config_file` con il profilo
`example` e la fixture `reading_bigquery`. Le righe finte sono `Row` veri costruiti dallo schema,
con valori di tutti i tipi della tabella della spec. Gli export si rileggono con `csv`, `json`,
`ruamel.yaml` e `pyarrow.parquet`.

| Criterio | Test previsto | Tipo |
|---|---|---|
| 05-C01 | parametrizzato su `SELECT`, `WITH … SELECT`, `UNION ALL`, sintassi a pipe: chiamate registrate in ordine (prova a secco, job), il job ha `maximum_bytes_billed` = profilo, `default_dataset` = `example-project.example_read`, nessuna destinazione né disposizione; tabella con le colonne; `--output json` → `json.loads(stdout)` è un elenco di oggetti con le colonne del risultato; uscita 0 | unitario |
| 05-C02 | `test_sql_check.py`: parametrizzato su `INSERT`, `UPDATE`, `DELETE`, `MERGE`, `CREATE TABLE`, `CREATE TEMP FUNCTION …; SELECT`, `DROP`, `TRUNCATE`, `ALTER`, `GRANT`, `CALL`, `EXECUTE IMMEDIATE`, `BEGIN … END`, `DECLARE`, `EXPORT DATA`, `SELECT 1; SELECT 2`, `SELEC 1`, testo vuoto o di soli commenti: `QueryRejectedError` con il motivo; dalla CLI uscita 2 con il motivo in stderr e `calls` vuoto; un `SELECT` che la prova a secco finta classifica `SCRIPT`: 2, solo la prova a secco nelle chiamate | unitario |
| 05-C03 | stima finta oltre il tetto: 6, stderr con stima e tetto, solo la prova a secco nelle chiamate; job finto che solleva `BadRequest` con motivo `bytesBilledLimitExceeded`: 6; stima pari al tetto: ammessa; `--max-bytes-billed 10` cambia il tetto nel confronto e nel job | unitario |
| 05-C04 | `--dry-run` con stima sotto e sopra il tetto: 0, tabella e JSON con `statement_type`, `estimated_bytes`, `limit`, `over_limit`; solo la prova a secco nelle chiamate; con `DELETE`: 2; con `--export` (anche con `--export-format xml`): 2, client mai costruito, nessun file | unitario |
| 05-C05 | `--file` con un file in `tmp_path`, `--file -` con l'input del runner: stesse chiamate dell'argomento; argomento più `--file`, nessuno dei due, file inesistente: 2, nessuna chiamata e, per il file, il nome in stderr | unitario |
| 05-C06 | 250 righe finte, `max_rows` 100: 100 righe a video, stderr `showing 100 of 250 rows`; JSON con 100 elementi; `--max-rows 5` → 5; `--max-rows 500` → 100; risultato di esattamente 100 righe: nessun avviso; `--max-rows 0`: 2 | unitario |
| 05-C07 | `TABLE` finta con colonne `example_name`, `EXAMPLE_EMAIL`, `example_id` e `hidden_columns = ["example_email", "missing"]`: `list_rows` chiamato con `selected_fields` senza `EXAMPLE_EMAIL` e `max_results` 10, nessuna `query`; la colonna non compare né in tabella né in JSON; con `max_rows` 3 → 3; con `--max-rows 5` e `max_rows` 100 → 5; `--dataset custom` chiede l'oggetto a `example_custom`; tabella vuota: `[]`, 0; l'avviso di troncamento cita `query --export` e non `use --export` | unitario |
| 05-C08 | `VIEW` finta: prova a secco e job sul testo `SELECT * EXCEPT(`EXAMPLE_EMAIL`) FROM `example-project`.`example_read`.`EXAMPLE_VIEW` LIMIT 10` con `maximum_bytes_billed`; stima oltre il tetto: 6, nessun job; tutte le colonne nascoste: 2, nessuna lettura di righe; schema della vista non aggiornato con la colonna nascosta nel risultato: assente da libreria, JSON ed export, e 2 se il risultato ha solo colonne nascoste; oggetto assente: 5 con dataset e oggetto in stderr | unitario |
| 05-C09 | parametrizzato sulle cinque estensioni e su `--export-format` con un'estensione diversa: file scritto nel formato giusto, stdout vuoto, stderr `Wrote N rows to … (fmt)`; `.txt` senza override e `--export-format xml`: 2, nessuna chiamata; `query --export` con 250 righe e `max_rows` 100 scrive 250 righe su più pagine finte; `preview --export` scrive le righe dell'anteprima senza `EXAMPLE_EMAIL` | unitario |
| 05-C10 | risultato finto con `STRUCT`, `ARRAY<STRUCT>`, `NULL`, `TIMESTAMP` UTC, `DATETIME`, `DATE`, `NUMERIC` con 9 decimali, `BYTES`, `BOOL`: CSV, JSON, YAML e `--output json` riletti e confrontati con i valori attesi della tabella della spec; risultato vuoto: CSV con la sola intestazione, `[]` in JSON e YAML; NaN e infiniti: `NaN`, `Infinity`, `-Infinity`, e il JSON si rilegge con `parse_constant` che fallisce | unitario |
| 05-C11 | il Parquet dello stesso risultato, riletto con `pyarrow.parquet`, ha `struct`, `list_<struct>`, `timestamp[us, tz=UTC]`, `date32`, `decimal128(38, 9)`, `binary` e i valori uguali a quelli di partenza; risultato vuoto: zero righe e lo stesso schema; un `BIGNUMERIC` che non entra in `decimal256(76, 38)`: `ExportFormatError` senza il valore, file preesistente intatto, 2 dalla CLI senza traceback | unitario |
| 05-C12 | con `no_extra("pyarrow")` e `no_extra("ruamel.yaml")`: `query --export x.parquet`, `preview --export x.yaml` escono con 3, stderr con `pynteracta-dtm[parquet]` o `[yaml]`, `calls` vuoto e `auth.bigquery_client` mai chiamato | unitario |
| 05-C13 | cartella annidata inesistente creata; file esistente sostituito; scrittore che fallisce a metà (pagina che solleva): file preesistente identico byte per byte, nessun `.<nome>.*` nella cartella; cartella non scrivibile: 1 con il percorso in stderr, e da `export_query` nessun client costruito e nessun job; scrittore che fallisce prima della prima pagina: `close` registrato una volta; file sostituito con `0640` lo mantiene, file nuovo con umask `022` ha `0644` | unitario |
| 05-C14 | `test_config_reading_fields.py`: predefiniti 100 e `[]` con provenienza `default`; file, `PYNTERACTA_DTM_MAX_ROWS` / `PYNTERACTA_DTM_HIDDEN_COLUMNS` e `--max-rows` / `--hidden-columns` globali con la precedenza di RF-001 (salvo 05-C20) e la provenienza in `config show`; `config set max_rows abc` e `0`: 3, file identico; `config set hidden_columns "a, b"` scrive `["a", "b"]` nel TOML e `config show` lo mostra | unitario |
| 05-C15 | `reading.__all__` ed `export.__all__` contengono i nomi del piano; con `capsys` e `sys.stdin` che fallisce se letto, `dry_run`, `run_query`, `preview`, `export_result`, `export_query` non scrivono su stdout; le eccezioni nuove sono sottoclassi di `DtmError`, `CostLimitError` ha `estimated_bytes` e `limit`; `run_query` senza limite su 250 righe le restituisce tutte; i tipi sono dataclass congelate | unitario |
| 05-C16 | valori riconoscibili (SQL con `'SQL-SECRET-…'`, righe con `ROW-SECRET-…` e `person@example.com`, token `AT-SECRET-…`) su query riuscite, rifiutate (compreso `CALL`, che fa scrivere un avviso a `sqlglot`), oltre il tetto e fallite, e su export: assenti da `caplog` e `capture_logs`; nei log ci sono id del job, byte e conteggi | unitario |
| 05-C17 | parametrizzato su `query` e `preview`: senza `project` o `read_dataset` → 3 e client mai costruito; con il `bigquery.Client` vero e rinnovo `invalid_grant` simulato da `respx` → 4 con `pynteracta-dtm auth login`; finto che solleva `requests.ConnectionError` → 5; prova a secco con `BadRequest` di sintassi → 5 con il motivo in stderr | unitario |
| 05-C18 | tutti i test sotto la guardia di rete; `query` e `preview` con il client vero e sessione valida sono fermati dalla guardia (tradotto in 5); un test di repository controlla che i file nuovi di `tests/` e `docs/` usino solo nomi `example`/`EXAMPLE` e domini `example.com` | unitario |
| 05-C19 | la build del sito produce `reading/index.html`, `api/reading/index.html`, `api/export/index.html`; le pagine API contengono `run_query`, `dry_run`, `preview`, `export_result`, `export_query`, `QueryRejectedError`, `CostLimitError`; `configuration` cita `max_rows` e `hidden_columns`; README, home e installazione citano `query`, `preview` e gli extra | unitario |
| verifica manuale | nessuna obbligatoria; `tests/integration/test_reading_live.py` sul profilo `DTM_IT_PROFILE`: prova a secco e query piccola sul dataset di lettura, anteprima di `DTM_IT_PREVIEW_TABLE` e `DTM_IT_PREVIEW_VIEW` se impostate, export nei quattro formati in `tmp_path` e rilettura | integrazione |

## Scelte tecniche

| Scelta | Alternative scartate | Motivo |
|---|---|---|
| Export di `query` in streaming a pagine, con scrittori che ricevono schema e pagine | tutte le righe in memoria | scelta del maintainer: memoria costante anche per risultati grandi; lo stesso scrittore serve il risultato in memoria (una pagina) |
| Due moduli pubblici `reading` ed `export`, funzioni su un profilo risolto; controllo SQL in `_sql` privato | un solo modulo `query`; classe `Datamart` | scelta del maintainer: stesso stile di `catalog` e `auth`; l'export servirà anche a RF-012 e RF-022 |
| `sqlglot>=30.40,<31` | solo minimo | scelta del maintainer: un cambio maggiore del parser, che potrebbe allargare ciò che passa per lettura, arriva solo con un aggiornamento esplicito |
| `FakeBigQueryClient` esteso con `reads=True`, con `Row` e `SchemaField` veri | client vero con HTTP simulato | scelta del maintainer: il finto registra le configurazioni dei job e prova RNF-004 e RNF-006 in modo diretto; il catalogo resta protetto da `reads=False` |
| Letture ammesse: `exp.Select`, `exp.SetOperation`, `exp.Subquery` che li contiene | elenco di tipi vietati | un elenco di tipi ammessi non lascia passare i tipi nuovi o i `Command` di ripiego |
| Logger `sqlglot` silenziato con un filtro solo durante l'analisi | cambiare il livello del logger all'importazione | la libreria non configura il logging all'importazione (RNF-011); il filtro è locale e si toglie sempre |
| Prova a secco con `use_query_cache=False` | cache attiva | con la cache la stima può essere 0 e non dire quanto costerebbe la query |
| Anteprima con `list_rows` solo per `TABLE`; query per gli altri tipi | `list_rows` anche per `SNAPSHOT` e `EXTERNAL` | `list_rows` non legge viste, viste materializzate e tabelle esterne; un solo tipo certo evita errori a metà |
| Nessun avviso di troncamento per l'anteprima delle viste | query con `LIMIT n + 1` o `COUNT(*)` | la spec lo chiede solo quando il totale è noto; contare costerebbe un'altra lettura della vista |
| Schema Arrow costruito dallo schema di BigQuery | `RowIterator.to_arrow()` | funziona anche in streaming e con risultati vuoti; il tipo di ogni colonna è deciso in un punto solo, testato |
| Scrittura atomica con file temporaneo nella stessa cartella e `os.replace`, come `config._write_document` | scrittura diretta | un errore a metà lascia il file precedente (05-C13) |
| YAML in streaming come elementi di un unico elenco, uno per record | un `dump` di tutto l'elenco | permette lo streaming; il risultato è lo stesso documento |
| Il motivo di BigQuery solo per la prova a secco del SQL dell'utente, con `report_reason=True` | sempre; mai | la spec lo chiede per gli errori di sintassi; altrove i messaggi restano testi fissi (RNF-001) |
| Limiti combinati in `resolve_profile` (minimo e unione), ogni sorgente convalidata da sola | combinarli nei comandi di lettura; un validatore di `Profile` | `resolve_profile` è il solo punto in cui si vedono le sorgenti: così valgono per CLI e libreria e `config show` dice la provenienza giusta |
| Cartella e file temporaneo dell'export creati prima della query; `QueryPages.close()` chiude il client | aprire il file dopo la prima pagina; affidarsi al `finally` del generatore | un percorso non scrivibile non avvia job; un generatore mai avviato non esegue il suo `finally` (correzione della revisione) |
| `ExportFormatError` e `PreviewError` come `ValueError` del pacchetto | `typer.BadParameter` nella libreria | la libreria non dipende da Typer; la CLI li traduce in 2 come `ViewNameError` |

## Rischi

- **I limiti del profilo restano aggirabili da chi può lanciare comandi**: `config set`,
  `--config-file`, `--profile` o una `query` libera. Con l'ADR 0001 variabile e opzione globale
  possono solo stringere `max_rows` e `hidden_columns`, quindi non li si allenta per sbaglio o per
  scorciatoia; non sono una barriera. Mitigazione: la documentazione lo dice. L'opzione globale
  `--max-rows` ha lo stesso nome di quella del comando: ora tutte e due possono solo abbassare.
- **`sqlglot` riconosce male una lettura valida**, per esempio con sintassi nuova di BigQuery.
  Mitigazione: rifiuto con messaggio chiaro (decisione della spec); i test fissano i casi
  ammessi; il vincolo `<31` evita sorprese.
- **`sqlglot` accetta come `Select` qualcosa che non è una lettura.** Mitigazione: la prova a
  secco deve dire `SELECT`; nessun job ha destinazione.
- **Tipi di `google-cloud-bigquery` incompleti per `ty`** (`QueryJob.statement_type`,
  `RowIterator.total_rows`). Mitigazione: conversione in un solo punto con annotazioni esplicite e
  `cast` locali; regole mai allentate (RNF-010).
- **Mappatura Arrow di tipi rari** (`RANGE`, `INTERVAL`, `GEOGRAPHY`, `JSON`): diventano testo.
  Mitigazione: scelta documentata in `docs/reading.md`; i test la fissano.
- **Pagine e memoria**: `RowIterator.pages` usa la dimensione di pagina di BigQuery; una pagina
  sta in memoria. Accettato.
- **Messaggio di BigQuery nella prova a secco**: può citare un letterale del SQL. Va solo su
  stderr, all'utente che l'ha scritto, mai nei log (05-C16).
