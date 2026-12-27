# Task 13 – Colonne non aggiornate delle viste invariate: avviso e `views deploy --refresh`

Stato: approvati
Spec: [spec.md](spec.md) · Piano: [plan.md](plan.md)

Nota sui controlli:

- Alla fine di ogni task i controlli bloccanti della Configurazione SDD sono verdi, compresa la
  soglia di copertura (85 %).
- I test si scrivono prima del codice e si vedono fallire, tranne quelli di caratterizzazione, che
  devono essere verdi subito.
- Ogni test nuovo porta `@pytest.mark.criterio("<id>")` del criterio che dimostra.
- Un test esistente si modifica solo dove il piano dice che la spec ne cambia l'aspettativa, e nel
  task che introduce il cambiamento.
- Valori finti e riconoscibili (RNF-003): viste `example_…`, colonne `example_…`, dataset
  `example_custom`.
- I docstring dei moduli pubblici finiscono nel sito: non citano id di requisiti o criteri.
- I testi in inglese di avvisi, opzione e domanda sono quelli della sezione "Interfaccia" del piano.

## Elenco

### [x] T01 – Test di caratterizzazione

- Criteri: caratterizzazione prevista dal piano, prima di 13-C03 e 13-C06
- Dipende da: nessuno
- Test, tutti verdi subito:
  - `test_views_library.py`: le nove chiavi del JSON di `views check` e il loro ordine, sui file e
    con `--published`;
  - `test_deploy_isolation.py`: il client finto ricalcola le colonne di una vista quando riceve un
    testo SQL diverso da quello che ha.
- Passi:
  1. Scrivere i due test, senza ripetere quelli che ci sono già.
  2. Vederli verdi senza toccare il codice.

### [x] T02 – Client finto fedele a ciò che fa BigQuery

- Criteri: prepara 13-C06, 13-C11, 13-C20 e 13-C21
- Dipende da: T01
- Test: `test_deploy_isolation.py`:
  - una scrittura con lo stesso identico testo SQL lascia le colonne com'erano;
  - una vista in `keeps_columns` non cambia colonne nemmeno con un testo diverso;
  - un errore in `read_errors_after` colpisce `get_table` solo dopo la scrittura di quella vista;
  - il client rifiuta ancora ogni campo diverso da `view_query`, `description` e `labels`.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. In `bigquery_fakes.py` ricalcolare le colonne solo se il testo ricevuto è diverso, carattere
     per carattere, da quello salvato, o se la vista è nuova.
  3. Aggiungere `keeps_columns` e `read_errors_after`.
  4. Rilanciare tutti i test: quelli esistenti restano verdi senza modifiche.

### [x] T03 – Confronto delle colonne in un punto solo e avvisi di `views check`

- Criteri: 13-C01, 13-C02, 13-C03
- Dipende da: T01
- Test:
  - `test_views_columns.py`: SQL uguale e colonne diverse → avviso nuovo con colonne e
    `views deploy --refresh example_a`, esito valido, anche con descrizione diversa; SQL diverso →
    testo di oggi, senza `--refresh`; `columns` e `stale_schema` nei tre casi; dalla CLI uscita 0 e
    avviso sullo standard error;
  - `test_views_library.py`: chiavi del JSON con `columns` e `stale_schema` prima di `warnings`;
    con `--published` valgono `null`;
  - si aggiorna `test_same_sql_with_new_columns_is_a_warning` (07-C14), che aspetta il testo vecchio.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. In `_views.py` aggiungere `compared_columns` e i testi degli avvisi sulle colonne.
  3. In `views.py` aggiungere i due campi a `ViewCheck`, scegliere l'avviso in `_check_files` e
     rendere `columns` in `to_json` nella forma di `deploy`.
  4. In `deploy.py` usare `compared_columns` al posto di `_column_changes`, senza cambiare
     comportamento.

### [x] T04 – Piano: prova a secco delle viste con il SQL uguale

- Criteri: 13-C04, 13-C18 (senza `--refresh`), 13-C19 (senza `--refresh`)
- Dipende da: T03
- Test:
  - `test_deploy_refresh.py` (nuovo): vista gestita con colonne non aggiornate → `unchanged`,
    `columns`, `stale_schema`, avviso con il rimedio, piano vuoto e pubblicabile; vista da
    contrassegnare → `mark` con le stesse informazioni; sola descrizione diversa → `replace` con
    l'avviso; prova rifiutata, oltre il tetto senza colonne e file non valido in locale → azione di
    oggi con l'avviso "colonne non confrontate"; colonne uguali → nessun avviso; ogni prova ha il
    tetto ai byte;
  - `test_deploy_library.py`: `stale_schema` dopo `columns` tra le chiavi delle viste;
  - si aggiorna `test_equal_view_is_unchanged_or_only_marked` (07-C03): ora parte una prova a secco.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. Aggiungere `ViewDeploy.stale_schema`.
  3. In `_Planner._action` provare a secco le viste con il SQL uguale e applicare la tabella del
     piano, senza `refresh`.
  4. Aggiornare, uno per uno, i test esistenti che contano le prove a secco.

