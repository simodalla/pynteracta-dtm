# Piano 07 – Pubblicazione delle viste: `views deploy`

Stato: approvato
Spec: [spec.md](spec.md)

## Panoramica

Un modulo pubblico nuovo, `pynteracta_dtm.deploy`, è l'unico del pacchetto che scrive su BigQuery. Ha
due funzioni: `plan_views`, che fa il piano con sole letture, e `deploy_views`, che pubblica un piano.
La CLI mette in mezzo la conferma.

Le parti che `deploy` ha in comune con `views` (profilo e cartelle, oggetti pubblicati, prova a secco,
dipendenze) passano in un modulo privato `_views.py`. `views.py` resta in sola lettura e guadagna gli
avvisi sulle colonne, il rifiuto di quelle senza nome e il campo `edited` di `diff`.

Le scritture usano l'API delle tabelle con la libreria già presente: `create_table` per creare,
`update_table` per sostituire e contrassegnare. Nessun SQL di scrittura, nessuna dipendenza nuova.

Provato in locale con `google-cloud-bigquery` 3.47.1 e un trasporto finto, senza rete:

- con `retry=None` una risposta mancata dà una sola richiesta; il valore predefinito ritenta;
- `update_table` invia solo i campi nominati e, se la tabella letta ha l'`etag`, l'intestazione
  `If-Match`, con cui BigQuery rifiuta l'aggiornamento di una vista cambiata nel frattempo;
- `create_table` non sovrascrive: se l'oggetto esiste, BigQuery risponde `Conflict`.

Provato dal maintainer su BigQuery il 2026-12-17: `SELECT checked.f0_ FROM (SELECT COUNT(*) …) AS
checked` è rifiutata ("Name f0_ not found"). Una colonna senza nome si riconosce quindi come quelle
doppie, richiamandola per nome.

## Moduli e file

| File | Nuovo o modificato | Responsabilità |
|---|---|---|
| `src/pynteracta_dtm/_views.py` | nuovo, privato | parti comuni spostate da `views.py`: `Target`, `target()`, nomi e percorsi, oggetti pubblicati, prova a secco, lettura dei file, riferimenti, raggiungibilità, cicli, differenza unificata. Nuovi: contrassegno (`fingerprint`, `marker_state`), confronto delle colonne, colonne senza nome |
| `src/pynteracta_dtm/views.py` | modificato | `pull`, `check` e `diff` sulle parti comuni; avvisi sulle colonne in `check`; `ViewDiff.edited` |
| `src/pynteracta_dtm/deploy.py` | nuovo, pubblico | `plan_views()`, `deploy_views()`, `to_json()`; `DeployPlan`, `DeployReport`, `ViewDeploy`, `ColumnChanges`; `__all__` |
| `src/pynteracta_dtm/_bigquery.py` | modificato | `WRITE_TIMEOUT` e `write_failure(exc)`, che classifica l'errore di una scrittura. `READ_RETRY` resta per le sole letture |
| `src/pynteracta_dtm/exceptions.py` | modificato | `DeployOptionError`, `DeployPlanError`, `DeployStoppedError` e la sua derivata `UncertainWriteError` |
| `src/pynteracta_dtm/cli/_common.py` | modificato | `EXIT_REFUSED = 9`, `EXIT_UNCERTAIN = 10`; `view_errors` traduce `DeployOptionError` in 2 |
| `src/pynteracta_dtm/cli/views.py` | modificato | comando `deploy`; colonna `Edited` in `diff`; testo di aiuto del gruppo, che oggi dice "BigQuery is only read" |
| `src/pynteracta_dtm/resources/guide.md`, `content_agents.md` | modificato | giro con la pubblicazione, regole per l'agente, codici 9 e 10; traccia della sezione sulla pubblicazione |
| `tests/unit/bigquery_fakes.py` | modificato | `FakeObject` guadagna `labels` ed `etag`; il client finto una modalità `view_writes`, in cui `create_table` e `update_table` funzionano solo sulle viste del dataset personalizzato. I predefiniti lasciano identici i test esistenti |
| `tests/unit/conftest.py` | modificato | fixture `deploy_bigquery`; `ContentRepo.run` accetta una risposta e un terminale simulato |
| `tests/unit/test_deploy_plan.py`, `test_deploy_order.py`, `test_deploy_write.py`, `test_deploy_failures.py`, `test_deploy_downstream.py` | nuovo | piano, ordine e prova rinviata, scritture, interruzioni, viste a valle |
| `tests/unit/test_deploy_cli.py`, `test_deploy_secrets.py`, `test_deploy_library.py`, `test_deploy_isolation.py` | nuovo | conferma e codici, log, libreria e JSON, scritture ammesse e valori finti |
| `tests/unit/test_views_columns.py` | nuovo | colonne cambiate e senza nome in `check` |
| `tests/unit/test_views_diff.py`, `test_views_library.py`, `test_guide.py`, `test_docs_site.py` | modificato | `edited`, chiavi del JSON di `diff`, guida e pagine |
| `tests/integration/test_deploy_live.py`, `tests/integration/conftest.py` | nuovo, modificato | facoltativo: pubblicazione reale |
| `docs/views.md`, `docs/api/views.md`, `docs/index.md`, `docs/authentication.md`, `README.md`, `CONTRIBUTING.md` | modificato | come nella spec; `docs/api/views.md` documenta anche `deploy` |
| `specs/prd.md` | modificato | in chiusura: requisiti confermati e precisati, RF-023e, questione sui test chiusa, storia |

