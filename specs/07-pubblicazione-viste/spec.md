# 07 – Pubblicazione delle viste: `views deploy`

Stato: approvata
Branch: `spec_07_pubblicazione_viste`
Requisiti del PRD: RF-019, RF-020; toccati RF-013 (output), RF-014 (libreria), RF-017 (`check`),
RF-018 (`diff`), RF-023 (codici di uscita 9 e 10), RF-024 (guida), RNF-001, RNF-003, RNF-004,
RNF-005, RNF-006, RNF-007, RNF-009
Dipende da: spec 06 (chiusa): repository dei contenuti, formato dei file, regola dei testi uguali,
controllo, dipendenze e confronto delle viste; spec 03 (chiusa): credenziali, client BigQuery e
codici di uscita 4 e 5; spec 05 (chiusa): prova a secco con tetto ai byte

## Scopo

Chi tiene le viste personalizzate come file le pubblica nel dataset personalizzato con un comando,
nell'ordine giusto, dopo aver visto che cosa cambia e averlo confermato. Lo strumento riconosce in
seguito ciò che ha pubblicato e non sovrascrive per sbaglio il lavoro fatto a mano da altri. È la
prima funzione del progetto che scrive su BigQuery.

## Comportamento attuale

Nessun comando scrive su BigQuery: `views pull` importa, `views check` prova e `views diff`
confronta. La guida, il sito e il README dicono che la pubblicazione la fa una persona, per esempio
dalla console. In particolare:

- `views check` non segnala che una vista cambia nomi o tipi delle colonne rispetto a quella
  pubblicata, e dà per valida una vista con colonne senza nome, come `SELECT COUNT(*)`;
- `views check` prova ogni vista contro quelle pubblicate: se A usa B e cambiano tutti e due i file,
  A può risultare non valida finché la nuova B non è pubblicata;
- `views diff` non distingue se è cambiato il file o la vista pubblicata.

Cambia: il comando nuovo `views deploy`; in `views check`, gli avvisi sulle colonne e il rifiuto di
quelle senza nome; in `views diff`, un'informazione in più. Tutto il resto di `pull`, `check` e
`diff`, compresi esiti e codici di uscita, resta uguale.

## Comportamento

### Chi la usa

- **Operatore**: pubblica le viste dopo aver letto il piano e confermato.
- **Agente di programmazione assistita**: prepara i file, li controlla, mostra alla persona il piano
  con `views deploy --dry-run`, e usa `--yes` solo dopo il sì della persona.
- **Timer o script**: può usare `--yes`; i rifiuti a protezione di ciò che è pubblicato valgono lo
  stesso, e il codice di uscita dice com'è andata.
- **Sviluppatore di automazioni**: chiama le stesse funzioni da Python.

Serve un account che possa creare e aggiornare viste nel dataset personalizzato: i permessi li decide
BigQuery e lo strumento non li aggira.

### Il contrassegno

Ogni vista pubblicata da `views deploy` porta un'etichetta BigQuery propria dello strumento, il cui
valore è un'**impronta** del SQL e della descrizione pubblicati. L'impronta si calcola secondo la
regola dei testi uguali (spec 06), quindi non cambia per a capo e spazi a fine riga. Non permette di
risalire al SQL. Rispetto al contrassegno una vista standard pubblicata è:

- **gestita**: il contrassegno c'è e l'impronta corrisponde a ciò che è pubblicato;
- **modificata a mano**: il contrassegno c'è, ma l'impronta non corrisponde;
- **senza contrassegno**: pubblicata dalla console o con altri strumenti.

RNF-004 vieta di toccare le viste non gestite. Con questa spec lo strumento scrive su una vista
pubblicata solo se ha il file e, inoltre, è gestita, oppure è uguale al file, oppure è indicata per
nome con `--adopt` o `--force`. Le viste pubblicate senza file non si toccano mai.

### Il comando

`pynteracta-dtm views deploy [NOMI…] [--dry-run] [--yes] [--adopt] [--force]`

Senza nomi considera tutti i file di `views/`, con dei nomi solo quelli. Il lavoro ha quattro passi:
piano, conferma, pubblicazione, controllo delle viste a valle.

### 1. Il piano

Il piano si fa per intero prima di ogni scrittura, con sole letture di metadati e prove a secco. Per
ogni vista considerata dice che cosa accadrà:

- **da creare**: la vista non è pubblicata;
- **da sostituire**: è pubblicata e diversa dal file, e si può sostituire;
- **da contrassegnare**: è uguale al file, ma il contrassegno manca o non corrisponde; si scrive solo
  il contrassegno;
- **invariata**: è uguale al file e gestita; non si scrive nulla;
- **non valida**: non passa il controllo, con il passo e il motivo, come in `views check`;
- **rifiutata**: la pubblicazione toccherebbe qualcosa da proteggere, con il motivo.

Una vista è rifiutata quando:

- il suo nome è quello di una tabella, di una vista materializzata, di una vista in SQL legacy o di un
  altro oggetto che non è una vista standard (**conflitto**): nessuna opzione lo supera;
- è **senza contrassegno** e diversa dal file, salvo `--adopt`;
- è **modificata a mano** e diversa dal file, salvo `--force`; il messaggio suggerisce `views diff` e
  `views pull`.

`--adopt` e `--force` valgono solo per le viste nominate: senza nomi sono un errore d'uso (2). Ognuna
supera solo il proprio caso; si possono dare insieme.

Ogni vista da creare o sostituire passa dagli stessi controlli di `views check`: controllo locale,
cicli di dipendenze e prova a secco con il tetto ai byte. Una stima oltre il tetto resta un avviso.

**Ordine.** Le viste si pubblicano dopo quelle da cui dipendono, direttamente o tramite altre, anche
quando la catena passa da viste pubblicate senza file o da viste non nominate. A parità si segue
l'ordine di nome.

**Prova rinviata.** Se una vista dipende, anche tramite altre, da una vista che questo stesso piano
crea o sostituisce, il rifiuto della prova a secco non la rende non valida: il piano la segna **da
riprovare**, con il motivo dato da BigQuery. Ciò non vale per i rifiuti del controllo locale e per i
cicli.

**Dipendenze non nominate.** Con dei nomi si pubblicano solo quelle viste. Se una di loro dipende da
una vista che non è nel piano:

- il cui file è diverso dalla pubblicata: avviso, e si prosegue con la pubblicata;
- che non è pubblicata: la vista nominata non è valida e il motivo nomina la dipendenza.

**Colonne che cambiano.** Per ogni vista da sostituire il piano elenca le colonne tolte, quelle
aggiunte e quelle con il tipo cambiato, rispetto allo schema che BigQuery riporta per la vista
pubblicata. Una rinomina appare come una colonna tolta e una aggiunta. Il confronto comprende le
colonne annidate, non distingue le maiuscole e ignora l'ordine. È un avviso: non blocca. Per una vista
da riprovare, di cui non si conosce ancora lo schema, il piano lo dice e l'elenco arriva nel resoconto
finale.

**Viste a valle.** Il piano nomina le viste standard pubblicate che dipendono, anche tramite altre, da
una vista da sostituire e che il piano non crea o sostituisce: potrebbero smettere di funzionare. Se
il SQL di una vista pubblicata non si può analizzare, un avviso dice che non si sa se dipende da
quelle.

**Tutto o niente prima di scrivere.** Se anche una sola vista considerata è non valida o rifiutata, il
comando mostra il piano con tutti i problemi ed esce senza scrivere nulla: con 7 se almeno una è non
valida, altrimenti con 9. Per pubblicare le altre si danno i loro nomi.

### 2. La conferma

Il comando mostra il piano: l'ordine, che cosa accade a ogni vista, la differenza riga per riga di SQL
e descrizione (dal pubblicato al file, come in `views diff`; per una vista da creare, il testo
intero), le colonne che cambiano, le viste a valle e gli avvisi. Poi chiede **una sola** conferma per
tutto il piano; senza risposta esplicita vale no. Un no esce con 1 e non scrive nulla.

- `--yes` salta la domanda, non i controlli né i rifiuti.
- `--dry-run` mostra il piano e finisce lì, senza chiedere e senza scrivere: esce con 0 se il piano
  si può pubblicare, con 7 o 9 altrimenti. Insieme a `--yes` è un errore d'uso (2).
- Senza un terminale interattivo, o con `--output json`, la domanda non si può fare: senza `--yes` o
  `--dry-run` il comando esce con 2 prima di ogni richiesta di rete.
- Se tutte le viste sono invariate, o non c'è nessun file, il comando lo dice, non chiede nulla ed
  esce con 0.

### 3. La pubblicazione