### [x] T05 – Piano: `refresh` e azione `refresh`

- Criteri: 13-C05, 13-C07, 13-C08, 13-C09, 13-C10, 13-C18, 13-C19
- Dipende da: T04
- Test:
  - `test_deploy_plan.py`: `test_options_need_names` anche con `refresh`, client mai costruito;
  - `test_deploy_refresh.py`: gestita e non aggiornata → `refresh`, senza l'avviso di rimedio;
    colonne già aggiornate → `unchanged`; SQL diverso → `replace`, `refused` o `invalid` come senza
    l'opzione; non pubblicata → `create`; conflitto → `refused`; senza contrassegno e modificata a
    mano, con e senza `--adopt` e `--force`; sola descrizione diversa → `refresh` con `changed` e
    `diff`; colonne non confrontabili → azione di oggi; vista non nominata → fuori dal piano.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. Aggiungere `"refresh"` a `DeployAction` e a `_WRITES`, e il parametro `refresh` a `plan_views`
     con l'errore se mancano i nomi.
  3. Completare `_Planner._action` con i casi di `refresh` della tabella del piano.
  4. Conservare in `_Content` le colonne della prova a secco.

### [x] T06 – Scrittura, rilettura ed esiti

- Criteri: 13-C06, 13-C09, 13-C10, 13-C11, 13-C18, 13-C20
- Dipende da: T02, T05
- Test: `test_deploy_refresh.py`:
  - una sola `update_table` con `retry=None`; testo inviato diverso da quello pubblicato e uguale
    per `same_text`; etichette altrui conservate; esito `refreshed`; poi `diff_views` dà `equal` e
    un nuovo piano `unchanged` senza scritture;
  - secondo aggiornamento della stessa vista: il testo torna quello del file;
  - con la sola `--refresh` su una vista senza contrassegno si scrive solo `labels`;
  - con `keeps_columns` → `stale`, `stale_schema` vero, avviso, nessuna seconda scrittura, la vista
    successiva si pubblica; con `read_errors_after` → `refreshed`, `stale_schema` nullo, avviso;
  - sola descrizione diversa: una scrittura con la descrizione nuova;
  - vista `refresh` che dipende da una sostituita nella stessa esecuzione: prova ripetuta prima di
    scrivere, e un rifiuto ferma con `invalid`.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. Aggiungere `"refreshed"` e `"stale"` a `DeployOutcome`.
  3. Scegliere il testo da inviare e passarlo a `_update`.
  4. In `_Publisher._publish` ripetere la prova quando serve, registrare l'esito e rileggere una
     volta le colonne.

### [x] T07 – Test dal vivo di `--refresh`

- Criteri: 13-C17
- Dipende da: T06
- Test: `tests/integration/test_deploy_live.py`: due viste di prova, la seconda `SELECT *` dalla
  prima; due giri di modifica della prima, `check_views` che segnala la seconda,
  `plan_views(…, refresh=True)` e `deploy_views` con esito `refreshed`, colonne lette da BigQuery
  e `diff_views` che dà `equal`. In un giro normale il file si salta.
- Passi:
  1. Scrivere il test con le fixture che ci sono già, una pausa tra i giri e meno di cinque
     aggiornamenti per vista.
  2. Controllare con `uv run pytest -m "not integration"` che resti escluso e, senza
     `DTM_IT_ALLOW_WRITES`, che si salti.
  3. In `CONTRIBUTING.md` dire in una riga che cosa prova in più il test che scrive.

### [x] T08 – Prova dal vivo su BigQuery (manuale)

- Criteri: 13-C17 (verifica manuale della spec)
- Chi: maintainer
- Cosa fare: con le variabili dei test dal vivo e `DTM_IT_ALLOW_WRITES=1` lanciare
  `uv run pytest -m integration tests/integration/test_deploy_live.py`. Conviene farlo prima di
  proseguire con T09: se l'esito è `stale`, o le colonne lette non sono quelle nuove, ci si ferma e
  si torna al piano. Controllare che alla fine non restino viste con il prefisso di prova.
- Esito: lanciata dal maintainer il 2026-12-27 dal branch della spec, con le variabili dei test dal
  vivo: 5 test passati su 5 in 99 secondi, compreso `test_refresh_updates_the_columns_that_bigquery_lists`.
  In tutti e due i giri la vista che legge tutto dall'altra aveva le colonne non aggiornate dopo la
  sostituzione della prima, `views deploy --refresh` ha dato `refreshed`, BigQuery ha riportato le
  colonne nuove e `views diff` ha dato `equal`. Il testo inviato era quello del file, che finisce
  con un a capo, più uno spazio al primo giro, e quello del file al secondo: tutte e due le forme
  fanno ricalcolare le colonne. Nessun esito `stale` e nessun rifiuto per il limite di frequenza
  con la pausa di 15 secondi. La pulizia del test non ha segnalato viste rimaste. Annotato
  dall'uscita del terminale, su indicazione del maintainer.

