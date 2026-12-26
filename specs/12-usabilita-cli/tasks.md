# Task 12 – Usabilità della CLI: opzioni, output e avanzamento

Stato: approvati
Spec: [spec.md](spec.md) · Piano: [plan.md](plan.md)

Nota sui controlli:

- Alla fine di ogni task i controlli bloccanti della Configurazione SDD sono verdi, compresa la soglia
  di copertura (85 %).
- I test si scrivono prima del codice e si vedono fallire, tranne quelli di caratterizzazione, che
  devono essere verdi subito.
- Ogni test nuovo porta `@pytest.mark.criterio("<id>")` del criterio che dimostra.
- Un test esistente si modifica solo dove il piano dice che la spec ne cambia l'aspettativa, e nel
  task che introduce il cambiamento.
- Valori finti e riconoscibili (RNF-003); i nomi delle viste globali sono quelli reali (ADR 0002).
- I docstring dei moduli pubblici finiscono nel sito: non citano id di requisiti o criteri.

## Elenco

### [x] T01 – Test di caratterizzazione

- Criteri: caratterizzazione prevista dal piano, prima di 12-C06, 12-C07, 12-C10 e 12-C11
- Dipende da: nessuno
- Test, tutti verdi subito:
  - `test_cli_output.py`: testo esatto di `print_json` (indentato, non ASCII leggibile); `print_table`
    a 80 colonne con un valore lungo, che va a capo nella cella;
  - `test_export_formats.py`: file JSON byte per byte, con righe e vuoto;
  - `test_reading_preview.py`: SQL esatto per una vista con e senza colonne nascoste,
    `selected_fields` per una tabella;
  - `test_tasks_query.py`: SQL esatto di elenco e lettura singola, con e senza nomi.
- Passi:
  1. Scrivere i test che mancano, senza ripetere quelli che ci sono già.
  2. Vederli verdi senza toccare il codice.

### [x] T02 – Formato risolto, e `--output` dopo i comandi `config`, `auth`, `catalog` e `content`

- Criteri: 12-C01, 12-C02, 12-C03, 12-C04 (per questi comandi)
- Dipende da: nessuno
- Test: `test_cli_output.py`:
  - opzione prima, dopo e breve con lo stesso risultato; combinazioni opposte;
  - variabile `json`, `JSON`, vuota, assente e non valida (3, senza client);
  - con la variabile non valida riescono opzione esplicita, `--help`, `--version` e `config set`;
  - valore di `--output` non previsto → 2; `config set ... --output json` → 2.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. In `cli/_common.py` aggiungere `OUTPUT_ENV`, `OutputOption` e `output_state`, e rendere
     facoltativo `CliState.output`.
  3. Dare `-o` all'opzione globale, senza predefinito, con la variabile nell'aiuto.
  4. Applicare l'opzione a `config show|get|list`, `auth status`, `catalog`, `content init` e `guide`.

### [x] T03 – `--output` dopo gli altri comandi

- Criteri: 12-C01, 12-C02, 12-C03, 12-C04
- Dipende da: T02
- Test: `test_cli_output.py`:
  - i test di T02 estesi a `query`, `preview`, `tasks`, `views`, `tables` ed `export`;
  - controllo sull'app: i comandi con `--output` sono esattamente quelli della spec;
  - con la variabile a `json`, `views deploy` e `tables materialize` senza `--yes` né `--dry-run`
    escono con 2.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. Applicare `OutputOption` e `output_state` ai comandi rimasti.

### [x] T04 – Forme brevi `-h`, `-V` e `-y`

- Criteri: 12-C05
- Dipende da: nessuno
- Test:
  - `test_cli_output.py`: `-h` e `--help` con testo e codice uguali su radice, gruppo e comando, anche
    con un livello di log non valido nella variabile; `-V` come `--version`;
  - `test_deploy_cli.py` e `test_materialize_cli.py`: `-y` scrive senza chiedere; con `--dry-run` → 2.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. Aggiungere `help_option_names` alla radice, `-h` a `_RootGroup`, `-V` alla versione.
  3. Aggiungere `YesOption` con `-y` ai due comandi.

### [x] T05 – Tabelle e JSON fuori da un terminale

