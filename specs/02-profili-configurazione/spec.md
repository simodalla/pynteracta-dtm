# 02 – Profili e configurazione

Stato: approvata
Branch: `spec_02_profili_configurazione`
Requisiti del PRD: RF-001, RF-014; toccati RF-013, RF-023, RNF-002, RNF-003, RNF-006, RNF-009,
RNF-011, RNF-012
Dipende da: spec 01 (chiusa): pacchetto, comando `pynteracta-dtm`, controlli. Lascia pronto per la
spec dell'autenticazione (RF-002…RF-005) e per quelle del catalogo e della lettura, che leggono il
profilo risolto

## Scopo

Chi usa `pynteracta-dtm` descrive una volta, in un file proprio, a quale progetto BigQuery e a
quali dataset collegarsi, con quale client OAuth dell'ente, dove starà la sessione, con quale
tetto ai byte e dove sta il repository dei contenuti; può tenere più profili e cambiarli. Ogni
valore si può sovrascrivere con una variabile d'ambiente o con un'opzione della CLI, e la libreria
offre la stessa risoluzione da Python. Le spec successive trovano un profilo risolto e convalidato
senza dover leggere file o variabili da sé.

## Comportamento attuale

Nessuno: funzione nuova. Il comando `pynteracta-dtm` sa solo dire la versione (`--version`) e
mostrare l'aiuto; non legge configurazione, non apre connessioni e non scrive file (spec 01).

## Comportamento

### Chi la usa

- **Operatore**, sulla propria postazione: prepara i profili con i comandi `config` o scrivendo
  il file a mano, e sceglie il profilo su cui lavorare.
- **Gestore del server**: configura il profilo dell'utenza di servizio, di norma con le variabili
  d'ambiente lette dai timer, e dichiara in modo esplicito che la sessione sta su file.
- **Sviluppatore di automazioni**: risolve un profilo da Python, con gli stessi valori e la stessa
  precedenza della CLI.

Nessuna di queste operazioni richiede un login o una connessione: la configurazione è locale.

### Il file

Il file di configurazione è proprio di `pynteracta-dtm`, distinto da quello di `pynteracta`, e si
chiama `config.toml`:

- su Linux e macOS sta in `$XDG_CONFIG_HOME/pynteracta-dtm/config.toml`, cioè
  `~/.config/pynteracta-dtm/config.toml` quando la variabile non c'è (convenzione XDG anche su
  macOS, come in `pynteracta`);
- su Windows sta nella cartella di configurazione dell'utente indicata dalla piattaforma;
- la variabile `PYNTERACTA_DTM_CONFIG_FILE` e l'opzione globale `--config-file` indicano un
  altro percorso; l'opzione vince sulla variabile.

La forma è quella di `pynteracta`: una chiave `current_profile` con il nome del profilo corrente
e una tabella `[profiles.<nome>]` per ogni profilo. Un esempio, con valori finti:

```toml
current_profile = "example"

[profiles.example]
project = "example-project-123"
read_dataset = "example_read"
custom_dataset = "example_custom"
google_client_id = "000000000000-example.apps.googleusercontent.com"
max_bytes_billed = 1073741824
content_dir = "~/example-content"
pynteracta_profile = "example"
```

Se il file non esiste, la configurazione è vuota e il profilo corrente è `default`.

### I campi del profilo

