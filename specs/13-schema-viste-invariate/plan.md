# Piano 13 – Colonne non aggiornate delle viste invariate: avviso e `views deploy --refresh`

Stato: approvato
Spec: [spec.md](spec.md)

## Panoramica

Nessun modulo nuovo e nessuna dipendenza nuova. Il confronto tra le colonne della prova a secco e
quelle che BigQuery riporta esiste già (`_views.column_changes`): oggi lo usano `views check`, per
ogni file pubblicato, e `views deploy`, solo per le viste da sostituire. Il piano lo porta in un
punto solo di `_views.py`, che dice anche se le colonne sono **non aggiornate** (SQL uguale, colonne
diverse) e produce i testi degli avvisi, e lo usa in tre posti: `check`, il piano di `deploy` per le
viste con il SQL uguale, il controllo delle viste a valle.

`--refresh` è un'azione nuova del piano, `refresh`, scritta con la funzione che già aggiorna le
viste sul posto (`update_table` con `view_query`, `description` e `labels`, una volta, con l'`etag`
della vista letta). Cambia solo il testo SQL inviato, che deve essere diverso carattere per
carattere da quello pubblicato e uguale al file per la regola dei testi uguali:

- se il testo pubblicato non è identico al SQL del file, si invia il SQL del file;
- se è identico, si invia il SQL del file più uno spazio in coda.

Così due aggiornamenti successivi alternano le due forme e il testo non cresce. Lo spazio in coda è
l'unica variante provata dal vivo (spec, "Comportamento attuale"); il contrassegno non cambia,
perché l'impronta si calcola sulle righe senza gli spazi finali.

Dopo la scrittura una lettura dei metadati confronta le colonne riportate con quelle della prova a
secco del piano e decide tra `refreshed` e `stale`.

## Moduli e file

| File | Nuovo o modificato | Responsabilità |
|---|---|---|
| `src/pynteracta_dtm/_views.py` | modificato | `compared_columns(file_sql, published, tried)`: colonne che differiscono e se sono non aggiornate, al posto di `deploy._column_changes` e del corpo di `views._column_warnings`; testi degli avvisi sulle colonne |
| `src/pynteracta_dtm/views.py` | modificato | `ViewCheck` guadagna `columns` e `stale_schema`; `check` sceglie l'avviso secondo il caso; `to_json` rende `columns` nella forma di `deploy` |
| `src/pynteracta_dtm/deploy.py` | modificato | `plan_views(…, refresh=False)`; azione `refresh`, esiti `refreshed` e `stale`; `ViewDeploy.stale_schema`; prova a secco delle viste con il SQL uguale; testo da inviare e rilettura dopo la scrittura; confronto delle colonne delle viste a valle; conteggio nei log |
| `src/pynteracta_dtm/cli/views.py` | modificato | opzione `--refresh`; domanda di conferma; avvisi nuovi del resoconto e delle viste a valle; testi che oggi dicono solo «replaced» |
| `src/pynteracta_dtm/resources/guide.md` | modificato | i due avvisi, che cosa dire alla persona, la regola su `--refresh` |
| `docs/usage/views.md`, `catalog.md`, `reading.md` e le tre `.it.md` | modificato | come nella sezione "Documentazione" della spec; nessuna pagina nuova o spostata |
| `CONTRIBUTING.md` | modificato | una riga: che cosa prova in più il test che scrive |
| `tests/unit/bigquery_fakes.py` | modificato | il client finto ricalcola le colonne di una vista solo se il testo SQL ricevuto è diverso da quello che ha; `keeps_columns` e `read_errors_after` per i casi di 13-C11 e 13-C20 |
| `tests/unit/test_deploy_refresh.py` | nuovo | piano con `--refresh`, scrittura, rilettura ed esiti |
| `tests/unit/test_views_columns.py`, `test_views_library.py` | modificato | i due avvisi di `check` e il suo JSON |
| `tests/unit/test_deploy_plan.py`, `test_deploy_downstream.py`, `test_deploy_failures.py`, `test_deploy_cli.py`, `test_deploy_library.py`, `test_deploy_secrets.py`, `test_deploy_isolation.py` | modificato | prova a secco delle viste uguali, viste a valle, errori, CLI, JSON e libreria, log, scritture ammesse e valori finti |
| `tests/unit/test_guide.py`, `test_docs_site.py` | modificato | guida e pagine |
| `tests/integration/test_deploy_live.py` | modificato | la prova dal vivo di 13-C17 |
| `specs/prd.md` | modificato | in chiusura: precisazioni di RF-017, RF-019, RF-020 e RNF-004, attori di §2, rimando alla «spec 13» nel registro, storia |

