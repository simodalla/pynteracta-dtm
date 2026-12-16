# 06 – Viste come file: repository dei contenuti, pull, check e diff

Stato: chiusa
Branch: `spec_06_viste_file`
Requisiti del PRD: RF-015, RF-016, RF-017, RF-018, RF-024; in parte RF-020 (dipendenze usate da
`check`); toccati RF-001 (`content_dir`), RF-013 (output), RF-014 (libreria), RF-023 (codici di
uscita 7 e 8), RNF-001, RNF-003, RNF-004, RNF-005, RNF-006, RNF-007, RNF-009, RNF-012
Dipende da: spec 02 (chiusa): profilo con `project`, `custom_dataset`, `content_dir`, opzione
globale `--output`; spec 03 (chiusa): credenziali e client BigQuery del profilo, codici di uscita
4 e 5; spec 04 (chiusa): elenco e metadati degli oggetti del dataset personalizzato; spec 05
(chiusa): controllo locale di sola lettura e prova a secco con tetto ai byte. Lascia pronto per
`views deploy` (RF-019), che pubblicherà i file nel formato fissato qui, aggiungerà il
contrassegno delle viste pubblicate e userà le dipendenze per l'ordine (resto di RF-020)

## Scopo

Chi usa `pynteracta-dtm`, persona o agente, tiene le viste personalizzate dell'ente come file SQL
in un repository dei contenuti: lo prepara con un comando, ci importa le viste che esistono già,
prova senza costi che ogni vista sia ancora valida (anche dopo la ricostruzione notturna del
datamart) e vede in che cosa i file differiscono da ciò che è pubblicato. Nessuno di questi
comandi scrive su BigQuery. Un agente trova nel pacchetto la guida per lavorare così.

## Comportamento attuale

Il profilo ha già il campo `content_dir` (spec 02: file, variabile `PYNTERACTA_DTM_CONTENT_DIR`,
opzione globale `--content-dir`, `config set`, `config show`), ma nessun comando lo usa. Il
catalogo (spec 04) elenca le viste del dataset personalizzato con tipo e data, senza il loro SQL.
La lettura (spec 05) ha il controllo locale di sola lettura e la prova a secco con il tetto ai
byte, usati solo da `query` e `preview`. Non esistono i gruppi di comandi `content` e `views`, né
il comando `guide`. Questa spec non cambia nessun comando esistente.

## Comportamento

### Chi la usa

- **Operatore**: prepara il repository dei contenuti, importa le viste esistenti, controlla e
  confronta prima di pubblicare (la pubblicazione arriva con `views deploy`).
- **Agente di programmazione assistita**: legge la guida con `pynteracta-dtm guide`, scrive o
  modifica i file delle viste, lancia `views check` e `views diff`, di norma con
  `--output json`.
- **Timer del server**: lancia `views check --published` dopo la ricostruzione notturna; il
  codice di uscita 7 ferma i passi successivi.
- **Sviluppatore di automazioni**: chiama le stesse funzioni da Python.

`content init` e `guide` non usano BigQuery né la sessione. I comandi `views` usano la sessione
Google del profilo (spec 03); nessuno fa il login.

### Il repository dei contenuti

È la cartella `content_dir` del profilo. Le viste stanno nella sottocartella `views/`, un file per
vista, senza sottocartelle: `views/<nome_vista>.sql`, dove il nome del file senza `.sql` è il nome
della vista nel dataset personalizzato, con le maiuscole così come sono. Sono validi i nomi che
BigQuery ammette: lettere (anche accentate), cifre, trattini bassi, trattini e spazi, fino a 1024
byte. I file che non finiscono
in `.sql` e le sottocartelle di `views/` si ignorano. Le altre cartelle del repository (tabelle ed
esportazioni dichiarate, RF-021 e RF-022) arriveranno con le loro spec.

Un file di vista contiene:

1. un'**intestazione facoltativa**, cioè un commento a blocchi all'inizio del file che si apre con
   `/* pynteracta-dtm` e si chiude con `*/`; il contenuto è TOML e l'unica chiave ammessa è
   `description`, la descrizione della vista in BigQuery (testo, anche su più righe);
2. l'**interrogazione**: una sola istruzione di lettura (`SELECT`, anche con `WITH` e operazioni
   di insieme), tale e quale a ciò che BigQuery pubblica come vista. Come BigQuery chiede per le
   viste, i riferimenti a tabelle e viste sono qualificati almeno con il dataset
   (`dataset.oggetto` o `progetto.dataset.oggetto`): non c'è un dataset predefinito.