| Chiave | Significato | Predefinito | Regole |
|---|---|---|---|
| `project` | id del progetto BigQuery del datamart | nessuno | forma di un id di progetto Google Cloud: da 6 a 30 caratteri, lettere minuscole, cifre e trattini, inizia con una lettera e non finisce con un trattino |
| `read_dataset` | dataset di lettura, con le viste fornite da Interacta | nessuno | forma di un nome di dataset BigQuery: lettere, cifre e trattini bassi, al massimo 1024 caratteri |
| `custom_dataset` | dataset personalizzato dell'ente | nessuno | come `read_dataset`, e diverso da `read_dataset` |
| `google_client_id` | id del client OAuth "Desktop" dell'ente | nessuno | testo non vuoto. Non è un segreto; il client secret non sta mai nel file |
| `session_store` | dove sta la sessione Google (RNF-002) | `keychain` | `keychain` oppure `file` |
| `session_dir` | cartella della sessione quando `session_store = "file"` | nessuno | percorso; obbligatorio con `file`, ignorato con `keychain` |
| `max_bytes_billed` | tetto ai byte fatturabili per query (RNF-006) | 1073741824 (1 GiB) | intero maggiore di zero |
| `content_dir` | cartella del repository dei contenuti (RF-015) | nessuno | percorso |
| `pynteracta_profile` | profilo di `pynteracta` per le etichette dei campi (RF-009) | nessuno | testo non vuoto |

Nei percorsi `~` diventa la cartella dell'utente. Nessuna regola controlla che progetto, dataset,
client o cartelle esistano: la convalida è solo di forma e non usa la rete.

`session_store` e `session_dir` dicono soltanto dove starà la sessione: login, lettura della
sessione e controllo dei permessi del file sono della spec dell'autenticazione. Che `session_dir`
sia ignorato con `keychain` permette di impostare i due campi in qualunque ordine.

### Precedenza

Il valore di ogni campo si risolve così, dal più debole al più forte:

1. il valore predefinito della tabella;
2. il valore nel profilo del file;
3. la variabile d'ambiente `PYNTERACTA_DTM_<CHIAVE IN MAIUSCOLO>` (per esempio
   `PYNTERACTA_DTM_MAX_BYTES_BILLED`); una variabile vuota conta come assente;
4. l'opzione globale della CLI, o l'override passato dalla libreria.

Il profilo su cui lavorare è quello di `--profile`, altrimenti quello di
`PYNTERACTA_DTM_PROFILE`, altrimenti `current_profile` del file, altrimenti `default`. Un profilo
nominato con l'opzione, con la variabile o con `current_profile` che nel file non esiste è un
errore di configurazione; fa eccezione `default`, che se manca vale come profilo vuoto, così sul
server o nei test bastano le variabili d'ambiente.

Il profilo risolto deve rispettare le regole della tabella, quale che sia la provenienza dei
valori: una variabile d'ambiente o un'opzione non valida è un errore di configurazione come un
valore sbagliato nel file.

### Campi necessari

Progetto e dataset non hanno un predefinito, ma un profilo senza di essi è comunque valido: così
i comandi `config` funzionano su un file appena creato. Chi ha bisogno di un campo (le spec del
catalogo, della lettura, delle viste, del login) lo chiede al profilo risolto; se manca, riceve un
errore di configurazione che nomina la chiave, la variabile d'ambiente e l'opzione con cui
impostarla.

### Opzioni globali della CLI

Valgono per ogni comando e stanno prima del sottocomando:

- `--profile <nome>` e `--config-file <percorso>`;
- `--output table|json`, formato dell'uscita a video dei comandi che stampano dati (RF-013); il
  predefinito è `table`;
- un override per ogni campo del profilo: `--project`, `--read-dataset`, `--custom-dataset`,
  `--google-client-id`, `--session-store`, `--session-dir`, `--max-bytes-billed`,
  `--content-dir`, `--pynteracta-profile`.

Aiuto e messaggi sono in inglese. `--version`, `--help` e il comportamento senza argomenti restano
quelli della spec 01.

### I comandi `config`

Leggono e scrivono il file indicato da `--config-file`, dalla variabile o dal percorso
predefinito, e lavorano sul profilo di `--profile`, della variabile o di `current_profile`:

- `config set <chiave> <valore>`: scrive il campo nel profilo, creando file, cartella e profilo
  se mancano. Prima di scrivere controlla che la chiave esista e che il profilo che ne risulta
  rispetti le regole della tabella; se no, non scrive nulla. Il resto del file (altri profili,
  commenti, formattazione) resta com'era. Il valore si scrive con il suo tipo (un intero come
  intero);