- Criteri: 12-C10, 12-C11
- Dipende da: T01
- Test: `test_cli_output.py`:
  - fuori da un terminale: valore di 300 caratteri su una riga, anche con `COLUMNS=80`; ritorni a capo
    scritti `\n`; titolo lungo intero; tabella vuota con la sola intestazione;
  - JSON su una riga senza spazi superflui, uguale una volta letto a quello a terminale;
  - i test di T01 su `print_json` e `print_table` passano al terminale simulato, senza altre modifiche;
  - `test_cli_table.py`: stile di titolo e intestazioni con il terminale simulato.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. Aggiungere `stdout_is_terminal()`.
  3. Dare a `print_table` larghezza misurata, titolo su riga propria e ritorni a capo sostituiti.
  4. Dare a `print_json` la forma compatta.

### [x] T06 – Byte leggibili e `config list`

- Criteri: 12-C12, 12-C13
- Dipende da: nessuno
- Test:
  - `test_cli_output.py`: `format_bytes` con `None`, 0, 1023, 1024, 1 GiB e un valore oltre il PiB;
  - `test_reading_query.py`, `test_views_check.py`, `test_tables_check.py`, `test_materialize_cli.py`,
    `test_exports_cli.py`: unità in tabella, interi in JSON, cella vuota per un valore assente;
  - `test_cli_config.py`: `max_bytes_billed` intero; `hidden_columns` con due nomi uguale in `show` e
    `list`, elenco in JSON.
- Passi:
  1. Aggiornare le aspettative in tabella, scrivere i test nuovi e vederli fallire.
  2. Aggiungere `format_bytes` e usarla nei comandi del piano.
  3. Usare `_as_text` in `config list`.

### [x] T07 – Controllo dei campi scelti

- Criteri: 12-C08 (regole), 12-C17 (eccezione)
- Dipende da: nessuno
- Test: `test_fields.py`:
  - spazi, vuoti, maiuscole e ripetizioni; nomi propri nell'ordine chiesto;
  - elenco senza nomi → errore;
  - più campi rifiutati → un solo errore con il motivo di ciascuno; nascosti assenti dall'elenco degli
    ammessi;
  - `FieldSelectionError` deriva da `DtmError` e `ValueError` ed è in `exceptions.__all__`;
  - `read_errors` la traduce in 2.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. Aggiungere `FieldSelectionError` e `_fields.py`.
  3. Aggiungere la traduzione a `read_errors`.

### [x] T08 – `fields` nelle funzioni dei task

- Criteri: 12-C06, 12-C08, 12-C17
- Dipende da: T01, T07
- Test:
  - `test_tasks_query.py`: SQL con le sole colonne attese; join assenti se non servono, anche con
    `names`; filtro su un campo non chiesto; solo `state`; colonna non chiesta e mancante → nessun
    errore; rifiuti senza client;
  - `test_tasks_library.py`: `fields` in `list_tasks`, `iter_tasks`, `get_task`, `export_tasks` e
    `read_fields`; ordine nei file nei quattro formati; `hidden_fields`; risultati invariati senza la
    scelta. I test di caratterizzazione di T01 restano verdi.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. Dare `fields` a `read_fields` e a `_plan`, che tiene i campi in ordine.
  3. Dare `fields` alle quattro funzioni pubbliche e aggiornare i docstring.

### [x] T09 – `--fields` e campi brevi in `tasks`

- Criteri: 12-C06, 12-C08, 12-C09
- Dipende da: T03, T08
- Test: `test_tasks_cli.py`:
  - `--fields` in `list` e `get`, in tabella, JSON ed export; rifiuti con codice 2, messaggio e
    standard output vuoto; `--fields ""` → 2;
  - senza `--fields`: campi brevi in tabella con e senza `--names`, uno nascosto, tutti nascosti; SQL
    con le sole colonne mostrate; JSON, export e `get` completi;
  - aspettativa di 10-C01 sulla tabella aggiornata; i test sullo schema inatteso che riguardano una
    colonna non mostrata usano il JSON.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. Aggiungere `FieldsOption` a `cli/_common.py` e ai due comandi.
  3. Aggiungere `SHORT_FIELDS` e la scelta predefinita per la tabella.

### [x] T10 – `--fields` in `preview`

