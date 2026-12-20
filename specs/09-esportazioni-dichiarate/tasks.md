# Task 09 – Esportazioni dichiarate: `export check` ed `export run`

Stato: approvati
Spec: [spec.md](spec.md) · Piano: [plan.md](plan.md)

Nota sui controlli:
- Alla fine di ogni task i controlli bloccanti della Configurazione SDD sono verdi, compresa la soglia di copertura (85 %).
- I test si scrivono prima del codice e si vedono fallire.
- Ogni test porta `@pytest.mark.criterio("<id>")` del criterio che dimostra.
- Valori finti (RNF-003): `example-project`, `example_read`, `example_custom`, viste, tabelle ed esportazioni `example_*`, fuso `Europe/Rome` solo come nome IANA di esempio, cartelle temporanee.
- Le docstring dei moduli pubblici finiscono nel sito: non citano id di requisiti o criteri.
- "Riga 09-Cnn" rimanda alla strategia di test del piano.

## Elenco

### [x] T01 – Parti da riusare, senza cambiare comportamento

- Criteri: caratterizzazione prevista dal piano, prima di 09-C01, 09-C07, 09-C08 e 09-C10
- Dipende da: nessuno
- Test:
  - un test nuovo in `test_reading_library.py`: `QueryPages` con `client=None` legge tutte le pagine, lascia l'evento `reading.query_done` e non chiude nulla, anche con `close()`. È un test di caratterizzazione: deve essere verde subito;
  - `test_materialize_plan.py`, `test_tables_declarations.py`, `test_tables_check.py` e `test_reading_*.py` restano verdi senza modifiche;
  - `test_export_formats.py`: le due chiamate a `_write_atomic` cambiano nome, le attese no.
- Passi:
  1. Scrivere il test di `QueryPages` e vederlo verde.
  2. Spostare `_source_state` da `materialize.py` a `_views.py` come `source_state`.
  3. In `_tables.py`: aggiungere `lower_limit(limit, asked)`, a cui `effective_limit` delega, ed estrarre `source_file_problem(target, source)` da `local_problem`. Testi e firme esistenti restano uguali.
  4. Rinominare `export._write_atomic` in `write_pages`, fuori da `__all__`, e aggiornare le due chiamate nei test.

### [x] T02 – Campo `export_dir` del profilo

- Criteri: 09-C12 (profilo)
- Dipende da: nessuno
- Test: `test_config_validation.py`, `test_config_write.py` e `test_cli_config.py`:
  - `export_dir` senza valore predefinito, con `~` espanso;
  - si legge da file, variabile `PYNTERACTA_DTM_EXPORT_DIR` e opzione globale `--export-dir`, con la precedenza degli altri campi;
  - `config set`, `config get` e `config show` con la provenienza;
  - un file di configurazione senza la chiave resta valido.
- Passi:
  1. Aggiungere `export_dir` agli elenchi dei campi percorso nei test e vederli fallire.
  2. Aggiungere il campo a `config.Profile`, al validatore dei percorsi e a `_PATH_FIELDS`.
  3. Aggiungere l'opzione globale `--export-dir` in `cli/__init__.py`.

### [x] T03 – `content init` e traccia di `AGENTS.md`

- Criteri: 09-C23
- Dipende da: nessuno
- Test: `test_content_init.py`:
  - `exports/` in una cartella nuova e in una con `views/` e `tables/` già presenti;
  - saltata, e lasciata com'è, se esiste;
  - `exports` che è un file → 3, senza toccarlo;
  - la traccia ha la sezione sulle esportazioni.
- Passi:
  1. Aggiornare l'elenco atteso e scrivere i test nuovi; vederli fallire.
  2. Aggiungere `EXPORTS_DIR` a `content.py` e far creare `exports/` a `init_content`.
  3. Aggiungere a `resources/content_agents.md` la sezione sulle esportazioni: che cosa si scrive su file, chi usa i file, per quanto si tengono, quale timer lancia il comando.

### [x] T04 – Dichiarazioni e controllo locale

