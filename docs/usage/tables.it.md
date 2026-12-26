# Tabelle { #tables }

Una **tabella materializzata** è una copia di una vista personalizzata, salvata come tabella del
dataset personalizzato. Report e cruscotti leggono la copia, più veloce ed economica che eseguire la
vista ogni volta, e una copia presa ogni giorno conserva lo storico di dati che il datamart mostra
solo come sono oggi.

Ogni tabella è dichiarata da un file del [repository dei contenuti](views.md), accanto alle viste.
Due comandi lavorano sulle dichiarazioni:

- `tables check` controlla le dichiarazioni, con un dry run che non costa nulla;
- `tables materialize` scrive le tabelle, dopo che si è visto cosa farà e lo si è confermato.

I comandi richiedono una sessione Google per il profilo; si veda [autenticazione](../getting-started/authentication.md). Gli
esempi qui sotto usano i valori finti del profilo della pagina di [configurazione](../getting-started/configuration.md): progetto
`example-project`, dataset di lettura `example_read`, dataset personalizzato `example_custom`.

## Dichiarare una tabella { #declare-a-table }

`content init` crea la cartella `tables/` del repository dei contenuti, anche in un repository
preparato in precedenza. Una tabella è un file, `tables/<nome della tabella>.toml`: il nome del file
senza `.toml` è il nome della tabella nel dataset personalizzato.

```toml
# tables/example_open_tasks_daily.toml
source = "example_open_tasks"
mode = "history"
description = "Open tasks of the example community, one copy per day"
timezone = "Europe/Rome"
retention_days = 400
```

| Chiave | Significato | Predefinito |
| --- | --- | --- |
| `source` | la vista da copiare: un file di `views/`, pubblicato uguale al suo file | obbligatoria |
| `mode` | `"replace"` o `"history"` | obbligatoria |
| `description` | la descrizione della tabella in BigQuery | nessuna |
| `max_bytes_billed` | tetto ai byte fatturati dalla copia; può solo abbassare quello del profilo | quello del profilo |
| `date_column` | solo `history`: la colonna con il giorno di ogni copia | `snapshot_date` |
| `timezone` | solo `history`: il fuso orario del giorno, come `Europe/Rome` | `UTC` |
| `retention_days` | solo `history`: quanti giorni di storico BigQuery conserva | tutti |

Altre chiavi non sono valide. Una tabella e una vista non possono avere lo stesso nome. La copia
legge tutte le colonne della vista di origine: per copiare meno colonne, o per rinominarle, si
scrive un'altra vista.

### Le due modalità { #the-two-modes }

- **`replace`**: ogni esecuzione sostituisce l'intera tabella con le righe della vista. La tabella
  può accogliere qualsiasi nuova colonna della vista; il piano mostra le colonne che cambiano.
- **`history`**: la tabella è partizionata per giorno su `date_column`, che lo strumento aggiunge
  davanti alle colonne della vista. Ogni esecuzione scrive il giorno di oggi in `timezone`, e
  sostituisce solo quel giorno: lanciarla due volte nello stesso giorno lascia una copia, non due.
  Non c'è un'opzione per scrivere un altro giorno.

Uno storico accetta solo nuove colonne. Se la vista toglie una colonna o ne cambia il tipo, la
tabella viene rifiutata: si scrive una nuova vista, o si modifica la tabella a mano. Una volta che
una tabella esiste, la sua modalità e la sua colonna della data non possono cambiare: servirebbe una
nuova tabella, e lo strumento non ne elimina mai una.

### Per quanto si conserva lo storico { #how-long-the-history-is-kept }

Con `retention_days`, BigQuery elimina i giorni più vecchi di quel numero; cambiare il valore cambia
la scadenza delle partizioni, e toglierlo conserva ogni giorno da quel momento in poi. Senza, ogni
giorno si conserva.

Se il dataset personalizzato ha una **scadenza predefinita** per le sue partizioni, BigQuery la
applica alle tabelle storiche senza `retention_days`, e lo strumento la mantiene: togliere
`retention_days` riporta a quella scadenza predefinita invece di conservare ogni giorno. Una
scadenza predefinita del dataset per le sue tabelle si applica alle tabelle che lo strumento crea,
qualunque cosa dica la dichiarazione. Conviene chiedere a chi gestisce il dataset.

## Controllare le dichiarazioni { #check-the-declarations }

```bash
pynteracta-dtm tables check
pynteracta-dtm tables check example_open_tasks_daily
pynteracta-dtm --output json tables check
```

