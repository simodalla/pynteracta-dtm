# Task 02 – Profili e configurazione

Stato: approvati
Spec: [spec.md](spec.md) · Piano: [plan.md](plan.md)

Nota sui controlli: alla fine di ogni task i controlli bloccanti della Configurazione SDD sono
verdi, compresa la soglia di copertura (85 %). I test si scrivono prima del codice e si vedono
fallire.

## Elenco

### [x] T01 – Dipendenze, eccezioni e isolamento dei test

- Criteri: 02-C14 (famiglia degli errori di configurazione)
- Dipende da: nessuno
- Test: `tests/unit/test_config_validation.py`: `ConfigurationError` è sottoclasse di `DtmError`,
  che è sottoclasse di `Exception`. In `tests/unit/test_config_paths.py`, un test controlla che la
  fixture `_isolated_config` tolga le variabili `PYNTERACTA_DTM_*` e punti `HOME` e
  `XDG_CONFIG_HOME` a cartelle temporanee.
- Passi:
  1. `uv add 'pydantic>=2' platformdirs tomlkit`, con la versione minima uguale a quella risolta;
     `uv.lock` aggiornato.
  2. Scrivere i test e vederli fallire.
  3. Creare `src/pynteracta_dtm/exceptions.py` con `DtmError` e `ConfigurationError`, con
     docstring e `__all__`.
  4. Aggiungere a `tests/conftest.py` la fixture autouse `_isolated_config`.

### [x] T02 – Modelli `Profile` e `Config` con le regole

- Criteri: 02-C07, 02-C09 (regole di forma e tra campi, a livello di modello), 02-C08 (espansione
  di `~`)
- Dipende da: T01
- Test: `tests/unit/test_config_validation.py`, parametrizzato:
  - forme valide e non valide di `project`, `read_dataset` e `custom_dataset`;
  - `max_bytes_billed`: testo numerico convertito in intero; `0`, `-1`, `abc`, float e booleano
    rifiutati;
  - `session_store` fuori da `keychain` e `file`;
  - dataset uguali;
  - `file` senza `session_dir`, e `session_dir` ammessa con `keychain`;
  - `~` espanso in `session_dir` e `content_dir`;
  - chiave sconosciuta rifiutata in `Profile` e al primo livello di `Config`;
  - predefiniti (`keychain`, 1073741824).
- Passi:
  1. Scrivere i test e vederli fallire.
  2. In `src/pynteracta_dtm/config.py`: `Profile` con `extra="forbid"`, campi, regex, conversione
     di `max_bytes_billed`, espansione dei percorsi, `model_validator` per le regole tra campi;
     `Config`; `Source`; `FIELD_ENV_VARS` e `FIELD_OPTIONS`.
  3. Controlli bloccanti verdi.

### [x] T03 – Percorso e caricamento del file

- Criteri: 02-C02, 02-C10 (lettura)
- Dipende da: T02
- Test: `tests/unit/test_config_paths.py`:
  - `config_file_path()` senza `XDG_CONFIG_HOME` → `~/.config/pynteracta-dtm/config.toml`;
  - con `XDG_CONFIG_HOME` → sotto quella cartella;
  - con `PYNTERACTA_DTM_CONFIG_FILE` → quel percorso;
  - con argomento e variabile → l'argomento.

  `tests/unit/test_config_resolve.py`:
  - `load_config()` su file assente → `Config()` vuota;
  - su TOML rotto → `ConfigurationError` con percorso e riga;
  - su chiave sconosciuta in un profilo → `ConfigurationError` con percorso, profilo e chiave.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. `config_file_path()` (XDG, `platformdirs.user_config_dir("pynteracta-dtm", appauthor=False)`
     su Windows) e `load_config()` con `tomllib`, che traduce gli errori in `ConfigurationError`.
  3. Controlli bloccanti verdi.

### [x] T04 – Risoluzione del profilo con provenienza

- Criteri: 02-C01, 02-C03, 02-C04, 02-C05, 02-C09, 02-C14 (dalla libreria)
- Dipende da: T03
- Test: `tests/unit/test_config_resolve.py`:
  - **02-C01**: profilo `default` senza file, con i predefiniti marcati `default`;
  - **02-C03**: precedenza file < variabile < override, con la provenienza di ciascuno; la
    variabile vuota conta come assente;
  - **02-C04**: scelta del profilo tra argomento, `PYNTERACTA_DTM_PROFILE`, `current_profile` e
    `default`;
  - **02-C05**: profilo nominato e assente → `ConfigurationError` con il nome, `default` assente
    → vuoto;
  - **02-C09**: valore non valido da variabile o override → messaggio con il nome della variabile
    o dell'opzione, regole tra campi con valori di provenienze diverse;
  - **02-C14**: `ResolvedProfile` con `settings`, `sources`, `name`, `config_file`;
    `require()` restituisce il valore o solleva un errore con chiave, variabile e opzione.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. `resolve_profile_name()`, `ResolvedProfile` (dataclass congelata con `require()`) e
     `resolve_profile()`: livelli grezzi, unione con provenienza, convalida unica, traduzione di
     `ValidationError` con la provenienza.
  3. `__all__` del modulo con l'interfaccia pubblica del piano.
  4. Controlli bloccanti verdi.