`content.py`, `_sql.py`, `_bigquery.py`, `exceptions.py`, `cli/_common.py`, `catalog.py`,
`reading.py`, `pyproject.toml` e `mkdocs.yml` non si toccano: `DeployOptionError` e la sua
traduzione in uscita 2 ci sono già.

## Modello dati e migrazioni

Nessuna modifica al profilo e nessun dato salvato. Cambiano tre tipi, tutti con campi nuovi che
hanno un valore predefinito, e due alias.

| Tipo | Che cosa cambia |
|---|---|
| `views.ViewCheck` | `columns: ColumnChanges \| None = None`, `stale_schema: bool \| None = None`, messi prima di `warnings` |
| `deploy.ViewDeploy` | `stale_schema: bool \| None = False`, dopo `columns` |
| `deploy.DeployAction` | più `"refresh"` |
| `deploy.DeployOutcome` | più `"refreshed"` e `"stale"` |
| `deploy._Content` (privato) | `schema`: le colonne della prova a secco, per la rilettura |
| `deploy._Reader` (privato) | `schema`, le colonne riportate lette con il piano, e `has_file` |

Valori di `stale_schema`:

| Dove | `true` | `false` | `null` |
|---|---|---|---|
| `views check` sui file | colonne non aggiornate | ogni altro caso | mai |
| `views check --published` | mai | mai | sempre: non confronta |
| vista del piano | colonne non aggiornate | ogni altro caso, anche colonne non confrontabili | mai |
| vista del resoconto | come nel piano; dopo `stale` | dopo `refreshed` verificato | rilettura non riuscita |
| vista a valle nel piano | mai | mai | sempre: non ancora provata |
| vista a valle nel resoconto | valida, con colonne diverse da quelle riportate | valida, con colonne uguali | non valida o colonne non confrontabili |

Nel JSON le viste a valle passano da `name`, `outcome`, `reason` a `name`, `outcome`, `reason`,
`columns`, `stale_schema`, `warnings`. Le chiavi esistenti restano, nello stesso ordine.

## Flussi

### Confronto: `_views.compared_columns(file_sql, published, tried)`

Restituisce `(ColumnChanges | None, stale)`. Le colonne sono `None`, e `stale` è falso, se la vista
pubblicata è in SQL legacy, se uno dei due schemi manca o se sono uguali. `stale` è vero se le
colonne differiscono e `same_text(file_sql, published.sql)`. Per una vista a valle si passa come
`file_sql` il SQL pubblicato: se le colonne differiscono sono per forza non aggiornate.

### `views check`

Come oggi fino alle prove a secco. Poi, per ogni vista mostrata, valida e pubblicata come vista
standard, `compared_columns` dà colonne e indicazione; l'avviso è quello di oggi se `stale` è falso,
quello nuovo se è vero. `_finish` mette `columns` e `stale_schema` nell'esito; per le viste senza
confronto `stale_schema` è `false`. `_check_published` non cambia e lascia `None`.

### Piano: `plan_views(resolved, names=(), *, adopt=False, force=False, refresh=False)`

`refresh` senza nomi solleva `DeployOptionError`, come `adopt` e `force`, prima di costruire il
client. Per ogni vista `_Planner._action` fa come oggi fino a `changed_parts`, poi:

```text
"sql" in changed                → come oggi: replace, refused o invalid
changed == ["description"]      → come oggi (_checked, con prova a secco), poi:
    colonne diverse             → stale_schema, avviso con il rimedio
    con refresh, non rifiutata  → azione refresh, senza l'avviso; restano changed e diff
changed vuoto                   → base = unchanged se gestita, altrimenti mark; poi:
    file non valido in locale   → base, avviso "colonne non confrontate"; nessuna prova a secco
    prova rifiutata, o oltre il
    tetto senza colonne         → base, avviso "colonne non confrontate"
    colonne uguali              → base
    colonne diverse             → base, columns, stale_schema, avviso con il rimedio
    con refresh:
        gestita, oppure senza contrassegno con adopt,
        oppure modificata a mano con force          → azione refresh, senza l'avviso
        altrimenti                                  → mark, avviso "serve anche --adopt" o "--force"
```