Esempio, con nomi finti:

```sql
/* pynteracta-dtm
description = "Open tasks of the example community"
*/
SELECT task_id, title
FROM `example-project.example_read.DATAMART_TASKS`
WHERE status = 'OPEN'
```

Un file senza intestazione è una vista senza descrizione. Un'intestazione con TOML non valido, con
chiavi diverse da `description` o con `description` che non è testo rende il file non valido. Un
solo `;` alla fine dell'interrogazione è ammesso e non fa parte del SQL della vista; un commento che
lo segue è ammesso e resta nel SQL. La stessa regola vale per `query` (spec 05).

**Testi uguali.** Due SQL, o due descrizioni, sono uguali se differiscono al più per gli a capo
(`\r\n` o `\n`), gli spazi e le tabulazioni a fine riga e le righe vuote in testa e in coda. Tutto
il resto conta: maiuscole, commenti, rientri. La regola vale per `views diff` e per `views pull`.

**Intestazione nel SQL pubblicato.** Chi pubblica a mano può incollare in console il file intero,
intestazione compresa. Se il SQL di una vista pubblicata comincia con un'intestazione
`/* pynteracta-dtm … */`, questa non fa parte del SQL: si toglie prima di confrontarlo, di
scriverlo in un file o di ricavarne le dipendenze. La descrizione di una vista pubblicata è sempre
quella che BigQuery ha per la vista, mai quella dell'intestazione.

### Preparazione: `pynteracta-dtm content init`

Prepara la cartella `content_dir` del profilo (o quella data con `--content-dir`), creandola se
manca, con:

- la cartella `views/`;
- `AGENTS.md`: la traccia della guida dell'ente (RF-024), con le sezioni da completare (per
  esempio convenzioni sui nomi delle viste, dataset e oggetti da usare, colonne da non esporre) e
  il rimando a `pynteracta-dtm guide` per la parte generica;
- `CLAUDE.md`: richiama `AGENTS.md`, così lo leggono sia Claude Code sia gli altri agenti.

Non sovrascrive mai un file o una cartella che esiste già: li lascia com'è e li elenca come
saltati. Senza `content_dir` nel profilo e senza `--content-dir`, o se `views` esiste ma non è una
cartella, esce con 3. Non usa la rete né
il resto del profilo. Esce con 0; a video dice cosa ha creato e cosa ha saltato (con
`--output json`, un oggetto con i due elenchi).

### Guida per l'agente: `pynteracta-dtm guide`

Stampa sullo standard output, in Markdown e in inglese, la guida generica distribuita con il
pacchetto installato, quindi sempre allineata alla sua versione. Descrive:

- i comandi che servono all'agente: `catalog list`, `catalog schema`, `catalog fields`, `query`,
  `preview`, `content init`, `views pull`, `views check`, `views diff`;
- il giro "esplora il catalogo, scrivi il file, verifica con `views check`, confronta con
  `views diff`", e che la pubblicazione oggi la fa una persona, finché non arriva `views deploy`;
- le regole dei file delle viste (cartella, nome, intestazione, riferimenti qualificati, una sola
  lettura);
- i limiti che l'agente incontra (`max_rows`, `hidden_columns`, `max_bytes_billed`) e i codici di
  uscita;
- che le convenzioni dell'ente stanno nell'`AGENTS.md` del repository dei contenuti.

Non usa la rete né il profilo; esce con 0. Con `--output json` stampa un oggetto con la versione
del pacchetto e il testo della guida.

### Importazione: `pynteracta-dtm views pull [NOMI…]`

Legge le viste del dataset personalizzato e ne scrive i file in `views/`, creando la cartella se
manca. Senza nomi importa tutte le viste; con uno o più nomi solo quelle. Si importano solo le
**viste standard in SQL standard**: le viste materializzate e quelle in SQL legacy si saltano con
un avviso; le tabelle non sono viste e non si considerano. Il file scritto ha l'intestazione solo
se la vista ha una descrizione, e l'interrogazione così come BigQuery la restituisce.

Per ogni vista l'esito è uno di:

- **scritta**: il file non c'era;
- **invariata**: il file c'è ed è uguale (stessi SQL e descrizione, secondo la regola dei testi
  uguali); il file non si tocca;
