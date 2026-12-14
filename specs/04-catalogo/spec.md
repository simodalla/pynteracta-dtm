# 04 – Catalogo del datamart

Stato: chiusa
Branch: `spec_04_catalogo`
Requisiti del PRD: RF-006, RF-007, RF-008, RF-009; toccati RF-013 (solo tabella e JSON a video),
RF-014, RF-023b, RNF-001, RNF-003, RNF-006, RNF-007, RNF-009, RNF-012
Dipende da: spec 02 (chiusa): profilo con `read_dataset`, `custom_dataset`, `pynteracta_profile`,
opzione globale `--output`; spec 03 (chiusa): credenziali e client BigQuery del profilo, eccezioni
di sessione e di BigQuery, codici di uscita 4 e 5; spec 20 di `pynteracta` (chiusa, rilascio
0.21.0): facciata pubblica dei campi delle schermate del workflow nella definizione del post,
necessaria alle etichette dei campi `wf` (RNF-012). Lascia pronto per la spec della lettura
(RF-010…RF-013), che userà il catalogo per sapere quali oggetti e colonne esistono

## Scopo

Chi usa `pynteracta-dtm`, persona o agente, esplora il datamart senza aprire la console di Google:
vede quali tabelle e viste ci sono nei due dataset, lo schema di ciascuna e, per le viste per
community, quale colonna corrisponde a quale campo di Interacta, con le etichette se è configurato
`pynteracta`. Le stesse informazioni sono disponibili da Python come oggetti tipizzati.

## Comportamento attuale

Nessuno: funzione nuova. La CLI ha solo i gruppi `config` e `auth`; la libreria dà credenziali e
client BigQuery di un profilo (spec 03), ma nessun comando legge i metadati del datamart.

## Comportamento

### Chi la usa

- **Operatore**: esplora il catalogo dalla propria postazione, con la sessione Google aperta.
- **Agente di programmazione assistita**: usa gli stessi comandi, di norma con `--output json`,
  per sapere quali colonne esistono prima di scrivere una vista.
- **Sviluppatore di automazioni**: chiama le stesse funzioni da Python.

Tutti usano la sessione Google del profilo (spec 03); nessun comando del catalogo fa il login.

### Da dove vengono i metadati

Il catalogo legge solo i metadati di dataset, tabelle e viste dall'API di BigQuery: non lancia
query né job, quindi non ha costi e il tetto ai byte (RNF-006) non entra in gioco. Non legge
righe. Ogni comando interroga BigQuery al momento: non c'è una copia locale del catalogo.

I due dataset sono quelli del profilo: `read_dataset` (lettura, nei comandi `read`) e
`custom_dataset` (personalizzato, nei comandi `custom`), nel progetto `project`.

### Elenco: `catalog list`

`pynteracta-dtm catalog list` elenca tabelle e viste. Per ogni oggetto: dataset (`read` o
`custom`), nome, tipo (tabella, vista, vista materializzata, tabella esterna o altro, come lo
riporta BigQuery) e data di creazione. L'ordine è per dataset, lettura prima, poi per nome.

- Senza opzioni elenca tutti e due i dataset. Se il profilo non ha `custom_dataset`, elenca solo
  quello di lettura, senza errore.
- `--dataset read` o `--dataset custom` ne elenca uno solo. `--dataset custom` senza
  `custom_dataset` nel profilo è un errore di configurazione (3) che nomina il campo.
- Se un dataset da elencare non esiste o l'account non ha il permesso di elencarlo, il comando
  esce con 5 e un messaggio che nomina progetto e dataset; non stampa un elenco parziale.
- Con `--output json` lo standard output è un elenco JSON di oggetti con gli stessi campi; la data
  di creazione è in formato ISO 8601 con fuso.

### Schema: `catalog schema <nome>`

`pynteracta-dtm catalog schema <nome>` mostra lo schema di una tabella o vista: nome, tipo
BigQuery, modo (`NULLABLE`, `REQUIRED`, `REPEATED`) e descrizione, se c'è, di ogni colonna.

- Il nome si cerca nel dataset di lettura; `--dataset custom` lo cerca nel personalizzato. Non si
  cerca mai in tutti e due. `--dataset custom` senza `custom_dataset` nel profilo dà 3.