La prova a secco è quella dei file da creare (`try_file`, con `definition=True` e il tetto ai byte).
Un errore di BigQuery o di rete che non è un rifiuto del SQL sale come oggi (`BigQueryError`, uscita
5). `estimated_bytes` e `over_limit` delle viste con il SQL uguale restano come oggi, vuoti.

`refresh` entra tra le azioni che scrivono (`_WRITES`) ma non tra quelle che cambiano ciò che le
altre viste vedono (`_CHANGES`): non fa partire prove rinviate. Le viste a valle e gli avvisi su
quelle di cui non si conoscono le dipendenze si calcolano sulle viste da sostituire **o da
aggiornare**. Per ogni vista a valle `_Reader` conserva le colonne riportate, dalla lettura già
fatta per il piano, e se ha un file.

`DeployPlan.empty` non cambia: un piano di sole viste `unchanged` resta vuoto anche con gli avvisi.

### Pubblicazione: `deploy_views(resolved, plan)`

Per una vista `refresh`, `_publish`:

1. se dipende da una vista creata o sostituita in questa esecuzione, ripete la prova a secco come
   per le viste da sostituire (`_check_again`): un rifiuto ferma con `invalid` (7), come nella spec
   07; le colonne attese diventano quelle della nuova prova;
2. chiama `_update` con il testo scelto come in "Panoramica"; gli errori passano da `_failed`, senza
   differenze: `failed` (5), `uncertain` con rilettura (10), `refused` per l'`etag` (9);
3. registra l'esito `refreshed` con `stale_schema=None`, poi rilegge la vista una volta
   (`read_published`) e confronta le colonne riportate con quelle attese:
   - uguali → `stale_schema=False`;
   - diverse → esito `stale`, `stale_schema=True`, avviso;
   - lettura non riuscita (`DtmError`) → resta `refreshed` con `None`, avviso;
4. scrive l'evento `views.write` con l'esito finale e passa alla vista successiva.

L'esito si registra prima della rilettura: un'interruzione da tastiera in quel punto non rende
incerta una scrittura già riuscita.

`check_downstream` considera le viste a valle di quelle con esito `replaced`, `refreshed` o `stale`.
Dopo la prova a secco di ognuna, se è valida e ha le colonne, `compared_columns` le confronta con
quelle di `_Reader`; se differiscono l'esito porta `columns`, `stale_schema=True` e l'avviso, con il
comando solo se la vista ha un file. Una vista a valle che questa esecuzione ha appena aggiornato
non si confronta: prende `stale_schema` dal suo esito. Nessuna lettura in più e nessuna scrittura.

Un piano vuoto restituisce, come oggi, le viste del piano con l'esito `unchanged`: avvisi, colonne e
`stale_schema` restano quelli del piano.

### CLI

`deploy_command` passa `refresh` a `plan_views`; i controlli che precedono il piano non cambiano.
`_print_plan` mostra già le colonne di ogni vista che le ha. `_question` conta anche le viste da
aggiornare. `_warn_report` emette, oltre agli avvisi nuovi del resoconto, quelli delle viste che non
erano nel piano e quelli delle viste a valle. `_deploy_code` non cambia: `stale` non è un errore.

## Interfaccia

Opzione nuova di `views deploy`:

```text
--refresh    Update the columns that BigQuery lists for the named views, when their SQL is
             equal to the file.
```

Messaggi, in inglese; `{columns}` è il testo di `column_text`, `{name}` il nome della vista.

| Quando | Testo |
|---|---|
| file che cambierebbe le colonne (oggi) | `its columns differ from those of the published view: {columns}` |
| colonne non aggiornate | `BigQuery still lists the old columns of the published view, which already returns the new ones: {columns}. To update them: views deploy --refresh {name}` |
| colonne non confrontabili | `its columns could not be compared with those that BigQuery lists: check it with 'views check'` |
| `--refresh`, vista senza contrassegno | `only its mark is written, because it was not published by pynteracta-dtm: to update its columns give its name with --adopt too` |
| `--refresh`, vista modificata a mano | `only its mark is written, because it was changed by hand after the last deploy: to update its columns give its name with --force too` |
| esito `stale` | `BigQuery did not update its columns after the write: save the view again from the BigQuery console` |
| rilettura non riuscita | `its columns were not checked again after the write: check them with 'views check'` |
| vista a valle senza file | `BigQuery still lists its old columns ({columns}) and it has no file: save it again where it is managed` |
| opzioni senza nomi | `--adopt, --force and --refresh need the names of the views` |