Si scrivono nell'ordine del piano le viste da creare, da sostituire e da contrassegnare. Si pubblica
il contenuto letto per fare il piano, cioè quello mostrato: i file non si rileggono.

Prima del turno di una vista che dipende da una creata o sostituita in questa esecuzione, la sua prova
a secco si ripete. Se BigQuery la rifiuta, la vista non si pubblica, il comando si ferma ed esce con 7.

- **Creare** non sovrascrive mai: se nel frattempo è comparso un oggetto con quel nome, la scrittura è
  rifiutata.
- **Sostituire** aggiorna la vista sul posto, senza eliminarla e ricrearla, così conserva i permessi e
  le autorizzazioni sui dataset di origine. Cambiano solo SQL, descrizione e contrassegno; le altre
  etichette, la scadenza e gli altri metadati non si inviano. Una descrizione che il file non ha si
  toglie dalla vista.
- **Contrassegnare** cambia solo l'etichetta dello strumento.
- Se la vista pubblicata è cambiata dopo il piano, la scrittura è rifiutata: il comando si ferma ed
  esce con 9, e la versione altrui resta.

Il SQL pubblicato è l'interrogazione del file, senza l'intestazione e senza il `;` finale.

**Nessun ritentativo.** Ogni scrittura si invia una volta sola (RNF-005). Se una non riesce il comando
si ferma: non prova le viste successive e non ripristina quelle già pubblicate. Si distinguono:

- **fallita**: BigQuery ha rifiutato la scrittura (per esempio per i permessi o per il SQL), quindi
  non è avvenuta; esce con 5;
- **incerta**: la risposta non è arrivata, o BigQuery ha dato un errore che non dice se la scrittura è
  avvenuta. Il comando prova a rileggere la vista, riporta che cosa trova (la nuova versione è
  pubblicata, oppure non si sa) e si ferma comunque; esce con 10.

Il resoconto finale dà per ogni vista l'esito: creata, sostituita, contrassegnata, invariata, non
valida, rifiutata, fallita, incerta (con ciò che ha trovato la rilettura) o non tentata. Rilanciando
il comando, le viste già pubblicate risultano invariate e si riparte dalle altre.

### 4. Le viste a valle

Dopo la pubblicazione, anche se si è fermata a metà, il comando riprova a secco le viste a valle di
quelle sostituite, come `views check --published`. Quelle non valide compaiono nel resoconto con il
motivo e il comando esce con 7. Una vista già non valida prima della pubblicazione conta allo stesso
modo. La pubblicazione resta: lo strumento non torna indietro da solo. Se le riprove non si possono
fare per un errore di BigQuery o di rete, il resoconto dice che le viste a valle non sono state
controllate e il comando esce con 5.

### `views check`

- **Colonne che cambiano**: per ogni file valido la cui vista standard è già pubblicata, un avviso
  elenca le colonne tolte, aggiunte e con il tipo cambiato, con le regole del piano. Vale anche se file
  e pubblicata sono uguali: in quel caso è cambiato ciò che la vista legge, come dopo una rinomina
  nel datamart. Non cambia l'esito né il codice di uscita. Con `--published` non si applica.
- **Colonne senza nome**: un file la cui interrogazione restituisce una colonna di primo livello senza
  nome, come `SELECT COUNT(*)`, è **non valido**, e il motivo chiede di darle un alias. Vale per
  `views check` e `views deploy`, non per `query` e non con `--published`. Un nome scritto
  esplicitamente, anche se somiglia a quelli che BigQuery assegna da sé (`f0_`), è ammesso.

### `views diff`

Per ogni vista **diversa** l'esito dice che cosa è cambiato dall'ultima pubblicazione fatta con lo
strumento: il **file**, la vista **pubblicata**, **tutti e due**, oppure **sconosciuto** se la vista è
senza contrassegno. Se il contrassegno corrisponde al pubblicato è cambiato il file; se corrisponde al
file è cambiata la pubblicata; se non corrisponde a nessuno dei due sono cambiati tutti e due. Gli
esiti, le differenze mostrate e i codici di uscita della spec 06 non cambiano.

### Codici di uscita di `views deploy`