- Le colonne annidate (`RECORD`/`STRUCT`, anche ripetute) compaiono in tabella con una riga per
  ogni colonna, contenitori compresi, e il percorso puntato (`padre.figlio.nipote`); in JSON
  restano annidate, ogni colonna con l'elenco dei suoi sottocampi.
- In testa, in tabella, il nome completo dell'oggetto e il suo tipo; in JSON gli stessi dati come
  campi del documento.
- Se l'oggetto non esiste nel dataset scelto, o l'account non può leggerne i metadati, esce con 5
  e un messaggio che nomina dataset e oggetto.

### Mappa dei campi: `catalog fields <vista>`

`pynteracta-dtm catalog fields <vista>` mostra, per una vista per community del datamart, quale
colonna corrisponde a quale campo di Interacta. La mappa si ricava dai soli nomi e tipi delle
colonne (RF-008).

**Viste per community.** Sono le viste il cui nome ha la forma `DATAMART_COMM<id>_POST_M`, dove
`<id>` è l'id numerico della community. Il comando cerca la vista nel dataset di lettura, salvo
`--dataset custom`. Se il nome non ha quella forma, il comando esce con 2 e un messaggio che dice
quale forma è attesa, senza richieste a BigQuery.

**Colonne dei campi.** Una colonna è di un campo se il nome ha la forma
`<origine>_<id campo>_<resto>`:

- origine `id`: campo del post;
- origine `wf`: campo di una schermata di workflow;
- `<id campo>`: l'id numerico del campo in Interacta;
- `<resto>`: l'etichetta del campo al momento in cui il datamart ha creato la colonna, in forma di
  nome di colonna. Lo strumento la riporta come **nome dalla colonna**, senza interpretarla:
  l'etichetta può essere cambiata nel frattempo.

Un campo di testo può avere più colonne con lo stesso `<origine>_<id campo>`: quella del valore e
le varianti che finiscono con `_plain` (testo semplice) e `_delta` (testo formattato). Un campo
link ha due colonne, una che finisce con `_label` (testo del link) e una con `_url` (indirizzo del
link): valgono come colonne del link solo quando ci sono tutte e due per lo stesso campo, perché
un'etichetta qualsiasi può finire con quelle parole; da sola, una delle due è la colonna del
valore. Il campo compare una volta sola, con le sue colonne divise per ruolo: valore, semplice,
formattato, testo del link, indirizzo del link. Il nome dalla colonna è quello della colonna del
valore o, se manca, di un'altra colonna del campo senza il suffisso. Se il nome finisce con
`_column_<id campo>`, con lo stesso id del campo, quella parte si toglie: il datamart la aggiunge
ai campi di testo con varianti.

Un campo è **a valori multipli** se la sua colonna del valore è ripetuta (`ARRAY`, per esempio di
`STRUCT` con id e valori).

**Colonne fisse.** Tutte le colonne che non hanno la forma dei campi sono colonne fisse della
vista e sono elencate a parte, con nome e tipo.

**Uscita.** In tabella: in testa vista e id della community; poi una riga per campo, ordinata per
origine (prima `id`, poi `wf`) e per id del campo, con id, origine, nome dalla colonna, tipo
BigQuery del valore, se è multiplo e le colonne per ruolo; poi le colonne fisse. In JSON lo
stesso contenuto in un documento con vista, community, campi e colonne fisse.

### Etichette da Interacta: `--labels`

Con `catalog fields <vista> --labels` lo strumento arricchisce la mappa con le informazioni di
Interacta (RF-009), usando il profilo `pynteracta` indicato da `pynteracta_profile`:

- per i campi `id`, etichetta e tipo vengono dalla definizione del post della community;
- per i campi `wf`, etichetta e tipo vengono dalle schermate del workflow della stessa definizione;
- un campo il cui id non compare nella definizione (per esempio un campo eliminato) resta senza
  etichetta, e l'uscita lo segna come non trovato.

Se le etichette non si possono avere, la mappa si stampa comunque senza etichette, con un avviso
sullo standard error che dice il motivo, e il comando esce con 0. Succede quando:

- `pynteracta_profile` non è nel profilo, o il profilo `pynteracta` non esiste o non è valido;
- la sessione di Interacta manca o è scaduta: l'avviso invita al login di `pynteracta`;
- Interacta non risponde o risponde con un errore.

Gli errori di BigQuery e della sessione Google restano errori (sotto).

Senza `--labels`, Interacta non si contatta e `pynteracta_profile` non si legge.

### Errori comuni

Tutti i comandi del catalogo:

- risolvono il profilo come gli altri comandi; senza `project` o `read_dataset` escono con 3 e un
  messaggio che nomina il campo, prima di qualunque richiesta di rete;
- con sessione Google assente, scaduta o revocata escono con 4 e invitano a
  `pynteracta-dtm auth login`, con le stesse regole della spec 03;
- con un errore di BigQuery o di rete escono con 5.

### Log

Come nella spec 03: sullo standard error, al livello scelto. I log riportano comando, progetto,
dataset, nomi degli oggetti, conteggi ed esiti; mai token, email o etichette lette da Interacta
(RNF-001, RNF-007).

### Dalla libreria

Le stesse operazioni sono disponibili da Python su un profilo risolto: elenco degli oggetti di uno
o di tutti e due i dataset, schema di un oggetto, mappa dei campi di una vista per community con o
senza etichette. Restituiscono oggetti tipizzati (oggetto del catalogo, colonna con sottocampi,
campo con origine, id, nome dalla colonna, colonne per ruolo, multiplo, etichetta e tipo
facoltativi). Non scrivono sullo standard output e non leggono lo standard input. Gli errori sono
le eccezioni del pacchetto (configurazione, sessione, BigQuery). Per le etichette non disponibili
la funzione non solleva: restituisce la mappa senza etichette e il motivo, che la CLI usa per
l'avviso.

Il riconoscimento dei nomi delle colonne è disponibile anche da solo, su un elenco di colonne, per
chi ha già lo schema.

### Documentazione

In inglese, con valori finti e riconoscibili (RNF-003):

- una pagina `docs/catalog.md`: i tre comandi, i due dataset, la forma delle viste per community e
  delle colonne dei campi, le etichette con `pynteracta` e cosa succede se non arrivano, l'uscita
  JSON;
- la pagina di riferimento API del catalogo in `docs/api/`;
- le righe che descrivono la superficie del pacchetto in `README.md` e `docs/index.md`.

## Criteri di accettazione