- **diversa**: il file c'è ed è diverso, oppure non è un file di vista valido; il file non si
  tocca, perché può contenere lavoro non ancora pubblicato;
- **sostituita**: come "diversa", ma con `--force`, che sostituisce il file con il pubblicato;
- **saltata**: vista materializzata o in SQL legacy, con il motivo.

Ogni file compare solo a scrittura completata, come nell'export della spec 05. Un nome dato che
non è una vista standard del dataset personalizzato fa uscire con 2 prima di scrivere qualunque
file. Esce con 0 anche quando ci sono file diversi non sostituiti: lo dice l'esito, e un avviso su
standard error indica `--force` e `views diff`. Le viste del dataset di lettura non si importano
mai.

### Controllo: `pynteracta-dtm views check [NOMI…] [--published]`

Prova che ogni vista sia valida, senza eseguirla e senza costi. Senza nomi controlla tutte le
viste, con dei nomi solo quelle. Anche le viste da cui le nominate dipendono passano dalla prova,
ma solo per dire se le nominate ne sono toccate: non compaiono tra gli esiti e non contano per il
codice di uscita.

**Senza `--published`** controlla i **file** di `views/`, cioè ciò che `views deploy` pubblicherà.
Per ogni file, in quest'ordine:

1. **controllo locale**, senza rete: nome del file valido come nome di vista, intestazione
   leggibile, interrogazione che è una sola istruzione di lettura (lo stesso controllo di `query`,
   spec 05);
2. **prova a secco** dell'interrogazione su BigQuery, senza dataset predefinito, con il tetto ai
   byte del profilo (RNF-006), che deve dire `SELECT`.

Un file che non passa il controllo locale non va alla prova a secco.

**Con `--published`** controlla le **viste pubblicate** standard del dataset personalizzato (tutte,
o quelle nominate), con la prova a secco di una lettura di ciascuna. Serve dopo la ricostruzione
notturna del datamart, quando una colonna può aver cambiato nome; non legge i file.

Per ogni vista l'esito dice se è **valida** o **non valida** e, se non lo è, in quale passo e
perché (il motivo dato dal controllo locale o da BigQuery, che non contiene righe), più i byte
stimati e se superano il tetto. Una stima oltre il tetto è un'informazione, non rende la vista
non valida: la vista non si esegue.

**Dipendenze.** `check` ricava dal SQL di ogni vista i riferimenti ad altre viste del dataset
personalizzato (qualificati con il suo nome, con o senza progetto). I riferimenti al dataset di
lettura non sono dipendenze. Una vista si prova sempre contro le viste pubblicate da cui dipende,
perché la prova a secco vede solo ciò che esiste in BigQuery. Quindi:

- se una vista da cui dipende, direttamente o tramite altre, è non valida, l'esito lo dice (vista
  **toccata da** quella non valida);
- senza `--published`, se una vista da cui dipende ha il file diverso dalla vista pubblicata, o
  non è ancora pubblicata, un avviso dice che l'esito potrebbe cambiare dopo la pubblicazione;
- le dipendenze si seguono anche attraverso le viste pubblicate senza file; se il SQL di una di
  queste non si può analizzare, un avviso lo dice;
- un ciclo di dipendenze tra i file rende non valide le viste del ciclo, con il motivo.

Esce con 0 se tutte le viste controllate sono valide, con **7** se almeno una non lo è; in tutti e
due i casi riporta tutte le viste. Un errore di rete, di permessi o del dataset (diverso dal
rifiuto del SQL di una vista) fa uscire con 5, senza esito parziale. Un nome dato senza file (o,
con `--published`, senza vista pubblicata standard) fa uscire con 2 prima della prova a secco.

### Confronto: `pynteracta-dtm views diff [NOMI…] [--exit-code]`

Confronta i file di `views/` con le viste standard pubblicate nel dataset personalizzato, tutte o
quelle nominate. Per ogni nome l'esito è uno di:

- **uguale**: SQL e descrizione uguali, secondo la regola dei testi uguali;
- **diversa**: cambia il SQL, la descrizione o tutte e due, e l'esito dice quale;
- **solo nel file**: il file c'è, la vista non è pubblicata;
- **non gestita**: la vista è pubblicata ma non c'è il file;
- **conflitto**: il file c'è, ma nel dataset personalizzato con quel nome c'è una tabella, una
  vista materializzata o una vista in SQL legacy; oppure il file non è un file di vista valido.

