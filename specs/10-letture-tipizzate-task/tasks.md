# Task 10 – Letture tipizzate: i task

Stato: approvati
Spec: [spec.md](spec.md) · Piano: [plan.md](plan.md)

Nota sui controlli:
- Alla fine di ogni task i controlli bloccanti della Configurazione SDD sono verdi, compresa la soglia di copertura (85 %).
- I test si scrivono prima del codice e si vedono fallire.
- Ogni test porta `@pytest.mark.criterio("<id>")` del criterio che dimostra.
- Valori finti (RNF-003, ADR 0002):
  - progetto e dataset `example-project` ed `example_read`;
  - titoli, nomi, email e community `example_*`, id piccoli inventati;
  - fusi solo come nomi IANA di esempio.

  I nomi delle viste e delle colonne sono quelli reali della piattaforma.
- Le docstring dei moduli pubblici finiscono nel sito: non citano id di requisiti o criteri.
- "Riga 10-Cnn" rimanda alla strategia di test del piano.

## Elenco

### [x] T01 – Parametri della query in `reading`, senza cambiare comportamento

- Criteri: caratterizzazione prevista dal piano, prima di 10-C01 e 10-C02
- Dipende da: nessuno
- Test:
  - test nuovo in `test_reading_query.py`: la prova a secco e il job di `query` e di `preview` di una vista hanno `query_parameters` vuoto, il tetto e il dataset predefinito di oggi. È un test di caratterizzazione: deve essere verde subito;
  - test nuovo in `test_reading_library.py`: `reading._run` con dei parametri li mette nella configurazione della prova a secco e del job;
  - la suite della spec 05 resta verde senza modifiche.
- Passi:
  1. Scrivere il test di caratterizzazione e vederlo verde.
  2. Scrivere il test dei parametri e vederlo fallire.
  3. Aggiungere `parameters` (vuoto di norma) a `_Target.config`, `_dry_run`, `_start` e `_run`.

### [x] T02 – Fuso delle colonne `TIMESTAMP` nel Parquet

- Criteri: 10-C09 (export, parte Parquet)
- Dipende da: nessuno
- Test: `test_export_formats.py`:
  - `write_pages(..., timezone="Europe/Rome")` scrive una colonna `TIMESTAMP` con `tz="Europe/Rome"` e gli stessi istanti;
  - senza `timezone`, `tz="UTC"` come oggi. Il test esistente resta invariato;
  - CSV, JSON e YAML non cambiano con o senza `timezone`.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. Aggiungere `timezone` a `write_pages` e passarlo allo scrittore Parquet, che lo usa in `_arrow_scalar` per `TIMESTAMP`.

### [x] T03 – Eccezioni nuove e controllo degli schemi

- Criteri: 10-C06 (schema), 10-C12 (eccezioni)
- Dipende da: nessuno
- Test:
  - `test_tasks_library.py`:
    - `ViewSchemaError`, `TaskNotFoundError`, `TaskFilterError` e `HiddenFieldsError` derivano da `DtmError` e sono in `exceptions.__all__`;
    - `TaskFilterError` e `HiddenFieldsError` sono anche `ValueError`;
    - `ViewSchemaError` ha vista, colonne e tipi come attributi;
  - `test_tasks_query.py`, su `_typed_views.check_schemas` con il client finto:
    - colonna mancante, tipo diverso (anche `DATETIME`→`TIMESTAMP`) e più difetti in viste diverse → un solo `ViewSchemaError` che li elenca tutti;
    - colonna in più → nessun errore;
    - `INT64` e `INTEGER` equivalenti;
    - vista assente o negata → `BigQueryError` che nomina dataset e vista;
    - le chiamate sono solo `get_table` con `READ_RETRY`.
- Passi:
  1. Scrivere `tests/unit/tasks_helpers.py`: schemi delle quattro viste attese e righe finte. Scrivere la fixture `tasks_bigquery` in `conftest.py`.
  2. Scrivere i test e vederli fallire.
  3. Aggiungere le quattro eccezioni a `exceptions.py`.
  4. Creare `_typed_views.py` con `SourceColumn`, la normalizzazione dei tipi e `check_schemas`.

### [x] T04 – Campi nascosti, conversione delle righe e fuso