| Id | Criterio | Requisiti |
|---|---|---|
| 04-C01 | Con BigQuery simulato che ha tabelle e viste in tutti e due i dataset, `catalog list` stampa una riga per oggetto con dataset, nome, tipo e data di creazione, ordinate per dataset (lettura prima) e per nome, ed esce con 0; con `--dataset read` o `--dataset custom` solo gli oggetti di quel dataset; con `--output json` lo standard output è un elenco JSON con gli stessi campi e la data in ISO 8601 con fuso, e nient'altro. | RF-006, RF-013 |
| 04-C02 | Con un profilo senza `custom_dataset`, `catalog list` elenca solo il dataset di lettura ed esce con 0, mentre `catalog list --dataset custom` esce con 3 e un messaggio che nomina `custom_dataset`; se uno dei dataset da elencare risponde non trovato o accesso negato, il comando esce con 5, il messaggio nomina progetto e dataset e lo standard output è vuoto. | RF-006, RF-023 |
| 04-C03 | `catalog schema <nome>` cerca l'oggetto nel dataset di lettura, e con `--dataset custom` nel personalizzato; stampa nome, tipo, modo e descrizione di ogni colonna, e per una colonna `RECORD` ripetuta con sottocampi annidati su due livelli una riga per ogni colonna con il percorso puntato completo; con `--output json` le stesse colonne sono annidate con i loro sottocampi. | RF-007, RF-013 |
| 04-C04 | Se l'oggetto chiesto a `catalog schema` non esiste o i suoi metadati sono negati, il comando esce con 5 e un messaggio che nomina dataset e oggetto; `catalog schema <nome> --dataset custom` senza `custom_dataset` nel profilo esce con 3. | RF-007, RF-023 |
| 04-C05 | Data una vista `DATAMART_COMM<id>_POST_M` simulata con colonne fisse, colonne `id_<n>_<…>` e `wf_<n>_<…>`, un campo di testo con le varianti `_plain` e `_delta` e un campo con colonna `ARRAY<STRUCT<…>>`, `catalog fields` riporta l'id della community dal nome, un campo per ogni coppia origine e id con le colonne per ruolo (valore, semplice, formattato), il nome dalla colonna, il tipo, il segno di multiplo solo per la colonna ripetuta, e tutte le altre colonne come fisse; il JSON ha lo stesso contenuto. | RF-008, RF-013 |
| 04-C06 | `catalog fields` con un nome che non ha la forma `DATAMART_COMM<id>_POST_M` esce con 2 e un messaggio che indica la forma attesa, senza richieste a BigQuery. | RF-008 |
| 04-C07 | Con `--labels`, `pynteracta_profile` configurato e Interacta simulato, ogni campo `id` ha etichetta e tipo dalla definizione del post della community, ogni campo `wf` dalle schermate del workflow della stessa definizione, e un campo il cui id non compare nella definizione è segnato come non trovato; senza `--labels` Interacta non è contattato. | RF-009 |
| 04-C08 | Con `--labels` e `pynteracta_profile` assente, profilo `pynteracta` inesistente, sessione di Interacta assente o scaduta, o Interacta in errore, `catalog fields` stampa la mappa senza etichette, scrive sullo standard error un avviso con il motivo (e per la sessione l'invito al login di `pynteracta`) ed esce con 0; con `--output json` lo standard output resta un documento JSON valido. | RF-009 |
| 04-C09 | Per ciascuno dei tre comandi: senza `project` o `read_dataset` nel profilo esce con 3 prima di qualunque richiesta di rete; con sessione Google assente o rifiutata (`invalid_grant`) esce con 4 e invita a `pynteracta-dtm auth login`; con un errore di rete verso BigQuery esce con 5. | RF-023, RF-005 |
| 04-C10 | Da Python, elenco, schema e mappa dei campi (con e senza etichette) e il riconoscimento dei nomi di un elenco di colonne sono funzioni pubbliche che restituiscono oggetti tipizzati, documentate nel riferimento API; nessuna scrive sullo standard output né legge lo standard input; i loro errori derivano dall'eccezione base del pacchetto; la mappa con etichette non disponibili è restituita senza etichette e con il motivo, senza eccezione. | RF-014 |
| 04-C11 | Nessun comando né funzione del catalogo crea job BigQuery o legge righe: nei test il client simulato registra solo chiamate ai metadati di dataset, tabelle e viste. | RF-006, RF-007, RNF-006 |
| 04-C12 | In una serie di test con valori riconoscibili (token, email dell'account, etichette lette da Interacta), su comandi riusciti e falliti, nessuno di questi valori compare nei log; le etichette compaiono solo nell'uscita di `catalog fields --labels`. | RNF-001, RNF-007 |
| 04-C13 | `docs/catalog.md` e la pagina di riferimento API del catalogo esistono, sono nella navigazione del sito e `mkdocs build --strict` riesce; README e home citano il catalogo. | RF-014, RNF-003 |
| 04-C14 | I test di questa spec non chiamano BigQuery, Google né Interacta: client BigQuery e `pynteracta` sono simulati, un test fallisce se durante il giro normale parte una connessione di rete, e nomi di dataset, viste, colonne, campi e community nei test e nella documentazione sono finti e riconoscibili. | RNF-009, RNF-003 |
| 04-C15 | Data una vista per community simulata con le colonne `_label` e `_url` dello stesso campo, `catalog fields` riporta un solo campo con le due colonne nei ruoli testo e indirizzo del link e nessuna delle due tra le colonne fisse, in tabella e in JSON; una colonna `_label` o `_url` senza l'altra è la colonna del valore del suo campo; il nome dalla colonna non ha l'infisso `_column_<id>` quando l'id è quello del campo, e lo conserva quando è diverso. | RF-008 |

## Casi limite

- Dataset vuoto → elenco vuoto, uscita 0; in JSON un elenco vuoto (04-C01).
- Profilo con `custom_dataset` uguale a `read_dataset` → non si arriva al catalogo: la
  configurazione lo rifiuta (spec 02) e il comando esce con 3.
- Account con accesso al dataset di lettura ma non al personalizzato → `catalog list` senza
  opzioni esce con 5 nominando il personalizzato; `--dataset read` funziona (04-C02).
- Nome passato a `catalog schema` con il prefisso del dataset o del progetto → si cerca come nome
  dell'oggetto, quindi non trovato, uscita 5 (04-C04).
- Vista per community che non ha colonne dei campi → mappa con soli campi fissi, uscita 0
  (04-C05).
- Variante `_plain` o `_delta` senza la colonna del valore → il campo compare con le sole varianti
  e il nome dalla colonna senza suffisso (04-C05).
- Colonna con forma `id_<n>` senza resto, o con prefisso diverso da `id` e `wf` → colonna fissa
  (04-C05).
- Due colonne dello stesso campo con nomi dalla colonna diversi (etichetta cambiata tra due
  ricostruzioni) → un solo campo; il nome è quello della colonna del valore (04-C05).
- Colonne `_label` e `_url` dello stesso campo → un campo link con le due colonne nei loro ruoli;
  una sola delle due → colonna del valore, con il suffisso nel nome dalla colonna (04-C15).
- Nome dalla colonna che finisce con `_column_<n>` con `<n>` diverso dall'id del campo → resta
  com'è (04-C15).
- `catalog fields` su una vista per community che non esiste nel dataset → uscita 5 (04-C09).
- `--labels` con una community che Interacta non trova o non mostra all'utente `pynteracta` →
  mappa senza etichette, avviso, uscita 0 (04-C08).
- Campo `wf` con lo stesso id di un campo `id` → restano due campi distinti, ognuno con la sua
  etichetta (04-C05, 04-C07).
- Sessione Google valida ma scaduta durante il comando → uscita 4 (04-C09).

## Dati personali e segreti

Il catalogo legge solo metadati: nomi di dataset, tabelle, viste e colonne, tipi, date di
creazione, descrizioni delle colonne. Non legge righe, quindi non tratta i dati personali del
datamart. Le etichette dei campi lette da Interacta sono configurazione della community, non dati
personali, ma sono proprie dell'ente: compaiono nell'uscita del comando che le chiede e non nei
log. Nulla si salva su disco: non c'è cache. Token, client secret ed email dell'account restano
fuori da uscite, log e messaggi come nella spec 03 (RNF-001, RNF-007).

## Requisiti nuovi

Nessun id nuovo. Con il task di chiusura il PRD:

- conferma RF-006…RF-009 e li precisa con i comandi `catalog list`, `catalog schema`,
  `catalog fields`, i predefiniti dei dataset, la forma delle viste per community
  (`DATAMART_COMM<id>_POST_M`) e delle colonne dei campi (`id_`/`wf_`, `_plain`/`_delta`, valori
  multipli) e il comportamento di `--labels` quando Interacta non risponde;
- aggiunge alle questioni aperte le tabelle di metadati dei campi presenti nel datamart ma oggi
  vuote e la vista con la corrispondenza tra colonne ed etichette delle schermate, come possibili
  fonti future della mappa.

## Fuori ambito

- Query, anteprima, letture tipizzate ed esportazione su file (RF-010…RF-013): spec della lettura.
- Etichette lette dal datamart (tabelle di metadati dei campi, vista delle colonne delle
  schermate): restano nelle questioni aperte del PRD.
- Copia locale (cache) del catalogo.
- Ricerca di un oggetto in tutti e due i dataset insieme.
- Mappa dei campi per viste che non hanno la forma delle viste per community, comprese le viste
  personalizzate che ne riprendono le colonne.
- Contare righe o dimensioni degli oggetti.

## Decisioni

| Decisione | Alternative scartate | Motivo |
|---|---|---|
| La spec copre solo il catalogo (RF-006…RF-009); la lettura va nella spec successiva | Catalogo e lettura in una sola spec, come nell'ordine del PRD | Spec più piccola; la lettura porta tetto ai byte, anteprima ed export, che meritano una spec propria |
| Comandi nel gruppo `catalog` (`list`, `schema`, `fields`) | Gruppi per oggetto (`tables list`, `tables schema`, `fields`) | `tables` è già previsto per `tables materialize` (RF-021); un gruppo unico è più facile da trovare per l'agente |
| Metadati dall'API di BigQuery (elenco tabelle e metadati del singolo oggetto) | Query su `INFORMATION_SCHEMA` | Nessun job e nessun costo; nel datamart osservato `INFORMATION_SCHEMA` del dataset personalizzato è negato all'utente, mentre l'API dei metadati non richiede di leggere i dati |
| Vista per community riconosciuta dal nome `DATAMART_COMM<id>_POST_M`, community dal nome | Riconoscerla dalla presenza di colonne `id_`/`wf_`, community da un'opzione | L'id della community serve per le etichette e sta già nel nome; un errore d'uso è più chiaro di una mappa vuota |
| Un campo per coppia origine e id, con le colonne per ruolo (valore, `_plain`, `_delta`) | Una riga per colonna | È il campo che interessa a chi scrive una vista; le colonne restano tutte visibili |
| Etichette solo con `--labels`, per i campi del post e delle schermate di workflow | Solo i campi del post; etichette automatiche quando `pynteracta_profile` è impostato | Interacta si contatta solo quando serve; le schermate stanno nella stessa definizione del post, quindi non serve una chiamata in più |
| Le etichette dei campi `wf` si leggono da una facciata pubblica di `pynteracta`, da aggiungere con una sua spec prima di questa parte | Convalidare da sé il DTO generato del `workflowDefinition` | Scelta del maintainer durante il piano: RNF-012 chiede l'interfaccia pubblica, e il DTO generato non ha una facciata stabile |
| Se le etichette non arrivano, mappa senza etichette, avviso su stderr, uscita 0 | Uscita con i codici 3, 4, 5; nuovo codice dedicato a Interacta | Le etichette sono facoltative (RF-009): la mappa resta utile anche senza |
| `catalog list` senza opzioni elenca tutti e due i dataset; un dataset configurato negato o assente fa uscire con 5, senza elenco parziale | Uscita parziale con avviso; solo il dataset di lettura per impostazione predefinita | Un elenco parziale si scambia facilmente per completo, soprattutto da un agente o da uno script |
| `catalog schema` e `catalog fields` cercano nel dataset di lettura; `--dataset custom` per il personalizzato; mai in tutti e due | Predefinito sul personalizzato; ricerca in tutti e due | Le viste del datamart, comprese quelle per community, stanno nel dataset di lettura; nessuna ambiguità tra oggetti con lo stesso nome |
| Colonne annidate: in tabella una riga per colonna con percorso puntato; in JSON struttura annidata | Solo il primo livello, con il tipo composto come testo | Chi scrive una vista ha bisogno dei percorsi dei sottocampi |
| La tabella di metadati dei campi e la vista delle colonne delle schermate presenti nel datamart non si usano | Usarle come fonte di etichette senza Interacta | Il PRD chiede di ricavare la mappa dai nomi; le tabelle osservate sono vuote e leggere la vista richiede una query con costo |
| I campi link hanno due ruoli propri, testo (`_label`) e indirizzo (`_url`), riconosciuti solo quando ci sono tutte e due le colonne; dal nome dalla colonna si toglie l'infisso `_column_<id>` del campo | Lasciare la seconda colonna tra le fisse; riconoscere `_label` e `_url` anche da sole | Correzione dopo la prova sul datamart reale (T13), approvata dal maintainer: un campo link stava metà tra i campi e metà tra le colonne fisse. Una colonna sola con quel suffisso può essere un campo qualsiasi la cui etichetta finisce con quelle parole |

## Verifica manuale

Nessuna obbligatoria: tutti i criteri si dimostrano con BigQuery e `pynteracta` simulati. Come per
la spec 03, un test di integrazione facoltativo, fuori dal giro normale, può elencare i due
dataset e mappare una vista per community di un progetto reale indicato da variabili d'ambiente
(RNF-009).

Esito della prova sul datamart reale (T13, 2026-12-14): i tre comandi riescono sul dataset di
lettura e le etichette arrivano anche per i campi delle schermate del workflow. La prova ha
trovato i campi link e l'infisso `_column_<id>`, corretti con 04-C15 (T15). Il dettaglio, in soli
conteggi, è in `tasks.md`.

## Domande aperte

Nessuna.