- `config get <chiave>`: stampa il valore della chiave scritto nel profilo del file. Una chiave
  valida ma non impostata nel file dà un messaggio e codice 1; per il valore effettivo c'è
  `config show`;
- `config list`: tutti i profili del file con le loro chiavi, indicando il profilo corrente;
- `config show`: il profilo risolto, con tutti i campi, il valore effettivo e la provenienza di
  ciascuno (`default`, `file`, `env`, `cli`); i campi senza valore compaiono vuoti;
- `config add-profile <nome>`: crea un profilo vuoto; se esiste già, è un errore;
- `config remove-profile <nome>`: toglie il profilo; se era quello corrente, `current_profile`
  torna a `default`. Un profilo che non esiste è un errore;
- `config use-profile <nome>`: imposta `current_profile`; il profilo deve esistere nel file.

`list`, `get` e `show` rispettano `--output`: in `table` una tabella leggibile, in `json` un
documento JSON sullo standard output, senza altro testo. I comandi che scrivono stampano una riga
di conferma.

Nessun comando `config` riscrive un file che non riesce a leggere.

### Errori e codici di uscita

| Situazione | Codice |
|---|---|
| riuscita | 0 |
| `config get` di una chiave non impostata nel file | 1 |
| uso sbagliato: comando o opzione inesistente, valore di `--output` non previsto (spec 01) | 2 |
| errore di configurazione: file TOML illeggibile, chiave sconosciuta nel file o in `config set`, valore non valido da qualunque provenienza, profilo nominato assente, profilo già esistente in `add-profile` | 3 |

Il messaggio d'errore va sullo standard error e dice cosa correggere: il file e, quando si
conosce, la chiave o la riga; il profilo coinvolto; la variabile o l'opzione da cui viene un
valore non valido. Gli altri codici di RF-023 (sessione scaduta, viste non valide, errore di
BigQuery) li fissano le spec che li introducono, senza riusare 1, 2 e 3.

### Dalla libreria

Da Python si può:

- sapere il percorso del file che verrà usato;
- caricare il file in un oggetto tipizzato con tutti i profili e il profilo corrente;
- risolvere un profilo per nome, con un percorso del file e degli override facoltativi, e
  ottenere un oggetto tipizzato con i campi della tabella, convalidati;
- per ogni campo del profilo risolto, sapere da dove viene il valore;
- chiedere un campo necessario e ricevere, se manca, un'eccezione di configurazione che nomina
  chiave, variabile e opzione.

Gli errori di configurazione sono una sola famiglia di eccezioni, distinguibile dalle altre. La
libreria non configura il logging e non scrive sullo standard output (RNF-011).

### Documentazione

Il sito, in inglese, ha una pagina "Configuration": percorso del file, forma, tabella dei campi
con predefiniti e regole, variabili d'ambiente, precedenza, opzioni globali, comandi `config`,
codici di uscita, esempi con valori finti. Ha anche la pagina di riferimento API dell'interfaccia
pubblica di configurazione, generata dai docstring.

## Criteri di accettazione

