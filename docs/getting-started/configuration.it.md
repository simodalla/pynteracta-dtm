# Configurazione { #configuration }

`pynteracta-dtm` legge le impostazioni dai **profili**. Un profilo dice quali progetto e dataset
BigQuery usare, con quale OAuth client del proprio ente accedere, dove tenere la sessione Google,
quanti byte può fatturare una query e dove si trova il repository dei contenuti. Si possono tenere
più profili e passare dall'uno all'altro.

Niente di quanto descritto qui richiede una connessione di rete o un accesso: la configurazione è
locale.

## Il file di configurazione { #the-config-file }

Lo strumento ha un proprio file, distinto da quello di `pynteracta`, chiamato `config.toml`:

- Linux e macOS: `$XDG_CONFIG_HOME/pynteracta-dtm/config.toml`, cioè
  `~/.config/pynteracta-dtm/config.toml` quando `XDG_CONFIG_HOME` non è impostata (la convenzione
  XDG si usa anche su macOS);
- Windows: la cartella di configurazione utente della piattaforma, per esempio
  `%LOCALAPPDATA%\pynteracta-dtm\config.toml`;
- la variabile d'ambiente `PYNTERACTA_DTM_CONFIG_FILE` o l'opzione `--config-file` indicano un
  altro file; l'opzione prevale sulla variabile.

Il file contiene una chiave `current_profile` e una tabella `[profiles.<name>]` per ogni profilo.
Tutti i valori qui sotto sono finti:

```toml
current_profile = "example"

[profiles.example]
project = "example-project-123"
read_dataset = "example_read"
custom_dataset = "example_custom"
google_client_id = "000000000000-example.apps.googleusercontent.com"
max_bytes_billed = 1073741824
max_rows = 100
hidden_columns = ["example_email"]
content_dir = "~/example-content"
export_dir = "~/example-exports"
pynteracta_profile = "example"
```

Se il file non esiste, la configurazione è vuota e il profilo corrente è `default`.

## Chiavi del profilo { #profile-keys }

| Chiave | Significato | Predefinito | Regole |
|---|---|---|---|
| `project` | id del progetto BigQuery del datamart | nessuno | da 6 a 30 caratteri: lettere minuscole, cifre e trattini; inizia con una lettera e non finisce con un trattino. Gli id con un prefisso di dominio (`example.com:example-project`) non sono accettati |
| `read_dataset` | dataset di sola lettura, con le viste fornite da Interacta | nessuno | lettere, cifre e trattini bassi, al massimo 1024 caratteri |
| `custom_dataset` | il dataset personalizzato del proprio ente | nessuno | come `read_dataset`, e diverso da questo |
| `google_client_id` | id dell'OAuth client di tipo "Desktop" del proprio ente | nessuno | non vuoto. Non è un segreto; il client secret non viene mai salvato in questo file |
| `session_store` | dove si tiene la sessione Google | `keychain` | `keychain` o `file` |
| `session_dir` | cartella della sessione quando `session_store = "file"` | nessuno | percorso; obbligatorio con `file`, ignorato con `keychain` |
| `max_bytes_billed` | tetto ai byte fatturati da ogni query | `1073741824` (1 GiB) | intero maggiore di zero |
| `max_rows` | numero massimo di righe che una query o un'anteprima mostra a schermo | `100` | intero maggiore di zero |
| `hidden_columns` | colonne che `preview` non mostra né esporta mai | nessuno | elenco di nomi di colonna; in `config set`, nelle variabili d'ambiente e nelle opzioni, nomi separati da virgole |
| `content_dir` | cartella del repository dei contenuti, usata dai comandi `content`, [`views`](../usage/views.md), [`tables`](../usage/tables.md) ed [`export`](../usage/exports.md) | nessuno | percorso |
| `export_dir` | cartella in cui `export run` scrive i [file esportati](../usage/exports.md); viene creata se manca | nessuno | percorso |
| `pynteracta_profile` | profilo di `pynteracta` usato per le etichette dei campi | nessuno | non vuoto |

Nei percorsi, `~` indica la propria cartella home. Si controlla solo la forma dei valori: lo
strumento non verifica che il progetto, i dataset, il client o le cartelle esistano.

Qualunque altra chiave, nel file o in `config set`, è un errore: segreti e token non possono finire
nel file per sbaglio.

Progetto, dataset e le altre chiavi senza valore predefinito sono facoltativi nel file, così che i
comandi `config` funzionino su un profilo nuovo o incompleto. Un comando che ne richiede una fallisce
con un errore di configurazione che spiega come impostarla.

