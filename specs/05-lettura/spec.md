# 05 – Lettura del datamart

Stato: approvata
Branch: `spec_05_lettura`
Requisiti del PRD: RF-010, RF-011, RF-013, RF-014; toccati RF-001 (campi nuovi del profilo),
RF-023 (codice di uscita 6), RNF-001, RNF-003, RNF-004, RNF-005, RNF-006, RNF-007, RNF-008,
RNF-009, RNF-012; ADR 0001 (limiti del profilo che variabile e opzione possono solo stringere)
Dipende da: spec 02 (chiusa): profilo con `project`, `read_dataset`, `max_bytes_billed`, opzione
globale `--output`, `config set`; spec 03 (chiusa): credenziali e client BigQuery del profilo,
eccezioni di sessione e di BigQuery, codici di uscita 4 e 5; spec 04 (chiusa): metadati e schema
degli oggetti, usati dall'anteprima. Lascia pronto per le letture tipizzate (RF-012), che useranno
la query e il suo risultato, e per le viste come file (RF-015…RF-020), che useranno la prova a
secco e il tetto ai byte

## Scopo

Chi usa `pynteracta-dtm`, persona o agente, legge i dati del datamart senza aprire la console di
Google: lancia query SQL di sola lettura con una stima del costo prima di eseguirle e un tetto ai
byte sempre attivo, guarda poche righe di una tabella o vista senza vedere le colonne che l'ente
ha deciso di nascondere, e salva i risultati su file in csv, json, yaml o parquet. Le stesse
funzioni sono disponibili da Python, con risultati tipizzati.

## Comportamento attuale

Nessuno: funzione nuova. Nessun comando legge righe o lancia job BigQuery; il catalogo (spec 04)
legge solo metadati. Il profilo ha già `max_bytes_billed` (predefinito 1 GiB), che nessun comando
usa ancora. A video i comandi che stampano dati hanno `--output table|json`; nessun comando
esporta su file.

## Comportamento

### Chi la usa

- **Operatore**: interroga il datamart dalla propria postazione e salva i risultati su file.
- **Agente di programmazione assistita**: esplora i dati con `preview` e `query`, di norma con
  `--output json`; le righe che vede entrano nella conversazione con il modello, per questo hanno
  un tetto e le colonne nascoste non arrivano.
- **Timer del server**: lancia `query` con `--export` per produrre file a intervalli regolari.
- **Sviluppatore di automazioni**: chiama le stesse funzioni da Python.

Tutti usano la sessione Google del profilo (spec 03); nessun comando della lettura fa il login.

### Configurazione nuova del profilo

Due campi nuovi, con le stesse regole degli altri (file, variabile `PYNTERACTA_DTM_<CAMPO>`,
opzione globale, `config set`, `config show` con la provenienza):

| Campo | Significato | Predefinito | Regole |
|---|---|---|---|
| `max_rows` | tetto alle righe mostrate a video da `query` e `preview` (RNF-008) | 100 | intero maggiore di zero |
| `hidden_columns` | colonne che `preview` non legge e non mostra (RNF-008) | elenco vuoto | elenco di nomi di colonna; con `config set`, variabile e opzione si scrive come nomi separati da virgola |

