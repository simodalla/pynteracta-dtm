# 12 – Usabilità della CLI: opzioni, output e avanzamento

Stato: approvata
Branch: `spec_12_usabilita-cli`
Requisiti del PRD: RF-012, RF-013, RNF-011; toccati RF-014 (libreria), RF-023 e RF-023a (codici di
uscita), RF-024 (guida), RF-025 (standard error), RNF-001, RNF-003, RNF-007, RNF-008, RNF-009; ADR
0001 (limiti che si possono solo stringere) e ADR 0003 (documentazione in due lingue)
Dipende da: spec 02 (chiusa): opzioni globali e stato della CLI; spec 03 (chiusa): log e standard
error; spec 05 (chiusa): `query`, `preview` ed export; spec 06–09 (chiuse): comandi `views`,
`tables` ed `export`; spec 10 (chiusa): `tasks`. Lascia alla spec 13 il primo uso e la scoperta dei
comandi

## Scopo

Chi usa la CLI, prima di tutto un agente o uno script, scrive le opzioni dove gli viene naturale,
sceglie una volta sola il formato di uscita, riceve solo i campi che gli servono e legge tabelle con
i valori interi. Chi lavora al terminale vede che un'operazione lunga sta procedendo.

## Comportamento attuale

- `--output table|json` è un'opzione globale e si accetta solo prima del comando: dopo il comando è
  un errore d'uso (2). Non ha una forma breve né una variabile d'ambiente. I comandi che stampano
  solo una conferma (`config set`, `config add-profile`, `config remove-profile`,
  `config use-profile`, `auth login`, `auth logout`) la ignorano.
- Non esistono `-h`, `-V` e `-y`; esistono solo `--help`, `--version` e `--yes`.
- `tasks list` e `tasks get` mostrano tutti i campi non nascosti: 13, o 17 con `--names`. `preview`
  mostra tutte le colonne non nascoste. Le colonne non si possono scegliere.
- Fuori da un terminale le tabelle si adattano a una larghezza fissa, e i valori lunghi vanno a capo
  dentro le celle.
- Il JSON a video è sempre indentato.
- Stime, tetti e byte fatturati sono interi grezzi, in tabella e in JSON.
- `config list` mostra `hidden_columns` come un elenco Python, `config show` come nomi separati da
  virgole.
- Durante le attese nessun comando dà segni di avanzamento; la copia di una tabella può durare fino
  a 30 minuti.

## Comportamento

### Formato di uscita

`--output table|json`, con la forma breve `-o`, si scrive prima del comando o dopo. Dopo il comando
la accettano tutti i comandi in cui oggi il formato ha effetto: `config show`, `config get`,
`config list`, `auth status`, i comandi `catalog`, `content`, `views`, `tables`, `export` e `tasks`,
`query`, `preview` e `guide`. I comandi che stampano solo una conferma non la accettano dopo il
nome, e continuano a ignorarla prima.

La variabile d'ambiente `PYNTERACTA_DTM_OUTPUT` dà il formato quando nessuna opzione lo indica. La
precedenza è: opzione dopo il comando, opzione prima del comando, variabile, `table`. Una variabile
vuota vale come assente; maiuscole e minuscole non contano. Un valore non valido, quando la
variabile deciderebbe il formato, è un errore di configurazione (3) che la nomina. Non impedisce di
leggere l'aiuto o la versione, né di usare un'opzione esplicita o un comando che non usa il formato.

Il formato non cambia mai da solo: senza opzioni né variabile resta `table`, anche fuori da un
terminale.

### Forme brevi

- `-h` equivale a `--help` alla radice, sui gruppi e sui comandi.
- `-V` equivale a `--version`.
- `-y` equivale a `--yes` su `views deploy` e `tables materialize`, con gli stessi controlli.

### Scelta dei campi

`--fields` accetta un elenco di nomi separati da virgole su `tasks list`, `tasks get` e `preview`:

- per i task i nomi sono quelli dei campi del task; per `preview` quelli delle colonne di primo
  livello della tabella o vista;
- il confronto non distingue maiuscole e minuscole; spazi attorno ai nomi, nomi vuoti e ripetizioni
  si ignorano;
- i campi escono nell'ordine in cui sono chiesti, in tabella, in JSON e nei file di `--export`, dove
  il comando la prevede. Le intestazioni hanno il nome proprio del campo o della colonna, non la
  forma scritta da chi chiede;