| Codice | Quando |
|---|---|
| 0 | pubblicazione riuscita, niente da pubblicare, o piano pubblicabile con `--dry-run` |
| 1 | conferma negata o interrotta, o errore generico |
| 2 | errore d'uso: nome senza file, `--adopt` o `--force` senza nomi, `--yes` con `--dry-run`, conferma impossibile |
| 3 | profilo incompleto o repository dei contenuti assente, come negli altri comandi `views` |
| 4 | sessione Google assente, scaduta o revocata |
| 5 | errore di BigQuery o di rete: nelle letture, in una scrittura fallita con certezza o nel controllo delle viste a valle |
| 7 | almeno una vista non valida: nel piano, alla riprova o a valle |
| 9 | pubblicazione rifiutata per proteggere ciò che c'è |
| 10 | scrittura dall'esito incerto |

Se dopo l'inizio delle scritture ne valgono più d'uno, prevale il primo in quest'ordine: 10, 5, 9, 7.
Un errore di sessione durante una scrittura che BigQuery non ha eseguito esce con 4, con il resoconto.
Da quando comincia la prima scrittura il resoconto esce sempre, qualunque sia il codice.

### Output

`--output table|json`, come gli altri comandi `views`, senza `--export`. Con `--output json` lo
standard output contiene solo un oggetto JSON, con l'elenco delle viste nell'ordine del piano
(nome, azione prevista, esito, motivo, differenza, colonne cambiate, dipendenze, avvisi) e quello delle
viste a valle con il loro esito; con `--dry-run` gli esiti mancano perché nulla è stato scritto.
Domanda, avvisi e log vanno sullo standard error. Le informazioni non dipendono mai dal solo colore.

### Log

Sullo standard error, al livello scelto. Ogni scrittura lascia un evento con dataset, nome della vista,
azione ed esito; il piano e la fine lasciano i conteggi. Mai il testo SQL, le descrizioni, i motivi di
BigQuery, i token o le email (RNF-001, RNF-007).

### Dalla libreria

Da Python, su un profilo risolto, si può ottenere il piano senza scrivere e pubblicare un piano
ottenuto (RF-014). Il piano e il resoconto sono tipizzati, con i campi descritti sopra. La libreria non
chiede conferme, non scrive sullo standard output e non legge lo standard input: decidere se
pubblicare spetta a chi la chiama. Un piano con viste non valide o rifiutate non si può pubblicare: è
un errore, prima di ogni scrittura. Quando la pubblicazione si interrompe, l'errore che sale al
chiamante porta con sé il resoconto di ciò che è stato fatto, e quello di un esito incerto si
distingue dagli altri.

### Documentazione

In inglese, con valori finti e riconoscibili (RNF-003):

- `guide`: il giro diventa "esplora, scrivi, verifica, confronta, mostra il piano, pubblica"; l'agente
  usa `--yes`, `--adopt` e `--force` solo se la persona lo ha chiesto dopo aver visto il piano, e non
  rilancia da sé dopo un'uscita 10; codici 9 e 10;
- `docs/views.md`: `views deploy`, contrassegno, rifiuti e opzioni, ordine, interruzione a metà,
  permessi necessari, che cosa si conserva di una vista sostituita, novità di `check` e `diff`;
- `docs/api/views.md`, `docs/index.md`, `README.md`, `docs/authentication.md` e la traccia di
  `AGENTS.md`: dove dicono, o lasciano intendere, che lo strumento non pubblica;
- `CONTRIBUTING.md`: il test di integrazione che scrive, la sua variabile e la pulizia.

## Criteri di accettazione

In tutti i criteri BigQuery è simulato, salvo dove è scritto altrimenti.

