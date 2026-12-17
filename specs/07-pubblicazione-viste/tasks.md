# Task 07 – Pubblicazione delle viste: `views deploy`

Stato: approvati
Spec: [spec.md](spec.md) · Piano: [plan.md](plan.md)

Nota sui controlli: alla fine di ogni task i controlli bloccanti della Configurazione SDD sono
verdi, compresa la soglia di copertura (85 %). I test si scrivono prima del codice e si vedono
fallire. Ogni test porta `@pytest.mark.criterio("<id>")` del criterio che dimostra. Valori finti:
`example-project`, `example_read`, `example_custom`, viste `example_*` (RNF-003). Le docstring dei
moduli pubblici finiscono nel sito: non citano id di requisiti o criteri. "Riga 07-Cnn" rimanda alla
strategia di test del piano.

## Elenco

### [x] T01 – Caratterizzazione delle richieste di `check`

- Criteri: caratterizzazione prevista dal piano, prima di 07-C14
- Dipende da: nessuno
- Test: `tests/unit/test_views_check.py`: oggi `check` fa `get_table` solo per le viste pubblicate
  citate da altre, non per ogni file pubblicato.
- Passi:
  1. Scrivere il test sul codice di oggi e vederlo verde, senza toccare il codice.

### [x] T02 – Parti comuni delle viste in `_views.py`

- Criteri: preparazione di 07-C06, 07-C07 e 07-C16
- Dipende da: T01
- Test: tutti i `tests/unit/test_views_*.py` restano verdi senza modifiche, compresi quelli che
  sostituiscono `views._paths`, `views.atomic` e `views._occupied`.
- Passi:
  1. Spostare da `views.py` a `_views.py` le parti comuni elencate nel piano, senza cambiarne il
     comportamento.
  2. Far usare a `views.py` il modulo nuovo, lasciando visibili i nomi che i test sostituiscono.

### [x] T03 – Client BigQuery finto che scrive viste

- Criteri: preparazione di 07-C18 e 07-C24
- Dipende da: nessuno
- Test: `tests/unit/test_deploy_isolation.py`:
  - nella modalità `view_writes` `create_table` e `update_table` funzionano solo su viste del dataset
    personalizzato; altri dataset, tabelle, eliminazioni e job non a secco sono vietati;
  - `update_table` cambia solo i campi nominati e rifiuta un `etag` superato; `create_table` rifiuta
    un nome occupato; ogni scrittura cambia l'`etag`;
  - gli errori di scrittura si programmano per vista, con scrittura avvenuta o no, e l'esito di una
    prova a secco può cambiare dopo una scrittura;
  - i test esistenti restano verdi senza modifiche.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. Estendere `FakeObject` e `FakeBigQueryClient` in `tests/unit/bigquery_fakes.py`.
  3. Aggiungere a `tests/unit/conftest.py` la fixture `deploy_bigquery`.

### [x] T04 – Contrassegno e `edited` in `views diff`

- Criteri: 07-C17
- Dipende da: T02, T03
- Test: `tests/unit/test_views_diff.py` e `test_views_library.py`: la riga 07-C17. Inoltre l'impronta
  è uguale per testi uguali secondo `same_text`, cambia con SQL o descrizione e sta nei limiti di
  un'etichetta; un valore con altra forma o versione non corrisponde mai.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. Aggiungere a `_views.py` `fingerprint` e `marker_state`.
  3. Aggiungere `ViewDiff.edited`, la chiave nel JSON e la colonna `Edited` in tabella.

### [x] T05 – Colonne che cambiano in `views check`

- Criteri: 07-C14 (`check`)
- Dipende da: T01, T02, T03
- Test: `tests/unit/test_views_columns.py`: la riga 07-C14 per `check`; `--published` non dà questi
  avvisi; esito e codice di uscita invariati. Il test di T01 si aggiorna: ora `get_table` si fa anche
  per ogni file pubblicato.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. Aggiungere a `_views.py` il confronto delle colonne.
  3. Leggere in `check` i metadati delle viste pubblicate che hanno un file e aggiungere l'avviso.

### [x] T06 – Colonne senza nome in `views check`

- Criteri: 07-C15 (`check`, `query`)
- Dipende da: T02, T03
- Test: `tests/unit/test_views_columns.py`: la riga 07-C15 per `check`; `query` e `--published`
  invariati; la seconda prova porta il tetto ai byte; un errore di rete nella seconda prova → errore
  di BigQuery, non vista non valida.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. Aggiungere a `_views.py` la seconda prova a secco per i nomi sospetti e usarla in `check`.

### [x] T07 – Classificazione degli errori di scrittura

