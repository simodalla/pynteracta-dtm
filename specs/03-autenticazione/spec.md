# 03 – Autenticazione

Stato: chiusa
Branch: `spec_03_autenticazione`
Requisiti del PRD: RF-002, RF-003, RF-004, RF-005; toccati RF-014, RF-023, RF-023a, RNF-001,
RNF-002, RNF-003, RNF-007, RNF-009, RNF-011, RNF-012; questioni aperte "Scope OAuth" e "Durata
reale della sessione"
Dipende da: spec 02 (chiusa): profilo risolto con `google_client_id`, `session_store`,
`session_dir`, codici di uscita 0–3; spec 19 di `pynteracta` (chiusa, rilasciata in 0.20.0):
login Google riusabile da altri pacchetti. Lascia pronto per le spec del catalogo e della lettura
(RF-006…RF-014), che ricevono dalla libreria credenziali e client BigQuery già autenticati

## Scopo

Chi usa `pynteracta-dtm` si collega al datamart con il proprio utente Google dell'ente: sulla
postazione dal browser, sul server senza browser. La sessione resta nel portachiavi di sistema o,
solo se il profilo lo chiede, in un file a permessi stretti; lo stato si legge, la sessione si
chiude e, quando Google la rifiuta, lo strumento lo dice con un codice dedicato. Le spec
successive ottengono dalla libreria credenziali pronte per BigQuery senza occuparsi del login.

## Comportamento attuale

Nessuno: funzione nuova. Il profilo dice già quale client OAuth usare (`google_client_id`) e dove
starà la sessione (`session_store`, `session_dir`), ma nessun comando li usa: non esistono login,
sessione né chiamate a Google o a BigQuery (spec 02). La CLI non scrive log.

## Comportamento

### Chi la usa

- **Operatore**, sulla propria postazione: fa il login dal browser, controlla lo stato, chiude la
  sessione.
- **Gestore del server**: fa il login senza browser per l'utenza di servizio, con la sessione su
  file; i timer controllano la sessione con `auth status --check` e leggono il codice di uscita.
- **Sviluppatore di automazioni**: fa le stesse operazioni da Python e ottiene le credenziali per
  BigQuery di un profilo.
- **Agente di programmazione assistita**: usa la sessione già aperta dall'operatore; non fa il
  login (il consenso richiede una persona davanti al browser).

### Scope e sessione

Il login chiede a Google esattamente due scope, in quest'ordine: `bigquery` (lo scope più stretto
che consente sia le letture sia la creazione di viste e la scrittura di tabelle; i limiti sulle
scritture restano quelli di RNF-004) ed `email` (per mostrare con quale account si è collegati).
Google scrive gli scope concessi in forma propria e in ordine variabile: lo strumento li confronta
come insieme, riconoscendo la forma estesa di `email`. Se uno dei due manca, il login fallisce.

C'è una sessione per profilo. Contiene il refresh token, l'email dell'account e la data del
login; è distinta da quella di `pynteracta`, anche quando i due strumenti usano lo stesso client
OAuth e lo stesso account.

### Il client OAuth

Il client è il "Desktop" dell'ente: l'id sta nel profilo (`google_client_id`), il secret mai. Al
primo login il secret si fornisce in uno di due modi:

- `--client-file <percorso>`: il file JSON del client scaricato dalla console di Google; lo
  strumento ne legge id e secret. Se l'id del file è diverso da `google_client_id` del profilo, il
  login si ferma con un errore di configurazione, prima del browser;
- un prompt nascosto, se il secret non è già custodito e il file non è indicato.

Il secret è custodito accanto alla sessione (portachiavi o file, sotto) e riusato ai login
successivi; `--replace-client-secret` lo chiede di nuovo, dal file o dal prompt.

### Login dal browser

`pynteracta-dtm auth login`:

1. risolve il profilo; servono `google_client_id`, `project` e `read_dataset`. Se ne manca uno,
   l'errore di configurazione arriva prima di aprire il browser e di qualunque richiesta di rete;