Le viste materializzate e quelle in SQL legacy senza file non si elencano. In tabella, dopo
l'elenco, per ogni vista diversa si mostra la differenza riga per riga (formato unificato, file
contro pubblicato); in JSON la stessa differenza è un campo dell'esito. Questa spec non distingue
chi ha cambiato cosa (il file o la vista pubblicata): lo farà la spec di `views deploy` con il
contrassegno delle viste che pubblica.

Esce con 0, anche con differenze. Con `--exit-code` esce con **8** se almeno un esito non è
"uguale". Un nome dato che non è né un file né una vista pubblicata fa uscire con 2.

### Errori comuni

Tutti i comandi `views`:

- risolvono il profilo come gli altri comandi; senza `project`, `custom_dataset` o `content_dir`,
  o con `content_dir` che non è una cartella esistente, escono con 3 e un messaggio che nomina il
  campo (e, per la cartella, suggerisce `content init`), prima di qualunque richiesta di rete;
- con sessione Google assente, scaduta o revocata escono con 4, con le regole della spec 03;
- con un errore di BigQuery o di rete escono con 5.

Nessun comando di questa spec scrive su BigQuery (RNF-004): le uniche richieste sono letture di
metadati e prove a secco, che si possono ritentare (RNF-005). Le scritture sono solo file locali
dentro `content_dir`.

### Output

Tutti i comandi hanno `--output table|json`, come gli altri. Con `--output json` lo standard
output contiene solo il JSON (per `pull`, `check` e `diff` un elenco di esiti, uno per vista, con
nome, esito e i campi propri del comando); avvisi e log vanno sullo standard error. Questi comandi
non hanno `--export`: non restituiscono righe del datamart (RF-013).

### Log

Come nelle spec precedenti: sullo standard error, al livello scelto. Riportano comando, progetto,
dataset, nomi delle viste, id dei job delle prove a secco, byte stimati, conteggi ed esiti. Mai il
testo SQL delle viste né le loro descrizioni, che possono contenere dati personali nei letterali,
mai token ed email (RNF-001, RNF-007).

### Dalla libreria

