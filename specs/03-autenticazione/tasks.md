# Task 03 – Autenticazione

Stato: approvati
Spec: [spec.md](spec.md) · Piano: [plan.md](plan.md)

Nota sui controlli: alla fine di ogni task i controlli bloccanti della Configurazione SDD sono
verdi, compresa la soglia di copertura (85 %). I test si scrivono prima del codice e si vedono
fallire. Ogni test porta `@pytest.mark.criterio("<id>")` del criterio che dimostra.

## Elenco

### [x] T01 – Dipendenze, eccezioni e protezione del portachiavi nei test

- Criteri: 02-C15 (prova riscritta, criterio invariato), 03-C17 (famiglia delle eccezioni)
- Dipende da: nessuno
- Test:
  - `tests/unit/test_config_isolation.py`: i comandi `config` girano con un backend `keyring`
    che registra ogni accesso, e la lista resta vuota. Si tolgono il controllo su `sys.modules`
    e quello statico sugli import (caratterizzazione prevista dal piano);
  - `tests/unit/test_auth_credentials.py`: `AuthenticationError` e `BigQueryError` sono
    sottoclassi di `DtmError`.
- Passi:
  1. `uv add 'pynteracta[google]>=0.20.0' google-cloud-bigquery google-auth structlog` e
     `uv add --dev respx`, con la versione minima uguale a quella risolta; `uv.lock` aggiornato.
  2. Riscrivere il test di 02-C15 e scrivere quello delle eccezioni; vedere fallire il secondo.
  3. Aggiungere a `exceptions.py` `AuthenticationError` e `BigQueryError`, con docstring e
     `__all__`.
  4. Creare `tests/unit/conftest.py` con la fixture autouse che imposta un backend `keyring` che
     fallisce a ogni accesso, e la fixture `memory_keychain` (un `pynteracta.keychain.Keychain`
     con backend in memoria al posto di `open_service_keychain`).

### [x] T02 – Log su standard error e `--log-level`

- Criteri: 03-C16
- Dipende da: T01
- Test: `tests/unit/test_logging.py`:
  - `configure_logging` manda gli eventi `structlog` e `logging` su stderr al livello dato;
  - CLI: senza opzione, livello `warning`; con `PYNTERACTA_DTM_LOG_LEVEL=info`, livello `info`;
    se ci sono opzione e variabile, vince l'opzione;
  - `--log-level verbose` → 2; variabile `verbose` → 3;
  - `config show --output json --log-level debug` → stdout JSON valido;
  - in un sottoprocesso, `import pynteracta_dtm.logging` lascia `structlog.is_configured()` a
    `False` (T07 estende il test a `pynteracta_dtm.auth`).
- Passi:
  1. Scrivere i test e vederli fallire.
  2. Creare `src/pynteracta_dtm/logging.py` con `LOG_LEVELS` e `configure_logging`.
  3. In `cli/__init__.py`: opzione globale `--log-level` (enum) e lettura della variabile nel
     callback; chiamata a `configure_logging`.
  4. Controllare che `test_cli.py` e `test_cli_config.py` restino verdi.

### [x] T03 – Custodia su file

- Criteri: 03-C08, 03-C09 (a livello di custodia)
- Dipende da: T01
- Test: `tests/unit/test_auth_file_store.py`:
  - cartella creata `0700`, file `0600`, contenuto JSON con `format`, `client_id`,
    `client_secret` e `session`;
  - se `os.replace` fallisce, il file precedente resta intatto e non rimane nessun temporaneo;
  - parametrizzato sui permessi larghi di cartella e file, su un proprietario diverso, su
    `session_dir` che è un file e su `win32` → `ConfigurationError` con percorso e permessi,
    con file e permessi invariati;
  - un file illeggibile o con `format` sconosciuto vale come sessione assente;
  - `delete_session` lascia il client; `delete_client_secret` elimina il file.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. In `src/pynteracta_dtm/_session_store.py`: `StoredSession`, il protocollo `SessionStore` e
     `FileStore`, con il controllo dei permessi e del proprietario e la scrittura atomica
     (`umask`, `mkstemp`, `fsync`, `os.replace`).

