# 09 – Esportazioni dichiarate: `export check` ed `export run`

Stato: approvata
Branch: `spec_09_esportazioni_dichiarate`
Requisiti del PRD: RF-022; toccati RF-001 (campo nuovo del profilo), RF-013 (formati e output),
RF-014 (libreria), RF-015 (repository dei contenuti e `content init`), RF-023 (codici di uscita),
RF-024 (guida), RNF-001, RNF-003, RNF-004, RNF-005, RNF-006, RNF-007, RNF-008, RNF-009; PRD §6
(file esportati)
Dipende da: spec 08 (chiusa): dichiarazioni in TOML, tabelle dichiarate e loro contrassegno, tetto
della dichiarazione che può solo abbassare; spec 07 (chiusa): contrassegno delle viste; spec 06
(chiusa): repository dei contenuti, controllo locale delle viste, `content init`, guida; spec 05
(chiusa): scrittura su file nei quattro formati, prova a secco, tetto ai byte, codice 6; spec 03
(chiusa): credenziali, client BigQuery, codici 4 e 5; spec 02 (chiusa): profilo e sue sorgenti

## Scopo

Chi gestisce il datamart dichiara nel repository dei contenuti quali viste e tabelle personalizzate
vanno scritte su file, e in che formato. Un timer del server lancia un solo comando, che scrive ogni
risultato in un file di una cartella decisa dal profilo: altri strumenti dell'ente (report, invii,
archivi) leggono quei file senza conoscere BigQuery. Lo strumento non scrive nulla su BigQuery e non
mostra mai le righe che esporta.

## Comportamento attuale

Nessuno: funzione nuova. Oggi su file si scrive solo con `query --export` e `preview --export` (spec
05), un comando per file, con il SQL o il nome dell'oggetto dati sulla riga di comando. Il repository
dei contenuti ha `views/` e `tables/`; `content init` crea quelle due cartelle, `AGENTS.md` e
`CLAUDE.md`. Il profilo non ha una cartella per i file esportati.

Cambia: il gruppo di comandi nuovo `export`, con `check` e `run`; la cartella `exports/` del
repository e `content init`, che la crea; il campo nuovo `export_dir` del profilo. I comandi `query`,
`preview`, `views` e `tables`, compresi esiti e codici di uscita, restano uguali.

## Comportamento

### Chi la usa

- **Timer del server**, con l'utenza di servizio: lancia `export run`, di norma dopo la ricostruzione
  del datamart e dopo `tables materialize`, e legge il codice di uscita.
- **Operatore**: scrive o rivede le dichiarazioni, le controlla, guarda il piano e lancia
  l'esportazione a mano.
- **Agente di programmazione assistita**: scrive le dichiarazioni, lancia `export check` e mostra il
  piano con `export run --dry-run`. Lancia `export run` solo se la persona lo chiede, e non legge i
  file esportati di sua iniziativa: contengono righe del datamart.
- **Sviluppatore di automazioni**: chiama le stesse funzioni da Python.

Tutti usano la sessione Google del profilo (spec 03). Serve un account che possa leggere gli oggetti
d'origine nel dataset personalizzato e ciò che essi leggono, ed eseguire job di query: i permessi li
decide BigQuery e lo strumento non li aggira.

### Le dichiarazioni: `exports/`

Ogni esportazione è dichiarata da un file `exports/<nome>.toml` nel repository dei contenuti, senza
sottocartelle. Il nome del file senza `.toml` è il nome dell'esportazione e dà il nome al file
scritto; valgono le regole di nome delle viste (spec 06): lettere, cifre, trattini bassi, trattini e
spazi, quindi mai un separatore di cartelle né un punto. I file che non finiscono in `.toml` e le
sottocartelle di `exports/` si ignorano.

Il file è TOML con queste chiavi; ogni altra chiave rende la dichiarazione non valida:

| Chiave | Obbligatoria | Valore |
|---|---|---|
| `source` | sì | nome di una vista del repository (`views/<source>.sql`) o di una tabella dichiarata (`tables/<source>.toml`) |
| `format` | sì | `"csv"`, `"json"`, `"yaml"` o `"parquet"` |
| `dated` | no | booleano; `true` mette nel nome del file il giorno dell'esecuzione; predefinito `false` |
| `timezone` | no, solo con `dated = true` | nome di fuso IANA (per esempio `Europe/Rome`) con cui si calcola il giorno; predefinito `UTC` |
| `max_bytes_billed` | no | intero positivo, tetto ai byte per questa esportazione; può solo abbassare quello del profilo |

Esempio, con nomi finti:

```toml
source = "example_tasks_open"
format = "csv"
dated = true
timezone = "Europe/Rome"
```

Una dichiarazione è **non valida**, con il motivo, se:

- il TOML non si legge, manca una chiave obbligatoria, c'è una chiave sconosciuta o un valore ha la
  forma sbagliata (tipo, `format` sconosciuto, fuso che non esiste, intero non positivo);
- `timezone` compare senza `dated = true`;
- `source` non ha né un file in `views/` né una dichiarazione in `tables/`;
- il file della vista d'origine non passa il controllo locale di `views check` (spec 06 e 07), o la
  dichiarazione della tabella d'origine non passa quello di `tables check` (spec 08);