- Criteri: 10-C05 (campi nascosti), 10-C06 (righe senza obbligatori), 10-C09 (fuso)
- Dipende da: T03
- Test: `test_tasks_model.py`, sulle funzioni di `_typed_views` con un modello pydantic di prova:
  - `hidden_fields` riconosce il nome del campo e quello della colonna, in maiuscole e minuscole, e ignora i nomi che non corrispondono a nulla;
  - `to_models`:
    - converte le righe;
    - lascia `None` i campi non letti;
    - con un obbligatorio vuoto, o un valore del tipo sbagliato, solleva `ViewSchemaError` che nomina colonna e problema e non contiene il valore (riconoscibile nel test);
    - con un `task_id` ripetuto solleva `ViewSchemaError`;
  - `display_zone`:
    - con un nome IANA dà la zona;
    - senza nome dà il fuso della macchina, forzato nel test con `TZ` e `time.tzset`;
    - con un nome sconosciuto solleva `ValueError`;
  - `in_zone` mantiene l'istante e cambia l'offset;
  - `export_schema` dà `INTEGER`, `STRING`, `BOOLEAN` e `TIMESTAMP` per i tipi dei campi.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. Aggiungere `hidden_fields`, `to_models` (messaggi solo da `loc` e `type` di pydantic), `display_zone`, `in_zone` ed `export_schema` a `_typed_views.py`.

### [x] T05 – Modelli `Task` e `TaskFilter`

- Criteri: 10-C03 (filtro), 10-C09 (date UTC), 10-C10 (valori vuoti), 10-C12 (modello)
- Dipende da: T04
- Test: `test_tasks_model.py`:
  - `Task` da una riga con i nomi dei campi:
    - date senza fuso → UTC, uguali ai valori della vista;
    - `deleted` da 0/1, e vuoto da `NULL`;
    - `state` "done" se `completed_at` c'è, "open" se è vuota; vuoto se `completed_at` non è letto;
    - tutti i facoltativi `NULL` → `None`, e `model_dump` con `None`;
    - immutabile; rifiuta campi in più e tipi sbagliati;
  - `TaskFilter`:
    - predefiniti;
    - id ripetuti ridotti a uno;
    - data senza fuso, `due_from` dopo `due_to` o un id non intero → `TaskFilterError` senza il valore nel messaggio.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. Creare `tasks.py` con `TaskState`, `Task` e `TaskFilter`, le colonne attese delle quattro viste (tabella del piano) e `__all__`.

### [x] T06 – `list_tasks`: SQL, parametri, join e campi nascosti

- Criteri: 10-C01, 10-C02, 10-C04, 10-C05, 10-C06, 10-C10, 10-C12 (elenco)
- Dipende da: T01, T05
- Test:
  - `test_tasks_query.py` (righe 10-C01, 10-C02, 10-C04, 10-C05, 10-C06 e 10-C10 del piano):
    - ordine delle chiamate, tetto, dataset predefinito, nessuna destinazione;
    - SQL con alias e `ORDER BY`;
    - ogni filtro come condizione con i valori solo nei parametri; filtri vuoti senza condizione né parametro;
    - cancellati esclusi o inclusi;
    - join `community` e `names` solo quando servono;
    - colonne nascoste fuori dal SQL; join tolta se tutti i suoi campi sono nascosti; filtro su un campo nascosto applicato;
    - tutti nascosti → `HiddenFieldsError` senza client;
    - schema sbagliato → nessuna prova a secco;
  - `test_tasks_library.py`:
    - `TaskList` con task, totale, troncamento con `limit`, `hidden_fields`, job e byte;
    - senza limite tutte le righe;
    - nessuna scrittura su standard output.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. Costruire in `tasks.py` campi letti, join, SQL e parametri (`DATETIME` UTC senza fuso, `IN UNNEST` per gli elenchi).
  3. Scrivere `list_tasks`: `_target`, campi letti, client, `check_schemas`, `reading._run`, `to_models` e `TaskList`.
  4. Aggiungere il log `tasks.listed` con id del job, byte, righe, totale e nomi dei filtri; chiudere il client in `finally`.

### [x] T07 – `iter_tasks`, `get_task` ed `export_tasks`

- Criteri: 10-C08, 10-C09 (export), 10-C11, 10-C12 (pagine)
- Dipende da: T02, T06
- Test: `test_tasks_library.py`:
  - `iter_tasks`:
    - pagine di `Task`;
    - `close()` chiude il client;
    - client chiuso anche quando una pagina fallisce;
  - `get_task`:
    - SQL senza filtro dei cancellati e con `@task_id`;
    - riga cancellata restituita;
    - zero righe → `TaskNotFoundError`;
    - due righe → `ViewSchemaError`;
  - `export_tasks`, nei quattro formati:
    - tutte le righe oltre `max_rows`;
    - colonne con i nomi dei campi letti;
    - date in UTC, o con l'offset del fuso dato;
    - Parquet riletto con i tipi del piano, anche vuoto;
    - formato sconosciuto ed extra mancante prima del client;
    - file precedente intatto se la lettura fallisce.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. Scrivere `TaskPages` sopra `reading.QueryPages` e `iter_tasks`.
  3. Scrivere `get_task`.
  4. Scrivere `export_tasks` con `_files.atomic`, `iter_tasks`, `export_schema` ed `export.write_pages(timezone=…)`.