### [x] T04 – Custodia nel portachiavi e scelta della custodia

- Criteri: 03-C10 (a livello di custodia), 03-C13 (le sessioni degli altri profili restano)
- Dipende da: T03
- Test: `tests/unit/test_auth_keychain.py`:
  - `KeychainStore` con `memory_keychain` salva e legge nel servizio `pynteracta-dtm`, alla voce
    `google-session:<profilo>`, e salva il secret nella voce del client;
  - le voci di un altro profilo non cambiano;
  - `open_store` restituisce la custodia indicata da `session_store`;
  - con il backend `keyring.backends.fail.Keyring` e con un backend di un modulo non accettato →
    `ConfigurationError` con il suggerimento sulla custodia su file, e nessun file creato.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. Aggiungere a `_session_store.py` `KeychainStore` (funzioni pubbliche di
     `pynteracta.google_session`) e `open_store`, con la traduzione degli errori di
     `pynteracta` e i suggerimenti (`LoginHints`).

### [x] T05 – Login dal browser nella libreria

- Criteri: 03-C01…03-C06 (a livello di libreria), 03-C17 (parte)
- Dipende da: T04
- Test: `tests/unit/test_auth_login.py`, con le fixture `google` (router `respx`),
  `fake_sign_in` (apertura del browser sostituita da una chiamata al ritorno su loopback),
  `bigquery_probe` e `profile_file`:
  - l'indirizzo di consenso chiede gli scope `bigquery` ed `email`, in quest'ordine;
  - sessione salvata e `LoginResult` corretto;
  - client secret dal file, dalla custodia o da `ask_client_secret`; con un `client_id` diverso
    → `ConfigurationError` prima del browser;
  - scope insufficienti o assenti → `AuthenticationError`; ordine diverso o forma estesa →
    login riuscito;
  - prova su BigQuery con `Forbidden`, `NotFound` o un errore di rete → `BigQueryError` con
    progetto e dataset; un test controlla che `bigquery.Client.get_dataset` riceva il dataset
    del profilo e l'access token dello scambio;
  - campi mancanti → `ConfigurationError` senza browser, loopback né `respx`;
  - un login fallito in ogni passo (anche con `KeyboardInterrupt`) lascia la sessione
    precedente identica; uno riuscito la sostituisce, con tutte e due le custodie.
- Passi:
  1. Aggiungere a `tests/unit/conftest.py` le fixture `google`, `fake_sign_in`,
     `bigquery_probe` e `profile_file`.
  2. Scrivere i test e vederli fallire.
  3. Creare `src/pynteracta_dtm/auth.py`: `KEYCHAIN_SERVICE`, `SCOPES`, `LoginResult`,
     `login()`, `_client_secret`, `_check_scopes`, `_probe` e la traduzione degli errori.

### [x] T06 – Login senza browser nella libreria

- Criteri: 03-C07 (a livello di libreria), 03-C17 (parte)
- Dipende da: T05
- Test: `tests/unit/test_auth_login.py`:
  - `begin_manual_login` non fa richieste e restituisce un `auth_url` che resta fuori dal
    `repr`;
  - con l'indirizzo valido, `complete_manual_login` riesce con tutte e due le custodie;
  - `state` diverso, porta diversa, `error=access_denied` o un testo qualunque →
    `AuthenticationError` senza richieste a `respx`, con la custodia invariata e senza il testo
    nel messaggio.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. Aggiungere a `auth.py` `ManualLogin`, `begin_manual_login()` e `complete_manual_login()`,
     che riusano i controlli, gli scope, la prova e il salvataggio di `login()`.

### [x] T07 – Credenziali, rinnovo e client BigQuery

