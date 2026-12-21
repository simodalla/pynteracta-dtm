# 10 – Letture tipizzate: i task

Stato: approvata
Branch: `spec_10_letture-tipizzate-task`
Requisiti del PRD: RF-012; toccati RF-013 (output ed export), RF-014 (libreria), RF-023 (codici
di uscita), RF-024 (guida), RNF-001, RNF-003 (ADR 0002), RNF-006, RNF-007, RNF-008 (ADR 0001),
RNF-009, RNF-012; PRD §6 (dati che arrivano a un modello) e questioni aperte (fuso delle colonne di
data, stabilità dei nomi delle colonne)
Dipende da: spec 05 (chiusa): controllo di sola lettura, prova a secco, tetto ai byte e codice 6,
`max_rows` e `hidden_columns`, export nei quattro formati e loro valori; spec 04 (chiusa): lettura
dello schema di una vista dai metadati; spec 06 (chiusa): guida per l'agente e codice 7; spec 03
(chiusa): sessione e codici 4 e 5; ADR 0002: nomi di viste e colonne della piattaforma citabili.
Lascia pronto per le letture tipizzate successive (post, storico degli stati di workflow), che
riuseranno il controllo dello schema, il fuso delle date e il gruppo di comandi per vista

## Scopo

Chi usa `pynteracta-dtm`, persona, agente o script, legge i task di tutte le community senza
scrivere SQL: ogni task arriva come oggetto con campi dai nomi chiari e dai tipi espliciti, date con
il fuso, community del post e, solo se chiesti, nomi ed email di chi lo ha in carico. Se la
piattaforma cambia le viste su cui la lettura si basa, lo strumento se ne accorge prima di leggere e
lo dice, invece di restituire dati sbagliati.

## Comportamento attuale

Nessuno: funzione nuova. I task si leggono oggi solo con `query` e SQL scritto a mano sulla vista
`FACT_TASK`, che restituisce righe come mappe di valori con i nomi delle colonne della vista: date
senza fuso, una colonna chiamata `DATA_ASSEGNAZIONE` che contiene in realtà la scadenza, un intero
0/1 per i cancellati, nessuna community e nessun nome.

## Comportamento

### Chi la usa

- **Operatore**: elenca i task aperti di una community, di una persona o in scadenza, a video o su
  file.
- **Agente di programmazione assistita**: usa gli stessi comandi, di norma con `--output json`; le
  righe che vede entrano nella conversazione con il modello, per questo hanno un tetto, i nomi non
  ci sono se non li chiede la persona e i campi nascosti dal profilo non arrivano.
- **Timer del server**: lancia `tasks list --export` per produrre file a intervalli regolari.
- **Sviluppatore di automazioni**: legge i task da Python come oggetti tipizzati.

Tutti usano la sessione Google del profilo (spec 03).

### Le viste lette

La lettura si basa su viste globali del dataset di lettura, fornite dalla piattaforma e uguali per
ogni cliente (ADR 0002):

| Vista | Colonne usate | Quando |
|---|---|---|
| `FACT_TASK` | `ID_TASK`, `ID_POST`, `NOME_TASK`, `ID_USER`, `ID_GROUP`, `DATA_ASSEGNAZIONE`, `DATA_EVSIONE`, `ULTIMA_MODIFICA`, `CANCELLATO`, `TYPE_ID` | sempre |
| `DATAMART_STATI_ACTUAL_CORE` | `ID_POST`, `ID_COMMUNITY`, `NOME_COMMUNITY` | sempre |
| `DIM_UTENTE` | `ID_UTENTE`, `NOME_UTENTE`, `COGNOME_UTENTE`, `EMAIL` | solo con i nomi |
| `DIM_GROUP` | `ID_GROUP`, `NOME_GROUP` | solo con i nomi |

`FACT_TASK` ha una riga per task; l'assegnatario è un utente o un gruppo. La community viene dalla
vista degli stati attuali dei post, con una riga per post, perché la vista generale dei post non ha
un id del post con cui unirla; un task il cui post non è in quella vista ha la community vuota. I
nomi vengono dalle viste di utenti e gruppi, unite per id. Le unioni non tolgono mai task: un task
senza corrispondenza resta, con i campi uniti vuoti.

Le viste e le loro colonne sono fisse nel pacchetto, non configurazione del profilo; il dataset è
`read_dataset` del profilo.

### Il task

Ogni task ha questi campi, con nomi inglesi per significato:

