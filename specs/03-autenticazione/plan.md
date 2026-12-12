# Piano 03 – Autenticazione

Stato: approvato
Spec: [spec.md](spec.md)

## Panoramica

L'autenticazione vive in un modulo pubblico `pynteracta_dtm.auth`, che orchestra le funzioni
pubbliche di `pynteracta` (≥ 0.20.0: `google_session`, `google_oauth`, `keychain`). Il login
procede così:

1. risolve i campi necessari del profilo e apre la custodia;
2. ottiene il client secret;
3. delega a `pynteracta` consenso, ritorno e scambio del codice (con il browser, `sign_in`; senza,
   `begin_manual_sign_in` + `read_redirect_url` + `complete_sign_in`);
4. controlla gli scope concessi e prova la sessione su BigQuery leggendo i metadati del dataset
   di lettura con `google-cloud-bigquery`;
5. solo se tutto è riuscito, salva sessione e secret nella custodia.

La custodia è nascosta dietro un piccolo protocollo privato (`_session_store`), con due
realizzazioni:

- **portachiavi**: le funzioni di `pynteracta` sul servizio `pynteracta-dtm`;
- **file**: un JSON `0600` in una cartella `0700`, con il controllo dei permessi a ogni accesso.

Le spec successive ottengono da `auth` le credenziali `google-auth`, o direttamente un
`bigquery.Client`. Le credenziali nascono senza refresh token e con un `refresh_handler` che
rinnova attraverso `pynteracta`: il refresh token non entra mai in `google-auth`, il rinnovo passa
dal trasporto di `pynteracta` (log senza corpi), un refresh token ruotato è salvato e un rifiuto
di Google diventa l'eccezione della sessione.

La CLI aggiunge:

- il gruppo `auth` (`login`, `status`, `logout`);
- i codici 4 e 5;
- l'opzione globale `--log-level`;
- la configurazione di `structlog` su standard error, nel callback radice.

Il sito guadagna la pagina "Authentication" e il riferimento API del modulo. In chiusura si
aggiornano PRD, `CLAUDE.md`, `CONTRIBUTING.md`, `README.md` e la home.

## Moduli e file