- Criteri: preparazione di 07-C11, 07-C12, 07-C13 e 07-C22
- Dipende da: nessuno
- Test: `tests/unit/test_bigquery_errors.py`: `write_failure` per ogni riga della tabella degli errori
  del piano; un'eccezione sconosciuta è incerta; per un permesso negato il messaggio chiede i permessi
  di creare e aggiornare viste. I test esistenti restano invariati.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. Aggiungere a `_bigquery.py` `WRITE_TIMEOUT` e `write_failure`.

### [x] T08 – Piano: azioni, rifiuti e file non validi

- Criteri: 07-C03, 07-C04, 07-C05, 07-C06, 07-C14, 07-C15 (piano, libreria)
- Dipende da: T04, T05, T06
- Test: `tests/unit/test_deploy_plan.py`, a livello di libreria:
  - le righe 07-C03…07-C06 per la parte del piano, compresi i problemi elencati tutti insieme;
  - `adopt` o `force` senza nomi → `DeployOptionError`, e nome senza file → `UnknownViewError`, prima
    di costruire il client;
  - colonne cambiate e colonne senza nome nel piano; una vista non valida e anche da proteggere è non
    valida, con il rifiuto come avviso;
  - nessuna scrittura; il `repr` del piano non contiene SQL né descrizioni.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. Aggiungere `DeployOptionError` a `exceptions.py`.
  3. Creare `deploy.py` con `ColumnChanges`, `ViewDeploy`, `DeployPlan` e `plan_views`, ancora in
     ordine di nome; log `views.planned`.

### [x] T09 – Piano: ordine, dipendenze e viste a valle

- Criteri: 07-C07, 07-C08, 07-C14 (da riprovare), 07-C16 (piano)
- Dipende da: T08
- Test: `tests/unit/test_deploy_order.py` e `test_deploy_downstream.py`, a livello di libreria: le righe
  07-C07, 07-C08 e 07-C16 per la parte del piano; ciclo nel grafo misto → non valida; rifiuto del
  controllo locale o ciclo → mai "da riprovare".
- Passi:
  1. Scrivere i test e vederli fallire.
  2. Costruire il grafo con il SQL dei file considerati e quello pubblicato delle altre viste.
  3. Ordinare le viste e segnare quelle da riprovare e le dipendenze fuori dal piano.
  4. Ricavare le viste a valle e gli avvisi su quelle che non si possono analizzare.

### [x] T10 – Pubblicazione nella libreria

- Criteri: 07-C01, 07-C02, 07-C03, 07-C04, 07-C05, 07-C07 (scritture), 07-C21 (piano non pubblicabile)
- Dipende da: T07, T09
- Test: `tests/unit/test_deploy_write.py` e `test_deploy_order.py`, a livello di libreria:
  - le righe 07-C01…07-C03; sostituzione con `adopt` e con `force`; ordine delle scritture;
  - prova rinviata riuscita → pubblicata; rifiutata → `DeployStoppedError` con il resoconto;
  - piano non pubblicabile, o di un altro progetto o dataset → `DeployPlanError` senza richieste;
  - file cambiato dopo il piano → si pubblica il contenuto del piano;
  - ogni scrittura parte con `retry=None` e `WRITE_TIMEOUT`.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. Aggiungere `DeployPlanError` e `DeployStoppedError` a `exceptions.py`.
  3. Aggiungere `DeployReport` e `deploy_views`, con le due sole funzioni private che scrivono e la
     prova rinviata. Da subito ogni errore di scrittura ferma il giro, senza ritentativi.
  4. Log `views.write` e `views.deployed`.

### [x] T11 – Interruzioni ed esiti incerti

- Criteri: 07-C11, 07-C12, 07-C13, 07-C22 (sessione durante le scritture, permesso negato)
- Dipende da: T10
- Test: `tests/unit/test_deploy_failures.py`, a livello di libreria: le righe 07-C11…07-C13; sessione
  scaduta alla seconda scrittura; interruzione tra due scritture e durante una scrittura; errore di rete
  nella prova rinviata → non tentata. Un test con il client vero e un trasporto finto conta le richieste
  HTTP di creazione e aggiornamento.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. Aggiungere `UncertainWriteError` a `exceptions.py`.
  3. Dare a ogni classe di errore il suo esito e il suo `stopped`.
  4. Aggiungere la rilettura unica dopo un esito incerto.

### [x] T12 – Riprova delle viste a valle

