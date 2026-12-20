# 08 – Tabelle materializzate: `tables check` e `tables materialize`

Stato: chiusa
Branch: `spec_08_tabelle_materializzate`
Requisiti del PRD: RF-021; toccati RF-013 (output), RF-014 (libreria), RF-015 (repository dei
contenuti e `content init`), RF-023 (codici di uscita), RF-024 (guida), RNF-001, RNF-003, RNF-004,
RNF-005, RNF-006, RNF-007, RNF-009; PRD §6 (dati scritti su BigQuery)
Dipende da: spec 07 (chiusa): contrassegno delle viste, piano e conferma unica, esiti fallita e
incerta, codici 9 e 10; spec 06 (chiusa): repository dei contenuti, formato e controllo delle viste,
regola dei testi uguali, `content init`; spec 05 (chiusa): prova a secco con tetto ai byte, codice 6;
spec 03 (chiusa): credenziali, client BigQuery, codici 4 e 5

## Scopo

Chi gestisce il datamart dichiara nel repository dei contenuti quali viste personalizzate copiare in
tabelle del dataset personalizzato, e in che modo: una copia che si sostituisce per intero a ogni
esecuzione, oppure uno storico con una fotografia per giorno. Un timer del server lancia la copia
ogni giorno; una persona può rilanciarla senza duplicare dati. Lo strumento scrive solo sulle
tabelle che ha creato e solo come la dichiarazione dice.

## Comportamento attuale

Nessuno: funzione nuova. Oggi lo strumento scrive su BigQuery solo con `views deploy` (spec 07), e
solo viste. Il repository dei contenuti ha soltanto `views/`; `content init` crea `views/`,
`AGENTS.md` e `CLAUDE.md`.

Cambia: i comandi nuovi `tables check` e `tables materialize`, la cartella `tables/` del repository e
`content init`, che la crea. I comandi `views`, compresi esiti e codici di uscita, restano uguali.

## Comportamento

### Chi la usa

- **Timer del server**, con l'utenza di servizio: lancia `tables materialize --yes`, di norma ogni
  giorno dopo la ricostruzione del datamart, e legge il codice di uscita.
- **Operatore**: scrive o rivede le dichiarazioni, le controlla, guarda il piano e lancia la prima
  materializzazione, o una ripetizione dopo un errore.
- **Agente di programmazione assistita**: scrive le dichiarazioni, lancia `tables check` e mostra
  alla persona il piano con `tables materialize --dry-run`; usa `--yes` solo dopo il sì della persona
  e non rilancia da sé dopo un'uscita 10.
- **Sviluppatore di automazioni**: chiama le stesse funzioni da Python.

Serve un account che possa creare tabelle, aggiornarne i metadati ed eseguire job di query che
scrivono nel dataset personalizzato, e leggere le viste d'origine e ciò che esse leggono: i permessi
li decide BigQuery e lo strumento non li aggira.

### Le dichiarazioni: `tables/`

Ogni tabella materializzata è dichiarata da un file `tables/<nome_tabella>.toml` nel repository dei
contenuti, senza sottocartelle. Il nome del file senza `.toml` è il nome della tabella nel dataset
personalizzato, con le maiuscole così come sono e le stesse regole di nome delle viste (spec 06). I
file che non finiscono in `.toml` e le sottocartelle di `tables/` si ignorano.

Il file è TOML con queste chiavi; ogni altra chiave rende la dichiarazione non valida:

| Chiave | Obbligatoria | Valore |
|---|---|---|
| `source` | sì | nome di una vista del repository: deve esistere `views/<source>.sql` |
| `mode` | sì | `"replace"` (sostituzione completa) o `"history"` (storico per data) |
| `description` | no | testo, la descrizione della tabella in BigQuery |
| `max_bytes_billed` | no | intero positivo, tetto ai byte per questa tabella; può solo abbassare quello del profilo |
| `date_column` | no, solo `history` | nome della colonna data aggiunta dallo strumento; predefinito `snapshot_date` |
| `timezone` | no, solo `history` | nome di fuso IANA (per esempio `Europe/Rome`) con cui si calcola il giorno; predefinito `UTC` |
| `retention_days` | no, solo `history` | intero positivo: per quanti giorni BigQuery tiene ogni giorno dello storico |

Esempio, con nomi finti:

```toml
source = "example_tasks_open"
mode = "history"
description = "Daily snapshot of the open tasks of the example community"
timezone = "Europe/Rome"
retention_days = 365
```

Una dichiarazione è **non valida**, con il motivo, se:

- il TOML non si legge, manca una chiave obbligatoria, c'è una chiave sconosciuta o un valore ha la
  forma sbagliata (tipo, `mode` sconosciuto, fuso che non esiste, intero non positivo);
- una chiave dello storico compare con `mode = "replace"`;
- `views/<source>.sql` non esiste, o il file della vista non passa il controllo locale di
  `views check` (spec 06 e 07);
- il nome della tabella è anche il nome di un file di `views/`: nel dataset personalizzato una
  tabella e una vista non possono avere lo stesso nome;
