# PRD – pynteracta-dtm

Origine: scritto il 2026-12-08 dalla discussione di avvio del progetto, prima di `/sddpa:init`
Stato: bozza da confermare

Ogni sezione porta "Da confermare" finché il maintainer non la conferma. Il documento è pubblico
come il resto del repository: non contiene id di progetto, id di community, nomi di campi o
indirizzi di un ente reale (RNF-003). Dove serve un esempio, i valori sono segnaposto.

## 1. Scopo

Da confermare.

`pynteracta-dtm` è una libreria Python 3.12+ e un client a riga di comando, non ufficiali, per il
datamart BigQuery che la piattaforma Interacta™ mette a disposizione dei propri clienti. Affianca
[`pynteracta`](https://github.com/simodalla/pynteracta), il client dell'API REST, e ne dipende.

Il datamart ha due dataset: uno **di lettura**, con le viste fornite da Interacta, e uno
**personalizzato**, in cui l'ente può creare viste e tabelle proprie a partire dal primo. I nomi
dei due dataset sono configurazione del profilo (RF-001).

Lo strumento serve a tre cose:

1. **Leggere ciò che l'API non espone**, per esempio una vista globale dei task di tutte le
   community, con tipi espliciti, anteprima controllata ed esportazione su file.
2. **Gestire le viste personalizzate come file**: ogni vista è un file SQL in un repository dei
   contenuti dell'ente; lo strumento le importa, le verifica, le confronta e le pubblica. È anche
   il modo in cui un agente di programmazione assistita prepara una vista su richiesta: scrive il
   file, lo strumento lo prova e lo pubblica (RF-024).
3. **Eseguire su un server operazioni pianificate**: verifica delle viste dopo la ricostruzione
   notturna del datamart, materializzazione di viste in tabelle, esportazioni.

Lo strumento è generico: nulla di ciò che è proprio di un ente sta nel pacchetto. Viste,
dichiarazioni e convenzioni dell'ente stanno nel **repository dei contenuti**, separato e di
norma privato (RF-015).

La superficie è sincrona.

## 2. Attori e ruoli

Da confermare, tranne il gestore del server, confermato con la spec 14 per l'installazione.

| Attore | Ruolo o gruppo | Cosa può fare |
|---|---|---|
| Operatore | usa la CLI `pynteracta-dtm` sulla propria postazione, con il proprio utente Google | configura profili, fa il login, esplora il catalogo, interroga ed esporta, gestisce le viste del repository dei contenuti |
| Sviluppatore di automazioni | usa la libreria da Python | istanzia il client, legge righe e schemi, compone script propri (per esempio report e notifiche, che restano fuori dallo strumento: §7) |
| Agente di programmazione assistita | agisce per conto dell'operatore che lo avvia, con la sua identità | usa la CLI seguendo la guida (RF-024): esplora il catalogo, scrive i file delle viste, lancia la verifica; la pubblicazione chiede conferma (RF-019). Non ha un canale di scrittura proprio verso BigQuery |
| Utenza di servizio | utente Google dell'ente non personale, usato sul server | esegue i comandi pianificati con la sessione salvata sul server (RF-003) |
| Gestore del server | chi installa lo strumento sul server | installa una versione precisa, la aggiorna di proposito e può tornare alla precedente (RNF-013), fa il login senza browser dell'utenza di servizio, custodisce il file della sessione, configura i timer che lanciano i comandi |
| Amministratore dell'ente | gestisce utenti e gruppi Google e il client OAuth | concede l'accesso al progetto BigQuery tramite il gruppo previsto, fornisce il client OAuth "Desktop", decide le politiche di sessione |
| Datamart BigQuery | sistema esterno | espone i due dataset e decide i permessi, che lo strumento non aggira; ricrea le viste di lettura secondo i propri tempi |
| Interacta, tramite `pynteracta` | sistema esterno, facoltativo | fornisce le definizioni dei post da cui leggere le etichette dei campi (RF-009) |

## 3. Requisiti funzionali

Da confermare, tranne RF-001, RF-001a, RF-014 e RF-023a, confermati dal maintainer con la spec
02, RF-002…RF-005, RF-023b e RF-025, confermati con la spec 03, RF-006…RF-009, confermati con la
spec 04, RF-010, RF-011, RF-013 e RF-023c, confermati con la spec 05, RF-015…RF-018, RF-023d e
RF-024, confermati con la spec 06, RF-019, RF-020 e RF-023e, confermati con la spec 07, RF-021,
confermato con la spec 08, RF-022, confermato con la spec 09, RF-012, confermato con la spec 10, e
RF-026 e RF-027, confermati con la spec 12. Uno per funzione; il dettaglio arriva con le spec che li
toccano.

### Configurazione e autenticazione

- RF-001. Profili e configurazione: file proprio nella cartella di configurazione dell'utente,
  con precedenza valori predefiniti < file < variabili d'ambiente < opzioni della CLI, come in
  `pynteracta`. Un profilo indica almeno: progetto BigQuery, dataset di lettura, dataset
  personalizzato, client OAuth dell'ente, dove sta la sessione (RNF-002), tetto ai byte per query
  (RNF-006), cartella del repository dei contenuti e, facoltativo, il profilo `pynteracta` da
  usare per le etichette (RF-009). Il file è `config.toml` nella cartella `pynteracta-dtm` della
  configurazione dell'utente (XDG anche su macOS), spostabile con `PYNTERACTA_DTM_CONFIG_FILE` o
  `--config-file`; ogni campo ha una variabile `PYNTERACTA_DTM_<CAMPO>` e un'opzione globale. Il
  tetto predefinito è 1 GiB e la sessione sta per impostazione predefinita nel portachiavi. Le
  chiavi sconosciute e i valori di forma sbagliata sono rifiutati senza toccare il file (spec 02).
  Con la spec 05 il profilo aggiunge `max_rows`, righe al più mostrate a video da query e
  anteprime (predefinito 100, intero positivo), e `hidden_columns`, colonne che l'anteprima non
  mostra (elenco vuoto per impostazione predefinita; nomi separati da virgole in `config set`,
  nelle variabili e nelle opzioni). Per questi due campi variabile e opzione possono solo
  stringere il limite (ADR 0001): `hidden_columns` effettivo è l'unione degli elenchi di file,
  variabile e opzione; `max_rows` effettivo è il minimo tra il valore del file (o il
  predefinito) e quelli di variabile e opzione. Si allentano solo nel file.
  Con la spec 09 il profilo aggiunge `export_dir`, la cartella in cui `export run` scrive i file
  (RF-022): un percorso con le regole di `content_dir`, senza predefinito, con le stesse sorgenti
  e la stessa precedenza degli altri campi.
- RF-001a. Profilo risolto in chiaro: un comando mostra il profilo effettivo, campo per campo,
  con la provenienza di ogni valore (predefinito, file, variabile d'ambiente, opzione della CLI).
- RF-002. Login Google dal browser, sulle postazioni: lo stesso flusso di `pynteracta` (PKCE,
  ritorno su loopback, client OAuth "Desktop" dell'ente) con lo scope necessario a BigQuery. La
  sessione è distinta da quella di Interacta e sta nel portachiavi di sistema. Il login chiede gli
  scope `bigquery` ed `email`, controlla che siano concessi e prova la sessione su BigQuery prima
  di salvarla; un login fallito non tocca la sessione precedente (spec 03).
- RF-003. Login senza browser, sul server: lo strumento stampa l'indirizzo di consenso; la
  persona lo apre altrove e incolla nel terminale l'indirizzo a cui Google la rimanda. La sessione
  nasce sul server e sta in un file a permessi stretti, solo se il profilo lo chiede in modo
  esplicito (RNF-002). Il login senza browser vale con tutte e due le custodie: dove sta la
  sessione lo decide solo il profilo (spec 03).
- RF-004. Stato e chiusura della sessione: mostrare con quale account si è collegati e se la
  sessione è valida; chiuderla togliendola da dove è salvata, senza rete. La revoca presso Google
  è un'opzione esplicita, perché fa decadere il consenso al client anche per altri strumenti e
  postazioni (spec 03).
- RF-005. Sessione scaduta o revocata: lo strumento la riconosce (compresa la scadenza imposta
  dalle politiche di riautenticazione dell'ente), lo dice con un messaggio che indica di rifare il
  login ed esce con un codice dedicato (RF-023). Nessun ripiego su altre credenziali. Durata
  osservata (prova della spec 03, chiusa il 2026-12-13): con il client dell'ente la sessione su
  file del server è rimasta valida per oltre 36 ore dal login, con un controllo ogni ora sempre
  riuscito; la riautenticazione periodica della console di Google Cloud non l'ha interrotta. Un
  periodo più lungo imposto dall'ente si vedrebbe come uscita 4 dei timer.

### Catalogo

- RF-006. Elenco di tabelle e viste dei due dataset, con tipo e data di creazione. Il comando è
  `catalog list`: senza opzioni elenca tutti e due i dataset (solo quello di lettura se il
  profilo non ha il personalizzato), con `--dataset read|custom` uno solo. Un dataset negato o
  assente fa uscire con 5 senza elenco parziale. Si leggono solo i metadati con l'API di
  BigQuery: nessuna query, nessun job, nessun costo (spec 04).
- RF-007. Schema di una tabella o vista: colonne, tipi, colonne annidate. Il comando è
  `catalog schema <nome>`, che cerca nel dataset di lettura, o nel personalizzato con
  `--dataset custom`, mai in tutti e due; le colonne annidate hanno in tabella il percorso
  puntato e in JSON la struttura annidata (spec 04).
- RF-008. Mappa campo ↔ colonna delle viste per community: lo strumento distingue le colonne
  fisse da quelle dei campi, riconosce dal nome l'id del campo, la sua origine (campo del post o
  campo di una schermata di workflow) e le varianti di testo semplice e formattato, e indica i
  campi a valori multipli. La mappa si ricava dai soli nomi delle colonne, perché nel datamart può
  non esserci una tabella che la fornisce. Il comando è `catalog fields <vista>` (dataset di
  lettura per impostazione predefinita). Le viste per community si riconoscono dal nome
  `DATAMART_COMM<id>_POST_M`, da cui viene l'id della community; un altro nome è un errore d'uso
  (codice 2). Le colonne dei campi hanno la forma `id_<id>_<nome>` (campo del post) o
  `wf_<id>_<nome>` (campo delle schermate del workflow), con i suffissi `_plain` e `_delta` per le
  varianti di testo semplice e formattato e la coppia `_label`/`_url` per testo e indirizzo dei
  campi link; dal nome si toglie la coda `_column_<id>` del campo; un campo a valori multipli ha
  la colonna ripetuta (`ARRAY<STRUCT<…>>`). La mappa dà un campo per coppia origine e id, con le
  colonne per ruolo, e le colonne fisse a parte (spec 04).
- RF-009. Etichette da Interacta, facoltative: con un profilo `pynteracta` configurato, la mappa
  di RF-008 si arricchisce con etichette e tipi presi dalle definizioni dei post. Senza, tutto il
  resto funziona lo stesso. Le etichette si chiedono con `--labels` e usano il profilo
  `pynteracta` indicato da `pynteracta_profile`: i campi del post vengono dalla definizione del
  post della community, quelli delle schermate del workflow dalla stessa definizione
  (`pynteracta` ≥ 0.21.0). Un campo assente dalla definizione è segnato come non trovato. Se le
  etichette non arrivano (profilo assente o non valido, sessione di Interacta scaduta, Interacta
  che non risponde) la mappa resta senza etichette, un avviso con il motivo va sullo standard
  error e il comando esce con 0 (spec 04).

### Lettura

- RF-010. Query SQL di sola lettura: prova a secco con stima dei byte, tetto ai byte (RNF-006),
  rifiuto di ogni istruzione che non sia una lettura. Comando `query`, con il SQL come argomento
  o da `--file` (anche dallo standard input). La sola lettura si controlla due volte: in locale,
  analizzando il testo nel dialetto BigQuery (una sola istruzione `SELECT`, anche con `WITH` e
  operazioni insiemistiche; il resto, compreso il testo non analizzabile, è rifiutato con codice
  2), e con la prova a secco, che deve dire `SELECT`. Una stima oltre `max_bytes_billed` non
  parte (codice 6, RF-023c); il job porta comunque il tetto e non ha tabella di destinazione. Il
  dataset predefinito della query è quello di lettura. `--dry-run` mostra tipo d'istruzione,
  stima, tetto e superamento senza eseguire. A video si mostrano al più `max_rows` righe
  (RF-001), con un avviso su standard error quando ne mancano; l'opzione `--max-rows` del
  comando solo abbassa (spec 05).
- RF-011. Anteprima di una tabella o vista: poche righe, con tetto alle righe ed elenco
  configurabile di colonne da non mostrare (RNF-008). Comando `preview`, sul dataset di lettura
  o con `--dataset custom` su quello personalizzato; 10 righe di norma, mai più di `max_rows`.
  Una tabella si legge con l'API delle righe, senza query né costo; una vista con una query
  limitata alle righe chieste, che passa da prova a secco e tetto. Le colonne di
  `hidden_columns` (RF-001) non si mostrano né si esportano; il confronto è sui nomi di primo
  livello, senza distinzione di maiuscole, e se le colonne nascoste sono tutte il comando esce
  con 2 (spec 05).
- RF-012. Letture tipizzate sulle viste globali del datamart, con modelli espliciti. La prima è
  la vista globale dei task; le altre (post, storico degli stati di workflow, e così via) arrivano
  con le spec che le introducono. Con la spec 10: `tasks list` elenca i task di tutte le community
  in ordine di id, con filtri su stato, community, utente o gruppo assegnatario, post, scadenza e
  ultima modifica (valori come parametri della query, mai nel testo SQL), esclusi i cancellati
  salvo richiesta; `tasks get` ne mostra uno per id, anche cancellato, e un id inesistente esce
  con 1. Si leggono `FACT_TASK` e, per la community del post, `DATAMART_STATI_ACTUAL_CORE`; i
  campi hanno nomi inglesi e tipi espliciti, `due_at` viene da `DATA_ASSEGNAZIONE` e `state` dalla
  data di evasione. Nomi ed email degli assegnatari (`DIM_UTENTE`, `DIM_GROUP`) si leggono solo
  con `--names`. Le date della vista sono in UTC: da Python istanti con fuso UTC, a video nel fuso
  della macchina o di `--timezone`, nei file in UTC salvo `--timezone`. Prima della query lo
  strumento controlla dai metadati colonne e tipi delle viste usate. Da Python `list_tasks`,
  `iter_tasks`, `get_task` ed `export_tasks`; i modelli di `pynteracta` non si riusano. Con la spec
  12 `tasks list` in tabella mostra di norma solo `task_id`, `post_id`, `title`, `state`, `due_at`,
  `assignee_user_id`, `assignee_group_id` e `community_id`, con `--names` anche i quattro campi dei
  nomi, sempre meno quelli nascosti; JSON, file esportati e `tasks get` hanno tutti i campi
  visibili. Altri campi si chiedono con `--fields` (RF-026).
- RF-013. Output ed esportazione: in tabella o JSON a video; su file in `csv`, `json`, `yaml` e
  `parquet`, con il formato dedotto dall'estensione e un'opzione per forzarlo, come in
  `pynteracta`. I valori annidati restano strutturati in JSON, YAML e Parquet e diventano una
  stringa JSON in CSV. Con la spec 05 `--export` ed `--export-format` stanno su `query` e
  `preview`: `query` esporta tutte le righe a pagine, senza `max_rows`; `preview` le righe
  dell'anteprima. Date in ISO 8601, `NUMERIC` come testo in JSON e YAML, `BYTES` in base64,
  Parquet con lo schema tipizzato di BigQuery. YAML e Parquet chiedono gli extra `yaml` e
  `parquet` (o `export`); senza la libreria il comando esce con 3 prima di ogni richiesta. Il
  file compare solo a scrittura completata; uno non scrivibile dà codice 1. Con la spec 12
  `--output table|json`, in breve `-o`, si scrive prima del comando o dopo; dopo, solo sui comandi
  in cui ha effetto. La precedenza è: opzione dopo il comando, opzione prima, variabile
  `PYNTERACTA_DTM_OUTPUT`, `table`; una variabile non valida dà 3 quando deciderebbe il formato, che
  non cambia mai da solo. Se lo standard output non è un terminale, le tabelle hanno la larghezza
  che serve, con una riga di testo per riga di dati e valori interi, e il JSON sta su una riga. Nelle
  tabelle i byte hanno un'unità binaria; in JSON e nei comandi `config` restano interi. Errori e
  avvisi sono sempre in testo.
- RF-026. Scelta dei campi: `tasks list`, `tasks get` e `preview` accettano `--fields`, un elenco di
  nomi separati da virgole che limita i campi letti, mostrati ed esportati e ne decide l'ordine, senza
  allargare i limiti di RNF-008. Un campo inesistente, nascosto da `hidden_columns` o personale senza
  `--names`, e un elenco senza nomi, danno codice 2 senza leggere righe. Da Python la stessa scelta è
  il parametro `fields` (spec 12).
- RF-014. Libreria: le stesse funzioni della CLI sono disponibili da Python, con righe e schemi
  restituiti come oggetti tipizzati.

### Viste come file

- RF-015. Repository dei contenuti: una cartella, indicata dal profilo o da un'opzione, con i
  file SQL delle viste (uno per vista), le dichiarazioni di tabelle ed esportazioni (RF-021,
  RF-022) e le convenzioni dell'ente. Le viste stanno in `views/`, senza sottocartelle: il nome del
  file senza `.sql` è quello della vista, e sono ammessi tutti i nomi che BigQuery ammette. Il file
  ha un'intestazione facoltativa, un commento `/* pynteracta-dtm … */` in testa con TOML e la sola
  chiave `description`, e poi l'interrogazione, una sola lettura con i riferimenti qualificati
  almeno con il dataset. Due testi sono uguali a meno di a capo, spazi a fine riga e righe vuote in
  testa e in coda; un'intestazione rimasta nel SQL pubblicato non conta come SQL. Il comando
  `content init` prepara una cartella nuova con `views/`, la traccia `AGENTS.md` per le convenzioni
  dell'ente (RF-024) e un `CLAUDE.md` che la richiama; non sovrascrive mai ciò che esiste (spec
  06). Le dichiarazioni delle tabelle stanno in `tables/`, che `content init` crea anche in una
  cartella preparata prima (spec 08). Le dichiarazioni delle esportazioni stanno in `exports/`,
  che `content init` crea allo stesso modo (spec 09).
- RF-016. `views pull`: importa nei file le viste che esistono già nel dataset personalizzato,
  tutte o quelle nominate. Solo viste standard in SQL standard: le materializzate e quelle in SQL
  legacy si saltano con un avviso. Un file diverso dal pubblicato non si tocca, salvo `--force`. Gli
  esiti sono scritta, invariata, diversa, sostituita e saltata; un nome che non è una vista
  standard pubblicata dà 2 senza scrivere file (spec 06).
- RF-017. `views check`: prova a secco ogni vista del repository, senza costi, e dice quali non
  sono valide e perché. Ogni file passa dal controllo locale (nome, intestazione, una sola lettura,
  nessun ciclo di dipendenze) e poi dalla prova a secco, senza dataset predefinito e con il tetto
  ai byte; una stima oltre il tetto è segnalata ma non rende la vista non valida. Con `--published`
  prova invece le viste pubblicate: serve soprattutto dopo la ricostruzione notturna del datamart,
  quando una colonna può aver cambiato nome. Con almeno una vista non valida esce con 7 (RF-023d)
  (spec 06). Per un file la cui vista è già pubblicata un avviso elenca le colonne tolte, aggiunte e
  con il tipo cambiato, senza toccare l'esito; un file che restituisce una colonna senza nome non è
  valido (spec 07). L'avviso distingue due casi: il file che cambierebbe le colonne, e le colonne
  non aggiornate, cioè una vista con il SQL uguale al file di cui BigQuery riporta colonne che non
  restituisce più, perché è cambiato ciò che legge. Nel secondo caso dice che la vista restituisce
  già le colonne nuove e indica il rimedio di RF-019; le colonne e l'indicazione del caso arrivano
  anche come dati nel JSON (spec 13).
- RF-018. `views diff`: confronta i file con ciò che è pubblicato, SQL e descrizione, e mostra le
  differenze riga per riga. Gli esiti sono uguale, diversa, solo nel file, non gestita (pubblicata
  senza file) e conflitto (il nome è di un oggetto che non è una vista standard, o il file non è
  valido). Esce con 0; con `--exit-code` esce con 8 se qualcosa non è uguale (RF-023d)
  (spec 06). Per una vista diversa dice che cosa è cambiato dall'ultima pubblicazione fatta con lo
  strumento: il file, la vista pubblicata, tutti e due, o sconosciuto se manca il contrassegno di
  RF-019 (spec 07).
- RF-019. `views deploy`: pubblica nel dataset personalizzato, nell'ordine delle dipendenze
  (RF-020), tutti i file o quelli nominati. Prima fa un piano con sole letture e prove a secco: per
  ogni vista dice se è da creare, da sostituire, da contrassegnare, invariata, non valida o
  rifiutata, con le differenze, le colonne che cambiano e le viste a valle. Se anche una sola è non
  valida o rifiutata non scrive nulla. Poi chiede una sola conferma: `--yes` la salta, ma non salta
  i controlli; `--dry-run` mostra solo il piano. Contrassegna ciò che pubblica con un'etichetta che
  porta un'impronta di SQL e descrizione, così da riconoscerlo in seguito (RNF-004): una vista senza
  contrassegno si sostituisce solo se nominata con `--adopt`, una modificata a mano solo se nominata
  con `--force`. Sostituire aggiorna la vista sul posto: cambiano solo SQL, descrizione e
  contrassegno. Pubblica ciò che il piano ha mostrato; se una vista è cambiata dopo il piano la
  scrittura è rifiutata. Ogni scrittura si invia una volta (RNF-005): al primo problema si ferma,
  senza tornare indietro, e il resoconto dà l'esito di ogni vista (spec 07). Il piano prova a secco
  anche le viste uguali al file e segnala quelle con le colonne non aggiornate (RF-017), che restano
  invariate. Con `--refresh`, solo per le viste nominate, le fa aggiornare con una scrittura sul
  posto che lascia il SQL uguale al file: l'azione è da aggiornare; dopo la scrittura una rilettura
  dice se BigQuery riporta le colonne nuove (aggiornata) o ancora quelle vecchie (non aggiornata,
  che non è un errore e non si ritenta). Una vista senza contrassegno o modificata a mano si
  aggiorna solo se nominata anche con `--adopt` o `--force` (spec 13).
- RF-020. Dipendenze tra viste: lo strumento le ricava e le usa per ordinare la pubblicazione e
  per dire quali viste sono toccate da una vista non più valida. Si ricavano dal SQL: sono i
  riferimenti ad altre viste del dataset personalizzato, con o senza progetto. `views check` dice
  quali viste sono toccate da una non valida, anche tramite altre, avvisa quando una dipendenza non
  è pubblicata così come nel file e dà per non valide le viste in un ciclo (spec 06). `views deploy`
  pubblica ogni vista dopo quelle da cui dipende; se la prova a secco la rifiuta, ma dipende da una
  dello stesso piano, la prova si ripete prima del suo turno. Dopo la pubblicazione riprova le viste
  a valle di quelle sostituite: una non valida fa uscire con 7, ma non annulla la pubblicazione
  (spec 07). Riprova anche le viste a valle di quelle aggiornate con `--refresh`, e per ogni vista a
  valle valida dice se ha le colonne non aggiornate, con il rimedio se ha un file: non le scrive, e
  il codice di uscita non cambia (spec 13).

### Tabelle ed esportazioni dichiarate

- RF-021. `tables materialize`: copia una vista in una tabella del dataset personalizzato
  dichiarata nel repository dei contenuti. Due modi: sostituzione completa, oppure storico per
  data, in cui rilanciare nello stesso giorno riscrive la sola parte di quel giorno. Una tabella è
  dichiarata da `tables/<nome>.toml`, con `source` (una vista del repository), `mode` (`replace` o
  `history`), `description` e `max_bytes_billed` (che può solo abbassare il tetto del profilo), e,
  per lo storico, `date_column` (predefinita `snapshot_date`), `timezone` (predefinito UTC) e
  `retention_days` (facoltativo, la scadenza delle partizioni). La vista d'origine dev'essere
  pubblicata uguale al file e gestita (RNF-004). La sostituzione scrive tutta la tabella in
  un'unica operazione e ne accetta il nuovo schema; lo storico è partizionato per giorno sulla
  colonna data, scrive il giorno corrente nel fuso dichiarato, riscrive la sola partizione di quel
  giorno e accetta solo colonne aggiunte. Modo e colonna data di una tabella esistente non
  cambiano. Il comando mostra un piano, chiede una sola conferma (`--yes` la salta, `--dry-run`
  mostra il piano e basta) e non scrive nulla se una tabella è non valida, rifiutata od oltre il
  tetto; poi scrive una tabella alla volta e si ferma al primo errore, senza tornare indietro.
  Dopo un esito incerto rilegge una volta lo stato del job. `tables check` controlla le
  dichiarazioni con la prova a secco, senza scrivere (spec 08).
- RF-022. `export run`: esegue le esportazioni dichiarate nel repository dei contenuti, scrivendo
  ogni risultato in un file della cartella indicata, nei formati di RF-013. Il file compare nella
  destinazione solo a scrittura completata. Un'esportazione è dichiarata da
  `exports/<nome>.toml`, con `source` (una vista o una tabella dichiarata del repository),
  `format` (`csv`, `json`, `yaml` o `parquet`), `dated` e `timezone` (facoltativi: il giorno
  dell'esecuzione nel nome del file, nel fuso dichiarato, predefinito UTC) e `max_bytes_billed`
  (che può solo abbassare il tetto del profilo). L'origine si legge così come è pubblicata nel
  dataset personalizzato, con tutte le colonne e le righe; se non corrisponde al repository il
  piano lo dice con un avviso e l'esportazione procede. I file si scrivono direttamente in
  `export_dir` del profilo (RF-001), con il nome `<nome>.<estensione>` o
  `<nome>_<AAAA-MM-GG>.<estensione>`: la dichiarazione non indica cartelle né percorsi. Il comando
  non chiede conferme, perché non scrive su BigQuery: mostra un piano (`--dry-run` mostra il piano
  e basta) e non esegue nulla se un'esportazione è non valida od oltre il tetto; poi ogni
  esportazione è indipendente dalle altre, e una che fallisce lascia il suo file precedente
  com'era senza fermare le successive. Si ferma solo se la sessione non vale più o per
  un'interruzione. Non elimina mai file. `export check` controlla le dichiarazioni con la prova a
  secco, senza scrivere (spec 09).
- RF-023. Uso dai timer: codici di uscita stabili e distinti (riuscita, errore di
  configurazione, sessione scaduta, viste non valide, errore di BigQuery) e uscita in JSON, così
  che un timer possa fermare i comandi successivi e uno script esterno possa leggere l'esito.
- RF-023a. Codici di uscita già fissati: 0 riuscita, 1 errore generico, 2 uso sbagliato della
  CLI, 3 errore di configurazione. I codici successivi di RF-023 non riusano questi (spec 02).
- RF-023b. Codici di uscita dell'autenticazione e di BigQuery: 4 sessione assente, scaduta o
  revocata, o login non riuscito; 5 errore di BigQuery o di rete. I codici successivi di RF-023
  non riusano 0–5 (spec 03).
- RF-023c. Codice di uscita 6, query rifiutata per costo: la stima della prova a secco supera il
  tetto ai byte, o BigQuery ferma il job per il tetto. I codici successivi di RF-023 non
  riusano 0–6 (spec 05). Vale anche per `tables materialize`: la stima di una copia oltre il tetto
  prima di scrivere, o un job di copia fermato da BigQuery (spec 08). Vale anche per `export run`:
  la stima di un'esportazione oltre il tetto nel piano, o la prima esportazione fallita perché
  BigQuery ha fermato il job (spec 09).
- RF-023d. Codici di uscita delle viste: 7 viste non valide (`views check`); 8 differenze trovate da
  `views diff --exit-code`. I codici successivi di RF-023 non riusano 0–8 (spec 06).
  Il 7 vale anche per `views deploy` (spec 07), per `tables check` e `tables materialize` (spec
  08), per `export check` ed `export run` (spec 09). Dopo l'esecuzione `export run` esce con il
  codice della prima esportazione fallita in ordine di nome (5, 6, 1 o 2), o con 4 se la sessione
  non vale più. Il 7 vale anche per `tasks list` e `tasks get` quando una vista globale non ha le
  colonne o i tipi attesi, o una riga non è valida (spec 10).
- RF-023e. Codici di uscita di `views deploy`: 9 pubblicazione rifiutata per proteggere ciò che è
  pubblicato; 10 scrittura dall'esito incerto. I codici successivi di RF-023 non riusano 0–10
  (spec 07). Valgono anche per `tables materialize`: 9 tabella rifiutata per proteggere ciò che
  c'è, 10 scrittura dall'esito incerto; dopo l'inizio delle scritture prevale il primo fra 10, 5,
  6 e 9 (spec 08).
- RF-025. Log della CLI sullo standard error, livello predefinito `WARNING`, con opzione globale
  `--log-level` e variabile `PYNTERACTA_DTM_LOG_LEVEL`; lo standard output resta per i dati
  (spec 03).
- RF-027. Avanzamento: i comandi che attendono BigQuery mostrano sullo standard error una riga con la
  fase in corso e il tempo trascorso e, su più oggetti, quale e quanti sono; solo se è un terminale,
  e senza dati delle righe, testo SQL né valori dei filtri. La riga sparisce alla fine, prima di una
  domanda, dopo un errore e dopo un'interruzione. Lo standard output non cambia e la libreria non
  scrive l'avanzamento da sé (spec 12).

### Agente

- RF-024. Guida per l'agente: una parte generica distribuita con il pacchetto, che descrive i
  comandi e il giro "esplora, scrivi, verifica, confronta, mostra il piano, pubblica"; e una parte
  dell'ente nel repository dei contenuti, con le sue convenzioni, creata come traccia da RF-015. La parte
  generica la stampa `pynteracta-dtm guide`, in inglese, senza profilo né rete, ed è quella della
  versione installata; la parte dell'ente è l'`AGENTS.md` del repository (spec 06).
  La pubblicazione la approva una persona: l'agente le mostra il piano, usa `--yes`, `--adopt` e
  `--force` solo se lei lo chiede dopo averlo visto, e non rilancia da sé dopo un esito incerto
  (spec 07). La guida descrive anche le tabelle materializzate, con la stessa regola per il piano
  di `tables materialize` e `--yes` (spec 08). Descrive le esportazioni dichiarate: l'agente può
  sempre lanciare `export check` ed `export run --dry-run`, lancia `export run` solo su richiesta
  e non legge i file esportati di sua iniziativa (spec 09). Descrive `tasks list` e `tasks get`:
  l'agente usa `--names` solo quando la persona chiede nomi o email (spec 10). Consiglia di impostare
  `PYNTERACTA_DTM_OUTPUT=json`, dice dove si può scrivere `--output` e di chiedere con `--fields`
  solo i campi che servono (spec 12).

### Ordine di realizzazione previsto

1. Prerequisito in `pynteracta`: login Google riusabile (scope e voce di portachiavi come
   parametri, funzioni di base del login come interfaccia pubblica).
2. Configurazione e autenticazione (RF-001…RF-005), con la prova della durata della sessione
   citata nelle questioni aperte.
3. Catalogo e lettura (RF-006…RF-014, RF-026).
4. Viste come file e guida per l'agente (RF-015…RF-020, RF-024).
5. Tabelle ed esportazioni dichiarate (RF-021…RF-023).

## 4. Requisiti non funzionali

Da confermare, tranne RNF-003, RNF-009, RNF-010 e RNF-011, confermati dal maintainer con la spec
01, RNF-006 e RNF-008, confermati con la spec 05, RNF-005, confermato con la spec 08, e RNF-013 e
RNF-014, confermati con la spec 14.

- RNF-001. Segreti mai nei log: refresh token, access token, codice di autorizzazione,
  verificatore PKCE e client secret non compaiono in log, messaggi di errore o uscite della CLI.
- RNF-002. Dove sta la sessione: sulle postazioni solo nel portachiavi di sistema. Sul server, e
  solo se il profilo lo chiede in modo esplicito, in un file `0600` dentro una cartella `0700`;
  lo strumento si rifiuta di leggerlo se i permessi sono più larghi. Se il portachiavi manca non
  c'è ripiego silenzioso sul file.
- RNF-003. Nulla di un ente nel pacchetto: codice, test, esempi e documentazione non contengono
  id di progetto, id di community, nomi di campi, indirizzi o client OAuth reali. I valori di
  esempio sono finti e riconoscibili. I nomi delle viste globali fornite dalla piattaforma e delle
  loro colonne, uguali per ogni cliente, si possono citare; restano fuori nomi di progetto e
  dataset, viste per community con un id reale, colonne dei campi di un ente
  (`id_<id>_<nome>`, `wf_<id>_<nome>`) e ogni valore letto dal datamart (ADR 0002).
- RNF-004. Scritture su BigQuery chiuse: le sole scritture possibili sono creare o sostituire una
  vista che corrisponde a un file del repository dei contenuti e scrivere su una tabella
  dichiarata lì, sempre e solo nel dataset personalizzato. Mai nel dataset di lettura, mai SQL di
  scrittura libero, mai eliminazioni automatiche; viste e tabelle non gestite dallo strumento non
  vengono toccate. Una vista pubblicata è gestita se porta il contrassegno di RF-019 e l'impronta
  corrisponde a ciò che è pubblicato. Su una che non lo è si scrive solo se ha un file e, inoltre, è
  uguale al file, e allora si aggiunge il solo contrassegno, oppure una persona la indica per nome
  con `--adopt` o `--force`. Una vista senza file non si tocca mai (spec 07). Aggiornare le colonne
  di una vista (RF-019) è sostituire una vista che ha un file, e segue le stesse regole: solo se
  nominata, e solo se gestita o indicata con `--adopt` o `--force`; il SQL scritto resta uguale al
  file (spec 13). Una tabella è gestita
  se porta il contrassegno dello strumento; un nome occupato da una vista o da una tabella senza
  contrassegno non si scrive mai, e una tabella senza dichiarazione non si tocca. La copia è
  generata dallo strumento dalla dichiarazione. La scadenza delle partizioni dichiarata con
  `retention_days` è una regola dell'ente applicata da BigQuery, non un'eliminazione decisa dallo
  strumento, che non elimina mai tabelle o partizioni (spec 08).
- RNF-005. Nessuna scrittura ripetuta in automatico: una scrittura dall'esito incerto non si
  ritenta da sola; l'errore risale al chiamante. Le letture possono essere ritentate. La
  materializzazione è costruita per poter essere rilanciata da una persona senza duplicare dati
  (RF-021): la sostituzione riscrive la stessa tabella, lo storico lo stesso giorno (spec 08).
- RNF-006. Tetto ai costi: ogni query parte con un tetto ai byte fatturabili, con un valore
  predefinito prudente e modificabile nel profilo.
- RNF-007. Dati personali fuori dai log: contenuti delle righe, nomi ed email non compaiono nei
  log. I log riportano identificativi dei job, conteggi, byte ed esiti.
- RNF-008. Anteprima limitata: tetto alle righe e colonne escludibili, perché quando lo strumento
  è usato da un agente le righe mostrate arrivano al modello. Il tetto (`max_rows`) vale anche
  per le righe di `query` a video; le colonne escludibili (`hidden_columns`) valgono per
  l'anteprima e il suo export, non per le query libere. Per le letture tipizzate (spec 10)
  `max_rows` vale per le righe a video e `hidden_columns` sui nomi dei campi e delle colonne
  d'origine, a video e nell'export: un campo nascosto non si legge. Variabili d'ambiente e opzioni
  aggiungono colonne nascoste o abbassano il tetto, mai il contrario: i limiti si allentano solo
  nel file del profilo (ADR 0001).
- RNF-009. Test senza rete: i test eseguiti normalmente e dai controlli bloccanti non chiamano
  BigQuery, Google o Interacta. I test di integrazione, che usano un progetto reale, stanno in
  una cartella separata, sono esclusi dal giro normale e si lanciano solo su richiesta esplicita,
  con progetto e dataset presi da variabili d'ambiente non versionate. Leggono soltanto, tranne
  uno: con una variabile dedicata può creare nel dataset personalizzato viste di prova con un
  prefisso riservato, che non leggono dati del datamart, e alla fine elimina solo quelle create in
  quella esecuzione (spec 07). Con la stessa variabile crea anche tabelle di prova, con lo stesso
  prefisso e righe finte, ed elimina solo ciò che ha creato (spec 08).
- RNF-010. Soglie che non scendono: copertura minima 85 %, lint e tipi senza errori; non si
  allentano senza un ADR.
- RNF-011. Stesso stack e stesse convenzioni di `pynteracta`: Python ≥ 3.12, `uv`, `hatchling`,
  `pydantic` v2 e `pydantic-settings`, `typer` e `rich`, `structlog`, `platformdirs`, `tomlkit`,
  `ruff`, `ty`, `pytest`. La libreria non configura il logging all'importazione. Le convenzioni
  comuni comprendono il sito della documentazione: costruito da Zensical, in inglese alla radice e
  in italiano sotto `/it/`, con il confronto delle lingue e le build `--strict` bloccanti e senza
  indirizzi pubblicati che si rompono (ADR 0003, realizzato dalla spec 11). Comprendono anche la
  numerazione e gli strumenti dei rilasci, con le differenze dell'ADR 0004 (RNF-014).
- RNF-012. Dipendenza pulita da `pynteracta`: solo dalla sua interfaccia pubblica, con una
  versione minima dichiarata; nessun modulo privato importato. La dipendenza va in un solo verso.
- RNF-013. Distribuzione: il pacchetto si installa per nome da PyPI, senza il repository, come
  comando o come libreria. Una versione precisa si può installare di proposito e una precedente si
  può rimettere. Gli stessi file stanno nella release di GitHub di quella versione, con le note
  (ADR 0004). La versione esatta riguarda il pacchetto, non le sue dipendenze, che si risolvono
  all'installazione (spec 14).
- RNF-014. Rilasci ripetibili e approvati: un numero di versione indica sempre lo stesso contenuto e
  coincide con un tag del branch principale, che non si sposta e non si riusa. Il numero viene dai
  messaggi dei commit. Si pubblica solo se sul commit del tag passano tutti i controlli della CI e i
  test con la versione minima e con l'ultima di `pynteracta`, e solo dopo l'approvazione del
  maintainer. Nessuna credenziale di pubblicazione è conservata. Dopo un guasto riprende una
  persona, con i file già costruiti: nulla si ritenta da solo (ADR 0004). Prima della release di GitHub si controlla
  che i file su PyPI siano quelli costruiti. Il changelog ha una sezione per ogni versione, anche
  quando non ci sono cambiamenti visibili per chi usa lo strumento (spec 14).

## 5. Integrazioni esterne

Da confermare.

| Sistema | Uso | Come si collega |
|---|---|---|
| BigQuery (datamart di Interacta) | metadati, query, creazione di viste e scrittura di tabelle nel dataset personalizzato | libreria `google-cloud-bigquery`, con le credenziali dell'utente (scelta confermata con la spec 03) |
| Google OAuth | login dell'utente e rinnovo della sessione | flusso di `pynteracta`, con il client OAuth "Desktop" fornito dall'ente |
| Portachiavi di sistema | custodia della sessione sulle postazioni | tramite `pynteracta` |
| Interacta | etichette dei campi, facoltative | libreria `pynteracta`, con un suo profilo |
| Repository dei contenuti | viste, dichiarazioni, guida dell'ente | cartella locale, di norma un repository git privato |
| Timer del server | avvio dei comandi pianificati | esterno allo strumento, che non ha un proprio pianificatore |
| PyPI e release di GitHub | distribuzione del pacchetto (RNF-013) | workflow di rilascio del repository, con trusted publishing; lo strumento installato non li usa |

## 6. Dati personali trattati

Da confermare.

- **Dati letti dal datamart**: anagrafiche degli utenti Interacta (nome, cognome, email, recapiti
  telefonici, eventuale email privata, ultimo accesso), contenuti di post e commenti, assegnatari
  dei task, membri dei gruppi, e dati di comportamento per utente (visualizzazioni, reazioni,
  attività). Lo strumento li restituisce al chiamante e, nella CLI, li stampa o li esporta in
  file scelti dall'operatore; non li conserva.
- **Dati scritti su disco dallo strumento**: la sessione Google (portachiavi, o file sul server:
  RNF-002) e il file di configurazione. I file del repository dei contenuti contengono SQL e
  dichiarazioni, non dati. I file scritti da `export run` (RF-022) contengono righe del datamart,
  con tutte le colonne dell'origine: stanno in `export_dir`, sulla macchina che lancia il comando,
  e lo strumento non li elimina mai. Quali colonne esportare lo decide la vista; per quanto tenere
  i file, e chi può leggere la cartella, lo decide e lo applica l'ente, fuori dallo strumento.
  `max_rows` e `hidden_columns` non valgono per questi file, che non arrivano a video. Confermato
  con la spec 09: lo strumento non mostra righe nel piano, nel resoconto o nei log.
- **Dati scritti su BigQuery**: le tabelle materializzate (RF-021) copiano nel dataset
  personalizzato i dati della vista di origine e, nel modo con storico, li conservano nel tempo.
  Quali dati copiare e per quanto tenerli lo decide l'ente che le dichiara, con `retention_days`.
  Confermato con la spec 08: lo strumento non mostra righe nel piano, nel resoconto o nei log.
- **Dati che arrivano a un modello**: quando lo strumento è usato da un agente, le righe di
  anteprime, query e letture tipizzate entrano nella conversazione con il modello. Nomi ed email
  degli assegnatari dei task si leggono solo su richiesta, con `--names`, e la guida dice
  all'agente di chiederli solo quando la persona li vuole (spec 10). I limiti di RNF-008 riducono
  l'esposizione; la scelta delle colonne da escludere spetta all'ente. Le righe dei file
  esportati arriverebbero al modello solo se l'agente li aprisse: la guida gli dice di non farlo
  di sua iniziativa (RF-024), ed è una regola di comportamento, non una barriera.
- **Log**: nessun dato personale (RNF-007).

## 7. Fuori ambito

Da confermare.

- Report e notifiche: composizione di documenti (PDF, Excel), invio di posta, pubblicazione di
  post, commenti o allegati su Interacta. Si fanno con script esterni che usano la libreria.
- Un file di pipeline con passi concatenati e un pianificatore proprio: i comandi sono
  indipendenti e li ordina il timer del server.
- Server MCP di rete. Un server MCP locale su stdio è rimandato: nella prima versione l'agente
  usa la CLI.
- Credenziali che non siano un utente Google dell'ente: service account e credenziali ottenute
  con `gcloud`.
- Esportazione in Excel.
- Scritture verso Interacta.
- SQL di scrittura libero, eliminazione di viste e tabelle, qualunque modifica al dataset di
  lettura.
- Gestione degli accessi al progetto BigQuery (gruppi, permessi).
- Dati in tempo reale: lo strumento vede ciò che il datamart contiene, con il suo ritardo.
- Un client OAuth (id o segreto) distribuito con il pacchetto.
- Client asincrono.

## Questioni aperte

Da chiudere prima o durante le prime spec.

- Aggiornamento del datamart: orario del caricamento e momento fino a cui arrivano i dati. Sono da
  chiedere a chi fornisce il datamart, e decidono a che ora ha senso pianificare i comandi. Il
  fuso è chiuso per le viste dei task: le colonne `DATETIME` sono in UTC, verificato con l'API
  (spec 10); per le altre viste si verifica con le spec che le introducono.
- Stabilità dei nomi delle colonne dei campi: oggi derivano dalle etichette e possono cambiare.
  RF-008 e RF-017 ne tengono conto; un'eventuale forma stabile fornita dal datamart
  semplificherebbe entrambi. Per le viste globali delle letture tipizzate lo strumento controlla
  colonne e tipi prima di ogni lettura, e un cambiamento esce con 7 invece di dare dati sbagliati
  (spec 10).
- Nomi e struttura dei due dataset presso altri enti: lo strumento li tratta come configurazione,
  ma la struttura osservata viene da un solo datamart.
- Fonti della mappa dei campi nel datamart: il dataset di lettura osservato ha tabelle di
  metadati dei campi del post e delle schermate, oggi vuote, e una vista con la corrispondenza
  tra colonne ed etichette dei campi delle schermate. Potrebbero dare la mappa di RF-008 e le
  etichette di RF-009 senza Interacta; la vista però si legge solo con una query, che ha un
  costo, e le tabelle vuote non dicono che forma avranno. Per ora la spec 04 non le usa.

## Storia del documento

- 2026-12-08: prima versione, bozza scritta dalla discussione di avvio.
- 2026-12-08: spec 01 (bootstrap). Confermati RNF-003, RNF-009, RNF-010 e RNF-011; deciso il nome
  `pynteracta-dtm` per pacchetto e comando, che esce dalle questioni aperte. Nessun requisito
  nuovo.
- 2026-12-09: spec 02 (profili e configurazione). Confermati RF-001, RF-014 e precisato RF-001
  con file, variabili, opzioni e predefiniti; aggiunti e confermati RF-001a (profilo risolto con
  la provenienza dei valori) e RF-023a (codici di uscita 0–3).
- 2026-12-12: spec 03 (autenticazione). Confermati RF-002…RF-005, con le precisazioni su scope,
  login senza browser e chiusura senza revoca; aggiunti e confermati RF-023b (codici di uscita 4 e
  5) e RF-025 (log su standard error); §5 con `google-cloud-bigquery`. Chiusa la questione "Scope
  OAuth" (`bigquery` ed `email`); la durata della sessione resta aperta, con un esito parziale.
- 2026-12-13: prova di durata della sessione, rimasta come debito della spec 03. Sessione ancora
  valida oltre 36 ore dopo il login, con `auth status --check` riuscito ogni ora; esce dalle
  questioni aperte e l'esito è in RF-005.
- 2026-12-13: spec 04 (catalogo del datamart). Confermati RF-006…RF-009 e precisati con i comandi
  `catalog list`, `catalog schema` e `catalog fields`, i dataset predefiniti, la forma delle viste
  per community e delle colonne dei campi e il comportamento di `--labels` quando Interacta non
  risponde; le etichette dei campi delle schermate usano la facciata pubblica di `pynteracta`
  0.21.0. Dopo la prova sul datamart reale, RF-008 riconosce anche i campi link (`_label`/`_url`
  in coppia) e toglie l'infisso `_column_<id>` dal nome. Aggiunta alle questioni aperte quella
  sulle fonti della mappa dei campi nel datamart. Nessun requisito nuovo.
- 2026-12-14: spec 05 (lettura del datamart). Confermati RF-010, RF-011, RF-013, RNF-006 e
  RNF-008 e precisati con i comandi `query` e `preview`, il doppio controllo di sola lettura
  (`sqlglot` in locale e prova a secco), il dataset predefinito, `--dry-run`, l'anteprima delle
  tabelle senza query, il tetto alle righe a video e i formati e valori dell'export; precisato
  RF-001 con `max_rows` (predefinito 100) e `hidden_columns`; aggiunto e confermato RF-023c
  (codice di uscita 6). RF-012 resta a una spec successiva.
- 2026-12-14: ADR 0001. Per `hidden_columns` e `max_rows` variabile e opzione possono solo
  stringere il limite del file (unione e minimo), in deroga alla precedenza di RF-001; precisati
  RF-001 e RNF-008.
- 2026-12-16: spec 06 (viste come file). Confermati RF-015…RF-018 e RF-024 e precisati con il
  formato dei file (intestazione facoltativa in TOML con la sola descrizione, al posto di "la sola
  interrogazione"), la regola dei testi uguali, i comandi `content init`, `views pull`,
  `views check` (anche `--published`), `views diff` e `guide`; precisato RF-020 per le dipendenze
  usate da `views check`; aggiunto e confermato RF-023d (codici di uscita 7 e 8). Pubblicazione,
  contrassegno e ordine (RF-019, resto di RF-020) restano alla spec di `views deploy`.
- 2026-12-17: spec 07 (pubblicazione delle viste). Confermati RF-019 e RF-020 e precisati con il
  piano, la conferma unica, `--yes`, `--dry-run`, `--adopt` e `--force`, il contrassegno con
  impronta, l'aggiornamento sul posto, lo stop al primo problema, la prova rinviata e le viste a
  valle; precisati RF-017 (colonne che cambiano o senza nome), RF-018 (che cosa è cambiato), RF-024
  (la persona approva il piano) e RNF-004 (quando una vista è gestita e quando si può adottare), che
  non si allenta; aggiunto e confermato RF-023e (codici di uscita 9 e 10). Chiusa la questione
  "Scritture nei test di integrazione": uno solo può scrivere, con una variabile dedicata (RNF-009).
- 2026-12-18: spec 08 (tabelle materializzate). Confermato RF-021 e precisato con le dichiarazioni
  in `tables/`, i due modi, la conservazione con `retention_days`, il contrassegno senza adozione,
  il piano con una sola conferma, il tutto o niente prima di scrivere, lo stop al primo errore, la
  rilettura del job dopo un esito incerto e il comando `tables check`; precisati RF-015 (`tables/`
  creata da `content init`), RF-024 (la guida descrive le tabelle), RF-023c, RF-023d e RF-023e (6,
  7, 9 e 10 anche per le tabelle), RNF-004 (quando una tabella è gestita; la scadenza delle
  partizioni non è un'eliminazione dello strumento), che non si allenta, e RNF-009 (il test che
  scrive crea anche tabelle); confermati RNF-005 per la materializzazione e §6 per i dati scritti
  su BigQuery. Nessun requisito nuovo. La prova sul datamart reale resta facoltativa.
- 2026-12-20: spec 09 (esportazioni dichiarate). Confermato RF-022 e precisato con le dichiarazioni
  in `exports/` e le loro chiavi, l'origine (una vista o una tabella del repository, letta così
  come è pubblicata, con un avviso se non corrisponde), la destinazione `export_dir`, il nome
  fisso o con la data del giorno nel fuso dichiarato, l'assenza di conferma, il piano con
  `--dry-run`, il tutto o niente prima di eseguire, l'indipendenza delle esportazioni dopo,
  nessuna eliminazione di file e il comando `export check`; precisati RF-001 (`export_dir`),
  RF-015 (`exports/` creata da `content init`), RF-024 (la guida descrive le esportazioni e che
  cosa l'agente fa solo su richiesta), RF-023c e RF-023d (6 e 7 anche per le esportazioni) e §6
  (i file esportati stanno in `export_dir`, lo strumento non li elimina e la conservazione spetta
  all'ente). Nessun requisito nuovo. La prova sul datamart reale resta facoltativa.
- 2026-12-21: ADR 0002. I nomi delle viste globali della piattaforma e delle loro colonne si
  possono citare in codice, test e documenti; precisato RNF-003.
- 2026-12-21: spec 10 (letture tipizzate dei task). Confermato RF-012 e precisato con `tasks list`
  e `tasks get`, le viste lette, i campi del task, i filtri, i nomi su richiesta, il fuso e il
  controllo dello schema; precisati RF-023d (7 anche per i task), RNF-008 (`hidden_columns` e
  `max_rows` sulle letture tipizzate), RF-024 (la guida descrive i task e la regola su `--names`)
  e §6 (nomi ed email degli assegnatari solo su richiesta). Chiuso il fuso delle viste dei task
  (UTC) e precisata la stabilità dei nomi con il controllo dello schema. Nessun requisito nuovo.
  La prova sul datamart reale resta facoltativa.
- 2026-12-21: ADR 0003. Il sito della documentazione passa da Material for MkDocs a Zensical, con
  le pagine in inglese e in italiano e il README tradotto; precisato RNF-011. Lo realizza la
  spec 11.
- 2026-12-24: spec 11 (sito della documentazione con Zensical, in inglese e in italiano). Realizzata
  la parte di RNF-011 precisata dall'ADR 0003: le due lingue costruite e confrontate da un solo
  comando, le guide in sezioni con i redirect dai vecchi indirizzi, tutte le pagine e il README
  tradotti. Nessun requisito nuovo.
- 2026-12-25: spec 12 (usabilità della CLI: opzioni, output e avanzamento). Aggiunti e confermati
  RF-026 (scelta dei campi con `--fields`) e RF-027 (avanzamento sullo standard error a terminale);
  precisati RF-012 (campi predefiniti della tabella di `tasks list`), RF-013 (posizioni, forma breve,
  variabile e precedenza di `--output`, tabelle e JSON fuori da un terminale, byte con l'unità) e
  RF-024 (la guida descrive variabile, posizioni di `--output` e `--fields`). Primo uso e scoperta
  dei comandi restano a una spec successiva.
- 2026-12-27: spec 13 (colonne non aggiornate delle viste invariate). Nessun requisito nuovo.
  Precisati RF-017 (l'avviso sulle colonne distingue il file che le cambierebbe dalle colonne non
  aggiornate, indica il rimedio e arriva anche come dato nel JSON), RF-019 (il piano prova a secco
  anche le viste uguali al file; `--refresh`, solo con i nomi, fa aggiornare le colonne con una
  scrittura sul posto; azione ed esiti nuovi), RF-020 (dopo la pubblicazione sono segnalate le viste
  a valle con le colonne non aggiornate, senza scriverle) e RNF-004 (aggiornare le colonne è
  sostituire una vista che ha un file, nominata, gestita o indicata con `--adopt` o `--force`),
  senza allentarlo. Confermati per questo ambito gli attori di §2 che usano `views deploy`:
  operatore, agente di programmazione assistita e utenza di servizio. La prova dal vivo ha mostrato
  che BigQuery ricalcola le colonne quando il testo inviato è diverso da quello pubblicato, e non
  quando è identico.
- 2026-12-27: ADR 0004. Rilasci su PyPI e GitHub, con la versione dai commit, l'approvazione del
  maintainer e nessuna credenziale conservata. Aggiunti RNF-013 (distribuzione) e RNF-014 (rilasci
  ripetibili e approvati); precisato RNF-011; PyPI e release di GitHub in §5. Li realizza la spec 14.
- 2026-12-28: spec 14 (rilascio del pacchetto). Confermati RNF-013 e RNF-014 e precisati con le
  dipendenze risolte all'installazione, il confronto dei file con PyPI e la sezione del changelog per
  ogni versione; confermato l'attore "gestore del server" per l'installazione. Nessun requisito
  nuovo. Il primo rilascio, 0.2.0, segue il merge.