- Criteri: 03-C14 (a livello di libreria), 03-C17 (parte)
- Dipende da: T05
- Test: `tests/unit/test_auth_credentials.py`:
  - `credentials()` restituisce credenziali senza refresh token, e `refresh()` passa dal
    rinnovo simulato con `respx` (token e scadenza);
  - con `invalid_grant` → `AuthenticationError`; senza sessione → `AuthenticationError` senza
    richieste;
  - un refresh token ruotato viene salvato, nel portachiavi e su file;
  - `google.auth.default` è sostituito da una funzione che fallisce e non viene mai chiamato;
  - `bigquery_client()` ha il progetto del profilo e queste credenziali;
  - con `capsys` e uno `stdin` che fallisce, nessuna funzione scrive sullo stdout né legge lo
    stdin;
  - `tests/unit/test_logging.py`: il test del sottoprocesso importa anche `pynteracta_dtm.auth`
    (03-C16).
- Passi:
  1. Scrivere i test e vederli fallire.
  2. Aggiungere a `auth.py` `_RefreshHandler`, `credentials()` e `bigquery_client()`;
     `__all__` completo.

### [x] T08 – Stato e logout nella libreria

- Criteri: 03-C11, 03-C12, 03-C13 (a livello di libreria)
- Dipende da: T07
- Test: `tests/unit/test_auth_status_logout.py`:
  - `session_status` senza rete con e senza sessione, con il portachiavi rifiutato e con i
    permessi sbagliati (`problem` valorizzato);
  - con `check=True`: riuscito, `invalid_grant`, sessione assente, `Forbidden`, `ConnectError`
    → il `CheckResult` atteso;
  - `logout`: senza rete; con `forget_client_secret`; con `revoke` (richiesta di revoca); con la
    revoca che fallisce per un 500 o per la rete → sessione tolta e `BigQueryError`; senza
    sessione → `removed` falso. Per tutte e due le custodie.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. Aggiungere a `auth.py` `SessionInfo`, `CheckResult`, `LogoutResult`, `session_status()` e
     `logout()`.

### [x] T09 – Comando `auth login`

- Criteri: 03-C01…03-C07, 03-C09, 03-C10 (dalla CLI)
- Dipende da: T06, T02
- Test: `tests/unit/test_auth_login.py` (sezione CLI), con `CliRunner` e stdout e stderr
  separati:
  - uscite 0, 3, 4 e 5 dei casi dei criteri; stdout con account e profilo;
  - prompt del secret con input del runner, che non viene ripetuto;
  - `--no-browser`: l'indirizzo sta in stderr, l'indirizzo di ritorno arriva dal prompt
    nascosto;
  - permessi sbagliati → 3; portachiavi rifiutato → 3 con il suggerimento.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. In `cli/_common.py`: `EXIT_AUTH`, `EXIT_BIGQUERY` e `auth_errors(state)`, con l'invito al
     login e `--profile` quando serve.
  3. Creare `cli/auth.py` con il comando `login` (`--client-file`, `--replace-client-secret`,
     `--no-browser`, `--timeout`) e registrare il gruppo `auth` in `cli/__init__.py`.

### [x] T10 – Comandi `auth status` e `auth logout`

- Criteri: 03-C11, 03-C12, 03-C13, 03-C14, 03-C09 (dalla CLI)
- Dipende da: T08, T09
- Test: `tests/unit/test_auth_status_logout.py` (sezione CLI):
  - `status` in tabella e in JSON (chiavi del piano), uscita 0 anche con problemi;
  - `status --check` → 0, 4 o 5;
  - con `--profile other`, se `other` non è il profilo corrente, il messaggio della 4 contiene
    `--profile other`;
  - `logout` con le sue opzioni, i messaggi e le uscite 0, 3 e 5; l'aiuto di `--revoke` cita
    l'effetto sulle altre sessioni.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. Aggiungere a `cli/auth.py` `status` (`--check`) e `logout` (`--revoke`,
     `--forget-client-secret`).

### [x] T11 – Segreti fuori dalle uscite e rete chiusa