`content.py`, `_sql.py`, `auth.py`, `config.py`, `reading.py`, `pyproject.toml` e `mkdocs.yml` non si
toccano.

## Modello dati e migrazioni

Nessuna modifica al profilo. I tipi sono dataclass congelate con `slots`.

| Tipo | Campi |
|---|---|
| `deploy.ColumnChanges` | `removed: tuple[str, ...]`, `added: tuple[str, ...]`, `retyped: tuple[tuple[str, str, str], ...]` (percorso puntato, tipo pubblicato, tipo nuovo) |
| `deploy.ViewDeploy` | `name`; `action: Literal["create", "replace", "mark", "unchanged", "invalid", "refused"]`; `outcome: Literal["created", "replaced", "marked", "unchanged", "invalid", "refused", "failed", "uncertain", "not_attempted"] \| None` (`None` nel piano); `recheck: bool` (da riprovare); `step`; `reason`; `found: Literal["published", "unknown"] \| None` (la rilettura di un esito incerto); `changed`; `diff`; `columns: ColumnChanges \| None`; `estimated_bytes`; `over_limit`; `depends_on`; `warnings` |
| `deploy.DeployPlan` | `project`, `dataset`, `views: tuple[ViewDeploy, ...]` nell'ordine di pubblicazione, `downstream: tuple[str, ...]`, `warnings: tuple[str, ...]`; proprietà `publishable` e `empty`; il contenuto da scrivere in un campo privato, fuori da `repr` |
| `deploy.DeployReport` | `views: tuple[ViewDeploy, ...]`, `downstream: tuple[ViewCheck, ...]`, `downstream_error: Literal["session", "bigquery"] \| None`, `stopped: Literal["invalid", "refused", "failed", "uncertain", "session", "bigquery", "interrupted"] \| None`, `warnings` |
| `views.ViewDiff` | in più `edited: Literal["file", "published", "both", "unknown"] \| None`, in fondo; `None` se l'esito non è `different` |

`views.ViewCheck` non cambia: le colonne cambiate sono un testo in `warnings`.

`to_json` dà un oggetto con `views`, `downstream` e `warnings`. Nel piano `downstream` elenca i nomi
con esito `null`; nel resoconto gli esiti, più `stopped` e `downstream_error`.

### Contrassegno

