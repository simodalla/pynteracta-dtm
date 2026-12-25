# Esportazioni { #exports }

Un'**esportazione** scrive le righe di una vista personalizzata, o di una
[tabella materializzata](tables.md), in un file sul computer che lancia il comando. Serve ai
programmi che non sanno leggere BigQuery: un foglio di calcolo, uno strumento di reportistica, uno
script che ogni mattina carica un file CSV.

Ogni esportazione è dichiarata da un file del [repository dei contenuti](views.md), accanto alle
viste e alle tabelle. Due comandi lavorano sulle dichiarazioni:

- `export check` controlla le dichiarazioni, con un dry run che non costa nulla;
- `export run` scrive i file, dopo aver mostrato cosa farà.

Su BigQuery non si scrive nulla: entrambi i comandi leggono soltanto. I comandi richiedono una
sessione Google per il profilo; si veda [autenticazione](../getting-started/authentication.md). Gli esempi qui sotto usano i valori finti del profilo della
pagina di [configurazione](../getting-started/configuration.md): progetto `example-project`, dataset di lettura `example_read`,
dataset personalizzato `example_custom`.

## Dichiarare un'esportazione { #declare-an-export }

`content init` crea la cartella `exports/` del repository dei contenuti, anche in un repository
preparato in precedenza. Un'esportazione è un file, `exports/<nome dell'esportazione>.toml`: il nome
del file senza `.toml` è il nome dell'esportazione, e del file che scrive.

```toml
# exports/example_open_tasks_daily.toml
source = "example_open_tasks"
format = "csv"
dated = true
timezone = "Europe/Rome"
```

| Chiave | Significato | Predefinito |
| --- | --- | --- |
| `source` | cosa esportare: una vista con un file in `views/`, o una tabella dichiarata in `tables/` | obbligatoria |
| `format` | `"csv"`, `"json"`, `"yaml"` o `"parquet"` | obbligatoria |
| `dated` | `true` mette il giorno dell'esecuzione nel nome del file | `false` |
| `timezone` | solo con `dated = true`: il fuso orario del giorno, come `Europe/Rome` | `UTC` |
| `max_bytes_billed` | tetto ai byte fatturati dalla lettura; può solo abbassare quello del profilo | quello del profilo |

Altre chiavi non sono valide. Una dichiarazione non può indicare una cartella o un percorso: chi
scrive il repository dei contenuti non decide dove vengono scritti i file sul disco. I file di
`exports/` che non finiscono con `.toml`, e le sue sottocartelle, sono ignorati.

### Cosa si esporta { #what-is-exported }

L'esportazione legge **ciò che è pubblicato** nel dataset personalizzato con il nome di `source`,
con tutte le sue colonne e tutte le sue righe, nell'ordine in cui BigQuery le restituisce. Prima di
esportare una vista la si pubblica con `views deploy`, e una tabella la si scrive con
`tables materialize`.

- Di una tabella si esporta tutto; di uno storico, ogni giorno. Per esportarne una parte, si scrive
  una vista che la filtra e si esporta quella vista.
- Per esportare meno colonne, o per rinominarle, si scrive un'altra vista.
- `hidden_columns` e `max_rows` non si applicano, come per `query --export`: nessuna riga viene
  mostrata sullo schermo, e le colonne le decide un file del repository dei contenuti.

### Il file { #the-file }

| Dichiarazione | File |
| --- | --- |
| senza `dated`, o `dated = false` | `<name>.<extension>` |
| `dated = true` | `<name>_<YYYY-MM-DD>.<extension>` |

L'estensione viene dal formato: `.csv`, `.json`, `.yaml`, `.parquet`. Il giorno è quello di oggi in
`timezone`, preso una volta sola quando si prepara il piano: un'esecuzione che finisce dopo
mezzanotte scrive comunque il file del giorno in cui è partita.

Ogni esecuzione sostituisce l'intero file con quel nome. Con `dated = true`, rilanciare nello
stesso giorno sostituisce il file di quel giorno, il giorno dopo si scrive un file nuovo, e i file
dei giorni precedenti restano come sono. Non c'è un'opzione per scrivere il file di un altro giorno.
Due esportazioni non possono scrivere lo stesso file: in quel caso non sono valide né l'una né
l'altra.

I valori sono scritti come da [`query --export`](reading.md#formats). YAML e Parquet richiedono gli
extra `yaml` e `parquet` (o `export`); si veda [installazione](../getting-started/installation.md).

## La cartella delle esportazioni { #the-export-directory }

I file sono scritti direttamente nella cartella che il profilo indica con `export_dir`:

```bash
pynteracta-dtm config set export_dir ~/example-exports
```

Come le altre chiavi del profilo, viene anche dalla variabile d'ambiente `PYNTERACTA_DTM_EXPORT_DIR`
e dall'opzione globale `--export-dir`; si veda [configurazione](../getting-started/configuration.md). `export run`
crea la cartella se manca, con le cartelle sopra di essa. `export check` non la usa.

## Controllare le dichiarazioni { #check-the-declarations }

```bash
pynteracta-dtm export check
pynteracta-dtm export check example_open_tasks_daily
pynteracta-dtm --output json export check
```

`export check` legge le dichiarazioni e, per ciascuna, esegue un dry run della lettura della sua
origine con il tetto dell'esportazione. Non scrive alcun file e non costa nulla. Una dichiarazione
non è valida se una chiave è sbagliata, se l'origine non ha né un file in `views/` né una
dichiarazione in `tables/`, se quel file non supera il proprio controllo, se BigQuery rifiuta il
dry run (per esempio perché l'origine non è pubblicata), o se un'altra esportazione scriverebbe lo
stesso file; il comando allora esce con 7. Una stima oltre il tetto è un avviso.

```json
{
  "exports": [
    {
      "name": "example_open_tasks_daily",
      "outcome": "valid",
      "reason": null,
      "warnings": []
    }
  ]
}
```

## Scrivere i file { #write-the-files }

```bash
pynteracta-dtm export run --dry-run
pynteracta-dtm export run
pynteracta-dtm export run example_open_tasks_daily
```

`export run` scrive i file, tutti o solo quelli indicati. Prima prepara un piano, con soli metadati
e dry run, e poi scrive. Non chiede conferma, e si comporta allo stesso modo con e senza un
terminale interattivo: non scrive nulla su BigQuery, il costo è limitato dal tetto ai byte, e un
file viene sostituito solo quando quello nuovo è completo. A terminale, una riga mostra
l'[avanzamento](../getting-started/configuration.md#progress), con il nome dell'esportazione e quante
sono in tutto.

| Opzione | Significato |
| --- | --- |
| `--dry-run` | mostra il piano e non scrive nulla, nemmeno la cartella delle esportazioni |

### Permessi { #permissions }

L'account deve poter leggere il dataset personalizzato, le origini e ciò che usano, e avere questo
permesso sul progetto, per eseguire i dry run e i job di lettura:

```text
bigquery.jobs.create
```

Non serve alcun permesso di scrittura su BigQuery.

### Il piano { #the-plan }

| Azione | Significato |
| --- | --- |
| `write` | la dichiarazione è valida e la stima sta entro il tetto |
| `invalid` | la dichiarazione non supera i controlli di `export check` |
| `over_limit` | la lettura elaborerebbe più byte del tetto dell'esportazione |

Per ogni esportazione il piano mostra l'origine e il suo tipo (vista o tabella), il formato, il
file, il giorno di un'esportazione datata, la stima dei byte e il tetto. Non mostra mai righe di
dati. Nella tabella i byte hanno un'unità, come `1.0 GiB`; in JSON sono numeri interi.

**Se anche una sola esportazione non è `write`, non si scrive nulla**: il comando esce con 7 se una
non è valida, altrimenti con 6. Per scrivere le altre, le si indica per nome.

### Quando l'origine non è quella del repository { #when-the-source-is-not-the-one-of-the-repository }

L'esportazione legge ciò che è pubblicato, anche quando non corrisponde al repository dei
contenuti. Il piano allora dà un **avviso** che dice cosa non va, e l'esportazione viene comunque
eseguita:

- una vista è diversa dal suo file, non è stata pubblicata da `views deploy`, o è stata modificata a
  mano dopo l'ultima pubblicazione: la si confronta con `views diff` e la si pubblica con
  `views deploy`;
- una tabella non è stata creata da `tables materialize`;
- l'oggetto pubblicato è di un altro tipo: una tabella dove il repository ha una vista, o una vista
  dove ha una tabella.

Se l'ente vuole la garanzia che si esporti solo SQL revisionato, si lancia
`views diff --exit-code` prima di `export run`, e ci si ferma quando non esce con 0.

### Quando un'esportazione fallisce { #when-an-export-fails }

Un'esportazione che fallisce non ferma le altre: sono letture indipendenti. Il suo file precedente
resta com'era, senza un file scritto a metà accanto. Il report finale riporta, per ogni
esportazione, l'esito, il file, le righe scritte, i byte fatturati e l'id del job di lettura:

| Esito | Significato |
| --- | --- |
| `written` | il file è stato scritto |
| `failed` | non scritto, con il motivo; il file precedente è invariato |
| `not_attempted` | l'esecuzione si è fermata prima |

Solo due cose fermano l'esecuzione: una sessione Google non più valida, perché le esportazioni
successive fallirebbero allo stesso modo, e un'interruzione da tastiera. Le letture possono essere
ritentate in automatico; rilanciare il comando dopo un errore riscrive gli stessi file.

### Da un timer { #from-a-timer }

Un'esportazione datata richiede un'esecuzione al giorno. Un timer di systemd, o cron, può
lanciarla; quando l'esportazione legge una tabella materializzata, si lancia prima
`tables materialize`, nella stessa unità:

```ini
# ~/.config/systemd/user/example-exports.service
[Service]
Type=oneshot
ExecStart=%h/.local/bin/pynteracta-dtm --profile example --output json tables materialize --yes
ExecStart=%h/.local/bin/pynteracta-dtm --profile example --output json export run
```

```ini
# ~/.config/systemd/user/example-exports.timer
[Timer]
OnCalendar=*-*-* 06:30
Persistent=true