## Precedenza { #precedence }

Ogni chiave si risolve dalla fonte più debole alla più forte:

1. il valore predefinito della tabella sopra;
2. il valore nel profilo del file di configurazione;
3. la variabile d'ambiente `PYNTERACTA_DTM_<CHIAVE IN MAIUSCOLO>`, per esempio
   `PYNTERACTA_DTM_MAX_BYTES_BILLED`; una variabile vuota vale come non impostata;
4. l'opzione globale della riga di comando, per esempio `--max-bytes-billed`, o il valore passato
   da Python.

Fanno eccezione due chiavi: `max_rows` e `hidden_columns`, i limiti dei comandi di
[lettura](../usage/reading.md). La variabile d'ambiente e l'opzione possono solo renderli più
stretti, mai più larghi; solo il file di configurazione li allenta:

- `max_rows` è il minimo tra il valore del file (o quello predefinito, 100) e quelli della
  variabile e dell'opzione. Portarlo oltre 100 richiede `config set max_rows`.
- `hidden_columns` è l'unione degli elenchi del file, della variabile e dell'opzione: aggiungono
  colonne, e un valore vuoto non ne toglie nessuna.

`config show` riporta come fonte quella che decide il valore: per `max_rows` la fonte del valore
più basso, per `hidden_columns` la fonte più forte che ha aggiunto una colonna.

```bash
pynteracta-dtm config set max_rows 50
pynteracta-dtm --max-rows 500 config show        # max_rows resta 50, fonte file
pynteracta-dtm --max-rows 20 config show         # max_rows è 20, fonte cli
pynteracta-dtm --hidden-columns "" config show   # le colonne nascoste del file restano
```

Il profilo da usare è quello dato con `--profile`, altrimenti `PYNTERACTA_DTM_PROFILE`, altrimenti
`current_profile` nel file, altrimenti `default`. Un profilo indicato in uno di questi modi che non
esiste nel file è un errore, tranne `default`, che in quel caso vale come profilo vuoto: su un
server bastano le sole variabili d'ambiente.

```bash
export PYNTERACTA_DTM_PROJECT=example-project-123
export PYNTERACTA_DTM_READ_DATASET=example_read
export PYNTERACTA_DTM_CUSTOM_DATASET=example_custom
pynteracta-dtm config show
```

I valori di qualunque fonte seguono le stesse regole: una variabile d'ambiente o un'opzione non
valida è un errore di configurazione che nomina la variabile o l'opzione.