Etichetta `pynteracta-dtm`, valore `v1-` seguito dai primi 40 caratteri esadecimali dello SHA-256 di
SQL e descrizione. Il testo da cui si calcola è il JSON delle righe visibili dei due
(`content.visible_lines`), così due testi uguali per `same_text` hanno la stessa impronta. Sono 43
caratteri, entro i 63 ammessi. Un valore con un'altra forma o versione non corrisponde mai: la vista
risulta modificata a mano, come chiede la spec.

Il SQL pubblicato passa prima da `published_sql`, quindi un'intestazione incollata non conta.

### Colonne

Le due liste di campi si riducono a una mappa percorso puntato → tipo, con `ARRAY<…>` per le colonne
ripetute. I nomi si confrontano senza maiuscole; i sinonimi (`INTEGER`/`INT64`, `FLOAT`/`FLOAT64`,
`BOOLEAN`/`BOOL`, `RECORD`/`STRUCT`) valgono come uguali. Di una colonna annidata tolta o aggiunta per
intero si nomina solo la radice. Se BigQuery non riporta lo schema della vista pubblicata il confronto
non si fa.

Una colonna è sospetta di essere senza nome se nello schema della prova a secco si chiama `f<n>_`.
Solo allora parte un'altra prova a secco che la richiama per nome, con lo stesso testo avvolto già
usato per le colonne doppie: se BigQuery la rifiuta, la colonna non ha nome.

## Flussi

### Piano: `plan_views(resolved, names=(), *, adopt=False, force=False)`

```text
adopt o force senza nomi                     → DeployOptionError (2), prima di tutto
target(): profilo e cartelle                 → ConfigurationError (3)
nome dato senza file                         → UnknownViewError (2)
file: lettura, controllo locale, riferimenti, cicli tra i file
auth.bigquery_client                         → AuthenticationError (4)
list_tables, get_table di ogni vista del dataset personalizzato → BigQueryError (5)
grafo: SQL del file per le viste considerate, SQL pubblicato per tutte le altre
per ogni vista considerata:
  il file non si legge                       → invalid, local
  il nome è di un oggetto non standard       → refused (conflitto)
  uguale al pubblicato                       → unchanged se gestita, altrimenti mark
  controllo locale, ciclo tra i file o nel grafo → invalid, local
  dipende da una vista non pubblicata e fuori dal piano → invalid, il motivo la nomina
  prova a secco                              → create / replace, con colonne e stima
     rifiutata                               → invalid, dry_run (vedi "da riprovare")
  senza contrassegno, senza adopt            → refused
  modificata a mano, senza force             → refused
da riprovare: rifiutata dalla prova a secco, ma raggiunge una vista create o replace
ordine: la prima per nome tra quelle le cui dipendenze nel piano sono già uscite
a valle: viste standard pubblicate, non create né replace, che nel grafo raggiungono una replace
```

La prova a secco si fa anche per le viste che il contrassegno farebbe rifiutare: se il file non va, la
vista è non valida e il rifiuto diventa un avviso, così chi legge vede tutti i problemi insieme.

Per sapere che cosa c'è a valle serve il SQL di tutte le viste pubblicate: una richiesta di metadati
ciascuna, senza costi. Il grafo misto corrisponde a ciò che BigQuery avrà dopo la pubblicazione; per
questo `deploy` non riusa quello di `check`, che usa sempre i file. I cicli si cercano in tutti e due,
perché la spec chiede gli stessi controlli di `check`.

Il piano tiene in memoria, per ogni scrittura, SQL, descrizione e la `Table` letta, con `etag` ed
etichette. Il client si chiude prima di restituirlo: la conferma può durare a lungo.

### Pubblicazione: `deploy_views(resolved, plan)`