| File | Nuovo o modificato | Responsabilità |
|---|---|---|
| `pyproject.toml`, `uv.lock` | modificato | dipendenze di esecuzione `pynteracta[google]>=0.20.0`, `google-cloud-bigquery`, `google-auth` (importato direttamente, quindi dichiarato), `structlog`, aggiunte con `uv add` (versione minima uguale a quella risolta); dev `respx` |
| `src/pynteracta_dtm/exceptions.py` | modificato | aggiunge `AuthenticationError(DtmError)` (login non riuscito, sessione assente o rifiutata: codice 4) e `BigQueryError(DtmError)` (errore di BigQuery o di rete: codice 5) |
| `src/pynteracta_dtm/_session_store.py` | nuovo, privato | `StoredSession` (refresh token, email, data del login; token ed email fuori dal `repr`), protocollo `SessionStore` (`location`, `read_session`, `save`, `delete_session`, `read_client_secret`, `delete_client_secret`), `KeychainStore`, `FileStore`, `open_store(resolved)`; controllo dei permessi e scrittura atomica del file; traduzione degli errori di `pynteracta` nelle eccezioni del pacchetto |
| `src/pynteracta_dtm/auth.py` | nuovo, pubblico | costanti `KEYCHAIN_SERVICE`, `SCOPES`; tipi `LoginResult`, `ManualLogin`, `SessionInfo`, `CheckResult`, `LogoutResult`; funzioni `login()`, `begin_manual_login()`, `complete_manual_login()`, `session_status()`, `logout()`, `credentials()`, `bigquery_client()`; `__all__` |
| `src/pynteracta_dtm/logging.py` | nuovo, pubblico | `LOG_LEVELS`, `configure_logging(level)`: `structlog` e `logging` della libreria standard su `sys.stderr`; la chiama solo la CLI |
| `src/pynteracta_dtm/cli/_common.py` | modificato | `EXIT_AUTH = 4`, `EXIT_BIGQUERY = 5`; `auth_errors(state)`: gestore di contesto che traduce `ConfigurationError` → 3, `AuthenticationError` → 4 con l'invito al login, `BigQueryError` → 5. `config_errors()` resta |
| `src/pynteracta_dtm/cli/auth.py` | nuovo | app Typer `auth` (`no_args_is_help=True`) con `login`, `status`, `logout`; prompt nascosti, stampa a video, codici di uscita |
| `src/pynteracta_dtm/cli/__init__.py` | modificato | registra `auth`; opzione globale `--log-level` (enum, predefinito assente); nel callback: livello da opzione, poi da `PYNTERACTA_DTM_LOG_LEVEL` (non valido → 3), poi `WARNING`; chiama `configure_logging` |
| `tests/unit/conftest.py` | nuovo | fixture condivise: `memory_keychain` (un `pynteracta.keychain.Keychain` pubblico con backend in memoria, al posto di `open_service_keychain`), `google` (router `respx` per token, userinfo e revoca), `fake_sign_in` (sostituisce browser e loopback), `bigquery_probe` (sostituisce la prova sui metadati), `profile_file` (config con valori `example`) |
| `tests/unit/test_auth_login.py` | nuovo | 03-C01…03-C07 |
| `tests/unit/test_auth_file_store.py` | nuovo | 03-C08, 03-C09 |
| `tests/unit/test_auth_keychain.py` | nuovo | 03-C10 |
| `tests/unit/test_auth_status_logout.py` | nuovo | 03-C11…03-C13 |
| `tests/unit/test_auth_credentials.py` | nuovo | 03-C14, 03-C17 |
| `tests/unit/test_auth_secrets.py` | nuovo | 03-C15 |
| `tests/unit/test_logging.py` | nuovo | 03-C16 |
| `tests/unit/test_auth_isolation.py` | nuovo | 03-C19 |
| `tests/unit/test_config_isolation.py` | modificato | 02-C15 allentato (vedi Test di caratterizzazione) |
| `tests/unit/test_docs_site.py` | modificato | 03-C18 |
| `tests/integration/conftest.py`, `tests/integration/test_auth_live.py` | modificato, nuovo | primo test di integrazione: `status --check` su una sessione già aperta, variabili `DTM_IT_*` |
| `docs/authentication.md`, `docs/api/auth.md` | nuovo | pagina "Authentication" e riferimento API di `pynteracta_dtm.auth`, `pynteracta_dtm.logging` e delle eccezioni nuove |
| `mkdocs.yml`, `docs/index.md`, `README.md`, `docs/configuration.md` | modificato | navigazione; superficie del pacchetto; in "Configuration" i codici 4 e 5, `--log-level` e `PYNTERACTA_DTM_LOG_LEVEL` |
| `CONTRIBUTING.md` | modificato | variabili `DTM_IT_*` e preparazione della sessione per i test di integrazione |
| `specs/prd.md`, `CLAUDE.md` | modificato | in chiusura: requisiti precisati e nuovi, §5, questioni aperte; Stack con `pynteracta`, `google-cloud-bigquery`, `google-auth`, `structlog` entrati |

## Modello dati e migrazioni

Nessun database e nessun campo nuovo nel profilo. Due luoghi di custodia, nuovi: nulla da
migrare.

**Portachiavi**:

- servizio `pynteracta-dtm`;
- sessione alla voce `google-session:<profilo>`, scritta e letta con
  `google_session.save_session` e `read_session`: il formato è quello di `pynteracta`;
- client secret con `save_client_secret` e `read_client_secret`, alla voce legata all'id del
  client.

**File** `<session_dir>/<profilo>.json`:

```json
{
  "format": 1,
  "client_id": "example-client.apps.googleusercontent.com",
  "client_secret": "…",
  "session": {"refresh_token": "…", "email": "…", "login_at": "2026-01-01T00:00:00+00:00"}
}
```

- `session` è `null` dopo un `logout` senza `--forget-client-secret`: il client resta.
- `logout --forget-client-secret` elimina il file se è dello stesso client, o se è illeggibile;
  lo lascia se è di un altro client o ha un `format` diverso (seconda revisione).
- Un file illeggibile (non JSON, `format` sconosciuto, campi mancanti) vale come sessione
  assente.
- Se `client_id` è diverso da `google_client_id` del profilo, il secret custodito non vale per
  quel client: il secret si chiede di nuovo.

Tipi pubblici di `auth` (dataclass congelate, segreti ed email fuori dal `repr`):