- Criteri: 03-C15, 03-C19
- Dipende da: T10
- Test:
  - `tests/unit/test_auth_secrets.py`: gli scenari del piano con valori riconoscibili. Si
    cercano in stdout, stderr, log catturati e `str()`/`repr()` delle eccezioni; l'email è
    ammessa solo nello stdout di login e stato;
  - `tests/unit/test_auth_isolation.py`: con login, `status --check` e `logout --revoke`
    simulati, `respx` riceve solo le richieste simulate; senza simulazione, `status --check`
    fallisce con `NetworkAccessBlocked`.
- Passi:
  1. Scrivere i test.
  2. Se un test trova un segreto, correggere il codice che lo espone (messaggi, `repr`,
     `from None`).

### [x] T12 – Test di integrazione dell'autenticazione

- Criteri: verifica manuale della spec (parte ripetibile)
- Dipende da: T10
- Test: `tests/integration/test_auth_live.py`. Salta se mancano `DTM_IT_PROFILE`,
  `DTM_IT_PROJECT`, `DTM_IT_READ_DATASET` o `DTM_IT_CLIENT_ID`; altrimenti `session_status(...,
  check=True)` sul profilo con la sessione già aperta dà `ok`. Nel giro normale non viene
  raccolto (`pytest -m "not integration"` resta verde).
- Passi:
  1. Scrivere il test e aggiornare la docstring di `tests/integration/conftest.py` con le
     variabili `DTM_IT_*`.
  2. In `CONTRIBUTING.md`: le variabili e come aprire la sessione prima di lanciare
     `pytest -m integration`.

### [x] T13 – Documentazione

- Criteri: 03-C18
- Dipende da: T10
- Test: `tests/unit/test_docs_site.py`:
  - la build produce `authentication/index.html` e `api/auth/index.html`;
  - la pagina API contiene `login`, `session_status`, `bigquery_client` e
    `AuthenticationError`;
  - i blocchi di codice di `docs/authentication.md` usano solo valori `example`;
  - README e home citano `auth login`.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. Scrivere `docs/authentication.md` e `docs/api/auth.md`, in inglese, con i contenuti della
     spec e l'avvertenza sulla revoca; aggiornare `mkdocs.yml`.
  3. Aggiornare `docs/configuration.md` (codici 4 e 5, `--log-level`,
     `PYNTERACTA_DTM_LOG_LEVEL`), `README.md` e `docs/index.md`.
  4. `uv run mkdocs build --strict` verde.

### [x] T14 – Prove con Google e il datamart reali (manuale)

- Criteri: verifica manuale della spec (punti 1–4)
- Chi: maintainer
- Comandi passo per passo: [`prove-manuali.md`](prove-manuali.md)
- Cosa fare:
  1. macOS, custodia nel portachiavi: `auth login --client-file …`, `auth status`,
     `auth status --check`, `auth logout`; poi controllare che la sessione di `pynteracta`
     funzioni ancora; poi `pytest -m integration` con le variabili `DTM_IT_*`, che legge la
     sessione nel portachiavi.
  2. Linux (server), `session_store = "file"`: `auth login --no-browser`, controllo dei permessi
     di cartella e file, rifiuto dopo `chmod 0644` sul file, `auth status --check` lanciato da
     un timer.
  3. Login con un account senza accesso al progetto: uscita 5, nulla salvato.
  4. `auth status --check` dopo almeno 24 ore dal login e, se l'ente la prevede, dopo il periodo
     di riautenticazione.