- Domanda di conferma: a `new`, `replaced` e `only marked` si aggiunge `refreshed`, per
  esempio `Publish 1 view to dataset 'example_custom' (1 refreshed)?`.
- I tre testi della CLI e l'avviso di `deploy` che dicono «the replaced ones» diventano «the
  replaced or refreshed ones». Il titolo della sezione di `docs/usage/views.md` resta, per non
  cambiare l'ancora.
- La tabella di `views check` non cambia: gli avvisi vanno sullo standard error, come oggi.
- Codici di uscita: nessuno nuovo.

## Configurazione

Nessuna variabile nuova. Il test dal vivo usa quelle che ci sono già, compresa
`DTM_IT_ALLOW_WRITES`.

## Sicurezza e dati personali

- **RNF-004**: la scrittura di `refresh` passa da `_update`, l'unica funzione che aggiorna una
  vista, sugli stessi tre campi di una sostituzione. L'azione nasce solo per una vista considerata,
  che con `refresh` è per forza nominata, che ha un file ed è gestita o indicata con `--adopt` o
  `--force`. Nessun SQL di scrittura, nessuna eliminazione, nessuna scrittura sulle viste a valle.
  Il test che controlla dove il codice nomina i metodi di scrittura resta verde senza modifiche.
- **RNF-005**: `retry=None` come oggi; la rilettura è una lettura e non ripete la scrittura; dopo
  `stale` non si riprova.
- **RNF-006**: le prove a secco in più passano da `_views.dry_run`, che mette sempre il tetto.
- **RNF-007, RNF-001**: i log guadagnano solo il conteggio `stale_columns` negli eventi
  `views.planned` e `views.deployed` e i valori nuovi di azione ed esito. Nomi di colonne e testi
  degli avvisi stanno nei risultati, non nei log.
- **RNF-003**: nomi finti in test, pagine e guida; `spec.md` e `plan.md` della spec 13 entrano
  nell'elenco dei file controllati da `test_spec_files_use_only_fake_values`.
- **RNF-009**: tutti i test nuovi usano il client finto; quello dal vivo sta nel file che già si
  salta senza `DTM_IT_ALLOW_WRITES`.

## Test di caratterizzazione

| Codice esistente | Comportamento da fissare | Test previsto |
|---|---|---|
| `views.to_json` per `ViewCheck` | le nove chiavi di oggi e il loro ordine, con e senza `--published`: oggi nessun test le elenca | `test_views_library.py`: elenco delle chiavi del JSON di `check` |
| `_Planner._action`, vista uguale al file | un file uguale alla pubblicata ma che non passa il controllo locale resta `unchanged` e non ferma il piano | c'è già (`test_equal_view_is_not_checked_even_if_its_sql_cannot_be_parsed`): resta verde |
| `cli.views._warn_report` | gli avvisi del piano non si ripetono con il resoconto | c'è già (`test_report_shows_outcomes_and_downstream`) |
| client finto, scrittura di una vista | oggi ricalcola le colonne a ogni scrittura del SQL | `test_deploy_isolation.py`: con un testo diverso le ricalcola (verde oggi), con lo stesso testo no (nuovo) |

Tre test esistenti fissano un comportamento che la spec 13 cambia apposta, e si aggiornano nel task
che lo cambia:

- `test_equal_view_is_unchanged_or_only_marked` (07-C03) afferma che per una vista uguale non parte
  nessuna prova a secco: ora ne parte una, con il tetto;
- `test_same_sql_with_new_columns_is_a_warning` (07-C14) aspetta il testo vecchio dell'avviso;
- `test_json_of_a_plan` e `test_json_of_a_report` (07-C20) elencano le chiavi delle viste e delle
  viste a valle.

## Strategia di test