| Id | Criterio | Requisiti |
|---|---|---|
| 07-C01 | Con un file valido non pubblicato, `views deploy --yes` crea la vista nel dataset personalizzato con il SQL del file senza intestazione e senza `;` finale, la descrizione dell'intestazione e il contrassegno; l'esito è "creata" ed esce con 0; un `views diff` successivo dà "uguale" e un secondo `views deploy` dà "invariata" senza scritture. | RF-019 |
| 07-C02 | Con una vista gestita e il file cambiato, `views deploy --yes` la aggiorna sul posto inviando solo SQL, descrizione ed etichette; le etichette di altri restano; se il file non ha descrizione, quella pubblicata è tolta; non parte alcuna eliminazione; l'esito è "sostituita". | RF-019, RNF-004 |
| 07-C03 | Con una vista uguale al file e gestita non parte alcuna scrittura; con una vista uguale ma senza contrassegno, o con un contrassegno che non corrisponde, si scrive solo il contrassegno e l'esito è "contrassegnata". Se tutte le viste sono invariate, o non ci sono file, il comando non chiede conferma ed esce con 0. | RF-019, RNF-004 |
| 07-C04 | Con una vista pubblicata senza contrassegno e diversa dal file, `views deploy --yes` esce con 9 senza scrivere, anche con `--force`; con il suo nome e `--adopt` la sostituisce e la contrassegna; `--adopt` senza nomi esce con 2. | RF-019, RNF-004 |
| 07-C05 | Con una vista contrassegnata, poi modificata a mano nel SQL o nella descrizione, e diversa dal file, `views deploy --yes` esce con 9 senza scrivere, anche con `--adopt`, e il messaggio cita `views diff` e `views pull`; con il suo nome e `--force` la sostituisce; `--force` senza nomi esce con 2. | RF-019, RNF-004 |
| 07-C06 | Con più file di cui uno non valido (controllo locale, ciclo o prova a secco), il comando elenca tutti i problemi ed esce con 7 senza alcuna scrittura; con uno in conflitto con una tabella, una vista materializzata o una in SQL legacy esce con 9 senza scrivere, anche con `--adopt` e `--force`; con entrambi i casi esce con 7; dando i nomi delle sole viste a posto, le pubblica. | RF-019, RF-017, RNF-004 |
| 07-C07 | Con i file A → B → C (A usa B, B usa C) tutti da pubblicare, le scritture avvengono nell'ordine C, B, A, anche quando la catena passa da una vista pubblicata senza file. Se la prova iniziale di A è rifiutata e B è nel piano, A è "da riprovare": dopo la pubblicazione di B la prova si ripete e, se riesce, A è pubblicata; se è rifiutata, A non si pubblica, B resta pubblicata e il comando esce con 7. | RF-019, RF-020 |
| 07-C08 | `views deploy A`, con A che usa B, scrive solo A: se il file di B è diverso dalla B pubblicata c'è un avviso e A si pubblica; se B non è pubblicata, A è non valida con un motivo che nomina B, ed esce con 7 senza scrivere; un nome senza file esce con 2. | RF-019, RF-020 |
| 07-C09 | In un terminale interattivo il comando mostra ordine, differenze, colonne cambiate e viste a valle e chiede una sola conferma: con un sì pubblica, con un no, un invio a vuoto o un'interruzione esce con 1 senza scrivere. Senza terminale, o con `--output json`, senza `--yes` né `--dry-run` esce con 2 prima di ogni richiesta di rete. Si pubblica il contenuto mostrato anche se il file cambia durante l'attesa. | RF-019 |
| 07-C10 | `views deploy --dry-run` mostra lo stesso piano senza chiedere conferma e senza richieste di scrittura; esce con 0 se il piano è pubblicabile, con 7 o 9 altrimenti; con `--yes` esce con 2. | RF-019, RF-023 |
| 07-C11 | Se su più viste BigQuery rifiuta la scrittura di una, il comando non ne tenta altre, non modifica quelle già pubblicate ed esce con 5; il resoconto dice quali sono create o sostituite, quale è fallita e quali non tentate; un nuovo lancio dà "invariata" per le prime. | RF-019, RNF-005 |
| 07-C12 | Se la risposta a una scrittura non arriva, o BigQuery dà un errore del server, la richiesta di scrittura parte una sola volta; il comando rilegge la vista e riporta l'esito "incerta" dicendo se la nuova versione è pubblicata o se non si sa (anche quando la rilettura non riesce); non tenta altre viste ed esce con 10. | RF-023, RNF-005 |
| 07-C13 | Se la vista pubblicata è cambiata dopo il piano, o un oggetto con il nome di una vista da creare è comparso dopo il piano, quel contenuto non è sovrascritto, il comando si ferma con il resoconto ed esce con 9. | RF-019, RNF-004 |
| 07-C14 | Con un file la cui prova a secco dà, rispetto alla vista pubblicata, una colonna tolta, una aggiunta e una passata da `INTEGER` a `STRING` (anche annidata), `views check` e il piano di `views deploy` le elencano come avviso, senza cambiare l'esito né il codice di uscita; un diverso ordine o le sole maiuscole non danno avvisi; `views check` avvisa anche se file e pubblicata hanno lo stesso SQL. | RF-017, RF-019 |
| 07-C15 | Un file con una colonna di primo livello senza nome è non valido in `views check` (7) e in `views deploy` (7, senza scritture), con un motivo che chiede un alias; con un alias, anche `f0_`, è valido; la stessa interrogazione in `query` continua a funzionare. | RF-017, RF-019 |
| 07-C16 | Se una vista da sostituire è usata, anche tramite altre, da viste pubblicate fuori dal piano, il piano le nomina; dopo la pubblicazione sono riprovate a secco e, se una non è valida, il resoconto ne riporta il motivo e il comando esce con 7, con la pubblicazione che resta; se la riprova non si può fare esce con 5 e lo dice. | RF-020, RF-023 |
| 07-C17 | `views diff`, per una vista diversa, dice "file" se il contrassegno corrisponde al pubblicato, "pubblicata" se corrisponde al file, "tutti e due" se non corrisponde a nessuno e "sconosciuto" se manca; esiti e codici di uscita della spec 06 non cambiano. | RF-018 |
| 07-C18 | In ogni caso provato, le sole scritture ricevute dal client BigQuery simulato sono creazioni e aggiornamenti di viste del dataset personalizzato che hanno un file; nessuna eliminazione, nessuna scrittura nel dataset di lettura, nessun job che non sia una prova a secco, e ogni prova a secco porta il tetto ai byte. `pull`, `check`, `diff` e `deploy --dry-run` non inviano scritture. | RNF-004, RNF-006 |
| 07-C19 | Con log al livello `DEBUG`, nello standard error prodotto dai log non compaiono SQL, descrizioni, motivi di BigQuery, token ed email, né in caso di successo né di errore; per ogni scrittura compaiono dataset, nome della vista, azione ed esito. | RNF-001, RNF-007 |
| 07-C20 | Con `--output json` lo standard output è un solo oggetto JSON con le viste nell'ordine del piano e le viste a valle, anche quando la pubblicazione si interrompe dopo la prima scrittura. | RF-013, RF-023 |
| 07-C21 | Da Python si ottiene il piano senza scritture e lo si pubblica, con gli stessi esiti della CLI e senza usare standard output e input; pubblicare un piano con viste non valide o rifiutate solleva un'eccezione del pacchetto prima di ogni scrittura; un'interruzione solleva un'eccezione che porta il resoconto, e quella dell'esito incerto è distinta. | RF-014, RNF-005 |
| 07-C22 | Senza `project`, `custom_dataset` o `content_dir` il comando esce con 3 prima di ogni richiesta; con sessione assente esce con 4; con un errore di BigQuery durante il piano esce con 5 senza scrivere; se BigQuery nega la scrittura, il messaggio dice che serve il permesso di creare e aggiornare viste nel dataset personalizzato. | RF-001, RF-023 |
| 07-C23 | La guida e `docs/views.md` descrivono `views deploy`, le sue opzioni e i codici 9 e 10; la guida dice quando un agente può usare `--yes`, `--adopt` e `--force`; nessuna pagina, né il README, dice più che la pubblicazione non è disponibile; `mkdocs build --strict` riesce. | RF-024 |
| 07-C24 | I test normali di questa spec non chiamano BigQuery, Google né Interacta; nomi, dataset, colonne e descrizioni in test, guida e documentazione sono finti. Il test di integrazione che scrive è escluso dal giro normale e si salta se manca la sua variabile d'ambiente. | RNF-003, RNF-009 |