Le stesse operazioni sono disponibili da Python su un profilo risolto (RF-014): preparazione del
repository, testo della guida, lettura di un file di vista (intestazione e interrogazione),
importazione, controllo (dei file o delle pubblicate) e confronto. Restituiscono esiti tipizzati,
con i campi descritti sopra; non scrivono sullo standard output e non leggono lo standard input.
Gli errori sono eccezioni del pacchetto, tutte derivate dall'eccezione base: configurazione,
sessione, BigQuery, nome di vista sconosciuto (errore d'uso). Le viste non valide e le differenze
non sono eccezioni: sono esiti.

### Documentazione

In inglese, con valori finti e riconoscibili (RNF-003):

- una pagina `docs/views.md`: repository dei contenuti, formato dei file, `content init`,
  `views pull`, `views check` (con `--published` e le dipendenze), `views diff`, `guide`, uso dai
  timer, codici di uscita 7 e 8;
- la pagina di riferimento API delle viste in `docs/api/`;
- `docs/configuration.md` dice che `content_dir` è usato dai comandi `content` e `views`;
- le righe che descrivono la superficie del pacchetto in `README.md` e `docs/index.md`.

## Criteri di accettazione

| Id | Criterio | Requisiti |
|---|---|---|
| 06-C01 | Con `content_dir` che punta a una cartella che non esiste, `content init` la crea con `views/`, `AGENTS.md` (che cita `pynteracta-dtm guide`) e `CLAUDE.md` (che richiama `AGENTS.md`) ed esce con 0; rilanciato con `AGENTS.md` modificato, lascia il file byte per byte com'era, lo elenca come saltato ed esce con 0; senza `content_dir` né `--content-dir` esce con 3; nessuna richiesta di rete. | RF-015, RF-024 |
| 06-C02 | `guide` stampa la guida in Markdown, che nomina i comandi `views check`, `views diff`, `views pull`, `content init`, `catalog`, `query`, `preview` e rimanda all'`AGENTS.md` del repository; con `--output json` stampa un oggetto con la versione del pacchetto e il testo; esce con 0 senza profilo e senza rete. | RF-024 |
| 06-C03 | Con BigQuery simulato e un dataset personalizzato con due viste standard (una con descrizione) e una tabella, `views pull` in un `views/` vuoto scrive due file: quello della vista con descrizione ha l'intestazione `/* pynteracta-dtm … */` con `description`, l'altro solo l'interrogazione, uguale a quella pubblicata; la tabella non produce file; gli esiti sono "scritta"; esce con 0. Una vista con trattini, spazi o lettere accentate nel nome produce un file con lo stesso nome, che `views check` accetta. | RF-016, RF-015 |
| 06-C04 | Con un file uguale al pubblicato a meno di `\r\n`, spazi a fine riga e righe vuote in coda, `views pull` dà "invariata" e non tocca il file; con un file diverso nel SQL o nella descrizione dà "diversa", non lo tocca, avvisa su standard error ed esce con 0; con `--force` dà "sostituita" e il file ha il contenuto pubblicato; con un nome che non è una vista standard pubblicata esce con 2 senza scrivere file; se la scrittura di un file non riesce esce con 1, i file già scritti restano e non resta alcun file a metà. Se il SQL pubblicato comincia con l'intestazione dello strumento, il file scritto non la ripete e un `views diff` successivo dà "uguale". Con due viste pubblicate i cui nomi differiscono solo per le maiuscole, su un disco che non le distingue, la seconda è "diversa" e il file della prima resta, anche con `--force`. | RF-016 |
| 06-C05 | `views pull` salta con un avviso e l'esito "saltata" una vista materializzata e una vista in SQL legacy, senza scriverne i file; non legge mai il dataset di lettura. | RF-016, RNF-004 |
| 06-C06 | Con BigQuery simulato, `views check` su file con: un'istruzione che non è una lettura, due istruzioni, un'intestazione TOML non valida, una chiave diversa da `description`, un nome di file non valido come nome di vista, dà per ciascuno "non valida" nel passo locale con il motivo, senza prova a secco per quel file, ed esce con 7. | RF-017 |
| 06-C07 | `views check` fa la prova a secco di ogni file valido senza dataset predefinito e con il tetto `max_bytes_billed`; quando BigQuery rifiuta il SQL di una vista (per esempio una colonna sconosciuta), l'esito è "non valida" nel passo della prova a secco con il motivo di BigQuery, le altre viste sono comunque controllate, ed esce con 7; quando tutte le prove riescono esce con 0 e ogni esito riporta i byte stimati; una stima oltre il tetto è segnalata ma la vista resta valida; un `;` finale nel file non è un errore. | RF-017, RNF-006 |
| 06-C08 | `views check --published` fa la prova a secco di una lettura di ogni vista standard pubblicata nel dataset personalizzato (o di quelle nominate), senza leggere i file, ed esce con 7 se una non è valida, con 0 altrimenti; un nome senza vista pubblicata standard dà 2 prima della prova a secco. | RF-017, RNF-004 |
| 06-C09 | Con le viste A → B → C del repository (A usa B, B usa C, riferimenti qualificati con il dataset personalizzato, con e senza progetto) e C non valida, l'esito di B e di A dice che sono toccate da C; un riferimento al dataset di lettura non è una dipendenza; con il file di B diverso dalla B pubblicata, o B non pubblicata, l'esito di A porta l'avviso che può cambiare dopo la pubblicazione; con un ciclo tra due file, tutte e due sono non valide per il ciclo e il comando esce con 7. `views check A` prova anche B e C, ma elenca solo A, la dice toccata da C ed esce con 0 se A è valida. | RF-017, RF-020 |
| 06-C10 | Con BigQuery simulato, `views diff` dà "uguale" per un file uguale a meno degli spazi di fine riga e degli a capo, "diversa" con l'indicazione di SQL, descrizione o entrambi, "solo nel file", "non gestita" per una vista pubblicata senza file e "conflitto" per un file che ha il nome di una tabella o di una vista materializzata o che non è valido; in tabella mostra la differenza unificata delle viste diverse e in JSON la riporta in un campo; non elenca le viste materializzate senza file; per una vista il cui SQL pubblicato comincia con l'intestazione dello strumento e che in BigQuery non ha descrizione, l'esito è "diversa" per la sola descrizione. | RF-018 |
| 06-C11 | `views diff` esce con 0 anche con differenze; con `--exit-code` esce con 8 se almeno un esito non è "uguale" e con 0 se sono tutti uguali; un nome che non è né un file né una vista pubblicata dà 2. | RF-018, RF-023 |
| 06-C12 | I comandi `views` senza `project`, `custom_dataset` o `content_dir`, o con `content_dir` che non esiste o non è una cartella, escono con 3 e un messaggio che nomina il campo prima di ogni richiesta di rete; con sessione assente escono con 4; con un errore di rete o di permessi di BigQuery (non il rifiuto del SQL di una vista) escono con 5 senza esito parziale. | RF-001, RF-023 |
| 06-C13 | Durante `views pull`, `views check` e `views diff` il client BigQuery simulato non riceve alcuna richiesta di creazione, modifica o eliminazione di tabelle o viste, né job che non siano prove a secco; ogni prova a secco porta il tetto ai byte. | RNF-004, RNF-006 |
| 06-C14 | Con log al livello `DEBUG`, nell'uscita su standard error di `pull`, `check` e `diff` non compaiono il testo SQL delle viste, le loro descrizioni, token ed email; compaiono nomi delle viste, conteggi ed esiti. | RNF-001, RNF-007 |
| 06-C15 | Con `--output json`, lo standard output di `pull`, `check` e `diff` è solo un elenco JSON di esiti, uno per vista, con nome ed esito e i campi propri del comando (motivo, passo, byte stimati, superamento del tetto, dipendenze, viste toccate, avvisi, differenza); quello di `content init` è un oggetto con i file creati e saltati. | RF-013, RF-023 |
| 06-C16 | Da Python, su un profilo risolto e con BigQuery simulato, le funzioni di preparazione, guida, lettura di un file di vista, importazione, controllo (file e pubblicate) e confronto restituiscono esiti tipizzati uguali a quelli della CLI, senza scrivere sullo standard output; i nomi sconosciuti sollevano un'eccezione del pacchetto; le viste non valide e le differenze non sollevano eccezioni. | RF-014 |
| 06-C17 | I test di questa spec non chiamano BigQuery, Google né Interacta; progetti, dataset, viste, colonne e descrizioni nei test, nella guida, nella traccia di `AGENTS.md` e nella documentazione sono finti e riconoscibili. | RNF-009, RNF-003 |
| 06-C18 | `docs/views.md` e la pagina di riferimento API delle viste esistono e sono nella navigazione; `docs/configuration.md` cita l'uso di `content_dir`; README e home citano le viste come file; `mkdocs build --strict` riesce. | RF-014, RNF-003 |

## Casi limite

- `views/` mancante: `pull` la crea; `check` e `diff` la trattano come vuota → 06-C03, 06-C10.
- File in `views/` che non finiscono in `.sql`, o sottocartelle → ignorati → 06-C06.
- Nome di file non valido come nome di vista (per esempio con un punto o una parentesi) →
  non valido nel passo locale → 06-C06.
- Due viste pubblicate con nomi che differiscono solo per le maiuscole, su un disco che non le
  distingue → la seconda è "diversa" con il motivo, e il file della prima non si sostituisce
  nemmeno con `--force` → 06-C04.
- File con `;` finale → ammesso, non fa parte del SQL → 06-C07.
- Commento dopo il `;` finale → ammesso, resta nel SQL → 06-C07.
- `content init` con un file di nome `views` in `content_dir` → 3, il file resta → 06-C01.
- File con un riferimento senza dataset (`FROM oggetto`) → non valido alla prova a secco, perché
  non c'è dataset predefinito, come per una vista in BigQuery → 06-C07.
- Intestazione non in testa al file, o commento normale in testa → non è un'intestazione, fa parte
  del SQL → 06-C06 (il SQL resta una lettura valida).
- Descrizione che contiene `*/` → `pull` la scrive in modo che il TOML la riporti senza chiudere
  il commento, e la rilettura dà la stessa descrizione → 06-C03.
- Vista pubblicata con descrizione vuota → come senza descrizione: nessuna intestazione → 06-C03.
- Stima della prova a secco oltre il tetto → segnalata, vista valida → 06-C07.
- Vista che dipende da una vista pubblicata non gestita (senza file) → la dipendenza c'è, provata
  contro la pubblicata, nessun avviso di file diverso → 06-C09.
- Dataset personalizzato vuoto → `pull` non scrive nulla ed esce con 0; `diff` elenca i file come
  "solo nel file" → 06-C03, 06-C10.
- Dataset personalizzato negato o assente → 5, senza esito parziale → 06-C12.
- Profilo senza `custom_dataset` → 3 per tutti i comandi `views` → 06-C12.
- `content init` su una cartella che esiste già con altri file → crea solo ciò che manca → 06-C01.
- `content_dir` che punta a un file → i comandi `views` escono con 3 → 06-C12.
- Scrittura di un file di `pull` non riuscita (permessi) → codice 1, i file già scritti restano,
  nessun file a metà → 06-C04.

## Dati personali e segreti

I file delle viste contengono SQL e descrizioni, non righe del datamart; restano nel repository
dei contenuti, di norma privato, e lo strumento non li conserva altrove. Il SQL può però contenere
dati personali nei letterali (per esempio un filtro su un'email): per questo SQL e descrizioni non
compaiono nei log (RNF-007). A video e in JSON compaiono, perché sono il contenuto del comando.

Le prove a secco non leggono righe: i motivi di BigQuery riportati non contengono dati. Nessun
comando di questa spec scrive su BigQuery. Nei log non compaiono token, email e testi SQL
(RNF-001, RNF-007).

La guida e la traccia di `AGENTS.md` sono nel pacchetto, quindi pubbliche: solo valori finti
(RNF-003). Le convenzioni dell'ente le scrive l'ente nel proprio repository.

## Requisiti nuovi

- **RF-023d** (provvisorio): codice di uscita 7, viste non valide (`views check`); codice di
  uscita 8, differenze trovate da `views diff --exit-code`. I codici successivi di RF-023 non
  riusano 0–8.

Con il task di chiusura, inoltre:

- RF-015 si conferma e si precisa: cartella `views/` piatta, nome del file uguale al nome della
  vista, intestazione facoltativa `/* pynteracta-dtm … */` in TOML con la sola `description` al
  posto di "la sola interrogazione", riferimenti qualificati, regola dei testi uguali, comando
  `content init` con `AGENTS.md` e `CLAUDE.md`;
- RF-016, RF-017 e RF-018 si confermano con le precisazioni di questa spec (viste standard in SQL
  standard, `--force`, `--published`, esiti, `--exit-code`);
- RF-020 si precisa per la parte usata da `check` (dipendenze dal SQL, viste toccate, cicli);
  l'ordine di pubblicazione resta alla spec di `views deploy`;
- RF-024 si precisa: la guida generica la stampa `pynteracta-dtm guide`; la parte dell'ente è
  l'`AGENTS.md` del repository.

## Fuori ambito

- `views deploy` (RF-019), il contrassegno delle viste pubblicate, l'ordine di pubblicazione
  (resto di RF-020) e la distinzione, in `diff`, tra modifica del file e modifica a mano della
  vista pubblicata: spec di `views deploy`.
- Tabelle ed esportazioni dichiarate (RF-021, RF-022) e le loro cartelle nel repository.
- Segnaposto o variabili nel SQL (progetto e dataset presi dal profilo).
- Etichette, descrizioni delle colonne e altri metadati delle viste oltre alla descrizione.
- Viste materializzate, viste in SQL legacy, funzioni e procedure.
- Sottocartelle in `views/`.
- Ricomporre il SQL di una vista con quello dei file da cui dipende per provarla prima della
  pubblicazione.
- `--export` sui comandi di questa spec.

## Decisioni

| Decisione | Alternative scartate | Motivo |
|---|---|---|
| SQL tale e quale, con intestazione facoltativa di metadati in testa | SQL puro, come diceva il PRD; SQL con segnaposto | Scelta del maintainer: la descrizione della vista segue il file; il SQL resta incollabile in console; un repository vale per un datamart |
| Intestazione `/* pynteracta-dtm … */` in TOML, facoltativa, con la sola `description` | Intestazione sempre presente; file `.toml` accanto al `.sql`; righe `-- chiave: valore`; YAML; anche etichette o descrizioni delle colonne | Un solo file per vista, SQL valido anche con l'intestazione; TOML si legge con la libreria standard e si scrive con `tomlkit`, già dipendenza; le etichette serviranno al contrassegno di deploy |
| `check` prova i file; `--published` prova le viste pubblicate | Solo file; file e pubblicate sempre insieme | I file sono ciò che si pubblicherà; il timer notturno deve sapere se le viste pubblicate funzionano ancora |
| Prova a secco dei file senza dataset predefinito | Dataset predefinito di lettura, come `query` | BigQuery chiede riferimenti qualificati nelle viste: un file che passa `check` deve poter diventare una vista |
| Stima oltre il tetto in `check` → informazione, vista valida | Vista non valida; uscita 6 | La vista non si esegue in `check`; il costo riguarda chi la leggerà |
| Una vista si prova contro le pubblicate da cui dipende, con avviso se il file differisce | Ricomporre il SQL con quello dei file | La prova a secco vede solo ciò che esiste; il testo provato resta quello del file e i messaggi di BigQuery si leggono |
| `diff` confronta e basta (uguale, diversa, solo nel file, non gestita, conflitto); il contrassegno e la direzione della modifica con deploy | Fissare ora il contrassegno | Prima di deploy nessuna vista avrebbe il contrassegno: non cambierebbe nessun esito |
| Testi uguali a meno di a capo, spazi a fine riga e righe vuote in testa e in coda | Testo identico; equivalenza con `sqlglot` | Prevedibile, senza falsi allarmi invisibili; l'equivalenza potrebbe dare per uguali SQL diversi |
| `pull` non sovrascrive i file diversi; `--force` sì; nomi facoltativi | Sovrascrivere sempre; chiedere conferma per ognuno | Il lavoro locale non pubblicato non si perde; nessuna domanda interattiva per l'agente e il server |
| `check` con viste non valide → nuovo codice 7; `diff` → 0, con `--exit-code` → 8 | `diff` sempre 8 con differenze; `diff` sempre 0 | RF-023 chiede un codice per le viste non valide; `diff` è un resoconto, ma un timer o uno script può chiedere il codice |
| Viste materializzate e in SQL legacy saltate da `pull` e in conflitto in `diff` | Importarle | Non si possono pubblicare come viste standard da file (RNF-004) |
| Nomi dei file: tutti quelli che BigQuery ammette | Solo lettere, cifre e trattino basso, saltando le altre viste in `pull` | Scelta del maintainer durante il piano: si importa ogni vista standard |
| L'intestazione dentro il SQL pubblicato non conta come SQL | Contarla come SQL | Fino a `views deploy` si pubblica incollando il file in console: senza questa regola la vista resterebbe "diversa" anche dopo un `pull` |
| Con dei nomi, `check` prova anche le viste da cui dipendono, senza elencarle | Provare solo le nominate | La prova è gratuita e senza di essa la segnalazione "toccata da" mancherebbe |
| Ciclo di dipendenze tra i file → viste non valide | Solo avviso | Una vista del ciclo non si potrebbe pubblicare |
| Gruppo `content` per `init`; `views` per pull, check, diff | `views init` | Il repository conterrà anche tabelle ed esportazioni (RF-021, RF-022) |
| `content init` crea `AGENTS.md` e un `CLAUDE.md` che lo richiama; non sovrascrive mai | Solo `AGENTS.md`; solo `CLAUDE.md` | Lo leggono Claude Code e gli altri agenti; le convenzioni dell'ente scritte a mano non si perdono |
| Guida generica stampata da `pynteracta-dtm guide` | Copiata nel repository; solo nel sito | Sempre allineata alla versione installata; nessuna copia che invecchia |
| La guida descrive i comandi di oggi e dice che la pubblicazione la fa una persona fino a `views deploy` | Descrivere già `deploy` | La guida non promette comandi che non esistono |
| Tutti i comandi `views` chiedono `project`, `custom_dataset` e `content_dir` esistente | Chiedere solo ciò che serve a ogni comando | Regola semplice; le dipendenze si riconoscono dal nome del dataset personalizzato |
| Output `table|json`, nessun `--export` | `--export` anche qui | Non sono righe del datamart; il JSON basta a script e agenti |
| Nei log mai SQL e descrizioni | SQL a livello `debug` | I letterali possono contenere dati personali (RNF-007) |

## Verifica manuale

Nessuna obbligatoria: tutti i criteri si dimostrano con BigQuery simulato e cartelle temporanee.
Come nelle spec precedenti, un test di integrazione facoltativo, fuori dal giro normale, può
lanciare su un progetto reale indicato da variabili d'ambiente `views pull` in una cartella
temporanea, `views check` sui file importati, `views check --published` e `views diff`, che deve
dare tutto "uguale" (RNF-009). È solo lettura, quindi non tocca la questione aperta sulle
scritture nei test di integrazione.

## Domande aperte

Nessuna.
