# Piano 12 – Usabilità della CLI: opzioni, output e avanzamento

Stato: approvato
Spec: [spec.md](spec.md)

## Panoramica

Quasi tutto il lavoro sta nelle parti comuni della CLI:

- **Formato**: `cli/_common.py` risolve il formato da opzione del comando, opzione globale, variabile
  e predefinito. I comandi dichiarano la stessa opzione `--output`/`-o` e continuano a leggere
  `state.output`.
- **Resa a video**: `print_table` e `print_json` cambiano forma secondo che lo standard output sia un
  terminale; una funzione sola scrive i byte leggibili.
- **Scelta dei campi**: un modulo privato della libreria, `_fields.py`, normalizza e controlla i nomi.
  Lo usano `tasks` e `reading.preview`, che accettano un parametro `fields`.
- **Avanzamento**: un modulo privato della libreria, `_progress.py`, è il canale su cui le funzioni
  segnalano la fase. Senza ascoltatore non fa nulla. La CLI si mette in ascolto con
  `cli/_progress.py`, che disegna la riga con `rich.live`.

Nessuna dipendenza nuova: `typer` e `rich` ci sono già.

## Moduli e file

| File | Nuovo o modificato | Responsabilità |
|---|---|---|
| `src/pynteracta_dtm/_fields.py` | nuovo, privato | `requested(fields)`: nomi ripuliti, senza vuoti né ripetizioni (`casefold`), errore se non ne resta nessuno; `choose(wanted, available, refused)`: i nomi propri nell'ordine chiesto, o `FieldSelectionError` con tutti i campi rifiutati e il motivo di ciascuno |
| `src/pynteracta_dtm/_progress.py` | nuovo, privato | `Step` (fase, oggetto, posizione, totale), `report(...)`, `listening(callback)` su una `ContextVar` |
| `src/pynteracta_dtm/exceptions.py` | modificato | `FieldSelectionError(DtmError, ValueError)`: scelta dei campi non valida, uscita 2 |
| `src/pynteracta_dtm/tasks.py` | modificato | parametro `fields` in `read_fields`, `list_tasks`, `iter_tasks`, `get_task`, `export_tasks`; `_Plan` tiene i campi in ordine; fasi |
| `src/pynteracta_dtm/reading.py` | modificato | parametro `fields` in `preview`; fasi in prova a secco, job e pagine |
| `src/pynteracta_dtm/_typed_views.py`, `auth.py`, `catalog.py`, `views.py`, `deploy.py`, `tables.py`, `materialize.py`, `exports.py`, `export_run.py` | modificati | solo chiamate a `_progress.report`, senza altri cambiamenti |
| `src/pynteracta_dtm/cli/_common.py` | modificato | `OUTPUT_ENV`, `OutputOption`, `FieldsOption`, `YesOption`; `CliState.output` facoltativo; `output_state(ctx, option)`; `stdout_is_terminal()`; `print_table`, `print_json`; `format_bytes`; `FieldSelectionError` → 2 in `read_errors` |
| `src/pynteracta_dtm/cli/_progress.py` | nuovo | `progress()`: contesto che mostra la riga sullo standard error se è un terminale |
| `src/pynteracta_dtm/cli/__init__.py` | modificato | `help_option_names`, `-V`, `-o`; `_RootGroup` riconosce anche `-h`; `--output` globale senza predefinito |
| `src/pynteracta_dtm/cli/config.py` | modificato | `--output` su `show`, `get`, `list`; `_as_text` anche in `list` |
| `src/pynteracta_dtm/cli/auth.py` | modificato | `--output` su `status`; avanzamento con `--check` |
| `src/pynteracta_dtm/cli/{catalog,content}.py` | modificati | `--output` su ogni comando, `guide` compresa; avanzamento in `catalog` |
| `src/pynteracta_dtm/cli/reading.py` | modificato | `--output` su `query` e `preview`; `--fields` su `preview`; byte leggibili in `--dry-run`; avanzamento |
| `src/pynteracta_dtm/cli/tasks.py` | modificato | `--output` e `--fields`; `SHORT_FIELDS` e campi della tabella; avanzamento |
| `src/pynteracta_dtm/cli/{views,tables,export}.py` | modificati | `--output` su ogni comando; `-y`; byte leggibili; avanzamento |
| `src/pynteracta_dtm/resources/guide.md` | modificato | variabile, posizioni di `--output`, `--fields` |
| `tests/unit/test_cli_output.py` | nuovo | posizioni, precedenza, variabile, forme brevi, tabelle e JSON a terminale e no, byte |
| `tests/unit/test_fields.py` | nuovo | `_fields.py`, da solo |
| `tests/unit/test_progress.py` | nuovo | canale, riga, cancellazione, silenzio senza terminale, valori assenti |
| `tests/unit/test_tasks_*.py`, `test_reading_*.py`, `test_cli_config.py`, `test_cli_table.py`, `test_views_check.py`, `test_tables_check.py`, `test_materialize_cli.py`, `test_exports_cli.py`, `test_guide.py`, `test_docs_site.py` | modificati | criteri nuovi e aspettative che la spec cambia (sotto) |
| `docs/getting-started/configuration.md`, `docs/getting-started/authentication.md`, `docs/usage/*.md`, `docs/index.md`, le loro `.it.md`, `README.md`, `README.it.md` | modificati | opzioni, variabile, `--fields`, avanzamento, che cosa cambia |
| `specs/prd.md` | modificato, in chiusura | RF-026, RF-027, precisazioni di RF-012, RF-013 e RF-024, storia |