- Criteri: 09-C05 (casi locali), 09-C06
- Dipende da: T01
- Test: `tests/unit/test_exports_declarations.py`:
  - parametrizzato sui casi locali della riga 09-C05, ognuno con il motivo atteso: TOML, chiavi, `format`, `dated` non booleano, fuso, `timezone` senza `dated = true`, intero non positivo e `bool` come intero, `source` senza file, file della vista non valido, dichiarazione della tabella non valida;
  - tipo dell'origine: vista, tabella, e vista quando ci sono tutti e due i file;
  - nome del file per ogni formato, con e senza `dated`; `zone` predefinita;
  - doppioni della riga 09-C06, anche a meno di maiuscole: non valide tutte e due, il motivo nomina l'altra;
  - file non `.toml` e sottocartelle ignorati.
- Passi:
  1. Scrivere i test e vederli fallire; aggiungere `ContentRepo.write_export` a `tests/unit/conftest.py`.
  2. Aggiungere `ExportDeclarationError` e `UnknownExportError` a `exceptions.py`.
  3. Scrivere `_exports.py`: cartelle e bersaglio, elenco e lettura delle dichiarazioni, tipo dell'origine, controllo locale, nome del file, doppioni, orologio.
  4. Scrivere `exports.py` con `ExportDeclaration` e il suo `__all__`.

### [x] T05 – `export check` nella libreria

- Criteri: 09-C05 (prova a secco), 09-C08 (`check`), 09-C21 (libreria del formato)
- Dipende da: T04
- Test: `tests/unit/test_exports_check.py`:
  - prova a secco rifiutata, anche per un'origine non pubblicata → non valida, con il motivo di BigQuery;
  - stima oltre il tetto → avviso ed esito valido;
  - tetto dichiarato più basso usato nella prova; più alto → avviso e tetto del profilo;
  - libreria del formato assente → `ConfigurationError` prima di costruire il client;
  - nome senza dichiarazione → `UnknownExportError` prima della rete;
  - nessuna dichiarazione valida localmente, o `exports/` assente → nessun client costruito;
  - funziona senza `export_dir` nel profilo.
- Passi:
  1. Aggiungere a `tests/unit/conftest.py` la fixture `exports_bigquery` e l'orologio delle esportazioni in `clock`; scrivere `tests/unit/exports_helpers.py` sopra `tables_helpers`.
  2. Scrivere i test e vederli fallire.
  3. Aggiungere a `_exports.py` la prova a secco della lettura (`try_read`) e il log degli esiti.
  4. Scrivere `ExportCheck`, `check_exports` e `to_json` in `exports.py`, con l'evento `exports.checked`.

### [x] T06 – Piano: azioni, avvisi sull'origine e tetto

- Criteri: 09-C03 (piano), 09-C07 (avvisi), 09-C08 (piano), 09-C09, 09-C15 (sole letture)
- Dipende da: T02, T05
- Test: `tests/unit/test_exports_plan.py`:
  - le righe 09-C07, 09-C08 e 09-C09, nel piano della libreria;
  - `source_kind` "table" per un'origine dichiarata in `tables/`;
  - nome del file e giorno nel piano, con l'orologio simulato;
  - il client riceve solo `list_tables`, `get_table` e prove a secco; `export_dir` non viene creata;
  - senza `export_dir` → `ConfigurationError` prima della rete;
  - `executable` ed `empty`.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. Scrivere in `export_run.py` i tipi `DeclaredExport` ed `ExportPlan`.
  3. Scrivere `plan_exports`: controlli di `check_exports`, avvisi sull'origine con `_views.source_state` e i contrassegni, azione, evento `exports.planned`.

### [x] T07 – Esecuzione: file, formati e nomi