`tables check` legge le dichiarazioni e, per ciascuna, esegue un dry run di una lettura della vista
di origine con il tetto della tabella. Non scrive nulla. Una dichiarazione non è valida se una
chiave è sbagliata, se la vista di origine non ha un file, se BigQuery rifiuta il dry run, o se la
vista restituisce già una colonna con il nome della colonna della data; il comando allora esce con
7. Una stima oltre il tetto è un avviso, come lo è una colonna che cambia rispetto alla tabella
esistente.

```json
{
  "tables": [
    {
      "name": "example_open_tasks_daily",
      "outcome": "valid",
      "reason": null,
      "warnings": []
    }
  ]
}
```

## Materializzare le tabelle { #materialize-the-tables }

```bash
pynteracta-dtm tables materialize --dry-run
pynteracta-dtm tables materialize
pynteracta-dtm tables materialize example_open_tasks_daily
```

`tables materialize` scrive le tabelle, tutte o solo quelle indicate. Prima prepara un piano, con
soli metadati e dry run; poi chiede una volta conferma e scrive.

| Opzione | Significato |
| --- | --- |
| `--dry-run` | mostra il piano, non chiede nulla e non scrive nulla |
| `--yes`, `-y` | non chiede conferma; controlli e rifiuti restano validi |

Senza un terminale interattivo, o con l'uscita JSON (`--output json` o la variabile
`PYNTERACTA_DTM_OUTPUT`), la domanda non si può fare: si usa `--yes` o `--dry-run`.

Una copia può durare molti minuti: a terminale, una riga mostra
l'[avanzamento](../getting-started/configuration.md#progress), con il nome della tabella e il tempo
trascorso.

### Permessi { #permissions }

L'account ha bisogno di questi permessi sul dataset personalizzato:

```text
bigquery.tables.create
bigquery.tables.get
bigquery.tables.list
bigquery.tables.update
bigquery.tables.updateData
```

e di questo sul progetto, per eseguire i dry run e i job di copia:

```text
bigquery.jobs.create
```

Deve anche poter leggere le viste di origine e ciò che usano. Il permesso di eliminare non serve:
il comando non elimina mai nulla.

### Il piano { #the-plan }

| Azione | Significato |
| --- | --- |
| `create` | la tabella non esiste |
| `update` | la tabella è stata creata da questo strumento, e viene riscritta |
| `invalid` | la dichiarazione non supera i controlli di `tables check` |
| `refused` | la scrittura toccherebbe qualcosa da proteggere |
| `over_limit` | la copia elaborerebbe più byte del tetto della tabella |

Per ogni tabella il piano mostra la vista di origine, la modalità, il giorno che uno storico
scriverà, la stima dei byte e il tetto, poi le colonne che cambiano e cosa cambia nella
dichiarazione (`source`, `timezone`, `description`, `retention_days`). Non mostra mai righe di dati.
Nella tabella i byte hanno un'unità, come `1.0 GiB`; in JSON sono numeri interi.

**Se anche una sola tabella non è `create` o `update`, non si scrive nulla**: il comando esce con 7
se una non è valida, altrimenti con 9 se una è rifiutata, altrimenti con 6. Per scrivere le altre,
le si indica per nome.

### Cosa è protetto { #what-is-protected }

Ogni tabella creata da questo comando porta un'etichetta BigQuery, `pynteracta-dtm`, che permette
allo strumento di riconoscerla. Non va modificata.

- Una tabella **senza dichiarazione** non viene mai toccata, anche quando la sua dichiarazione è
  stata tolta.
- Un nome che appartiene a una vista, o a una tabella che questo strumento non ha creato, è un
  conflitto: la tabella viene rifiutata, con qualsiasi opzione.
- La **vista di origine** deve essere pubblicata uguale al suo file e portare il contrassegno di
  `views deploy`. Altrimenti la tabella viene rifiutata: si confronta la vista con `views diff` e la
  si pubblica con `views deploy`.
- Se la tabella o la vista di origine cambiano tra il piano e la scrittura, la scrittura viene
  rifiutata.

Una tabella viene scritta sul posto: la sua descrizione e il contrassegno vengono aggiornati, e le
righe sono sostituite da un job di query che copia la vista. Le etichette impostate da altri
restano.

### Quando un'esecuzione si ferma { #when-a-run-stops }

Ogni scrittura viene inviata una volta, e mai ritentata in automatico. Al primo problema il comando
si ferma: le tabelle successive non vengono tentate, e quelle già scritte restano. Il report
finale riporta, per ogni tabella, l'esito, il giorno, le righe scritte, i byte fatturati e l'id del
job di copia:

| Esito | Significato |
| --- | --- |
| `created`, `updated` | scritta |
| `refused` | cambiata, o comparsa, dopo il piano |
| `failed` | BigQuery ha rifiutato la scrittura, o il job di copia è finito con un errore: i dati non sono cambiati |
| `uncertain` | nessuna risposta chiara: la scrittura può essere avvenuta |
| `not_attempted` | l'esecuzione si è fermata prima |

Dopo una scrittura `uncertain` il comando legge una volta il job di copia e riporta ciò che trova:
`succeeded`, `failed`, `running` o `unknown`. Si controllano la tabella e il job prima di
rilanciare il comando. Rilanciarlo non duplica le righe: sostituisce la stessa tabella, o lo stesso
giorno di uno storico.

### Da un timer { #from-a-timer }

Uno storico richiede un'esecuzione al giorno. Un timer di systemd, o cron, può lanciare il comando
con `--yes` dopo che qualcuno ha visto il piano:

```ini
# ~/.config/systemd/user/example-tables.service
[Service]
Type=oneshot
ExecStart=%h/.local/bin/pynteracta-dtm --profile example --output json tables materialize --yes
```

```ini
# ~/.config/systemd/user/example-tables.timer
[Timer]
OnCalendar=*-*-* 06:00
Persistent=true

[Install]
WantedBy=timers.target
```

Per scrivere una tabella su file dopo averla materializzata, si dichiara un'[esportazione](exports.md)
e si aggiunge `export run` alla stessa unità, dopo `tables materialize`.

Sul server la sessione del profilo sta in un file; si veda [autenticazione](../getting-started/authentication.md).
Lo standard output contiene un solo oggetto JSON con `tables`, `warnings` e, dopo le scritture,
`stopped` (perché l'esecuzione si è fermata, oppure `null`). Con `--dry-run`, o quando non si può
scrivere nulla, l'oggetto è il piano, e ogni `outcome` è `null`.

## Da Python { #from-python }

Le stesse funzioni sono disponibili dalla libreria; si veda l'[API delle tabelle](../api/tables.md):

```python
from pynteracta_dtm import materialize, tables
from pynteracta_dtm.config import resolve_profile
from pynteracta_dtm.exceptions import MaterializeStoppedError

profile = resolve_profile("example")
for result in tables.check_tables(profile):
    print(result.name, result.outcome, result.reason)

plan = materialize.plan_tables(profile, ["example_open_tasks_daily"])
if plan.executable and not plan.empty:
    try:
        report = materialize.materialize_tables(profile, plan)
    except MaterializeStoppedError as exc:
        report = exc.report
    for table in report.tables:
        print(table.name, table.outcome, table.rows)
```

`materialize_tables` solleva `MaterializePlanError`, prima di qualsiasi scrittura, per un piano che
non si può eseguire. Quando un'esecuzione si ferma solleva `MaterializeStoppedError`, o la sua
sottoclasse `UncertainMaterializeError` se non si sa se una scrittura è avvenuta; entrambe portano
il `report`. Le funzioni non stampano né leggono mai dal terminale.

## Log { #logs }

I log riportano nomi delle tabelle, id dei job, conteggi, righe scritte, byte ed esiti. Non
contengono mai le righe, il SQL, le descrizioni o i motivi dati da BigQuery. Ogni scrittura lascia
un evento con il dataset, la tabella, l'azione, il giorno, l'esito, l'id del job, le righe e i byte.

## Codici di uscita { #exit-codes }

In aggiunta ai [codici di uscita della configurazione](../getting-started/configuration.md#exit-codes):

| Codice | Significato |
| --- | --- |
| 1 | `tables materialize`: non confermato, o interrotto tra due tabelle |
| 2 | un nome senza dichiarazione; `tables materialize`: `--dry-run` con `--yes`, o una conferma che non si può chiedere |
| 3 | `project`, `custom_dataset` o `content_dir` mancante, oppure `content_dir` non è una cartella esistente |
| 4 | sessione Google mancante, scaduta o revocata: lanciare `pynteracta-dtm auth login` |
| 5 | errore di BigQuery o di rete; `tables materialize`: una scrittura che BigQuery ha rifiutato |
| 6 | `tables materialize`: una copia oltre il tetto, prima di scrivere o fermata da BigQuery |
| 7 | almeno una dichiarazione non è valida |
| 9 | `tables materialize`: rifiutato, per proteggere ciò che c'è |
| 10 | `tables materialize`: non si sa se una scrittura è avvenuta |