- Criteri: 12-C07, 12-C08, 12-C17
- Dipende da: T01, T03, T07; `FieldsOption` da T09
- Test:
  - `test_reading_preview.py`: tabella con `selected_fields` nell'ordine dello schema e uscita
    nell'ordine chiesto, con i valori giusti; vista con il `SELECT` atteso; colonna annidata intera;
    export; colonna nascosta senza client; colonna inesistente con il solo `get_table`;
  - `test_reading_library.py`: `fields` in `preview`, risultati invariati senza la scelta.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. Dare `fields` a `reading.preview`, con i controlli prima e dopo i metadati e il riordino.
  3. Aggiungere `--fields` al comando.

### [x] T11 – Canale dell'avanzamento, con letture e catalogo

- Criteri: 12-C15 (libreria), 12-C16
- Dipende da: T08, T10
- Test: `test_progress.py`:
  - senza ascoltatore `report` non fa nulla; con `listening` arrivano i passi; un'eccezione
    dell'ascoltatore non esce; all'uscita l'ascoltatore precedente torna;
  - fasi attese, in ordine, per query, anteprima, task, catalogo e prova della sessione;
  - `capsys` vuoto per le funzioni della libreria.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. Aggiungere `_progress.py`.
  3. Chiamare `report` in `auth`, `catalog`, `reading` e `_typed_views`.

### [x] T12 – Fasi di viste, tabelle ed esportazioni

- Criteri: 12-C14 (oggetto e conteggio), 12-C16
- Dipende da: T11
- Test: `test_progress.py`: nome, posizione e totale per ogni oggetto in `views pull|check|diff`, piano
  e scritture di `deploy`, `tables check`, piano e copie di `materialize`, `export check`, piano ed
  esecuzione di `export run`. Un ascoltatore che fallisce durante una scrittura non ne cambia l'esito.
  Le suite delle spec 06–09 restano verdi senza modifiche.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. Chiamare `report` in `views`, `deploy`, `tables`, `materialize`, `exports` ed `export_run`, prima
     di ogni invio.

### [x] T13 – Riga di avanzamento sullo standard error

- Criteri: 12-C14, 12-C15
- Dipende da: T11
- Test: `test_progress.py`, su `cli/_progress.progress()` con terminale simulato e orologio finto:
  - fase, oggetto, `(2 of 5)` e tempo; riga più larga del terminale accorciata; nomi con `[b]` alla
    lettera;
  - cancellazione alla fine, dopo un errore e dopo `KeyboardInterrupt`;
  - un log scritto durante l'attesa è intero;
  - ciò che si scrive sullo standard output resta lì;
  - nessuna uscita senza terminale o con un terminale `dumb`.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. Aggiungere `cli/_progress.py` con `Live`, `transient=True` e `redirect_stdout=False`.

### [x] T14 – Avanzamento nei comandi

- Criteri: 12-C14, 12-C15
- Dipende da: T03, T12, T13
- Test: `test_progress.py`:
  - un caso per famiglia di comandi (`auth status --check`, `catalog`, `query`, `preview`, `tasks`,
    `views`, `tables`, `export`) con la riga presente durante la chiamata al client finto;
  - riga cancellata prima della domanda di `views deploy` e `tables materialize`, prima dei risultati
    e prima del messaggio d'errore;
  - standard output uguale con e senza terminale sullo standard error, in tabella e in JSON.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. Aprire `progress()` attorno alle chiamate alla libreria, dentro il contesto degli errori.
  3. In `deploy` e `materialize` aprirlo due volte, per piano e scritture.

### [x] T15 – Segreti e isolamento

- Criteri: 12-C16, 12-C19
- Dipende da: T09, T10, T14
- Test: `test_progress.py`: righe, nomi, email, testo SQL, valori dei filtri e token riconoscibili, su
  comandi riusciti e falliti, assenti dall'avanzamento e dai log a livello `debug`; nessuna chiamata
  vietata al client finto. Le suite `*_secrets.py` e `*_isolation.py` restano verdi.
- Passi:
  1. Scrivere i test.
  2. Se uno fallisce, correggere il codice, non il test.

### [x] T16 – Guida per l'agente

- Criteri: 12-C18 (guida)
- Dipende da: T03, T09, T10
- Test: `test_guide.py`: la guida nomina `PYNTERACTA_DTM_OUTPUT`, le due posizioni di `--output` e
  `--fields` per `tasks` e `preview`; dice quali campi mostra la tabella di `tasks list`.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. Aggiornare `resources/guide.md`.