2. controlla che la custodia sia utilizzabile (portachiavi disponibile, oppure cartella e file
   della sessione con i permessi giusti) e ottiene il client secret;
3. apre il browser sull'indirizzo di consenso; se il browser non si apre, stampa l'indirizzo
   sullo standard error;
4. attende il ritorno su loopback, scambia il codice, legge l'email dell'account;
5. controlla che gli scope concessi comprendano i due chiesti;
6. prova la sessione su BigQuery leggendo i metadati del dataset di lettura del profilo: conferma
   che l'account, tramite il gruppo dell'ente, ha accesso al datamart;
7. solo se tutto riesce, salva la sessione al posto di quella eventualmente presente e stampa
   con quale account e su quale profilo si è collegati.

Se un passo fallisce, nulla è salvato: la sessione precedente, se c'era, resta com'era.

### Login senza browser

`pynteracta-dtm auth login --no-browser` serve dove non c'è un browser, di norma il server ma
anche una postazione raggiunta via SSH. Vale con tutte e due le custodie: dove sta la sessione lo
decide solo il profilo.

1. Lo strumento stampa l'indirizzo di consenso e le istruzioni: aprirlo nel browser di un'altra
   macchina, dare il consenso, copiare dalla barra degli indirizzi l'indirizzo della pagina che
   non si carica.
2. La persona incolla quell'indirizzo; il prompt non lo mostra.
3. Lo strumento ne ricava il codice (indirizzo di ritorno atteso, `state` del login, nessun errore
   riportato da Google) e prosegue dal passo 4 del login dal browser.

Un indirizzo che non supera i controlli fa fallire il login, senza richieste a Google e senza
riportare il testo incollato. Il tempo massimo di attesa (`--timeout`, predefinito 300 secondi)
vale solo per il ritorno dal browser: insieme a `--no-browser` è un errore d'uso (uscita 2).

### Custodia nel portachiavi

Con `session_store = "keychain"` (il predefinito) la sessione sta nel portachiavi di sistema, nel
servizio `pynteracta-dtm`, alla voce `google-session:<nome del profilo>`; il client secret sta
nello stesso servizio, in una voce legata all'id del client. Sono accettati i soli portachiavi
che accetta `pynteracta`: se il portachiavi manca o conserva in chiaro su file, il comando esce
con un errore di configurazione che suggerisce di installare il supporto o di usare la custodia su
file in modo esplicito. Nessun file viene scritto al suo posto (RNF-002).

### Custodia su file

Con `session_store = "file"` la sessione sta in `<session_dir>/<nome del profilo>.json`, che
contiene refresh token, email, data del login, id e secret del client.

- Se `session_dir` non esiste, il login la crea con permessi `0700`. Il file è scritto con
  permessi `0600`, in modo atomico (non esiste mai a metà).
- Prima di ogni lettura o scrittura lo strumento controlla i permessi: se la cartella concede
  qualcosa oltre al proprietario, o il file oltre a lettura e scrittura del proprietario, o se uno
  dei due non appartiene all'utente che esegue il comando, si rifiuta con un errore di
  configurazione che nomina il percorso, i permessi trovati e quelli attesi. Non legge il file e
  non corregge i permessi da solo.
- Su Windows la custodia su file non è disponibile: errore di configurazione.

### Stato

`pynteracta-dtm auth status` mostra, senza richieste di rete: profilo, custodia (portachiavi, o
percorso del file), se la sessione c'è, account e data del login. Se il portachiavi non è
leggibile o il file ha permessi sbagliati lo dice. Esce sempre con 0: descrive, non giudica.

`auth status --check` in più rinnova l'access token e ripete la prova su BigQuery del login, e
aggiunge l'esito. Esce con 0 se entrambi riescono, con 4 se la sessione manca o Google la
rifiuta, con 5 se BigQuery rifiuta l'accesso o la rete non risponde. È il controllo da mettere
in testa ai timer.

Con `--output json` lo stato è un documento JSON con gli stessi campi.

### Chiusura

