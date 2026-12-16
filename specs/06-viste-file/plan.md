# Piano 06 – Viste come file: repository dei contenuti, pull, check e diff

Stato: approvato
Spec: [spec.md](spec.md)

## Panoramica

Due moduli pubblici nuovi, divisi secondo l'uso della rete:

- `pynteracta_dtm.content`: il repository dei contenuti su disco. Formato dei file di vista,
  regola dei testi uguali, `content init`, testo della guida. Non importa nulla di BigQuery.
- `pynteracta_dtm.views`: `pull`, `check` e `diff`, che confrontano i file con il dataset
  personalizzato. Prende il client da `auth.bigquery_client` (spec 03).

Il resto si riusa:

- `_sql.check_read_only` (spec 05) per il controllo locale; `_sql` guadagna la lettura dei
  riferimenti a tabelle e viste e il taglio del `;` finale;
- `_bigquery.bigquery_errors`, `READ_RETRY` e `READ_TIMEOUT` (spec 04) per gli errori e i
  ritentativi;
- la scrittura atomica di `export` (spec 05), spostata in un modulo privato `_files` senza cambiarne
  il comportamento.

Lo stato pubblicato si legge con `list_tables` (nomi e tipi) e un `get_table` per vista (SQL,
descrizione, SQL legacy): `list_tables` non dà il SQL. Le prove a secco sono `client.query` con
`dry_run=True`, senza dataset predefinito. Non si usa `reading.dry_run`, che imposta il dataset di
lettura come predefinito, chiede `read_dataset` e apre un client a ogni chiamata.

Nessuna dipendenza nuova: `tomllib` legge l'intestazione, `tomlkit` (già presente) la scrive,
`difflib` fa il confronto riga per riga.

## Moduli e file