- da BigQuery si leggono solo le colonne che servono ai campi chiesti, ai filtri, all'ordinamento e
  alle unioni.

`--fields` non allarga nessun limite. Esce con 2, dicendo quale campo e perché, quando:

- il campo non esiste; il messaggio elenca quelli ammessi, senza quelli nascosti;
- il campo è nascosto da `hidden_columns`;
- il campo è un nome o un'email degli assegnatari e manca `--names`; il messaggio indica l'opzione;
- l'elenco non contiene nessun nome.

Per i task, e per una colonna nascosta di `preview`, l'errore arriva prima di ogni richiesta di
rete. Per una colonna inesistente di `preview` servono i metadati, che non costano nulla: nessuna
riga è letta e nessun job parte.

`--names` con un `--fields` che non chiede nessun nome non fa leggere i nomi.

Da Python l'elenco dei task, la lettura di un task, l'export dei task e l'anteprima accettano la
stessa scelta, con gli stessi rifiuti come eccezioni. Senza la scelta danno gli stessi risultati di
oggi.

### Campi predefiniti di `tasks list`

Senza `--fields`, `tasks list` in tabella mostra `task_id`, `post_id`, `title`, `state`, `due_at`,
`assignee_user_id`, `assignee_group_id` e `community_id`; con `--names` aggiunge
`assignee_first_name`, `assignee_last_name`, `assignee_email` e `assignee_group_name`. I campi
nascosti non compaiono. Se sono tutti nascosti si mostrano gli altri campi visibili.

JSON e file esportati hanno tutti i campi, come oggi. `tasks get` li mostra tutti anche in tabella.

### Tabelle e JSON

- Quando lo standard output non è un terminale, le tabelle hanno la larghezza che serve: ogni riga
  di dati sta su una sola riga di testo e nessun valore è troncato. Un ritorno a capo dentro un
  valore si scrive `\n`. A terminale le tabelle si adattano alla larghezza, come oggi.
- Quando lo standard output non è un terminale, il JSON sta su una sola riga, senza spazi superflui.
  A terminale resta indentato. Il contenuto è lo stesso, e i file di `--export` non cambiano.
- Nelle tabelle stime, tetti e byte fatturati hanno un'unità binaria e un decimale (`1.0 GiB`), o
  sono interi sotto i 1024 byte (`512 B`). In JSON restano interi. I comandi `config` mostrano
  `max_bytes_billed` come intero, perché è il valore da scrivere nel profilo.
- `config list` mostra `hidden_columns` come `config show`.

### Avanzamento

Se lo standard error è un terminale, i comandi che attendono BigQuery (`auth status --check` e i
comandi `catalog`, `query`, `preview`, `tasks`, `views`, `tables`, `export`) mostrano lì una riga che
si aggiorna, con la fase in corso e il tempo trascorso. Quando il comando lavora su più oggetti, la
riga dice anche quale e quanti sono in tutto. La riga sparisce alla fine, prima di una domanda di
conferma, in caso di errore e di interruzione; non si mescola con avvisi e log.

Se lo standard error non è un terminale non si scrive nulla. Lo standard output non cambia mai. Da
Python nessuna funzione scrive l'avanzamento da sé.

### Che cosa cambia per chi usa già la CLI

Comandi, opzioni e codici di uscita di oggi restano validi. Cambiano solo:

1. l'aspetto delle tabelle fuori da un terminale;
2. i byte nelle tabelle;
3. i campi di `tasks list` in tabella;
4. gli spazi e i ritorni a capo del JSON fuori da un terminale.

Le pagine della documentazione che descrivono questi punti lo dicono.

### Guida e documentazione

La guida per l'agente consiglia di impostare `PYNTERACTA_DTM_OUTPUT=json`, dice dove si può scrivere
`--output` e di chiedere con `--fields` solo i campi che servono. README e pagine di `docs/`
toccate si aggiornano con la loro traduzione italiana, con valori finti.

## Criteri di accettazione