- un'altra esportazione considerata nello stesso giro scriverebbe lo stesso file, senza distinguere
  maiuscole e minuscole: sono non valide tutte e due;
- la prova a secco della lettura è rifiutata da BigQuery, per esempio perché l'oggetto d'origine non
  è pubblicato o non funziona più.

Un `max_bytes_billed` più alto di quello del profilo non è un errore: vale quello del profilo e un
avviso lo dice. Il tetto effettivo di un'esportazione è il minore dei due (RNF-006, come nella spec
08: il repository può scriverlo un agente, il profilo no).

### Che cosa si legge

Un'esportazione legge **l'oggetto pubblicato** nel dataset personalizzato con il nome di `source`,
con tutte le sue colonne e tutte le sue righe. La lettura è generata dallo strumento a partire dalla
dichiarazione: nessun SQL scritto nella dichiarazione viene eseguito. Quali colonne, e quindi quali
dati personali, finiscono nel file lo decide la vista (per una tabella, la vista che essa copia).

- Di una tabella si esporta tutto il contenuto, per uno storico tutti i giorni: per esportarne una
  parte si scrive una vista che la filtra e si esporta quella.
- L'ordine delle righe è quello con cui BigQuery le restituisce.
- `max_rows` e `hidden_columns` del profilo non si applicano (come per `query --export`, spec 05): il
  file non passa da un modello e le colonne le decide un file del repository.

**Origine non allineata al repository.** L'esportazione procede anche quando l'oggetto pubblicato non
corrisponde a ciò che il repository descrive, ma il piano lo segnala con un **avviso** che dice che
cosa non va:

- per una vista: è diversa dal suo file, è senza il contrassegno della spec 07, o è stata modificata
  a mano dopo l'ultima pubblicazione; l'avviso rimanda a `views diff` e `views deploy`;
- per una tabella: è senza il contrassegno della spec 08;
- in tutti e due i casi: l'oggetto pubblicato è di un altro tipo rispetto al file (una tabella dove
  il repository ha una vista, o il contrario).

L'avviso non cambia l'esito né il codice di uscita.

### La destinazione: `export_dir`

La cartella in cui si scrivono i file viene dal profilo, con un campo nuovo:

| Campo | Significato | Predefinito | Regole |
|---|---|---|---|
| `export_dir` | cartella dei file scritti da `export run` | nessuno | percorso, con le regole di `content_dir` (`~` è la cartella dell'utente) |

Ha le stesse sorgenti degli altri campi (RF-001): file, variabile `PYNTERACTA_DTM_EXPORT_DIR`,
opzione globale `--export-dir`, `config set`, e compare in `config show` con la provenienza. La
precedenza è quella normale. Il comando non ha un'opzione propria per la cartella.

La dichiarazione non può indicare né una cartella né un percorso: chi scrive il repository, anche un
agente, non decide dove lo strumento scrive sul disco. Ogni file sta direttamente in `export_dir`.

### Il nome del file

| Dichiarazione | File |
|---|---|
| senza `dated`, o `dated = false` | `<nome>.<estensione>` |
| `dated = true` | `<nome>_<AAAA-MM-GG>.<estensione>` |

L'estensione viene dal formato: `.csv`, `.json`, `.yaml`, `.parquet`. Il giorno è quello corrente nel
fuso della dichiarazione, calcolato una volta sola quando si fa il piano.

A ogni esecuzione il file con quel nome è sostituito per intero. Con `dated = true`:

- rilanciare nello stesso giorno sostituisce il file di quel giorno;
- il giorno dopo nasce un file nuovo e quelli dei giorni precedenti restano come sono;
- non si può scrivere il file di un giorno diverso da quello corrente.

Lo strumento **non elimina mai file**: né quelli dei giorni passati, né quelli di un'esportazione la
cui dichiarazione è sparita o ha cambiato `dated` o `format`.

### Come si scrive un file

Con le regole della spec 05 per `query --export`:

- formati e valori di RF-013: annidati strutturati in JSON, YAML e Parquet e stringa JSON in CSV,
  date in ISO 8601, `NUMERIC` come testo in JSON e YAML, `BYTES` in base64, Parquet con lo schema
  tipizzato di BigQuery; un risultato vuoto dà un file con la sola intestazione (CSV), un elenco
  vuoto (JSON, YAML) o le sole colonne (Parquet);
- le righe si scrivono a pagine, mentre arrivano;
- il file si scrive accanto alla destinazione con un nome temporaneo e compare, o sostituisce quello
  di prima, solo a scrittura completata: un errore a metà lascia il file precedente identico e
  nessun file temporaneo;
- il file sostituito mantiene i suoi permessi, uno nuovo prende quelli della umask;
- YAML e Parquet chiedono le librerie degli extra `yaml` e `parquet` (o `export`).

### Controllo: `pynteracta-dtm export check [NOMI…]`

Controlla le dichiarazioni di `exports/`, tutte o quelle nominate, senza scrivere file e senza costi:
controllo locale della dichiarazione e del file dell'origine, poi la prova a secco della lettura con
il tetto effettivo. Per ogni esportazione l'esito è **valida** o **non valida**, con il motivo, più
gli avvisi: stima oltre il tetto, tetto della dichiarazione ignorato. Gli avvisi non cambiano
l'esito.

Non guarda se l'origine pubblicata corrisponde al repository: quello lo mostra il piano di
`export run --dry-run`. Non usa `export_dir`.

Esce con 0 se tutte le dichiarazioni controllate sono valide, con **7** se almeno una non lo è; in
tutti e due i casi le riporta tutte. Un nome senza dichiarazione fa uscire con 2 prima di ogni
richiesta di rete; un errore di BigQuery o di rete diverso dal rifiuto della prova a secco fa uscire
con 5, senza esito parziale. `exports/` mancante o vuota: niente da controllare, 0.

### Esportazione: `pynteracta-dtm export run [NOMI…] [--dry-run]`

Senza nomi considera tutte le dichiarazioni di `exports/`, con dei nomi solo quelle. Il lavoro ha due
passi: piano ed esecuzione. Non c'è una conferma: il comando non scrive su BigQuery, il costo è
limitato dal tetto ai byte e i file si sostituiscono in modo atomico. Funziona allo stesso modo con e
senza un terminale interattivo.

#### 1. Il piano

Il piano si fa per intero prima di ogni job, con sole letture di metadati e prove a secco. Per ogni
esportazione dice che cosa accadrà:

- **da scrivere**: la dichiarazione è valida e la stima sta nel tetto;
- **non valida**: la dichiarazione non passa il controllo di `export check`, con il motivo;
- **oltre il tetto**: la stima della prova a secco supera il tetto effettivo.

Per ogni esportazione il piano mostra anche origine e suo tipo (vista o tabella), formato, file che
si scriverà, giorno (con `dated`), stima dei byte, tetto e avvisi. Non mostra righe di dati.

**Tutto o niente prima di eseguire.** Se anche una sola esportazione considerata è non valida od
oltre il tetto, il comando mostra il piano con tutti i problemi ed esce senza eseguire job e senza
scrivere file: con 7 se almeno una è non valida, altrimenti con 6. Per eseguire le altre si danno i
loro nomi.

`--dry-run` mostra il piano e finisce lì, senza job e senza toccare il disco: esce con 0 se il piano
si può eseguire, con 7 o 6 altrimenti.

Se non c'è nessuna dichiarazione il comando lo dice ed esce con 0.

#### 2. L'esecuzione

Prima del primo job la cartella `export_dir` si crea, se manca, con le cartelle che la contengono; se
non si può creare o non ci si può scrivere, il comando esce con 1 senza eseguire job.

Poi le esportazioni si eseguono una alla volta, in ordine di nome. Ogni job porta il tetto effettivo
ai byte (RNF-006) e non ha tabella di destinazione. Il giorno nel nome dei file è quello mostrato nel
piano, anche se l'esecuzione finisce dopo la mezzanotte.

**Un'esportazione che fallisce non ferma le altre**: sono letture indipendenti. La fallita lascia il
suo file precedente com'era e il comando passa alla successiva. Un'esportazione fallisce, con il suo
codice, quando:

- BigQuery o la rete danno un errore (5);
- BigQuery ferma il job per il tetto ai byte (6);
- il file non si può scrivere (1);
- un valore non entra nel tipo della sua colonna Parquet (2, come nella spec 05; il messaggio non
  riporta il valore).

Due cose invece fermano il comando, e le esportazioni restanti risultano **non tentate**:

- la **sessione Google** scaduta o revocata: le successive fallirebbero tutte allo stesso modo; il
  comando esce con 4, anche se un'esportazione precedente era fallita per altro;
- l'**interruzione da tastiera**: l'esportazione in corso è fallita (1) e non lascia un file a metà.

Le letture possono essere ritentate da sole (RNF-005), come nella spec 05. Rilanciare il comando dopo
un errore riscrive gli stessi file.

Il resoconto finale dà per ogni esportazione l'esito: **scritta**, **fallita** (con il motivo) o
**non tentata**; per quelle scritte, il file, le righe, i byte fatturati e l'identificativo del job.

Il comando esce con 0 se tutte sono scritte; altrimenti con il codice della **prima esportazione
fallita in ordine di nome**.

### Codici di uscita

| Codice | `export check` | `export run` |
|---|---|---|
| 0 | tutte valide, o niente da controllare | tutte scritte, niente da fare, o piano eseguibile con `--dry-run` |
| 1 | errore generico | `export_dir` non si può creare o scrivere; la prima fallita non ha potuto scrivere il suo file |
| 2 | nome senza dichiarazione | nome senza dichiarazione; la prima fallita ha un valore che il Parquet non rappresenta |
| 3 | profilo incompleto, repository dei contenuti assente, libreria del formato mancante | come `check`, più `export_dir` mancante |
| 4 | sessione Google assente, scaduta o revocata | come `check`, anche durante l'esecuzione |
| 5 | errore di BigQuery o di rete | errore di BigQuery o di rete nel piano; la prima fallita per BigQuery o rete |
| 6 | — | stima oltre il tetto nel piano; la prima fallita perché BigQuery ha fermato il job per il tetto |
| 7 | almeno una dichiarazione non valida | almeno una dichiarazione non valida nel piano |

Non servono codici nuovi, e 8, 9 e 10 non si usano: non c'è nulla da proteggere né una scrittura
dall'esito incerto. Profilo incompleto (`project`, `custom_dataset`, `content_dir`, e per `run` anche
`export_dir`) e libreria mancante per il formato di un'esportazione considerata fanno uscire con 3
prima di ogni richiesta di rete. Da quando comincia la prima esportazione il resoconto esce sempre,
qualunque sia il codice.