| Campo | Tipo | Da | Note |
|---|---|---|---|
| `task_id` | intero | `ID_TASK` | obbligatorio; lo stesso id dell'API di Interacta |
| `post_id` | intero | `ID_POST` | obbligatorio; lo stesso id dell'API |
| `title` | testo o vuoto | `NOME_TASK` | |
| `state` | `open` o `done` | `DATA_EVSIONE` | `done` se la data di evasione c'è, `open` se è vuota |
| `due_at` | istante o vuoto | `DATA_ASSEGNAZIONE` | la scadenza del task: il nome della colonna non corrisponde al contenuto |
| `completed_at` | istante o vuoto | `DATA_EVSIONE` | |
| `modified_at` | istante o vuoto | `ULTIMA_MODIFICA` | |
| `deleted` | sì/no o vuoto | `CANCELLATO` | 1 è sì, 0 è no |
| `type_id` | intero o vuoto | `TYPE_ID` | |
| `assignee_user_id` | intero o vuoto | `ID_USER` | |
| `assignee_group_id` | intero o vuoto | `ID_GROUP` | |
| `community_id` | intero o vuoto | `ID_COMMUNITY` | vuoto se il post non è nella vista degli stati |
| `community_name` | testo o vuoto | `NOME_COMMUNITY` | come sopra |
| `assignee_first_name` | testo o vuoto | `NOME_UTENTE` | solo con i nomi |
| `assignee_last_name` | testo o vuoto | `COGNOME_UTENTE` | solo con i nomi |
| `assignee_email` | testo o vuoto | `EMAIL` | solo con i nomi |
| `assignee_group_name` | testo o vuoto | `NOME_GROUP` | solo con i nomi |

**Valori vuoti.** Le colonne della vista ammettono tutte `NULL`. `task_id` e `post_id` sono
obbligatori: una riga in cui mancano rende la lettura non valida (uscita 7, come uno schema
cambiato). Ogni altro campo vuoto resta vuoto, senza valori inventati.

**Date.** Le colonne `DATETIME` della vista non hanno fuso e sono in UTC: verificato confrontando
scadenza, evasione e ultima modifica con i valori dell'API di Interacta. Il task le porta come
istanti con il fuso UTC.

### Elenco: `pynteracta-dtm tasks list`

Elenca i task, ordinati per `task_id` crescente.

**Filtri.** Diventano condizioni della query, mai filtri dopo la lettura; filtri diversi si
combinano con "e", i valori ripetuti dello stesso filtro con "o":

| Opzione | Effetto |
|---|---|
| `--state open\|done\|all` | per stato; predefinito `all` |
| `--community ID` | ripetibile; i task con community vuota non corrispondono |
| `--assignee-user ID` | ripetibile |
| `--assignee-group ID` | ripetibile |
| `--post ID` | ripetibile |
| `--due-from DATA`, `--due-to DATA` | scadenza nell'intervallo, estremi compresi; senza scadenza non corrispondono |
| `--modified-since DATA` | ultima modifica uguale o successiva |
| `--include-deleted` | include i task cancellati, di norma esclusi (sono esclusi solo quelli con `CANCELLATO` = 1) |

Le date dei filtri sono un giorno (`2030-01-31`) o un istante ISO 8601 (`2030-01-31T08:00`, con o
senza fuso). Senza fuso valgono nel fuso di visualizzazione (sotto). Un giorno in `--due-to` vale
fino alla fine del giorno. Un valore che non si legge, o `--due-from` dopo `--due-to`, è un errore
d'uso (2) prima di ogni richiesta di rete. Un id non intero è un errore d'uso (2).

**Nomi.** Con `--names` il task porta i quattro campi dei nomi e la lettura unisce le viste di
utenti e gruppi; senza, quei campi non ci sono e quelle viste non si leggono.

**Uscita a video.** Tabella con una colonna per campo, nell'ordine della tabella sopra, o con
`--output json` un elenco JSON di oggetti con i nomi dei campi. A video si mostrano al più
`max_rows` righe; `--max-rows N` abbassa solo, come in `query`. Se i task sono di più, un avviso
sullo standard error dice quanti se ne mostrano e quanti sono, e suggerisce `--export`; lo standard
output resta un documento JSON valido. Esce con 0, anche con zero task.