| File | Nuovo o modificato | Responsabilità |
|---|---|---|
| `src/pynteracta_dtm/_files.py` | nuovo, privato | `atomic(path)` e le sue funzioni di appoggio (`_temporary_file`, `_missing_parents`, `_remove_empty`), spostate da `export.py` così come sono |
| `src/pynteracta_dtm/export.py` | modificato | importa `atomic` da `_files`; nessun cambio di comportamento |
| `src/pynteracta_dtm/_sql.py` | modificato | aggiunge `strip_final_semicolon(sql) -> str` e `table_references(sql) -> frozenset[TableRef]`, con `TableRef(project: str \| None, dataset: str, name: str)`; `check_read_only` e `quote_identifier` non cambiano |
| `src/pynteracta_dtm/_bigquery.py` | modificato | aggiunge `refusal_reason(exc) -> str`, il primo motivo di BigQuery, estratto da `_translate`, che lo usa; i messaggi di oggi non cambiano |
| `src/pynteracta_dtm/exceptions.py` | modificato | `ViewFileError(DtmError, ValueError)` con `reason` (file di vista non valido, sollevata da `read_view_file`); `UnknownViewError(DtmError, ValueError)` con `names` (nomi senza file o senza vista pubblicata, codice 2) |
| `src/pynteracta_dtm/content.py` | nuovo, pubblico | `ViewFile`, `InitResult`; `init_content()`, `guide_text()`, `read_view_file()`, `render_view_file()`, `same_text()`, `to_json()`; costanti `VIEWS_DIR`, `HEADER_START`; `__all__` |
| `src/pynteracta_dtm/views.py` | nuovo, pubblico | `PullResult`, `ViewCheck`, `ViewDiff`; `pull_views()`, `check_views()`, `diff_views()`, `to_json()`; `__all__` |
| `src/pynteracta_dtm/resources/guide.md` | nuovo | la guida generica, in inglese |
| `src/pynteracta_dtm/resources/content_agents.md`, `content_claude.md` | nuovo | le tracce scritte come `AGENTS.md` e `CLAUDE.md` nel repository dei contenuti. Nel pacchetto hanno un altro nome, perché un `CLAUDE.md` sotto `src/` sarebbe letto come istruzioni di questo repository |
| `src/pynteracta_dtm/cli/_common.py` | modificato | `EXIT_INVALID_VIEWS = 7`, `EXIT_DIFFERENCES = 8`; `view_errors(state)`: come `auth_errors`, più `UnknownViewError` → 2 e `OSError` → 1 |
| `src/pynteracta_dtm/cli/content.py` | nuovo | gruppo `content` con `init`; comando `guide`, registrato sulla radice |
| `src/pynteracta_dtm/cli/views.py` | nuovo | gruppo `views` con `pull`, `check`, `diff` |
| `src/pynteracta_dtm/cli/__init__.py` | modificato | registra i due gruppi e `guide` |
| `tests/unit/bigquery_fakes.py` | modificato | `FakeObject` guadagna `view_query`, `legacy`, `description`; il client finto accetta prove a secco programmate per testo (`dry_runs: dict[str, FakeQuery]`, altrimenti `query_result`) e una modalità `dry_runs_only`, in cui `query` senza `dry_run` è vietata come una scrittura. I predefiniti lasciano identici i test esistenti |
| `tests/unit/conftest.py` | modificato | fixture `views_bigquery` (client finto in modalità `dry_runs_only`) e `content_repo` (cartella temporanea, profilo con `content_dir`) |
| `tests/unit/test_content_files.py`, `test_content_init.py`, `test_guide.py` | nuovo | formato dei file, `content init`, guida |
| `tests/unit/test_sql_references.py` | nuovo | riferimenti e `;` finale |
| `tests/unit/test_views_pull.py`, `test_views_check.py`, `test_views_dependencies.py`, `test_views_diff.py` | nuovo | i tre comandi e le dipendenze |
| `tests/unit/test_views_errors.py`, `test_views_secrets.py`, `test_views_library.py`, `test_views_isolation.py` | nuovo | errori comuni e scritture vietate, log, libreria, isolamento |
| `tests/unit/test_docs_site.py` | modificato | pagine nuove |
| `tests/integration/test_views_live.py`, `tests/integration/conftest.py` | nuovo, modificato | facoltativo: `pull` in una cartella temporanea, `check`, `check --published`, `diff` |
| `docs/views.md`, `docs/api/views.md` | nuovo | guida all'uso e riferimento API di `content` e `views` |
| `docs/configuration.md`, `docs/index.md`, `README.md`, `mkdocs.yml`, `CONTRIBUTING.md` | modificato | uso di `content_dir`, superficie del pacchetto, navigazione, variabile dei test di integrazione |
| `specs/prd.md` | modificato | in chiusura: RF-015…RF-018, RF-020 (in parte) e RF-024 precisati, RF-023d, storia |

`catalog.py`, `reading.py` e `config.py` non si toccano. `pyproject.toml` nemmeno: hatchling include
già i file non Python del pacchetto.

## Modello dati e migrazioni

Nessuna modifica al profilo e nessuna migrazione. I tipi pubblici sono dataclass congelate con
`slots`, come in `catalog` e `reading`.