```text
piano non pubblicabile, o di un altro progetto o dataset → DeployPlanError, nessuna richiesta
auth.bigquery_client
per ogni vista del piano, nell'ordine:
  unchanged                                  → nessuna richiesta
  dipende da una vista scritta qui           → prova a secco di nuovo
     rifiutata                               → invalid, stop "invalid"
     errore di BigQuery o di rete            → not_attempted, stop "bigquery"
  una sola scrittura, retry=None, WRITE_TIMEOUT
     create   create_table(SQL, descrizione, contrassegno)
     replace  update_table(["view_query", "description", "labels"])
     mark     update_table(["labels"])
  errore                                     → write_failure(exc), poi stop
viste a valle delle replace riuscite         → prova a secco di SELECT * FROM vista
stop                                         → DeployStoppedError o UncertainWriteError, con il resoconto
altrimenti                                   → DeployReport
```

Le etichette inviate sono quelle lette con il piano più il contrassegno: `If-Match` garantisce che nel
frattempo non siano cambiate.

| Errore di una scrittura | Classe | Esito | Uscita |
|---|---|---|---|
| `PreconditionFailed`, `Conflict`; `NotFound` su un aggiornamento | la vista è cambiata dopo il piano | `refused` | 9 |
| ogni altro errore da 400 a 499, tranne 408 | BigQuery ha detto di no | `failed` | 5 |
| `AuthenticationError`, `BigQueryError` dal rinnovo del token, che precede l'invio | non inviata | `not_attempted` / `failed` | 4 / 5 |
| tutto il resto: rete, tempo scaduto, 408, 5xx, risposta illeggibile, interruzione | non si sa | `uncertain` | 10 |

Il predefinito è "incerta": un errore non previsto non passa mai per un no sicuro. Per un esito
incerto una `get_table`, che essendo una lettura usa `READ_RETRY`, confronta SQL, descrizione e
contrassegno: se sono quelli scritti `found` è `published`, altrimenti `unknown`. Anche un errore della
rilettura dà `unknown`.

`KeyboardInterrupt` durante la scrittura è un esito incerto; tra una scrittura e l'altra ferma tutto
con `stopped="interrupted"` (uscita 1). In tutti e due i casi c'è il resoconto.

Un errore nella riprova delle viste a valle non si solleva: va in `downstream_error`, perché la
pubblicazione è riuscita.

### CLI

```text
--yes con --dry-run                          → 2
né --yes né --dry-run, e JSON o senza terminale → 2, prima di risolvere il profilo
plan_views
piano non pubblicabile                       → mostra il piano, 7 o 9
--dry-run                                    → mostra il piano, 0
niente da scrivere                           → lo dice, 0
senza --yes                                  → mostra il piano, typer.confirm(default=False, err=True)
deploy_views                                 → resoconto, codice
```

Il codice dopo le scritture si calcola in una sola funzione a partire dal resoconto. Prevale il primo
di: 10, 4 (sessione), 5, 9, 7, 1. Il 10 viene prima di tutto, come nella spec: una sessione scaduta
nella riprova delle viste a valle non deve nascondere un esito incerto.

## Interfaccia

```text
pynteracta-dtm views deploy [NAMES]... [--dry-run] [--yes] [--adopt] [--force]
```

| Parte | Contenuto in tabella |
|---|---|
| Piano | `#`, View, Action, Changed, Reason; poi i blocchi di differenze, le colonne cambiate, le viste a valle |
| Resoconto | `#`, View, Outcome, Reason; poi le viste a valle con esito e motivo |

- Azioni ed esiti sono parole, mai solo colori. La domanda dice quante viste si creano, si sostituiscono
  e si contrassegnano: `Publish 3 views to dataset 'example_custom' (1 new, 2 replaced)? [y/N]`.
- Avvisi, domanda ed errori vanno su standard error; con `--yes` il piano si mostra lo stesso.
- Con `--output json` esce un solo oggetto: il piano se non si scrive, il resoconto altrimenti.
- Il terminale si riconosce da `sys.stdin.isatty()`, in una funzione sola, che i test sostituiscono.
- Per un permesso negato il messaggio dice che servono i permessi di creare e aggiornare viste nel
  dataset personalizzato, non quello di lettura che dice oggi `bigquery_errors`.
- Motivi, nomi e differenze si stampano alla lettera, come negli altri comandi.

Superficie pubblica della libreria:

```python
deploy.plan_views(resolved, names=(), *, adopt=False, force=False) -> DeployPlan
deploy.deploy_views(resolved, plan) -> DeployReport
```

## Configurazione

Nessuna variabile nuova per lo strumento.

| Variabile | Uso | Predefinito |
|---|---|---|
| `DTM_IT_ALLOW_WRITES` | solo test di integrazione: con `1`, e con `DTM_IT_CUSTOM_DATASET`, autorizza le scritture di prova | nessuno: senza, il test salta |

## Sicurezza e dati personali

- **RNF-004**: `create_table` e `update_table` compaiono in due sole funzioni private di `deploy.py`,
  che ricevono il dataset personalizzato dal profilo e il contenuto dal piano. Un piano nasce solo da
  `plan_views`, quindi da un file. Un test cerca nel codice del pacchetto i nomi dei metodi di scrittura
  e li ammette solo lì. Nessun metodo di eliminazione.
- **RNF-005**: `retry=None` esplicito in ogni scrittura. Resta un reinvio, interno a `google-auth`,
  dopo una risposta 401: BigQuery ha già rifiutato la prima richiesta, quindi l'esito non è incerto.
- **RNF-006**: tutte le prove a secco passano dalla stessa funzione di oggi, con il tetto.
- **RNF-001, RNF-007**: eventi `views.planned` (conteggi), `views.write` (dataset, vista, azione, esito,
  uno per scrittura) e `views.deployed` (conteggi e motivo dello stop). Mai SQL, descrizioni, nomi di
  colonne, impronte o motivi di BigQuery. Il contenuto da scrivere è fuori dal `repr` del piano.
- **RNF-003**: valori `example_*` come nella spec 06.
- **RNF-009**: il client finto accetta solo le scritture ammesse; la guardia di rete resta attiva.
- **Test di integrazione**: viste `zz_pynteracta_dtm_test_<casuale>_…`, con SQL che non legge tabelle.
  L'elenco da eliminare contiene solo i nomi creati nell'esecuzione; un nome già presente ferma il test
  prima di scrivere. La pulizia sta in un `finally` e dice quante viste non è riuscita a togliere,
  senza nomi del dataset.

## Test di caratterizzazione

| Codice esistente | Comportamento da fissare | Test previsto |
|---|---|---|
| Parti comuni di `views.py`, spostate in `_views.py` | esiti, richieste e log di `pull`, `check` e `diff` | già fissati dai `test_views_*.py` (1.939 righe), che restano verdi senza modifiche dopo lo spostamento, fatto in un task a sé. I tre test che sostituiscono `views._paths`, `views.atomic` e `views._occupied` continuano a valere: quei nomi restano visibili in `views` |
| Richieste di `check` | per quali viste si fa `get_table` | si aggiunge prima della modifica: oggi solo per quelle citate da altre. Cambierà in modo voluto, perché il confronto delle colonne legge ogni vista pubblicata che ha un file |
| `_bigquery.bigquery_errors` | testi e classi degli errori di lettura | già fissato da `test_bigquery_errors.py` |
| `bigquery_fakes.py` | i test di catalogo, lettura e viste | la suite esistente, verde senza modifiche |

## Strategia di test