**Fuso di visualizzazione.** A video (tabella e JSON) le date sono nel fuso della macchina, in ISO
8601 con l'offset; `--timezone NOME` (nome IANA, per esempio `Europe/Rome` o `UTC`) le mostra in
quel fuso. Un nome sconosciuto è un errore d'uso (2).

**Export.** `--export PATH` e `--export-format`, con le regole di RF-013 e della spec 05: formato
dall'estensione o forzato, file che compare solo a scrittura completata, standard output vuoto e
riepilogo sullo standard error, extra mancante con l'uscita 3 prima della query. L'export scrive
**tutti** i task che corrispondono ai filtri, a pagine, senza `max_rows`; le colonne sono i campi
del task con i loro nomi. Le date nei file sono in UTC con l'offset, salvo `--timezone`, che vale
anche per l'export. Il Parquet ha i tipi dei campi: interi, testo, booleano, istante con fuso, anche
per un elenco vuoto.

### Un task: `pynteracta-dtm tasks get ID`

Legge un solo task per id, con gli stessi campi, lo stesso controllo dello schema, gli stessi
`--names` e `--timezone`. Restituisce il task anche se è cancellato: l'id è esplicito, e `deleted`
lo dice. A video è una tabella chiave/valore, o con `--output json` un solo oggetto JSON. Un id che
non esiste esce con 1 e il messaggio `task ID not found`. Non ha `--export`.

### Campi nascosti

`hidden_columns` del profilo (RNF-008, ADR 0001) vale anche per i task. Un campo è nascosto se
nell'elenco c'è il suo nome o quello della colonna da cui viene (per esempio `assignee_email` o
`EMAIL`), senza distinguere maiuscole e minuscole. Un campo nascosto:

- non si legge: la query non seleziona la sua colonna, e se tutti i campi che vengono da una vista
  sono nascosti quella vista non si unisce;
- non compare a video né nei file esportati, in `list` e in `get`;
- può comunque servire da filtro, perché il valore lo dà chi lancia il comando.

Se tutti i campi sono nascosti il comando esce con 2 senza leggere righe. Un nome dell'elenco che
non corrisponde a nessun campo né colonna si ignora.

### Tetto ai byte

Ogni lettura passa dai passi della spec 05: query costruita dallo strumento, prova a secco che deve
dire `SELECT`, stima confrontata con `max_bytes_billed` (uscita 6 se la supera, senza job), job con
il tetto e senza tabella di destinazione, con il dataset di lettura come predefinito. I valori dei
filtri entrano nella query come parametri, mai come testo nel SQL.

### Viste che cambiano

Prima della prova a secco lo strumento legge dai metadati lo schema delle viste che userà (senza
query e senza costi) e controlla che ognuna abbia le colonne attese con il tipo atteso (`INTEGER`,
`STRING` o `DATETIME`, come nella tabella del task). Se una colonna manca o ha un altro tipo, il
comando esce con 7 senza lanciare job, e il messaggio nomina la vista, la colonna, il tipo atteso e
quello trovato (o "missing"), per tutte le colonne in difetto. Le colonne in più si ignorano. Una
colonna nascosta non si controlla, perché non si legge. Una vista assente o negata esce con 5, come
nel catalogo.

### Codici di uscita

| Codice | Quando |
|---|---|
| 0 | elenco letto (anche vuoto), task letto |
| 1 | `tasks get` di un id che non esiste; file di export non scrivibile |
| 2 | uso sbagliato: filtro, data, fuso o id non validi, tutti i campi nascosti, formato di export sconosciuto |
| 3 | configurazione: `project` o `read_dataset` mancanti, extra dell'export mancante |
| 4 | sessione Google assente, scaduta o revocata |
| 5 | errore di BigQuery o della rete, vista assente o negata |
| 6 | stima o job oltre il tetto ai byte |
| 7 | una vista non ha lo schema atteso, o una riga è senza `task_id` o `post_id` |

### Log

Come nella spec 05: comando, vista, id del job, byte stimati, elaborati e fatturati, numero di
righe, esito, e quali filtri sono stati usati (i nomi, non i valori). Mai il testo SQL, i valori
delle righe o dei filtri, nomi, email, token (RNF-001, RNF-007).

### Dalla libreria

Le stesse letture sono disponibili da Python su un profilo risolto:

- un modello pubblico del task, immutabile e convalidato, con i campi e i tipi della tabella sopra;
  le date sono istanti con il fuso UTC, mai convertite in un altro fuso;