| Variabile d'ambiente | Scopo |
|---|---|
| `PYNTERACTA_DTM_CONFIG_FILE` | percorso del file di configurazione |
| `PYNTERACTA_DTM_PROFILE` | profilo da usare |
| `PYNTERACTA_DTM_OUTPUT` | [formato di uscita](#output-format) quando nessuna opzione lo indica: `table` o `json` |
| `PYNTERACTA_DTM_LOG_LEVEL` | livello dei log, quando manca `--log-level` |
| `PYNTERACTA_DTM_PROJECT`, `PYNTERACTA_DTM_READ_DATASET`, `PYNTERACTA_DTM_CUSTOM_DATASET`, `PYNTERACTA_DTM_GOOGLE_CLIENT_ID`, `PYNTERACTA_DTM_SESSION_STORE`, `PYNTERACTA_DTM_SESSION_DIR`, `PYNTERACTA_DTM_MAX_BYTES_BILLED`, `PYNTERACTA_DTM_MAX_ROWS`, `PYNTERACTA_DTM_HIDDEN_COLUMNS`, `PYNTERACTA_DTM_CONTENT_DIR`, `PYNTERACTA_DTM_EXPORT_DIR`, `PYNTERACTA_DTM_PYNTERACTA_PROFILE` | una per ogni chiave del profilo |

## Opzioni globali { #global-options }

Le opzioni globali valgono per ogni comando e vanno **prima** del nome del comando:

```bash
pynteracta-dtm --profile example --output json config show
```

- `--profile NAME` e `--config-file PATH`;
- `--output table|json`, o `-o`: formato dei comandi che stampano dati (predefinito `table`); si
  accetta anche [dopo il comando](#output-format);
- `--log-level LEVEL`: livello dei log sullo standard error, uno tra `debug`, `info`, `warning`
  (predefinito), `error`, `critical`; senza l'opzione lo imposta la variabile d'ambiente
  `PYNTERACTA_DTM_LOG_LEVEL`, e un valore non valido lì è un errore di configurazione (tranne con
  `--help`, che funziona comunque);
- `--version`, o `-V`: stampa la versione ed esce;
- un'opzione per ogni chiave del profilo: `--project`, `--read-dataset`, `--custom-dataset`,
  `--google-client-id`, `--session-store`, `--session-dir`, `--max-bytes-billed`,
  `--max-rows`, `--hidden-columns`, `--content-dir`, `--export-dir`, `--pynteracta-profile`.

`max_rows` e `hidden_columns` sono usati dai comandi di [lettura](../usage/reading.md). Le loro
opzioni globali possono solo renderli più stretti, come spiegato in
[precedenza](#precedence); anche l'opzione `--max-rows` di `query` e `preview`, dopo il nome del
comando, può solo ridurre le righe mostrate.

`--help`, o `-h`, funziona su `pynteracta-dtm`, su ogni gruppo e su ogni comando. `-y` è la forma
breve di `--yes` in `views deploy` e `tables materialize`.

## Formato di uscita { #output-format }

I comandi che stampano dati scrivono una tabella o, con `--output json`, un documento JSON.
L'opzione, o la sua forma breve `-o`, si scrive prima o dopo il comando: queste righe fanno la stessa
cosa.

```bash
pynteracta-dtm --output json config show
pynteracta-dtm config show --output json
pynteracta-dtm config show -o json
```

Per scegliere il formato una volta sola, per esempio per uno script o un coding agent, si imposta la
variabile d'ambiente:

```bash
export PYNTERACTA_DTM_OUTPUT=json
pynteracta-dtm config show
```

Il formato viene dal primo di questi che è indicato: l'opzione dopo il comando, l'opzione prima del
comando, la variabile, `table`. Una variabile vuota vale come non impostata, e maiuscole e minuscole
non contano. Il formato non cambia mai da solo: senza opzione né variabile è una tabella, anche quando
l'uscita va in un file o a un altro programma.

Un valore non valido della variabile è un errore di configurazione (3) per i comandi che lo userebbero;
`--help`, `--version`, un'opzione esplicita e i comandi che non stampano dati funzionano comunque.

Dopo il comando, `--output` si accetta solo dove ha effetto: non in `config set`,
`config add-profile`, `config remove-profile`, `config use-profile`, `auth login` e `auth logout`, che
stampano solo una conferma. Errori, avvisi e log sono sempre testo, sullo standard error.

### Tabelle e JSON { #tables-and-json }

L'aspetto di una tabella e di un documento JSON dipende da dove va lo standard output; i dati sono gli
stessi.

| | A terminale | In un file o a un altro programma |
|---|---|---|
| Tabella | si adatta alla larghezza del terminale, i valori lunghi vanno a capo | larga quanto serve: una linea di testo per riga, valori interi, ritorni a capo scritti `\n` |
| JSON | indentato | su una sola linea |

Nelle tabelle stime, tetti e byte fatturati hanno un'unità: `512 B`, `1.0 GiB`. In JSON sono numeri
interi di byte, e i comandi `config` mostrano sempre `max_bytes_billed` come il numero da scrivere nel
profilo.

## Avanzamento { #progress }

Quando lo standard error è un terminale, i comandi che attendono BigQuery (`auth status --check` e i
comandi `catalog`, `query`, `preview`, `tasks`, `views`, `tables` ed `export`) mostrano lì una riga con
ciò che stanno facendo e il tempo trascorso; quando lavorano su più oggetti, anche quale e quanti sono
in tutto:

```text
Copying example_table (2 of 5) 1m12s
```

La riga sparisce alla fine, prima di una domanda, e dopo un errore o un'interruzione. Non mostra mai
righe di dati, testo SQL o valori dei filtri. Quando lo standard error non è un terminale, come in un
timer o sotto un coding agent, non si scrive nulla. Lo standard output non cambia mai, e le funzioni
Python non scrivono mai l'avanzamento.

## Che cosa è cambiato { #what-changed }

Le versioni precedenti non avevano nulla di quanto descritto sopra, tranne `--output` prima del
comando. Comandi, opzioni e codici di uscita di prima restano validi. Cambia aspetto solo questo:

1. fuori da un terminale le tabelle sono larghe quanto serve, invece di avere una larghezza fissa;
2. nelle tabelle i byte hanno un'unità;
3. la tabella di `tasks list` mostra [meno campi](../usage/tasks.md#choose-the-fields); JSON e file
   esportati li hanno ancora tutti;
4. fuori da un terminale il JSON sta su una sola linea; il contenuto è lo stesso.

Uno script che legge le tabelle dovrebbe leggere il JSON.

## I comandi `config` { #the-config-commands }

Leggono e scrivono il file scelto come sopra e lavorano sul profilo scelto.

| Comando | Cosa fa |
|---|---|
| `config set KEY VALUE` | scrive la chiave nel profilo, creando se serve il file, la sua cartella e il profilo. La chiave e il profilo risultante si controllano prima; se non sono validi non si scrive nulla. Commenti, altri profili e formattazione restano com'erano |
| `config get KEY` | stampa il valore della chiave come è scritto nel file |
| `config list` | elenca i profili del file e le loro chiavi; `*` indica il profilo corrente |
| `config show` | mostra il profilo risolto: ogni chiave, il suo valore effettivo e la sua fonte (`default`, `file`, `env`, `cli`) |
| `config add-profile NAME` | aggiunge un profilo vuoto |
| `config remove-profile NAME` | rimuove un profilo; rimuovere quello corrente riporta il profilo corrente a `default` |
| `config use-profile NAME` | rende corrente un profilo esistente |

```bash
pynteracta-dtm config add-profile example
pynteracta-dtm config use-profile example
pynteracta-dtm config set project example-project-123
pynteracta-dtm config set read_dataset example_read
pynteracta-dtm config set custom_dataset example_custom
pynteracta-dtm config set max_bytes_billed 2147483648
pynteracta-dtm config set hidden_columns "example_email,example_phone"
pynteracta-dtm config show
```

Un valore che inizia con `-` va dopo `--`: `pynteracta-dtm config set -- KEY -VALUE`.

Per tenere la sessione in un file, come su un server, si imposta prima la cartella:

```bash
pynteracta-dtm config set session_dir /srv/example/session
pynteracta-dtm config set session_store file
```

Nessun comando riscrive mai un file che non riesce a leggere: prima va corretto a mano.

### Uscita JSON { #json-output }

Con `--output json`, `list`, `get` e `show` stampano un solo documento JSON sullo standard output e
nient'altro. Gli esempi di questa documentazione sono indentati come a terminale.

`config list`:

```json
{
  "current_profile": "example",
  "profiles": {
    "example": {"project": "example-project-123", "max_bytes_billed": 2048}
  }
}
```

`config get project`:

```json
{"profile": "example", "key": "project", "value": "example-project-123"}
```

`config show` (percorsi espansi, `null` per le chiavi senza valore):

```json
{
  "profile": "example",
  "config_file": "/home/example/.config/pynteracta-dtm/config.toml",
  "fields": {
    "project": {"value": "example-project-123", "source": "file"},
    "max_bytes_billed": {"value": 1073741824, "source": "default"},
    "content_dir": {"value": null, "source": null}
  }
}
```

L'uscita reale di `show` elenca tutte le chiavi.

## Codici di uscita { #exit-codes }

| Codice | Significato |
|---|---|
| 0 | successo |
| 1 | `config get` di una chiave non impostata nel file |
| 2 | errore d'uso: comando o opzione sconosciuti, un valore di `--output` diverso da `table` e `json`, o `--output` dopo un comando che non lo accetta |
| 3 | errore di configurazione: TOML illeggibile, chiave sconosciuta, valore non valido da qualunque fonte, compresa `PYNTERACTA_DTM_OUTPUT`, profilo non trovato, profilo già esistente in `add-profile`; portachiavi inutilizzabile o permessi sbagliati del file di sessione |
| 4 | sessione Google mancante, scaduta o revocata, oppure accesso non riuscito; si veda [autenticazione](authentication.md#exit-codes) |
| 5 | errore di BigQuery o errore di rete verso Google o BigQuery |
| 6 | query rifiutata perché fatturerebbe più byte di `max_bytes_billed`; si veda [lettura](../usage/reading.md#exit-codes) |
| 7 | `views check` ha trovato almeno una vista non valida; si veda [viste](../usage/views.md#exit-codes) |
| 8 | `views diff --exit-code` ha trovato almeno una vista non uguale; si veda [viste](../usage/views.md#exit-codes) |

I messaggi di errore vanno sullo standard error e dicono cosa correggere: il file e, quando sono
noti, il profilo, la chiave, la variabile d'ambiente o l'opzione da cui viene il valore sbagliato.

## Da Python { #from-python }

La stessa risoluzione è disponibile dalla libreria; si veda il
[riferimento dell'API di configurazione](../api/config.md).

```python
from pynteracta_dtm.config import resolve_profile

resolved = resolve_profile("example", overrides={"max_bytes_billed": 2_147_483_648})
project = resolved.require("project")  # solleva ConfigurationError se manca
print(resolved.sources["max_bytes_billed"])  # "cli"
```