## Casi limite

- `views/` mancante o vuota → niente da pubblicare, 0 → 07-C03.
- Vista pubblicata senza file → mai toccata né elencata tra le viste da pubblicare; può comparire tra
  quelle a valle → 07-C16, 07-C18.
- Vista modificata a mano e poi importata con `views pull --force` → uguale al file: si aggiorna solo
  il contrassegno → 07-C03.
- Cambia solo la descrizione → vista da sostituire, con la sola differenza di descrizione → 07-C02.
- Etichetta dello strumento con un valore non riconoscibile → come modificata a mano → 07-C05.
- SQL pubblicato che contiene l'intestazione incollata → si confronta senza intestazione (spec 06); se
  risulta uguale, si aggiorna solo il contrassegno → 07-C03.
- Dipendenza da una vista che il piano contrassegna soltanto → non cambia: nessuna prova rinviata →
  07-C07.
- Vista da riprovare che poi risulta valida ma con colonne cambiate → l'elenco arriva nel resoconto →
  07-C14.
- Vista a valle in SQL legacy, o con SQL che non si analizza → avviso nel piano, nessuna riprova →
  07-C16.
- Nomi che differiscono solo per la forma degli accenti → stessa regola della spec 06 → 07-C01.
- Due `views deploy` in contemporanea → chi scrive per secondo trova la vista cambiata e si ferma →
  07-C13.