- **elenco** con gli stessi filtri come parametri tipizzati, i nomi su richiesta e un limite
  facoltativo di task: restituisce un risultato tipizzato con i task, il numero totale, se sono
  stati troncati dal limite, i campi nascosti, id del job e byte. Senza limite restituisce tutti i
  task; `max_rows` non si applica, come per la query della spec 05;
- **elenco a pagine** per letture grandi, con le stesse regole dell'iteratore della spec 05;
- **lettura di un task** per id, che solleva un'eccezione del pacchetto se l'id non esiste.

Senza i nomi, o con un campo nascosto, il campo del modello è vuoto e il risultato dice quali
campi mancano per questa ragione. Le funzioni non scrivono sullo standard output e non leggono lo
standard input. Gli errori sono eccezioni del pacchetto derivate dall'eccezione base: quelle della
spec 05 più una per la vista con lo schema inatteso, che elenca vista, colonna, tipo atteso e
trovato, e una per il task non trovato.

Nessun modello di `pynteracta` è riusato (RNF-012): il suo task pubblico rappresenta la risposta
dell'API, con oggetti utente e permessi che il datamart non ha. Gli id coincidono e la
documentazione lo dice, così uno script può leggere il dettaglio di un task con `pynteracta`.

### Guida per l'agente

La guida generica (RF-024) descrive `tasks list` e `tasks get`, i filtri e il fuso, e dice
all'agente di usare `--names` solo se la persona glielo chiede, come le altre regole di
comportamento della guida.

### Documentazione

In inglese, con valori finti e riconoscibili e i nomi reali delle viste (RNF-003, ADR 0002):

- una pagina `docs/tasks.md`: comandi, campi con la colonna d'origine, il significato di
  `due_at`, stato, community vuota, nomi su richiesta, campi nascosti, fuso, filtri, export,
  controllo dello schema e codici di uscita;
- la pagina di riferimento API dei task in `docs/api/`;
- le righe che descrivono la superficie del pacchetto in `README.md` e `docs/index.md`.

## Criteri di accettazione