Per questi due campi la precedenza di RF-001 ha un'eccezione (ADR 0001): variabile e opzione
globale (o l'override passato da Python) possono solo stringere il limite, mai allargarlo.

- `hidden_columns` effettivo è l'**unione** degli elenchi di file, variabile e opzione, senza
  doppioni e senza distinguere maiuscole e minuscole. Variabile e opzione aggiungono colonne; un
  elenco vuoto non toglie nulla.
- `max_rows` effettivo è il **minimo** tra il valore del file (o 100, se il file non lo imposta)
  e quelli di variabile e opzione. Per alzarlo oltre 100 serve il file (`config set max_rows`).

In `config show` la provenienza è la sorgente che determina il valore effettivo: per `max_rows`
quella con il valore più basso (a parità, la più debole, che le altre non hanno cambiato); per
`hidden_columns` la più forte che ha aggiunto almeno un nome nuovo, altrimenti quella sotto (file
o predefinito). La forma dell'uscita non cambia.

Il tetto ai byte resta `max_bytes_billed` (spec 02), e vale per ogni query lanciata da questa
spec, compresa l'anteprima delle viste e la prova a secco nel suo confronto.

### Query: `pynteracta-dtm query`

Il SQL arriva in uno solo di due modi: come argomento (`query "SELECT …"`) o da file
(`query --file q.sql`; `--file -` legge lo standard input). Tutti e due insieme, o nessuno dei
due, è un errore d'uso (2).

**Solo letture.** Una query si esegue solo se supera due controlli, in quest'ordine:

1. **Controllo locale**, senza rete: il testo, analizzato con il dialetto di BigQuery, deve essere
   una sola istruzione di lettura (`SELECT`, anche con `WITH` e operazioni di insieme). Più
   istruzioni, qualunque istruzione che non sia una lettura (inserimento, modifica, cancellazione,
   `MERGE`, creazione o eliminazione di oggetti, `CALL`, istruzioni di script, permessi…) e un
   testo che l'analisi non riesce a leggere sono rifiutati.
2. **Prova a secco** di BigQuery: la query deve risultare di tipo `SELECT`. Se BigQuery la
   classifica in un altro modo, è rifiutata anche se il controllo locale l'aveva accettata.

Un rifiuto esce con 2 e un messaggio che dice perché (più istruzioni, istruzione non di lettura,
testo non analizzabile), senza eseguire job. La prova a secco non legge dati e non ha costi.

**Tetto ai byte.** La prova a secco dà i byte stimati. Se superano `max_bytes_billed` il comando
esce con il nuovo codice 6 («rifiutata per costo»), con un messaggio che riporta stima e tetto e
ricorda che il tetto si cambia nel profilo o con `--max-bytes-billed`; nessun job viene eseguito.
La query poi parte comunque con il tetto impostato sul job: se BigQuery la ferma per il tetto
(stima sbagliata), l'uscita è ancora 6.

**Dataset predefinito.** La query gira nel progetto `project` con `read_dataset` come dataset
predefinito: i nomi non qualificati sono oggetti del dataset di lettura. Per il dataset
personalizzato, o un altro, si qualifica il nome. La query non ha mai una tabella di destinazione
e non scrive nulla (RNF-004).

**`--dry-run`.** Esegue i due controlli e la prova a secco, poi si ferma: riporta il tipo di
istruzione, i byte stimati, il tetto e se la stima lo supera; in JSON gli stessi dati come campi di
un documento. Esce con 0 anche quando la stima supera il tetto, perché serve a misurarla; esce con
2 se la query non è una lettura. Non si combina con `--export`: insieme sono un errore d'uso (2),
senza richieste di rete.

**Uscita.** Le righe del risultato, in tabella o, con `--output json`, come elenco JSON di oggetti
con le colonne del risultato. A video si mostrano al massimo `max_rows` righe; `--max-rows N`
abbassa il tetto per quel comando, ma non può superare `max_rows` del profilo (un valore più alto
vale come `max_rows`). Se il risultato ha più righe di quante se ne mostrano, sullo standard error
va un avviso con le righe mostrate e quelle totali e il suggerimento di `--export`; lo standard
output contiene solo le righe e resta un documento JSON valido. L'uscita è 0.

### Anteprima: `pynteracta-dtm preview <nome>`

Mostra poche righe di una tabella o vista. Il nome si cerca nel dataset di lettura; con
`--dataset custom` nel personalizzato (come in `catalog schema`; senza `custom_dataset` nel
profilo esce con 3). Se l'oggetto non esiste o i metadati sono negati, esce con 5 e un messaggio
che nomina dataset e oggetto.

**Quante righe.** 10, o `max_rows` se è più basso. `--max-rows N` cambia il numero, ma non oltre
`max_rows` del profilo.

**Colonne nascoste.** Le colonne di primo livello il cui nome è in `hidden_columns` (confronto
senza distinguere maiuscole e minuscole, come BigQuery) non si leggono né si mostrano, a video e
su file. Un nome dell'elenco che l'oggetto non ha si ignora. Se tutte le colonne dell'oggetto sono
nascoste, il comando esce con 2 e lo dice, senza leggere righe. Nessuna opzione le rende visibili.

**Come si leggono le righe.**

- **Tabelle**: con la lettura diretta delle righe di BigQuery, limitata alle colonne non nascoste
  e al numero di righe: nessuna query, nessun job, nessun costo.
- **Viste** (e ogni altro oggetto che non si legge direttamente): con una query che seleziona tutte
  le colonne tranne le nascoste, con il limite di righe, costruita dallo strumento. Passa per la
  prova a secco e il tetto ai byte come le query dell'utente, con l'uscita 6 se la stima supera il
  tetto: il limite di righe non riduce i byte letti da una vista.

**Uscita.** Come `query`: tabella o elenco JSON, con l'avviso su stderr se l'oggetto ha più righe
di quelle mostrate, quando il numero è noto. L'avviso suggerisce `query --export`, perché
`preview --export` scrive solo le righe dell'anteprima.

### Esportazione su file: `--export` e `--export-format`

Opzioni di `query` e `preview`, con le convenzioni di `pynteracta`, riscritte qui perché lì
stanno fuori dall'interfaccia pubblica (RNF-012):

- `--export PATH` scrive il risultato su file invece che a video. Il formato si ricava
  dall'estensione: `.csv`, `.json`, `.yaml` o `.yml`, `.parquet`.
- `--export-format csv|json|yaml|parquet` forza il formato, qualunque sia l'estensione; senza
  `--export` è ignorato.
- Estensione non riconosciuta senza `--export-format`, o `--export-format` con un valore
  sconosciuto: errore d'uso (2), prima di qualunque richiesta di rete.
- Con `--export` lo standard output resta vuoto; sullo standard error va il riepilogo
  `Wrote N rows to PATH (fmt)`.
- `query --export` scrive **tutte** le righe del risultato, senza il tetto `max_rows`; il tetto ai
  byte resta. `preview --export` scrive le stesse righe dell'anteprima, senza le colonne nascoste.
- Le cartelle mancanti e il file temporaneo accanto alla destinazione si creano prima della
  query: un percorso non scrivibile esce con 1 senza avviare job. Un file esistente si
  sostituisce solo a scrittura completata, così un errore a metà lascia il file precedente
  com'era; il file sostituito mantiene i suoi permessi, uno nuovo prende quelli della umask.
- Un valore che il Parquet non può rappresentare nel tipo della sua colonna (per esempio un
  `BIGNUMERIC` oltre le 38 cifre intere) ferma l'export con 2, un messaggio che non riporta il
  valore e il file precedente intatto.
- YAML e Parquet richiedono librerie facoltative, negli extra `yaml`, `parquet` ed `export` (tutte
  e due). Se manca quella del formato chiesto, il comando esce con 3 e un messaggio con il comando
  per installarla, prima di lanciare la query.

**Valori nei formati.**

| Valore BigQuery | CSV | JSON e YAML | Parquet |
|---|---|---|---|
| `STRUCT`, `ARRAY` | stringa JSON compatta | struttura annidata | tipo annidato dallo schema |
| `NULL` | cella vuota | `null` | valore nullo |
| `TIMESTAMP`, `DATETIME`, `DATE`, `TIME` | ISO 8601 (`TIMESTAMP` con fuso) | ISO 8601 come testo | tipo temporale corrispondente |
| `NUMERIC`, `BIGNUMERIC` | testo del numero | stringa, per non perdere precisione | decimale |
| `BYTES` | base64 | base64 | binario |
| `FLOAT64` NaN e infiniti | `NaN`, `Infinity`, `-Infinity` | gli stessi come testo, perché JSON non li ammette come numeri | `double` |
| altri scalari | come testo | numero, booleano o testo | tipo corrispondente |

Il Parquet prende i tipi dallo schema del risultato dato da BigQuery, quindi ha le colonne giuste
anche per un risultato vuoto. CSV, JSON e YAML di un risultato vuoto hanno, rispettivamente, la
sola riga d'intestazione, un elenco vuoto, un elenco vuoto. JSON e YAML sono sempre un elenco di
oggetti, uno per riga. Le stesse regole valgono per `--output json` a video.

### Errori comuni

Tutti i comandi della lettura:

- risolvono il profilo come gli altri comandi; senza `project` o `read_dataset` escono con 3 e un
  messaggio che nomina il campo, prima di qualunque richiesta di rete;
- con sessione Google assente, scaduta o revocata escono con 4 e invitano a
  `pynteracta-dtm auth login`, con le regole della spec 03;
- con un errore di BigQuery o di rete escono con 5; il messaggio di un errore di sintassi o di
  riferimento nella query riporta il motivo dato da BigQuery, che non contiene righe;
- con la stima o il job oltre il tetto ai byte escono con 6.

Le query sono letture: le chiamate a BigQuery si possono ritentare (RNF-005).

### Log

Come nelle spec 03 e 04: sullo standard error, al livello scelto. Riportano comando, progetto,
dataset, nome dell'oggetto dell'anteprima, id del job, byte stimati, elaborati e fatturati,
numero di righe ed esito. Mai il testo SQL, che può contenere dati personali nei letterali, mai i
valori delle righe, mai token ed email (RNF-001, RNF-007).

### Dalla libreria

Le stesse operazioni sono disponibili da Python su un profilo risolto:

- **prova a secco** di un SQL: restituisce un risultato tipizzato con tipo di istruzione, byte
  stimati, tetto e superamento; un SQL che non è una lettura solleva un'eccezione di rifiuto;
- **query**: esegue i controlli e la query e restituisce un risultato tipizzato con lo schema
  (colonne con sottocampi, come nel catalogo), le righe come mappe da nome di colonna a valore
  Python, il numero totale di righe, se le righe restituite sono meno del totale, id del job e
  byte elaborati e fatturati. Restituisce tutte le righe, salvo un limite dato da chi la chiama;
- **anteprima** di un oggetto: stesso risultato, sempre con il limite di righe e senza le colonne
  nascoste, con le regole della CLI;
- **esportazione** di un risultato su file in un formato, con le regole dei formati sopra.

Non scrivono sullo standard output e non leggono lo standard input. Gli errori sono eccezioni del
pacchetto, tutte derivate dall'eccezione base: configurazione, sessione, BigQuery, più due nuove,
query rifiutata perché non è una lettura e query rifiutata per costo, che riporta stima e tetto.
La libreria facoltativa mancante per un formato è un errore di configurazione.

### Documentazione

In inglese, con valori finti e riconoscibili (RNF-003):

- una pagina `docs/reading.md`: `query` (controlli di sola lettura, prova a secco, tetto ai byte,
  dataset predefinito, `--file`), `preview` (righe, colonne nascoste, tabelle e viste), export e
  formati con la tabella dei valori, extra da installare, codici di uscita;
- `docs/configuration.md` con `max_rows` e `hidden_columns`;
- la pagina di riferimento API della lettura in `docs/api/`;
- le righe che descrivono la superficie del pacchetto in `README.md` e `docs/index.md`, e
  l'installazione degli extra in `docs/installation.md`.

## Criteri di accettazione

| Id | Criterio | Requisiti |
|---|---|---|
| 05-C01 | Con BigQuery simulato, `query` con una `SELECT` o una `WITH … SELECT` fa prima la prova a secco, poi esegue il job con il tetto `max_bytes_billed`, progetto `project` e dataset predefinito `read_dataset`, senza tabella di destinazione; stampa le righe in tabella, e con `--output json` lo standard output è solo un elenco JSON di oggetti con le colonne del risultato; esce con 0. | RF-010, RF-013, RNF-004, RNF-006 |
| 05-C02 | `query` con più istruzioni, con un'istruzione che non è una lettura (almeno `INSERT`, `UPDATE`, `DELETE`, `MERGE`, `CREATE`, `DROP`, `CALL`, uno script con `DECLARE`) o con un testo che il controllo locale non sa analizzare esce con 2 e un messaggio che dice il motivo, senza alcuna chiamata a BigQuery; con un testo che il controllo locale accetta ma che la prova a secco simulata classifica diversamente da `SELECT`, esce con 2 senza eseguire il job. | RF-010, RNF-004 |
| 05-C03 | Quando la prova a secco stima più byte di `max_bytes_billed`, `query` esce con 6 e un messaggio con stima e tetto, senza eseguire il job; quando BigQuery simulato ferma il job per il superamento del tetto, l'uscita è ancora 6; `--max-bytes-billed` cambia il tetto usato in tutti e due i casi. | RF-010, RNF-006, RF-023c |
| 05-C04 | `query --dry-run` riporta tipo di istruzione, byte stimati, tetto e superamento, in tabella e come documento JSON con `--output json`, esce con 0 anche con la stima oltre il tetto ed esegue solo la prova a secco; con una query che non è una lettura esce con 2; con `--export` esce con 2 senza richieste di rete. | RF-010 |
| 05-C05 | `query --file q.sql` e `query --file -` con il SQL sullo standard input si comportano come il SQL dato come argomento; argomento e `--file` insieme, o nessuno dei due, escono con 2 senza richieste di rete; un file che non si legge esce con 2 e lo nomina. | RF-010 |
| 05-C06 | Con un risultato di più righe di `max_rows`, `query` mostra `max_rows` righe e scrive sullo standard error un avviso con righe mostrate e totali; con `--output json` lo standard output è un elenco JSON valido di `max_rows` elementi; `--max-rows` minore di `max_rows` mostra quel numero, maggiore mostra `max_rows`. | RF-010, RNF-008 |
| 05-C07 | `preview` di una tabella simulata legge le righe senza creare job, chiedendo solo le colonne non nascoste e 10 righe (o `max_rows` se minore, o `--max-rows` entro `max_rows`); le colonne in `hidden_columns`, confrontate senza distinguere maiuscole e minuscole, non compaiono né a video né in JSON; un nome di `hidden_columns` assente dall'oggetto è ignorato; con `--dataset custom` cerca nel personalizzato; l'avviso di troncamento suggerisce `query --export`. | RF-011, RNF-008 |
| 05-C08 | `preview` di una vista simulata esegue una query che esclude le colonne nascoste presenti e ha il limite di righe, dopo una prova a secco, con il tetto ai byte; se lo schema salvato della vista non è aggiornato e la query restituisce comunque una colonna nascosta, questa non compare né a video né in JSON né nell'export; con la stima oltre il tetto esce con 6 senza eseguire il job; se tutte le colonne sono nascoste esce con 2 senza leggere righe; un oggetto inesistente esce con 5 e il messaggio nomina dataset e oggetto. | RF-011, RNF-006, RNF-008 |
| 05-C09 | Con `--export`, `query` e `preview` scrivono il file nel formato dedotto dall'estensione (`.csv`, `.json`, `.yaml`, `.yml`, `.parquet`) o forzato da `--export-format`, lasciano vuoto lo standard output e scrivono sullo standard error `Wrote N rows to PATH (fmt)`; un'estensione non riconosciuta senza `--export-format`, o un `--export-format` sconosciuto, esce con 2 senza richieste di rete; `query --export` scrive tutte le righe anche oltre `max_rows`, `preview --export` le righe dell'anteprima senza colonne nascoste. | RF-013, RNF-008 |
| 05-C10 | Dato un risultato simulato con `STRUCT`, `ARRAY`, `NULL`, `TIMESTAMP`, `DATE`, `NUMERIC` e `BYTES`, il CSV ha gli annidati come JSON compatto, `NULL` come cella vuota, `NUMERIC` come testo e `BYTES` in base64; JSON (anche `--output json` a video) e YAML hanno gli annidati strutturati, le date in ISO 8601 (`TIMESTAMP` con fuso), `NUMERIC` come stringa e `BYTES` in base64; un `FLOAT64` NaN o infinito è `NaN`, `Infinity` o `-Infinity` in CSV e lo stesso testo in JSON e YAML, e il JSON resta valido; un risultato vuoto dà un CSV con la sola intestazione e un elenco vuoto in JSON e YAML. | RF-013 |
| 05-C11 | Il Parquet esportato dallo stesso risultato, riletto, ha le colonne annidate come tipi annidati (non stringhe), le date come tipi temporali e `NUMERIC` come decimale; un risultato vuoto dà un Parquet con le colonne e i tipi dello schema e zero righe; un valore che non entra nel tipo della colonna esce con 2, senza il valore nel messaggio e con il file preesistente intatto. | RF-013 |
| 05-C12 | Senza la libreria facoltativa del formato chiesto (YAML o Parquet), `query --export` e `preview --export` escono con 3 e un messaggio con il comando per installare l'extra, senza richieste a BigQuery. | RF-013 |
| 05-C13 | L'export crea le cartelle mancanti e sostituisce un file esistente; se la scrittura fallisce a metà, il file preesistente resta identico byte per byte e non resta un file temporaneo nella cartella; se la query è respinta o fallisce non restano le cartelle create per l'export; una cartella non scrivibile esce con 1 senza avviare job, e il client BigQuery si chiude anche se la scrittura fallisce prima della prima pagina; il file sostituito mantiene i suoi permessi e uno nuovo segue la umask. | RF-013 |
| 05-C14 | `max_rows` e `hidden_columns` si leggono da file, variabile `PYNTERACTA_DTM_<CAMPO>` e opzione globale con la precedenza di RF-001, salvo l'eccezione di 05-C20, e compaiono in `config show` con la provenienza; senza configurazione valgono 100 e l'elenco vuoto; `config set max_rows` con un valore non intero o ≤ 0 esce con 3 e lascia il file identico; `config set hidden_columns "a, b"` scrive l'elenco `["a", "b"]`. | RF-001, RNF-008 |
| 05-C15 | Da Python, prova a secco, query, anteprima ed esportazione sono funzioni pubbliche documentate nel riferimento API che restituiscono oggetti tipizzati (schema con sottocampi, righe, totale, troncamento, id del job, byte); nessuna scrive sullo standard output né legge lo standard input; il rifiuto di una non-lettura e quello per costo sono eccezioni distinte derivate dall'eccezione base del pacchetto, e quella per costo riporta stima e tetto; la query senza limite restituisce tutte le righe. | RF-014 |
| 05-C16 | In una serie di test con valori riconoscibili (testo SQL con un letterale, valori delle righe, token, email dell'account), su comandi riusciti, rifiutati e falliti, nessuno di questi valori compare nei log, che riportano id del job, byte e numero di righe. | RNF-001, RNF-007 |
| 05-C17 | Per `query` e `preview`: senza `project` o `read_dataset` nel profilo escono con 3 prima di qualunque richiesta di rete; con sessione Google assente o rifiutata (`invalid_grant`) escono con 4 e invitano a `pynteracta-dtm auth login`; con un errore di rete o di sintassi da BigQuery escono con 5. | RF-023, RF-005 |
| 05-C18 | I test di questa spec non chiamano BigQuery, Google né Interacta: il client BigQuery è simulato, un test fallisce se durante il giro normale parte una connessione di rete, e progetti, dataset, oggetti, colonne e valori delle righe nei test e nella documentazione sono finti e riconoscibili. | RNF-009, RNF-003 |
| 05-C19 | `docs/reading.md` e la pagina di riferimento API della lettura esistono e sono nella navigazione; `docs/configuration.md` descrive `max_rows` e `hidden_columns`; README, home e installazione citano lettura ed extra; `mkdocs build --strict` riesce. | RF-014, RNF-003 |
| 05-C20 | Con `hidden_columns = ["a"]` nel file, `--hidden-columns b` o `PYNTERACTA_DTM_HIDDEN_COLUMNS=B` danno l'unione (`a` e `b`, ognuna una volta), mentre `--hidden-columns ""` o la variabile `,` lasciano `a` e `preview` continua a nasconderla; con `max_rows = 50` nel file, l'opzione globale o la variabile a `500` lasciano 50 e a `20` danno 20; senza `max_rows` nel file, `500` lascia 100; `config show` riporta come provenienza la sorgente che determina il valore effettivo; lo stesso vale per gli override passati da Python. | RF-001, RNF-008 |

## Casi limite

- SQL con commenti e punto e virgola finale dopo una sola `SELECT` → accettato come una sola
  istruzione (05-C01).
- `SELECT` seguita da un'altra istruzione dopo il punto e virgola → rifiutata, 2 (05-C02).
- `SELECT` con una funzione temporanea (`CREATE TEMP FUNCTION …; SELECT …`) → più istruzioni,
  rifiutata, 2 (05-C02).
- Query che riferisce un oggetto inesistente o con un errore di sintassi che solo BigQuery vede →
  la prova a secco fallisce, 5 con il motivo di BigQuery (05-C17).
- Stima pari al tetto → ammessa; oltre di un byte → 6 (05-C03).
- Risultato vuoto → a video tabella vuota o `[]`, uscita 0, nessun avviso; export con le regole
  dei formati (05-C10, 05-C11).
- Risultato con esattamente `max_rows` righe → nessun avviso (05-C06).
- `--max-rows 0` o negativo → errore d'uso, 2 (05-C06).
- Colonne del risultato con lo stesso nome (es. due `id` da una join senza alias) → BigQuery le
  rinomina nel risultato; lo strumento usa i nomi dello schema del risultato (05-C01).
- `hidden_columns` con una colonna annidata scritta col percorso (`a.b`) → non corrisponde a
  nessuna colonna di primo livello, ignorata (05-C07).
- `preview` di un oggetto con nome di dataset o progetto davanti → cercato come nome, non trovato,
  5 (05-C08).
- `preview` di una tabella vuota → elenco vuoto, uscita 0 (05-C07).
- `--export-format` senza `--export` → ignorato, uscita a video (05-C09).
- `query --dry-run --export PATH` → errore d'uso, 2, nessun file (05-C04).
- `--hidden-columns ""` con colonne nascoste nel file → nessun effetto, restano nascoste (05-C20).
- `--max-rows 500` globale con `max_rows = 100` nel file → 100 (05-C20).
- `--export` in una cartella non scrivibile → 1 con un messaggio che nomina il percorso, file
  preesistente intatto (05-C13).
- `--file` vuoto o di soli commenti → testo che non contiene una lettura, 2 (05-C05).
- Sessione valida ma scaduta durante il job → 4 (05-C17).

## Dati personali e segreti

La lettura tratta i dati personali del datamart (PRD §6): anagrafiche, contenuti, assegnatari,
attività. Lo strumento li restituisce al chiamante, li stampa a video o li scrive nel file scelto
dall'operatore; non li conserva altrove e non ha cache. Il file esportato è responsabilità di chi
lo chiede, ed è sostituito, non accodato.

Quando lo strumento è usato da un agente, le righe arrivano al modello: il tetto `max_rows` vale
per `query` e `preview` a video, e `hidden_columns` toglie dall'anteprima le colonne che l'ente
sceglie (RNF-008); le colonne nascoste non si leggono nemmeno da BigQuery. Le query libere non
applicano `hidden_columns`, perché con gli alias il nome di una colonna non dice da dove viene:
l'ente lo sa e la documentazione lo dice.

Nei log non compaiono il testo SQL, i valori delle righe, token ed email; compaiono id dei job,
byte, conteggi ed esiti (RNF-001, RNF-007). I messaggi di errore di BigQuery riportati
all'utente non contengono righe.

## Requisiti nuovi

- **RF-023c** (provvisorio): codice di uscita 6, query rifiutata per costo: la stima della prova a
  secco supera il tetto ai byte, o BigQuery ferma il job per il tetto.

Con il task di chiusura, inoltre:

- RF-001 si precisa con i campi `max_rows` (predefinito 100) e `hidden_columns` (elenco vuoto);
- RF-010, RF-011, RF-013 e RNF-008 si confermano con le precisazioni di questa spec (doppio
  controllo di sola lettura, dataset predefinito, `--dry-run`, anteprima di tabelle senza query e
  di viste con query, tetto alle righe anche su `query` a video, formati e valori dell'export);
- RNF-006 si conferma;
- lo Stack del `CLAUDE.md` aggiunge `sqlglot` e gli extra `yaml` (`ruamel.yaml`) e `parquet`
  (`pyarrow`).

## Fuori ambito

- Letture tipizzate sulle viste globali (RF-012): spec successiva.
- `--export` sui comandi `catalog` e `config`.
- `yaml` come formato a video.
- Parametri delle query, timeout dei job configurabile, stima dei costi in valuta.
- `hidden_columns` applicato alle query libere.
- Opzioni per mostrare le colonne nascoste o superare `max_rows` a video.
- Scritture su BigQuery (viste da file, tabelle dichiarate): spec successive (RF-015…RF-023).
- Export in Excel (PRD §7).

## Decisioni

| Decisione | Alternative scartate | Motivo |
|---|---|---|
| Comandi di primo livello `query` e `preview` | Gruppo `read` (`read query`, `read preview`); `catalog preview` | Brevi e facili da trovare per l'agente; `catalog` resta per i metadati |
| Sola lettura verificata due volte: controllo locale con il dialetto BigQuery e prova a secco che deve dire `SELECT` | Solo prova a secco; solo controllo locale | Scelta del maintainer: due controlli indipendenti sulla regola più delicata (RNF-004) |
| Testo che il controllo locale non sa analizzare → rifiutato | Lasciare decidere la prova a secco | Più sicuro: si esegue solo ciò che si è capito; qualche query valida ma esotica può non passare |
| Anteprima delle tabelle con la lettura diretta delle righe, delle viste con una query con prova a secco e tetto | Sempre una query; solo tabelle | Le tabelle costano zero; le viste, che sono la maggior parte del datamart, non si leggono direttamente |
| Tetto alle righe a video su `query` e `preview`; `hidden_columns` solo su `preview` | Tutto anche sulle query; tutto solo sull'anteprima | PRD §6: anche le righe delle query arrivano al modello; sulle query il nome della colonna, con gli alias, non garantisce nulla |
| `max_rows` (100) e `hidden_columns` nel profilo; `--max-rows` del comando può solo abbassare; variabile e opzione globale possono solo stringere (unione per `hidden_columns`, minimo per `max_rows`), mai allargare (ADR 0001); nessuna opzione per mostrare le colonne nascoste | Opzione libera e `--show-hidden`; solo opzioni del comando; precedenza piena di RF-001; solo il file | Il limite lo decide chi configura il profilo, l'agente non lo scavalca; variabile e opzione restano utili per stringere, anche sul server |
| In `config show`, provenienza = la sorgente che determina il valore effettivo | Elenco di tutte le sorgenti; nuova provenienza `combined` | La forma dell'uscita di RF-001a non cambia e dice comunque da dove viene il limite |
| `--dry-run` con `--export` → 2; NaN e infiniti come testo; valore che il Parquet non sa rappresentare → 2; file esportato con i permessi del file sostituito o della umask | Ignorare `--export`; `NaN` nudo o `null`; traceback; permessi `0600` | Correzioni della revisione del codice: nessuna opzione ignorata in silenzio, JSON sempre valido, come l'export di BigQuery, errori leggibili, file condivisibili come prima |
| `preview` mostra 10 righe, entro `max_rows` | `preview` fino a `max_rows` | Un'anteprima resta piccola |
| Non-lettura → 2; costo oltre il tetto → nuovo codice 6, anche quando è BigQuery a fermare il job | 2 e 5; nuovi 6 e 7 | Il costo si distingue da un guasto: uno script o un agente può alzare il tetto consapevolmente; il rifiuto di una non-lettura è un errore d'uso |
| `--dry-run` esce con 0 anche con la stima oltre il tetto | Uscita 6 | Serve proprio a misurare la stima prima di cambiare il tetto |
| Dataset predefinito della query = `read_dataset` | Nessun dataset predefinito; opzione `--dataset` | Le query brevi funzionano come nella console; il personalizzato si qualifica |
| Avviso di troncamento su stderr, stdout solo righe | Documento JSON con righe e metadati | Coerente con gli altri comandi e con l'export; il JSON resta un elenco |
| SQL da argomento o `--file` (`-` per lo standard input) | Solo argomento | SQL lungo e agente senza problemi di apici |
| Export riscritto qui con le convenzioni di `pynteracta` (`--export`, `--export-format`, estensioni, riepilogo) | Importare `pynteracta.cli._export`; spec in `pynteracta` per renderlo pubblico | Il modulo è privato (RNF-012); il codice è piccolo e qui deve lavorare sullo schema di BigQuery |
| Parquet con tipi annidati dallo schema del risultato | Annidati come stringa JSON, come `pynteracta` | RF-013 li vuole strutturati; qui lo schema c'è, in `pynteracta` no |
| Formato sconosciuto → 2 (uso) | 3, come `EXIT_CONFIG` = 2 in `pynteracta` | In `pynteracta-dtm` 2 è l'errore d'uso e 3 la configurazione (RF-023a) |
| Riepilogo dell'export su stderr | Su stdout, come `pynteracta` | Lo standard output resta per i dati; `pynteracta-dtm` non ha `--quiet` |
| `sqlglot` dipendenza diretta; `ruamel.yaml` e `pyarrow` negli extra `yaml`, `parquet`, `export`; extra mancante → 3 prima della query | Tutte dirette; tutte extra | Il controllo locale serve a ogni query; l'export pesa e non serve a tutti; stessi nomi di extra di `pynteracta` |
| Export solo su `query` e `preview` | Anche `catalog list` e `schema`; tutti i comandi | Sono i comandi che restituiscono righe; il catalogo resta a video come deciso nella spec 04 |
| Il file esistente si sostituisce, con scrittura atomica | Rifiuto senza `--force` | Come `pynteracta`; comodo per i timer del server |
| `query --export` scrive tutte le righe; `preview --export` le righe dell'anteprima | Tetto `max_rows` anche su file | Il file non passa dal modello; il costo resta limitato dal tetto ai byte |
| `NUMERIC` come stringa in JSON e YAML, `BYTES` in base64, date in ISO 8601 | Numeri in virgola mobile; `str()` di Python | Nessuna perdita di precisione e valori leggibili da qualunque linguaggio |
| Nei log mai il testo SQL | SQL nei log a livello `debug` | I letterali possono contenere nomi ed email (RNF-007) |
| `query` da Python restituisce tutte le righe salvo un limite del chiamante; `preview` sempre con limite e colonne nascoste | Tetto `max_rows` anche nella libreria | Gli script lavorano su tutti i dati, come l'export; l'anteprima è limitata per definizione |

## Verifica manuale

Nessuna obbligatoria: tutti i criteri si dimostrano con BigQuery simulato. Come nelle spec 03 e
04, un test di integrazione facoltativo, fuori dal giro normale, può lanciare una prova a secco,
una query piccola e l'anteprima di una tabella e di una vista di un progetto reale indicato da
variabili d'ambiente, ed esportare il risultato nei quattro formati (RNF-009). È solo lettura,
quindi non tocca la questione aperta sulle scritture nei test di integrazione.

## Domande aperte

Nessuna.