### Output

`--output table|json`, come i comandi `views` e `tables`. Non c'è `--export`: i file sono l'uscita
del comando. Con `--output json` lo standard output contiene solo un oggetto JSON con l'elenco delle
esportazioni in ordine di nome: per `check` nome, esito, motivo e avvisi; per `run` nome, origine,
tipo dell'origine, formato, file, giorno, stima, tetto, azione prevista, esito, motivo, righe, byte
fatturati, identificativo del job e avvisi (con `--dry-run` gli esiti mancano). Avvisi e log vanno
sullo standard error. Le informazioni non dipendono mai dal solo colore. Né lo standard output né lo
standard error contengono mai righe esportate.

### Log

Sullo standard error, al livello scelto. Ogni esportazione lascia un evento con nome, formato, esito,
identificativo del job, righe e byte; il piano e la fine lasciano i conteggi. Mai il contenuto delle
righe, il testo SQL, i percorsi dei file, i motivi di BigQuery, i token o le email (RNF-001,
RNF-007).

### Dalla libreria

Da Python, su un profilo risolto, si possono leggere e controllare le dichiarazioni, ottenere il
piano senza eseguire ed eseguire un piano ottenuto (RF-014). Dichiarazioni, esiti del controllo,
piano e resoconto sono tipizzati, con i campi descritti sopra. La libreria non scrive sullo standard
output e non legge lo standard input. Eseguire un piano con esportazioni non valide od oltre il tetto
è un errore, prima di ogni job. Un'esportazione fallita è un esito del resoconto, non un'eccezione;
la sessione scaduta e la cartella che non si può scrivere interrompono l'esecuzione con un'eccezione,
e quella della sessione porta il resoconto di ciò che è stato fatto.

### `content init`

Crea anche la cartella `exports/`, con le stesse regole delle altre voci: se esiste la lascia com'è e
la elenca come saltata; se `exports` esiste ma non è una cartella esce con 3. La traccia `AGENTS.md`
ha una sezione in più sulle esportazioni (quali viste e tabelle si scrivono su file, chi usa quei
file, per quanto si tengono, quale timer lancia il comando). Una cartella già preparata con le spec
06 o 08 ottiene `exports/` rilanciando `content init`.

### Documentazione

In inglese, con valori finti e riconoscibili (RNF-003):

- `guide`: formato delle dichiarazioni, `export check`, `export run` e `--dry-run`, il piano e gli
  esiti, che cosa l'agente può lanciare da sé e che cosa solo su richiesta, i file esportati da non
  leggere di propria iniziativa;
- `docs/exports.md` (pagina nuova, nella navigazione del sito): dichiarazioni, formati, nome dei
  file, `export_dir`, avvisi sull'origine, uso dai timer insieme a `tables materialize`, codici di
  uscita, dati personali nei file, permessi della cartella e conservazione;
- `docs/api/`: la pagina della libreria per le esportazioni dichiarate;
- `docs/configuration.md`: `export_dir`;
- `docs/index.md`, `README.md`, `docs/views.md` (`content init`) e la traccia di `AGENTS.md`: dove
  elencano i comandi o le cartelle del repository.

## Criteri di accettazione

In tutti i criteri BigQuery è simulato e i file si scrivono in una cartella temporanea.