### [x] T05 – Scritture del file dalla libreria

- Criteri: 02-C06, 02-C07, 02-C08, 02-C10 (scrittura), 02-C12 (dalla libreria)
- Dipende da: T04
- Test: `tests/unit/test_config_write.py`:
  - `set_profile_value()` crea file, cartella e profilo; conserva commenti e altri profili; scrive
    `max_bytes_billed` come intero e i percorsi con `~`;
  - chiave sconosciuta o valore non valido → `ConfigurationError` e file identico byte per byte, o
    ancora assente;
  - `session_dir` poi `session_store = file` riescono;
  - `add_profile()`, `use_profile()` e `remove_profile()`, con gli errori su profilo già presente
    o assente e il ritorno a `default` quando si toglie il corrente;
  - su un file illeggibile ogni scrittura solleva l'errore senza toccare il file.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. Funzione privata di scrittura atomica (file temporaneo nella stessa cartella, poi
     `os.replace`) e caricamento con `tomlkit` dopo la convalida con `load_config()`.
  3. `set_profile_value()`, `add_profile()`, `remove_profile()` e `use_profile()`, come nel
     piano.
  4. Controlli bloccanti verdi.

### [x] T06 – Opzioni globali, uscita comune e `config show`

- Criteri: 02-C01, 02-C02, 02-C03, 02-C04, 02-C05, 02-C09, 02-C13 (per `show`)
- Dipende da: T04
- Test: `tests/unit/test_cli_config.py`, con `CliRunner` e file in `tmp_path`:
  - `config show --output json` per 02-C01, 02-C03, 02-C04 e 02-C05 (codice 3 e nome del profilo
    su stderr);
  - `--config-file` che vince su `PYNTERACTA_DTM_CONFIG_FILE` (02-C02);
  - variabile o opzione non valida → codice 3 con il nome (02-C09);
  - `show` in tabella e in JSON, e `--output yaml` → codice 2 (02-C13).

  `tests/unit/test_cli.py` (01-C01…01-C03) resta verde senza modifiche.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. `src/pynteracta_dtm/cli/_common.py`: codici di uscita, `CliState` con `overrides()`,
     `OutputFormat`, `config_errors()`, `print_table()`, `print_json()`.
  3. Nel callback radice di `cli/__init__.py`: le opzioni globali del piano (campi come testo,
     `--output` come enum) e `CliState` in `ctx.obj`; `--version` e l'aiuto senza argomenti
     invariati.
  4. `src/pynteracta_dtm/cli/config.py` con il gruppo `config` e il comando `show`, registrato
     nell'app.
  5. Controlli bloccanti verdi.

### [x] T07 – Comandi `config get` e `config list`

- Criteri: 02-C11, 02-C13 (per `get` e `list`), 02-C10 (per i comandi che leggono)
- Dipende da: T06
- Test: `tests/unit/test_cli_config.py`:
  - `get` con valore → 0; non impostata → 1 con messaggio su stderr; chiave sconosciuta → 3;
  - `list` con il profilo corrente marcato;
  - JSON valido con le chiavi documentate e tabella senza JSON, per `get` e `list`;
  - `show`, `get` e `list` su TOML rotto e su chiave sconosciuta → 3, con il file nel messaggio
    e il file intatto.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. Comandi `get` e `list` in `cli/config.py`, con l'uscita del piano.
  3. Controlli bloccanti verdi.

### [x] T08 – Comandi `config` che scrivono

- Criteri: 02-C06, 02-C07, 02-C08, 02-C10 (per i comandi che scrivono), 02-C12
- Dipende da: T05, T06
- Test: `tests/unit/test_cli_config.py`, gli stessi casi di T05 attraverso la CLI:
  - `set` su file assente, con commenti, con un intero e con `--profile` nuovo;
  - casi non validi parametrizzati → 3, chiave su stderr, file identico byte per byte;
  - `session_dir` poi `session_store file`, e `show` con i percorsi espansi;
  - `add-profile`, `use-profile` e `remove-profile` con i loro errori;
  - tutte le scritture su file illeggibile → 3 e file intatto.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. Comandi `set`, `add-profile`, `remove-profile` e `use-profile` in `cli/config.py`, che
     chiamano le funzioni di T05, con i messaggi di conferma del piano.
  3. Controlli bloccanti verdi.

### [x] T09 – Nessuna rete e nessun portachiavi

- Criteri: 02-C15
- Dipende da: T08
- Test: `tests/unit/test_config_isolation.py`:
  - un test esegue in fila tutti i comandi `config` e `resolve_profile()` sotto la guardia di
    rete, poi controlla che `keyring` e `pynteracta` non siano in `sys.modules`;
  - un test statico (con `ast`) controlla che nessun file di `src/` importi `keyring` o
    `pynteracta`.