- Criteri: 07-C16 (dopo la pubblicazione), 07-C14 (elenco nel resoconto)
- Dipende da: T11
- Test: `tests/unit/test_deploy_downstream.py`, a livello di libreria: vista a valle valida e non
  valida; riprova anche dopo uno stop, ma solo per le sostituzioni riuscite; errore di rete o di
  sessione → `downstream_error`, senza eccezione; vista da riprovare con colonne cambiate → elenco nel
  resoconto.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. Aggiungere la riprova alla fine di `deploy_views`, anche quando si è fermata.

### [x] T13 – JSON e interfaccia della libreria

- Criteri: 07-C20, 07-C21 (libreria)
- Dipende da: T12
- Test: `tests/unit/test_deploy_library.py`: chiavi esatte di `to_json` per piano, resoconto e
  interruzione; esiti `null` nel piano; `__all__`; eccezioni derivate da `DtmError`, con quella
  dell'esito incerto distinta; niente su standard output, standard input mai letto.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. Aggiungere `to_json` e `__all__` a `deploy.py`.

### [x] T14 – Presentazione del piano, del resoconto e codici di uscita

- Criteri: preparazione di 07-C09, 07-C10 e 07-C20
- Dipende da: T13
- Test: `tests/unit/test_deploy_cli.py`, sulle funzioni di presentazione:
  - piano con ordine, azioni, differenze, colonne cambiate, viste a valle e avvisi; resoconto con esiti
    e rilettura dell'incerto; parentesi quadre stampate alla lettera;
  - testo della domanda con i conteggi;
  - codice di uscita per ogni resoconto e per le combinazioni, con le precedenze del piano.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. Aggiungere `EXIT_REFUSED = 9` ed `EXIT_UNCERTAIN = 10` a `cli/_common.py`.
  3. Scrivere in `cli/views.py` le funzioni che mostrano piano e resoconto e quella che calcola il
     codice, ancora senza comando.

### [x] T15 – Comando `views deploy`

- Criteri: 07-C01…07-C16, 07-C20, 07-C21, 07-C22 (CLI)
- Dipende da: T14
- Test:
  - `tests/unit/test_deploy_cli.py`: le righe 07-C09, 07-C10 e 07-C22;
  - dalla CLI, nei file di test già creati, i codici di uscita e i messaggi dei criteri
    07-C01…07-C08 e 07-C11…07-C16;
  - `tests/unit/test_deploy_library.py`: JSON della CLI uguale a `to_json`, un solo oggetto anche dopo
    un'interruzione.
- Passi:
  1. Scrivere i test e vederli fallire; `ContentRepo.run` accetta una risposta e un terminale simulato.
  2. Far tradurre a `view_errors` `DeployOptionError` in 2.
  3. Aggiungere il comando `deploy`, con controlli d'uso prima della rete, conferma unica e resoconto
     anche dalle eccezioni.
  4. Correggere il testo di aiuto del gruppo `views`, che dice che BigQuery è solo letto.

### [x] T16 – Scritture ammesse, segreti e isolamento

- Criteri: 07-C18, 07-C19, 07-C24
- Dipende da: T15
- Test:
  - `tests/unit/test_deploy_isolation.py`: la riga 07-C18 e, della riga 07-C24, guardia di rete e
    valori finti;
  - `tests/unit/test_deploy_secrets.py`: la riga 07-C19.
- Passi:
  1. Scrivere i test; correggere il codice dove falliscono.

### [x] T17 – Guida per l'agente e traccia di `AGENTS.md`

- Criteri: 07-C23 (guida)
- Dipende da: T15 (la guida cita solo comandi che esistono)
- Test: `tests/unit/test_guide.py`: la riga 07-C23 per la guida; nella traccia di
  `AGENTS.md` la sezione sulla pubblicazione cita `views deploy` e chiede chi approva il piano.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. Aggiornare `resources/guide.md`: giro, regole su `--yes`, `--adopt` e `--force`, nessun rilancio
     dopo un'uscita 10, codici 9 e 10.
  3. Aggiornare `resources/content_agents.md`.

### [x] T18 – Documentazione pubblicata

- Criteri: 07-C23 (sito e README), 07-C24 (valori finti)
- Dipende da: T17
- Test: `tests/unit/test_docs_site.py`: la riga 07-C23 per le pagine e il README;
  `uv run mkdocs build --strict`.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. Aggiornare `docs/views.md`, comprese le novità di `check` e `diff`, e `docs/api/views.md`, che
     documenta anche `deploy`.
  3. Aggiornare `docs/index.md`, `docs/authentication.md` e `README.md`.

### [x] T19 – Test di integrazione che scrive

