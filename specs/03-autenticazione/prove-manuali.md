# 03 – Prove manuali dell'autenticazione

Guida passo per passo al task T14 (punti 1–4 della sezione "Verifica manuale" della spec). I test
automatici simulano browser, Google, BigQuery e portachiavi; queste prove usano invece il client
"Desktop" dell'ente, il datamart reale e il portachiavi del sistema.

I valori tra `< >` vanno sostituiti con quelli dell'ente e non vanno scritti in questo file né in
nessun altro del repository (RNF-003). Gli esiti si riportano in `tasks.md` (T14) e nella sezione
"Verifica manuale" della spec, senza token, codici, secret né email.

## Preparazione (macOS)

Dalla cartella del repository, sul branch della spec:

```bash
uv run pynteracta-dtm config add-profile <profilo>
uv run pynteracta-dtm --profile <profilo> config set project <id-progetto>
uv run pynteracta-dtm --profile <profilo> config set read_dataset <dataset-di-lettura>
uv run pynteracta-dtm --profile <profilo> config set google_client_id <id-client>.apps.googleusercontent.com
```

### Dove trovare il `google_client_id`

È l'id del client OAuth "Desktop" dell'ente: non è un segreto (il client secret sì) e finisce in
`.apps.googleusercontent.com`. Basta una delle tre fonti:

1. il profilo di `pynteracta`, se lì si fa già il login Google: la chiave ha lo stesso nome e
   `pynteracta-dtm` può usare lo stesso client;

   ```bash
   pynteracta --profile <profilo-pynteracta> config get google_client_id
   ```

2. il file JSON del client, lo stesso da passare a `--client-file` (campo `client_id` della
   sezione `installed`);

   ```bash
   python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["installed"]["client_id"])' <percorso del JSON del client>
   ```

3. la console di Google Cloud, nel progetto in cui l'ente ha creato il client (non per forza
   quello del datamart): "API e servizi" → "Credenziali" → sezione "ID client OAuth 2.0", client
   di tipo "App desktop", colonna "ID client". Da lì si scarica anche il JSON per
   `--client-file`.

Senza accesso alla console, file e id li fornisce chi gestisce il client per l'ente. Il login
controlla che l'id del file passato con `--client-file` coincida con quello del profilo; se no,
si ferma con un errore di configurazione prima di aprire il browser.

## 1. macOS, sessione nel portachiavi

1. Login dal browser con il file del client:

   ```bash
   uv run pynteracta-dtm --profile <profilo> auth login --client-file <percorso del JSON del client>
   ```

   Atteso: si apre il browser; dopo il consenso, "Signed in as … on profile '<profilo>'
   (keychain: pynteracta-dtm / google-session:<profilo>)".

2. Stato senza rete:

   ```bash
   uv run pynteracta-dtm --profile <profilo> auth status
   ```

   Atteso: sessione "yes", account e data del login, uscita 0.

3. Stato con controllo:

   ```bash
   uv run pynteracta-dtm --profile <profilo> auth status --check; echo "uscita: $?"
   ```

   Atteso: "Check" a "ok", uscita 0. Con `--log-level debug` prima di `--profile` si vedono i
   log su stderr, che non devono contenere token, secret né email.

4. In "Accesso Portachiavi", cercando `pynteracta-dtm`, ci sono due voci:
   `google-session:<profilo>` e quella del client secret.

5. Secondo login:

   ```bash
   uv run pynteracta-dtm --profile <profilo> auth login
   ```

   Atteso: il client secret non viene chiesto, perché è già custodito.

6. Chiusura senza revoca:

   ```bash
   uv run pynteracta-dtm --profile <profilo> auth logout
   uv run pynteracta-dtm --profile <profilo> auth status
   ```

   Atteso: "Signed out of profile '<profilo>'.", senza uso della rete; lo stato mostra sessione
   "no".

7. `pynteracta` non toccato:

   ```bash
   pynteracta --profile <profilo-pynteracta> auth status --check; echo "uscita: $?"
   ```

   Atteso: il controllo riesce ancora. Non provare qui `--revoke`, che farebbe decadere anche la
   sessione di `pynteracta` con lo stesso client e account.