- Passi:
  1. Scrivere i test; ci si aspetta che passino subito, perché il codice dei task precedenti già
     non usa rete né portachiavi. Per provarli, li si vede fallire con un import temporaneo di
     prova, tolto prima del commit.
  2. Controlli bloccanti verdi.

### [x] T10 – Documentazione del sito

- Criteri: 02-C16
- Dipende da: T08
- Test: `tests/unit/test_docs_site.py`:
  - la build rigorosa produce `configuration/index.html` e `api/config/index.html`;
  - nei blocchi di codice di `docs/configuration.md` progetto e dataset cominciano con `example`;
  - i test esistenti (pagine, lingua, nessun id interno) restano verdi.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. `docs/configuration.md` in inglese, con i contenuti del piano: percorso, forma, campi e
     regole (compresa la forma dell'id del progetto), variabili, precedenza, opzioni globali prima
     del sottocomando, comandi, forma del JSON, codici di uscita, esempi `example`.
  3. `docs/api/config.md` con `::: pynteracta_dtm.config` e `::: pynteracta_dtm.exceptions`;
     navigazione in `mkdocs.yml`.
  4. "Project status" di `docs/index.md` e `README.md` aggiornato, con il rimando alla pagina
     Configuration.
  5. Controlli bloccanti verdi e `uv run mkdocs build --strict`.

### [x] T11 – Percorso su Windows (manuale)

- Criteri: 02-C02 (parte su Windows, nella verifica manuale della spec)
- Chi: maintainer
- Cosa fare: su una macchina Windows, installare il pacchetto dal branch e lanciare
  `pynteracta-dtm config show --output json` senza `PYNTERACTA_DTM_CONFIG_FILE`. Controllare che
  `config_file` stia nella cartella di configurazione dell'utente indicata da Windows (per esempio
  `%LOCALAPPDATA%\pynteracta-dtm\config.toml`), senza una doppia cartella `pynteracta-dtm`. In
  mancanza di una macchina Windows, si rilegge il codice che calcola il percorso e lo si dichiara
  qui.
- Esito: 2026-12-09, chiuso rileggendo il codice per scelta del maintainer, senza una macchina
  Windows.
  - Su Windows `config_file_path()` usa `platformdirs.user_config_dir("pynteracta-dtm",
    appauthor=False)` e ci aggiunge `config.toml`.
  - In `platformdirs` 4.14.9 (`platformdirs/windows.py`), su Windows `user_config_dir` coincide
    con `user_data_dir`. Senza `roaming` parte da `CSIDL_LOCAL_APPDATA` (`%LOCALAPPDATA%`).
  - `_append_parts` aggiunge la cartella dell'autore solo se `appauthor is not False`: con
    `appauthor=False` il percorso è `%LOCALAPPDATA%\pynteracta-dtm\config.toml`, senza doppia
    cartella.
  - Il test `test_windows_uses_the_platform_config_directory` (02-C02) fissa la chiamata con
    quegli argomenti.
  - **Da fare in seguito**: la prova reale su una macchina Windows, come descritta sopra, quando
    ce n'è una disponibile.

### [x] T12 – Chiusura: PRD e `CLAUDE.md`

- Criteri: tutti (allineamento dei documenti del metodo)
- Dipende da: T10
- Test: nessun test nuovo; si verifica rileggendo PRD e `CLAUDE.md` e con i controlli bloccanti e
  aggiuntivi verdi (`uv run mkdocs build --strict`, `uv run pre-commit run --all-files`).
- Passi:
  1. `specs/prd.md`:
     - RF-001 e RF-014 confermati;
     - aggiunti RF-001a (profilo risolto con provenienza) e RF-023a (codici di uscita 0–3);
     - RF-001 aggiornato con i nomi del file e delle variabili;
     - riga nella storia del documento.
  2. `CLAUDE.md`, sezione Stack: `pydantic`, `platformdirs` e `tomlkit` sono entrati con la spec
     02; `pydantic-settings`, `structlog` e il resto restano tra quelli che entrano con la spec che
     li usa.
  3. Controlli bloccanti e aggiuntivi verdi.

## Copertura dei criteri

| Criterio | Task |
|---|---|
| 02-C01 | T04, T06 |
| 02-C02 | T03, T06, T11 |
| 02-C03 | T04, T06 |
| 02-C04 | T04, T06 |
| 02-C05 | T04, T06 |
| 02-C06 | T05, T08 |
| 02-C07 | T02, T05, T08 |
| 02-C08 | T02, T05, T08 |
| 02-C09 | T02, T04, T06 |
| 02-C10 | T03, T05, T07, T08 |
| 02-C11 | T07 |
| 02-C12 | T05, T08 |
| 02-C13 | T06, T07 |
| 02-C14 | T01, T04 |
| 02-C15 | T09 |
| 02-C16 | T10 |
