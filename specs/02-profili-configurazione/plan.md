# Piano 02 – Profili e configurazione

Stato: approvato
Spec: [spec.md](spec.md)

## Panoramica

La configurazione vive in un modulo `pynteracta_dtm.config` che riprende la forma di
`pynteracta.config`. Contiene:

- un modello `Profile` (pydantic v2, chiavi sconosciute vietate), con le regole di forma della
  spec;
- un modello `Config` (`current_profile` e i profili);
- il calcolo del percorso del file (XDG su Linux e macOS, `platformdirs` su Windows);
- il caricamento con `tomllib`;
- la risoluzione a livelli. Ogni livello (predefiniti, file, variabili `PYNTERACTA_DTM_*` lette
  direttamente da `os.environ`, override) è un dizionario di valori grezzi. L'unione registra la
  provenienza di ogni campo, poi il risultato si convalida una sola volta con `Profile`;
- le scritture con `tomlkit`, che conservano commenti e formattazione.

Un errore di convalida si traduce in una `ConfigurationError` che, grazie alla provenienza, nomina
il file, la variabile o l'opzione da cui viene il valore sbagliato. La risoluzione restituisce un
`ResolvedProfile`, con nome, percorso del file, profilo convalidato, provenienze e `require()` per
i campi necessari.

La CLI aggiunge al callback radice le opzioni globali, raccolte in uno stato condiviso
(`ctx.obj`), e un gruppo `config` con sette comandi. Ogni comando trasforma una
`ConfigurationError` nel codice 3 e stampa il dato a video in tabella (Rich) o in JSON. Nessuna
parte apre la rete né usa il portachiavi.

Il sito guadagna la pagina "Configuration" e la pagina di riferimento API del modulo. In chiusura
si aggiornano PRD, `CLAUDE.md`, `README.md` e la home del sito.

## Moduli e file