- Sessione scaduta tra il piano e la scrittura → 4, con il resoconto → 07-C22.
- Interruzione da tastiera durante le scritture → nessun'altra scrittura; quella in corso è incerta:
  resoconto e uscita 10 → 07-C12.

## Dati personali e segreti

Su BigQuery si scrivono SQL, descrizione e un'impronta, non righe. SQL e descrizioni possono contenere
dati personali nei letterali: compaiono nel piano a video e nel JSON, perché sono il contenuto da
approvare, e mai nei log. I motivi dati da BigQuery possono citare un letterale: vanno a chi ha
lanciato il comando, non nei log. L'impronta non li rivela. Chi può leggere i metadati del dataset
personalizzato vede già oggi SQL e descrizioni delle viste: questo non cambia.

Lo strumento non conserva nulla in locale: piano e resoconto vivono quanto il comando. La versione
precedente di una vista sostituita non è salvata dallo strumento; la storia sta nel repository dei
contenuti, se è sotto controllo di versione.

Il test di integrazione non stampa nomi, SQL o identificativi reali (RNF-003).

## Requisiti nuovi

- **RF-023e** (provvisorio): codici di uscita di `views deploy`: 9 pubblicazione rifiutata per
  proteggere ciò che è pubblicato; 10 scrittura dall'esito incerto. I codici successivi di RF-023 non
  riusano 0–10.

Con il task di chiusura, inoltre:

- RF-019 si conferma e si precisa: contrassegno con impronta, piano, conferma unica, `--yes`,
  `--dry-run`, `--adopt`, `--force`, tutto o niente prima di scrivere, stop al primo errore,
  aggiornamento sul posto;
- RF-020 si conferma per intero: ordine di pubblicazione, prova rinviata, viste a valle;
- RF-017 si precisa con gli avvisi sulle colonne che cambiano e le colonne senza nome non valide;
  RF-018 con l'indicazione di che cosa è cambiato;
- RF-024 si precisa: la guida descrive la pubblicazione e la conferma della persona;
- RNF-004 si precisa, senza allentarlo: quando una vista pubblicata è gestita e quando si può adottare;
- RNF-009 si precisa e la questione aperta "Scritture nei test di integrazione" si chiude: il test può
  scrivere nel dataset personalizzato solo con una variabile dedicata, usa un prefisso riservato ed
  elimina solo le viste che ha creato in quella esecuzione.

## Fuori ambito

- Eliminare viste, anche quando il loro file non c'è più, e rinominarle.
- Ripristinare la versione precedente di una vista.
- Permessi sulle viste e autorizzazioni sui dataset di origine.
- Descrizioni delle colonne, altre etichette, scadenze e altri metadati.
- Aggiornare lo schema che BigQuery riporta per una vista uguale al file quando è cambiato ciò che
  legge: `views check` lo segnala, ma `views deploy` non ripubblica una vista invariata.
- Tabelle ed esportazioni dichiarate (RF-021, RF-022).
- Viste su tabelle che chiedono un filtro sulla partizione: resta la questione della spec 06, che oggi
  non riguarda nessuna vista del maintainer.

## Decisioni