## Modello dati e migrazioni

Nessuna modifica al profilo né migrazioni.

- `FieldSelectionError`: il messaggio nomina i campi e il motivo, mai valori.
- `TaskList.hidden_fields` e `TaskPages.hidden_fields` contengono i campi vuoti perché non letti: ai
  nascosti e ai nomi non chiesti si aggiungono quelli non scelti con `fields`. Senza `fields` il
  contenuto è quello di oggi. Si aggiorna il docstring.
- `TaskPages.fields` segue l'ordine chiesto. Senza `fields` resta quello del modello.

## Flussi

### Formato

`CliState.output` diventa `OutputFormat | None`: è l'opzione globale, `None` se non data.
`output_state(ctx, option)` restituisce una copia dello stato con il formato risolto:

```text
option (dopo il comando) → state.output (prima) → PYNTERACTA_DTM_OUTPUT → table
```

La variabile si legge solo se le prime due mancano. Si tolgono gli spazi e si passa in minuscolo, come
per il livello di log. Un valore non valido chiama `fail(..., EXIT_CONFIG)`. La funzione è la prima
istruzione dei comandi che usano il formato, quindi prima di profilo e rete. Gli altri comandi usano
`get_state` e non leggono la variabile; aiuto e versione escono prima del corpo del comando.

### Forme brevi

`help_option_names = ["-h", "--help"]` nel contesto della radice passa a gruppi e comandi: verificato
con la versione di Typer in uso, anche per l'uguaglianza dei testi. `_RootGroup` cerca le due forme
negli argomenti, così l'aiuto resta leggibile con un livello di log non valido.

### Tabelle e JSON

`stdout_is_terminal()` usa `sys.stdout.isatty()`, non `Console.is_terminal`, che `FORCE_COLOR`
cambierebbe.

- **A terminale**: `print_table` e `print_json` fanno ciò che fanno oggi.
- **Altrove, tabella**: nelle celle `\r\n`, `\n` e `\r` diventano la sequenza `\n`; la larghezza è il
  massimo misurato da Rich (`Console.measure`), passata alla `Console`, che così ignora anche
  `COLUMNS`. Il titolo si scrive su una riga propria prima della tabella, perché dentro la tabella
  andrebbe a capo.
- **Altrove, JSON**: `separators=(",", ":")` senza `indent`. Gli export hanno il loro scrittore, che
  non cambia.