| Id | Criterio | Requisiti |
|---|---|---|
| 10-C01 | Con BigQuery simulato e viste con lo schema atteso, `tasks list` legge gli schemi, fa la prova a secco, poi esegue un solo job con il tetto `max_bytes_billed`, il dataset di lettura come predefinito e senza tabella di destinazione; con `--output json` lo standard output è un elenco JSON di oggetti con i campi del task (senza quelli dei nomi), ordinati per `task_id`, con `due_at` dalla colonna `DATA_ASSEGNAZIONE`, `state` `done` se `DATA_EVSIONE` c'è e `open` se manca, `deleted` booleano; esce con 0, anche con zero task. | RF-012, RF-013, RNF-004, RNF-006 |
| 10-C02 | Ogni filtro (`--state`, `--community`, `--assignee-user`, `--assignee-group`, `--post`, `--due-from`, `--due-to`, `--modified-since`) compare come condizione nella query, con i valori passati come parametri e non nel testo SQL; i valori ripetuti dello stesso filtro si combinano con "o", filtri diversi con "e"; senza `--include-deleted` la query esclude i task con `CANCELLATO` = 1 e include quelli con 0 o `NULL`, con `--include-deleted` li include tutti. | RF-012 |
| 10-C03 | Le date dei filtri senza fuso valgono nel fuso della macchina o di `--timezone` e diventano istanti UTC nei parametri della query; un giorno in `--due-to` include tutto il giorno; una data non leggibile, `--due-from` dopo `--due-to`, un id non intero o un fuso sconosciuto escono con 2 senza richieste di rete. | RF-012 |
| 10-C04 | Senza `--names` la query non nomina `DIM_UTENTE` né `DIM_GROUP` e l'uscita non ha i campi dei nomi; con `--names` li unisce per id e l'uscita ha `assignee_first_name`, `assignee_last_name`, `assignee_email` e `assignee_group_name`; da Python lo stesso con il parametro dei nomi. | RF-012, RNF-008 |
| 10-C05 | Con `hidden_columns` che contiene il nome di un campo o della sua colonna d'origine, in maiuscole o minuscole, la query non seleziona quella colonna e il campo non compare né a video (tabella e JSON) né nel file esportato, in `list` e in `get`; con nascosti tutti i campi di `DIM_UTENTE` la query non unisce quella vista; un filtro su un campo nascosto si applica comunque; con tutti i campi nascosti esce con 2 senza leggere righe; da Python il campo è vuoto e il risultato lo elenca tra i nascosti. | RF-012, RNF-008 |
| 10-C06 | Quando una vista usata non ha una colonna attesa o la ha con un altro tipo, `tasks list` e `tasks get` escono con 7 senza prova a secco né job, e il messaggio nomina vista, colonna, tipo atteso e trovato per ogni colonna in difetto; una colonna in più non cambia l'esito; una colonna nascosta mancante non è un errore; una vista assente esce con 5; una riga simulata senza `task_id` o `post_id` esce con 7. | RF-012, RF-023d |
| 10-C07 | Con più task di `max_rows`, `tasks list` mostra `max_rows` righe e scrive sullo standard error un avviso con righe mostrate e totali che suggerisce `--export`, mentre lo standard output resta un elenco JSON valido; `--max-rows` minore di `max_rows` mostra quel numero, maggiore mostra `max_rows`. | RF-012, RNF-008 |
| 10-C08 | `tasks list --export` scrive tutti i task che corrispondono ai filtri anche oltre `max_rows`, nel formato dedotto o forzato, con le colonne nominate come i campi del task, lasciando vuoto lo standard output e scrivendo il riepilogo sullo standard error; il Parquet riletto ha interi, testo, booleano e istanti con fuso, anche per un elenco vuoto; senza l'extra del formato esce con 3 prima della query. | RF-012, RF-013 |
| 10-C09 | Le date di un task restituito da Python sono istanti con fuso UTC uguali ai valori della vista; a video (tabella e JSON) sono nel fuso della macchina, o in quello di `--timezone`, in ISO 8601 con l'offset; nei file esportati sono in UTC con l'offset, o nel fuso di `--timezone` se dato. | RF-012, RF-013 |
| 10-C10 | Un task la cui riga ha `NULL` in tutte le colonne facoltative, e il cui post non è nella vista degli stati, è restituito con quei campi vuoti (`null` in JSON, cella vuota in CSV), `state` `open` e community vuota; `--community` non lo restituisce; le unioni non tolgono né duplicano task. | RF-012 |
| 10-C11 | `tasks get ID` restituisce un solo task, anche cancellato, come tabella chiave/valore o oggetto JSON, con `--names` e `--timezone` come `list`; un id che non esiste esce con 1 e il messaggio `task ID not found`; da Python la lettura di un id inesistente solleva l'eccezione del task non trovato. | RF-012, RF-014 |
| 10-C12 | Da Python, modello del task, elenco, elenco a pagine e lettura di un task sono pubblici e documentati nel riferimento API; il modello è immutabile e rifiuta valori del tipo sbagliato; l'elenco restituisce task, totale, troncamento, campi nascosti, id del job e byte, e senza limite tutti i task; nessuna funzione scrive sullo standard output né legge lo standard input; lo schema inatteso e il task non trovato sono eccezioni distinte derivate dall'eccezione base, e la prima riporta vista, colonna e tipi. | RF-014 |
| 10-C13 | Per `tasks list` e `tasks get`: senza `project` o `read_dataset` escono con 3 prima di ogni richiesta di rete; con sessione assente o rifiutata escono con 4; con un errore di rete escono con 5; con la stima oltre il tetto escono con 6 senza job, e così quando BigQuery ferma il job per il tetto. | RF-023, RNF-006 |
| 10-C14 | In una serie di test con valori riconoscibili (titoli, nomi, email, id dei filtri, token), su comandi riusciti e falliti, nessuno di questi valori né il testo SQL compare nei log, che riportano id del job, byte, numero di righe e nomi dei filtri usati. | RNF-001, RNF-007 |
| 10-C15 | I test di questa spec non chiamano BigQuery, Google né Interacta; usano i nomi reali delle viste e delle colonne della piattaforma, con progetti, dataset e valori delle righe finti e riconoscibili. | RNF-009, RNF-003 |
| 10-C16 | `pynteracta-dtm guide` descrive `tasks list` e `tasks get` e la regola di usare `--names` solo su richiesta della persona; `docs/tasks.md` e la pagina API dei task esistono e sono nella navigazione; README e home citano i task; `mkdocs build --strict` riesce. | RF-024, RF-014, RNF-003 |

## Casi limite

- Nessun task corrisponde ai filtri → elenco vuoto, uscita 0, nessun avviso; export con le regole
  dei formati (10-C01, 10-C08).
