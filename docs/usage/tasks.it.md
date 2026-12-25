# Task { #tasks }

I comandi `tasks list` e `tasks get` leggono i task di tutte le community come record tipizzati:
ogni task ha gli stessi campi, con nomi e tipi chiari, comunque si chiamino le colonne del
datamart. Leggono le viste globali che la piattaforma Interacta fornisce a ogni cliente, nel
dataset di lettura del profilo, e non scrivono mai nulla.

Serve una sessione Google per il profilo; si veda
[autenticazione](../getting-started/authentication.md). Gli esempi usano i valori finti del
profilo della pagina [configurazione](../getting-started/configuration.md).

## Elencare i task { #list-the-tasks }

```bash
pynteracta-dtm tasks list
pynteracta-dtm --output json tasks list --state open --due-to 2030-01-31
pynteracta-dtm --output json tasks list --community 7 --community 8 --modified-since 2030-01-01
pynteracta-dtm --profile example tasks list --assignee-user 11 --timezone UTC
```

I task arrivano ordinati per `task_id`. I task eliminati restano fuori; `--include-deleted` li
aggiunge.

| Opzione | Seleziona i task |
| --- | --- |
| `--state open`, `--state done`, `--state all` | aperti, completati, o entrambi (il valore predefinito) |
| `--community ID` | dei post di quella community |
| `--assignee-user ID` | assegnati a quell'utente |
| `--assignee-group ID` | assegnati a quel gruppo |
| `--post ID` | di quel post |
| `--due-from DATE` | in scadenza alla data indicata o dopo |
| `--due-to DATE` | in scadenza alla data indicata o prima; un giorno comprende l'intera giornata |
| `--modified-since DATE` | modificati alla data indicata o dopo |
| `--include-deleted` | anche quelli eliminati |

Per indicare più id si ripete `--community`, `--assignee-user`, `--assignee-group` o `--post`: un
task corrisponde se ne ha almeno uno. Opzioni diverse devono valere tutte. Un task senza scadenza
non corrisponde a `--due-from` né a `--due-to`; un task il cui post non ha community non
corrisponde a `--community`.

Una data si scrive `2030-01-31`, `2030-01-31T09:30` oppure, con un offset,
`2030-01-31T09:30+01:00`. Senza offset si legge nel fuso orario di visualizzazione descritto più
avanti.

## Mostrare un task { #show-one-task }

```bash
pynteracta-dtm tasks get 42
pynteracta-dtm --output json tasks get 42 --timezone Europe/Rome
```

`tasks get` mostra un task come tabella campo/valore o come oggetto JSON, anche quando il task è
eliminato. Un id che non esiste esce con 1 e `task 42 not found`.

## I campi { #the-fields }

| Campo | Da | Significato |
| --- | --- | --- |
| `task_id` | `FACT_TASK.ID_TASK` | l'id del task |
| `post_id` | `FACT_TASK.ID_POST` | l'id del post del task |
| `title` | `FACT_TASK.NOME_TASK` | il titolo |
| `state` | `FACT_TASK.DATA_EVSIONE` | `done` se il task ha una data di completamento, `open` se non ce l'ha |
| `due_at` | `FACT_TASK.DATA_ASSEGNAZIONE` | la scadenza: nonostante il nome, `DATA_ASSEGNAZIONE` contiene la data di scadenza del task |
| `completed_at` | `FACT_TASK.DATA_EVSIONE` | quando il task è stato completato |
| `modified_at` | `FACT_TASK.ULTIMA_MODIFICA` | l'ultima modifica |
| `deleted` | `FACT_TASK.CANCELLATO` | se il task è eliminato |
| `type_id` | `FACT_TASK.TYPE_ID` | il tipo del task, come lo dà la vista |
| `assignee_user_id` | `FACT_TASK.ID_USER` | l'assegnatario, quando è un utente |
| `assignee_group_id` | `FACT_TASK.ID_GROUP` | l'assegnatario, quando è un gruppo |
| `community_id` | `DATAMART_STATI_ACTUAL_CORE.ID_COMMUNITY` | la community del post |
| `community_name` | `DATAMART_STATI_ACTUAL_CORE.NOME_COMMUNITY` | il suo nome |
| `assignee_first_name` | `DIM_UTENTE.NOME_UTENTE` | nome dell'utente assegnatario; solo con `--names` |
| `assignee_last_name` | `DIM_UTENTE.COGNOME_UTENTE` | cognome; solo con `--names` |
| `assignee_email` | `DIM_UTENTE.EMAIL` | email; solo con `--names` |
| `assignee_group_name` | `DIM_GROUP.NOME_GROUP` | nome del gruppo assegnatario; solo con `--names` |