`format_bytes(n)`: `None` resta `None`; sotto 1024 `N B`; altrimenti KiB, MiB, GiB, TiB o PiB con un
decimale. La usano `query --dry-run` (solo `estimated_bytes` e `limit`), `views check`,
`tables check`, `tables materialize`, `export check` ed `export run`, in piano e resoconto. I messaggi
d'errore e gli avvisi con i byte non cambiano.

### Scelta dei campi: task

1. La CLI divide `--fields` alle virgole. L'assenza dell'opzione è `None`, un testo vuoto un elenco
   vuoto, che `_fields.requested` rifiuta.
2. `read_fields(hidden_columns, names=, fields=)` calcola i campi ammessi come oggi, poi `choose`
   controlla quelli chiesti. L'ordine dei motivi è: inesistente, nascosto, senza `--names`. L'elenco
   dei campi ammessi nel messaggio è quello calcolato, quindi senza nascosti e, senza `--names`, senza
   i nomi.
3. `_plan` riceve i campi in ordine e costruisce il SQL su quelli. Join, stato da `DATA_EVSIONE`,
   colonne dei filtri e ordinamento per id funzionano già su un sottoinsieme, come con i campi
   nascosti. `to_models` pretende gli obbligatori solo se letti.
4. `_plan` gira prima del client: ogni rifiuto arriva senza rete.
5. Tabella, JSON ed export prendono i nomi da `read_fields` o da `TaskPages.fields`, nell'ordine
   chiesto.

`tasks list` senza `--fields`: in tabella e senza `--export`, la CLI passa come `fields` i campi di
`SHORT_FIELDS` (con `--names` anche i quattro dei nomi) che sono visibili, o nessuna scelta se non ne
resta nessuno. Si leggono quindi solo le colonne mostrate. In JSON e in export la CLI non passa nulla.

### Scelta dei campi: anteprima

1. `preview(..., fields=None)`: con `fields`, i nomi nascosti dal profilo si rifiutano prima di aprire
   il client.
2. Dopo `get_table`, `choose` confronta i nomi con lo schema visibile: un nome inesistente si rifiuta
   prima di leggere righe o lanciare job. Senza `fields` le colonne sono tutte quelle visibili.
3. **Tabella**: `list_rows(selected_fields=...)` riceve le colonne scelte **nell'ordine dello
   schema**; poi schema e righe si riordinano in memoria. La libreria assegna i valori alle colonne
   per posizione, e l'API non promette di rispettare l'ordine chiesto.
4. **Vista**: `SELECT` con i nomi citati, nell'ordine chiesto, al posto di `SELECT * EXCEPT(...)`.
   `_without_hidden` resta come seconda barriera.
5. Tabella, JSON ed export seguono già l'ordine di schema e righe.

Senza `fields` SQL e chiamate restano identici a oggi.

### Avanzamento

```text
funzione della libreria ── _progress.report("Copying", item, 2, 5) ──► ContextVar
                                                                       │ vuota: nulla
                                                    cli/_progress ◄────┘ riga su stderr
```

- `_progress.report` si chiama all'inizio di ogni fase: collegamento (`auth.bigquery_client`), lettura
  dei metadati, controllo degli schemi, prova a secco, query, lettura delle righe, scrittura. I cicli
  su viste, tabelle ed esportazioni passano nome, posizione e totale.
- I parametri sono solo testi fissi, nomi di oggetti e interi. `report` non accetta altro, così nessun
  valore può arrivarci per sbaglio.
- `cli/_progress.progress()`:
  1. se `sys.stderr.isatty()` è falso, o il terminale è `dumb`, non fa nulla;
  2. altrimenti apre `Live` su una `Console` dello standard error con `transient=True` e
     **`redirect_stdout=False`**. Il valore predefinito manderebbe lo standard output sullo standard
     error;
  3. la riga è un `Text`, senza markup, con `no_wrap` e puntini se non ci sta: fase, oggetto,
     `(2 of 5)`, tempo dal primo passo. Il thread di `Live` la aggiorna;
  4. l'orologio è un parametro, sostituito nei test.