`pynteracta-dtm auth logout` toglie la sessione del profilo da dove è custodita, senza rete,
anche quando il suo contenuto non è valido e lo stato invita a rifare il login. Il client secret
resta, così il login successivo non lo chiede di nuovo; `--forget-client-secret` toglie anche
quello. Con la custodia su file toglie il file, purché sia dello stesso client: un file di un
altro client, o scritto in un formato di un'altra versione, resta; uno illeggibile si elimina. Nel portachiavi il secret sta in una voce per client OAuth, condivisa dai
profili che usano lo stesso client: se un altro profilo del file usa lo stesso client con il
portachiavi, il secret resta e il comando dice quali profili lo usano.

`auth logout --revoke` revoca presso Google ed elimina comunque la sessione, anche se la revoca
fallisce (in quel caso lo dice ed esce con 5). La revoca annulla il consenso dato al client OAuth:
fa decadere anche le sessioni dello stesso account con lo stesso client tenute da `pynteracta` o
su altre postazioni. L'aiuto dell'opzione e la documentazione lo dicono.

Senza sessione, `logout` lo dice ed esce con 0.

### Sessione scaduta o revocata

Ogni comando o funzione che usa la sessione ne ottiene un access token. Se la sessione manca, o
Google la rifiuta (revocata, scaduta, password cambiata, riautenticazione periodica imposta
dall'ente), lo strumento:

- solleva dalla libreria un'eccezione dedicata alla sessione;
- nella CLI stampa che la sessione del profilo non è valida e va rifatto il login, con il comando
  `pynteracta-dtm auth login` ed esce con 4. Il comando agisce sulla stessa configurazione di
  quello fallito: ha `--profile` se il profilo non è quello corrente, `--config-file` se il file
  non è quello che si userebbe senza l'opzione, e le opzioni del profilo date sulla riga di
  comando.

Non c'è ripiego su altre credenziali: né quelle di `gcloud`, né le credenziali predefinite
dell'ambiente, né un'altra sessione.

Dentro lo stesso processo l'access token è riusato finché è valido; se Google restituisce un
refresh token nuovo durante il rinnovo, la sessione custodita è aggiornata.

### Codici di uscita

Si aggiungono a quelli di RF-023a (0 riuscita, 1 errore generico, 2 uso sbagliato, 3
configurazione):

- **4**: sessione assente, scaduta o revocata; login non riuscito (consenso negato, `state`
  diverso, tempo scaduto, scope insufficienti, client rifiutato da Google);
- **5**: errore di BigQuery (accesso negato, dataset non trovato) o di rete verso Google o
  BigQuery.

### Log

La CLI configura i log (anche quelli di `pynteracta`) sullo standard error, livello `WARNING`
salvo l'opzione globale `--log-level` o la variabile `PYNTERACTA_DTM_LOG_LEVEL` (una variabile non
valida non impedisce `--help` dei sottocomandi). Lo standard
output resta per i dati: con `--output json` contiene solo il documento JSON. La libreria non
configura i log all'importazione (RNF-011). I log riportano eventi, nomi di profilo e di voce,
esiti; mai token, secret, codici, indirizzi di consenso o di ritorno, email (RNF-001, RNF-007).

### Dalla libreria