- Esito: da riportare qui e nella sezione "Verifica manuale" della spec, senza token, codici,
  secret né email.
  - 2026-12-12, punto 1, macOS: `auth login --client-file …` dal browser riuscito; `auth status`
    mostra sessione, account e data del login; `auth status --check` esce con 0. Secondo
    `auth login` riuscito senza che il client secret venga chiesto. `auth logout` riuscito
    ("Signed out of profile …"), poi `auth status` con sessione "no" e nessun problema. Dopo il
    logout, `pynteracta auth status --check` sul profilo con lo stesso client OAuth e lo stesso
    account esce con 0 ("check ok"): la sua sessione, precedente, non è stata toccata. Punto 1
    completo.
  - 2026-12-12, punto 2, Linux (server, wheel installato con `uv tool`), sessione su file: con
    il file a `0644`, `auth status` esce con 0, sessione "unknown" e problema che nomina il file,
    "permissions 0644" ed "expected 0600"; `auth status --check` esce con 3 con lo stesso
    messaggio. Permessi rimessi a `0600`. Timer systemd utente con `auth status --check`
    ogni ora: esecuzioni riuscite l'11 alle 20:38 (avvio manuale) e il 12 alle 09:00, circa
    12 ore e mezza dopo il login, nessuna fallita. Con `Linger=no` il timer gira solo mentre
    root è collegato: per la prova delle 24 ore va abilitato il linger. Linger abilitato
    (`Linger=yes`) e timer riavviato. Punto 2 completo.
  - 2026-12-12, punto 3, macOS: login con un account senza accesso al datamart, uscita 5 con
    "BigQuery denied access to the dataset … of project …"; `auth status` dopo mostra sessione
    "no": nulla salvato.
  - Punto 4, durata della sessione: rinviato come debito, da verificare dopo la chiusura della
    spec. Il timer del server, con il linger abilitato, continua a lanciare `auth status --check`
    ogni ora; il controllo riuscito più lontano dal login finora è a circa 12 ore e mezza.
    L'esito va riportato nella questione aperta del PRD sulla durata della sessione.
  - 2026-12-11, punto 2: `auth login --no-browser` con il file del client riuscito; cartella
    `drwx------` e file `-rw-------`, entrambi di root (visti anche da Claude con comandi di
    sola lettura).
  - 2026-12-11, punto 1, test di integrazione: riuscito (`1 passed`) su macOS, con la sessione
    del profilo di prova nel portachiavi: rinnovo presso Google e lettura dei metadati del
    dataset di lettura. Il primo tentativo aveva mostrato due difetti dei test, corretti in
    573ab74: backend finti di `keyring` scelti da soli e `HOME` spostata.

### [ ] T15 – Chiusura: PRD, `CLAUDE.md` e documenti

- Criteri: nessuno nuovo (requisiti nuovi della spec)
- Dipende da: T13, T14
- Verifica: rilettura delle differenze; `uv run mkdocs build --strict` e
  `uv run pre-commit run --all-files` verdi.
- Passi:
  1. `specs/prd.md`:
     - RF-002, RF-003 e RF-004 confermati con le precisazioni della spec;
     - RF-005 confermato;
     - aggiunti RF-023b (codici 4 e 5) e RF-025 (log);
     - §5 con `google-cloud-bigquery`;
     - chiusa la questione "Scope OAuth"; la questione sulla durata della sessione resta aperta,
       con l'esito parziale (circa 12 ore e mezza) e il rinvio della prova di 24 ore (T14);
     - riga nella storia del documento.
  2. `CLAUDE.md`, sezione Stack: `pynteracta`, `google-cloud-bigquery`, `google-auth` e
     `structlog` sono entrati con la spec 03; resta `pydantic-settings`.
  3. Controllare che `README.md` e `docs/index.md` descrivano la superficie attuale.

## Copertura dei criteri

| Criterio | Task |
|---|---|
| 03-C01 | T05, T09 |
| 03-C02 | T05, T09 |
| 03-C03 | T05, T09 |
| 03-C04 | T05, T09 |
| 03-C05 | T05, T09 |
| 03-C06 | T05, T09 |
| 03-C07 | T06, T09 |
| 03-C08 | T03 |
| 03-C09 | T03, T09, T10 |
| 03-C10 | T04, T09 |
| 03-C11 | T08, T10 |
| 03-C12 | T08, T10 |
| 03-C13 | T04, T08, T10 |
| 03-C14 | T07, T10 |
| 03-C15 | T11 |
| 03-C16 | T02, T07 |
| 03-C17 | T01, T05, T06, T07 |
| 03-C18 | T13 |
| 03-C19 | T11 |
| 02-C15 (prova riscritta) | T01 |
| Verifica manuale | T12, T14 |