- Avvisi e log scritti durante l'attesa passano dallo standard error rediretto da `Live`, che li
  scrive sopra la riga.
- Nei comandi `progress()` sta dentro il contesto degli errori e attorno alla sola chiamata alla
  libreria: la riga è già cancellata quando si stampano risultati, avvisi, domanda ed errori.
  `views deploy` e `tables materialize` lo aprono due volte, per il piano e per le scritture.
  L'interruzione esce dal contesto come ogni eccezione.

Provato con la versione di Rich in uso: standard output invariato, riga cancellata dopo
un'interruzione, avviso con `[b]` riportato alla lettera.

## Interfaccia

```text
pynteracta-dtm [-h] [-V] [-o table|json] ... COMMAND
pynteracta-dtm COMMAND [-h] [-o table|json] ...
pynteracta-dtm tasks list|get ... [--fields NAMES]
pynteracta-dtm preview NAME ... [--fields NAMES]
pynteracta-dtm views deploy|tables materialize ... [-y]
```

Messaggi nuovi:

- `invalid value for PYNTERACTA_DTM_OUTPUT: use one of table, json`
- `cannot show field 'x': it does not exist; available fields: task_id, …`
- `cannot show field 'title': it is hidden by hidden_columns`
- `cannot show field 'assignee_email': it needs --names`
- `no field given: use --fields with one or more comma-separated names`

L'aiuto di `--output` globale nomina la variabile. L'aiuto di `tasks list` dice quali campi mostra la
tabella. Le fasi sono in inglese, per esempio `Connecting`, `Checking schemas`,
`Estimating the query`, `Running the query`, `Reading rows`, `Copying`, `Publishing`, `Exporting`.

Il messaggio che indica `--names` arriva anche da Python: come gli altri della libreria, cita
l'opzione della CLI, e il docstring nomina il parametro `names`.

## Configurazione

`PYNTERACTA_DTM_OUTPUT`: `table` o `json`, senza predefinito proprio. Non è un campo del profilo:
`config show` non la mostra, come il livello di log. Non c'è un file di esempio dell'ambiente: la
documentano `docs/getting-started/configuration.md` e la guida.

## Sicurezza e dati personali

- **RNF-008, ADR 0001**: `--fields` sceglie solo dentro i campi già ammessi da `hidden_columns` e
  `--names`. `max_rows` non è toccato.
- **RNF-006, RNF-004**: prova a secco, tetto e assenza di destinazione restano in `reading`. Nessuna
  scrittura nuova.
- **RNF-005**: le chiamate a `report` nelle scritture precedono l'invio. Un'eccezione
  dell'ascoltatore lì sembrerebbe un errore della scrittura: `report` non lascia uscire eccezioni.
- **RNF-001, RNF-007**: l'avanzamento ha solo testi fissi, nomi di oggetti e numeri, e non passa dai
  log. I log non cambiano.
- **RNF-003**: esempi e test con valori finti.

## Test di caratterizzazione

| Codice esistente | Comportamento da fissare | Test previsto |
|---|---|---|
| `print_json` | a terminale: indentato a 2, non ASCII leggibile | **nuovo**, in `test_cli_output.py`, sul testo esatto; poi vale con il terminale simulato |
| `print_table` | adattamento a 80 colonne con valori lunghi | **nuovo**, in `test_cli_output.py`; poi vale con il terminale simulato |
| `reading.preview` | SQL esatto per una vista con e senza colonne nascoste; `selected_fields` per una tabella | in parte in `test_reading_preview.py`; si aggiunge il confronto sul testo esatto dove manca |
| `export._write_json` | file byte per byte | **nuovo**, in `test_export_formats.py` |
| `tasks._plan` senza scelta | SQL di elenco e lettura singola, con e senza nomi | in parte in `test_tasks_query.py`; si aggiunge il confronto sul testo esatto |
| Ordine e numero delle chiamate a BigQuery di viste, tabelle ed esportazioni | invariati con le chiamate a `report` | già fissati dalle suite delle spec 06–09, che restano senza modifiche |