| Id | Criterio | Requisiti |
|---|---|---|
| 12-C01 | Per ogni comando in cui il formato ha effetto, `--output json` e `-o json` scritti dopo il comando, e `-o json` scritto prima, danno lo stesso standard output e lo stesso codice di uscita di `--output json` scritto prima; un valore non previsto esce con 2 nelle due posizioni; `config set` con `--output` dopo il comando esce con 2. | RF-013, RNF-011 |
| 12-C02 | Con `--output json` prima del comando e `--output table` dopo, l'uscita è una tabella; con i valori scambiati è JSON. | RF-013 |
| 12-C03 | Con `PYNTERACTA_DTM_OUTPUT=json` e nessuna opzione l'uscita è JSON; `--output table`, prima o dopo il comando, dà una tabella; con la variabile vuota o assente l'uscita è una tabella, anche fuori da un terminale. | RF-013 |
| 12-C04 | Con `PYNTERACTA_DTM_OUTPUT` a un valore non valido un comando che usa il formato esce con 3 prima di ogni richiesta di rete, con un messaggio che nomina la variabile e i valori ammessi; lo stesso comando con `--output json`, prima o dopo, riesce; `--help`, `-h`, `--version` e `config set` riescono. | RF-013, RF-023a |
| 12-C05 | `-h` dà lo stesso testo e lo stesso codice di `--help` alla radice, su un gruppo e su un comando, anche con una variabile del livello di log non valida; `-V` dà lo stesso risultato di `--version`; `-y` su `views deploy` e `tables materialize` scrive senza chiedere come `--yes`, e con `--dry-run` esce con 2. | RNF-011 |
| 12-C06 | `tasks list` e `tasks get` con `--fields` mostrano solo i campi chiesti, nell'ordine chiesto e senza distinguere maiuscole, spazi e ripetizioni, in tabella e in JSON; `tasks list --export` scrive nel file le stesse colonne nello stesso ordine; la query seleziona solo le colonne che servono e, con `--names` ma nessun nome chiesto, non nomina `DIM_UTENTE` né `DIM_GROUP`; un filtro su un campo non chiesto si applica. | RF-012, RF-026 |
| 12-C07 | `preview` con `--fields` mostra ed esporta solo le colonne chieste, nell'ordine chiesto; per una tabella la lettura delle righe chiede solo quelle colonne, per una vista la query seleziona solo quelle; una colonna annidata chiesta per nome esce intera. | RF-011, RF-026 |
| 12-C08 | `--fields` con un campo inesistente, nascosto da `hidden_columns`, personale senza `--names`, o senza nessun nome esce con 2, con il campo e il motivo nel messaggio e lo standard output vuoto, senza job né lettura di righe; per i task e per le colonne nascoste di `preview` senza richieste di rete; l'elenco dei campi ammessi non contiene quelli nascosti. | RF-026, RNF-008 |
| 12-C09 | Senza `--fields`, `tasks list` in tabella mostra i campi brevi, con `--names` anche i quattro dei nomi, meno quelli nascosti; con i campi brevi tutti nascosti mostra gli altri visibili; in JSON e nel file esportato ci sono tutti i campi visibili; `tasks get` in tabella li mostra tutti. | RF-012, RNF-008 |
| 12-C10 | Con lo standard output che non è un terminale, una tabella con valori più lunghi di 80 caratteri ha una sola riga di testo per ogni riga di dati, con i valori interi e i ritorni a capo scritti `\n`; con un terminale simulato di 80 colonne nessuna riga di testo supera la larghezza. | RF-013 |
| 12-C11 | Con lo standard output che non è un terminale il documento JSON sta su una riga ed è uguale, una volta letto, a quello scritto a terminale, che è indentato; il file scritto da `--export` in JSON ha lo stesso contenuto di prima, byte per byte. | RF-013 |
| 12-C12 | Nelle tabelle di `query --dry-run`, `views check`, `tables check`, `tables materialize`, `export check` ed `export run` i byte hanno l'unità (`512 B`, `1.0 GiB`) e un valore assente resta una cella vuota; in JSON sono gli stessi interi; `config show`, `config get` e `config list` mostrano `max_bytes_billed` come intero. | RF-013 |
| 12-C13 | `config list` e `config show` mostrano in tabella lo stesso testo per un `hidden_columns` con due nomi, separati da virgole; il JSON di `config list` resta un elenco. | RF-001, RF-013 |
| 12-C14 | Con lo standard error su un terminale simulato e BigQuery simulato lento, ogni famiglia di comandi che attende BigQuery scrive la fase e il tempo trascorso; `tables materialize`, `views deploy` ed `export run` anche il nome dell'oggetto e il conteggio; la riga è cancellata alla fine, prima della domanda di conferma, dopo un errore e dopo un'interruzione, e avvisi e messaggi d'errore restano leggibili per intero. | RF-027 |
| 12-C15 | Con lo standard error che non è un terminale l'avanzamento non vi scrive nulla; lo standard output è identico con e senza avanzamento, in tabella e in JSON; le funzioni della libreria non scrivono su nessuno dei due. | RF-027, RF-014, RF-025 |
| 12-C16 | In una serie di test con valori riconoscibili (righe, nomi, email, testo SQL, valori dei filtri, token), su comandi riusciti e falliti, nessuno di questi valori compare nell'avanzamento né nei log. | RNF-001, RNF-007, RF-027 |
| 12-C17 | Da Python elenco dei task, lettura di un task, export dei task e anteprima accettano la scelta dei campi con le regole di 12-C06, 12-C07 e 12-C08, e i rifiuti sono eccezioni derivate dall'eccezione base; senza la scelta danno gli stessi risultati di prima. | RF-014, RF-026 |
| 12-C18 | `pynteracta-dtm guide` descrive `PYNTERACTA_DTM_OUTPUT`, le due posizioni di `--output` e `--fields`; le pagine di `docs/` e i README toccati descrivono opzioni, variabile, avanzamento e cambiamenti nelle due lingue, e `scripts/docs_site.py build` riesce. | RF-024, RNF-003, RNF-011 |
| 12-C19 | I test di questa spec non chiamano BigQuery, Google né Interacta e usano valori finti e riconoscibili. | RNF-009, RNF-003 |