- Criteri: 09-C01, 09-C02, 09-C03 (lettura), 09-C04, 09-C14 (sostituzione e permessi)
- Dipende da: T06
- Test: `tests/unit/test_exports_run.py`: le righe 09-C01, 09-C02, 09-C03 e 09-C04 del piano, più:
  - un file esistente con permessi `0600` è sostituito e resta `0600`; uno nuovo segue la umask;
  - durante la scrittura il file di prima è ancora quello vecchio;
  - `export_dir` mancante è creata con le cartelle che la contengono;
  - l'estensione scelta per ogni formato è quella che `export.export_format` riconosce.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. Aggiungere `ExportPlanError` a `exceptions.py` e `ExportReport` a `export_run.py`.
  3. Scrivere `run_exports` per il caso riuscito: preparazione della cartella, un solo client, job con il tetto e senza destinazione, pagine con `reading.QueryPages`, scrittura con `export.write_pages` dentro `_files.atomic`.
  4. Aggiungere gli eventi `exports.export` ed `exports.done`.

### [x] T08 – Fallimenti, sessione e interruzione

- Criteri: 09-C10 (esiti), 09-C11 (esiti), 09-C12 (cartella non scrivibile), 09-C14 (interruzione)
- Dipende da: T07
- Test: `tests/unit/test_exports_failures.py`:
  - la riga 09-C10 nella libreria: per ogni tipo di fallimento della seconda di tre, esiti scritta, fallita, scritta; `failure` atteso; file precedente identico; nessun file temporaneo;
  - `AuthenticationError` alla seconda → restanti "not_attempted", `ExportStoppedError` con il resoconto;
  - `KeyboardInterrupt` a una pagina → quella "failed", restanti "not_attempted", resoconto, nessun file temporaneo;
  - `export_dir` che è un file o non è scrivibile → `OSError` senza job;
  - una destinazione che è una cartella → "failed" senza job per quella.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. Aggiungere `ExportStoppedError` a `exceptions.py`.
  3. Classificare gli errori di ogni esportazione in `run_exports` (`bigquery`, `cost`, `file`, `format`) e proseguire con la successiva.
  4. Fermare il giro per sessione e per interruzione, con le restanti non tentate e il resoconto nell'eccezione.

### [x] T09 – JSON e interfaccia della libreria

- Criteri: 09-C19 (libreria), 09-C20
- Dipende da: T08
- Test: `tests/unit/test_exports_library.py`: le righe 09-C19 e 09-C20 del piano:
  - chiavi esatte di `exports.to_json` e di `export_run.to_json` per piano e resoconto, in ordine di nome, con `day` in ISO 8601 e senza `failure`;
  - le tre funzioni non scrivono sullo standard output e non leggono lo standard input;
  - un piano non eseguibile, o di un altro progetto, dataset o cartella → `ExportPlanError` senza richieste;
  - `__all__` dei due moduli.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. Scrivere `export_run.to_json` e completare `__all__` e docstring dei due moduli pubblici.
  3. Rifiutare in `run_exports` il piano non eseguibile o di un altro profilo.

### [x] T10 – Comando `export check`

- Criteri: 09-C05 (CLI), 09-C06 (CLI), 09-C08 (`check`), 09-C19 (`check`), 09-C21
- Dipende da: T05
- Test: `tests/unit/test_exports_cli.py`, per `export check`:
  - una dichiarazione non valida → 7, con tutte le esportazioni riportate; tutte valide → 0;
  - avvisi su standard error; tabella e JSON;
  - campi del profilo mancanti → 3; libreria del formato assente → 3 con il comando di installazione, senza client;
  - sessione assente → 4; errore di `list_tables` → 5; nome senza dichiarazione → 2;
  - `exports/` assente o vuota → 0.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. Aggiungere `export_errors()` a `cli/_common.py` e aggiornare il commento del codice 7.
  3. Scrivere `cli/export.py` con il gruppo `export` e il comando `check`; registrarlo in `cli/__init__.py`.

### [x] T11 – Comando `export run`