| Id | Criterio | Requisiti |
|---|---|---|
| 09-C01 | Con una dichiarazione `format = "csv"` valida la cui origine è una vista del repository, `export run` scrive `<export_dir>/<nome>.csv` con tutte le righe e le colonne che la vista pubblicata restituisce, con un job che legge l'oggetto del dataset personalizzato, porta il tetto effettivo e non ha tabella di destinazione; l'esito è "scritta", con righe, byte fatturati e identificativo del job, ed esce con 0. | RF-022, RNF-006 |
| 09-C02 | Con `format` `json`, `yaml` e `parquet` lo stesso risultato, con colonne annidate, date, `NUMERIC`, `BYTES` e `NULL`, è scritto in `<nome>.json`, `<nome>.yaml` e `<nome>.parquet` con gli stessi valori che `query --export` scrive per quel formato; un risultato vuoto dà il file vuoto del formato e l'esito "scritta" con zero righe. | RF-022, RF-013 |
| 09-C03 | Con `source` uguale al nome di una tabella dichiarata in `tables/`, `export run` legge la tabella del dataset personalizzato con quel nome e ne scrive tutte le righe; il piano dice che l'origine è una tabella. | RF-022 |
| 09-C04 | Con `dated = true` il file è `<nome>_<AAAA-MM-GG>.<estensione>` con il giorno corrente nel fuso dichiarato: con l'orologio simulato alle 23:30 UTC e `timezone = "Europe/Rome"` il giorno è quello successivo, senza `timezone` è quello UTC. Un nuovo lancio nello stesso giorno sostituisce quel file; nel giorno dopo ne scrive uno nuovo e quello del giorno prima resta identico. Non esiste un'opzione per scrivere un altro giorno. | RF-022 |
| 09-C05 | Ognuna di queste dichiarazioni è non valida, con un motivo che nomina la causa, in `export check` (7) e in `export run` (7, senza job né file): TOML illeggibile, `source` o `format` mancanti, chiave sconosciuta, `format` sconosciuto, `dated` non booleano, fuso inesistente, `timezone` senza `dated = true`, `max_bytes_billed` non positivo, `source` senza file in `views/` né in `tables/`, file dell'origine che non passa il suo controllo locale, prova a secco rifiutata. Le dichiarazioni valide dello stesso giro risultano valide. | RF-022, RF-015 |
| 09-C06 | Due dichiarazioni che scriverebbero lo stesso file, anche solo a meno di maiuscole e minuscole (per esempio una con `dated = true` e una il cui nome finisce con la stessa data), sono non valide tutte e due, con un motivo che nomina l'altra; lanciandone una sola per nome, è valida. | RF-022 |
| 09-C07 | Se la vista d'origine è diversa dal suo file, senza contrassegno o modificata a mano, o la tabella d'origine è senza contrassegno, o l'oggetto pubblicato è di un tipo diverso da quello del file, il piano di `export run` porta un avviso che dice quale caso è (per la vista cita `views diff` e `views deploy`), l'esportazione si esegue e il comando esce con 0; `export check` non dà questo avviso. | RF-022 |
| 09-C08 | Con una stima oltre il tetto effettivo `export check` dà un avviso ed esce con 0 se il resto è valido, mentre `export run` esce con 6 senza job né file; un `max_bytes_billed` dichiarato più basso del profilo diventa il tetto della prova a secco e del job; uno più alto è ignorato con un avviso. | RNF-006, RF-023 |
| 09-C09 | Con più esportazioni di cui una non valida od oltre il tetto, `export run` mostra tutti i problemi ed esce senza job né file con 7 se ce n'è una non valida, altrimenti 6; dando i nomi delle sole esportazioni a posto, le scrive. | RF-022, RF-023 |
| 09-C10 | Con tre esportazioni in cui la seconda fallisce (errore di BigQuery, job fermato per il tetto, file che non si può scrivere, valore che il Parquet non rappresenta), la prima e la terza sono scritte, il file precedente della seconda resta identico byte per byte, nella cartella non resta alcun file temporaneo e il comando esce rispettivamente con 5, 6, 1 e 2; con due fallite esce con il codice della prima in ordine di nome. Il resoconto dà scritta, fallita con il motivo, scritta. | RF-022, RF-023, RNF-005 |
| 09-C11 | Se la sessione Google è rifiutata durante un'esportazione, il comando non ne tenta altre: quelle già scritte restano, le restanti risultano "non tentate", il resoconto esce e il codice è 4. | RF-023, RF-005 |
| 09-C12 | `export_dir` si legge da file, variabile `PYNTERACTA_DTM_EXPORT_DIR` e opzione globale `--export-dir` con la precedenza di RF-001, si imposta con `config set` e compare in `config show` con la provenienza. Senza `export_dir`, `export run` (anche con `--dry-run`) esce con 3 prima di ogni richiesta, mentre `export check` funziona. Una cartella che manca si crea con quelle che la contengono; se non si può creare o scrivere il comando esce con 1 senza eseguire job. | RF-001, RF-022 |
| 09-C13 | In ogni caso provato i soli file creati o modificati da `export run` stanno direttamente in `export_dir` e hanno il nome previsto dal piano; nessun file è eliminato, nemmeno quelli di giorni precedenti o di dichiarazioni tolte dal repository. | RF-022 |
| 09-C14 | Un file esistente è sostituito solo a scrittura completata e mantiene i suoi permessi; uno nuovo segue la umask; se la scrittura è interrotta a metà il file precedente resta identico e non resta un file temporaneo; con un'interruzione da tastiera l'esportazione in corso risulta fallita, le restanti non tentate e il resoconto esce. | RF-022, RF-013 |
| 09-C15 | `export run --dry-run` mostra per ogni esportazione azione, origine e tipo, formato, file, giorno, stima, tetto e avvisi, invia a BigQuery solo letture di metadati e prove a secco, non crea né modifica nulla sul disco (nemmeno `export_dir`) ed esce con 0, 7 o 6. | RF-022 |
| 09-C16 | `export run` non chiede conferme e non ha `--yes`: senza un terminale interattivo e con `--output json` si comporta come in un terminale. Senza dichiarazioni lo dice ed esce con 0. | RF-022, RF-023 |
| 09-C17 | Con `hidden_columns` e `max_rows` impostati nel profilo, il file scritto contiene comunque tutte le colonne e tutte le righe dell'origine; né lo standard output né lo standard error di `export check` ed `export run` contengono valori delle righe, in tabella e in JSON, a esecuzione riuscita e fallita. | RNF-007, RNF-008 |
| 09-C18 | Con log al livello `DEBUG`, nello standard error prodotto dai log non compaiono valori delle righe, SQL, percorsi dei file, motivi di BigQuery, token ed email, né in caso di successo né di errore; per ogni esportazione compaiono nome, formato, esito, identificativo del job, righe e byte. | RNF-001, RNF-007 |
| 09-C19 | Con `--output json` lo standard output di `export check` e di `export run` è un solo oggetto JSON con le esportazioni in ordine di nome e i campi descritti, anche quando un'esportazione fallisce o la sessione scade a metà. | RF-013, RF-023 |
| 09-C20 | Da Python si leggono e controllano le dichiarazioni, si ottiene il piano senza job e senza toccare il disco e lo si esegue, con gli stessi esiti della CLI e senza usare standard output e input; eseguire un piano con esportazioni non valide od oltre il tetto solleva un'eccezione del pacchetto prima di ogni job; un'esportazione fallita è un esito del resoconto restituito; la sessione rifiutata solleva un'eccezione che porta il resoconto. | RF-014 |
| 09-C21 | Senza `project`, `custom_dataset` o `content_dir` i due comandi escono con 3 prima di ogni richiesta; se manca la libreria del formato di un'esportazione considerata escono con 3 prima di ogni richiesta, con il comando per installare l'extra; con sessione assente escono con 4; con un errore di BigQuery durante il controllo o il piano escono con 5 senza job né file; un nome senza dichiarazione esce con 2. | RF-001, RF-013, RF-023 |
| 09-C22 | In ogni caso provato il client BigQuery simulato riceve solo letture: metadati, prove a secco e job di query senza tabella di destinazione, ognuno con il tetto ai byte; nessuna creazione, modifica o eliminazione di viste o tabelle. | RNF-004, RNF-006 |
| 09-C23 | `content init` crea `exports/` in una cartella nuova e in una preparata prima di questa spec, senza toccare ciò che esiste, la elenca come saltata se c'è già ed esce con 3 se `exports` non è una cartella; la traccia `AGENTS.md` ha la sezione sulle esportazioni. | RF-015, RF-024 |
| 09-C24 | La guida e `docs/exports.md` descrivono dichiarazioni, formati, nome dei file, `export_dir`, `export check`, `export run`, `--dry-run` e i codici di uscita; la guida dice che l'agente lancia `export run` solo su richiesta e non legge i file esportati di sua iniziativa; `docs/exports.md` dice che i file possono contenere dati personali e che la loro conservazione spetta all'ente; `docs/configuration.md` descrive `export_dir`; `docs/exports.md` è nella navigazione; `mkdocs build --strict` riesce. | RF-024, RF-001 |
| 09-C25 | I test normali di questa spec non chiamano BigQuery, Google né Interacta; nomi, dataset, colonne, valori e percorsi in test, esempi, guida e documentazione sono finti. | RNF-003, RNF-009 |