| Criterio | Test previsto | Tipo |
|---|---|---|
| 07-C01 | `test_deploy_write.py`: file con intestazione e `;` → `create_table` con SQL, descrizione e contrassegno attesi; `diff` poi uguale, secondo giro senza scritture; nome con accento scomposto | unitario |
| 07-C02 | `test_deploy_write.py`: `update_table` con i soli tre campi ed `etag`; etichetta altrui intatta; descrizione tolta; solo descrizione cambiata | unitario |
| 07-C03 | `test_deploy_write.py`: gestita e uguale → nessuna scrittura; uguale senza contrassegno, con uno che non corrisponde, con intestazione incollata → solo `labels`; `views/` assente e vuota → 0 senza domanda | unitario |
| 07-C04 | `test_deploy_plan.py`: senza contrassegno e diversa → 9, anche con `--force`; con nome e `--adopt` → sostituita; `--adopt` senza nomi → 2 | unitario |
| 07-C05 | `test_deploy_plan.py`: modificata nel SQL, nella descrizione, con un valore non riconoscibile → 9, anche con `--adopt`; messaggio; con nome e `--force` → sostituita; `--force` senza nomi → 2 | unitario |
| 07-C06 | `test_deploy_plan.py`: parametrizzato sui file non validi e sui conflitti, da soli e insieme → 7 o 9, tutti i problemi elencati, nessuna scrittura; con i nomi delle altre → pubblicate | unitario |
| 07-C07 | `test_deploy_order.py`: catena nei file, attraverso una vista senza file e attraverso una non nominata; a parità ordine di nome; prova rinviata riuscita e rifiutata; dipendenza solo contrassegnata → nessun rinvio. Il client finto cambia esito dopo la scrittura della dipendenza | unitario |
| 07-C08 | `test_deploy_order.py`: solo A scritta con avviso; B non pubblicata → 7 con B nel motivo; nome senza file → 2 | unitario |
| 07-C09 | `test_deploy_cli.py`: terminale simulato con sì, no, invio, fine dell'input, interruzione; senza terminale e con JSON → 2 e nessun client costruito; file cambiato durante la domanda → pubblicato il testo mostrato | unitario |
| 07-C10 | `test_deploy_cli.py`: `--dry-run` nei tre esiti, nessuna scrittura; con `--yes` → 2 | unitario |
| 07-C11 | `test_deploy_failures.py`: rifiuto alla seconda di tre (`BadRequest`, `Forbidden`) → resoconto, 5; rilancio → la prima invariata | unitario |
| 07-C12 | `test_deploy_failures.py`: parametrizzato su errore di rete, tempo scaduto, 500, 503, 408, risposta illeggibile, interruzione; vista scritta o no; rilettura riuscita o fallita → una scrittura, `found` atteso, 10. Un test con il client vero e un trasporto finto conta le richieste HTTP | unitario |
| 07-C13 | `test_deploy_failures.py`: `etag` cambiato, vista eliminata, oggetto comparso → 9, contenuto altrui intatto | unitario |
| 07-C14 | `test_views_columns.py` e `test_deploy_plan.py`: tolta, aggiunta, tipo cambiato, annidata, ripetuta; ordine, maiuscole e sinonimi di tipo → nessun avviso; stesso SQL → avviso in `check`; schema assente → nessun avviso; da riprovare → elenco nel resoconto | unitario |
| 07-C15 | `test_views_columns.py`: senza nome → 7 in `check` e `deploy`; alias `f0_` → valida; nessuna seconda prova senza nomi sospetti; `query` e `--published` invariati | unitario |
| 07-C16 | `test_deploy_downstream.py`: dirette e indirette nominate nel piano; non valida dopo → 7 con motivo; errore di rete → 5; SQL legacy e non analizzabile → avviso; riprova anche dopo uno stop | unitario |
| 07-C17 | `test_views_diff.py`: i quattro valori di `edited`, in tabella e in JSON; esiti e codici invariati | unitario |
| 07-C18 | `test_deploy_isolation.py`: su ogni scenario, scritture solo nel dataset personalizzato e con un file; nessuna eliminazione; prove a secco con il tetto; metodi di scrittura nominati solo in `deploy.py` | unitario |
| 07-C19 | `test_deploy_secrets.py`: log `DEBUG` con segnaposto in SQL, descrizioni, colonne e motivi, nei casi riusciti e in quelli falliti; evento di scrittura presente | unitario |
| 07-C20 | `test_deploy_library.py`: un solo oggetto JSON per piano, resoconto e interruzione, con le chiavi esatte | unitario |
| 07-C21 | `test_deploy_library.py`: piano e pubblicazione da Python uguali alla CLI, niente su standard output; piano non pubblicabile o di un altro dataset → errore senza richieste; eccezioni con il resoconto | unitario |
| 07-C22 | `test_deploy_cli.py`: campi mancanti → 3; sessione assente → 4; errore nel piano → 5 senza uscita; sessione scaduta alla seconda scrittura → 4 con il resoconto; permesso negato → messaggio | unitario |
| 07-C23 | `test_guide.py`, `test_docs_site.py`: comandi, opzioni, codici, regole per l'agente; nessuna frase che dice che la pubblicazione non è disponibile; costruzione rigorosa | unitario |
| 07-C24 | `test_deploy_isolation.py`: guardia di rete, valori finti nei file della spec; il test dal vivo salta senza la sua variabile | unitario |