[Install]
WantedBy=timers.target
```

Sul server la sessione del profilo sta in un file; si veda [autenticazione](../getting-started/authentication.md).
Lo standard output contiene un solo oggetto JSON con `directory`, `exports` e, dopo l'esecuzione,
`stopped` (perché l'esecuzione si è fermata, oppure `null`). Con `--dry-run`, o quando non si può
scrivere nulla, l'oggetto è il piano, e ogni `outcome` è `null`.

```json
{
  "directory": "/home/example/example-exports",
  "exports": [
    {
      "name": "example_open_tasks_daily",
      "source": "example_open_tasks",
      "source_kind": "view",
      "format": "csv",
      "file": "example_open_tasks_daily_2026-12-18.csv",
      "day": "2026-12-18",
      "estimated_bytes": 1000,
      "limit": 1073741824,
      "action": "write",
      "outcome": "written",
      "reason": null,
      "rows": 42,
      "bytes_billed": 10485760,
      "job_id": "example-job-1",
      "warnings": []
    }
  ],
  "stopped": null
}
```

## Dati personali nei file { #personal-data-in-the-files }

I file esportati contengono righe del datamart: ogni colonna che l'origine restituisce. **Possono
contenere dati personali**, e i limiti del profilo che proteggono lo schermo non valgono per loro:
`hidden_columns` e `max_rows` non si applicano.

- Ciò che esce lo decide il SQL della vista (per una tabella, della vista che copia), revisionato
  nel repository dei contenuti. Si esportano solo le colonne che servono.
- I file restano nella cartella delle esportazioni finché qualcuno non li elimina. Lo strumento
  **non elimina mai un file**: né quelli dei giorni precedenti, né quelli di un'esportazione la cui
  dichiarazione è stata tolta o ha cambiato `dated` o `format`. Con `dated = true` si accumula un
  file al giorno: è l'ente a decidere per quanto conservare i file, e a eliminare quelli vecchi con
  i propri mezzi.
- La cartella delle esportazioni va resa leggibile solo da chi deve leggere i file. Un file nuovo
  riceve i permessi abituali dati dalla umask; un file sostituito mantiene i propri.
- Lo strumento non mostra alcuna riga nel piano, nel report, nell'uscita JSON o nei log. Un
  coding agent vedrebbe le righe solo aprendo i file: la
  [guida per i coding agent](views.md#guide-for-coding-agents) gli dice di non farlo
  di propria iniziativa.

## Da Python { #from-python }

Le stesse funzioni sono disponibili dalla libreria; si veda l'[API delle esportazioni](../api/exports.md):

```python
from pynteracta_dtm import export_run, exports
from pynteracta_dtm.config import resolve_profile
from pynteracta_dtm.exceptions import ExportStoppedError