### [x] T08 – Comando `tasks list`

- Criteri: 10-C01, 10-C03, 10-C04, 10-C05, 10-C07, 10-C08, 10-C09, 10-C13
- Dipende da: T07
- Test: `test_tasks_cli.py` (righe 10-C01, 10-C03, 10-C07, 10-C08, 10-C09 e 10-C13 del piano):
  - tabella e JSON, con e senza `--names`, con campi nascosti;
  - date dei filtri senza fuso nel fuso di `--timezone` o della macchina; `--due-to` giorno → fine del giorno;
  - errori d'uso → 2 senza client;
  - date a video nel fuso scelto;
  - `max_rows` e avviso con `--export`;
  - `--export` nei quattro formati;
  - codici 3, 4, 5, 6 e 7.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. Creare `cli/tasks.py` con il gruppo `tasks` e `list`: opzioni, lettura delle date, `TaskFilter`, `task_errors()`.
  3. Stampare con `rows_shown`, la conversione `in_zone`, `print_table` o `print_json` e l'avviso; con `--export`, `export_tasks` e il riepilogo.
  4. Registrare il gruppo in `cli/__init__.py` e aggiornare il commento di `EXIT_INVALID_VIEWS`.

### [x] T09 – Comando `tasks get`

- Criteri: 10-C11, 10-C13
- Dipende da: T08
- Test: `test_tasks_cli.py`:
  - tabella `Field`/`Value` e oggetto JSON, con `--names` e `--timezone`;
  - task cancellato restituito;
  - id inesistente → 1 e `task 42 not found`;
  - id non intero → 2;
  - codici 3, 4, 5, 6 e 7 come `list`.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. Aggiungere `get` al gruppo `tasks`, con `TaskNotFoundError` → 1 in `task_errors()`.

### [x] T10 – Segreti, log e isolamento

- Criteri: 10-C14, 10-C15
- Dipende da: T09
- Test:
  - `test_tasks_secrets.py`:
    - log `DEBUG` con titoli, nomi, email, id dei filtri e token riconoscibili;
    - su elenco riuscito, `get`, export, schema sbagliato (7), riga non valida (7) ed errore di BigQuery (5), nessun valore e nessun SQL nei log;
    - evento `tasks.listed` con i campi attesi;
  - `test_tasks_isolation.py`:
    - su ogni scenario dei test dei task, `forbidden` vuoto, nessun job con `destination`, `maximum_bytes_billed` su prove a secco e job;
    - guardia di rete attiva;
    - i valori di `tasks_helpers.py` sono finti (prefisso `example`) e le viste hanno i nomi reali;
    - `tasks.py` e `_typed_views.py` non nominano metodi di scrittura (controllo statico esistente).
- Passi:
  1. Scrivere i test.
  2. Correggere ciò che fallisce: la correzione non cambia comportamento descritto dalla spec.

### [x] T11 – Guida per l'agente

- Criteri: 10-C16 (guida)
- Dipende da: T09
- Test: `test_guide.py`:
  - `tasks` in `GROUPS`;
  - sezione "Tasks" con `tasks list`, `tasks get`, i filtri, il fuso e la regola di usare `--names` solo su richiesta della persona;
  - codici 1 e 7 nella tabella citano i task.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. Aggiornare `resources/guide.md`, in inglese.

### [x] T12 – Documentazione pubblicata

- Criteri: 10-C16 (documentazione)
- Dipende da: T09
- Test: `test_docs_site.py`:
  - `tasks.md` e `api/tasks.md` nella navigazione;
  - il modulo `tasks` nel riferimento API;
  - nessun id interno;
  - build rigorosa.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. Scrivere `docs/tasks.md` come dice la spec:
     - campi con la colonna d'origine e il significato di `due_at`;
     - stato e community vuota;
     - nomi su richiesta e campi nascosti;
     - fuso, filtri ed export;
     - controllo dello schema e codici;
     - gli id coincidono con l'API.
  3. Scrivere `docs/api/tasks.md`.
  4. Aggiornare `mkdocs.yml`, `docs/index.md`, `README.md` e `docs/reading.md`.

### [x] T13 – Test di integrazione dei task

- Criteri: verifica manuale della spec (facoltativa)
- Dipende da: T07
- Test:
  - `tests/unit/test_tasks_isolation.py`: il test dal vivo è marcato `integration`, e il giro normale non lo raccoglie;
  - `tests/integration/test_tasks_live.py`, in sola lettura:
    - `list_tasks` con `modified_since` vicino e `limit` piccolo;
    - `get_task` sul primo id trovato;
    - controlla tipi e fuso dei campi, senza stampare valori.