### [x] T17 – Documentazione nelle due lingue

- Criteri: 12-C18
- Dipende da: T03, T04, T05, T06, T09, T10, T14
- Test: `test_docs_site.py` e `uv run python scripts/docs_site.py build`; rilettura degli esempi con
  valori finti.
- Passi:
  1. Configurazione: posizioni e precedenza di `--output`, variabile, forme brevi, uscita fuori da un
     terminale, avanzamento e che cosa cambia per chi usa già la CLI.
  2. Task e lettura: `--fields`, campi brevi, rifiuti, byte leggibili.
  3. Autenticazione, catalogo, viste, tabelle ed esportazioni: `--output`, `-y`, byte, dove servono.
  4. Ogni pagina toccata con la sua `.it.md`; home e README nelle due lingue.

### [x] T18 – Prova dell'avanzamento su un terminale vero (manuale)

- Criteri: 12-C14 (verifica manuale della spec)
- Dipende da: T14
- Chi: maintainer
- Cosa fare: in un terminale, con un profilo reale, lanciare
  1. `pynteracta-dtm views check`: la riga si aggiorna e sparisce, la tabella è intera;
  2. `pynteracta-dtm export run --dry-run`: lo stesso, con nome e conteggio;
  3. `pynteracta-dtm views deploy`, rispondendo no: la riga sparisce prima della domanda;
  4. `pynteracta-dtm views check`, interrotto con Ctrl-C: la riga sparisce e il cursore è visibile;
  5. `pynteracta-dtm views check -o json > file`: riga a terminale, JSON intero nel file.

  Nessuno di questi scrive su BigQuery. Nell'esito non riportare nomi reali di viste o dataset
  (RNF-003).
- Esito: superata il 2026-12-26, in un terminale vero con un profilo reale (macOS, zsh).
  1. La riga passa per le fasi con nome, conteggio e secondi, poi sparisce; la tabella è intera.
     Verificato anche registrando i byte ricevuti dal terminale: riga cancellata, cursore ripristinato.
  2. Lo stesso, con nome e conteggio. Il repository dei contenuti non dichiarava esportazioni: se ne
     è aggiunta una di prova, poi tolta. Il conteggio visto è quindi solo `1 of 1`.
  3. La riga sparisce prima del piano e della domanda; dopo il no, nulla è stato pubblicato. Non
     essendoci nulla da pubblicare, si è aggiunta una vista di prova a valore fisso, poi tolta.
  4. Con Ctrl-C la riga sparisce, il cursore resta visibile e non compaiono traceback.
  5. Riga e avvisi a terminale; nel file un JSON valido e completo, senza codici del terminale.

### [x] T19 – Chiusura: PRD e documenti

- Criteri: requisiti nuovi della spec
- Dipende da: T15, T16, T17; se T18 è stato fatto, dal suo esito
- Test: nessuno. Si verifica rileggendo il PRD contro la sezione "Requisiti nuovi" della spec, e con i
  controlli bloccanti, `uv run python scripts/docs_site.py build` e
  `uv run pre-commit run --all-files`.
- Passi:
  1. In `specs/prd.md` aggiungere RF-026 e RF-027 e segnarli tra i confermati.
  2. Precisare RF-012, RF-013 e RF-024 come dice la spec.
  3. Aggiornare la storia del documento.
  4. Rileggere `CLAUDE.md`: lo Stack non cambia, perché non ci sono dipendenze nuove.

## Copertura dei criteri

| Criterio | Task |
|---|---|
| 12-C01 | T02, T03 |
| 12-C02 | T02, T03 |
| 12-C03 | T02, T03 |
| 12-C04 | T02, T03 |
| 12-C05 | T04 |
| 12-C06 | T01, T08, T09 |
| 12-C07 | T01, T10 |
| 12-C08 | T07, T08, T09, T10 |
| 12-C09 | T09 |
| 12-C10 | T01, T05 |
| 12-C11 | T01, T05 |
| 12-C12 | T06 |
| 12-C13 | T06 |
| 12-C14 | T12, T13, T14, T18 |
| 12-C15 | T11, T13, T14 |
| 12-C16 | T11, T12, T15 |
| 12-C17 | T07, T08, T10 |
| 12-C18 | T16, T17 |
| 12-C19 | T15 |