- Task assegnato a un gruppo, con `--names` → `assignee_group_name` valorizzato, i campi
  dell'utente vuoti (10-C04).
- Utente o gruppo non presenti nelle loro viste → task restituito con i nomi vuoti (10-C10).
- Task senza scadenza con `--due-from` o `--due-to` → non restituito (10-C02).
- Task cancellato con `CANCELLATO` vuoto → considerato non cancellato dal filtro, `deleted` vuoto
  (10-C02, 10-C10).
- `--state done` con `--include-deleted` → anche i cancellati evasi (10-C02).
- `--community` ripetuto con lo stesso id → stesso risultato del valore singolo (10-C02).
- Data di filtro con il fuso (`2030-01-31T08:00+02:00`) → il fuso dato prevale su quello di
  visualizzazione (10-C03).
- Data inesistente in un fuso (ora saltata per l'ora legale) → interpretata come fa Python con
  `fold=0`, senza errore (10-C03).
- `--timezone UTC` → date con offset `+00:00` (10-C09).
- La piattaforma rinomina `DATA_EVSIONE` correggendo il refuso → uscita 7 con il nome mancante, che
  chiede una nuova versione dello strumento (10-C06).
- Una colonna passa da `DATETIME` a `TIMESTAMP` → tipo diverso, uscita 7 (10-C06).
- `hidden_columns` con `NOME_TASK` → `title` nascosto, il resto invariato (10-C05).
- `hidden_columns` con `task_id` → non c'è più l'ordinamento visibile, ma l'elenco resta ordinato;
  il campo non compare (10-C05).
- `tasks get` di un id negativo o zero → letto come gli altri, non trovato, uscita 1 (10-C11).
- `tasks get` con un id non intero → errore d'uso, 2 (10-C03).
- `--export-format` senza `--export` → ignorato, come nella spec 05 (10-C08).
- Sessione scaduta durante il job → 4 (10-C13).

## Dati personali e segreti

La lettura dei task tratta dati personali del datamart (PRD §6): titoli dei task, che possono
contenere nomi, gli id degli assegnatari e, solo su richiesta, nome, cognome ed email di chi ha in
carico il task. Lo strumento li restituisce al chiamante, li stampa o li scrive nel file scelto
dall'operatore; non li conserva e non ha cache.

Minimizzazione: senza `--names` le viste di utenti e gruppi non si leggono nemmeno; i dati
anagrafici uniti sono solo nome, cognome ed email (niente telefoni, email privata, accessi). I campi
in `hidden_columns` non si leggono da BigQuery. Quando lo strumento è usato da un agente, `max_rows`
limita le righe che arrivano al modello e la guida gli dice di chiedere i nomi solo su richiesta
della persona: è una regola di comportamento, non una barriera, come le altre di RNF-008.

Nei log non compaiono testo SQL, valori delle righe, valori dei filtri, nomi, email e token
(RNF-001, RNF-007). I messaggi d'errore dello schema nominano viste e colonne, mai valori.

## Requisiti nuovi

Nessun requisito con un id nuovo. Con il task di chiusura:

- RF-012 si conferma e si precisa con i comandi `tasks list` e `tasks get`, le viste lette, i campi
  del task, i filtri, i nomi su richiesta, il fuso e il controllo dello schema;
- RF-023d: il 7 vale anche per `tasks list` e `tasks get` quando una vista non ha lo schema atteso;
- RNF-008: `hidden_columns` vale anche per le letture tipizzate, sui nomi dei campi e delle colonne
  d'origine, a video e nell'export; `max_rows` per le loro righe a video;
- RF-024: la guida descrive i task e la regola su `--names`;
- §6: nomi ed email degli assegnatari solo su richiesta;
- questioni aperte: il fuso delle colonne di data è chiuso per le viste dei task (UTC, verificato
  con l'API); la stabilità dei nomi delle colonne si precisa con il controllo dello schema delle
  viste globali, che rende un cambiamento visibile come uscita 7.

## Fuori ambito

- Le altre viste globali (post, storico degli stati di workflow, utenti, gruppi…): spec successive
  di RF-012.
- Riuso o conversione verso i modelli di `pynteracta` (RNF-012).
- `--export` su `tasks get`.
- Altri dati anagrafici oltre a nome, cognome ed email; titolo e altri dati del post.
- Community ricavata dalle viste per community, per i task il cui post non è nella vista degli
  stati.
- Nomi di viste o colonne configurabili nel profilo; un campo del profilo per il fuso.
- Interpretazione di `TYPE_ID`, che oggi ha un solo valore osservato.
- Ordinamenti diversi da `task_id`.

## Decisioni

| Decisione | Alternative scartate | Motivo |
|---|---|---|
| Nomi reali di viste e colonne della piattaforma in codice, test e documenti (ADR 0002) | Nomi finti in test e documenti; mappatura nel repository dei contenuti | Le viste sono uguali per ogni cliente; i test devono provare proprio la corrispondenza con la vista reale |
| Campi inglesi per significato, con `due_at` per `DATA_ASSEGNAZIONE` | Nomi uguali alle colonne; traduzione letterale | La colonna contiene la scadenza (verificato con l'API): il nome letterale ripeterebbe l'equivoco |
| Date istanti UTC in libreria; a video nel fuso della macchina o di `--timezone`; nei file UTC salvo `--timezone` | Date senza fuso come BigQuery; ora locale ovunque; solo UTC | La vista è in UTC senza dirlo; la libreria non deve indovinare; a video serve l'ora locale; i file dei timer restano stabili |
| Stato `open`/`done` dall'evasione; `deleted` booleano | Nessun derivato | Valori immediati senza join; lo stato dell'API coincide con l'evasione nei casi verificati |
| Community sempre, dalla vista degli stati attuali dei post, vuota se manca | Nessuna community; unione delle viste per community | La vista generale dei post non ha l'id per unirla; copre quasi tutti i task, costa poco e serve anche come filtro |
| Nome, cognome ed email dell'assegnatario e nome del gruppo, solo con `--names` | Solo nomi senza email; nomi sempre; nessun nome | Scelta del maintainer: utili agli script e a video, ma dati personali che arrivano al modello solo su richiesta |
| `hidden_columns` sui nomi dei campi e delle colonne d'origine, campo non letto, anche nell'export | Solo campi; solo colonne | Chi ha già nascosto una colonna delle viste la ritrova nascosta; come `preview`, il campo nascosto non si legge |
| Cancellati esclusi di norma, `--include-deleted`; `get` li restituisce | Sempre tutti; filtro a tre valori | L'uso comune guarda i task vivi; con un id esplicito non serve nasconderli |
| Gruppo `tasks` con `list` e `get` | Comando unico `tasks`; gruppo `read` | Lascia posto alle altre viste globali con lo stesso schema di comandi; `get` per il singolo task |
| Filtri per stato, community, assegnatario, post, scadenza e modifica, come parametri della query | Filtri dopo la lettura; SQL composto con i valori | Si leggono solo i task che servono, con meno byte; i parametri evitano iniezioni e tengono i valori fuori dal SQL |
| Controllo degli schemi dai metadati prima della query, uscita 7 | Lasciare fallire la query (5); modello tollerante con campi vuoti | Un cambiamento della piattaforma si vede subito e con un codice che il timer distingue; un modello tollerante darebbe dati incompleti in silenzio |
| Righe a video come `query` (`max_rows`), export di tutte le righe | Come `preview`, poche righe | L'elenco serve anche ai timer; il file non passa dal modello |
| Modello pydantic v2 immutabile e risultato tipizzato con totale, troncamento, job e byte, più l'elenco a pagine | Dataclass come la spec 05; solo un elenco di task | Convalida dei tipi dalla vista e stesso risultato informativo della lettura generica |
| Nessun riuso dei modelli di `pynteracta` | Conversione verso il suo DTO; spec in `pynteracta` | Il suo task è la risposta dell'API, con dati che il datamart non ha; i suoi modelli generati non sono interfaccia stabile |
| `tasks get` di un id inesistente → 1 | 5, come un oggetto non trovato; 0 senza righe | Non è un errore di BigQuery; uno script deve accorgersene |
| `tasks get` senza `--export` | Export anche del singolo task | Un task solo si legge a video o in JSON; l'export è per gli elenchi |

## Verifica manuale

Nessuna obbligatoria: tutti i criteri si dimostrano con BigQuery simulato. Un test di integrazione
facoltativo, fuori dal giro normale e di sola lettura (RNF-009), lancia `tasks list` con un filtro
stretto e `tasks get` su un progetto reale indicato da variabili d'ambiente: prova che gli schemi
reali corrispondono a quelli attesi e che la query passa la prova a secco.

## Domande aperte

Nessuna.