`task_id`, `post_id`, `assignee_user_id` e `assignee_group_id` sono gli stessi id dell'API di
Interacta, quindi un task trovato qui si può aprire con l'API o nell'applicazione web, se il
proprio utente può vederlo: il datamart contiene i task di tutte le community, mentre l'API e
l'applicazione web mostrano solo quelli delle community a cui si ha accesso.

Un campo vuoto è `null` in JSON e una cella vuota nelle tabelle e nel CSV. `community_id` e
`community_name` sono vuoti quando il post del task non è nella vista degli stati dei post; il
task viene elencato comunque.

```json
{
  "task_id": 42,
  "post_id": 142,
  "title": "Example task",
  "state": "open",
  "due_at": "2030-01-31T10:30:00+01:00",
  "completed_at": null,
  "modified_at": "2030-01-30T09:15:02+01:00",
  "deleted": false,
  "type_id": 1,
  "assignee_user_id": 11,
  "assignee_group_id": null,
  "community_id": 7,
  "community_name": "Example community"
}
```

## Scegliere i campi { #choose-the-fields }

`--fields` accetta i nomi dei campi da mostrare, separati da virgole, su `tasks list` e `tasks get`:

```bash
pynteracta-dtm tasks list --state open --fields title,due_at
pynteracta-dtm tasks get 42 --fields title,state --output json
pynteracta-dtm tasks list --names --fields task_id,assignee_email --export example_tasks.csv
```

Da BigQuery si leggono solo le colonne che servono a quei campi, ai filtri e all'ordinamento. I campi
escono nell'ordine in cui sono chiesti, nella tabella, in JSON e nel file esportato. Maiuscole e
minuscole, spazi attorno ai nomi, nomi vuoti e ripetizioni non contano. I task restano ordinati per
`task_id`, e i filtri funzionano anche su campi non chiesti.

Senza `--fields`, la tabella di `tasks list` mostra solo questi campi, per restare leggibile:

`task_id`, `post_id`, `title`, `state`, `due_at`, `assignee_user_id`, `assignee_group_id`,
`community_id`

e, con `--names`, anche i quattro campi dei nomi. JSON, file esportati e `tasks get` hanno tutti i
campi.