## Casi limite

- `exports/` mancante o vuota → niente da controllare o da esportare, 0 → 09-C16.
- File in `exports/` che non finiscono in `.toml`, sottocartelle → ignorati → 09-C05.
- Due esportazioni con la stessa origine e formati diversi → ammesse, scrivono file distinti → 09-C02.
- Due esportazioni con la stessa origine, lo stesso formato e nomi diversi → ammesse → 09-C01.
- `source` che ha sia un file in `views/` sia una dichiarazione in `tables/` → vale la vista; quella
  dichiarazione di tabella è già non valida per la spec 08 → 09-C05.
- Origine dichiarata ma non pubblicata → la prova a secco è rifiutata: non valida, 7 → 09-C05.
- Vista d'origine pubblicata ma rotta dopo la ricostruzione del datamart → non valida, 7 → 09-C05.
- Vista d'origine ritoccata a mano nella console → avviso, il file contiene ciò che la vista
  pubblicata restituisce → 09-C07.
- Origine che restituisce zero righe → file vuoto del formato, esito "scritta" → 09-C02.
- Dichiarazione tolta dal repository, o `dated` o `format` cambiati → i file scritti prima restano
  dove sono → 09-C13.
- Esecuzione a cavallo della mezzanotte → vale il giorno del piano → 09-C04.
- Cambio dell'ora legale → il giorno si calcola sul fuso IANA, non su uno scarto fisso → 09-C04.
- In `export_dir` c'è già un file con quel nome scritto da altri → è sostituito, come con
  `query --export` → 09-C14.
- Nella destinazione c'è una cartella con il nome del file → quell'esportazione fallisce (1), le
  altre si scrivono → 09-C10.
- Disco pieno a metà di un file → quell'esportazione fallisce (1), file precedente intatto, nessun
  file temporaneo → 09-C10.