- Criteri: 09-C09 (CLI), 09-C10 (codici), 09-C11 (codice 4), 09-C12 (codici 3 e 1), 09-C15, 09-C16, 09-C19 (`run`), 09-C21
- Dipende da: T09, T10
- Test: `tests/unit/test_exports_cli.py`, per `export run`:
  - le righe 09-C15 e 09-C16 del piano;
  - piano non eseguibile → 7, poi 6, senza job né file;
  - codici dopo l'esecuzione: 5, 6, 1 e 2 secondo la prima fallita in ordine di nome; 4 per la sessione, con il comando di login, anche dopo un altro fallimento;
  - senza `export_dir` → 3 anche con `--dry-run`; cartella non scrivibile → 1 senza job;
  - un solo oggetto JSON in ogni caso; in tabella il piano e poi il resoconto.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. Scrivere il comando `run`: piano, uscita per il piano non eseguibile, `--dry-run`, nessuna dichiarazione.
  3. Scrivere il resoconto e `_run_code`, con i messaggi finali.

### [x] T12 – Sole letture, disco, segreti e isolamento

- Criteri: 09-C13, 09-C17, 09-C18, 09-C22, 09-C25 (test normali)
- Dipende da: T11
- Test:
  - `tests/unit/test_exports_isolation.py`: le righe 09-C13, 09-C22 e 09-C25 del piano, su tutti gli scenari di T07, T08 e T11;
  - `tests/unit/test_exports_secrets.py`: le righe 09-C17 e 09-C18 del piano.
- Passi:
  1. Scrivere i test e vederli fallire dove il codice non li soddisfa ancora.
  2. Correggere log e messaggi che riportano ciò che non devono.

### [x] T13 – Guida per l'agente

- Criteri: 09-C24 (guida)
- Dipende da: T11
- Test: `tests/unit/test_guide.py`:
  - il gruppo `export` tra i comandi citati, che esistono tutti;
  - la sezione sulle esportazioni copre `exports/`, le chiavi, i formati, il nome dei file, `export_dir`, `export check`, `export run` e `--dry-run`;
  - dice che l'agente lancia `export run` solo su richiesta e non legge i file esportati di sua iniziativa;
  - la tabella dei codici nomina `export check` ed `export run` al 6 e al 7;
  - l'esempio di dichiarazione è valido.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. Aggiungere a `resources/guide.md` la sezione sulle esportazioni e aggiornare "What you work with" e la tabella dei codici.

### [x] T14 – Documentazione pubblicata

- Criteri: 09-C24 (sito), 09-C25 (valori finti negli esempi)
- Dipende da: T09, T11
- Test: `tests/unit/test_docs_site.py`:
  - `exports/index.html` e `api/exports/index.html` esistono e sono nella navigazione;
  - la pagina API documenta `check_exports`, `plan_exports`, `run_exports` e i loro tipi;
  - `docs/exports.md` parla di dati personali nei file e di conservazione a carico dell'ente;
  - `docs/configuration.md` descrive `export_dir`;
  - gli esempi usano solo valori finti; la costruzione rigorosa riesce.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. Scrivere `docs/exports.md` e `docs/api/exports.md`, e aggiungerle a `mkdocs.yml`.
  3. Aggiornare `docs/configuration.md` con `export_dir`.
  4. Aggiornare `docs/index.md`, `docs/views.md`, `docs/tables.md` e `README.md` dove elencano comandi, cartelle e timer.

### [x] T15 – Test di integrazione delle esportazioni

- Criteri: 09-C25 (test dal vivo escluso e saltato), verifica manuale della spec
- Dipende da: T11
- Test:
  - `tests/unit/test_exports_isolation.py`: senza `DTM_IT_ALLOW_WRITES` il test dal vivo salta, e il giro normale non lo raccoglie;
  - `tests/integration/test_exports_live.py`: una vista di righe finte e una tabella con il prefisso riservato, esportate nei quattro formati in una cartella temporanea; righe e colonne dei file; l'ordine delle righe osservato.
- Passi:
  1. Scrivere il test unitario e vederlo fallire.
  2. Scrivere il test dal vivo, che si ferma se un nome esiste già.
  3. Scrivere la pulizia: solo ciò che l'esecuzione ha creato su BigQuery, anche in caso di errore.
  4. Descrivere il test in `CONTRIBUTING.md` e in `tests/integration/conftest.py`.