| File | Nuovo o modificato | Responsabilità |
|---|---|---|
| `pyproject.toml`, `uv.lock` | modificato | dipendenze di esecuzione `pydantic>=2`, `platformdirs`, `tomlkit`, aggiunte con `uv add` (versione minima uguale a quella risolta) |
| `src/pynteracta_dtm/exceptions.py` | nuovo | `DtmError(Exception)`, base delle eccezioni del pacchetto; `ConfigurationError(DtmError)` |
| `src/pynteracta_dtm/config.py` | nuovo | `Profile`, `Config`, `Source`, `ResolvedProfile`, `FIELD_ENV_VARS` e `FIELD_OPTIONS` (nome della variabile e dell'opzione di ogni campo), `config_file_path()`, `load_config()`, `resolve_profile_name()`, `resolve_profile()`. Scritture: `set_profile_value()`, `add_profile()`, `remove_profile()`, `use_profile()`. `__all__` dichiara l'interfaccia pubblica |
| `src/pynteracta_dtm/cli/_common.py` | nuovo | codici di uscita (`EXIT_SUCCESS` 0, `EXIT_GENERIC` 1, `EXIT_USAGE` 2, `EXIT_CONFIG` 3), `CliState`, `OutputFormat`, `config_errors()` (gestore di contesto: `ConfigurationError` → messaggio su stderr e uscita 3), `print_table()` e `print_json()` |
| `src/pynteracta_dtm/cli/__init__.py` | modificato | il callback radice riceve le opzioni globali e mette `CliState` in `ctx.obj`; registra il gruppo `config`. `--version`, `--help` e il comportamento senza argomenti restano come sono |
| `src/pynteracta_dtm/cli/config.py` | nuovo | app Typer `config` (`no_args_is_help=True`) con `set`, `get`, `list`, `show`, `add-profile`, `remove-profile`, `use-profile` |
| `tests/unit/test_config_paths.py` | nuovo | 02-C02 |
| `tests/unit/test_config_resolve.py` | nuovo | risoluzione dalla libreria: 02-C01, 02-C03, 02-C04, 02-C05, 02-C09, 02-C14 |
| `tests/unit/test_config_validation.py` | nuovo | regole del modello `Profile`, a livello di libreria, a supporto di 02-C07 e 02-C09 |
| `tests/unit/test_cli_config.py` | nuovo | comandi `config` e opzioni globali: 02-C01, 02-C03…02-C13 |
| `tests/unit/test_config_isolation.py` | nuovo | 02-C15 |
| `tests/unit/test_docs_site.py` | modificato | 02-C16: pagine "Configuration" e riferimento API; solo valori d'esempio finti |
| `tests/conftest.py` | modificato | fixture autouse `_isolated_config`: toglie dall'ambiente ogni `PYNTERACTA_DTM_*` e punta `XDG_CONFIG_HOME` e `HOME` a una cartella temporanea, così nessun test legge la configurazione vera di chi lo lancia |
| `docs/configuration.md` | nuovo | pagina "Configuration" in inglese: percorso, forma, tabella dei campi, variabili, precedenza, opzioni globali, comandi, forma del JSON, codici di uscita, esempi con valori `example` |
| `docs/api/config.md` | nuovo | riferimento API: `::: pynteracta_dtm.config` e `::: pynteracta_dtm.exceptions` |
| `mkdocs.yml` | modificato | navigazione: Configuration e una sezione "API reference" con la pagina della configurazione |
| `docs/index.md`, `README.md` | modificato | "Project status": oltre a `--version` e `--help` c'è la configurazione dei profili; rimando alla pagina Configuration |
| `specs/prd.md` | modificato | in chiusura: RF-001 e RF-014 confermati; RF-001a e RF-023a aggiunti; riga nella storia del documento |
| `CLAUDE.md` | modificato | in chiusura, sezione Stack: `pydantic`, `platformdirs` e `tomlkit` sono entrati con la spec 02; `pydantic-settings` resta tra quelli che entrano con la spec che li usa |

## Modello dati e migrazioni

Nessun database. Il dato è il file `config.toml`, nuovo: non c'è nulla da migrare.

`Profile` (pydantic, `model_config = ConfigDict(extra="forbid")`):

| Campo | Tipo | Predefinito | Convalida |
|---|---|---|---|
| `project` | `str \| None` | `None` | regex `^[a-z][a-z0-9-]{4,28}[a-z0-9]$` |
| `read_dataset` | `str \| None` | `None` | regex `^[A-Za-z0-9_]{1,1024}$` |
| `custom_dataset` | `str \| None` | `None` | stessa regex |
| `google_client_id` | `str \| None` | `None` | non vuoto |
| `session_store` | `Literal["keychain", "file"]` | `"keychain"` | |
| `session_dir` | `Path \| None` | `None` | `~` espanso |
| `max_bytes_billed` | `int` | `1_073_741_824` | `> 0`, intero vero: un testo numerico (da variabile, opzione o `config set`) si converte, un float o un booleano no (`strict` sul tipo, con conversione esplicita dei testi) |
| `content_dir` | `Path \| None` | `None` | `~` espanso |
| `pynteracta_profile` | `str \| None` | `None` | non vuoto |

Regole tra campi, in un `model_validator(mode="after")`:

- `read_dataset` diverso da `custom_dataset`, quando ci sono tutti e due;
- con `session_store == "file"`, `session_dir` presente.

`Config`: `current_profile: str = "default"`, `profiles: dict[str, Profile] = {}`, chiavi
sconosciute vietate al primo livello.

`Source = Literal["default", "file", "env", "cli"]`.

`ResolvedProfile` (dataclass congelata):

- `name: str`, `config_file: Path`;
- `settings: Profile`;
- `sources: Mapping[str, Source | None]`: `None` per un campo senza valore e senza predefinito;
- `require(field: str) -> object`: restituisce il valore o solleva `ConfigurationError` con
  chiave, variabile e opzione.

## Flussi

Risoluzione (libreria e CLI):

```text
resolve_profile(profile=None, *, config_file=None, overrides=None)
  path   = config_file_path(config_file)        # argomento > PYNTERACTA_DTM_CONFIG_FILE > XDG/platformdirs
  config = load_config(path)                     # assente → Config() vuota
           ├─ tomllib.TOMLDecodeError → ConfigurationError("<path>: invalid TOML at line N …")
           └─ ValidationError (chiave sconosciuta o valore sbagliato nel file)
                                     → ConfigurationError("<path>: profile 'x', key 'k': …")
  name   = resolve_profile_name(profile, config)  # argomento > PYNTERACTA_DTM_PROFILE > current_profile
           └─ name non in config.profiles e name != "default"
                                     → ConfigurationError("profile 'x' not found in <path>")
  layers = [("default", {}),                     # i predefiniti li applica il modello
            ("file",    valori grezzi del profilo nel file, solo chiavi presenti),
            ("env",     {campo: os.environ[VAR] per VAR non vuota}),
            ("cli",     {campo: v per v not None in overrides})]
  merged, sources = unione nell'ordine, sources[campo] = ultimo livello che lo fornisce
                    (i campi mai forniti: "default" se hanno un predefinito, altrimenti None)
  settings = Profile.model_validate(merged)
           └─ ValidationError → per ogni errore: campo da loc, provenienza da sources
              → ConfigurationError("invalid value for 'k' from PYNTERACTA_DTM_K: …")
                 (env → nome della variabile, cli → nome dell'opzione, file → percorso e profilo)
              per le regole tra campi: messaggio che nomina i due campi e la provenienza di ciascuno
  return ResolvedProfile(name, path, settings, sources)
```

Il file si convalida due volte: al caricamento (`Config`), per segnalare l'errore nel file, e
nell'unione, per i valori che arrivano da ambiente e opzioni. Il primo controllo garantisce che un
errore nel file sia attribuito al file anche quando un livello più alto lo coprirebbe.

`config set <chiave> <valore>`:

```text
path = config_file_path(...)
config = load_config(path)                       # file illeggibile → errore 3, nessuna scrittura
chiave non in Profile.model_fields → ConfigurationError (errore 3)
name = profilo scelto (--profile > PYNTERACTA_DTM_PROFILE > current_profile); se manca, si crea
candidato = valori del profilo nel file + {chiave: valore}
Profile.model_validate(candidato)                # errore → 3, file intatto
valore_da_scrivere = valore convalidato per gli interi (int), testo dato dall'utente per i percorsi
                     (si conserva "~"), testo per gli altri
doc = tomlkit.parse(testo del file) oppure documento nuovo
doc["profiles"][name][chiave] = valore_da_scrivere
scrittura atomica: file temporaneo nella stessa cartella, poi os.replace
```

Le altre scritture (`add-profile`, `remove-profile`, `use-profile`) seguono lo stesso schema:
caricamento e convalida di tutto il file, controllo della condizione (profilo presente o assente),
modifica con `tomlkit`, scrittura atomica. `remove-profile` sul profilo corrente imposta
`current_profile = "default"` nello stesso documento.

Comandi che leggono (`get`, `list`, `show`):

```text
get   → load_config; il profilo deve esistere (salvo default vuoto) → valore nel file o uscita 1
list  → load_config → current_profile e profili con le chiavi scritte nel file
show  → resolve_profile(state.profile, config_file=state.config_file, overrides=state.overrides())
```

Gestione degli errori nella CLI: ogni comando gira dentro `config_errors()`, che cattura
`ConfigurationError`, scrive `Error: <messaggio>` su stderr ed esce con 3. Le eccezioni non
previste non si catturano: Typer le mostra, uscita 1.

## Interfaccia

Opzioni globali, sul callback radice, in inglese:

| Opzione | Tipo in Typer | Nota |
|---|---|---|
| `--profile` | `str` | |
| `--config-file` | `Path` | |
| `--output` | `OutputFormat` (enum `table`, `json`), predefinito `table` | un valore diverso è un errore d'uso di Typer, codice 2 (02-C13) |
| `--project`, `--read-dataset`, `--custom-dataset`, `--google-client-id`, `--session-store`, `--session-dir`, `--max-bytes-billed`, `--content-dir`, `--pynteracta-profile` | `str` | tutte testo: la convalida la fa `Profile`, così un valore sbagliato dà il codice 3 e un messaggio che nomina l'opzione (02-C09), non il codice 2 di Typer |

Comandi, con aiuto in inglese:

| Comando | Uscita a video |
|---|---|
| `config set KEY VALUE` | `Set KEY in profile 'NAME' (PATH).` |
| `config get KEY` | table: il valore su una riga; json: `{"profile": …, "key": …, "value": …}` |
| `config list` | table: colonne Profile (con `*` sul corrente), Key, Value; json: `{"current_profile": …, "profiles": {nome: {chiave: valore}}}` |
| `config show` | table: colonne Key, Value, Source, con titolo `Profile 'NAME' (PATH)`; json: `{"profile": …, "config_file": …, "fields": {chiave: {"value": …, "source": …}}}`, con `null` per i campi vuoti e i percorsi espansi |
| `config add-profile NAME` | `Profile 'NAME' added.` |
| `config remove-profile NAME` | `Profile 'NAME' removed.`, più `Current profile reset to 'default'.` quando serve |
| `config use-profile NAME` | `Current profile set to 'NAME'.` |

In JSON l'uscita va sullo standard output con `json.dumps(..., indent=2)` e `typer.echo`, senza
Rich, così nessun a capo né colore la altera. Le tabelle usano `rich.table.Table` su una
`Console` che rispetta `NO_COLOR`. I messaggi d'errore usano `typer.echo(..., err=True)`.

Interfaccia pubblica della libreria, in `pynteracta_dtm.config.__all__`: `Profile`, `Config`,
`Source`, `ResolvedProfile`, `config_file_path`, `load_config`, `resolve_profile_name`,
`resolve_profile`, `set_profile_value`, `add_profile`, `remove_profile`, `use_profile`. In
`pynteracta_dtm.exceptions`: `DtmError`, `ConfigurationError`. I docstring, in italiano come
vuole il `CLAUDE.md`, alimentano la pagina di riferimento API.

## Configurazione

Variabili d'ambiente nuove, lette dalla libreria e quindi anche dalla CLI:

| Variabile | Uso | Predefinito |
|---|---|---|
| `PYNTERACTA_DTM_CONFIG_FILE` | percorso del file | `$XDG_CONFIG_HOME/pynteracta-dtm/config.toml`, o `~/.config/pynteracta-dtm/config.toml`; su Windows `platformdirs.user_config_dir("pynteracta-dtm", appauthor=False)/config.toml` |
| `PYNTERACTA_DTM_PROFILE` | profilo da usare | `current_profile` del file, poi `default` |
| `PYNTERACTA_DTM_PROJECT`, `…_READ_DATASET`, `…_CUSTOM_DATASET`, `…_GOOGLE_CLIENT_ID`, `…_SESSION_STORE`, `…_SESSION_DIR`, `…_MAX_BYTES_BILLED`, `…_CONTENT_DIR`, `…_PYNTERACTA_PROFILE` | override dei campi | quelli della tabella del modello |

Il progetto non ha un file di esempio dell'ambiente: le variabili sono documentate nella pagina
"Configuration".

## Sicurezza e dati personali

- RNF-001 e RNF-002: nessun campo per segreti. `extra="forbid"` rifiuta ogni chiave fuori dalla
  tabella, nel file e in `config set`, quindi non si può salvare per sbaglio un client secret o
  un token. Il modulo non importa `keyring` né `pynteracta`.
- RNF-003: test, docstring e documentazione usano solo valori `example…`; il test del sito
  (02-C16) lo controlla sulla pagina "Configuration".
- RNF-007: la spec non scrive log; i messaggi d'errore contengono nomi di chiavi, percorsi e
  valori di configurazione, che non sono dati personali.
- RNF-009: la guardia di rete del `conftest.py` copre tutti i nuovi test. La nuova fixture
  `_isolated_config` impedisce che i test leggano o scrivano la configurazione vera dell'utente.
- Scritture atomiche: un errore a metà scrittura non lascia un `config.toml` troncato.

## Test di caratterizzazione

| Codice esistente | Comportamento da fissare | Test previsto |
|---|---|---|
| `cli/__init__.py`, callback radice | `--version`, `--help`, aiuto senza argomenti con uscita 0, errori d'uso con 2 | nessuno nuovo: `tests/unit/test_cli.py` (01-C01…01-C03) li fissa già e deve restare verde dopo l'aggiunta delle opzioni globali |
| `tests/unit/test_docs_site.py` | home e installazione presenti, nessun id interno nelle pagine | già esistenti; restano verdi con le pagine nuove |

## Strategia di test

Tutti i test della CLI usano `typer.testing.CliRunner` con `--config-file` o
`PYNTERACTA_DTM_CONFIG_FILE` che puntano a `tmp_path`. I confronti byte per byte usano
`Path.read_bytes()` prima e dopo.

| Criterio | Test previsto | Tipo |
|---|---|---|
| 02-C01 | `config show --output json` senza file né variabili: `session_store` = `keychain` e `max_bytes_billed` = 1073741824 con `source` = `default`, gli altri campi `null`, uscita 0; stessa cosa con `resolve_profile()` | unitario |
| 02-C02 | `config_file_path()` con `HOME` temporanea e senza `XDG_CONFIG_HOME` → `~/.config/pynteracta-dtm/config.toml`; con `XDG_CONFIG_HOME` → sotto quella cartella; con `PYNTERACTA_DTM_CONFIG_FILE` → quel percorso; con argomento e variabile → l'argomento. Dalla CLI: `--config-file` vince sulla variabile (`config show --output json`, campo `config_file`) | unitario |
| 02-C03 | campo `project` impostato in file, variabile e `--project`: tre invocazioni di `config show --output json` tolgono un livello alla volta e controllano valore e `source` (`cli`, `env`, `file`); una variabile vuota lascia `file` | unitario |
| 02-C04 | file con profili `a`, `b`, `c` e `current_profile = "c"`: `--profile a` → `a`; `PYNTERACTA_DTM_PROFILE=b` → `b`; nessuno dei due → `c`; senza `current_profile` → `default` | unitario |
| 02-C05 | `--profile missing`, `PYNTERACTA_DTM_PROFILE=missing` e `current_profile = "missing"`: `config show` esce con 3 e lo stderr contiene `missing`; con `default` assente dal file `config show` esce con 0 | unitario |
| 02-C06 | `config set project example-project-123` su file assente in una cartella che non esiste → file e cartella creati; su un file con commenti e un altro profilo → commenti e altro profilo invariati (confronto del testo fuori dalla riga nuova); `config set max_bytes_billed 2048` → in TOML è un intero (`tomllib` restituisce `int`); con `--profile nuovo` il profilo viene creato | unitario |
| 02-C07 | parametrizzato su chiave sconosciuta, `project` di forma sbagliata, `read_dataset` con un trattino, dataset uguali, `max_bytes_billed` = `abc`, `0`, `-1`, `session_store` = `vault`, `session_store` = `file` senza `session_dir`: uscita 3, stderr con la chiave, file identico byte per byte; con file assente, il file resta assente | unitario |
| 02-C08 | `config set session_dir ~/example-sessions` con `keychain` → 0; poi `config set session_store file` → 0; `config show --output json` riporta `session_dir` e `content_dir` espansi sotto la `HOME` temporanea | unitario |
| 02-C09 | parametrizzato: `PYNTERACTA_DTM_MAX_BYTES_BILLED=abc`, `--max-bytes-billed 0`, `--session-store vault`, `PYNTERACTA_DTM_READ_DATASET` uguale al dataset personalizzato del file: `config show` esce con 3, lo stderr nomina la variabile o l'opzione. Dalla libreria: `resolve_profile(overrides=…)` solleva `ConfigurationError` con lo stesso nome | unitario |
| 02-C10 | file con TOML rotto e file con una chiave sconosciuta: `config show`, `list`, `get`, `set`, `add-profile`, `remove-profile` e `use-profile` escono con 3, lo stderr nomina il file (e la chiave), il file è identico byte per byte | unitario |
| 02-C11 | `config get project` con valore nel file → stampa il valore, 0; `config get content_dir` non impostata → 1 e messaggio su stderr; `config get bogus` → 3 | unitario |
| 02-C12 | `add-profile` nuovo → profilo vuoto nel file; ripetuto → 3; `use-profile` esistente → `current_profile` aggiornato; assente → 3; `remove-profile` di un profilo non corrente → tolto e `current_profile` invariato; del corrente → tolto e `current_profile = "default"`; assente → 3 | unitario |
| 02-C13 | `list`, `get` e `show` con `--output json` → `json.loads(stdout)` riesce e ha le chiavi documentate; con `--output table` e senza opzione → lo stdout non è JSON e contiene le intestazioni della tabella; `--output yaml` → 2 | unitario |
| 02-C14 | `resolve_profile(config_file=…, overrides={"project": …})` → `ResolvedProfile` con `settings` di tipo `Profile`, `sources["project"] == "cli"`, stessa precedenza di 02-C03; `require("project")` restituisce il valore; `require("read_dataset")` su un campo mancante solleva `ConfigurationError` (sottoclasse di `DtmError`) con `read_dataset`, `PYNTERACTA_DTM_READ_DATASET` e `--read-dataset` nel messaggio | unitario |
| 02-C15 | un test esegue in fila tutti i comandi `config` e `resolve_profile()` sotto la guardia di rete del `conftest.py` (un tentativo di rete fa fallire il test) e controlla che dopo l'esecuzione `keyring` e `pynteracta` non siano in `sys.modules`; un test statico controlla che nessun file di `src/` importi `keyring` o `pynteracta` | unitario |
| 02-C16 | la build rigorosa del sito (fixture `site` esistente) produce `configuration/index.html` e `api/config/index.html`; i blocchi di codice di `docs/configuration.md` contengono valori di `project` e dei dataset che iniziano con `example`; il test esistente sugli id interni resta verde | unitario |

## Scelte tecniche

| Scelta | Alternative scartate | Motivo |
|---|---|---|
| Variabili lette direttamente da `os.environ`, una per campo | `pydantic-settings` come `pynteracta` | servono la provenienza di ogni valore e il nome della variabile negli errori (02-C03, 02-C09); `pydantic-settings` non li dà e resta tra le dipendenze che entrano con la spec che le usa |
| `config.py`, `exceptions.py`, `cli/_common.py` e `cli/config.py` | pacchetto `config/` con più moduli | stessa divisione di `pynteracta`; la superficie è ancora piccola |
| `ResolvedProfile` separato da `Profile` | provenienza e `require()` dentro `Profile` | `Profile` resta il modello di ciò che sta nel file; il risultato della risoluzione ha dati che il file non ha |
| Unione di dizionari grezzi e una sola convalida finale | convalidare ogni livello con il modello | le regole tra campi (dataset uguali, `session_store` e `session_dir`) valgono sul profilo intero, i cui valori possono venire da livelli diversi |
| Convalida preventiva del file al caricamento | solo convalida del profilo risolto | un errore nel file va segnalato anche se un livello più alto lo coprirebbe (02-C10) |
| Opzioni globali dei campi come testo in Typer | tipi nativi di Typer (`int`, enum) | con i tipi nativi un valore sbagliato darebbe il codice 2 di Typer; la spec chiede il codice 3 e il nome dell'opzione (02-C09) |
| `--output` come enum di Typer | testo convalidato a mano | 02-C13 chiede il codice 2 per un valore non previsto, che Typer dà da sé |
| Scrittura atomica (file temporaneo + `os.replace`) | `write_text` diretto come `pynteracta` | un errore a metà non tronca il file; rafforza "file intatto" |
| Percorsi scritti come li dà l'utente (con `~`), espansi solo nel modello | scrivere il percorso espanso | il file resta portabile tra utenti e macchine |
| `platformdirs.user_config_dir("pynteracta-dtm", appauthor=False)` su Windows | cartella fissa | stessa scelta di `pynteracta`, senza la doppia cartella dell'autore |
| Fixture autouse che isola configurazione e `HOME` | isolamento caso per caso | nessun test può leggere o scrivere il `config.toml` vero di chi lo lancia |

## Rischi

- **La regola di forma dell'id del progetto è troppo stretta**: alcuni progetti più vecchi hanno un
  prefisso di dominio (`example.com:example-project`). Le regole della spec li rifiutano. Se il
  datamart di un ente usa una forma così, serve una modifica della spec. Per ora la regola segue
  la spec, e la pagina "Configuration" la dice esplicitamente.
- **Typer non ammette opzioni globali dopo il sottocomando**: `pynteracta-dtm config show
  --profile x` darebbe un errore d'uso. Mitigazione: la pagina "Configuration" e gli esempi
  mettono le opzioni globali prima del sottocomando, come dice la spec.
- **`tomlkit` cambia la formattazione** di parti del file che non tocca. Mitigazione: 02-C06
  confronta il resto del file prima e dopo.
- **I messaggi di `pydantic` cambiano con le versioni**. Mitigazione: i test controllano solo i
  nomi di chiavi, variabili, opzioni e percorsi nel messaggio, non il testo di `pydantic`.
- **Il percorso su Windows non è provato in CI** (solo Ubuntu). Mitigazione: la verifica manuale
  prevista dalla spec.
