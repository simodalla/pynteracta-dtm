# Task 08 – Tabelle materializzate: `tables check` e `tables materialize`

Stato: approvati
Spec: [spec.md](spec.md) · Piano: [plan.md](plan.md)

Nota sui controlli:
- Alla fine di ogni task i controlli bloccanti della Configurazione SDD sono verdi, compresa la soglia di copertura (85 %).
- I test si scrivono prima del codice e si vedono fallire.
- Ogni test porta `@pytest.mark.criterio("<id>")` del criterio che dimostra.
- Valori finti (RNF-003): `example-project`, `example_read`, `example_custom`, viste e tabelle `example_*`, fuso `Europe/Rome` solo come nome IANA di esempio.
- Le docstring dei moduli pubblici finiscono nel sito: non citano id di requisiti o criteri.
- "Riga 08-Cnn" rimanda alla strategia di test del piano.

## Elenco

### [x] T01 – Parti comuni per le tabelle, senza cambiare comportamento

- Criteri: caratterizzazione prevista dal piano, prima di 08-C14, 08-C15 e 08-C16
- Dipende da: nessuno
- Test:
  - `test_deploy_failures.py`, `test_bigquery_errors.py` e `test_deploy_library.py` restano verdi senza modifiche;
  - un test nuovo in `test_bigquery_errors.py`: `write_failure` per una tabella dà, con un permesso negato, il testo sui permessi di tabelle e job.
- Passi:
  1. Scrivere il test nuovo e vederlo fallire.
  2. Spostare `ColumnChanges` in `_views.py` e riesportarlo da `deploy`.
  3. Dare a `write_failure` il tipo di oggetto (`view` o `table`), lasciando identici i testi per le viste; aggiungere `MATERIALIZE_TIMEOUT`.

### [x] T02 – Conferma e terminale in `cli/_common.py`

- Criteri: caratterizzazione prevista dal piano, prima di 08-C13
- Dipende da: nessuno
- Test: `test_deploy_cli.py` resta verde. Cambia solo `ContentRepo.run` in `tests/unit/conftest.py`, che sostituisce `_common.interactive`.
- Passi:
  1. Spostare `_interactive` e la domanda di conferma da `cli/views.py` a `cli/_common.py` come `interactive()` e `confirm(question)`.
  2. Far usare a `cli/views.py` le funzioni spostate e aggiornare `conftest.run`.

### [x] T03 – Client BigQuery finto che scrive tabelle

- Criteri: preparazione di 08-C17 e 08-C24
- Dipende da: nessuno
- Test: `tests/unit/test_materialize_isolation.py`:
  - nella modalità `table_writes`, `create_table` e `update_table` funzionano solo su tabelle del dataset personalizzato; viste, altri dataset, eliminazioni e job verso altre destinazioni sono vietati;
  - un job con destinazione e `WRITE_TRUNCATE` sostituisce la tabella, o la sola partizione del decoratore;
  - con `CREATE_NEVER`, un job su una tabella mancante fallisce;
  - `ALLOW_FIELD_ADDITION` aggiunge colonne;
  - un job che supera il tetto finisce con `bytesBilledLimitExceeded`;
  - `get_job` restituisce lo stato programmato;
  - errori programmabili per tabella, sull'invio e sull'attesa; ogni scrittura cambia l'`etag`;
  - i test esistenti restano verdi senza modifiche.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. Estendere `FakeObject` (partizione, righe per partizione) e `FakeBigQueryClient` in `tests/unit/bigquery_fakes.py`.
  3. Aggiungere a `tests/unit/conftest.py` la fixture `tables_bigquery`, `ContentRepo.write_table` e l'orologio simulato.

### [x] T04 – Dichiarazioni e controllo locale

- Criteri: 08-C07 (casi locali)
- Dipende da: nessuno
- Test: `tests/unit/test_tables_declarations.py`:
  - parametrizzato sui casi locali della riga 08-C07, ognuno con il motivo atteso: TOML, chiavi, tipi, `bool` come intero, `mode`, fuso, interi, chiavi dello storico con `replace`, `source` senza file, file della vista non valido, nome uguale a un file di `views/`;
  - `day_column` e `zone` predefiniti;
  - file non `.toml` e sottocartelle ignorati.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. Aggiungere `tzdata` a `pyproject.toml` e `uv.lock`.
  3. Aggiungere `DeclarationError` e `UnknownTableError` a `exceptions.py`.
  4. Scrivere `_tables.py` (cartelle, elenco, `read_declaration`, controllo locale, tetto effettivo) e `TableDeclaration` in `tables.py`.