- nel modo `history`, la vista restituisce già una colonna con il nome di `date_column`, senza
  distinguere maiuscole;
- la prova a secco della copia è rifiutata da BigQuery, per esempio perché la vista d'origine non è
  pubblicata o non funziona più.

Un `max_bytes_billed` più alto di quello del profilo non è un errore: vale quello del profilo e un
avviso lo dice. Il tetto effettivo di una tabella è il minore dei due (RNF-006, come l'ADR 0001 per
i limiti dell'anteprima: il repository può scriverlo un agente, il profilo no).

### I due modi

**Sostituzione completa (`replace`).** La tabella contiene, dopo ogni esecuzione riuscita, tutte e
sole le righe che la vista restituisce in quel momento, con le sue colonne. Il contenuto precedente
è sostituito per intero in un'unica operazione: chi legge la tabella vede o il contenuto vecchio o
quello nuovo, mai una via di mezzo. Se lo schema della vista cambia, la tabella prende quello nuovo;
il piano lo segnala come avviso.

**Storico per data (`history`).** La tabella ha le colonne della vista più la colonna data
(`date_column`, di tipo `DATE`), ed è partizionata per giorno su quella colonna. Ogni esecuzione
scrive le righe che la vista restituisce in quel momento, con la colonna data uguale al **giorno
corrente nel fuso della dichiarazione**, e sostituisce per intero la sola partizione di quel giorno:

- rilanciare nello stesso giorno riscrive quel giorno e lascia gli altri come sono, quindi non
  duplica righe;
- un giorno in cui il comando non gira, o fallisce, semplicemente manca: non si può scrivere un
  giorno diverso da quello corrente;
- se lo schema della vista aggiunge colonne, la tabella le aggiunge, vuote nei giorni passati, con
  un avviso nel piano; se la vista toglie colonne o ne cambia il tipo, la tabella è **rifiutata**
  prima di scrivere, perché lo storico non si può adattare senza perdere dati: va sistemato a mano.

Il confronto degli schemi segue le regole della spec 07: comprende le colonne annidate, non
distingue le maiuscole, ignora l'ordine.

**Conservazione.** Con `retention_days` BigQuery elimina da sé le partizioni più vecchie di quel
numero di giorni, secondo la propria regola di scadenza delle partizioni. È la regola di
conservazione che l'ente dichiara (PRD §6); lo strumento la imposta sulla tabella e non elimina mai
nulla di sua iniziativa. Senza `retention_days` lo storico non scade, a meno che il dataset
personalizzato abbia una scadenza predefinita delle partizioni: BigQuery la applica alla creazione e
lo strumento la tiene, leggendola dal dataset, senza segnalarla nel piano come cambiamento. Se la
chiave cambia o sparisce, la scadenza della tabella si aggiorna, o torna quella predefinita del
dataset o, se non c'è, si toglie, e il piano lo mostra. (Precisato dopo la review del codice.)

### Il contrassegno e le tabelle gestite

Ogni tabella creata da `tables materialize` porta un'etichetta BigQuery propria dello strumento, il
**contrassegno**, che la identifica come tabella materializzata e ne dice il modo. Una tabella è
**gestita** se porta il contrassegno. Lo strumento scrive solo su tabelle gestite che hanno una
dichiarazione, oppure crea la tabella quando il nome è libero. Quindi:

- un nome dichiarato già occupato da una tabella senza contrassegno, da una vista o da un altro
  oggetto è un **conflitto**: la tabella è rifiutata, e nessuna opzione lo supera. Non esiste
  l'adozione di una tabella esistente;
- una tabella gestita senza più dichiarazione non si tocca e non si elimina;
- se la dichiarazione cambia il modo, o la colonna data di uno storico, rispetto alla tabella
  esistente, la tabella è rifiutata: servirebbe ricrearla, e lo strumento non elimina;
- se cambiano `source`, `description`, `timezone`, `retention_days` o `max_bytes_billed`, si
  procede: il piano mostra il cambiamento e la descrizione e la scadenza della tabella si aggiornano
  sul posto. Una descrizione che la dichiarazione non ha si toglie dalla tabella.

Le altre etichette, i permessi e gli altri metadati di una tabella gestita non si toccano: la tabella
resta la stessa, cambiano solo il contenuto, lo schema come detto sopra, la descrizione, la scadenza
delle partizioni e il contrassegno.

### La vista d'origine

Si copia solo ciò che sta nel repository: la vista d'origine deve essere pubblicata nel dataset
personalizzato **uguale al suo file e gestita**, cioè con il contrassegno della spec 07 che
corrisponde. Altrimenti la tabella è **rifiutata**, con un motivo che dice che cosa non va (non
pubblicata, diversa dal file, senza contrassegno, modificata a mano) e rimanda a `views diff` e
`views deploy`. La copia legge la vista pubblicata con tutte le sue colonne: quali colonne, e quindi
quali dati personali, finiscono nella tabella lo decide il SQL della vista.

### Controllo: `pynteracta-dtm tables check [NOMI…]`

Controlla le dichiarazioni di `tables/`, tutte o quelle nominate, senza scrivere e senza costi:
controllo locale della dichiarazione e del file della vista d'origine, poi la prova a secco della
copia con il tetto effettivo. Per ogni tabella l'esito è **valida** o **non valida**, con il motivo,
più gli avvisi: stima oltre il tetto, tetto della dichiarazione ignorato, colonne della vista
cambiate rispetto alla tabella esistente. Gli avvisi non cambiano l'esito.

Non valuta ciò che riguarda lo stato pubblicato e la protezione (contrassegno della tabella, vista
d'origine uguale al file): quello lo mostra il piano di `tables materialize --dry-run`.

Esce con 0 se tutte le dichiarazioni controllate sono valide, con **7** se almeno una non lo è; in
tutti e due i casi le riporta tutte. Un nome senza dichiarazione fa uscire con 2 prima di ogni
richiesta di rete; un errore di BigQuery o di rete diverso dal rifiuto della prova a secco fa uscire
con 5, senza esito parziale. `tables/` mancante o vuota: niente da controllare, 0.

### Materializzazione: `pynteracta-dtm tables materialize [NOMI…] [--dry-run] [--yes]`

Senza nomi considera tutte le dichiarazioni di `tables/`, con dei nomi solo quelle. Il lavoro ha tre
passi: piano, conferma, scrittura.

#### 1. Il piano

Il piano si fa per intero prima di ogni scrittura, con sole letture di metadati e prove a secco. Per
ogni tabella dice che cosa accadrà:

- **da creare**: il nome è libero; si crea la tabella e la si riempie;
- **da aggiornare**: la tabella è gestita; nel modo `replace` se ne sostituisce il contenuto, nel
  modo `history` si scrive il giorno indicato nel piano;
- **non valida**: la dichiarazione non passa il controllo di `tables check`, con il motivo;
- **rifiutata**: conflitto, modo o colonna data cambiati, vista d'origine non uguale al file o non
  gestita, colonne tolte o con il tipo cambiato in uno storico; con il motivo;
- **oltre il tetto**: la stima della prova a secco supera il tetto effettivo.

Per ogni tabella il piano mostra anche origine, modo, il giorno che si scriverà (storico), la stima
dei byte e il tetto, le colonne cambiate rispetto alla tabella esistente, i cambiamenti di
descrizione, scadenza e origine, e gli avvisi. Non mostra righe di dati.

**Tutto o niente prima di scrivere.** Se anche una sola tabella considerata è non valida, rifiutata
od oltre il tetto, il comando mostra il piano con tutti i problemi ed esce senza scrivere nulla: con
7 se almeno una è non valida, altrimenti con 9 se almeno una è rifiutata, altrimenti con 6. Per
materializzare le altre si danno i loro nomi.

#### 2. La conferma

Come `views deploy` (spec 07): il comando mostra il piano e chiede **una sola** conferma; senza
risposta esplicita vale no, e un no esce con 1 senza scrivere.

- `--yes` salta la domanda, non i controlli né i rifiuti: è il modo d'uso dei timer.
- `--dry-run` mostra il piano e finisce lì, senza chiedere e senza scrivere: esce con 0 se il piano si
  può eseguire, con 6, 7 o 9 altrimenti. Insieme a `--yes` è un errore d'uso (2).
- Senza un terminale interattivo, o con `--output json`, senza `--yes` né `--dry-run` il comando esce
  con 2 prima di ogni richiesta di rete.
- Se non c'è nessuna dichiarazione il comando lo dice, non chiede nulla ed esce con 0.

#### 3. La scrittura

Le tabelle si scrivono una alla volta, in ordine di nome. La copia è generata dallo strumento a
partire dalla dichiarazione: legge tutte le colonne della vista d'origine pubblicata e, nello storico,
aggiunge la colonna data. Nessun SQL scritto da altri viene eseguito come scrittura (RNF-004). Ogni
job porta il tetto effettivo ai byte (RNF-006).

- **Creare** non sovrascrive mai: se nel frattempo è comparso un oggetto con quel nome, la scrittura è
  rifiutata (9).
- Se dopo il piano la tabella ha perso il contrassegno, ha cambiato modo, o la vista d'origine non è
  più quella controllata, la scrittura è rifiutata (9) e il comando si ferma.
- Il giorno dello storico è quello mostrato nel piano, anche se la conferma arriva dopo la
  mezzanotte.

**Nessun ritentativo.** Ogni richiesta di scrittura si invia una volta sola (RNF-005). Se una non
riesce il comando si ferma: non prova le tabelle successive, che risultano **non tentate**, e non
torna indietro su quelle già scritte. Si distinguono:

- **fallita**: BigQuery ha rifiutato la scrittura o il job è finito con un errore, quindi i dati della
  tabella non sono cambiati; esce con 5, o con 6 se BigQuery ha fermato il job per il tetto ai byte;
- **incerta**: la risposta non è arrivata, o BigQuery ha dato un errore che non dice se la scrittura
  è avvenuta. Il comando rilegge una volta lo stato del job, riporta che cosa trova (riuscito, fallito,
  ancora in corso, oppure non si sa) e si ferma comunque; esce con 10.

Rilanciare il comando dopo un errore non duplica dati: nel modo `replace` la tabella si sostituisce
di nuovo, nel modo `history` si riscrive di nuovo il solo giorno corrente.

Il resoconto finale dà per ogni tabella l'esito: creata, aggiornata, non valida, rifiutata, oltre il
tetto, fallita, incerta (con ciò che ha trovato la rilettura) o non tentata; per quelle scritte, il
giorno (storico), le righe scritte, i byte fatturati e l'identificativo del job.

### Codici di uscita

| Codice | `tables check` | `tables materialize` |
|---|---|---|
| 0 | tutte valide, o niente da controllare | materializzazione riuscita, niente da fare, o piano eseguibile con `--dry-run` |
| 1 | errore generico | conferma negata o interrotta, o errore generico |
| 2 | nome senza dichiarazione | nome senza dichiarazione, `--yes` con `--dry-run`, conferma impossibile |
| 3 | profilo incompleto o repository dei contenuti assente | come `check` |
| 4 | sessione Google assente, scaduta o revocata | come `check` |
| 5 | errore di BigQuery o di rete | errore di BigQuery o di rete nelle letture, o scrittura fallita con certezza |
| 6 | — | stima oltre il tetto prima di scrivere, o job fermato da BigQuery per il tetto |
| 7 | almeno una dichiarazione non valida | almeno una dichiarazione non valida nel piano |
| 9 | — | tabella rifiutata per proteggere ciò che c'è |
| 10 | — | scrittura dall'esito incerto |

Non servono codici nuovi. Se dopo l'inizio delle scritture ne valgono più d'uno, prevale il primo in
quest'ordine: 10, 5, 6, 9. Un errore di sessione durante una scrittura che BigQuery non ha eseguito
esce con 4, con il resoconto. Da quando comincia la prima scrittura il resoconto esce sempre,
qualunque sia il codice.

### Output

`--output table|json`, come i comandi `views`, senza `--export`. Con `--output json` lo standard
output contiene solo un oggetto JSON con l'elenco delle tabelle in ordine di nome: per `check` nome,
esito, motivo e avvisi; per `materialize` nome, origine, modo, azione prevista, giorno, stima, tetto,
colonne cambiate, cambiamenti dei metadati, esito, motivo, righe, byte fatturati, identificativo del
job e avvisi (con `--dry-run` gli esiti mancano). Domanda, avvisi e log vanno sullo standard error. Le
informazioni non dipendono mai dal solo colore.

### Log

Sullo standard error, al livello scelto. Ogni scrittura lascia un evento con dataset, tabella,
azione, giorno, esito, identificativo del job, righe e byte; il piano e la fine lasciano i
conteggi. Mai il contenuto delle righe, il testo SQL, le descrizioni, i motivi di BigQuery, i token o
le email (RNF-001, RNF-007).

### Dalla libreria

Da Python, su un profilo risolto, si possono leggere e controllare le dichiarazioni, ottenere il
piano senza scrivere ed eseguire un piano ottenuto (RF-014). Dichiarazioni, esiti del controllo,
piano e resoconto sono tipizzati, con i campi descritti sopra. La libreria non chiede conferme, non
scrive sullo standard output e non legge lo standard input. Eseguire un piano con tabelle non valide,
rifiutate od oltre il tetto è un errore, prima di ogni scrittura. Quando la scrittura si interrompe,
l'errore che sale al chiamante porta il resoconto di ciò che è stato fatto, e quello di un esito
incerto si distingue dagli altri.

### `content init`

Crea anche la cartella `tables/`, con le stesse regole delle altre voci: se esiste la lascia com'è e
la elenca come saltata; se `tables` esiste ma non è una cartella esce con 3. La traccia `AGENTS.md`
ha una sezione in più sulle tabelle materializzate (quali viste copiare, quanto conservare lo
storico, chi approva il piano). Una cartella già preparata con la spec 06 ottiene `tables/`
rilanciando `content init`.

### Documentazione

In inglese, con valori finti e riconoscibili (RNF-003):

- `guide`: formato delle dichiarazioni, `tables check`, `tables materialize`, i due modi, il
  contrassegno e i rifiuti, l'uso di `--yes` da parte dell'agente solo dopo il sì della persona, il
  rilancio dopo un errore e il divieto di rilanciare da sé dopo un'uscita 10;
- `docs/tables.md` (pagina nuova, nella navigazione del sito): dichiarazioni, modi, conservazione,
  permessi necessari, uso dai timer, codici di uscita, che cosa si conserva di una tabella aggiornata;
- `docs/api/`: la pagina della libreria per le tabelle;
- `docs/index.md`, `README.md`, `docs/views.md` (`content init`) e la traccia di `AGENTS.md`: dove
  elencano i comandi o le cartelle del repository;
- `CONTRIBUTING.md`: che cosa crea ed elimina il test di integrazione che scrive.

## Criteri di accettazione

In tutti i criteri BigQuery è simulato, salvo dove è scritto altrimenti.

| Id | Criterio | Requisiti |
|---|---|---|
| 08-C01 | Con una dichiarazione `replace` valida, vista d'origine uguale al file e gestita e nome libero, `tables materialize --yes` crea la tabella nel dataset personalizzato con la descrizione dichiarata e il contrassegno, la riempie con un job che legge la vista d'origine pubblicata e porta il tetto effettivo; l'esito è "creata" ed esce con 0. | RF-021, RNF-004, RNF-006 |
| 08-C02 | Con una tabella `replace` gestita, un nuovo `tables materialize --yes` ne sostituisce per intero il contenuto in un'unica operazione, senza eliminarla né ricrearla; le etichette di altri restano; se la vista ha cambiato colonne la tabella prende il nuovo schema e il piano lo segnala; l'esito è "aggiornata". | RF-021, RNF-004 |
| 08-C03 | Con una dichiarazione `history`, la prima esecuzione crea la tabella partizionata per giorno sulla colonna `snapshot_date` (o su `date_column` se dichiarata) e scrive le righe con la data del giorno corrente nel fuso dichiarato; con l'orologio simulato alle 23:30 UTC e `timezone = "Europe/Rome"` il giorno è quello successivo, senza `timezone` è quello UTC. | RF-021 |
| 08-C04 | Con uno storico che ha già i giorni D-1 e D, un nuovo lancio nel giorno D sostituisce la sola partizione D: le righe di D non risultano duplicate e quelle di D-1 non cambiano; nel giorno D+1 si aggiunge la partizione D+1. Non esiste un'opzione per scrivere un altro giorno. | RF-021, RNF-005 |
| 08-C05 | In uno storico, se la vista aggiunge una colonna la tabella la aggiunge e il piano avvisa; se ne toglie una o ne cambia il tipo (anche annidata) la tabella è rifiutata ed esce con 9 senza scrivere; un diverso ordine o le sole maiuscole non contano. | RF-021, RNF-004 |
| 08-C06 | Con `retention_days = 30`, la tabella creata ha la scadenza delle partizioni a 30 giorni; cambiandolo in 60 il piano mostra il cambiamento e la scadenza diventa 60; togliendolo la scadenza si toglie; nessuna richiesta di eliminazione parte dallo strumento. | RF-021, RNF-004 |
| 08-C07 | Ognuna di queste dichiarazioni è non valida, con un motivo che nomina la causa, in `tables check` (7) e in `tables materialize` (7, senza scritture): TOML illeggibile, `source` o `mode` mancanti, chiave sconosciuta, `mode` sconosciuto, fuso inesistente, intero non positivo, chiave dello storico con `replace`, `source` senza file in `views/`, file della vista non valido, nome uguale a un file di `views/`, `date_column` già restituita dalla vista, prova a secco rifiutata. Le dichiarazioni valide dello stesso giro risultano valide. | RF-021, RF-015 |
| 08-C08 | Se il nome dichiarato è occupato da una tabella senza contrassegno, da una vista o da un altro oggetto, `tables materialize --yes` esce con 9 senza scrivere e il motivo dice che c'è un conflitto; non esiste un'opzione che lo superi. | RF-021, RNF-004 |
| 08-C09 | Con una tabella gestita il cui modo, o la cui colonna data, è diverso dalla dichiarazione, `tables materialize --yes` esce con 9 senza scrivere; con `source`, `description` o `timezone` cambiati procede, il piano mostra i cambiamenti, la descrizione si aggiorna e, se la dichiarazione non ne ha, si toglie. | RF-021, RNF-004 |
| 08-C10 | Se la vista d'origine non è pubblicata, è diversa dal suo file, è senza contrassegno o è modificata a mano, la tabella è rifiutata (9, nessuna scrittura) e il motivo cita `views diff` e `views deploy`. | RF-021, RNF-004 |
| 08-C11 | Con una stima oltre il tetto effettivo `tables check` dà un avviso ed esce con 0 se il resto è valido, mentre `tables materialize` esce con 6 senza scrivere; un `max_bytes_billed` dichiarato più basso del profilo diventa il tetto del job; uno più alto è ignorato con un avviso; se BigQuery ferma il job per il tetto l'esito è "fallita" ed esce con 6. | RNF-006, RF-023 |
| 08-C12 | Con più tabelle di cui una non valida, una rifiutata od oltre il tetto, il comando mostra tutti i problemi ed esce senza scritture con 7 se ce n'è una non valida, altrimenti 9, altrimenti 6; dando i nomi delle sole tabelle a posto, le materializza. | RF-021, RF-023 |
| 08-C13 | In un terminale interattivo il comando mostra il piano e chiede una sola conferma: con un sì scrive, con un no, un invio a vuoto o un'interruzione esce con 1 senza scrivere. Senza terminale, o con `--output json`, senza `--yes` né `--dry-run` esce con 2 prima di ogni richiesta di rete. `--dry-run` mostra lo stesso piano senza scrivere ed esce con 0, 6, 7 o 9; con `--yes` esce con 2. Senza dichiarazioni esce con 0 senza chiedere. | RF-021, RF-023 |
| 08-C14 | Se su più tabelle BigQuery rifiuta la scrittura della seconda, la richiesta parte una volta sola, la terza non è tentata, la prima resta scritta e il comando esce con 5; il resoconto dice creata o aggiornata, fallita, non tentata; un nuovo lancio non duplica le righe della prima. | RF-021, RNF-005 |
| 08-C15 | Se la risposta a una scrittura non arriva, o BigQuery dà un errore del server, la richiesta parte una volta sola; il comando rilegge una volta lo stato del job e riporta l'esito "incerta" con ciò che trova (riuscito, fallito, in corso o non si sa, anche quando la rilettura non riesce); non tenta altre tabelle ed esce con 10. | RF-023, RNF-005 |
| 08-C16 | Se dopo il piano compare un oggetto con il nome di una tabella da creare, o la tabella perde il contrassegno o cambia modo, o la vista d'origine cambia, quel contenuto non è sovrascritto, il comando si ferma con il resoconto ed esce con 9. Il giorno scritto dallo storico è quello del piano anche se la conferma arriva il giorno dopo. | RF-021, RNF-004 |
| 08-C17 | In ogni caso provato, le sole scritture ricevute dal client BigQuery simulato sono creazioni e aggiornamenti di metadati di tabelle dichiarate del dataset personalizzato e job di copia generati dallo strumento verso quelle tabelle, ognuno con il tetto ai byte; nessuna eliminazione, nessuna scrittura nel dataset di lettura, nessuna scrittura su viste o su tabelle senza dichiarazione. `tables check` e `tables materialize --dry-run` non inviano scritture. | RNF-004, RNF-006 |
| 08-C18 | Con log al livello `DEBUG`, nello standard error prodotto dai log non compaiono valori delle righe, SQL, descrizioni, motivi di BigQuery, token ed email, né in caso di successo né di errore; per ogni scrittura compaiono dataset, tabella, azione, esito, identificativo del job, righe e byte. | RNF-001, RNF-007 |
| 08-C19 | Con `--output json` lo standard output di `tables check` e di `tables materialize` è un solo oggetto JSON con le tabelle in ordine di nome e i campi descritti, anche quando la scrittura si interrompe dopo la prima tabella. | RF-013, RF-023 |
| 08-C20 | Da Python si leggono e controllano le dichiarazioni, si ottiene il piano senza scritture e lo si esegue, con gli stessi esiti della CLI e senza usare standard output e input; eseguire un piano con tabelle non valide, rifiutate od oltre il tetto solleva un'eccezione del pacchetto prima di ogni scrittura; un'interruzione solleva un'eccezione che porta il resoconto, e quella dell'esito incerto è distinta. | RF-014, RNF-005 |
| 08-C21 | Senza `project`, `custom_dataset` o `content_dir` i due comandi escono con 3 prima di ogni richiesta; con sessione assente escono con 4; con un errore di BigQuery durante il controllo o il piano escono con 5 senza scrivere; un nome senza dichiarazione esce con 2; se BigQuery nega la scrittura il messaggio dice quale permesso serve sul dataset personalizzato. | RF-001, RF-023 |
| 08-C22 | `content init` crea `tables/` in una cartella nuova e in una preparata prima di questa spec, senza toccare ciò che esiste, la elenca come saltata se c'è già ed esce con 3 se `tables` non è una cartella; la traccia `AGENTS.md` ha la sezione sulle tabelle. | RF-015, RF-024 |
| 08-C23 | La guida e `docs/tables.md` descrivono dichiarazioni, modi, conservazione, `tables check`, `tables materialize`, le opzioni e i codici di uscita; la guida dice quando un agente può usare `--yes`; `docs/tables.md` è nella navigazione; `mkdocs build --strict` riesce. | RF-024 |
| 08-C24 | I test normali di questa spec non chiamano BigQuery, Google né Interacta; nomi, dataset, colonne e descrizioni in test, esempi, guida e documentazione sono finti. Il test di integrazione che scrive è escluso dal giro normale e si salta se manca la sua variabile d'ambiente. | RNF-003, RNF-009 |

## Casi limite

- `tables/` mancante o vuota → niente da controllare o da materializzare, 0 → 08-C13.
- File in `tables/` che non finiscono in `.toml`, sottocartelle → ignorati → 08-C07.
- Due dichiarazioni con la stessa origine → ammesse, sono tabelle distinte → 08-C01.
- Dichiarazione eliminata dal repository → la tabella resta e non si tocca → 08-C17.
- Vista d'origine che restituisce zero righe → `replace`: tabella vuota; `history`: partizione del
  giorno vuota (le righe di un lancio precedente nello stesso giorno spariscono) → 08-C02, 08-C04.
- Vista d'origine pubblicata ma rotta dopo la ricostruzione del datamart → la prova a secco è
  rifiutata: non valida, 7 → 08-C07.
- Esecuzione a cavallo della mezzanotte → vale il giorno del piano → 08-C16.
- Cambio dell'ora legale → il giorno si calcola sul fuso IANA, non su uno scarto fisso → 08-C03.
- Cambio di `timezone` su uno storico esistente → ammesso; può far riscrivere o saltare un giorno al
  passaggio, e il piano mostra il giorno → 08-C09.
- Cambio di `source` su uno storico → ammesso se lo schema è compatibile, altrimenti rifiuto per le
  colonne → 08-C05, 08-C09.
- Tabella gestita a cui qualcuno ha aggiunto a mano altre etichette o permessi → si conservano →
  08-C02.
- Colonna della vista con lo stesso nome di `date_column` ma maiuscole diverse → non valida → 08-C07.
- Due `tables materialize` in contemporanea sulla stessa tabella → ognuno sostituisce per intero
  tabella o giorno: vince l'ultimo, senza duplicati → 08-C04.
- Sessione scaduta tra il piano e la scrittura → 4, con il resoconto → 08-C21.
- Interruzione da tastiera durante una scrittura → nessun'altra scrittura; quella in corso è
  incerta: rilettura del job, resoconto e uscita 10 → 08-C15.

## Dati personali e segreti

Questa è la prima funzione che copia **righe** su BigQuery. Le tabelle materializzate contengono le
colonne che la vista d'origine restituisce, compresi eventuali dati personali; nel modo `history` le
conservano nel tempo. Quali dati copiare lo decide il SQL della vista, sotto revisione nel
repository; per quanto tenerli lo decide la dichiarazione con `retention_days` (PRD §6). Senza
`retention_days` lo storico non scade, salvo la scadenza predefinita delle partizioni del dataset,
che è una regola dell'ente: la documentazione e la traccia `AGENTS.md` lo dicono, e invitano a
dichiarare una conservazione quando la vista contiene dati personali.

Le righe non passano dalla macchina che lancia il comando: la copia avviene dentro BigQuery. Lo
strumento non mostra righe nel piano, nel resoconto, nel JSON o nei log; mostra conteggi, byte e
identificativi dei job (RNF-007). `hidden_columns` non si applica, perché nessuna riga viene mostrata.
I motivi dati da BigQuery possono citare valori: vanno a chi ha lanciato il comando, mai nei log.

Lo strumento non conserva nulla in locale: piano e resoconto vivono quanto il comando. Chi può
leggere il dataset personalizzato può leggere le tabelle materializzate: i permessi li gestisce
l'ente (fuori ambito, PRD §7).

Il test di integrazione usa dati finti generati nella query di prova, non legge dati del datamart e
non stampa nomi o identificativi reali (RNF-003).

## Requisiti nuovi

Nessun requisito con un id nuovo. Con il task di chiusura:

- RF-021 si conferma e si precisa: dichiarazioni in `tables/<nome>.toml` e loro chiavi, origine solo
  da viste del repository pubblicate uguali al file e gestite, i due modi (sostituzione in un'unica
  operazione; storico partizionato sulla colonna data, giorno corrente nel fuso dichiarato, riscrittura
  della sola partizione del giorno), conservazione con `retention_days`, contrassegno senza adozione,
  piano, conferma unica, `--yes`, `--dry-run`, tutto o niente prima di scrivere, stop al primo
  errore, rilettura del job dopo un esito incerto, e il comando `tables check`;
- RF-015 si precisa: il repository dei contenuti ha `tables/`, che `content init` crea;
- RF-024 si precisa: la guida descrive le tabelle e la conferma della persona;
- RF-023d e RF-023e si precisano: 7 vale anche per `tables check` e `tables materialize`, 9 e 10
  anche per `tables materialize`; RF-023c: il 6 vale anche per `tables materialize`;
- RNF-004 si precisa, senza allentarlo: una tabella è gestita se porta il contrassegno dello
  strumento; un nome occupato da altro non si scrive mai; la scadenza delle partizioni dichiarata
  con `retention_days` è una regola dell'ente applicata da BigQuery, non un'eliminazione decisa dallo
  strumento, che non elimina mai tabelle o partizioni;
- RNF-005 si conferma per la materializzazione: rilanciare non duplica dati;
- RNF-009 si precisa: il test di integrazione che scrive crea anche tabelle di prova, con lo stesso
  prefisso riservato, ed elimina solo ciò che ha creato in quella esecuzione;
- PRD §6 si conferma per i dati scritti su BigQuery.

## Fuori ambito

- `export run` (RF-022): spec separata, perché non scrive su BigQuery.
- Eliminare tabelle o partizioni, anche quando la dichiarazione sparisce; ricreare una tabella per
  cambiarne il modo o la colonna data.
- Adottare una tabella esistente creata con altri strumenti.
- Scrivere un giorno diverso da quello corrente, o recuperare giorni saltati.
- Origini diverse dalle viste del repository (viste del dataset di lettura, tabelle, viste senza
  file): per fotografare una vista di lettura si scrive una vista personalizzata che la legge.
- Colonne escluse o trasformate dalla dichiarazione: le colonne le sceglie la vista.
- Clustering, filtro obbligatorio sulla partizione, scadenza della tabella intera, permessi,
  descrizioni delle colonne e altre etichette.
- Pianificazione: i comandi li lancia il timer del server (PRD §7).

## Decisioni

| Decisione | Alternative scartate | Motivo |
|---|---|---|
| Una dichiarazione TOML per tabella in `tables/`, nome del file = nome della tabella | Un solo `tables.toml`; chiave nell'intestazione della vista | Come `views/`; un conflitto di merge tocca una sola tabella; il formato delle viste resta chiuso |
| Origine solo da viste del repository | Anche il dataset di lettura; ogni vista del personalizzato | Le colonne copiate, e i dati personali, le decide un file sotto revisione |
| Vista d'origine uguale al file e gestita, altrimenti rifiuto | Avviso; nessun controllo | Si copia ciò che sta nel repository |
| Storico: colonna data aggiunta e partizione per giorno su di essa | Partizione per tempo di caricamento; colonna senza partizione | La data si vede in query ed export; riscrivere il giorno è sostituire una partizione, senza SQL di scrittura |
| `date_column` dichiarabile, predefinito `snapshot_date` | Nome fisso | Evita collisioni con colonne della vista |
| Giorno corrente nel fuso dichiarato, predefinito UTC; nessun `--date` | Fuso del sistema; `--date` | Lo stesso repository dà lo stesso giorno ovunque; un giorno passato avrebbe i dati di oggi |
| Contrassegno sulla tabella, nessuna adozione | `--adopt`; la dichiarazione basta | Sostituire il contenuto di una tabella altrui cancella dati che lo strumento non ha scritto |
| Cambio di modo o colonna data rifiutato; origine, descrizione, fuso e conservazione ammessi | Ogni cambio rifiutato; ogni cambio ammesso | Il primo richiederebbe di eliminare la tabella; gli altri si applicano sul posto |
| `replace` prende il nuovo schema; `history` accetta solo colonne aggiunte | Ogni cambiamento rifiutato; tolte ammesse | Una copia sostituita non perde nulla; lo storico non si adatta senza perdere dati |
| Conservazione con `retention_days` facoltativo, come scadenza delle partizioni | Obbligatorio; fuori dallo strumento | Scelta del maintainer: la regola sta nel repository quando l'ente la vuole; la cancellazione è di BigQuery su regola dichiarata |
| Descrizione e conservazione si aggiornano sul posto, nel piano | Solo alla creazione | Dichiarazione e tabella non divergono |
| Tetto: profilo, la dichiarazione può solo abbassarlo | Solo profilo; dichiarazione libera | Come l'ADR 0001: chi scrive il repository, anche un agente, non decide la spesa |
| Piano, una conferma, `--yes`, `--dry-run`, come `views deploy` | Conferma solo per le novità; nessuna conferma | Un solo modello di scrittura per tutto lo strumento; i timer usano `--yes` |
| Tutto o niente prima di scrivere; stop al primo errore | Proseguire sulle altre tabelle | Come `views deploy`: dopo un errore non capito non si scrive altro; il timer può lanciare le tabelle una per volta |
| Esito incerto: una rilettura del job, poi 10 | Proseguire se riuscito; nessuna rilettura | RNF-005; rilanciare a mano non duplica |
| `tables check` separato, solo validità | Solo `--dry-run` | Scelta del maintainer: un controllo senza costi, analogo a `views check`, utile all'agente e prima del timer |
| Nessun codice di uscita nuovo | Codice per "oltre il tetto" o per le tabelle | 6, 7, 9 e 10 coprono già i casi |
| `content init` crea `tables/` | Cartella creata a mano | Il repository nasce completo; la traccia guida l'ente |
| Il test di integrazione che scrive prova anche le tabelle | Solo test simulati | La partizione del giorno e la sostituzione si dimostrano davvero solo su BigQuery |

## Verifica manuale

Nessuna obbligatoria: tutti i criteri si dimostrano con BigQuery simulato.

Il test di integrazione facoltativo che scrive (spec 07, RNF-009), lanciato dal maintainer con la sua
variabile dedicata, si estende alle tabelle: crea nel dataset personalizzato una vista e tabelle di
prova con il prefisso riservato e un nome casuale, su dati finti generati nella query, senza leggere
il datamart; se un nome esiste già si ferma. Prova:

- creazione e sostituzione nel modo `replace`;
- storico: creazione, rilancio nello stesso giorno senza righe duplicate, scadenza delle partizioni
  impostata;
- il rifiuto di una tabella senza contrassegno con il nome dichiarato;
- se la sostituzione del contenuto conserva descrizione, etichette altrui e permessi della tabella.

Alla fine, anche in caso di errore, elimina solo ciò che ha creato in quella esecuzione e dice se
qualcosa è rimasto. Gli esiti si annotano in `tasks.md`.

## Domande aperte

Nessuna.