| Criterio | Test previsto | Tipo |
|---|---|---|
| 13-C01 | `test_views_columns.py`: SQL uguale e colonne diverse danno l'avviso nuovo, con colonne e `views deploy --refresh example_a`; esito valido; uguale con descrizione diversa; dalla CLI uscita 0 | unitario |
| 13-C02 | `test_views_columns.py`: i casi parametrizzati di oggi, con SQL diverso, restano sul testo vecchio e senza `--refresh` | unitario |
| 13-C03 | `test_views_columns.py`, `test_views_library.py`: `columns` e `stale_schema` nei tre casi; il testo resta in `warnings`; chiavi del JSON | unitario |
| 13-C04 | `test_deploy_refresh.py`: vista gestita con colonne non aggiornate → `unchanged`, colonne, `stale_schema`, avviso; nessuna scrittura; dalla CLI con `--yes` e con `--dry-run` uscita 0 e nessuna domanda | unitario |
| 13-C05 | `test_deploy_plan.py` (`test_options_need_names` con `refresh`), `test_deploy_cli.py`: uscita 2 e client mai costruito | unitario |
| 13-C06 | `test_deploy_refresh.py`: azione `refresh`, una sola `update_table` con `retry=None`; testo inviato diverso da quello pubblicato e uguale per `same_text`; etichette altrui conservate; esito `refreshed`; poi `diff_views` dà `equal` e un nuovo piano `unchanged` senza scritture; secondo aggiornamento: il testo torna quello del file | unitario |
| 13-C07 | `test_deploy_refresh.py`: colonne già uguali → `unchanged`, nessuna scrittura; ordine e maiuscole non contano | unitario |
| 13-C08 | `test_deploy_refresh.py`: SQL diverso → `replace`, anche `refused` e `invalid` come senza l'opzione; non pubblicata → `create`; conflitto → `refused` | unitario |
| 13-C09 | `test_deploy_refresh.py`: senza contrassegno e modificata a mano, con e senza `--adopt` e `--force`; con la sola `--refresh` si scrive solo `labels` | unitario |
| 13-C10 | `test_deploy_refresh.py`: `A --refresh` con B non aggiornata, con file e senza: nessuna scrittura su B | unitario |
| 13-C11 | `test_deploy_refresh.py`: con `keeps_columns` l'esito è `stale`, una sola scrittura, la vista successiva si pubblica, uscita 0 dalla CLI | unitario |
| 13-C12 | `test_deploy_failures.py`: per una vista `refresh`, risposta mancata → una richiesta, `uncertain`, 10; `etag` cambiato → `refused`, 9; rifiuto di BigQuery, anche con il messaggio del limite di frequenza → `failed`, 5; le viste dopo restano `not_attempted` | unitario |
| 13-C13 | `test_deploy_downstream.py`: dopo `replace` e dopo `refresh`, vista a valle con colonne diverse → colonne, `stale_schema`, avviso con il comando se ha un file e senza se non lo ha; nessuna scrittura; uscita 0; una non valida dà ancora 7; una appena aggiornata non è segnalata | unitario |
| 13-C14 | `test_deploy_secrets.py`: evento `views.write` con azione `refresh` ed esito; `stale_columns` nei conteggi; nei log nessun nome di colonna, SQL, descrizione o motivo | unitario |
| 13-C15 | `test_deploy_library.py`, `test_views_library.py`: `plan_views(refresh=True)` senza nomi solleva `DeployOptionError` prima di ogni richiesta; campi nuovi di `ViewCheck` e `ViewDeploy`; JSON di piano e resoconto; niente standard output né input | unitario |
| 13-C16 | `test_guide.py`: la guida cita i due avvisi e la regola su `--refresh`; `test_docs_site.py`: le sei pagine nominano `--refresh` o rimandano alla pagina delle viste; build del sito nei controlli di verifica | unitario |
| 13-C17 | `test_deploy_live.py`: due viste di prova, la seconda `SELECT *` dalla prima; due giri di modifica, `check`, `deploy --refresh`, lettura delle colonne e `diff`, con una pausa tra i giri | integrazione, lanciato dal maintainer |
| 13-C18 | `test_deploy_refresh.py`: sola descrizione diversa, senza `--refresh` → `replace` e avviso che resta nel resoconto; con `--refresh` → `refresh`, `diff` della descrizione nel piano, una scrittura con descrizione nuova | unitario |
| 13-C19 | `test_deploy_refresh.py`: prova a secco rifiutata, e oltre il tetto senza colonne → azione di oggi, avviso, piano pubblicabile; con `--refresh` nessuna scrittura del SQL; ogni prova ha il tetto | unitario |
| 13-C20 | `test_deploy_refresh.py`: con `read_errors_after` l'esito è `refreshed`, `stale_schema` è `null`, c'è l'avviso, uscita 0 | unitario |
| 13-C21 | `test_deploy_isolation.py`: il test che elenca le scritture ammesse corre anche con `--refresh`; `views check` e `deploy --dry-run --refresh` non scrivono; il client finto rifiuta ancora ogni altro campo | unitario |
| 13-C22 | `test_deploy_isolation.py`: `spec.md` e `plan.md` della 13 tra i file con soli valori finti; i test che già provano il salto e l'esclusione del file dal vivo coprono anche il test nuovo | unitario |
| 13-C23 | `test_deploy_cli.py`: piano con una sola vista `refresh`: domanda unica con `1 refreshed`, no → 1 senza scritture; `--dry-run` → 0; `--output json --yes` → un solo oggetto con `action: refresh` | unitario |