- Passi:
  1. Scrivere il test unitario e vederlo fallire.
  2. Scrivere il test dal vivo con le variabili `DTM_IT_*` esistenti.
  3. Citarlo in `CONTRIBUTING.md`.

### [x] T14 – Prova sui task del datamart reale (manuale, facoltativa)

- Criteri: verifica manuale della spec (facoltativa)
- Dipende da: T12, T13
- Chi: maintainer
- Cosa fare: con la sessione aperta, lanciare `tests/integration/test_tasks_live.py` con le variabili `DTM_IT_*`. Poi provare a mano:
  - `tasks list --state open --max-rows 5`;
  - `tasks list --names --max-rows 3`;
  - `tasks get <id>`;
  - `tasks list --export` in Parquet.

  Annotare qui, senza nomi o valori reali:
  - se gli schemi reali passano il controllo;
  - se scadenza ed evasione coincidono con l'API per un task, con l'ora locale a video;
  - se i task con community vuota sono pochi come previsto;
  - i byte stimati della lettura con e senza `--names`.

  Se un esito contraddice la spec o il piano, fermarsi prima di T15 e correggerli in un task aggiunto.
- Esito (2026-12-21, eseguito da Claude su richiesta del maintainer, con il suo profilo e in sola
  lettura; le uscite sono state filtrate per riportare solo forme, conteggi e byte):
  - `tests/integration/test_tasks_live.py`: 2 test superati. Gli schemi reali delle quattro viste
    passano il controllo.
  - `tasks list --state open --max-rows 5`: 5 righe con i 13 campi senza nomi, tutte `open`, date
    con l'offset del fuso della macchina; avviso di troncamento con il totale.
  - `tasks list --names --max-rows 3`: i 17 campi, nomi ed email presenti per gli utenti
    assegnatari; con `--timezone UTC` le date hanno offset `+00:00`.
  - `tasks get` di un id esistente: un oggetto, le date nel fuso chiesto; `tasks get 0` esce con 1 e
    `task 0 not found`.
  - `tasks list --include-deleted --export` in Parquet: tutte le righe oltre `max_rows`, `task_id`
    unico, tipi `int64`, `string`, `bool` e `timestamp[us, tz=UTC]`.
  - La scadenza di un task evaso coincide con l'API (stesso istante: UTC nel datamart, `+01:00`
    nell'API); l'API non espone l'ora di evasione, che quindi non si confronta.
  - Task con community vuota: 24 su circa 2900 (meno dell'1 %), come previsto.
  - Byte stimati: circa 1,5 MB senza `--names`, circa 1,6 MB con `--names`.
  - Osservazione, non in contrasto con la spec: un task presente nel datamart e non cancellato
    risulta non trovato dall'API per l'utente del profilo (probabilmente non visibile a lui); il
    datamart vede tutte le community, l'API solo quelle dell'utente.
  - Nessun esito contraddice spec o piano.

### [x] T15 – Chiusura: PRD e documenti

- Criteri: requisiti nuovi della spec
- Dipende da: T10, T11, T12, T13; se T14 è stato fatto, dal suo esito
- Test: nessuno. Si verifica rileggendo il PRD contro la sezione "Requisiti nuovi" della spec, e con i controlli bloccanti, `uv run mkdocs build --strict` e `uv run pre-commit run --all-files`.
- Passi:
  1. In `specs/prd.md`:
     - confermare e precisare RF-012;
     - precisare RF-023d (7 per i task), RNF-008 (`hidden_columns` sulle letture tipizzate), RF-024 (guida) e §6 (nomi ed email solo su richiesta);
     - chiudere nelle questioni aperte il fuso per le viste dei task (UTC) e precisare la stabilità dei nomi con il controllo dello schema;
     - aggiornare l'elenco dei requisiti confermati e la storia.
  2. Rileggere `CLAUDE.md`: lo Stack non cambia, perché non ci sono dipendenze nuove.
  3. Se T14 è stato fatto, riportare in `docs/tasks.md` gli esiti che interessano chi usa lo strumento.

## Copertura dei criteri

| Criterio | Task |
|---|---|
| 10-C01 | T01, T06, T08 |
| 10-C02 | T01, T06 |
| 10-C03 | T05, T08 |
| 10-C04 | T06, T08 |
| 10-C05 | T04, T06, T08 |
| 10-C06 | T03, T04, T06 |
| 10-C07 | T08 |
| 10-C08 | T07, T08 |
| 10-C09 | T02, T04, T05, T07, T08 |
| 10-C10 | T05, T06 |
| 10-C11 | T07, T09 |
| 10-C12 | T03, T05, T06, T07 |
| 10-C13 | T08, T09 |
| 10-C14 | T10 |
| 10-C15 | T10 |
| 10-C16 | T11, T12 |