Test esistenti la cui aspettativa cambia perché lo dice la spec, da aggiornare nel task che introduce
il cambiamento e non prima:

- byte interi in tabella: `test_reading_query.py`, `test_views_check.py`, `test_tables_check.py`,
  `test_materialize_cli.py`, `test_exports_cli.py`;
- campi della tabella di `tasks list` (`test_tasks_cli.py`, 10-C01): il campo `deleted` non c'è più;
- stile di titolo e intestazioni (`test_cli_table.py`): con il terminale simulato.

I criteri delle spec chiuse restano validi: cambia la resa in tabella, non il JSON. Nessun test si
elimina.

## Strategia di test

| Criterio | Test previsto | Tipo |
|---|---|---|
| 12-C01 | `test_cli_output.py`:<br>• parametrizzato su tutti i comandi con formato, stesse uscite e codici con l'opzione prima, dopo e breve;<br>• un controllo sull'app confronta l'elenco dei comandi con `--output` con quello della spec, così un comando nuovo non sfugge;<br>• valore sbagliato → 2; `config set ... --output json` → 2 | unitario |
| 12-C02 | `test_cli_output.py`: le due combinazioni opposte | unitario |
| 12-C03 | `test_cli_output.py`: variabile `json`, `JSON`, vuota e assente; opzione che vince nelle due posizioni; `views deploy` senza `--yes` con la variabile → 2 | unitario |
| 12-C04 | `test_cli_output.py`: valore non valido → 3 senza client; con opzione, aiuto, versione e `config set` → 0 | unitario |
| 12-C05 | `test_cli_output.py`: testi e codici uguali per radice, gruppo e comando, anche con livello di log non valido; `-V`; `test_deploy_cli.py` e `test_materialize_cli.py` per `-y`, anche con `--dry-run` | unitario |
| 12-C06 | `test_tasks_query.py` e `test_tasks_cli.py`:<br>• SQL con le sole colonne attese, join assenti se non servono, filtro su un campo non chiesto;<br>• ordine, maiuscole, spazi e ripetizioni;<br>• tabella, JSON, `get` ed export nei quattro formati;<br>• colonna della vista mancante ma non chiesta → 0 | unitario |
| 12-C07 | `test_reading_preview.py`: tabella con `selected_fields` nell'ordine dello schema e uscita nell'ordine chiesto; vista con il `SELECT` atteso; colonna annidata intera; export | unitario |
| 12-C08 | `test_fields.py`, `test_tasks_cli.py`, `test_reading_preview.py`: ogni rifiuto, da solo e insieme, con codice, messaggio, standard output vuoto; client mai costruito per task e colonne nascoste; solo `get_table` per una colonna inesistente; nascosti assenti dall'elenco | unitario |
| 12-C09 | `test_tasks_cli.py`: campi brevi con e senza `--names`; uno nascosto; tutti nascosti; SQL con le sole colonne mostrate; JSON, export e `get` completi | unitario |
| 12-C10 | `test_cli_output.py`: valore di 300 caratteri e ritorni a capo su una riga; titolo lungo intero; tabella vuota; terminale simulato a 80 colonne | unitario |
| 12-C11 | `test_cli_output.py`: una riga senza spazi superflui, uguale una volta letta a quella del terminale simulato; `test_export_formats.py` per il file | unitario |
| 12-C12 | `test_cli_output.py` per `format_bytes` (0, 1023, 1024, 1 GiB, `None`); i test dei singoli comandi per tabella e JSON; `test_cli_config.py` per l'intero | unitario |
| 12-C13 | `test_cli_config.py`: due nomi, stesso testo in `show` e `list`; JSON come elenco | unitario |
| 12-C14 | `test_progress.py`:<br>• terminale simulato e orologio finto: fase, tempo, oggetto e conteggio;<br>• un caso per famiglia di comandi, con il client finto che registra la riga presente al momento della chiamata;<br>• riga cancellata alla fine, prima della domanda, dopo un errore e dopo `KeyboardInterrupt`;<br>• un log scritto durante l'attesa è intero | unitario, più la verifica manuale della spec |
| 12-C15 | `test_progress.py`: standard error senza terminale vuoto; standard output uguale nei due casi, in tabella e in JSON; libreria con `capsys` vuoto; un'eccezione dell'ascoltatore non esce | unitario |
| 12-C16 | `test_progress.py` con valori riconoscibili, su comandi riusciti e falliti; le suite `*_secrets.py` esistenti restano verdi | unitario |
| 12-C17 | `test_tasks_library.py` e `test_reading_library.py`: `fields` nelle cinque funzioni, `FieldSelectionError` derivata da `DtmError`, risultati invariati senza la scelta | unitario |
| 12-C18 | `test_guide.py`: variabile, due posizioni e `--fields`; `test_docs_site.py` e `scripts/docs_site.py build` | unitario e controllo del sito |
| 12-C19 | guardia di rete della suite; i test nuovi usano gli stessi client e valori finti | unitario |