## Scelte tecniche

| Scelta | Alternative scartate | Motivo |
|---|---|---|
| Testo inviato: il SQL del file, oppure il SQL del file più uno spazio in coda se il pubblicato è già identico | A capo in coda; commento con data; campo `schema`; `CREATE OR REPLACE VIEW` | Lo spazio in coda è la sola variante provata dal vivo; un commento cambierebbe l'impronta; il DDL è SQL di scrittura (RNF-004). Alternare due forme non fa crescere il testo |
| Colonne attese prese dalla prova a secco del piano, o da quella ripetuta | Nuova prova a secco dopo la scrittura | È ciò che la persona ha visto e confermato; una richiesta in meno |
| Rilettura con una `get_table` | Usare la risposta di `update_table` | La spec chiede una rilettura; così la verifica non dipende da che cosa restituisce la scrittura |
| Colonne riportate delle viste a valle prese dalla lettura fatta per il piano | Rileggerle dopo la pubblicazione | Sostituire una vista a monte non le cambia: è proprio il caso della spec. Nessuna lettura in più |
| `refresh` fuori da `_CHANGES` | Trattarla come una sostituzione | Non cambia ciò che la vista restituisce: non serve riprovare chi la usa prima del suo turno |
| Vista `refresh` che dipende da una sostituita nella stessa esecuzione: prova ripetuta prima di scrivere | Scrivere con le colonne attese del piano | Dopo la sostituzione a monte le colonne attese sono altre: la verifica darebbe `stale` a torto |
| File uguale e non valido in locale: nessuna prova a secco | Provarlo comunque | Resta il comportamento di oggi, fissato da un test: dire che è rotto spetta a `views check` |
| Un solo punto per confronto e testi (`_views.compared_columns`) | Tre copie in `views`, piano e viste a valle | I tre posti devono dire la stessa cosa con le stesse parole |
| `stale_schema` è `bool \| None` | Solo `bool` | La spec chiede `null` dopo una rilettura fallita; lo stesso valore dice "non confrontato" dove il confronto non c'è per costruzione |
| Il client finto ricalcola le colonne solo se il testo cambia | Lasciarlo ricalcolare sempre | Riproduce ciò che si è visto dal vivo: senza, un test passerebbe anche inviando lo stesso testo |
| Test nuovi in `test_deploy_refresh.py` | Distribuirli nei file esistenti | I casi di `--refresh` si leggono insieme; i file esistenti ricevono solo ciò che è loro |

## Rischi

- BigQuery potrebbe non ricalcolare le colonne quando il testo torna identico a una versione già
  avuta, o smettere di distinguere lo spazio in coda → 13-C17 prova due giri; l'esito `stale` lo
  rende visibile senza errori; in quel caso ci si ferma e si torna a questo piano, come dice la spec.
- La rilettura subito dopo la scrittura potrebbe dare ancora le colonne vecchie per un ritardo di
  BigQuery, e l'esito sarebbe `stale` a torto → nelle prove fatte la lettura era già aggiornata; il
  test dal vivo legge subito dopo la scrittura, e se fallisce per questo si torna al piano.
- Limite di frequenza degli aggiornamenti della stessa vista → `refresh` è una scrittura sola per
  vista; il test dal vivo mette una pausa tra i giri e fa meno di cinque aggiornamenti per vista.
- Il piano fa una prova a secco in più per ogni vista uguale al file: `views deploy` senza nomi
  diventa più lento → l'avanzamento sullo standard error (spec 12) copre già la fase «Checking
  views»; nessun costo, perché le prove sono gratuite.
- Con `--published` il JSON di `check` guadagna due chiavi, sempre `null`, perché il tipo è lo
  stesso: la spec dice che lì «nulla cambia» → il comportamento non cambia e le chiavi sono le stesse
  per ogni forma di `check`; lo dice la documentazione.
- Test esistenti che contano le chiamate al client finto possono cambiare numero per le prove a
  secco in più → si aggiornano nel task che introduce la prova, uno per uno, senza toccare ciò che
  affermano sulle scritture.
- Copertura (≥ 85 %) → ogni ramo nuovo di `_action`, della rilettura e del confronto a valle ha un
  caso in "Strategia di test".