### [x] T05 – `tables check` nella libreria

- Criteri: 08-C07 (prova a secco, colonna data), 08-C11 (`check`)
- Dipende da: T03, T04
- Test: `tests/unit/test_tables_check.py`:
  - prova a secco rifiutata → non valida;
  - colonna data già restituita, anche con maiuscole diverse → non valida;
  - stima oltre il tetto → avviso ed esito valido;
  - tetto dichiarato più basso usato nella prova; più alto → avviso;
  - colonne cambiate rispetto a una tabella esistente → avviso;
  - nome senza dichiarazione → `UnknownTableError` prima della rete;
  - nessuna dichiarazione valida localmente → nessun client costruito.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. Aggiungere a `_tables.py` la prova a secco della copia.
  3. Scrivere `TableCheck` e `check_tables` in `tables.py`, con il log `tables.checked`.

### [x] T06 – Piano: origine, conflitti e tutto o niente

- Criteri: 08-C08, 08-C10, 08-C12
- Dipende da: T05
- Test: `tests/unit/test_materialize_plan.py`: le righe 08-C08, 08-C10 e 08-C12, nel piano della libreria. Nessuna richiesta di scrittura; la prova a secco si fa anche per le tabelle già rifiutate.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. Aggiungere a `_tables.py` il contrassegno delle tabelle (`table_marker`, `marker_parts`).
  3. Scrivere in `materialize.py` `TableMaterialize`, `MaterializePlan` e `plan_tables`, con azioni, rifiuti e il log `tables.planned`.

### [x] T07 – Piano: modo, colonne, metadati e giorno

- Criteri: 08-C05 (piano), 08-C09, 08-C11 (piano), 08-C03 (giorno)
- Dipende da: T06
- Test: `tests/unit/test_materialize_plan.py`:
  - modo o colonna data diversi → rifiutata;
  - storico con colonna tolta o tipo cambiato, anche annidata → rifiutata; aggiunta → avviso;
  - `source`, `timezone`, `description` e `retention_days` cambiati → `changes`;
  - stima oltre il tetto → `over_limit`;
  - giorno calcolato con l'orologio simulato e il fuso, compreso il cambio dell'ora legale.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. Completare `plan_tables` con modo, colonne, cambiamenti dei metadati, tetto e giorno.

### [x] T08 – Scrittura nel modo `replace`

- Criteri: 08-C01, 08-C02
- Dipende da: T01, T07
- Test: `tests/unit/test_materialize_write.py`: le righe 08-C01 e 08-C02.
  - `create_table` con schema, descrizione e contrassegno, poi il job con destinazione, `WRITE_TRUNCATE`, `CREATE_NEVER`, tetto, `job_id` con prefisso, `retry=None` e `job_retry=None`;
  - aggiornamento senza `create_table`, descrizione tolta, etichette altrui intatte;
  - righe, byte e job nel resoconto.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. Aggiungere `MaterializePlanError`, `MaterializeStoppedError` e `UncertainMaterializeError`.
  3. Scrivere in `materialize.py` le funzioni private di creazione, aggiornamento dei metadati e job, il controllo di tabella e vista d'origine prima del job, `MaterializeReport` e `materialize_tables`, con il log `tables.write` e `tables.materialized`.

### [x] T09 – Scrittura nel modo `history` e conservazione

- Criteri: 08-C03, 08-C04, 08-C05 (scrittura), 08-C06
- Dipende da: T08
- Test: `tests/unit/test_materialize_history.py`: le righe 08-C03, 08-C04, 08-C05 e 08-C06.
  - partizione sulla colonna dichiarata; decoratore del giorno del piano;
  - `ALLOW_FIELD_ADDITION`;
  - scadenza impostata, cambiata e tolta con `update_table`;
  - nessuna eliminazione.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. Aggiungere alla creazione partizione e scadenza, e al job il decoratore, la colonna data nella copia e l'opzione sullo schema.

### [x] T10 – Errori, esiti incerti e cambiamenti dopo il piano

- Criteri: 08-C11 (job fermato dal tetto), 08-C14, 08-C15, 08-C16
- Dipende da: T09
- Test: `tests/unit/test_materialize_failures.py`: le righe 08-C14, 08-C15 e 08-C16, più il job fermato dal tetto → `failed` con motivo di costo. Un test con il client vero e un trasporto finto conta gli invii di `jobs.insert` e verifica che l'attesa non rilanci la query.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. Classificare gli errori come nella tabella del piano; rileggere il job con `get_job` dopo un esito incerto.
  3. Gestire l'interruzione da tastiera durante una scrittura, durante l'attesa e tra due tabelle.