| Id | Criterio | Requisiti |
|---|---|---|
| 02-C01 | Senza file di configurazione e senza variabili `PYNTERACTA_DTM_*`, `pynteracta-dtm config show` esce con 0 e riporta il profilo `default` con `session_store` = `keychain` e `max_bytes_billed` = 1073741824, entrambi con provenienza `default`, e i campi senza predefinito vuoti. | RF-001, RNF-002, RNF-006 |
| 02-C02 | Senza `XDG_CONFIG_HOME`, `PYNTERACTA_DTM_CONFIG_FILE` e `--config-file`, su Linux e macOS il file usato è `~/.config/pynteracta-dtm/config.toml`; con `XDG_CONFIG_HOME` impostata è `$XDG_CONFIG_HOME/pynteracta-dtm/config.toml`; con `PYNTERACTA_DTM_CONFIG_FILE` è quel percorso; con anche `--config-file` vince l'opzione. | RF-001 |
| 02-C03 | Quando uno stesso campo ha un valore nel file, uno nella variabile `PYNTERACTA_DTM_<CHIAVE>` e uno nell'opzione globale, `config show` riporta il valore dell'opzione con provenienza `cli`; senza opzione quello della variabile con provenienza `env`; senza variabile quello del file con provenienza `file`. Una variabile vuota conta come assente. | RF-001 |
| 02-C04 | Il profilo usato è quello di `--profile`, altrimenti quello di `PYNTERACTA_DTM_PROFILE`, altrimenti `current_profile` del file, altrimenti `default`: con quattro configurazioni che differiscono solo per questo, `config show` mostra i valori del profilo atteso. | RF-001 |
| 02-C05 | Quando il profilo nominato da `--profile`, da `PYNTERACTA_DTM_PROFILE` o da `current_profile` non esiste nel file e non si chiama `default`, ogni comando che risolve il profilo esce con codice 3 e un messaggio sullo standard error che nomina il profilo; se si chiama `default`, il profilo vale vuoto e il comando riesce. | RF-001, RF-023 |
| 02-C06 | `config set` con una chiave della tabella e un valore valido scrive il campo nel profilo scelto, creando file, cartella e profilo se mancano, con il tipo del campo (un intero come intero TOML); commenti, altri profili e altre chiavi del file restano invariati, ed esce con 0. | RF-001 |
| 02-C07 | `config set` con una chiave che non è nella tabella, o con un valore che viola una regola della tabella (id di progetto o nome di dataset di forma sbagliata, dataset personalizzato uguale a quello di lettura, `max_bytes_billed` non intero o ≤ 0, `session_store` diverso da `keychain` e `file`, `session_store = file` senza `session_dir`), esce con codice 3, nomina la chiave nel messaggio e lascia il file identico byte per byte (o assente, se non c'era). | RF-001, RF-023 |
| 02-C08 | `config set session_dir <percorso>` con `session_store = keychain` riesce; dopo, `config set session_store file` riesce. `config show` riporta `session_dir` con `~` espanso nella cartella dell'utente, e così `content_dir`. | RF-001, RNF-002 |
| 02-C09 | Quando una variabile `PYNTERACTA_DTM_<CHIAVE>` o un'opzione globale porta un valore che viola le regole della tabella, ogni comando che risolve il profilo esce con codice 3 e il messaggio nomina la variabile o l'opzione da cui viene il valore. | RF-001, RF-023 |
| 02-C10 | Quando il file non è TOML valido, o un profilo contiene una chiave che non è nella tabella, ogni comando `config` esce con codice 3, il messaggio nomina il file e, per la chiave sconosciuta, la chiave; il file resta identico byte per byte anche dopo `config set`, `add-profile`, `remove-profile` e `use-profile`. | RF-001, RF-023 |
| 02-C11 | `config get <chiave>` stampa il valore scritto nel profilo del file ed esce con 0; con una chiave della tabella non impostata nel file esce con 1 e un messaggio sullo standard error; con una chiave che non è nella tabella esce con 3. | RF-001 |
| 02-C12 | `config add-profile <nome>` crea un profilo vuoto e con un nome già presente esce con 3; `config use-profile <nome>` imposta `current_profile` e con un profilo assente esce con 3; `config remove-profile <nome>` toglie il profilo, riporta `current_profile` a `default` se toglie il profilo corrente, e con un profilo assente esce con 3. | RF-001 |
| 02-C13 | `config list`, `config get` e `config show` con `--output json` scrivono sullo standard output solo un documento JSON valido, con la struttura documentata nella pagina "Configuration"; con `--output table`, o senza opzione, scrivono una tabella; con un altro valore di `--output` escono con codice 2. | RF-013 |
| 02-C14 | Dalla libreria, la risoluzione di un profilo con un percorso del file e degli override restituisce un oggetto tipizzato con i campi della tabella e la provenienza di ciascuno, con la stessa precedenza della CLI; chiedere al profilo risolto un campo necessario che manca solleva un'eccezione della famiglia degli errori di configurazione, il cui messaggio nomina la chiave, la variabile `PYNTERACTA_DTM_<CHIAVE>` e l'opzione globale. | RF-001, RF-014 |
| 02-C15 | Durante i comandi `config` e la risoluzione di un profilo nessuna connessione di rete viene aperta e il portachiavi di sistema non viene letto né scritto. | RF-001, RNF-002, RNF-009 |
| 02-C16 | `uv run mkdocs build --strict` riesce con la pagina "Configuration" e la pagina di riferimento API della configurazione nella navigazione; gli esempi di quelle pagine usano solo valori finti e riconoscibili (`example`). | RF-001, RF-014, RNF-003 |

## Casi limite

- File assente → configurazione vuota, profilo `default` vuoto, `config show` riesce (02-C01).
- Cartella del file assente al primo `config set` → creata (02-C06).
- `current_profile` che punta a un profilo tolto a mano dal file → errore 3, salvo `default`
  (02-C05).
- TOML rotto, o chiave scritta male nel file → errore 3, file intatto, nessun comando lo riscrive
  (02-C10).
- Variabile d'ambiente vuota → come assente (02-C03).
- Variabile o opzione con valore non valido → errore 3 che ne nomina la provenienza (02-C09).
- `max_bytes_billed` scritto come testo (`"1000"`) da `config set` → scritto come intero; un
  testo non numerico → errore 3 (02-C06, 02-C07).
- I due dataset uguali, impostati in qualunque ordine o da provenienze diverse → errore 3 (02-C07,
  02-C09).
- `session_store = file` senza `session_dir` → errore 3; `session_dir` impostata prima con
  `keychain` → ammessa (02-C07, 02-C08).
- Rimozione del profilo corrente → `current_profile` torna a `default` (02-C12).
- Campo necessario mancante quando una spec successiva lo usa → eccezione di configurazione con
  chiave, variabile e opzione (02-C14).

## Dati personali e segreti

Il file contiene identificativi tecnici dell'ente (progetto, dataset, id del client OAuth, nome
di un profilo `pynteracta`) e percorsi locali: nessun dato personale e nessun segreto. Il client
secret, i token e la sessione non sono campi del profilo e non si possono scrivere con `config
set`, perché le chiavi fuori dalla tabella sono rifiutate (RNF-001, RNF-002). Il file resta
finché l'utente non lo toglie; lo strumento non lo cancella mai. Questa spec non scrive log.