Fuori dal giro normale, `tests/integration/test_deploy_live.py` prova le scritture come dice la
sezione "Verifica manuale" della spec.

## Scelte tecniche

| Scelta | Alternative scartate | Motivo |
|---|---|---|
| Modulo `deploy` separato, parti comuni in `_views` | Tutto in `views.py` | Scelta del maintainer: un solo modulo che scrive, facile da controllare |
| API delle tabelle | `CREATE OR REPLACE VIEW` | Nessun SQL di scrittura; `If-Match`; non tocca gli altri metadati |
| `If-Match` con l'`etag` letto nel piano | Rileggere e confrontare prima di scrivere | Tra rilettura e scrittura resterebbe un intervallo scoperto |
| Piano e pubblicazione in due funzioni | Una funzione con una richiamata per la conferma | La libreria non chiede conferme; `--dry-run` è solo la prima |
| Un solo tipo `ViewDeploy` per piano e resoconto | Due tipi | Stesse chiavi JSON prima e dopo; l'esito è `null` nel piano |
| Interruzione come eccezione con il resoconto | Restituire sempre il resoconto | Chi usa la libreria non può ignorare per sbaglio una pubblicazione a metà |
| Errore non riconosciuto → incerto | Errore non riconosciuto → fallito | Sbagliare verso "incerto" costa un controllo, il contrario nasconde una scrittura |
| Etichetta `pynteracta-dtm` con valore versionato | `managed-by` più impronta | Scelta del maintainer: un'etichetta sola non può disallinearsi |
| Colonne senza nome con una seconda prova a secco | Analisi con `sqlglot` | Vale anche per `WITH`, unioni e sintassi a pipe, dove `sqlglot` non dà i nomi; provato su BigQuery |
| Metadati di tutte le viste pubblicate nel piano | Solo quelle nominate | Senza il loro SQL non si sa che cosa c'è a valle |
| Scritture in sequenza | In parallelo | L'ordine e lo stop al primo errore lo chiedono |

## Rischi

- **L'`etag` cambia per motivi che non sono una modifica** → un rifiuto in più (9), mai una
  sovrascrittura. Si rilancia il comando. Il test dal vivo lo controlla tra piano e scrittura.
- **Una vista appena pubblicata non è subito visibile alla prova a secco di chi ne dipende** → la
  prova rinviata fallirebbe e il comando si fermerebbe con 7; rilanciando si riparte da lì. Il test dal
  vivo pubblica due viste dipendenti insieme. Niente attese o ritentativi nascosti.
- **BigQuery rifiuta alla scrittura ciò che la prova a secco accetta** → `failed`, con il motivo e il
  resoconto.
- **BigQuery cambia il testo del SQL che conserva** → la vista risulterebbe sempre modificata a mano.
  Non ancora verificato: il test dal vivo lo controlla, con un secondo giro che deve dare "invariata".
- **Molte viste pubblicate** → una richiesta di metadati ciascuna, in sequenza, come `pull` e `diff`.
- **Più richieste in `views check`** → una `get_table` per ogni file pubblicato, senza costi.
- **Spostamento di codice** → in un commit separato, con i test esistenti invariati.
- **La pulizia del test dal vivo non riesce** → restano viste con un prefisso riconoscibile, che il
  messaggio invita a togliere a mano.