### [x] T11 – JSON e interfaccia della libreria

- Criteri: 08-C19, 08-C20
- Dipende da: T05, T10
- Test: `tests/unit/test_materialize_library.py`: le righe 08-C19 e 08-C20. `__all__` dei due moduli.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. Scrivere `to_json` in `tables.py` e in `materialize.py`.
  3. Completare docstring e `__all__`.

### [x] T12 – Comando `tables check`

- Criteri: 08-C07 (CLI), 08-C11 (CLI di `check`), 08-C21 (`check`)
- Dipende da: T02, T11
- Test: `tests/unit/test_tables_check.py`:
  - tabella e JSON;
  - 0 se valide, 7 con una non valida; nome senza dichiarazione → 2; campi mancanti → 3; sessione assente → 4; errore di BigQuery → 5;
  - avvisi su standard error.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. Scrivere `cli/tables.py` con il gruppo `tables` e il comando `check`, e `table_errors()` in `cli/_common.py`.
  3. Registrare il gruppo in `cli/__init__.py`.

### [x] T13 – Comando `tables materialize`

- Criteri: 08-C12 (codici), 08-C13, 08-C21
- Dipende da: T12
- Test: `tests/unit/test_materialize_cli.py`: le righe 08-C13 e 08-C21; codici 7, 9, 6 di un piano non eseguibile; precedenza 10, 4, 5, 6, 9, 1 dopo le scritture; resoconto sempre presente dopo la prima scrittura; messaggio dopo un'uscita 10.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. Scrivere la presentazione del piano e del resoconto e la domanda.
  3. Scrivere `_materialize_code` e il comando `materialize` con `--dry-run` e `--yes`.

### [x] T14 – Scritture ammesse, segreti e isolamento

- Criteri: 08-C17, 08-C18, 08-C24
- Dipende da: T13
- Test:
  - `tests/unit/test_materialize_isolation.py`: la riga 08-C17 su tutti gli scenari dei test di materializzazione, e la riga 08-C24;
  - `tests/unit/test_deploy_isolation.py`: i metodi di scrittura sono ammessi solo nelle funzioni private di `deploy.py` e di `materialize.py`;
  - `tests/unit/test_materialize_secrets.py`: la riga 08-C18.
- Passi:
  1. Scrivere i test e vederli fallire, se qualcosa manca.
  2. Correggere ciò che i test trovano.

### [x] T15 – `content init` e traccia di `AGENTS.md`

- Criteri: 08-C22
- Dipende da: nessuno
- Test: `tests/unit/test_content_init.py`: la riga 08-C22.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. Creare `tables/` in `init_content`, con le stesse regole di `views/`.
  3. Aggiungere a `resources/content_agents.md` la sezione sulle tabelle (viste da copiare, conservazione, chi approva il piano).

### [x] T16 – Guida per l'agente

- Criteri: 08-C23 (guida)
- Dipende da: T13, T15
- Test: `tests/unit/test_guide.py`: formato delle dichiarazioni, i due modi, conservazione, `tables check`, `tables materialize`, `--dry-run`, `--yes` solo dopo il sì della persona, rilancio dopo un errore, nessun rilancio da sé dopo un'uscita 10, codici 6, 7, 9 e 10.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. Aggiornare `resources/guide.md`.

### [x] T17 – Documentazione pubblicata

- Criteri: 08-C23 (sito), 08-C24 (valori finti nelle pagine)
- Dipende da: T13, T15
- Test: `tests/unit/test_docs_site.py`: `docs/tables.md` e `docs/api/tables.md` nella navigazione, con comandi, chiavi, modi, conservazione, permessi, uso dai timer e codici; valori finti; `uv run mkdocs build --strict` riesce.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. Scrivere `docs/tables.md`, con la nota sulle scadenze predefinite del dataset, e `docs/api/tables.md`; aggiornare `mkdocs.yml`.
  3. Aggiornare `docs/index.md`, `docs/views.md` (`content init`) e `README.md`.

### [x] T18 – Test di integrazione che scrive tabelle

- Criteri: 08-C24 (test dal vivo escluso e saltato), verifica manuale della spec
- Dipende da: T13
- Test:
  - `tests/unit/test_materialize_isolation.py`: senza `DTM_IT_ALLOW_WRITES` il test dal vivo salta, e il giro normale non lo raccoglie;
  - `tests/integration/test_materialize_live.py`: i casi della sezione "Verifica manuale" della spec, più i rischi del piano (scadenza predefinita del dataset, metadati conservati da `WRITE_TRUNCATE`, scadenza tolta, righe dello storico).