`--fields` non mostra mai più di quanto si potrebbe vedere senza. Il comando esce con 2 prima di ogni
richiesta, e dice quale campo e perché, quando un campo non esiste, è
[nascosto](#names-only-on-request) dal profilo, o è un campo dei nomi e manca `--names`; anche quando
l'elenco non contiene nessun nome.

## Nomi solo su richiesta { #names-only-on-request }

Nomi ed email degli assegnatari sono dati personali. Senza `--names` i comandi non leggono affatto
le viste di utenti e gruppi, e i quattro campi dei nomi restano fuori. Vanno chiesti solo quando
servono; a un coding agent si indica di usare `--names` solo quando la persona lo
chiede.

Le colonne elencate in `hidden_columns` del profilo non vengono mai lette né mostrate. Un nome in
quell'elenco può essere il nome di un campo, come `assignee_email`, o il nome di una colonna, come
`EMAIL`, in maiuscolo o minuscolo. Nascondere `DATA_EVSIONE` nasconde sia `completed_at` sia
`state`. Un filtro funziona anche su un campo nascosto, e se tutti i campi sono nascosti il
comando esce con 2.

## Date e fusi orari { #dates-and-time-zones }

Il datamart conserva le date in UTC. Sullo schermo, nella tabella e in JSON, i comandi le mostrano
con il loro offset nel fuso orario della macchina, o in quello indicato con `--timezone` (un nome
IANA come `Europe/Rome` o `UTC`). Lo stesso fuso serve a leggere le date dei filtri che non hanno
offset.

In un'esportazione le date sono in UTC con il loro offset, salvo che si indichi `--timezone`; in
Parquet sono timestamp con quel fuso orario.

## Righe sullo schermo ed esportazione { #rows-on-screen-and-export }

Sullo schermo `tasks list` mostra al massimo `max_rows` task del profilo (`--max-rows` può solo
mostrarne di meno); quando ce ne sono di più, un avviso sullo standard error dice quanti sono e
suggerisce `--export`.

`--export PATH` scrive in un file tutti i task che corrispondono, oltre `max_rows`, in CSV, JSON,
YAML o Parquet, secondo l'estensione o `--export-format`; le colonne hanno il nome dei campi, e i
campi nascosti restano fuori. Lo standard output resta vuoto e un riepilogo va sullo standard
error.

```bash
pynteracta-dtm tasks list --state open --export example_open_tasks.csv
pynteracta-dtm tasks list --names --export example_tasks.parquet --timezone Europe/Rome
```

## Costi e controlli { #cost-and-checks }

Prima di leggere, i comandi controllano dai metadati, senza costi, che le viste abbiano le colonne
e i tipi attesi. Se la piattaforma toglie una colonna o ne cambia il tipo, si fermano con codice di
uscita 7 e indicano la vista, la colonna e i tipi atteso e trovato: serve una versione più
recente di `pynteracta-dtm` per leggerle. Le colonne aggiunte alle viste non contano.

La query segue poi le regole della [lettura](reading.md): un dry run, il tetto di
`max_bytes_billed` e un job senza tabella di destinazione. I valori dei filtri viaggiano come
parametri della query, mai dentro il testo SQL.

## Da Python { #from-python }

```python
from datetime import UTC, datetime
from pathlib import Path

from pynteracta_dtm import tasks
from pynteracta_dtm.config import resolve_profile

profile = resolve_profile("example")

result = tasks.list_tasks(profile, tasks.TaskFilter(state="open", community_ids=(7,)))
for task in result.tasks:
    print(task.task_id, task.due_at)

task = tasks.get_task(profile, 42)
due = tasks.list_tasks(profile, fields=("task_id", "due_at"))
for page in tasks.iter_tasks(profile, tasks.TaskFilter(modified_since=datetime(2030, 1, 1, tzinfo=UTC))):
    print(len(page))
tasks.export_tasks(profile, Path("example_tasks.parquet"))
```

`list_tasks` restituisce una `TaskList` con i task, il totale, se l'elenco è stato tagliato dal
suo `limit`, i campi nascosti, l'id del job e i byte. L'argomento `fields` vale per
tutte e quattro le funzioni. Senza `limit` restituisce tutti i task:
`max_rows` vale solo sullo schermo. Le date sono con fuso orario, in UTC. Le funzioni non stampano
né leggono mai dal terminale. Uno schema di vista sbagliato solleva `ViewSchemaError`, un task
mancante `TaskNotFoundError`, un filtro non valido `TaskFilterError`, una scelta di `fields` non
ammessa `FieldSelectionError`; si veda
l'[API dei task](../api/tasks.md).

## Log { #logs }

I log riportano l'id del job, i byte, il numero di righe e i nomi dei filtri usati. Non contengono
mai il testo SQL, i valori dei filtri o le righe.

## Codici di uscita { #exit-codes }

Oltre ai [codici di uscita della configurazione](../getting-started/configuration.md#exit-codes):

| Codice | Significato |
| --- | --- |
| 1 | `tasks get`: il task non esiste; non si può scrivere il file dell'esportazione |
| 2 | una data, un id, uno stato o un fuso orario che non si riesce a leggere; `--due-from` dopo `--due-to`; tutti i campi nascosti; un campo di `--fields` che non esiste, è nascosto o richiede `--names`, o nessun campo; formato di esportazione sconosciuto |
| 3 | manca `project` o `read_dataset`; manca la libreria per l'esportazione |
| 4 | sessione Google mancante, scaduta o revocata: eseguire `pynteracta-dtm auth login` |
| 5 | una vista mancante o negata, errore di BigQuery o di rete |
| 6 | la query elaborerebbe più byte di `max_bytes_billed`, oppure BigQuery l'ha fermata al tetto |
| 7 | una vista non ha le colonne attese, oppure una riga non è valida |