## Scelte tecniche

| Scelta | Alternative scartate | Motivo |
|---|---|---|
| Avanzamento da un canale privato (`ContextVar`) | Parametro pubblico `on_progress` | Scelta del maintainer: nessuna firma pubblica cambia; chi usa Python non riceve l'avanzamento |
| `tasks list` in tabella legge solo i campi mostrati | Leggere tutto e mostrarne una parte | Scelta del maintainer: meno byte fatturati. Una colonna non mostrata che sparisce dalla vista dà 7 solo in JSON ed export |
| Formato risolto in una funzione chiamata dal comando | Callback dell'opzione che modifica lo stato globale | Si vede nel comando quando si legge la variabile, e i comandi senza formato non la leggono |
| `rich.live.Live` con `redirect_stdout=False` | `Console.status()`; righe scritte a mano | `status()` non lascia scegliere la redirezione e sposterebbe lo standard output; a mano andrebbero rifatti thread e cancellazione |
| `sys.stdout.isatty()` per la resa | `Console.is_terminal` | `FORCE_COLOR` renderebbe terminale una pipe |
| Colonne di una tabella chieste nell'ordine dello schema e riordinate dopo | `selected_fields` nell'ordine chiesto | I valori si assegnano per posizione: un ordine diverso nella risposta scambierebbe le colonne |
| `fields` rifiutati tutti insieme nel messaggio | Il primo che non va | Un agente corregge in un colpo solo |
| `FieldSelectionError` unica | `PreviewError` e `HiddenFieldsError` | Stesso errore per task e anteprima, con il motivo nel messaggio |
| `SHORT_FIELDS` nella CLI | Predefinito di `list_tasks` | È una scelta di resa: da Python i risultati non cambiano |

## Rischi

- Il thread di `Live` e le uscite dei comandi si sovrappongono → le uscite avvengono solo fuori dal
  contesto; durante l'attesa scrivono solo i log, attraverso la redirezione.
- Un ascoltatore che fallisce durante una scrittura la farebbe sembrare incerta → `report` assorbe le
  eccezioni, con un test.
- `selected_fields` con l'ordine dello schema dipende dal comportamento reale dell'API → è l'ordine
  che lo strumento usa già oggi; il test di integrazione facoltativo della lettura può provarlo.
- Molti file della CLI cambiano insieme → un task per area, con il controllo automatico sull'elenco
  dei comandi con `--output`.
- Una tabella molto larga in memoria, fuori da un terminale → le righe sono già limitate da
  `max_rows`; per i dati grandi c'è `--export`.
- Pagine in due lingue che divergono → `scripts/docs_site.py build` le confronta.