## Casi limite

- `PYNTERACTA_DTM_OUTPUT=json` e `views deploy` o `tables materialize` senza `--yes` né `--dry-run`,
  anche a terminale → uscita 2, come oggi con `--output json` (12-C03).
- `PYNTERACTA_DTM_OUTPUT=JSON` → vale come `json` (12-C03).
- `--fields` con uno spazio dopo la virgola, un nome ripetuto o una virgola in coda → stesso
  risultato dell'elenco pulito (12-C06).
- `--fields ""` o `--fields ","` → uscita 2 (12-C08).
- Colonna chiesta che è nascosta e non esiste → vale il rifiuto per colonna nascosta, senza rete
  (12-C08).
- `--fields` con il nome della colonna d'origine di un campo del task (`NOME_TASK`) → campo
  inesistente, uscita 2 (12-C08).
- `--fields assignee_email --names` con `assignee_email` nascosto → uscita 2, perché nascosto
  (12-C08).
- `tasks list --fields title` → le righe restano in ordine di id, anche se l'id non compare (12-C06).
- Una colonna della piattaforma che manca ma non serve ai campi chiesti → nessun errore, come per
  una colonna nascosta (12-C06).
- Standard output su file e standard error a terminale → tabella a larghezza piena o JSON su una
  riga, con l'avanzamento a terminale (12-C10, 12-C11, 12-C14).
- Tabella senza righe fuori da un terminale → la sola intestazione (12-C10).
- Zero byte → `0 B` (12-C12).
- Interruzione con Ctrl-C durante l'attesa → riga cancellata, poi esito e codice di oggi (12-C14).

## Dati personali e segreti

La spec non legge dati nuovi e non ne conserva. `--fields` riduce ciò che si legge da BigQuery e ciò
che arriva a un agente. Non scavalca `hidden_columns`, `max_rows` né la richiesta esplicita di
`--names` (RNF-008, ADR 0001).

L'avanzamento riporta solo fasi, nomi di viste, tabelle, esportazioni e dataset, conteggi e tempo:
mai valori delle righe, testo SQL, valori dei filtri, email o segreti (RNF-001, RNF-007). I nomi
degli oggetti vanno solo al terminale di chi ha lanciato il comando. I messaggi di rifiuto di
`--fields` nominano campi, mai valori.

## Requisiti nuovi

Con il task di chiusura entrano nel PRD:

- **RF-026** (provvisorio). Scelta dei campi: `tasks list`, `tasks get` e `preview` accettano
  `--fields`, che limita i campi letti, mostrati ed esportati e ne decide l'ordine, senza allargare i
  limiti di RNF-008.