### [x] T09 – Errori della scrittura di una vista da aggiornare

- Criteri: 13-C12
- Dipende da: T06
- Test: `test_deploy_failures.py`, per una vista `refresh`: risposta mancata → una sola richiesta,
  `uncertain` con ciò che trova la rilettura, uscita 10; `etag` cambiato dopo il piano → `refused`,
  uscita 9; rifiuto di BigQuery, anche con il messaggio del limite di frequenza → `failed`, uscita
  5; le viste successive restano `not_attempted`.
- Passi:
  1. Scrivere i test. Gli errori passano dal codice della spec 07: se sono verdi subito il task è
     di soli test, e lo si annota qui.
  2. Correggere ciò che i test mostrano, se serve.
- Esito: non è stato di soli test. La rilettura dopo un esito incerto dava `published` anche a
  scrittura non avvenuta, perché il contrassegno di una vista da aggiornare è lo stesso di prima:
  ora per l'azione `refresh` conta anche che il testo pubblicato sia quello inviato. Rifiuti,
  limite di frequenza ed `etag` passavano già dal codice della spec 07.

### [x] T10 – Viste a valle

- Criteri: 13-C13
- Dipende da: T06
- Test: `test_deploy_downstream.py`:
  - il piano nomina le viste a valle anche di una vista da aggiornare;
  - dopo `replace` e dopo `refresh`, vista a valle valida con colonne diverse da quelle riportate →
    `columns`, `stale_schema`, avviso con il comando se ha un file e senza se non lo ha;
  - nessuna scrittura e nessuna lettura in più; il codice di uscita non cambia;
  - una vista a valle non valida dà ancora 7; una appena aggiornata non è segnalata;
  - `test_deploy_library.py`: chiavi delle viste a valle nel JSON di piano e resoconto (si
    aggiornano `test_json_of_a_plan` e `test_json_of_a_report`, 07-C20).
- Passi:
  1. Scrivere i test e vederli fallire.
  2. In `plan_views` calcolare viste a valle e avvisi sulle viste da sostituire o da aggiornare, e
     mettere in `_Reader` le colonne riportate e se c'è un file.
  3. In `check_downstream` considerare gli esiti `replaced`, `refreshed` e `stale` e confrontare le
     colonne.
  4. In `to_json` aggiungere `columns`, `stale_schema` e `warnings` alle viste a valle.

### [x] T11 – CLI: `--refresh`, domanda e avvisi

- Criteri: 13-C04, 13-C05, 13-C11, 13-C20, 13-C23
- Dipende da: T10
- Test: `test_deploy_cli.py`:
  - `--refresh` senza nomi → 2, client mai costruito;
  - colonne non aggiornate senza `--refresh`, con `--yes` e con `--dry-run` → uscita 0, nessuna
    domanda, avviso sullo standard error;
  - piano con una sola vista `refresh`: domanda unica con `1 refreshed`; no → 1 senza scritture;
    `--dry-run` → 0; `--output json --yes` → un solo oggetto con `action: refresh`;
  - esiti `stale` e rilettura non riuscita → avviso e uscita 0;
  - avvisi delle viste a valle sullo standard error; i testi che dicevano «the replaced ones».
- Passi:
  1. Scrivere i test e vederli fallire.
  2. Aggiungere l'opzione `--refresh` a `deploy_command` e passarla a `plan_views`.
  3. Contare le viste da aggiornare in `_question`.
  4. In `_warn_report` emettere gli avvisi nuovi delle viste e quelli delle viste a valle.
  5. Aggiornare i testi «replaced or refreshed».

### [x] T12 – Libreria e JSON

- Criteri: 13-C15
- Dipende da: T10
- Test: `test_deploy_library.py`, `test_views_library.py`: `plan_views(refresh=True)` dà le stesse
  azioni della CLI; campi nuovi di `ViewCheck` e `ViewDeploy`; JSON di piano e resoconto adatti a
  `json.dumps` con i valori nuovi; nessuna scrittura sullo standard output né lettura dello
  standard input; nomi pubblici documentati.
- Passi:
  1. Scrivere i test e vederli fallire dove manca qualcosa.
  2. Completare docstring di moduli, tipi e funzioni toccati, senza id di requisiti.
  3. Controllare che `docs/api/views.md` mostri i campi nuovi con la build del sito.

### [x] T13 – Log, segreti e isolamento