- Errore di rete su tutte le esportazioni → tutte fallite, 5; nessun file cambia → 09-C10.
- Sessione scaduta tra il piano e la prima esportazione → nessun file, tutte non tentate, 4 → 09-C11.
- Due `export run` in contemporanea sulla stessa cartella → ogni file è sostituito per intero: vince
  l'ultimo, mai un file a metà → 09-C14.
- Interruzione da tastiera durante un'esportazione → quella è fallita (1) senza un file a metà, le
  restanti non tentate, il resoconto esce → 09-C14.
- `export_dir` relativa → come `content_dir` → 09-C12.

## Dati personali e segreti

I file esportati contengono **righe del datamart**: le colonne che l'origine restituisce, compresi
eventuali dati personali (PRD §6). Quali dati escono lo decide il SQL della vista, sotto revisione nel
repository; se la vista pubblicata non corrisponde al file il piano lo dice con un avviso, ma
l'esportazione procede: l'ente che vuole la garanzia controlla prima con `views diff --exit-code`.

I file stanno in `export_dir`, sulla macchina che lancia il comando, e ci restano finché qualcuno non
li elimina. Lo strumento non li elimina mai: con il nome fisso ogni esecuzione sostituisce la
precedente; con `dated = true` resta un file per giorno e la conservazione la decide e la applica
l'ente, fuori dallo strumento. La documentazione e la traccia `AGENTS.md` lo dicono, invitano a
esportare solo le colonne che servono e a tenere la cartella leggibile solo a chi deve leggerla: i
file nuovi prendono i permessi della umask, quelli sostituiti tengono i loro.

Lo strumento non mostra righe nel piano, nel resoconto, nel JSON o nei log; mostra conteggi, byte e
identificativi dei job (RNF-007). `max_rows` e `hidden_columns` non si applicano, perché nessuna riga
viene mostrata (RNF-008 riguarda ciò che arriva a video). Quando lo strumento è usato da un agente,
le righe arriverebbero al modello solo se l'agente aprisse i file: la guida gli dice di non farlo di
sua iniziativa. Come per l'ADR 0001, è una regola di comportamento, non una barriera.

I messaggi di errore riportati a chi ha lanciato il comando non contengono righe; il valore che un
Parquet non rappresenta non compare nel messaggio. Nei log non compaiono nemmeno i percorsi dei file.
Nessun segreto è toccato da questa spec (RNF-001).

## Requisiti nuovi

Nessun requisito con un id nuovo. Con il task di chiusura:

- RF-022 si conferma e si precisa: dichiarazioni in `exports/<nome>.toml` e loro chiavi; origine una
  vista o una tabella del repository, letta così come è pubblicata, con un avviso se non corrisponde
  al repository; destinazione `export_dir` del profilo; nome fisso o con la data del giorno nel fuso
  dichiarato; nessuna conferma; piano e `--dry-run`; tutto o niente prima di eseguire; ogni
  esportazione indipendente dalle altre dopo; nessuna eliminazione di file; il comando
  `export check`;
- RF-001 si precisa con il campo `export_dir`;
- RF-015 si precisa: il repository dei contenuti ha `exports/`, che `content init` crea;
- RF-024 si precisa: la guida descrive le esportazioni e che cosa l'agente fa solo su richiesta;
- RF-023d si precisa: il 7 vale anche per `export check` ed `export run`; RF-023c: il 6 vale anche
  per `export run`;
- PRD §6 si precisa: i file scritti da `export run` stanno in `export_dir`, lo strumento non li
  elimina e la loro conservazione spetta all'ente.

## Fuori ambito

- Opzioni del CSV (separatore, BOM, codifica) ed esportazione in Excel (PRD §7): il CSV è quello di
  `query --export`; eventuali opzioni arriveranno per tutti i comandi insieme.
- Eliminare file, anche quelli con la data più vecchi di un certo numero di giorni.
- Filtri, ordinamento, scelta o esclusione di colonne nella dichiarazione: li decide la vista.
- Un SQL proprio dell'esportazione, e origini senza file nel repository (viste del dataset di
  lettura, oggetti non dichiarati): per esportare una vista di lettura si scrive una vista
  personalizzata che la legge.
- Cartelle o percorsi nella dichiarazione; un'opzione del comando per la cartella; più cartelle di
  destinazione.
- Scrivere il file di un giorno diverso da quello corrente; l'ora nel nome del file.
- Più formati nella stessa dichiarazione: se ne scrivono due.
- Conferma, `--yes`, rifiuto di un'origine non allineata al repository.
- Invio, pubblicazione o caricamento dei file altrove (PRD §7): lo fanno script esterni.
- Pianificazione e ordine rispetto agli altri comandi: li decide il timer del server (PRD §7).
- Letture tipizzate sulle viste globali (RF-012): spec successiva.

## Decisioni