- **RF-027** (provvisorio). Avanzamento: i comandi che attendono BigQuery mostrano fase e tempo sullo
  standard error, solo se è un terminale e senza dati delle righe.

Si precisano:

- RF-012: campi predefiniti di `tasks list` in tabella;
- RF-013: posizioni di `--output`, forma breve, variabile e precedenza, tabelle e JSON fuori da un
  terminale, byte leggibili in tabella;
- RF-024: la guida descrive variabile, posizioni di `--output` e `--fields`.

## Fuori ambito

- Spec 13: configurazione guidata del profilo, filtro per nome in `catalog list`, completamento della
  shell documentato, aiuto e codice di uscita dei gruppi senza comando.
- `--fields` su `query`, dove le colonne le sceglie il SQL, e sui comandi `catalog`, `config`,
  `views`, `tables` ed `export`.
- Percorsi puntati in `--fields` per una parte di una colonna annidata.
- `yaml` come formato a video.
- Errori e avvisi in JSON sullo standard error.
- JSON automatico fuori da un terminale.
- Avanzamento a righe di testo per i log dei timer.
- Un campo del profilo per il formato di uscita o per i campi predefiniti.
- Opzioni `--quiet` e `--no-color`.

## Decisioni

| Decisione | Alternative scartate | Motivo |
|---|---|---|
| Due spec: qui opzioni, output e avanzamento; primo uso e scoperta nella 13 | Una spec sola | Ognuna si chiude e si verifica da sola |
| In caso di conflitto prevalgono agenti e script | La persona al terminale; tutti allo stesso modo | Scelta del maintainer |
| Rotture ammesse se elencate; nessuna tocca comandi, opzioni o codici di uscita | Solo aggiunte | Scelta del maintainer; le quattro modifiche riguardano la resa a video |
| `--output` prima e dopo il comando, con precedenza a quella dopo | Solo dopo il comando | Come in `pynteracta` (RNF-011); i timer già scritti continuano a funzionare |
| `--output` dopo il comando solo dove ha effetto | Su tutti i comandi | Un'opzione accettata e ignorata inganna chi la usa |
| Variabile `PYNTERACTA_DTM_OUTPUT` | JSON automatico fuori da un terminale; solo l'opzione | Un agente la imposta una volta, e il formato non cambia da solo |
| Variabile non valida → 3 | Ignorarla con un avviso | Come la variabile del livello di log |
| `--fields` su `tasks` e `preview` | Solo `tasks`; tutti i comandi con righe | Sono i comandi con molte colonne e con dati che arrivano al modello |
| Campo nascosto, sconosciuto o personale senza `--names` → 2 | Ometterlo con un avviso | Uno script potrebbe non accorgersi del campo che manca |
| Solo nomi di primo livello, come `hidden_columns` | Percorsi puntati come in `pynteracta` | La stessa regola di confronto per scegliere e per nascondere, senza aggiramenti |
| Insieme breve di `tasks list` solo in tabella | Ridotto ovunque; tutti i campi | La tabella si legge e gli script che usano il JSON non si rompono |
| Tabelle a larghezza piena fuori da un terminale | Come oggi; testo con tabulazioni | Valori interi per `grep` e agenti, senza un terzo formato |
| Ritorni a capo scritti `\n` nelle tabelle fuori da un terminale | Lasciarli nel testo | Senza, una riga di dati occuperebbe più righe di testo |
| JSON compatto fuori da un terminale | Sempre indentato | Stesso contenuto con meno testo per il modello |
| Errori in testo anche con il JSON | Errori in JSON | I codici di uscita distinguono già i casi; lo standard error ha anche avvisi e log in testo |
| Byte leggibili in tabella, interi in JSON e nei comandi `config` | Tutte e due le forme; solo interi | La tabella è per leggere, il JSON per calcolare; in `config` il valore si riscrive così com'è |
| Avanzamento solo con lo standard error a terminale | Righe di testo anche altrove | Agenti e timer non ricevono testo in più |

## Verifica manuale

La resa della riga di avanzamento su un terminale vero (aggiornamento, cancellazione, convivenza con
la domanda di conferma) si guarda a mano con un comando lungo: i test usano un terminale simulato,
che prova i testi e le cancellazioni ma non l'effetto a video. Non serve scrivere su BigQuery: basta
`views check` o `export run --dry-run`.

## Domande aperte

Nessuna.
