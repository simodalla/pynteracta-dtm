# Viste { #views }

Le viste personalizzate dell'ente possono stare come file SQL in una cartella, il **repository dei
contenuti**, così da poterle rivedere e tenere sotto controllo di versione. Questi comandi preparano
il repository, importano le viste che esistono già, controllano che ogni vista funzioni ancora,
mostrano le differenze tra i file e ciò che è pubblicato e pubblicano i file.

Solo [`views deploy`](#deploy-the-files) scrive su BigQuery, dopo che si è visto cosa farà e lo si è
confermato. Gli altri comandi leggono metadati e fanno dry run, che non costano nulla. Gli unici file
che questi comandi scrivono stanno nel repository dei contenuti.

I comandi `views` richiedono una sessione Google per il profilo; si veda
[autenticazione](../getting-started/authentication.md). `content init` e `guide` no.

Gli esempi qui sotto usano i valori finti del profilo della pagina di [configurazione](../getting-started/configuration.md):
progetto `example-project`, dataset di lettura `example_read`, dataset personalizzato `example_custom`.

## Preparare il repository dei contenuti { #prepare-the-content-repository }

```bash
pynteracta-dtm config set content_dir ~/example-content
pynteracta-dtm content init
```

`content init` crea la cartella se manca, con:

- `views/`, dove vanno i file delle viste;
- `tables/`, dove vanno le dichiarazioni delle [tabelle materializzate](tables.md);
- `exports/`, dove vanno le dichiarazioni delle [esportazioni su file](exports.md);
- `AGENTS.md`, un modello per le convenzioni dell'ente: nomi delle viste, oggetti da usare, colonne
  da non esporre;
- `CLAUDE.md`, che rimanda ad `AGENTS.md`.

Non sovrascrive mai nulla: ciò che esiste già resta com'è ed è elencato come saltato. Per preparare
un'altra cartella si usa l'opzione globale:

```bash
pynteracta-dtm --content-dir ~/example-other content init
```

## Il formato di un file di vista { #the-format-of-a-view-file }

Una vista è un file, `views/<nome della vista>.sql`. Il nome del file senza `.sql` è il nome della
vista nel dataset personalizzato, con le stesse maiuscole e minuscole. È valido ogni nome che
BigQuery ammette: lettere, cifre, trattini bassi, trattini e spazi. Gli altri file e le
sottocartelle di `views/` sono ignorati.

```sql
/* pynteracta-dtm
description = "Open tasks of the example community"
*/
SELECT task_id, title
FROM `example-project.example_read.EXAMPLE_TASKS`
WHERE status = 'OPEN'
```

- L'**intestazione** è facoltativa. È un commento in cima al file che si apre con
  `/* pynteracta-dtm`. Il contenuto è TOML, e l'unica chiave ammessa è `description`, la
  descrizione della vista in BigQuery.
- La **query** è una sola lettura: una `SELECT`, eventualmente con `WITH` e operazioni sugli
  insiemi. Un `;` finale è ammesso e non fa parte della vista.
- Come BigQuery richiede per le viste, tabelle e viste sono qualificate almeno con il loro dataset.
  Non c'è un dataset predefinito, a differenza del comando [`query`](reading.md).

### Quando due testi sono uguali { #when-two-texts-are-equal }

`views pull` e `views diff` ignorano le differenze che non si vedono: il tipo di fine riga, spazi e
tabulazioni a fine riga, righe vuote in cima e in fondo. Tutto il resto conta, commenti e maiuscole
compresi.

Se si pubblica una vista incollando l'intero file nella console, l'intestazione finisce nel SQL
pubblicato. Non conta come SQL, ma BigQuery non ne legge la descrizione: `views diff` segnala la
descrizione come diversa finché non la si imposta sulla vista.

## Importare le viste pubblicate { #import-the-published-views }

```bash
pynteracta-dtm views pull
pynteracta-dtm views pull example_open_tasks
pynteracta-dtm views pull --force example_open_tasks
```

`views pull` scrive un file per ogni vista del dataset personalizzato, o solo per le viste indicate.
L'esito di ogni vista è uno di questi:

| Esito | Significato |
| --- | --- |
| `written` | il file mancava ed è stato scritto |
| `unchanged` | il file è uguale alla vista pubblicata |
| `different` | il file è diverso, o non è un file di vista valido; è stato mantenuto |
| `replaced` | come `different`, ma `--force` lo ha sostituito con la vista pubblicata |
| `skipped` | una vista materializzata, o una vista in legacy SQL: non si possono tenere come file |

Un file diverso viene mantenuto perché può contenere lavoro non ancora pubblicato; un avviso sullo
standard error ricorda `views diff` e `--force`. Un nome che non è una vista standard del dataset
personalizzato dà il codice di uscita 2, e nessun file viene scritto. Un file compare solo quando è
completo.

Due viste i cui nomi differiscono solo per maiuscole e minuscole non possono avere entrambe un file
su un disco che non distingue le maiuscole, come su macOS e Windows: la seconda è segnalata come
`different` e non sovrascrive mai la prima, nemmeno con `--force`.

## Controllare le viste { #check-the-views }

```bash
pynteracta-dtm views check
pynteracta-dtm views check example_open_tasks
pynteracta-dtm --output json views check
```

`views check` controlla i **file**, senza eseguirli e senza fatturare nulla:

1. sul proprio computer: nome del file, intestazione, e una query che sia una sola lettura;
2. su BigQuery, con un dry run sotto il tetto ai byte fatturati del profilo.

Ogni vista viene riportata, anche quando alcune non sono valide; in quel caso il comando esce con 7.

```json
[
  {
    "name": "example_open_tasks",
    "outcome": "invalid",
    "step": "dry_run",
    "reason": "Unrecognized name: example_status at [6:7]",
    "estimated_bytes": null,
    "over_limit": false,
    "depends_on": [],
    "affected_by": [],
    "columns": null,
    "stale_schema": false,
    "warnings": []
  }
]
```

`step` è il controllo che ha rifiutato la vista, `local` o `dry_run`. Le posizioni date da BigQuery
sono quelle del file. Una vista che elaborerebbe più byte di `max_bytes_billed` resta valida: è
segnata con `over_limit` e un avviso. `estimated_bytes` è `null` quando BigQuery rifiuta il dry run
a causa del tetto. Nella tabella la stima ha un'unità, come `1.0 GiB`; in JSON è un numero di byte.

BigQuery ammette che una query restituisca due colonne con lo stesso nome, per esempio
`SELECT title, *`, ma non una vista: `views check` le segnala come non valide e indica le colonne.
Si usa un alias, o `* EXCEPT (title)`. Non è valida nemmeno una colonna senza nome, come in
`SELECT COUNT(*)`: si scrive `SELECT COUNT(*) AS n`.

Quando la vista è già pubblicata, `views check` confronta le colonne che il file restituisce con
quelle che BigQuery riporta per la vista pubblicata. Una colonna rinominata compare come una tolta e
una aggiunta. Le differenze stanno in `columns` (`removed`, `added` e `retyped`; `null` quando non
ce ne sono) e in un avviso; non cambiano l'esito né il codice di uscita. `stale_schema` distingue
due casi:

- `false`: il SQL del file è diverso da quello pubblicato, e l'avviso elenca le colonne che il file
  toglierebbe, aggiungerebbe o di cui cambierebbe il tipo;
- `true`: il SQL è lo stesso, ed è BigQuery a riportare colonne che la vista non restituisce più. Si
  veda [Colonne che BigQuery non ha aggiornato](#columns-that-bigquery-has-not-updated).

### Colonne che BigQuery non ha aggiornato { #columns-that-bigquery-has-not-updated }

BigQuery registra le colonne di una vista quando la vista viene salvata, e non le ricalcola quando
cambia ciò che la vista legge. Si prenda una vista, `example_all_tasks`, che legge tutto da
un'altra:

```sql
SELECT * FROM example_custom.example_tasks
```

Se `example_tasks` viene sostituita e ora restituisce `example_due` al posto di `example_deadline`,
`example_all_tasks` restituisce subito la colonna nuova, ma BigQuery continua a riportare quella
vecchia:

- una query che nomina la colonna vecchia fallisce, perché la vista non la restituisce più;
- `catalog schema`, `preview --fields`, la console di BigQuery e gli strumenti esterni che leggono
  lo schema mostrano ancora le colonne vecchie, e non quelle nuove.

Lo stesso succede a una vista che legge tutto da una vista del datamart, dopo una ridenominazione
lì. `views check` lo segnala con un avviso proprio, che nomina le colonne e indica il rimedio:

```text
Warning: 'example_all_tasks': BigQuery still lists the old columns of the published view, which already returns the new ones: removed 'example_deadline'; added 'example_due'. To update them: views deploy --refresh example_all_tasks
```

La descrizione della vista non conta: le colonne non sono aggiornate anche quando del file è
diversa solo la descrizione. `views deploy` dà lo stesso avviso nel suo piano, e riscrive la vista
solo quando lo si chiede: si veda
[Aggiornare le colonne di una vista che non è cambiata](#update-the-columns-of-a-view-that-did-not-change).
`views check --published` non confronta le colonne.

### Viste che usano altre viste { #views-that-use-other-views }

I riferimenti ad altre viste del dataset personalizzato sono elencati in `depends_on`.

- `affected_by` elenca le viste non valide da cui una vista dipende, direttamente o tramite altre,
  comprese le viste pubblicate che non hanno un file.
- Il dry run vede solo ciò che è pubblicato. Se una vista ne usa un'altra il cui file è diverso
  dalla vista pubblicata, o che non è ancora pubblicata, un avviso dice che l'esito può cambiare
  dopo la pubblicazione.
- Le viste che dipendono l'una dall'altra in un ciclo non sono valide.

Quando si indicano alcune viste, si controllano anche quelle da cui dipendono, ma non sono elencate
e non cambiano il codice di uscita.

### Controllare le viste pubblicate { #check-the-published-views }

```bash
pynteracta-dtm views check --published
```

Con `--published` il comando controlla le viste pubblicate nel dataset personalizzato, con un dry
run di una lettura di ciascuna. Non guarda i file. Va lanciato dopo la ricostruzione notturna del
datamart, quando una colonna può aver cambiato nome. Da un timer o da uno script, il codice di
uscita 7 ferma i passi successivi:

```bash
pynteracta-dtm --profile example views check --published && ./example-next-step.sh
```

## Confrontare file e viste pubblicate { #compare-files-and-published-views }

```bash
pynteracta-dtm views diff
pynteracta-dtm views diff example_open_tasks
pynteracta-dtm views diff --exit-code
```

| Esito | Significato |
| --- | --- |
| `equal` | il file e la vista pubblicata sono uguali |
| `different` | il SQL, la descrizione o entrambi sono diversi; `changed` dice quali |
| `only_in_file` | la vista non è pubblicata |
| `unmanaged` | la vista è pubblicata, ma non ha un file |
| `conflict` | il nome appartiene a una tabella, a una vista materializzata o a una vista in legacy SQL, oppure il file non è valido |

Dopo la tabella, ogni vista diversa è mostrata riga per riga, dalla vista pubblicata (`-`) al file
(`+`); con `--output json` lo stesso testo sta in `diff`.

Per una vista diversa, `edited` dice cosa è cambiato dall'ultimo `views deploy`:

| `edited` | Significato |
| --- | --- |
| `file` | il file; la vista pubblicata è come è stata pubblicata |
| `published` | la vista pubblicata, per esempio a mano nella console |
| `both` | il file e la vista pubblicata |
| `unknown` | la vista pubblicata non viene da `views deploy` |

`views diff` esce con 0 anche quando ci sono differenze. Con `--exit-code` esce con 8 se almeno una
vista non è `equal`.

## Pubblicare i file { #deploy-the-files }

```bash
pynteracta-dtm views deploy --dry-run
pynteracta-dtm views deploy
pynteracta-dtm views deploy example_open_tasks
```

`views deploy` pubblica i file come viste del dataset personalizzato, tutti o solo quelli indicati.
Prima prepara un piano, con soli metadati e dry run; poi chiede una volta conferma e scrive; alla
fine controlla le viste pubblicate che dipendono da quelle sostituite o aggiornate.

| Opzione | Significato |
| --- | --- |
| `--dry-run` | mostra il piano, non chiede nulla e non scrive nulla |
| `--yes`, `-y` | non chiede conferma; controlli e rifiuti restano validi |
| `--adopt` | sostituisce le viste indicate anche se non sono state pubblicate da questo strumento |
| `--force` | sostituisce le viste indicate anche se sono state modificate a mano dopo l'ultima pubblicazione |
| `--refresh` | riscrive le viste indicate il cui SQL è uguale al file, perché BigQuery aggiorni le colonne che ne riporta |

Senza un terminale interattivo, o con l'uscita JSON (`--output json` o la variabile
`PYNTERACTA_DTM_OUTPUT`), la domanda non si può fare: si usa `--yes` o `--dry-run`.

### Permessi { #permissions }

L'account ha bisogno di questi permessi sul dataset personalizzato:

```text
bigquery.tables.create
bigquery.tables.get
bigquery.tables.list
bigquery.tables.update
```

Deve anche poter leggere ciò che le viste usano ed eseguire job nel progetto, per i dry run. Il
permesso di eliminare non serve: il comando non elimina mai nulla.

### Il piano { #the-plan }

Il piano elenca le viste nell'ordine in cui saranno pubblicate, ciascuna dopo quelle da cui
dipende:

| Azione | Significato |
| --- | --- |
| `create` | la vista non è pubblicata |
| `replace` | la vista pubblicata è diversa dal file |
| `refresh` | la vista pubblicata è uguale al file, BigQuery non ne ha aggiornato le colonne ed è stata indicata con `--refresh`: viene riscritta |
| `mark` | la vista pubblicata è uguale al file; si scrive solo il contrassegno di questo strumento |
| `unchanged` | niente da scrivere |
| `invalid` | la vista non supera i controlli di `views check` |
| `refused` | la pubblicazione toccherebbe qualcosa da proteggere |

Il piano mostra anche le differenze riga per riga, le colonne tolte, aggiunte o con un altro tipo,
le viste pubblicate che dipendono da quelle sostituite o aggiornate, e gli avvisi. **Se anche una
sola vista è `invalid` o `refused`, non si pubblica nulla.** Per pubblicare le altre, le si indica
per nome.

Anche le viste uguali al file hanno un dry run, solo per confrontarne le colonne con quelle che
BigQuery riporta. Una vista di cui [BigQuery non ha aggiornato](#columns-that-bigquery-has-not-updated)
le colonne resta `unchanged`: il piano mostra le colonne e l'avviso con il comando, non si scrive
nulla e il codice di uscita è 0. Se il dry run di una vista così è rifiutato, o supera il tetto senza
dare le colonne, un avviso dice che le colonne non si sono potute confrontare, e il piano resta
pubblicabile.

Una vista che ne usa un'altra dello stesso piano può essere rifiutata dal dry run solo perché
l'altra non è ancora pubblicata. Il piano dice che va ricontrollata, con il motivo: il controllo si
ripete subito prima del suo turno, e la pubblicazione si ferma lì se fallisce di nuovo.

Quando si indicano alcune viste, si pubblicano solo quelle. Se una di esse usa una vista che non è
nel piano e il cui file è diverso da quello pubblicato, un avviso lo segnala; se quella vista non è
pubblicata affatto, la vista indicata non è valida.

Si pubblica ciò che il piano ha mostrato: i file non vengono riletti dopo la domanda.

### Il contrassegno, e cosa è protetto { #the-mark-and-what-is-protected }

Ogni vista pubblicata da questo comando porta un'etichetta BigQuery, `pynteracta-dtm`, il cui
valore è un'impronta del suo SQL e della sua descrizione. Permette allo strumento di riconoscere ciò
che ha pubblicato e di accorgersi delle modifiche successive. Da essa non si può risalire al SQL.
Non va modificata.

- Una vista pubblicata **senza file** non viene mai toccata.
- Una vista **senza contrassegno**, creata dalla console o con altri strumenti, viene sostituita solo
  indicandone il nome e con `--adopt`. Se è uguale al file viene solo contrassegnata.
- Una vista **modificata a mano** dopo l'ultima pubblicazione viene sostituita solo indicandone il
  nome e con `--force`. Le modifiche si vedono con `views diff`, o si riportano nel file con
  `views pull --force`.
- Una **tabella**, una vista materializzata o una vista in legacy SQL con il nome di un file non
  viene mai sostituita, con nessuna opzione.
- Se qualcuno modifica una vista tra il piano e la scrittura, la scrittura viene rifiutata e la sua
  versione resta.

### Cosa si conserva di una vista sostituita { #what-is-kept-of-a-replaced-view }

Una vista viene aggiornata sul posto, non eliminata e ricreata, quindi i suoi permessi e le sue
autorizzazioni su altri dataset si conservano. Si inviano solo il SQL, la descrizione e il
contrassegno: le altre etichette e la scadenza restano come sono. Se il file non ha una descrizione,
quella pubblicata viene tolta. Nella nostra prova su BigQuery, la descrizione di una colonna
impostata a mano si è conservata quando il nuovo SQL restituiva quella colonna con lo stesso nome e
tipo. BigQuery non lo documenta, e queste descrizioni non stanno nel file: non ci si deve fare
affidamento.

### Aggiornare le colonne di una vista che non è cambiata { #update-the-columns-of-a-view-that-did-not-change }

```bash
pynteracta-dtm views deploy example_all_tasks --refresh --dry-run
pynteracta-dtm views deploy example_all_tasks --refresh
```

`--refresh` vuole i nomi delle viste. Per ogni vista indicata il cui SQL è uguale al file e di cui
BigQuery non ha aggiornato le colonne, l'azione è `refresh`: la vista viene riscritta sul posto, e
BigQuery ne ricalcola le colonne. Inviare esattamente il testo pubblicato non cambierebbe nulla,
quindi il testo inviato ne differisce solo in ciò che [non conta](#when-two-texts-are-equal) quando
si confrontano due testi: dopo, `views diff` dice ancora `equal`, e il contrassegno è lo stesso.

- Una vista indicata che ha le colonne aggiornate resta `unchanged`: non si scrive nulla.
- Una vista indicata il cui SQL è diverso da quello pubblicato viene sostituita, o creata,
  esattamente come senza l'opzione.
- Una vista senza il contrassegno, o modificata a mano, viene aggiornata solo se si dà anche
  `--adopt` o `--force`. Con il solo `--refresh` se ne scrive solo il contrassegno, e un avviso dice
  quale opzione manca.
- Se il file è diverso solo nella descrizione, una sola scrittura aggiorna la descrizione e le
  colonne.
- Una vista che non è stata indicata non viene mai scritta per le sue colonne, anche se il piano
  dice che BigQuery non le ha aggiornate.

Dopo la scrittura il comando rilegge la vista una volta:

- se BigQuery riporta le colonne nuove, l'esito è `refreshed`;
- se riporta ancora quelle vecchie, l'esito è `stale`, con un avviso. Non è un errore: la scrittura
  non si ripete e il codice di uscita non cambia. Si salva di nuovo la vista dalla console di
  BigQuery;
- se la vista non si può rileggere, l'esito è `refreshed`, con un avviso che dice che le colonne non
  sono state ricontrollate: si lancia `views check`.

BigQuery limita la frequenza con cui la stessa vista può essere aggiornata. Un aggiornamento che
arriva troppo presto dopo un'altra scrittura della stessa vista viene rifiutato, con codice di
uscita 5: si rilancia il comando più tardi.

### Quando una pubblicazione si ferma { #when-a-deploy-stops }

Ogni scrittura viene inviata una volta, e mai ritentata in automatico. Al primo problema il comando
si ferma: le viste successive non vengono tentate, e quelle già pubblicate restano. Il report
finale dice cosa è successo a ogni vista:

| Esito | Significato |
| --- | --- |
| `created`, `replaced`, `marked` | scritta |
| `refreshed` | riscritta per aggiornarne le colonne |
| `stale` | riscritta, ma BigQuery riporta ancora le colonne vecchie |
| `unchanged` | non c'era niente da scrivere |
| `invalid` | rifiutata dal controllo ripetuto prima del suo turno |
| `refused` | cambiata, o comparsa, dopo il piano |
| `failed` | BigQuery ha rifiutato la scrittura, che non è avvenuta |
| `uncertain` | nessuna risposta chiara: la scrittura può essere avvenuta |
| `not_attempted` | la pubblicazione si è fermata prima |

Dopo una scrittura `uncertain` il comando rilegge la vista e riporta ciò che trova: la nuova
versione è pubblicata, oppure non si sa. Si controlla la vista prima di rilanciare il comando.
Rilanciarlo riparte da dove si era fermato: le viste già pubblicate risultano `unchanged`.

### Viste che dipendono da quelle sostituite { #views-that-depend-on-the-replaced-ones }

Dopo le scritture, anche quando la pubblicazione si è fermata, le viste pubblicate che dipendono da
quelle sostituite o aggiornate vengono controllate con un dry run, come fa
`views check --published`. Se una non funziona il comando esce con 7, ma la pubblicazione resta:
non si annulla nulla. Con `--output json` stanno in `downstream`.

Sostituire o aggiornare una vista può lasciare indietro le colonne che BigQuery riporta per le viste
che la leggono. Per ognuna di quelle che funzionano il comando confronta le colonne: se BigQuery non
le ha aggiornate, il report dà le colonne, `stale_schema: true` e un avviso. L'avviso indica il
comando `views deploy --refresh` quando la vista ha un file; quando non lo ha, la si salva di nuovo
dove viene gestita. Queste viste non vengono mai scritte dalla pubblicazione che le segnala, e il
codice di uscita non cambia. Una vista indicata con `--refresh` nello stesso comando può restare
`unchanged`, perché al momento del piano le sue colonne erano aggiornate: si lancia il comando
un'altra volta.

### Da uno script { #from-a-script }

```bash
pynteracta-dtm --profile example --output json views deploy --yes
```

Lo standard output contiene un solo oggetto JSON con `views`, `downstream`, `warnings` e, dopo le
scritture, `stopped` (perché la pubblicazione si è fermata, oppure `null`) e `downstream_error`.
Con `--dry-run`, o quando non si può pubblicare nulla, l'oggetto è il piano, e ogni `outcome` è
`null`.

Ogni vista ha `columns` e `stale_schema`, come in `views check`. Dopo un aggiornamento
`stale_schema` è `false` per `refreshed`, `true` per `stale`, e `null` quando le colonne non sono
state ricontrollate. Le viste in `downstream` hanno `name`, `outcome`, `reason`, `columns`,
`stale_schema` e `warnings`; in un piano se ne sa solo il nome.

## Guida per i coding agent { #guide-for-coding-agents }

```bash
pynteracta-dtm guide
```

`guide` stampa, in Markdown, come un coding agent deve lavorare con questo strumento:
come esplorare il catalogo, scrivere un file di vista e controllarlo, quali limiti valgono e cosa
significano i codici di uscita. Arriva con il pacchetto installato, quindi corrisponde sempre alla
sua versione. L'`AGENTS.md` creato da `content init` dice all'agente di lanciarlo, ed è il posto per
ciò che è proprio dell'ente.

## Da Python { #from-python }

Le stesse funzioni sono disponibili dalla libreria; si veda l'[API delle viste](../api/views.md):

```python
from pynteracta_dtm import content, views
from pynteracta_dtm.config import resolve_profile

profile = resolve_profile("example")
content.init_content(profile)
views.pull_views(profile)
for result in views.check_views(profile):
    if result.outcome == "invalid":
        print(result.name, result.step, result.reason)
different = [r for r in views.diff_views(profile) if r.outcome != "equal"]
```

Per pubblicare si prepara un piano, lo si esamina e lo si passa avanti. `plan_views` non scrive
nulla, e chiedere una conferma spetta al chiamante:

```python
from pynteracta_dtm import deploy
from pynteracta_dtm.exceptions import DeployStoppedError

plan = deploy.plan_views(profile, ["example_open_tasks"])
if plan.publishable and not plan.empty:
    try:
        report = deploy.deploy_views(profile, plan)
    except DeployStoppedError as exc:
        report = exc.report
    for view in report.views:
        print(view.name, view.outcome)
```

Per aggiornare le colonne di una vista la si indica e si passa `refresh=True`; senza nomi
`plan_views` solleva `DeployOptionError`, prima di qualsiasi richiesta:

```python
plan = deploy.plan_views(profile, ["example_all_tasks"], refresh=True)
```

`deploy_views` solleva `DeployPlanError`, prima di qualsiasi scrittura, per un piano che non si può
pubblicare. Quando una pubblicazione si ferma solleva `DeployStoppedError`, o la sua sottoclasse
`UncertainWriteError` se non si sa se una scrittura è avvenuta; entrambe portano il `report`.

Viste non valide e differenze sono risultati, non errori. Le funzioni non stampano né leggono mai
dal terminale; gli errori derivano da `DtmError`: `UnknownViewError` e `ViewFileError` in aggiunta a
quelli del [catalogo](catalog.md#from-python).

## Log { #logs }

I log di questi comandi riportano nomi delle viste, id dei job dei dry run, byte, conteggi ed esiti.
Non contengono mai il SQL o le descrizioni delle viste, i nomi delle colonne, né i motivi dati da
BigQuery. Ogni scrittura di `views deploy` lascia un evento con il dataset, la vista, l'azione e
l'esito; il piano e la fine di una pubblicazione dicono anche quante viste hanno colonne che
BigQuery non ha aggiornato.

## Codici di uscita { #exit-codes }

In aggiunta ai [codici di uscita della configurazione](../getting-started/configuration.md#exit-codes):

| Codice | Significato |
| --- | --- |
| 1 | un file o una cartella non si possono scrivere; `views deploy`: non confermato |
| 2 | un nome non è un file di vista, o non è una vista standard pubblicata; `views deploy`: opzioni che non si possono usare insieme, `--adopt`, `--force` o `--refresh` senza nomi, o una conferma che non si può chiedere |
| 3 | `project`, `custom_dataset` o `content_dir` mancante, oppure `content_dir` non è una cartella esistente |
| 4 | sessione Google mancante, scaduta o revocata: lanciare `pynteracta-dtm auth login` |
| 5 | dataset personalizzato mancante o negato, errore di BigQuery o di rete; `views deploy`: una scrittura rifiutata da BigQuery, o viste dipendenti che non si sono potute controllare |
| 7 | `views check` e `views deploy`: almeno una vista non è valida |
| 8 | `views diff --exit-code`: almeno una vista non è uguale |
| 9 | `views deploy`: rifiutato, per proteggere ciò che è pubblicato |
| 10 | `views deploy`: non si sa se una scrittura è avvenuta |