- Passi:
  1. Scrivere il test unitario e vederlo fallire.
  2. Scrivere il test dal vivo: vista d'origine con righe finte da `UNNEST`, una tabella `replace` e una `history`; si ferma se un nome esiste già.
  3. Scrivere la pulizia: solo ciò che l'esecuzione ha creato, anche in caso di errore, con il conteggio di ciò che è rimasto.
  4. Descrivere il test in `CONTRIBUTING.md`.

### [x] T19 – Prova di materializzazione sul datamart reale (manuale, facoltativa)

- Criteri: verifica manuale della spec (facoltativa)
- Dipende da: T14, T18
- Chi: maintainer
- Cosa fare: con la sessione aperta, lanciare `tests/integration/test_materialize_live.py` con le variabili `DTM_IT_*` e `DTM_IT_ALLOW_WRITES=1`. Il test scrive nel dataset personalizzato oggetti con il prefisso `zz_pynteracta_dtm_test_` e alla fine li elimina: controllare che non ne restino. Annotare qui, senza nomi o valori reali:
  - se la sostituzione in `replace` conserva descrizione, etichette altrui e permessi;
  - se il rilancio nello stesso giorno lascia le righe senza duplicati;
  - se la scadenza delle partizioni si imposta e si toglie;
  - se una scadenza predefinita del dataset si applica alla tabella creata;
  - se il numero di righe riportato nello storico è quello della copia.

  Se `WRITE_TRUNCATE` non conserva i metadati della tabella, fermarsi: spec e piano vanno corretti prima di T20. Per gli altri esiti, correggere il piano e il codice in un task aggiunto.
- Esito: fatto il 2026-12-19 dal maintainer, 4 test passati, nessun oggetto di prova rimasto.
  - `replace`: descrizione ed etichette altrui conservate dopo `WRITE_TRUNCATE`; i permessi della
    tabella non sono stati controllati (il test non li guarda).
  - Rilancio nello stesso giorno: le righe dello storico restano quelle di una sola copia (2 su 2).
  - Scadenza delle partizioni: impostata con `retention_days` e tolta togliendolo.
  - Scadenza predefinita del dataset: non osservabile, il dataset usato non ne ha; la tabella
    creata non scade.
  - Righe riportate nello storico: uguali a quelle copiate (2 su 2).

  Nessuna correzione a spec, piano o codice.

### [x] T20 – Chiusura: PRD e documenti

- Criteri: requisiti nuovi della spec
- Dipende da: T14, T16, T17, T18; se T19 è stato fatto, dal suo esito
- Test: nessuno. Si verifica rileggendo il PRD contro la sezione "Requisiti nuovi" della spec, e con i controlli bloccanti, `uv run mkdocs build --strict` e `uv run pre-commit run --all-files`.
- Passi:
  1. In `specs/prd.md`:
     - confermare e precisare RF-021;
     - precisare RF-015, RF-024, RF-023c, RF-023d, RF-023e, RNF-004 e RNF-009;
     - confermare RNF-005 per la materializzazione e §6 per i dati scritti su BigQuery;
     - aggiornare la storia.
  2. Aggiungere `tzdata` allo Stack di `CLAUDE.md` (dalla spec 08).
  3. Se T19 è stato fatto, riportare in `docs/tables.md` gli esiti che interessano chi usa lo strumento.

## Copertura dei criteri

| Criterio | Task |
|---|---|
| 08-C01 | T08 |
| 08-C02 | T08 |
| 08-C03 | T07, T09 |
| 08-C04 | T09 |
| 08-C05 | T07, T09 |
| 08-C06 | T09 |
| 08-C07 | T04, T05, T12 |
| 08-C08 | T06 |
| 08-C09 | T07 |
| 08-C10 | T06 |
| 08-C11 | T05, T07, T10, T12 |
| 08-C12 | T06, T13 |
| 08-C13 | T02, T13 |
| 08-C14 | T01, T10 |
| 08-C15 | T01, T10 |
| 08-C16 | T10 |
| 08-C17 | T03, T14 |
| 08-C18 | T14 |
| 08-C19 | T11 |
| 08-C20 | T11 |
| 08-C21 | T12, T13 |
| 08-C22 | T15 |
| 08-C23 | T16, T17 |
| 08-C24 | T03, T14, T17, T18 |