- Criteri: 13-C14, 13-C21, 13-C22
- Dipende da: T11
- Test:
  - `test_deploy_secrets.py`: evento `views.write` con azione `refresh` ed esito; conteggio
    `stale_columns` in `views.planned` e `views.deployed`; con log `DEBUG` nessun nome di colonna,
    SQL, descrizione, motivo di BigQuery, token o email, anche dopo `stale` e dopo un errore;
  - `test_deploy_isolation.py`: l'elenco delle scritture ammesse vale anche con `--refresh`;
    `views check` e `views deploy --dry-run --refresh` non scrivono; `spec.md`, `plan.md` e
    `tasks.md` della spec 13 tra i file con soli valori finti.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. Aggiungere il conteggio `stale_columns` agli eventi del piano e della fine.
  3. Aggiungere i file della spec 13 all'elenco dei file controllati.
- Esito: il controllo dei valori finti cerca i nomi tra apici inversi seguiti da un punto, e nei
  documenti del metodo trova così anche i nomi di file e moduli del repository (`deploy.py`,
  `catalog.md`). Per i soli tre file della spec 13 il test toglie quei nomi, presi dai file che
  esistono in `src/pynteracta_dtm/` e `docs/usage/`; per gli altri file il controllo è quello di
  prima. Senza nulla da pubblicare l'evento della fine non c'è, come prima: il conteggio sta nel
  solo evento del piano.

### [x] T14 – Guida per l'agente

- Criteri: 13-C16
- Dipende da: T11
- Test: `test_guide.py`: la guida distingue i due avvisi sulle colonne, dice che cosa riferire alla
  persona, cita `--refresh` e dice che l'agente lo usa solo se la persona lo chiede dopo aver visto
  il piano; ogni comando citato esiste.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. Aggiornare `resources/guide.md` nelle parti su `views check` e `views deploy`.

### [x] T15 – Documentazione nelle due lingue

- Criteri: 13-C16
- Dipende da: T11
- Test: `test_docs_site.py`: `views.md`, `catalog.md`, `reading.md` e le tre traduzioni nominano
  `--refresh` o rimandano alla pagina delle viste; `uv run python scripts/docs_site.py build`
  riesce.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. In `docs/usage/views.md`: causa con l'esempio di `SELECT *`, conseguenze, i due avvisi,
     `--refresh` con azione ed esiti nelle tabelle, `--adopt` e `--force`, viste a valle, chiavi
     del JSON.
  3. In `catalog.md` e `reading.md`: la nota su `catalog schema` e `preview --fields`.
  4. Tradurre le tre pagine nelle rispettive `.it.md`, senza cambiare titoli e ancore esistenti.

### [x] T16 – Chiusura: PRD e documenti

- Criteri: nessuno nuovo; chiude i "Requisiti nuovi" della spec
- Dipende da: tutti i precedenti
- Verifica: `uv run python scripts/docs_site.py build` e `uv run pre-commit run --all-files`.
- Passi:
  1. In `specs/prd.md` precisare RF-017, RF-019, RF-020 e RNF-004 come dice la spec.
  2. Confermare gli attori di §2 per questo ambito.
  3. Correggere nel registro il rimando «restano alla spec 13» in «una spec successiva» e
     aggiungere la voce della spec 13 alla storia.
  4. Rileggere `CLAUDE.md` e `README.md`: lo Stack non cambia, perché non ci sono dipendenze nuove.
  5. Riportare qui l'esito di T08, se non è già annotato.
- Esito: l'esito di T08 è annotato nel suo task. `CLAUDE.md` e `README.md` riletti: lo Stack non
  cambia e il README descrive già `views deploy` senza entrare nelle opzioni, quindi restano come
  sono. La sezione §2 del PRD resta «Da confermare» nel suo insieme, come dopo le spec precedenti:
  la conferma per questo ambito è nella storia del documento.

## Copertura dei criteri

| Criterio | Task |
|---|---|
| 13-C01 | T03 |
| 13-C02 | T03 |
| 13-C03 | T01, T03 |
| 13-C04 | T04, T11 |
| 13-C05 | T05, T11 |
| 13-C06 | T01, T02, T06 |
| 13-C07 | T05 |
| 13-C08 | T05 |
| 13-C09 | T05, T06 |
| 13-C10 | T05, T06 |
| 13-C11 | T02, T06, T11 |
| 13-C12 | T09 |
| 13-C13 | T10 |
| 13-C14 | T13 |
| 13-C15 | T12 |
| 13-C16 | T14, T15 |
| 13-C17 | T07, T08 |
| 13-C18 | T04, T05, T06 |
| 13-C19 | T04, T05 |
| 13-C20 | T02, T06, T11 |
| 13-C21 | T02, T13 |
| 13-C22 | T13 |
| 13-C23 | T11 |