profile = resolve_profile("example")
for result in exports.check_exports(profile):
    print(result.name, result.outcome, result.reason)

plan = export_run.plan_exports(profile, ["example_open_tasks_daily"])
if plan.executable and not plan.empty:
    try:
        report = export_run.run_exports(profile, plan)
    except ExportStoppedError as exc:
        report = exc.report
    for item in report.exports:
        print(item.name, item.outcome, item.file, item.rows)
```

`plan_exports` non esegue alcun job e non tocca il disco. `run_exports` solleva `ExportPlanError`,
prima di qualsiasi job, per un piano che non si può eseguire, e `OSError` se la cartella delle
esportazioni non si può creare o scrivere. Un'esportazione che fallisce è un esito del report,
non un'eccezione; quando l'esecuzione si ferma solleva `ExportStoppedError`, che porta il `report`.
Le funzioni non stampano né leggono mai dal terminale.

## Log { #logs }

I log riportano nomi delle esportazioni, formati, id dei job, conteggi, righe scritte, byte ed
esiti. Non contengono mai le righe, il SQL, i percorsi dei file o i motivi dati da BigQuery. Ogni
esportazione lascia un evento con il suo nome, il formato, l'esito, l'id del job, le righe e i byte.

## Codici di uscita { #exit-codes }

In aggiunta ai [codici di uscita della configurazione](../getting-started/configuration.md#exit-codes):

| Codice | Significato |
| --- | --- |
| 1 | `export run`: la cartella delle esportazioni non si può creare o scrivere; la prima esportazione fallita non ha potuto scrivere il suo file, o è stata interrotta |
| 2 | un nome senza dichiarazione; `export run`: la prima esportazione fallita ha un valore che non entra in una colonna Parquet |
| 3 | `project`, `custom_dataset` o `content_dir` mancante, `content_dir` non è una cartella esistente, o la libreria di un formato non è installata; `export run`: `export_dir` mancante |
| 4 | sessione Google mancante, scaduta o revocata, anche durante l'esecuzione: lanciare `pynteracta-dtm auth login` |
| 5 | errore di BigQuery o di rete; `export run`: la prima esportazione fallita per BigQuery o per la rete |
| 6 | `export run`: una stima oltre il tetto nel piano, o la prima esportazione fallita perché BigQuery ha fermato il suo job al tetto |
| 7 | almeno una dichiarazione non è valida |

Dopo un'esecuzione, il codice è quello della **prima esportazione fallita, in ordine di nome**; una
sessione non più valida dà 4 anche quando un'altra esportazione è fallita prima.
