# Autenticazione { #authentication }

`pynteracta-dtm` raggiunge BigQuery con l'account Google della persona che accede, attraverso
l'OAuth client del proprio ente. L'accesso al datamart viene dal gruppo Google che Interacta ha
assegnato all'ente: lo strumento non usa service account, credenziali di `gcloud` né le
credenziali predefinite dell'ambiente.

Ogni [profilo](configuration.md) ha la propria sessione. Basta accedere una volta: la sessione
viene conservata e rinnovata da sola finché non è revocata o non scade.

## Perché serve un OAuth client { #why-an-oauth-client-is-needed }

In un accesso OAuth Google vuole sempre sapere quale applicazione chiede l'accesso, non solo quale
persona. L'applicazione è identificata da un OAuth client: `google_client_id` ne è il nome
pubblico, il client secret la password.

- **All'accesso**, l'indirizzo di consenso porta con sé il client id. Google mostra la pagina di
  consenso di quel client, con il nome del proprio ente, e applica le regole che l'amministratore
  di Google Workspace ha fissato per quel client: se è attendibile e quali scope può chiedere.
- **Quando si scambia il codice di autorizzazione**, lo strumento presenta client id e client
  secret per ottenere i token.
- **A ogni rinnovo**, la sessione appartiene al client che l'ha ottenuta: per rinnovarla servono lo
  stesso client id e lo stesso client secret, altrimenti Google rifiuta. Per questo una sessione
  salvata funziona solo con il suo client, e per questo l'accesso controlla che il file indicato
  con `--client-file` appartenga al client del profilo.

`pynteracta-dtm` è un progetto non ufficiale e non ha un OAuth client proprio da distribuire. Ogni
ente usa il proprio, creato nel proprio progetto Google Cloud e approvato dal proprio
amministratore. Il client id non è un segreto e sta nel profilo; il client secret si conserva solo
nel portachiavi di sistema o nel file di sessione con permessi riservati al proprietario. Lo stesso
client si può condividere con `pynteracta`, così un solo client approvato dall'ente serve entrambi
gli strumenti.

Non c'è alcun ripiego sulle credenziali di `gcloud` o sulle credenziali predefinite dell'ambiente:
la sessione è sempre quella della persona che ha eseguito l'accesso, attraverso il client
dell'ente.

## Prima di iniziare { #before-you-start }

Nel profilo servono:

- `google_client_id`: l'id dell'OAuth client di tipo "Desktop" del proprio ente;
- `project` e `read_dataset`: l'accesso controlla che il proprio account possa leggere quel
  dataset.

```bash
pynteracta-dtm config set google_client_id 000000000000-example.apps.googleusercontent.com
pynteracta-dtm config set project example-project
pynteracta-dtm config set read_dataset example_read
```

Serve anche il **client secret** dello stesso OAuth client. Non va mai nel file di configurazione.
Al primo accesso lo si fornisce in uno di due modi:

- `--client-file PATH`: il file JSON del client, così come scaricato dalla console di Google Cloud.
  Il suo client id deve coincidere con `google_client_id`, altrimenti l'accesso si ferma prima di
  aprire il browser;
- digitato al prompt nascosto che compare quando non c'è un secret salvato e non è indicato alcun
  file.

Il secret viene salvato accanto alla sessione e riusato agli accessi successivi.
`--replace-client-secret` lo richiede di nuovo, per esempio dopo una rotazione.

## Scope { #scopes }

L'accesso chiede a Google due scope, e fallisce se uno dei due non viene concesso:

| Scope | Perché |
|---|---|
| `https://www.googleapis.com/auth/bigquery` | lo scope più ristretto che permette di leggere il datamart e di pubblicare viste nel proprio dataset personalizzato, con [`views deploy`](../usage/views.md#deploy-the-files). Lo scope di sola lettura non permette di eseguire query |
| `email` | per mostrare a quale account appartiene la sessione |

## Accesso con il browser { #signing-in-with-a-browser }

```bash
pynteracta-dtm auth login
```

Il comando apre il browser sulla pagina di consenso di Google; se il browser non si apre, stampa
l'indirizzo sullo standard error. Dopo il consenso:

1. controlla che entrambi gli scope siano stati concessi;
2. legge i metadati del dataset di lettura del profilo, per controllare che il proprio account
   raggiunga il datamart;
3. solo a quel punto salva la sessione, sostituendo quella eventualmente presente, e stampa
   l'account e il profilo.

Se un passo fallisce, non si salva nulla e la sessione precedente, se c'è, resta com'era. Il
comando attende il consenso per 300 secondi; `--timeout SECONDS` cambia l'attesa. L'opzione non si
applica a `--no-browser`, che attende che si incolli l'indirizzo.

Per un profilo diverso da quello corrente:

```bash
pynteracta-dtm --profile example auth login --client-file ~/Downloads/example-client.json
```

## Accesso senza browser { #signing-in-without-a-browser }

Su un server, o su una macchina raggiunta via SSH, si usa `--no-browser`:

```bash
pynteracta-dtm --profile example auth login --no-browser
```

1. Il comando stampa l'indirizzo di consenso. Lo si apre in un browser su un'altra macchina e si dà
   il consenso.
2. Il browser poi non riesce a caricare una pagina su `127.0.0.1`: è previsto.
3. Si copia l'indirizzo completo di quella pagina dalla barra degli indirizzi e lo si incolla al
   prompt, che non lo mostra.

Un indirizzo che non appartiene a questo accesso viene rifiutato, senza contattare Google.
L'opzione funziona con entrambi i session store.

## Dove si conserva la sessione { #where-the-session-is-kept }

### Portachiavi di sistema (predefinito) { #system-keychain-default }

Con `session_store = "keychain"` la sessione sta nel portachiavi di sistema (Portachiavi di macOS,
Windows Credential Locker, Secret Service su Linux), nel servizio `pynteracta-dtm`, voce
`google-session:<profile>`. Il client secret sta nello stesso servizio.

Se non è disponibile un portachiavi utilizzabile, o l'unico disponibile tiene i segreti in chiaro
in un file, il comando fallisce con un errore di configurazione: non c'è un ripiego silenzioso su
file.

### File con permessi riservati al proprietario { #file-with-owner-only-permissions }

Su un server senza portachiavi, il file si chiede in modo esplicito nel profilo:

```bash
pynteracta-dtm --profile example config set session_store file
pynteracta-dtm --profile example config set session_dir ~/.local/state/pynteracta-dtm
```

La sessione sta allora in `<session_dir>/<profile>.json`, insieme a client id e client secret.

- L'accesso crea `session_dir` con permessi `0700` e scrive il file con permessi `0600`, in modo
  atomico.
- Prima di ogni lettura o scrittura lo strumento controlla permessi e proprietario. Se la cartella
  è aperta a qualcuno oltre al proprietario, se il file permette più della lettura e scrittura da
  parte del proprietario, o se uno dei due appartiene a un altro utente, il comando si ferma con un
  errore di configurazione che nomina il percorso, i permessi trovati e quelli attesi. Non legge il
  file e non corregge da sé i permessi.
- Il session store su file non è disponibile su Windows.

## Controllare la sessione { #checking-the-session }

```bash
pynteracta-dtm auth status
```

mostra, senza usare la rete, il profilo, il session store e la sua posizione, se esiste una
sessione, l'account e quando è stato eseguito l'accesso. Segnala anche quando il portachiavi non si
può leggere o il file di sessione ha permessi sbagliati, e quando la sessione salvata c'è ma non si
può leggere, per cui occorre accedere di nuovo. Esce sempre con 0: descrive, non giudica.

```bash
pynteracta-dtm auth status --check
```

rinnova inoltre la sessione con Google e legge di nuovo il dataset di lettura. Esce con 0 quando
entrambe le cose funzionano, con 4 quando la sessione manca o Google la rifiuta, con 5 quando
BigQuery nega l'accesso o la rete non risponde. Va messo all'inizio dei job pianificati. A terminale,
una riga mostra l'[avanzamento](configuration.md#progress) durante l'attesa.

Con `--output json`, prima o dopo il comando, lo stato è un documento JSON:

```json
{
  "profile": "example",
  "store": "keychain",
  "location": "pynteracta-dtm / google-session:example",
  "session": true,
  "account": "user@example.com",
  "login_at": "2026-01-01T09:00:00+00:00",
  "problem": null,
  "check": {"ok": true, "error": null, "message": null}
}
```

`check` è `null` senza `--check`; `session` è `null` quando non si riesce a leggere il session
store, e allora `problem` dice perché.

## Sessioni scadute o revocate { #expired-or-revoked-sessions }

I comandi ottengono dalla sessione un access token nuovo quando serve. Se la sessione manca, o
Google la rifiuta (revocata, scaduta, password cambiata, nuova autenticazione periodica richiesta
dal proprio ente), il comando lo dice, suggerisce il comando di accesso (con `--profile` quando il
profilo non è quello corrente) ed esce con 4. Si accede di nuovo:

```bash
pynteracta-dtm --profile example auth login
```

## Uscire { #signing-out }

```bash
pynteracta-dtm auth logout
```

rimuove la sessione del profilo da dove è conservata, senza usare la rete. Il client secret resta,
così l'accesso successivo non lo chiede; `--forget-client-secret` rimuove anche quello.
Nel portachiavi il secret si salva una volta per ogni OAuth client, quindi i profili con lo stesso
`google_client_id` lo condividono: se un altro profilo usa lo stesso client con il portachiavi, il
secret resta e il comando nomina quel profilo.
Viene rimossa anche una sessione che `auth status` riporta come non valida. Senza sessione,
`logout` lo dice ed esce con 0.

```bash
pynteracta-dtm auth logout --revoke
```

revoca inoltre la sessione presso Google. La sessione viene rimossa anche se la revoca fallisce; in
quel caso il comando lo dice ed esce con 5.

!!! warning "La revoca chiude anche altre sessioni"

    La revoca ritira il consenso dato all'OAuth client. Si chiudono anche le sessioni dello stesso
    account con lo stesso OAuth client, comprese quelle di `pynteracta` e quelle su altre
    macchine. Senza `--revoke` si rimuove solo la sessione di questo profilo su questa macchina.

## Codici di uscita { #exit-codes }

Oltre ai [codici di uscita della configurazione](configuration.md#exit-codes):

| Codice | Significato |
|---|---|
| 4 | sessione mancante, scaduta o revocata; accesso non riuscito (consenso negato, indirizzo incollato sbagliato, tempo scaduto, scope non concessi, client rifiutato da Google) |
| 5 | errore di BigQuery (accesso negato, dataset non trovato) o errore di rete verso Google o BigQuery |

## Log { #logs }

I log vanno sullo standard error, dal livello `warning` in su; il livello si cambia con l'opzione
globale `--log-level` o con la variabile d'ambiente `PYNTERACTA_DTM_LOG_LEVEL`:

```bash
pynteracta-dtm --log-level debug auth status --check
```

Lo standard output è riservato ai dati: con `--output json` contiene solo il documento JSON. I log
contengono eventi, nomi di profili ed esiti; mai token, secret, codici, indirizzi di consenso o di
reindirizzamento, né indirizzi email.

## Da Python { #from-python }

Le stesse operazioni sono disponibili dalla libreria su un profilo risolto; si veda il
[riferimento dell'API di autenticazione](../api/auth.md). Le funzioni non leggono mai lo standard
input né scrivono sullo standard output: gli errori sono eccezioni derivate da `DtmError`.

```python
from pynteracta_dtm import auth
from pynteracta_dtm.config import resolve_profile
from pynteracta_dtm.exceptions import AuthenticationError

resolved = resolve_profile("example")
try:
    client = auth.bigquery_client(resolved)  # progetto del profilo, sessione del profilo
except AuthenticationError:
    print("Run 'pynteracta-dtm --profile example auth login'.")
```

| Eccezione | Quando |
|---|---|
| `ConfigurationError` | chiave del profilo mancante, portachiavi inutilizzabile, permessi del file sbagliati |
| `AuthenticationError` | sessione mancante o rifiutata, accesso non riuscito |
| `BigQueryError` | BigQuery ha negato l'accesso, errori di rete |