8. Test di integrazione, dal repository e con la sessione nel portachiavi (rifare il login del
   passo 1 se il passo 6 l'ha chiusa):

   ```bash
   DTM_IT_PROFILE=<profilo> DTM_IT_PROJECT=<id-progetto> DTM_IT_READ_DATASET=<dataset-di-lettura> \
     DTM_IT_CLIENT_ID=<id-client>.apps.googleusercontent.com uv run pytest -m integration -v
   ```

   Atteso: `1 passed`. Il test ricostruisce il profilo senza `session_store`, quindi legge solo
   la sessione nel portachiavi.

## 2. Linux (server), sessione su file

1. Copia sul server. Se il branch non è sul remoto, si costruisce il pacchetto sul Mac:

   ```bash
   uv build
   scp dist/pynteracta_dtm-*.whl <utente>@<server>:/tmp/
   ```

   e sul server:

   ```bash
   uv tool install /tmp/pynteracta_dtm-*.whl
   ```

   Il comando finisce in `~/.local/bin`, che in una sessione SSH non interattiva può mancare dal
   `PATH`: in quel caso si usa `~/.local/bin/pynteracta-dtm`, oppure si aggiunge la cartella al
   `PATH` con `uv tool update-shell`.

2. Profilo su file, con gli stessi `config set` della preparazione e in più:

   ```bash
   pynteracta-dtm --profile <profilo> config set session_store file
   pynteracta-dtm --profile <profilo> config set session_dir ~/.local/state/pynteracta-dtm
   ```

3. Login senza browser:

   ```bash
   pynteracta-dtm --profile <profilo> auth login --no-browser --client-file <percorso del JSON del client>
   ```

   Aprire l'indirizzo stampato nel browser del Mac e dare il consenso. Il browser non riesce a
   caricare una pagina su `127.0.0.1`: è previsto. Copiare l'indirizzo dalla barra e incollarlo
   nel prompt, che non lo mostra. Atteso: "Signed in as … (file: …/<profilo>.json)".

4. Permessi:

   ```bash
   ls -ld ~/.local/state/pynteracta-dtm ~/.local/state/pynteracta-dtm/<profilo>.json
   ```

   Atteso: `drwx------` per la cartella, `-rw-------` per il file.

5. Rifiuto con permessi più larghi:

   ```bash
   chmod 0644 ~/.local/state/pynteracta-dtm/<profilo>.json
   pynteracta-dtm --profile <profilo> auth status; echo "uscita: $?"
   pynteracta-dtm --profile <profilo> auth status --check; echo "uscita: $?"
   chmod 0600 ~/.local/state/pynteracta-dtm/<profilo>.json
   ```

   Atteso: `status` esce con 0 e il campo "Problem" nomina il file, "0644" ed "expected 0600";
   `status --check` esce con 3 con lo stesso messaggio.

6. Controllo da un timer (esempio con systemd utente; va bene anche cron).
   `~/.config/systemd/user/dtm-check.service`:

   ```ini
   [Service]
   Type=oneshot
   ExecStart=%h/.local/bin/pynteracta-dtm --profile <profilo> auth status --check
   ```

   `~/.config/systemd/user/dtm-check.timer`:

   ```ini
   [Timer]
   OnCalendar=hourly

   [Install]
   WantedBy=timers.target
   ```

   ```bash
   systemctl --user daemon-reload && systemctl --user start dtm-check.service
   systemctl --user status dtm-check.service
   systemctl --user enable --now dtm-check.timer
   ```

   Atteso: `status=0/SUCCESS`. Il timer serve anche alla prova 4.

7. Il test di integrazione non si lancia sul server: il wheel non contiene i test né `pytest`, e
   il test cerca la sessione nel portachiavi. Si lancia sul Mac (prova 1, passo 8). Sul server la
   stessa verifica la fa il comando del passo 6:

   ```bash
   ~/.local/bin/pynteracta-dtm --profile <profilo> auth status --check; echo "uscita: $?"
   ```

## 3. Account senza accesso al progetto

Sul Mac, con il profilo della prova 1, rifare il login scegliendo nella pagina di Google un
account fuori dal gruppo che ha accesso al datamart (per esempio uno personale):

```bash
uv run pynteracta-dtm --profile <profilo> auth login; echo "uscita: $?"
uv run pynteracta-dtm --profile <profilo> auth status
```

Atteso: uscita 5 con "BigQuery denied access to the dataset '…' of project '…'"; lo stato mostra
la sessione di prima (account e data invariati), oppure "no" se c'era stato un logout.

## 4. Durata della sessione

Almeno 24 ore dopo il login:

```bash
uv run pynteracta-dtm --profile <profilo> auth status --check; echo "uscita: $?"
```

Sul server, gli esiti del timer:

```bash
journalctl --user -u dtm-check.service --since "-26h"
```

Se l'ente impone una riautenticazione periodica, ripetere il controllo dopo quel periodo. Atteso:
uscita 4 con "Run 'pynteracta-dtm --profile <profilo> auth login'". L'esito risponde alla
questione aperta del PRD sulla durata delle sessioni.

## Pulizia

```bash
uv run pynteracta-dtm --profile <profilo> auth logout --forget-client-secret
systemctl --user disable --now dtm-check.timer
```

Usare `--revoke` solo se la sessione di `pynteracta` con lo stesso client e account può decadere.