### [x] T16 – Prova di esportazione sul datamart reale (manuale, facoltativa)

- Criteri: verifica manuale della spec (facoltativa)
- Dipende da: T12, T15
- Chi: maintainer
- Cosa fare: con la sessione aperta, lanciare `tests/integration/test_exports_live.py` con le variabili `DTM_IT_*` e `DTM_IT_ALLOW_WRITES=1`. Il test crea nel dataset personalizzato oggetti con il prefisso `zz_pynteracta_dtm_test_` e alla fine li elimina: controllare che non ne restino. Annotare qui, senza nomi o valori reali:
  - se i quattro file hanno le righe e le colonne attese, per la vista e per la tabella;
  - se l'ordine delle righe di una vista con `ORDER BY` si ritrova nel file;
  - se i byte fatturati riportati corrispondono a quelli del job.

  Se un esito contraddice la spec o il piano, fermarsi prima di T17 e correggerli in un task aggiunto.
- Esito: fatto il 2026-12-20 da Claude su richiesta del maintainer, 4 test passati, nessun oggetto di prova rimasto.
  - File: per la vista e per la tabella i quattro formati hanno le due colonne e le due righe attese; l'esportazione con `dated` ha il giorno nel nome.
  - Ordine: le righe di una vista con `ORDER BY` si ritrovano nel file nello stesso ordine (3 righe su 3). È un'osservazione su un esempio piccolo: la documentazione continua a non garantirlo.
  - Byte fatturati: il resoconto riporta 0, come il job riletto a parte. Il test stesso non è riuscito a rileggere il job (`NotFound`): `get_job` non passa la località, e il dataset di prova non sta nella località predefinita. È un difetto del solo test, non dello strumento: corretto passando la località del dataset; rilanciato, il test rilegge il job e trova 0 byte fatturati, come il resoconto.
  - I job delle esportazioni non hanno una destinazione propria (solo quella anonima dei risultati) e portano il tetto del profilo.

  Nessuna correzione a spec, piano o codice.

### [x] T17 – Chiusura: PRD e documenti

- Criteri: requisiti nuovi della spec
- Dipende da: T12, T13, T14, T15; se T16 è stato fatto, dal suo esito
- Test: nessuno. Si verifica rileggendo il PRD contro la sezione "Requisiti nuovi" della spec, e con i controlli bloccanti, `uv run mkdocs build --strict` e `uv run pre-commit run --all-files`.
- Passi:
  1. In `specs/prd.md`:
     - confermare e precisare RF-022;
     - precisare RF-001 (`export_dir`), RF-015 (`exports/`), RF-024, RF-023c e RF-023d;
     - precisare §6 per i file esportati;
     - aggiornare l'elenco dei requisiti confermati e la storia.
  2. Rileggere `CLAUDE.md`: lo Stack non cambia, perché non ci sono dipendenze nuove.
  3. Se T16 è stato fatto, riportare in `docs/exports.md` gli esiti che interessano chi usa lo strumento.

## Copertura dei criteri

| Criterio | Task |
|---|---|
| 09-C01 | T01, T07 |
| 09-C02 | T07 |
| 09-C03 | T06, T07 |
| 09-C04 | T07 |
| 09-C05 | T04, T05, T10 |
| 09-C06 | T04, T10 |
| 09-C07 | T01, T06 |
| 09-C08 | T01, T05, T06, T10 |
| 09-C09 | T06, T11 |
| 09-C10 | T01, T08, T11 |
| 09-C11 | T08, T11 |
| 09-C12 | T02, T08, T11 |
| 09-C13 | T12 |
| 09-C14 | T07, T08 |
| 09-C15 | T06, T11 |
| 09-C16 | T11 |
| 09-C17 | T12 |
| 09-C18 | T12 |
| 09-C19 | T09, T10, T11 |
| 09-C20 | T09 |
| 09-C21 | T05, T10, T11 |
| 09-C22 | T12 |
| 09-C23 | T03 |
| 09-C24 | T13, T14 |
| 09-C25 | T12, T14, T15 |