| Tipo | Campi |
|---|---|
| `LoginResult` | `profile`, `account: str \| None`, `store: Literal["keychain", "file"]`, `location: str` |
| `ManualLogin` | `auth_url` (fuori dal `repr`), più lo stato privato necessario a concludere (`pynteracta.google_session.ManualSignIn`, client) |
| `CheckResult` | `ok: bool`, `error: Literal["session", "bigquery"] \| None`, `message: str \| None` |
| `SessionInfo` | `profile`, `store`, `location`, `session: bool \| None`, `account`, `login_at`, `problem: str \| None`, `check: CheckResult \| None` |
| `LogoutResult` | `profile`, `removed: bool`, `revoked: bool`, `client_secret_removed: bool` |

## Flussi

Login dal browser (`auth.login`):

```text
login(resolved, *, client_file=None, ask_client_secret=None, replace_client_secret=False,
      open_browser=True, on_auth_url=None, timeout=300.0)
  client_id = resolved.require("google_client_id"); project = require("project");
  dataset = require("read_dataset")                       # mancante → ConfigurationError (3), prima di tutto
  store = open_store(resolved)                            # keychain non accettato → ConfigurationError (3)
                                                          # file: permessi, proprietario, Windows → ConfigurationError (3)
  secret = _client_secret(store, client_id, client_file, ask_client_secret, replace_client_secret)
           ├─ client_file: google_oauth.read_client_file → id diverso dal profilo → ConfigurationError (3)
           ├─ custodito e non replace → quello
           ├─ ask_client_secret() → testo non vuoto
           └─ nessuna via → ConfigurationError (3)
  with google_oauth.google_transport(user_agent=UA) as t:
      signed = google_session.sign_in(t, client_id=…, client_secret=secret, scopes=SCOPES,
                                       open_browser=…, timeout=…, on_auth_url=…, hints=HINTS)
               ├─ pynteracta.AuthenticationError → AuthenticationError (4)
               └─ pynteracta.TransportError/ServerError → BigQueryError (5)
  _check_scopes(signed.scope)                             # insieme; email anche estesa; None o mancante → AuthenticationError (4)
  _probe(project, dataset, access_token=signed.access_token)
      bigquery.Client(project, credentials=Credentials(token=access_token)).get_dataset(dataset)
      ├─ google.api_core.exceptions.Forbidden/NotFound → BigQueryError("…project 'p', dataset 'd'…") (5)
      └─ altre GoogleAPIError, google.auth TransportError, OSError di rete → BigQueryError (5)
  store.save(signed, client_id, secret)                   # solo qui si scrive
  return LoginResult(...)
```

`SCOPES = ("https://www.googleapis.com/auth/bigquery", "email")`. `_check_scopes` divide
`signed.scope` sugli spazi; `email` vale come presente anche nella forma
`https://www.googleapis.com/auth/userinfo.email`.

Login senza browser:

```text
begin_manual_login(resolved, *, client_file=None, ask_client_secret=None, replace_client_secret=False)
  stessi controlli e stesso secret del login, poi google_session.begin_manual_sign_in(client_id, scopes=SCOPES)
  → ManualLogin(auth_url, …)                              # nessuna rete, nessuna scrittura
complete_manual_login(resolved, manual, pasted_url)
  code = google_oauth.read_redirect_url(pasted_url, redirect_uri=…, state=…)
         └─ pynteracta.AuthenticationError → AuthenticationError (4), senza il testo incollato
  signed = google_session.complete_sign_in(t, code=…, verifier=…, …)
  poi come il login dal browser: scope, prova, salvataggio
```

Credenziali e rinnovo (`auth.credentials`, `auth.bigquery_client`):

```text
credentials(resolved)
  store = open_store(resolved); session = store.read_session(); secret = store.read_client_secret(client_id)
  nessuna sessione o secret → AuthenticationError (4)
  return google.oauth2.credentials.Credentials(token=None, refresh_token=None,
                                               scopes=SCOPES, refresh_handler=_RefreshHandler(...))
_RefreshHandler.__call__(request, scopes)
  keychain: google_session.renew_session(t, kc, entry, client_id=…, hints=HINTS)
  file:     google_oauth.refresh_access_token(t, refresh_token=…, client_id=…, client_secret=…)
            refresh token nuovo → FileStore.save(...) atomico
  pynteracta.AuthenticationError (invalid_grant, invalid_client) → AuthenticationError (4)
  pynteracta.TransportError/ServerError → BigQueryError (5)
  return access_token, utcnow() + expires_in - 60 s           # datetime naive UTC, come vuole google-auth
bigquery_client(resolved) → bigquery.Client(project=resolved.require("project"), credentials=credentials(resolved))
```