Le stesse operazioni sono disponibili da Python su un profilo risolto: login dal browser, login
senza browser in due passi (avvio, che restituisce l'indirizzo di consenso; conclusione, con
l'indirizzo incollato), stato con e senza controllo, chiusura con e senza revoca, e le
credenziali o il client BigQuery del profilo, autenticati con la sua sessione e con il progetto
del profilo. Nessuna di queste funzioni scrive sullo standard output né legge lo standard input:
il prompt e la stampa sono della CLI. Gli errori sono eccezioni che derivano dall'eccezione base
del pacchetto, distinte per configurazione, sessione e BigQuery, così che chi chiama scelga il
proprio comportamento come la CLI sceglie il codice di uscita.

La libreria di Google per BigQuery è `google-cloud-bigquery`: entra con questa spec e la useranno
le successive.

### Documentazione

In inglese, con valori finti e riconoscibili (RNF-003):

- una pagina `docs/authentication.md`: client OAuth dell'ente e file JSON, scope chiesti e
  perché, login dal browser e senza browser, custodia nel portachiavi e su file con i permessi,
  stato e `--check` nei timer, logout e avvertenza sulla revoca, codici di uscita, log;
- la pagina di riferimento API dell'autenticazione in `docs/api/`;
- le righe che descrivono la superficie del pacchetto in `README.md` e `docs/index.md`.

## Criteri di accettazione

| Id | Criterio | Requisiti |
|---|---|---|
| 03-C01 | Con custodia nel portachiavi e Google simulato, `auth login` apre un indirizzo di consenso che chiede esattamente gli scope `bigquery` ed `email`, in quest'ordine; dopo scambio, scope e prova su BigQuery riusciti, la sessione è salvata nel servizio `pynteracta-dtm`, voce `google-session:<profilo>`, l'uscita nomina account e profilo e il codice è 0. | RF-002, RNF-002 |
| 03-C02 | Con `--client-file` valido, il secret del file è custodito e usato; con un file il cui id è diverso da `google_client_id` il comando esce con 3 prima di aprire il browser; senza file e senza secret custodito il secret è chiesto con un prompt senza eco; con un secret già custodito non è chiesto; con `--replace-client-secret` è chiesto di nuovo e sostituito. | RF-002, RNF-001 |
| 03-C03 | Se gli scope concessi da Google non comprendono `bigquery` o `email` (confrontati come insieme, `email` anche in forma estesa), il login esce con 4 e nulla è salvato; con gli stessi scope concessi in ordine diverso o in forma estesa il login riesce. | RF-002 |
| 03-C04 | Se la prova su BigQuery del dataset di lettura risponde accesso negato o dataset non trovato, il login esce con 5, nulla è salvato e il messaggio nomina progetto e dataset; un errore di rete verso BigQuery dà lo stesso esito. | RF-002, RF-023 |
| 03-C05 | Con un profilo privo di `google_client_id`, `project` o `read_dataset`, `auth login` esce con 3 e un messaggio che nomina il campo, senza aprire il browser, senza ascoltare su loopback e senza richieste di rete. | RF-002, RF-001 |
| 03-C06 | Con una sessione già custodita, un login che fallisce in qualunque passo lascia la sessione custodita identica a prima; un login riuscito la sostituisce con quella nuova. | RF-002, RF-003 |
| 03-C07 | `auth login --no-browser` stampa l'indirizzo di consenso, legge l'indirizzo di ritorno da un prompt senza eco e, se è valido, conclude il login come quello dal browser, con entrambe le custodie; un indirizzo con `state` diverso, un indirizzo di ritorno diverso, un errore di Google o un testo qualunque fanno uscire con 4, senza richieste a Google, senza salvare e senza riportare il testo incollato. | RF-003 |
| 03-C08 | Con `session_store = "file"` e `session_dir` assente, il login crea la cartella con permessi `0700` e il file `<profilo>.json` con permessi `0600`, che contiene refresh token, email, data del login, id e secret del client; la scrittura passa da un file temporaneo nella stessa cartella e non lascia mai un file parziale al posto di quello buono. | RF-003, RNF-002 |
| 03-C09 | Con `session_store = "file"`, se la cartella ha permessi più larghi di `0700`, il file più larghi di `0600`, o uno dei due appartiene a un altro utente, ogni comando di `auth` (e ogni funzione della libreria che usa la sessione) esce con 3 e un messaggio con percorso, permessi trovati e attesi, senza leggere il file e senza cambiarne i permessi. | RNF-002 |
| 03-C10 | Con `session_store = "keychain"` e portachiavi assente o rifiutato, `auth login` esce con 3 e un messaggio che suggerisce il supporto del portachiavi o la custodia su file esplicita; nessun file di sessione viene creato. | RNF-002 |
| 03-C11 | `auth status`, senza richieste di rete, mostra profilo, custodia (con il percorso per il file), presenza della sessione, account e data del login, oppure il motivo per cui la custodia non è leggibile, ed esce con 0; con `--output json` lo standard output è un documento JSON con gli stessi campi e nient'altro. | RF-004, RF-013 |
| 03-C12 | `auth status --check` rinnova l'access token e ripete la prova su BigQuery: esce con 0 se entrambi riescono, con 4 se la sessione manca o Google risponde `invalid_grant`, con 5 se BigQuery nega l'accesso o la rete non risponde; l'esito compare nell'uscita in tabella e in JSON. | RF-004, RF-005, RF-023 |
| 03-C13 | `auth logout` toglie la sessione del profilo senza richieste di rete e lascia il client secret; con `--forget-client-secret` toglie anche quello; con `--revoke` chiama la revoca di Google e toglie la sessione anche quando la revoca fallisce, uscendo in quel caso con 5; senza sessione dice che non c'è ed esce con 0. Le sessioni degli altri profili non cambiano. | RF-004 |
| 03-C14 | Quando Google rifiuta il rinnovo (`invalid_grant`) o la sessione manca, le funzioni della libreria che danno credenziali o client BigQuery sollevano l'eccezione della sessione, senza tentare altre credenziali; un comando della CLI che usa la sessione esce con 4 e un messaggio che invita a `pynteracta-dtm auth login`, con `--profile <nome>` se il profilo non è quello corrente. | RF-005, RF-023 |
| 03-C15 | In una serie di test con valori riconoscibili (refresh token, access token, codice di autorizzazione, verificatore PKCE, `state`, client secret, indirizzo di ritorno incollato, email), su login riusciti e falliti, stato, logout e rinnovo rifiutato, nessuno di questi valori compare nello standard output, nello standard error, nei log o nei messaggi delle eccezioni, tranne l'email nell'uscita di login e stato. | RNF-001, RNF-007 |
| 03-C16 | I log della CLI escono sullo standard error, al livello `WARNING` per impostazione predefinita, a quello indicato da `--log-level` o da `PYNTERACTA_DTM_LOG_LEVEL` (l'opzione vince); un livello non valido dà 2 con l'opzione e 3 con la variabile; con `--output json` lo standard output resta un documento JSON valido anche a livello `DEBUG`. Importare la libreria non configura i log. | RNF-007, RNF-011 |
| 03-C17 | Da Python, login, stato, chiusura e credenziali di un profilo sono disponibili come funzioni pubbliche, documentate nel riferimento API; nessuna scrive sullo standard output né legge lo standard input, e le loro eccezioni derivano dall'eccezione base del pacchetto. | RF-014 |
| 03-C18 | `docs/authentication.md` e la pagina di riferimento API dell'autenticazione esistono, sono nella navigazione del sito e `mkdocs build --strict` riesce; README e home citano l'autenticazione. | RF-014, RNF-003 |
| 03-C19 | I test di questa spec non chiamano Google, BigQuery né il portachiavi di sistema: browser, endpoint di Google, BigQuery e portachiavi sono simulati, e un test fallisce se durante il giro normale parte una connessione di rete. | RNF-009 |

## Casi limite

- La persona chiude il browser senza dare il consenso → nessun ritorno entro il tempo massimo,
  uscita 4, nulla salvato (03-C06).
- Consenso negato → uscita 4, nulla salvato (03-C06).
- La persona deseleziona lo scope `bigquery` nella pagina di consenso → scope insufficienti,
  uscita 4 (03-C03).
- Account giusto ma fuori dal gruppo che ha accesso al progetto → prova su BigQuery negata, uscita
  5, nulla salvato (03-C04).
- Account sbagliato (personale invece che dell'ente) → di norma prova negata, uscita 5; se ha
  accesso, il login riesce e lo stato mostra l'account, che la persona riconosce (03-C04, 03-C11).
- Client secret sbagliato → Google rifiuta il client allo scambio, uscita 4, nulla salvato; il
  messaggio suggerisce `--replace-client-secret` (03-C02, 03-C06).
- File JSON del client illeggibile, non JSON o non di tipo "Desktop" → uscita 3, senza riportarne
  il contenuto (03-C02).
- Indirizzo di ritorno di un login precedente incollato → `state` diverso, uscita 4 (03-C07).
- Interruzione con Ctrl+C durante l'attesa → nessun salvataggio, sessione precedente intatta
  (03-C06).
- Cartella della sessione con permessi `0750` o file `0644`, anche se creati dallo strumento e poi
  modificati a mano → rifiuto, uscita 3 (03-C09).
- `session_dir` è un file e non una cartella, o non si può creare → uscita 3 (03-C09).
- Contenuto del file della sessione o della voce del portachiavi non leggibile → la sessione
  risulta assente: lo stato lo dice, i comandi che la usano escono con 4 (03-C11, 03-C14);
  `logout` la toglie comunque (03-C13).
- File della sessione scritto da una versione con un altro formato → la sessione risulta assente;
  `logout --forget-client-secret` non lo elimina (03-C13).
- Sessione revocata da `pynteracta` (stesso client, stesso account) o dall'amministratore →
  `invalid_grant` al rinnovo, uscita 4 con invito al login (03-C12, 03-C14).
- Riautenticazione periodica imposta dalle politiche dell'ente → Google rifiuta il rinnovo, uscita
  4 (03-C14); la durata reale si misura nella verifica manuale.
- Due processi rinnovano insieme la stessa sessione → ognuno ottiene il suo access token; se
  Google cambia il refresh token, l'ultima scrittura vince e resta valida.
- Revoca fallita per rete → sessione tolta comunque, uscita 5, il messaggio dice che la revoca
  potrebbe non essere avvenuta (03-C13).
- Logout di un profilo senza sessione → uscita 0 (03-C13).
- Custodia su file su Windows → uscita 3 (03-C09).

## Dati personali e segreti

- **Refresh token e client secret**: custoditi solo nel portachiavi di sistema o, con
  `session_store = "file"`, nel file `0600` dentro la cartella `0700`; restano fino al logout,
  alla revoca o a un login che li sostituisce. Il secret resta dopo il logout finché non si usa
  `--forget-client-secret`.
- **Access token, codice di autorizzazione, verificatore PKCE, `state`, indirizzo di ritorno
  incollato**: solo in memoria, per la durata del login o del processo. Mai su disco.
- **Email dell'account**: custodita con la sessione, mostrata dall'uscita di login e stato; mai
  nei log né nei messaggi d'errore.
- **Indirizzo di consenso**: contiene `state`; si stampa per il login senza browser o quando il
  browser non si apre, mai nei log.
- **Log**: eventi, nome del profilo, nome della voce, esiti e codici HTTP; nessun segreto né dato
  personale (RNF-001, RNF-007).
- **File del client JSON**: letto una volta, mai copiato né riportato.
- Questa spec non legge righe del datamart: la prova su BigQuery legge solo i metadati del
  dataset di lettura.
- Test, esempi e documentazione usano client, progetti, dataset e account finti e riconoscibili
  (RNF-003).

## Requisiti nuovi

Precisazioni di requisiti esistenti, da confermare nel PRD con il task di chiusura:

- RF-002, precisato: il login chiede gli scope `bigquery` ed `email`, controlla che siano concessi
  e prova la sessione su BigQuery prima di salvarla; un login fallito non tocca la sessione
  precedente. Chiude la questione aperta "Scope OAuth".
- RF-003, precisato: il login senza browser vale con tutte e due le custodie; dove sta la sessione
  lo decide solo il profilo.
- RF-004, precisato: la chiusura toglie la sessione senza rete; la revoca presso Google è
  un'opzione esplicita, perché fa decadere il consenso al client anche per altri strumenti e
  postazioni.

Requisiti nuovi, con id provvisorio:

- RF-023b. Codici di uscita dell'autenticazione e di BigQuery: 4 sessione assente, scaduta o
  revocata, o login non riuscito; 5 errore di BigQuery o di rete. I codici successivi di RF-023
  non riusano 0–5.
- RF-025. Log della CLI sullo standard error, livello predefinito `WARNING`, con opzione globale
  `--log-level` e variabile `PYNTERACTA_DTM_LOG_LEVEL`; lo standard output resta per i dati.

Nel PRD si aggiorna anche §5: BigQuery con la libreria `google-cloud-bigquery` (scelta confermata
da questa spec); e la questione aperta sulla durata della sessione riporta l'esito della verifica
manuale.

## Fuori ambito

- Service account, credenziali di `gcloud` e credenziali predefinite dell'ambiente (PRD §7).
- Catalogo, query, anteprima e ogni lettura di righe: spec del catalogo e della lettura. Qui la
  libreria BigQuery serve solo alla prova sui metadati del dataset di lettura e a fornire il
  client.
- Cache dell'access token tra processi diversi: ogni processo rinnova la propria.
- Più account sullo stesso profilo: si usano profili diversi.
- Riuso o migrazione della sessione o del client secret di `pynteracta`.
- Prova automatica della durata della sessione: verifica manuale.
- Uscita `yaml` ed `--export` per i comandi `auth`: lo stato non è un dato da esportare.
- Custodia su file su Windows.
- Modifiche all'interfaccia pubblica di `pynteracta`: quella della 0.20.0 basta (RNF-012).

## Decisioni

| Decisione | Alternative scartate | Motivo |
|---|---|---|
| Scope `bigquery` + `email` per tutti | `bigquery.readonly` di default e `bigquery` a richiesta; solo `bigquery` | `bigquery.readonly` non consente `tables.insert` né `jobs.insert`, quindi né `views deploy` né `tables materialize`; un solo login per tutto lo strumento; `email` serve allo stato (RF-004). Le scritture restano chiuse da RNF-004 |
| Una sessione per profilo: servizio `pynteracta-dtm`, voce `google-session:<profilo>` | Una sessione per client OAuth; una sola sessione | Profili diversi possono usare account diversi; il nome del profilo non è un dato personale e può stare nei log |
| Client secret da file JSON del client o da prompt nascosto, custodito accanto alla sessione, sostituibile | Solo file JSON; anche da variabile d'ambiente | Come `pynteracta`; una variabile porterebbe il secret nelle unit dei timer e nell'ambiente dei processi |
| Convalida prima di salvare: scope concessi, poi metadati del dataset di lettura | Solo scope; nessun controllo | Un account senza accesso al datamart lo scopre al login, non al primo comando; costo nullo (metadati, nessuna query) |
| `google-cloud-bigquery` come libreria di BigQuery | REST con il trasporto di `pynteracta` | Tipi, paginazione, job, prova a secco, tetto ai byte ed export Arrow già pronti per le spec successive; chiude la scelta che il PRD rimandava alla prima spec che usa BigQuery |
| `logout` toglie la sessione; `--revoke` revoca | Revoca di default con un'opzione per non revocare; sempre revoca | Scelta del maintainer: la revoca fa decadere anche la sessione di `pynteracta` con lo stesso client e account; resta disponibile ma esplicita. Precisa RF-004, ancora da confermare |
| `status` senza rete, `--check` con rinnovo e prova su BigQuery | Sempre con rete; solo locale | Come `pynteracta`; `--check` con codici 0/4/5 è il controllo per i timer |
| Codici 4 (sessione e login) e 5 (BigQuery e rete) | Solo 4, il resto 1 | RF-023 chiede codici distinti per sessione scaduta ed errore di BigQuery; il 5 serve già alla prova del login |
| Login senza browser con entrambe le custodie | Solo con la custodia su file | Serve anche su postazioni Linux senza browser o via SSH; la custodia resta una scelta del profilo |
| Custodia su file: un file `<profilo>.json` con sessione e client, cartella creata `0700`, permessi controllati a ogni accesso e mai corretti | Sessione e secret in file separati | Un solo file da custodire sul server; correggere i permessi in silenzio nasconderebbe un'esposizione già avvenuta (RNF-002) |
| Un login riuscito sostituisce la sessione senza chiedere; un login fallito non la tocca | Conferma prima di sostituire | Nessun passo interattivo in più; la sessione buona non si perde per un tentativo fallito |
| `structlog` entra ora: log su stderr, `WARNING`, `--log-level` e `PYNTERACTA_DTM_LOG_LEVEL` | Log silenziati | `pynteracta` scrive log con `structlog` che, senza configurazione, finirebbero sullo standard output e romperebbero l'uscita JSON; serve comunque per RNF-007 |
| `--forget-client-secret` lascia il secret del portachiavi se un altro profilo usa lo stesso client OAuth (emersa in revisione, dopo l'approvazione) | Toglierlo comunque; una voce del secret per profilo | La voce del secret è per client, come in `pynteracta`: toglierla chiuderebbe in silenzio le sessioni degli altri profili. Una voce per profilo richiederebbe di aggirare le funzioni pubbliche di `pynteracta` (RNF-012) |
| Correzioni della seconda revisione (emerse dopo l'approvazione): invito al login con `--config-file` e le opzioni del profilo date; `logout` che toglie anche una sessione non valida; `--timeout` rifiutato con `--no-browser`; file di un altro formato lasciato da `--forget-client-secret` | Invito con il solo `--profile`; sessione non valida lasciata; `--timeout` ignorato in silenzio; file illeggibile sempre eliminato | Il comando suggerito deve funzionare così com'è; lo stato invita a rifare il login, ma la chiusura deve poter togliere la voce; un'opzione senza effetto inganna chi scrive i timer; un file di una versione più recente contiene una sessione valida |
| Prova di durata (punto 4 della verifica manuale) rinviata come debito dopo la chiusura (decisa durante T14, dopo l'approvazione) | Tenere aperta la spec per almeno 24 ore | Non copre criteri: l'uscita 4 su sessione decaduta è provata dai test (03-C14); risponde solo alla questione aperta del PRD, che resta aperta fino all'esito |
| Nessun ADR | ADR per lo scope o per RF-004 | Le sezioni del PRD toccate sono ancora da confermare: la spec le conferma precisandole, come la spec 02 con RF-001 |

## Verifica manuale

I test simulano browser, Google, BigQuery e portachiavi (RNF-009). Si provano a mano, con il
client "Desktop" dell'ente e il datamart reale, perché dipendono dal consenso reale di Google, dal
portachiavi del sistema e dai permessi del progetto:

1. macOS, custodia nel portachiavi: `auth login` dal browser con `--client-file`, `auth status`,
   `auth status --check`, `auth logout`; la sessione di `pynteracta` continua a funzionare.
2. Linux (server), custodia su file: `auth login --no-browser` con l'indirizzo aperto su un'altra
   macchina; permessi di cartella e file; rifiuto dopo un `chmod 0644` sul file; `auth status
   --check` lanciato da un timer.
3. Account senza accesso al progetto: login rifiutato con 5, nulla salvato.
4. Durata della sessione: `auth status --check` riuscito dopo almeno 24 ore dal login, e di nuovo
   dopo il periodo di riautenticazione previsto dalle politiche dell'ente, se c'è; se la sessione
   decade, l'uscita è 4 con invito al login (questione aperta del PRD).

Gli esiti si riportano qui, senza token, codici, secret né email.

Esiti (dettagli in `tasks.md`, T14):

- Punto 1, 2026-12-11 e 2026-12-12: riuscito, compreso il test di integrazione.
- Punto 2, 2026-12-11 e 2026-12-12: riuscito sul server, con il pacchetto installato dal wheel;
  timer con esecuzioni riuscite fino a circa 12 ore e mezza dopo il login.
- Punto 3, 2026-12-12: riuscito, uscita 5 e nulla salvato.
- Punto 4: rinviato come debito dopo la chiusura della spec. Il timer del server resta attivo; la
  questione aperta del PRD sulla durata della sessione resta aperta finché non c'è l'esito.

## Domande aperte

Nessuna.