| Decisione | Alternative scartate | Motivo |
|---|---|---|
| Una dichiarazione TOML per esportazione in `exports/`, nome del file = nome dell'esportazione | Un solo `exports.toml`; chiave nell'intestazione della vista | Come `tables/` (spec 08): un conflitto di merge tocca una sola esportazione |
| Origine: una vista o una tabella del repository | Solo viste; un SQL proprio dell'esportazione; qualunque oggetto dei due dataset | Scelta del maintainer: le colonne che escono le decide un file sotto revisione, e uno storico materializzato si esporta senza una vista in più |
| Origine non allineata al repository: avviso e si procede | Rifiuto, come la spec 08; nessun controllo | Scelta del maintainer: l'esportazione non scrive su BigQuery e un timer non si ferma per una vista ritoccata a mano; l'avviso lo rende visibile |
| Gli avvisi sull'origine stanno nel piano di `export run`, non in `export check` | Anche in `check` | Come la spec 08: `check` guarda la validità, il piano lo stato pubblicato |
| Cartella dal profilo (`export_dir`), con variabile e opzione globale | Solo un'opzione del comando; percorso nella dichiarazione | Scelta del maintainer: il timer non ripete il percorso, e chi scrive il repository non decide dove si scrive sul disco |
| Nessuna opzione `--dir` sul comando | `--dir` oltre a `--export-dir` | Ogni campo del profilo ha già la sua opzione globale (RF-001): sarebbe un doppione |
| Nome fisso, o con la data con `dated = true` e `timezone` | Solo nome fisso; sempre con data; modello del nome con segnaposto; data e ora | Scelta del maintainer: forma fissa senza modelli da convalidare; giorno e fuso come lo storico delle tabelle |
| Nessun `--date` | Opzione per scrivere un altro giorno | Come la spec 08: il file di un giorno passato avrebbe i dati di oggi |
| Tutto o niente prima di eseguire, poi ogni esportazione per conto suo | Stop al primo errore, come `tables materialize`; nessun tutto o niente | Scelta del maintainer: un errore di dichiarazione si vede prima di spendere; dopo, sono letture indipendenti e il timer ottiene tutti i file possibili |
| La sessione scaduta ferma tutto ed esce con 4, anche dopo altri fallimenti | Proseguire e far fallire le altre; codice della prima fallita | Fallirebbero tutte allo stesso modo; il codice 4 dice subito che cosa fare |
| Nessuna conferma, nessun `--yes` | Piano, una conferma e `--yes`, come le scritture su BigQuery | Scelta del maintainer: come `query --export`; non scrive su BigQuery e i file si sostituiscono in modo atomico |
| `export check` separato | Solo `export run --dry-run` | Scelta del maintainer: stesso giro di `views check` e `tables check` per l'agente e prima del timer; non chiede `export_dir` |
| `hidden_columns` e `max_rows` non si applicano | Colonne nascoste mai esportate | Scelta del maintainer: come `query --export`; il file non passa da un modello e RNF-008 resta un limite di ciò che si mostra |
| Stesso CSV di `query --export` | Chiavi `delimiter` e `bom` | Scelta del maintainer: un solo CSV in tutto lo strumento |
| Codice di uscita = quello della prima fallita in ordine di nome; nessun codice nuovo | Codice 11 «almeno una fallita»; ordine fisso di precedenza | Scelta del maintainer: il timer sa già leggere 1, 2, 5 e 6; il dettaglio di ognuna è nel resoconto |
| Non valida → 7, oltre il tetto → 6, come le tabelle; nessun esito «rifiutata» | Codice 9 | Non c'è nulla da proteggere: con l'avviso al posto del rifiuto il 9 non serve |
| `export_dir` non scrivibile → 1 prima di ogni job; `--dry-run` non tocca il disco | Scoprirlo alla prima esportazione | Nessun byte fatturato per file che non si possono scrivere; il piano resta una sola lettura |
| Tetto: profilo, la dichiarazione può solo abbassarlo | Solo profilo; dichiarazione libera | Come la spec 08 e l'ADR 0001: chi scrive il repository non decide la spesa |
| Lo strumento non elimina mai file | `keep_days` nella dichiarazione | Scelta del maintainer: la conservazione dei file è dell'ente; nessuna eliminazione fatta dallo strumento |
| Due dichiarazioni con lo stesso file: non valide tutte e due | Vince l'ultima; avviso | Un file sostituito due volte nello stesso giro nasconde un errore del repository |
| Una dichiarazione, un formato | Elenco di formati | Chiavi più semplici; due file sono due dichiarazioni |
| L'agente lancia `export run` solo su richiesta e non legge i file | Nessuna regola; divieto tecnico | I file contengono righe; come per l'ADR 0001 è una regola della guida, non una barriera |
| `content init` crea `exports/` | Cartella creata a mano | Il repository nasce completo; la traccia guida l'ente |
| Nei log mai i percorsi dei file | Percorso nell'evento di scrittura | Come la spec 05 |

## Verifica manuale

Nessuna obbligatoria: tutti i criteri si dimostrano con BigQuery simulato e una cartella temporanea.

Il test di integrazione facoltativo che scrive (spec 07 e 08, RNF-009), lanciato dal maintainer con
la sua variabile dedicata, può estendersi alle esportazioni senza creare altro su BigQuery: esporta
la vista e la tabella di prova che già crea, su dati finti, nei quattro formati in una cartella
temporanea, e controlla righe e colonne dei file. Gli esiti si annotano in `tasks.md`.

## Domande aperte

Nessuna.