- Criteri: 07-C24 (test dal vivo escluso e saltato), verifica manuale della spec
- Dipende da: T15
- Test: `tests/unit/test_deploy_isolation.py`: senza `DTM_IT_ALLOW_WRITES` il test dal vivo salta, e il
  giro normale non lo raccoglie. `tests/integration/test_deploy_live.py` prova i casi della sezione
  "Verifica manuale" della spec, più la stabilità dell'`etag` tra piano e scrittura.
- Passi:
  1. Scrivere il test unitario e vederlo fallire.
  2. Aggiungere la variabile a `tests/integration/conftest.py` e scrivere il test dal vivo, che si ferma
     se un nome esiste già.
  3. Scrivere la pulizia: solo le viste create in quell'esecuzione, anche in caso di errore, con il
     conteggio di quelle rimaste.
  4. Descrivere test, variabile e pulizia in `CONTRIBUTING.md`.

### [x] T20 – Prova di pubblicazione sul datamart reale (manuale, facoltativa)

- Criteri: verifica manuale della spec (facoltativa)
- Dipende da: T16, T19
- Chi: maintainer
- Cosa fare: con la sessione aperta, lanciare `tests/integration/test_deploy_live.py` con le variabili
  `DTM_IT_*` e `DTM_IT_ALLOW_WRITES=1`. Scrive nel dataset personalizzato viste con il prefisso
  `zz_pynteracta_dtm_test_` e alla fine le elimina: controllare che non ne restino. Annotare, senza nomi
  o valori reali:
  - se BigQuery conserva il SQL così come lo riceve (il secondo giro dà "invariata");
  - se una vista appena pubblicata è subito visibile a quella che ne dipende;
  - se l'`etag` resta uguale tra piano e scrittura;
  - se l'aggiornamento conserva le descrizioni delle colonne;
  - se BigQuery accetta una vista con una colonna senza nome.

  Se il SQL non è conservato o la dipendenza non è visibile, fermarsi: piano ed eventualmente spec vanno
  corretti prima di T21.
- Esito: fatta dal maintainer il 2026-12-17, dopo T21, 4 test passati su 4; la pulizia finale non ha
  segnalato viste rimaste.
  - BigQuery conserva il SQL così come lo riceve: il secondo giro dà "invariata".
  - Una vista appena pubblicata è subito visibile a quella che ne dipende.
  - L'`etag` resta uguale tra due letture senza scritture in mezzo.
  - L'aggiornamento conserva la descrizione di una colonna che mantiene nome e tipo. Riportato in
    `docs/views.md`.
  - BigQuery accetta una vista con una colonna senza nome. Lo strumento continua a rifiutarla, come
    decide la spec.

  Né la spec né il comportamento previsto dal piano vanno corretti.

### [x] T21 – Chiusura: PRD e documenti

- Criteri: requisiti nuovi della spec
- Dipende da: T16, T18, T19; se T20 è stato fatto, dal suo esito
- Test: nessuno; si verifica rileggendo il PRD contro la sezione "Requisiti nuovi" della spec e con i
  controlli bloccanti, `uv run mkdocs build --strict` e `uv run pre-commit run --all-files`.
- Passi:
  1. In `specs/prd.md` confermare e precisare RF-019 e RF-020, precisare RF-017, RF-018, RF-024, RNF-004
     e RNF-009, aggiungere RF-023e.
  2. Chiudere nel PRD la questione "Scritture nei test di integrazione" e aggiornare la storia.
  3. Se T20 è stato fatto, riportare in `docs/views.md` l'esito sulle descrizioni delle colonne.
  4. Controllare che `CLAUDE.md` non vada aggiornato: nessuna dipendenza nuova nello Stack.

## Copertura dei criteri

| Criterio | Task |
|---|---|
| 07-C01 | T10, T15 |
| 07-C02 | T10, T15 |
| 07-C03 | T08, T10, T15 |
| 07-C04 | T08, T10, T15 |
| 07-C05 | T08, T10, T15 |
| 07-C06 | T08, T15 |
| 07-C07 | T09, T10, T15 |
| 07-C08 | T09, T15 |
| 07-C09 | T14, T15 |
| 07-C10 | T14, T15 |
| 07-C11 | T11, T15 |
| 07-C12 | T11, T15 |
| 07-C13 | T11, T15 |
| 07-C14 | T05, T08, T09, T12, T15 |
| 07-C15 | T06, T08, T15 |
| 07-C16 | T09, T12, T15 |
| 07-C17 | T04 |
| 07-C18 | T03, T16 |
| 07-C19 | T16 |
| 07-C20 | T13, T14, T15 |
| 07-C21 | T10, T13, T15 |
| 07-C22 | T11, T15 |
| 07-C23 | T17, T18 |
| 07-C24 | T03, T16, T18, T19 |