| Tipo | Campi |
|---|---|
| `content.ViewFile` | `name: str`, `path: Path`, `sql: str` (senza intestazione né `;` finale), `description: str \| None`, `header_lines: int` (righe occupate dall'intestazione) |
| `content.InitResult` | `directory: Path`, `created: tuple[str, ...]`, `skipped: tuple[str, ...]` (percorsi relativi) |
| `views.PullResult` | `name`, `outcome: Literal["written", "unchanged", "different", "replaced", "skipped"]`, `reason: str \| None` |
| `views.ViewCheck` | `name`, `outcome: Literal["valid", "invalid"]`, `step: Literal["local", "dry_run"] \| None`, `reason: str \| None`, `estimated_bytes: int \| None`, `over_limit: bool`, `depends_on: tuple[str, ...]`, `affected_by: tuple[str, ...]`, `warnings: tuple[str, ...]` |
| `views.ViewDiff` | `name`, `outcome: Literal["equal", "different", "only_in_file", "unmanaged", "conflict"]`, `changed: tuple[Literal["sql", "description"], ...]`, `reason: str \| None`, `diff: str \| None` |

`to_json` dà gli stessi nomi di campo: il JSON della CLI è l'elenco di questi oggetti.

### File di vista

`read_view_file(path)`:

1. controlla il nome: categorie Unicode L, M, N, Pc, Pd e Zs, da 1 a 1024 byte UTF-8. Il nome si
   normalizza in NFC, perché macOS e git possono dare le lettere accentate scomposte;
2. legge i byte come UTF-8, con o senza BOM; un testo non UTF-8 è un file non valido;
3. tolti gli spazi iniziali, se il testo comincia con `/* pynteracta-dtm` seguito da uno spazio, un
   a capo o `*/`, l'intestazione arriva fino al primo `*/`; se manca `*/` il file non è valido;
4. legge il contenuto con `tomllib`: ammessa solo `description`, di tipo testo. Una descrizione
   vuota vale `None`;
5. toglie un `;` finale. `strip_final_semicolon` usa il tokenizer di `sqlglot`, così un `;` in un
   commento o in un letterale resta.

Ogni problema è una `ViewFileError`, con un motivo che non cita il contenuto del file.

`render_view_file(sql, description)` scrive la descrizione con `tomlkit`, su più righe se ne ha più
di una. Nel testo prodotto ogni `*/` diventa `*/`, che TOML rilegge come `*/`. Una descrizione
con `\r` usa la forma su una riga, perché quella su più righe perderebbe il `\r`. Aggiunge solo l'a
capo finale e, se il SQL pubblicato comincia con l'intestazione, la toglie prima con la stessa
funzione del punto 3, senza interpretarne il TOML.

`same_text(a, b)` confronta le righe dopo aver convertito `\r\n` in `\n`, tolto spazi e tabulazioni a
fine riga e tolto le righe vuote in testa e in coda. `None` vale come testo vuoto.

## Flussi

### Parte comune dei comandi `views`

```text
_target(resolved)          project, custom_dataset, content_dir → ConfigurationError (3)
                           content_dir non è una cartella       → ConfigurationError (3)
                           views/ esiste ma non è una cartella  → ConfigurationError (3)
file                       views/*.sql in ordine di nome
auth.bigquery_client       sessione assente                     → AuthenticationError (4)
list_tables(custom)        negato, assente, rete                → BigQueryError (5)
```

Profilo e file si leggono prima di aprire il client. Il client è uno per comando e si chiude in un
`finally`.

`_published(client, name)` fa `get_table` e restituisce SQL (senza intestazione né `;`),
descrizione e se è in SQL legacy. Il dato sul SQL legacy si prende da `get_table`, non
dall'elenco: se l'elenco non lo riporta, la libreria lo dà per vero.

### `pull`

```text
nomi dati ma non VIEW, o in SQL legacy   → UnknownViewError (2), nessun file scritto
get_table di tutte le viste scelte       (tutta la rete prima della prima scrittura)
per ogni vista, in ordine di nome:
  MATERIALIZED_VIEW o SQL legacy         → skipped, con il motivo
  file assente                           → atomic(path)            → written
  un altro file ha lo stesso percorso    → different, con il motivo (nomi che differiscono solo
                                           per le maiuscole); anche con --force
  SQL e descrizione uguali               → unchanged
  altrimenti                             → different, oppure con --force atomic(path) → replaced
OSError in scrittura                     → sale al chiamante; CLI: 1
```

L'ordine dei primi due passi sul file conta: "assente" vuol dire che il nome non è nell'elenco della
cartella e che il percorso non esiste. Così su un disco che non distingue le maiuscole `foo` non
sostituisce `Foo.sql`.

### `check` dei file

```text
nome dato senza file                     → UnknownViewError (2), prima della rete
per ogni file di views/:
  read_view_file, check_read_only        → errore: invalid, step local
  table_references                       → riferimenti al dataset personalizzato
cicli tra i file                         → invalid, step local, con i nomi del ciclo
list_tables(custom)
get_table delle viste pubblicate senza file da cui le viste mostrate dipendono → le dipendenze si
  seguono anche attraverso di loro; se il loro SQL non si analizza, un avviso
da provare = viste nominate (o tutte) + i file da cui dipendono, anche tramite altri
prova a secco di ogni file da provare ancora valido
get_table delle viste pubblicate che hanno un file e da cui un'altra dipende → avvisi
affected_by = viste non valide raggiungibili lungo le dipendenze
restituisce gli esiti delle sole viste nominate (o di tutte)
```

Tutti i file si leggono sempre, anche con dei nomi: costa poco e serve a dipendenze e cicli.

Una dipendenza è un riferimento al dataset personalizzato, senza progetto o con quello del profilo,
il cui nome è un file di `views/` o una vista standard pubblicata. Un riferimento a una tabella, a
`INFORMATION_SCHEMA` o con un carattere jolly non lo è.

### `check --published`

```text
list_tables(custom)
nome dato che non è una vista standard   → UnknownViewError (2), prima della prova a secco
get_table di ogni vista                  → SQL per le dipendenze; le viste in SQL legacy escono
prova a secco di SELECT * FROM `progetto`.`dataset`.`vista`
affected_by come sopra
```

Se `sqlglot` non sa analizzare il SQL di una vista pubblicata, la vista si prova lo stesso: le
dipendenze restano vuote e un avviso dice che non si sono potute ricavare.

### Prova a secco

```text
QueryJobConfig(dry_run=True, use_query_cache=False, maximum_bytes_billed=max_bytes_billed)
  tipo diverso da SELECT                 → invalid, step dry_run
  BadRequest, NotFound                   → invalid, step dry_run, motivo di BigQuery
  bytesBilledLimitExceeded               → valid, over_limit, stima sconosciuta
  Forbidden, rete, altro                 → BigQueryError (5), nessun esito
  riuscita                               → valid, con la stima e il confronto con il tetto
```

`NotFound` è un rifiuto del SQL: la vista cita una tabella che non c'è più. Il dataset
personalizzato è già stato letto con `list_tables`, quindi un suo problema è emerso prima.

Il testo inviato ha, al posto dell'intestazione, altrettante righe vuote: le posizioni `[riga:colonna]`
nei messaggi di BigQuery corrispondono così alle righe del file.

### `diff`

```text
nome dato senza file né vista standard   → UnknownViewError (2)
unione dei nomi dei file e delle viste standard pubblicate, in ordine:
  solo vista                             → unmanaged
  file, e il nome è di un oggetto non VIEW o in SQL legacy → conflict
  solo file, valido                      → only_in_file
  solo file, non valido                  → conflict
  tutti e due, SQL e descrizione uguali  → equal
  tutti e due, file non valido           → conflict, con il motivo
  altrimenti                             → different, changed, diff unificato
```

L'uguaglianza si controlla prima della validità del SQL: una vista pubblicata che `sqlglot` non sa
leggere, appena importata da `pull`, risulta uguale e non in conflitto.

Il confronto riga per riga va dal pubblicato (`---`) al file (`+++`): le righe con `+` sono ciò che
la pubblicazione aggiungerebbe. SQL e descrizione hanno ciascuno il proprio blocco.

## Interfaccia

```text
pynteracta-dtm content init
pynteracta-dtm guide
pynteracta-dtm views pull  [NAMES]... [--force]
pynteracta-dtm views check [NAMES]... [--published]
pynteracta-dtm views diff  [NAMES]... [--exit-code]
```

| Comando | Colonne della tabella |
|---|---|
| `views pull` | View, Outcome, Reason |
| `views check` | View, Outcome, Step, Estimated bytes, Affected by, Reason |
| `views diff` | View, Outcome, Changed, Reason; poi i blocchi di differenze |

- Gli avvisi vanno su standard error, uno per riga, con il nome della vista. Il JSON di `check` li
  ha anche nel campo `warnings`.
- `check` segnala su standard error le viste con la stima oltre il tetto; in tabella la stima porta
  `(over limit)`.
- Motivi e nomi si stampano alla lettera: ci pensa `print_table`, quindi senza
  `rich.markup.escape`. Le differenze si stampano con `typer.echo`, senza Rich.
- Codici di uscita: 0, 1 (scrittura non riuscita), 2, 3, 4, 5, 7 (`check`), 8 (`diff --exit-code`).

Superficie pubblica della libreria:

```python
content.init_content(resolved) -> InitResult
content.guide_text() -> str
content.read_view_file(path) -> ViewFile
views.pull_views(resolved, names=(), *, force=False) -> list[PullResult]
views.check_views(resolved, names=(), *, published=False) -> list[ViewCheck]
views.diff_views(resolved, names=()) -> list[ViewDiff]
```

## Configurazione

Nessuna variabile nuova per lo strumento: `PYNTERACTA_DTM_CONTENT_DIR` esiste già.

| Variabile | Uso | Predefinito |
|---|---|---|
| `DTM_IT_CUSTOM_DATASET` | solo per i test di integrazione: dataset personalizzato del progetto di prova | nessuno: senza, i test delle viste saltano |

## Sicurezza e dati personali

- **RNF-004**: i soli metodi del client usati sono `list_tables`, `get_table`, `query` con
  `dry_run=True` e `close`. `QueryJobConfig` si costruisce in un solo punto. Il client finto dei test
  fa fallire ogni altro metodo e ogni `query` non a secco.
- **RNF-005**: tutte le chiamate sono letture e usano `READ_RETRY`.
- **RNF-006**: ogni prova a secco porta `maximum_bytes_billed`.
- **RNF-001, RNF-007**: gli eventi `views.pulled`, `views.dry_run`, `views.checked`, `views.diffed` e
  `content.initialized` portano dataset, nomi delle viste, id dei job, byte, conteggi ed esiti. Mai
  SQL, descrizioni, motivi di BigQuery o percorsi. I motivi vanno solo nell'esito, cioè all'utente.
  Il logger di `sqlglot` resta silenziato anche in `table_references` e `strip_final_semicolon`.
- **File locali**: i percorsi nascono da `content_dir/views/` e da un nome convalidato, che non può
  contenere `/`, `\` o `.`. `content init` crea i file in modo esclusivo (`open(…, "x")`): un file
  comparso nel frattempo, o un collegamento simbolico, non si sovrascrive.
- **RNF-003**: guida, tracce, test e documentazione usano `example-project`, `example_read`,
  `example_custom` e viste `example_*`.
- **RNF-009**: BigQuery finto; la guardia di rete resta attiva.
- **RNF-012**: nessun uso nuovo di `pynteracta`.

## Test di caratterizzazione

| Codice esistente | Comportamento da fissare | Test previsto |
|---|---|---|
| Scrittura atomica in `export.py`, spostata in `_files` | file precedente intatto a metà scrittura, cartelle create e tolte, permessi del file sostituito o della umask | già fissato da `test_export_formats.py`, che deve restare verde senza modifiche |
| `_bigquery._translate`, da cui si estrae il motivo | testi fissi; con `report_reason` il primo motivo di BigQuery | già fissato da `test_bigquery_errors.py`; si aggiunge prima della modifica il caso di un `BadRequest` senza elenco di errori, se manca |
| `bigquery_fakes.py` | i test di catalogo e lettura | la suite esistente, verde senza modifiche |

## Strategia di test

| Criterio | Test previsto | Tipo |
|---|---|---|
| 06-C01 | `test_content_init.py`: cartella assente → creata con i tre elementi, `AGENTS.md` cita la guida, `CLAUDE.md` richiama `AGENTS.md`; secondo giro con `AGENTS.md` modificato → byte identici e saltato; cartella con altri file → solo ciò che manca; senza `content_dir` → 3; con la sola opzione `--content-dir` → 0; nessun client costruito | unitario |
| 06-C02 | `test_guide.py`: testo con i comandi richiesti e il rimando ad `AGENTS.md`; ogni comando citato esiste nell'app; JSON con versione e testo; nessun profilo letto, anche con un file di configurazione illeggibile | unitario |
| 06-C03 | `test_views_pull.py`: due viste e una tabella → due file con il contenuto atteso; descrizione vuota → nessuna intestazione; nomi con trattino, spazio e lettera accentata → file accettati da `check`; dataset vuoto → 0. `test_content_files.py`: scrittura e rilettura danno la stessa descrizione con `*/`, virgolette, barre rovesciate, più righe, `\r\n` e caratteri di controllo | unitario |
| 06-C04 | `test_views_pull.py`: parametrizzato su differenze invisibili → invariata, data di modifica uguale; SQL o descrizione diversi → diversa, byte identici, avviso, 0; `--force` → sostituita; nome sconosciuto, di tabella, di vista materializzata → 2, nessun file; scrittura che fallisce alla seconda vista → 1, primo file presente, nessun temporaneo; SQL pubblicato con intestazione → file senza, poi `diff` uguale; nomi che differiscono per le maiuscole con un disco simulato che non le distingue → primo file intatto anche con `--force` | unitario |
| 06-C05 | `test_views_pull.py`: vista materializzata e vista legacy → saltate con motivo e avviso; il dataset di lettura non compare in nessuna chiamata registrata | unitario |
| 06-C06 | `test_views_check.py`: parametrizzato sui casi del criterio, più intestazione non chiusa, `description` non testo, file non UTF-8 → invalid, step `local`, motivo, nessuna prova a secco per quel file, 7; file non `.sql` e sottocartelle ignorati; commento normale in testa → SQL valido | unitario |
| 06-C07 | `test_views_check.py`: configurazione della prova a secco (nessun dataset predefinito, tetto); `BadRequest` e `NotFound` su una vista → motivo, le altre controllate, 7; tutte valide → 0 con le stime; stima oltre il tetto → valida e segnalata; `bytesBilledLimitExceeded` → valida, oltre il tetto; `;` finale → tolto; righe vuote al posto dell'intestazione | unitario |
| 06-C08 | `test_views_check.py`: `--published` prova una lettura per vista standard, anche con `views/` pieno di file non validi; una non valida → 7; nomi sconosciuti, di tabella o di vista legacy → 2 senza prove a secco | unitario |
| 06-C09 | `test_views_dependencies.py`: catena A → B → C con riferimenti con e senza progetto; dataset di lettura escluso; file di B diverso o B non pubblicata → avviso su A; ciclo di due file e vista che cita sé stessa → non valide, 7; `check A` → prove a secco di A, B e C, un solo esito, 0; SQL pubblicato non analizzabile → avviso. `test_sql_references.py`: backtick, unioni, sottoquery, `WITH` omonimi, pipe, jolly | unitario |
| 06-C10 | `test_views_diff.py`: i cinque esiti in un solo repository; `changed` per SQL, descrizione, entrambi; differenza unificata in tabella e in JSON; vista materializzata senza file assente; intestazione nel SQL pubblicato → solo `description` | unitario |
| 06-C11 | `test_views_diff.py`: 0 con differenze; con `--exit-code` 8 per ogni esito diverso da uguale e 0 se tutti uguali; nome sconosciuto → 2 | unitario |
| 06-C12 | `test_views_errors.py`: parametrizzato sui tre comandi e `check --published`: ogni campo mancante, `content_dir` assente o file → 3 con il campo, nessun client; sessione assente → 4; `Forbidden` e rete su `list_tables`, `get_table` e prova a secco → 5, standard output vuoto | unitario |
| 06-C13 | `test_views_errors.py`: sui quattro giri, metodi chiamati ⊆ {`list_tables`, `get_table`, prova a secco, `close`}; ogni prova a secco ha il tetto; nessuna destinazione | unitario |
| 06-C14 | `test_views_secrets.py`: log `DEBUG` con SQL, descrizioni e motivo di BigQuery che contengono un'email e un segnaposto riconoscibile → assenti dai record di log; nomi, conteggi ed esiti presenti | unitario |
| 06-C15 | `test_views_library.py`: `json.loads(stdout)` per i comandi, con le chiavi esatte di ogni tipo; motivo con parentesi quadre intero anche in tabella | unitario |
| 06-C16 | `test_views_library.py`: risultati da Python uguali al JSON della CLI; niente su standard output; `UnknownViewError` deriva da `DtmError`; `__all__` dei due moduli | unitario |
| 06-C17 | `test_views_isolation.py`: guardia di rete attiva; guida e tracce senza progetti o dataset diversi da quelli finti | unitario |
| 06-C18 | `test_docs_site.py`: pagine presenti e in navigazione, `content_dir` in `configuration.md`, README e home citano i comandi; costruzione rigorosa | unitario |

Fuori dal giro normale, `tests/integration/test_views_live.py` fa il giro completo su un progetto
reale, in sola lettura.

## Scelte tecniche

| Scelta | Alternative scartate | Motivo |
|---|---|---|
| Due moduli, `content` (disco) e `views` (BigQuery) | Un solo `views.py` | Le tabelle e le esportazioni dichiarate useranno `content`; il formato dei file si prova senza client finto |
| `list_tables` più un `get_table` per vista | `INFORMATION_SCHEMA.VIEWS` | La query su `INFORMATION_SCHEMA` ha un costo minimo fatturato e crea un job non a secco |
| Prova a secco propria di `views` | Riusare `reading.dry_run` con un'opzione | Senza dataset predefinito, con il tetto, un client per tutto il giro e il rifiuto come esito e non come eccezione: condividerebbe solo poche righe |
| Prova a secco della sola lettura | Prova a secco di `CREATE VIEW` | Il testo inviato resta sempre una lettura (RNF-004) |
| Pubblicate provate con `SELECT * FROM vista` | Prova del SQL pubblicato | È ciò che fa chi usa la vista |
| `_files.atomic` condiviso | Importare `export._atomic`; riscriverlo | `content` e `views` non devono dipendere dall'export |
| Dipendenze con `sqlglot` | Espressioni regolari; `referenced_tables` della prova a secco | `referenced_tables` elenca anche le tabelle sotto le viste e manca quando la prova fallisce, cioè quando serve |
| Cicli con una visita in profondità scritta a mano | `graphlib` | `graphlib` segnala un ciclo solo, qui servono tutte le viste coinvolte |
| Guida e tracce come file del pacchetto, lette con `importlib.resources` | Testi nel codice Python | Si leggono e si correggono come Markdown |
| Nomi degli esiti in inglese | Italiano | Deroga sulla lingua della CLI |

## Rischi

- **La prova a secco con il tetto può essere rifiutata** da BigQuery se la stima lo supera, invece di
  dare la stima. Non l'ho verificato su un progetto reale. In quel caso la vista resta valida e oltre
  il tetto, ma `estimated_bytes` è `null`. Il test di integrazione lo controlla con un tetto di 1 byte;
  se succede davvero, il criterio 06-C07 va precisato.
- **Permesso mancante su una sola tabella citata da una vista** → tutto il `check` esce con 5, come
  chiede la spec. BigQuery può rispondere così anche per un progetto scritto male. Il messaggio nomina
  la vista.
- **Molte viste**: una o due richieste per vista, in sequenza. Accettato; si può parallelizzare dopo.
- **`sqlglot` non riconosce una lettura valida** → il file risulta non valido nel passo locale, come
  in `query`. Decisione della spec 05.
- **Riferimenti ingannevoli**: una colonna ripetuta citata come `alias.colonna` sembra una tabella del
  dataset `alias`. Conta solo se l'alias ha il nome del dataset personalizzato, e comunque il nome
  deve essere quello di una vista.
- **Nomi molto lunghi**: BigQuery ammette 1024 byte, i dischi di solito 255 → la scrittura fallisce
  con codice 1.
- **La guida invecchia** rispetto ai comandi → un test controlla che ogni comando citato esista.
- **Le docstring finiscono nel sito pubblico** → non citano id di requisiti o criteri; lo controlla già
  `test_docs_site.py`.