| Decisione | Alternative scartate | Motivo |
|---|---|---|
| Contrassegno: etichetta BigQuery con l'impronta di SQL e descrizione | Etichetta fissa; commento nel SQL | Riconosce anche le modifiche fatte a mano dopo; SQL e descrizione restano puliti |
| Vista senza contrassegno: contrassegnata se uguale al file, altrimenti rifiutata salvo `--adopt` | Sempre opzione esplicita; il file basta a renderla gestita | Adottare una vista uguale non cambia nulla per chi la legge; quella diversa può contenere lavoro altrui |
| Vista modificata a mano: rifiutata, salvo `--force` | Avviso e normale conferma; rifiuto senza opzioni | Con `--yes` un avviso non proteggerebbe nessuno |
| `--adopt` e `--force` distinte, solo con i nomi, mai oltre un conflitto | Una sola opzione; validità su tutte le viste | Ogni sovrascrittura rischiosa è scelta vista per vista |
| Una vista non valida o rifiutata ferma tutto prima di scrivere | Pubblicare le altre | Nessuna pubblicazione parziale per un problema già noto; con i nomi si pubblica il resto |
| Prova rinviata per chi dipende da una vista del piano | Rifiutare tutto; ricomporre il SQL con quello dei file | Permette di pubblicare insieme viste collegate; il rischio residuo è fermarsi a metà, con resoconto |
| Con i nomi si pubblica solo ciò che è nominato | Aggiungere le dipendenze al piano | Nessuna vista si pubblica senza essere stata chiesta |
| Al primo errore ci si ferma, senza ripristino | Continuare con le indipendenti; ripristinare | Non si scrive ancora dopo un errore non capito; il ripristino sono altre scritture che possono fallire |
| Esito incerto: una rilettura, poi stop con 10 in ogni caso | Continuare se la rilettura trova la nuova versione; nessuna rilettura | RNF-005: l'errore risale al chiamante, con l'informazione più utile disponibile |
| Una sola conferma per il piano; `--yes` la salta | Conferma per vista | Un no a metà lascerebbe fuori viste collegate |
| Con `--output json` servono `--yes` o `--dry-run` | Chiedere su standard error | Chi legge il JSON è di norma un programma, che non può rispondere |
| `--dry-run` mostra il piano | Solo `check` e `diff` | L'agente mostra alla persona ciò che sarà pubblicato, ordine e rifiuti compresi |
| Si pubblica il contenuto mostrato; una vista cambiata nel frattempo non si sovrascrive | Rileggere i file; scrivere comunque | Ciò che si conferma è ciò che si pubblica |
| Aggiornamento sul posto dei soli SQL, descrizione e contrassegno | Istruzione SQL che sostituisce la vista; eliminare e ricreare | Conserva permessi e autorizzazioni e non tocca metadati altrui; nessun SQL di scrittura |
| Colonne cambiate: avviso in `check` e `deploy` | Solo in `deploy`; blocco salvo opzione | Spesso il cambiamento è voluto; chi conferma lo vede, e prima ancora chi scrive il file |
| Viste a valle elencate e riprovate dopo; 7 se non valide | Solo elenco; lasciarle al controllo notturno | Il danno si scopre subito, da chi l'ha causato |
| Colonne senza nome non valide, qualunque cosa faccia BigQuery | Solo avviso | La documentazione di BigQuery non lo chiarisce, e un nome automatico cambia con l'ordine delle colonne |
| Codici nuovi 9 e 10 | Solo 9; solo codici esistenti | Uno script distingue rifiuto, errore certo ed esito incerto senza leggere il JSON |
| `diff` dice che cosa è cambiato, con gli stessi esiti | Rimandare; nuovi esiti | Era promesso dalla spec 06; gli script che usano `diff` non cambiano |
| Il test di integrazione scrive nel dataset personalizzato, con variabile dedicata, prefisso riservato e pulizia delle sole viste create | Dataset di prova separato; sola lettura | Scelta del maintainer; chi lancia gli altri test dal vivo non scrive per caso. L'eliminazione è del test, non dello strumento (RNF-004) |

## Verifica manuale

Nessuna obbligatoria: tutti i criteri si dimostrano con BigQuery simulato.

Un test di integrazione facoltativo, lanciato dal maintainer, prova la pubblicazione su BigQuery reale
(RNF-009). Oltre alle variabili degli altri test dal vivo ne chiede una che autorizza in modo esplicito
la scrittura. Crea nel dataset personalizzato viste con un prefisso riservato e un nome casuale, che
non leggono dati del datamart; se un nome esiste già si ferma. Alla fine, anche in caso di errore,
elimina solo le viste create in quella esecuzione e dice se qualcuna è rimasta. Prova:

- creazione, seconda esecuzione senza scritture, sostituzione e contrassegno;
- due viste dipendenti pubblicate insieme;
- il rifiuto di una vista modificata a mano e di una cambiata dopo il piano;
- se l'aggiornamento conserva le descrizioni delle colonne e se BigQuery accetta una colonna senza
  nome. La documentazione di BigQuery non lo dice: gli esiti si annotano in `tasks.md`, e quello sulle
  descrizioni anche in `docs/views.md`. Il comportamento di questa spec non dipende da nessuno dei due.

## Domande aperte

Nessuna.