Documentazione, test ed esempi usano solo valori finti e riconoscibili (RNF-003).

## Requisiti nuovi

- RF-001a. Profilo risolto in chiaro: un comando mostra il profilo effettivo, campo per campo,
  con la provenienza di ogni valore (predefinito, file, variabile d'ambiente, opzione della CLI).
- RF-023a. Codici di uscita fissati da questa spec: 0 riuscita, 1 errore generico, 2 uso
  sbagliato della CLI, 3 errore di configurazione. I codici successivi di RF-023 non riusano
  questi.

## Fuori ambito

- Login dal browser e senza browser, stato e chiusura della sessione, sessione scaduta, portachiavi
  e controllo dei permessi `0600`/`0700` del file della sessione (RF-002…RF-005): spec
  dell'autenticazione.
- Tetto alle righe e colonne da non mostrare dell'anteprima (RNF-008): spec dell'anteprima
  (RF-011), che aggiungerà i suoi campi al profilo.
- Livello di log e `structlog`: spec che introduce i log.
- Uscita `yaml` a video e `--export` per i comandi `config`: la configurazione non è un dato da
  esportare; `--output` si allargherà con le spec che ne hanno bisogno.
- Verifica che progetto, dataset, client OAuth o cartelle esistano davvero: richiede la rete o il
  login, arriva con le spec che li usano.
- Qualunque chiamata a `pynteracta`: qui si salva solo il nome di un suo profilo, quindi nessuna
  dipendenza nuova e nessuna modifica alla sua interfaccia (RNF-012).
- Migrazione o lettura del file di configurazione di `pynteracta`.

## Decisioni

| Decisione | Alternative scartate | Motivo |
|---|---|---|
| La spec copre solo RF-001; il login è una spec successiva | RF-001…RF-005 insieme | spec più piccola e verificabile; il login poggia su un profilo già stabile |
| File proprio `~/.config/pynteracta-dtm/config.toml`, variabili `PYNTERACTA_DTM_*`, forma come `pynteracta` | una tabella dentro il file di `pynteracta` | RF-001 chiede un file proprio; nessun accoppiamento tra le due configurazioni |
| Entrano da subito tutti i campi di RF-001 | solo i campi di connessione; anche quelli dell'anteprima | il formato del file è stabile dalla prima versione; i campi dell'anteprima appartengono a RF-011 |
| Comandi `set`, `get`, `list`, `add-profile`, `remove-profile`, `use-profile` come `pynteracta`, più `show` | solo i comandi di `pynteracta`; solo `list` e `use-profile` | stesse abitudini dell'altro strumento; `show` rende visibile l'effetto di ambiente e opzioni |
| `config set` convalida chiave e valore prima di scrivere | scrivere tutto come `pynteracta` | un errore di battitura emerge subito, non al primo comando che usa il profilo |
| Campi necessari controllati solo da chi li usa | obbligatori in ogni profilo | i comandi `config` devono funzionare su un file nuovo o incompleto |
| Tetto predefinito 1 GiB | 10 GiB; 100 MiB | prudente per RNF-006 senza bloccare le letture comuni del datamart |
| Errore di configurazione con codice 3 | codice 2 come `pynteracta` | il 2 è già l'uso sbagliato della CLI (01-C03); RF-023 vuole codici distinti |
| Profilo nominato e assente è un errore, `default` vale vuoto | profilo assente = vuoto come `pynteracta` | un nome sbagliato non passa inosservato; sul server e nei test bastano le variabili |
| Opzioni globali per ogni campo, oltre a `--profile`, `--config-file`, `--output` | solo profilo e file, campi dalle opzioni dei singoli comandi | il quarto livello della precedenza di RF-001 esiste da subito nella CLI |
| `--output` solo `table` e `json`, niente `--export` per `config` | anche `yaml`; anche `--export` | RF-013 prevede tabella e JSON a video; esportare la configurazione non serve |
| `session_store` `keychain` o `file`; con `file` serve `session_dir`, senza predefinito; `session_dir` ignorata con `keychain` | cartella predefinita per il file; `session_dir` con `keychain` come errore | la sessione su file resta una scelta sempre esplicita (RNF-002); i campi si impostano in qualunque ordine |
| Convalida di forma senza rete | solo tipi | errori evidenti scoperti subito, senza login né costi |
| File illeggibile o chiave sconosciuta nel file: errore 3, file mai riscritto | avviso e chiave ignorata | un errore di battitura in una chiave non deve cambiare in silenzio il comportamento |
| `remove-profile` sul profilo corrente lo toglie e riporta `current_profile` a `default` | rifiutare la rimozione | scelta del maintainer: meno passi, e `default` assente vale vuoto |
| Pagina "Configuration" e riferimento API della configurazione | solo la pagina "Configuration" | RF-014 rende pubblica l'interfaccia da libreria, che va documentata |

## Verifica manuale

- Il percorso su Windows (cartella di configurazione della piattaforma) non è provato dai test,
  che girano su Linux e macOS: si verifica leggendo il codice che lo calcola e, se disponibile, con
  `pynteracta-dtm config show` su una macchina Windows.

## Domande aperte

Nessuna.