Dentro lo stesso processo `google-auth` riusa il token fino alla scadenza. Il rinnovo è una sola
richiesta, senza nuovi tentativi (spec 19).

Stato e logout:

```text
session_status(resolved, *, check=False)
  open_store: ConfigurationError → SessionInfo(problem=messaggio, session=None)   # status esce comunque con 0
  senza check: nessuna rete
  check: credentials(resolved).refresh(Request()) poi _probe(...)
         AuthenticationError → CheckResult(ok=False, error="session"); BigQueryError → error="bigquery"
logout(resolved, *, revoke=False, forget_client_secret=False)
  store = open_store(resolved)                            # permessi sbagliati → ConfigurationError (3)
  revoke: google_session.revoke_session (keychain) / google_oauth.revoke + delete (file)
          fallimento della revoca: sessione già tolta, poi BigQueryError (5) con "revocation may not have happened"
  altrimenti: store.delete_session()                      # nessuna rete; anche una sessione non valida
  forget_client_secret: store.delete_client_secret()
```

CLI: ogni comando di `auth` gira in `auth_errors(state)`. Per `AuthenticationError` il messaggio
aggiunge `Run 'pynteracta-dtm auth login'.` (non in `auth login`), con le opzioni che servono a
ritrovare la stessa configurazione (`login_command`, seconda revisione): `--config-file` se il
file è diverso da quello che si userebbe senza l'opzione; `--profile <nome>` se, senza l'opzione,
il profilo sarebbe un altro (`PYNTERACTA_DTM_PROFILE`, poi `current_profile`); le opzioni del
profilo date sulla riga di comando. I valori sono tra apici quando serve. `status` usa `config_errors()` solo per la risoluzione del profilo: il resto dei problemi
finisce nel risultato, non nel codice di uscita. Con `--check` il codice viene da `CheckResult`.

## Interfaccia

Comandi, con aiuto in inglese:

| Comando | Opzioni | Uscita |
|---|---|---|
| `auth login` | `--client-file PATH`, `--replace-client-secret`, `--no-browser`, `--timeout SECONDS` (predefinito 300; con `--no-browser` errore d'uso, uscita 2) | `Signed in as <account> on profile '<p>' (keychain: pynteracta-dtm / google-session:<p>).` oppure `(file: <path>)`; con il browser che non si apre, `Open this URL in a browser: …` su stderr |
| `auth status` | `--check` | table: righe Profile, Store, Location, Session, Account, Signed in at, Problem, Check; json: i campi di `SessionInfo`, con `check` `null` senza `--check` |
| `auth logout` | `--revoke`, `--forget-client-secret` | `Signed out of profile '<p>'.` / `No session for profile '<p>'.`, più `Session revoked at Google.` e `Client secret removed.` quando serve |

Il login senza browser stampa su stderr le istruzioni e l'indirizzo di consenso, poi legge
l'indirizzo di ritorno con `typer.prompt("Paste the URL of the page Google redirected to",
hide_input=True)`. Il secret si chiede con `typer.prompt("Client secret", hide_input=True)`, solo
quando la libreria chiama `ask_client_secret`. Le domande vanno su stderr, così lo stdout resta
per i dati.

L'aiuto di `--revoke` dice che la revoca fa decadere le sessioni dello stesso account con lo
stesso client OAuth, anche quelle di `pynteracta`.

`--log-level`: enum `debug`, `info`, `warning`, `error`, `critical` (minuscole come `--output`);
un valore diverso è un errore d'uso, codice 2.

Interfaccia pubblica nuova, nella pagina di riferimento API:

- `pynteracta_dtm.auth.__all__`: le costanti, i tipi e le funzioni della tabella dei file;
- `pynteracta_dtm.logging.configure_logging`, `LOG_LEVELS`;
- `pynteracta_dtm.exceptions.AuthenticationError`, `BigQueryError`.

## Configurazione

| Variabile | Uso | Predefinito |
|---|---|---|
| `PYNTERACTA_DTM_LOG_LEVEL` | livello dei log della CLI; `--log-level` vince | `warning` |
| `DTM_IT_PROFILE`, `DTM_IT_PROJECT`, `DTM_IT_READ_DATASET`, `DTM_IT_CLIENT_ID` | solo per i test di integrazione: profilo con la sessione già aperta e i suoi valori. Non hanno il prefisso `PYNTERACTA_DTM_`, che la fixture `_isolated_config` toglie dall'ambiente | nessuno: senza, il test salta |

Nessun campo nuovo nel profilo. Il progetto non ha un file di esempio dell'ambiente: le variabili
stanno nelle pagine "Configuration" e "Authentication" e in `CONTRIBUTING.md`.

## Sicurezza e dati personali

- **RNF-001**:
  - i tipi pubblici escludono token, secret, email e indirizzo di consenso dal `repr`;
  - i messaggi delle eccezioni tradotte da `pynteracta` e da `google-api-core` si costruiscono
    da testi fissi più nomi di progetto, dataset, profilo e percorso. Il messaggio originale si
    riusa solo per gli errori di `pynteracta`, che già garantiscono di non contenere segreti;
  - ogni `raise … from None` interrompe la catena, così l'eccezione originale non trascina
    corpi o URL con codici;
  - l'indirizzo incollato non è mai registrato né restituito.
- **RNF-002**:
  - `open_store` rifiuta i permessi più larghi di `0700` (cartella) e `0600` (file), e un
    proprietario diverso da `os.getuid()`, prima di aprire il file; non chiama mai `chmod` su
    ciò che esiste;
  - la cartella si crea con `os.mkdir(mode=0o700)` sotto un `umask` impostato a `0o077` per la
    durata della chiamata, poi si ricontrolla;
  - il file si scrive con `tempfile.mkstemp` (che crea con `0600`) nella stessa cartella, poi
    `os.fsync` e `os.replace`;
  - su Windows, `FileStore` solleva `ConfigurationError`;
  - con `keychain`, `open_service_keychain` di `pynteracta` rifiuta i backend in chiaro e non si
    ripiega mai sul file.
- **Nessun ripiego su altre credenziali**: `bigquery.Client` riceve sempre `credentials=` e
  `project=` espliciti. `google.auth.default()` non si chiama mai; un test lo sostituisce con
  una funzione che fallisce.
- **RNF-007**: gli eventi di log di questo pacchetto (`auth.login_succeeded`,
  `auth.session_saved`, `auth.session_removed`, `auth.probe_failed`) portano nome del profilo,
  tipo di custodia ed esito; mai email, percorsi con dati personali, token o indirizzi.
- **RNF-009**: tutti i test nuovi stanno sotto la guardia di rete. `respx` intercetta `httpx`
  prima dei socket, e la prova su BigQuery è sostituita nei test.
- **RNF-003**: fixture, documentazione ed esempi usano `example-project`, `example_read`,
  `example-client.apps.googleusercontent.com`, `user@example.com`.

## Test di caratterizzazione

| Codice esistente | Comportamento da fissare | Test previsto |
|---|---|---|
| `cli/__init__.py`, callback radice | `--version`, `--help`, aiuto senza argomenti con uscita 0, errori d'uso con 2, opzioni globali dei campi | nessuno nuovo: `test_cli.py` (01-C01…01-C03) e `test_cli_config.py` (02-C01…02-C13) li fissano già e restano verdi dopo `--log-level` e il gruppo `auth` |
| `cli/_common.py` | `config_errors()` → 3; uscita JSON e tabella | coperti da `test_cli_config.py`; restano verdi |
| `test_config_isolation.py` (02-C15) | i comandi `config` non aprono la rete e non toccano il portachiavi | **modificato, su scelta del maintainer**: si tolgono il controllo su `sys.modules` e quello statico sugli import di `src/`, che i moduli nuovi rendono falsi senza che il criterio lo sia. Al loro posto: tutti i comandi `config` girano con un backend `keyring` che registra ogni accesso, e la lista degli accessi deve restare vuota; la guardia di rete resta. Il criterio 02-C15 non cambia |

## Strategia di test

I test della CLI usano `CliRunner` con stdout e stderr separati e un `config.toml` in `tmp_path`.
La sessione nel portachiavi passa dalla fixture `memory_keychain`, quella su file da una
`session_dir` in `tmp_path`. Google è simulato con `respx` sugli endpoint di token, userinfo e
revoca. Il consenso è simulato in due modi:

- per il browser, sostituendo l'apertura del browser con una funzione che chiama l'indirizzo di
  ritorno del `LoopbackReceiver` (loopback, ammesso dalla guardia) con `code` e `state`;
- per il login senza browser, con l'indirizzo incollato.

| Criterio | Test previsto | Tipo |
|---|---|---|
| 03-C01 | login dal browser simulato: l'indirizzo aperto contiene `scope=https%3A%2F%2Fwww.googleapis.com%2Fauth%2Fbigquery+email` nell'ordine; dopo, `memory_keychain` ha la voce `google-session:example` nel servizio `pynteracta-dtm` con refresh token ed email; stdout nomina account e profilo; uscita 0. Stessa cosa con `auth.login()` dalla libreria | unitario |
| 03-C02 | `--client-file` con un JSON `installed` → secret custodito e usato nella richiesta al token endpoint (corpo ispezionato con `respx`); file con un altro `client_id` → 3 e nessuna apertura del browser; senza file né secret → prompt (input fornito al runner, non ripetuto nell'uscita); con secret custodito → nessun prompt; `--replace-client-secret` → prompt e secret sostituito | unitario |
| 03-C03 | parametrizzato su `scope` della risposta: solo `bigquery`, solo `email`, assente → 4 e custodia vuota; `userinfo.email openid bigquery` in ordine diverso → 0 | unitario |
| 03-C04 | `bigquery_probe` solleva `Forbidden`, `NotFound`, `ConnectionError` → 5, nulla custodito, stderr con `example-project` ed `example_read`. Un test a parte sostituisce solo `bigquery.Client.get_dataset` (la libreria usa `requests`, che `respx` non intercetta) e controlla che riceva il dataset del profilo, con un client del progetto del profilo e credenziali che portano l'access token dello scambio | unitario |
| 03-C05 | parametrizzato sui tre campi mancanti: uscita 3, stderr con il nome del campo; `webbrowser.open`, `LoopbackReceiver` e `respx` non sono mai chiamati | unitario |
| 03-C06 | sessione A custodita (portachiavi e file); login fallito nei passi consenso negato, scope, prova, secret rifiutato (`invalid_client`), `KeyboardInterrupt` durante l'attesa → sessione A identica (contenuto della voce, byte del file); login riuscito → sessione B | unitario |
| 03-C07 | `--no-browser` con input simulato: stdout/stderr contiene l'indirizzo di consenso; indirizzo valido → 0 con entrambe le custodie; `state` diverso, porta diversa, `error=access_denied`, testo qualunque → 4, nessuna richiesta a `respx`, custodia invariata, il testo incollato non compare nell'uscita | unitario |
| 03-C08 | `session_dir` assente → dopo il login `stat` dà `0o700` per la cartella e `0o600` per il file; JSON con `format`, `client_id`, `client_secret`, `session`; scrittura atomica: con `os.replace` che fallisce, il file precedente è intatto e non resta un temporaneo | unitario |
| 03-C09 | parametrizzato: cartella `0o750`, `0o701`, file `0o644`, `0o640`, proprietario diverso (`os.getuid` sostituito), `session_dir` che è un file, piattaforma `win32` → `login`, `logout`, `status --check` e `auth.credentials()` danno 3 (o `ConfigurationError`) con percorso, permessi trovati e attesi; permessi e contenuto invariati; `status` senza `--check` mostra il problema ed esce con 0 | unitario |
| 03-C10 | parametrizzato su `keyring.set_keyring(keyring.backends.fail.Keyring())` e su un backend di un modulo non accettato (classe di prova definita nel test) → `auth login` esce con 3, stderr con il suggerimento sulla custodia su file; nessun file creato sotto `HOME` né sotto una `session_dir` | unitario |
| 03-C11 | `status` con sessione, senza sessione, con portachiavi rifiutato, con file a permessi sbagliati: righe attese, uscita 0, `respx` mai chiamato; `--output json` → `json.loads` riesce, chiavi `profile`, `store`, `location`, `session`, `account`, `login_at`, `problem`, `check` | unitario |
| 03-C12 | `status --check`: rinnovo 200 + prova riuscita → 0, `check.ok` vero; `invalid_grant` → 4; sessione assente → 4; prova `Forbidden` → 5; `httpx.ConnectError` sul token endpoint → 5; esito in tabella e JSON | unitario |
| 03-C13 | `logout` → voce tolta, secret presente, `respx` mai chiamato; `--forget-client-secret` → anche il secret, che nel portachiavi resta se un altro profilo usa lo stesso client; `--revoke` → richiesta alla revoca e voce tolta; revoca con 500 o `ConnectError` → voce tolta, uscita 5; senza sessione → 0; la sessione del profilo `other` resta. Per keychain e file | unitario |
| 03-C14 | `auth.credentials()` e `auth.bigquery_client()` con `invalid_grant` al primo `refresh` → `AuthenticationError`; senza sessione → `AuthenticationError` senza richieste; `google.auth.default` sostituito da una funzione che fallisce e mai chiamato; refresh token ruotato → salvato (keychain e file). Un comando che usa la sessione (`status --check`) → 4 con `pynteracta-dtm auth login`, e con `--profile other` quando `other` non è il profilo corrente | unitario |
| 03-C15 | scenari: login riuscito, login fallito per scope, per prova, per indirizzo incollato sbagliato, `status --check` rifiutato, `logout --revoke` fallito. Valori riconoscibili (`RT-SECRET-…`, `AT-SECRET-…`, `CODE-SECRET-…`, `CS-SECRET-…`, `state` e verificatore intercettati e raccolti) cercati in stdout, stderr, log catturati (`structlog.testing.capture_logs` e `caplog`), `str()` e `repr()` delle eccezioni; l'email solo nello stdout di login e stato | unitario |
| 03-C16 | `auth status --output json --log-level debug`: stdout è JSON valido, gli eventi di log stanno in stderr; senza opzione nessun evento `info` in stderr; `PYNTERACTA_DTM_LOG_LEVEL=info` → eventi `info`; opzione e variabile insieme → vince l'opzione; `--log-level verbose` → 2; variabile `verbose` → 3; in un sottoprocesso `python -I -c "import pynteracta_dtm.auth, structlog; print(structlog.is_configured())"` → `False` | unitario |
| 03-C17 | `auth.__all__` contiene i nomi del piano; con `capsys` le funzioni (login simulato, avvio e conclusione del login senza browser, stato, logout, credenziali) non scrivono su stdout; `sys.stdin` sostituito con uno che fallisce se letto; le eccezioni sollevate sono sottoclassi di `DtmError` | unitario |
| 03-C18 | la build del sito produce `authentication/index.html` e `api/auth/index.html`; la pagina API contiene `login`, `session_status`, `bigquery_client`, `AuthenticationError`; i blocchi di codice di `docs/authentication.md` usano solo valori `example`; README e `docs/index.md` citano `auth login` | unitario |
| 03-C19 | tutti i test sopra girano sotto la guardia di rete. Un test esegue `auth login`, `status --check` e `logout --revoke` simulati e controlla che `respx` abbia ricevuto solo chiamate a domini Google simulati e che nessun `NetworkAccessBlocked` sia stato sollevato; un test controlla che senza simulazione `status --check` fallisca con `NetworkAccessBlocked` (la guardia copre anche `requests`, usato da `google-cloud-bigquery`) | unitario |
| verifica manuale | i quattro punti della spec; il test `tests/integration/test_auth_live.py` (`status --check` sul profilo `DTM_IT_PROFILE` con sessione già aperta) ne automatizza la parte ripetibile | integrazione / manuale |

## Scelte tecniche

| Scelta | Alternative scartate | Motivo |
|---|---|---|
| Credenziali `google-auth` senza refresh token, con `refresh_handler` che rinnova attraverso `pynteracta` | rinnovo di `google-auth` con refresh token, id e secret | scelta del maintainer: il refresh token non entra in un'altra libreria; il rinnovo passa dal trasporto di `pynteracta` (log senza corpi); un refresh token ruotato è salvato; il rifiuto di Google diventa direttamente `AuthenticationError` |
| Custodia dietro un protocollo privato con due realizzazioni | un `if` sulla custodia in ogni funzione | login, stato, logout e rinnovo sono uguali per le due custodie; i test parametrizzano sulla custodia |
| Portachiavi tramite le funzioni pubbliche di `pynteracta` (`save_session`, `renew_session`, `revoke_session`…) | voci scritte da sé con `keyring` | RNF-012: un solo codice per il formato della sessione e per i portachiavi accettati |
| Custodia su file scritta da sé, con le funzioni di base di `pynteracta` per rinnovo e revoca | custodia su file in `pynteracta` | la spec 19 la lascia esplicitamente qui |
| La libreria chiede il secret tramite una funzione passata da chi chiama (`ask_client_secret`) | la libreria legge lo standard input; il secret come argomento obbligatorio | 03-C17 vieta stdin nella libreria; la funzione si chiama solo quando il secret serve davvero |
| Errori di `pynteracta` e di `google-api-core` tradotti in tre eccezioni del pacchetto | far risalire le eccezioni originali | chi usa la libreria cattura `DtmError`; la CLI sceglie il codice per tipo; i messaggi si controllano in un punto (RNF-001) |
| Import normali in cima ai moduli; 02-C15 provato con un backend del portachiavi che registra gli accessi | import pigri nella CLI | scelta del maintainer: codice più semplice; l'avvio della CLI carica `google-cloud-bigquery` (costo accettato) |
| `respx` per gli endpoint OAuth, sostituzione di `Client.get_dataset` per la prova | finti scritti a mano per le funzioni di `pynteracta` | scelta del maintainer: i test provano le richieste vere verso Google (scope, corpi), come fa `pynteracta`. `google-cloud-bigquery` usa `requests`, che `respx` non intercetta |
| `structlog` con `PrintLoggerFactory(sys.stderr)` e `make_filtering_bound_logger`, più `logging.basicConfig(stream=sys.stderr)` per le librerie di Google | solo `structlog` | `google-api-core` e `urllib3` scrivono con `logging`: senza configurazione non vanno su stdout, ma un livello coerente evita sorprese a `DEBUG` |
| Livello di log non valido: enum di Typer per l'opzione (2), controllo a mano della variabile (3) | testo convalidato a mano anche per l'opzione | come `--output`; la variabile è configurazione, quindi 3 come le altre `PYNTERACTA_DTM_*` |
| Variabili dei test di integrazione `DTM_IT_*` | `PYNTERACTA_DTM_IT_*` | la fixture `_isolated_config` toglie dall'ambiente ogni `PYNTERACTA_DTM_*`, anche nei test di integrazione |
| Il file della sessione ha un campo `format` | nessuna versione | un cambio futuro del formato si riconosce senza indovinare |

## Rischi

- **`refresh_handler` di `google-auth` vuole un `expiry` naive in UTC** e lo usa solo quando
  `refresh_token` è `None`; il comportamento può cambiare tra versioni. Mitigazione: versione
  minima fissata a quella risolta, un test su `Credentials.refresh()` con il gestore, scadenza
  anticipata di 60 secondi.
- **Tipi di `google-cloud-bigquery` incompleti per `ty`**. Mitigazione: le chiamate a BigQuery
  stanno in poche funzioni di `auth.py` con annotazioni esplicite; se `ty` segnala tipi mancanti
  dalla libreria esterna, si valuta un `cast` locale, mai un allentamento delle regole (RNF-010).
- **Avvio della CLI più lento** per l'import di `google-cloud-bigquery` anche nei comandi
  `config`. Accettato con la scelta degli import normali; se diventa un problema, una spec
  futura può rendere pigri gli import.
- **La guardia di rete e `requests`**: `google-cloud-bigquery` apre connessioni con `urllib3`,
  che passa da `socket.create_connection` → `getaddrinfo`, intercettato dalla guardia. 03-C19 lo
  verifica.
- **Il consenso simulato con il `LoopbackReceiver` vero** dipende da un socket locale: possibili
  test lenti o instabili. Mitigazione: tempo massimo breve nei test e una richiesta al ritorno
  fatta subito, come nei test di `pynteracta`.
- **Due processi che rinnovano insieme sulla custodia su file**: ultima scrittura vince,
  accettato dalla spec; la scrittura atomica evita file rotti.
- **Il portachiavi di sistema durante i test**: un test che dimentica la fixture scriverebbe nel
  portachiavi vero. Mitigazione: una fixture autouse in `tests/unit/conftest.py` imposta un
  backend `keyring` che fallisce su ogni accesso, salvo dove `memory_keychain` lo sostituisce.
