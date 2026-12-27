# Lettura { #reading }

I comandi `query` e `preview` leggono dati dal datamart: `query` esegue una query SQL scritta da
chi lo usa, `preview` mostra alcune righe di una tabella o di una vista. Entrambi possono scrivere
le righe in un file invece che sullo schermo.

Leggere è l'unica cosa che questi comandi fanno. Ogni query viene controllata due volte prima di
partire, e ogni query parte con un tetto ai byte fatturati. Serve una sessione Google per il
profilo; si veda [autenticazione](../getting-started/authentication.md).

Per leggere i task di tutte le community non serve scrivere una query: i comandi
[tasks](tasks.md) li restituiscono come record tipizzati.

Gli esempi che seguono usano i valori finti del profilo della pagina
[configurazione](../getting-started/configuration.md): progetto `example-project`, dataset di
lettura `example_read`, dataset personalizzato `example_custom`.

## Eseguire una query { #run-a-query }

```bash
pynteracta-dtm query "SELECT example_id, example_name FROM EXAMPLE_TABLE LIMIT 5"
pynteracta-dtm query --file example_query.sql
cat example_query.sql | pynteracta-dtm query --file -
pynteracta-dtm --output json query "SELECT example_id FROM EXAMPLE_TABLE"
```

Il SQL si passa come argomento oppure con `--file PATH` (`-` legge lo standard input), non in
entrambi i modi. Le tabelle indicate senza dataset si cercano nel dataset di lettura del profilo;
per leggere dal dataset personalizzato si scrive `` `example_custom.example_view` ``.

### Solo letture { #only-reads }

Una query deve essere una sola lettura: una `SELECT`, eventualmente con `WITH` e operazioni
insiemistiche come `UNION ALL`. Tutto il resto viene rifiutato con codice di uscita 2 prima che
si crei un job: `INSERT`, `UPDATE`, `DELETE`, `MERGE`, `CREATE`, `DROP`, `CALL`, script, più
istruzioni separate da `;` e testo che non si riesce ad analizzare. Il controllo avviene due
volte:

1. sul computer, analizzando il SQL con il dialetto di BigQuery;
2. su BigQuery, con un dry run che deve riportare una `SELECT`.

Un errore di sintassi trovato da BigQuery, come una colonna sconosciuta, dà codice di uscita 5 con
il motivo indicato da BigQuery.

### Il tetto ai byte fatturati { #the-cap-on-the-bytes-billed }

Prima dell'esecuzione, il dry run stima i byte che la query elaborerebbe. Se la stima supera
`max_bytes_billed` del profilo (1 GiB se non indicato), la query non parte e il comando esce con 6,
stampando la stima e il tetto. Anche il job porta con sé il tetto, quindi BigQuery lo ferma se
fatturerebbe di più; anche in questo caso il codice di uscita è 6.

Per alzare il tetto per un solo comando si usa l'opzione globale:

```bash
pynteracta-dtm --max-bytes-billed 2147483648 query --file example_query.sql
```

### Solo la stima { #estimate-only }

`--dry-run` esegue i due controlli e stampa la stima, senza eseguire la query e senza far pagare
nulla:

```bash
pynteracta-dtm query --dry-run "SELECT example_id FROM EXAMPLE_TABLE"
pynteracta-dtm --output json query --dry-run "SELECT example_id FROM EXAMPLE_TABLE"
```

```json
{
  "statement_type": "SELECT",
  "estimated_bytes": 104857600,
  "limit": 1073741824,
  "over_limit": false
}
```

Nella tabella i byte hanno un'unità, come `100.0 MiB` e `1.0 GiB`; in JSON sono numeri interi.
Una stima oltre il tetto compare con `over_limit` a `true` e codice di uscita 0: non è partito
nulla. `--dry-run` non si può combinare con `--export` (codice di uscita 2).

### Righe sullo schermo { #rows-on-the-screen }

Sullo schermo una query mostra al massimo `max_rows` righe (100 se non indicato, dal profilo).
L'opzione del comando `--max-rows N` ne mostra di meno; non ne mostra mai più di quante il profilo
consenta. Quando alcune righe restano fuori, un avviso sullo standard error dice quante sono:

```text
Warning: showing 100 of 2500 rows; use --export to write them all
```

Due opzioni hanno lo stesso nome, in punti diversi, ed entrambe possono solo rendere il limite più
stretto:

- l'opzione **globale**, prima del comando (`pynteracta-dtm --max-rows 20 query …`), e la
  variabile `PYNTERACTA_DTM_MAX_ROWS` abbassano `max_rows` del profilo: vale il valore più basso,
  quindi `--max-rows 500` con `max_rows = 100` nel file mostra comunque 100 righe;
- l'opzione **del comando**, dopo il comando (`pynteracta-dtm query --max-rows 5 …`), lo abbassa
  per quel comando.

Per mostrare più righe si alza `max_rows` nel file di configurazione con `config set max_rows`.

## Anteprima di una tabella o di una vista { #preview-a-table-or-view }

```bash
pynteracta-dtm preview EXAMPLE_TABLE
pynteracta-dtm preview --max-rows 3 EXAMPLE_VIEW
pynteracta-dtm preview --dataset custom example_view
```

`preview` mostra le prime 10 righe (oppure `--max-rows N`, mai più di `max_rows`) di una tabella o
di una vista del dataset di lettura, o del dataset personalizzato con `--dataset custom`. Il nome
va dato da solo, senza progetto né dataset.

- Una **tabella** si legge direttamente attraverso l'API di BigQuery: non parte nessuna query e
  non si paga nulla.
- Una **vista** (o qualsiasi altro oggetto) si legge con una query limitata alle righe richieste,
  che passa dallo stesso dry run e dallo stesso tetto di `query`. Anche dal suo risultato si tolgono
  le colonne nascoste, perché lo schema che BigQuery conserva per una vista può non avere le
  colonne aggiunte in seguito alle sue tabelle.

Quando l'oggetto ha più righe di quante l'anteprima ne mostri, un avviso sullo standard error dice
quante sono; `preview --export` scrive solo le righe dell'anteprima, quindi per scriverle tutte si
usa `query --export`.

Un oggetto che manca dà codice di uscita 5 con il dataset e il nome; `--dataset custom` senza
`custom_dataset` nel profilo dà codice di uscita 3.

### Scegliere le colonne { #choose-the-columns }

`--fields` accetta i nomi delle colonne da mostrare, separati da virgole:

```bash
pynteracta-dtm preview EXAMPLE_TABLE --fields example_name,example_id
pynteracta-dtm preview EXAMPLE_TABLE --fields example_name,example_id --export example_rows.csv
```

Da BigQuery si leggono solo quelle colonne, e solo quelle si mostrano e si esportano, nell'ordine in
cui sono chieste. I nomi si confrontano senza badare a maiuscole e minuscole, e solo sulle colonne di
primo livello: una colonna annidata arriva intera. Spazi attorno ai nomi, nomi vuoti e ripetizioni si
ignorano.

Una colonna che non esiste o che è [nascosta](#hidden-columns), e un elenco senza nessun nome, escono
con 2: il messaggio dice quale colonna e perché, e nessuna riga viene letta. Per una colonna che non
esiste elenca anche quelle che si possono chiedere, senza quelle nascoste.

Per una vista del dataset personalizzato, le colonne che si possono chiedere sono quelle che
BigQuery ne riporta. Possono restare indietro rispetto a ciò che la vista restituisce, quando è
cambiato qualcosa che la vista legge: si veda
[Colonne che BigQuery non ha aggiornato](views.md#columns-that-bigquery-has-not-updated).

### Colonne nascoste { #hidden-columns }

Quando lo strumento è usato da un AI agent, le righe che mostra arrivano
al modello. La chiave `hidden_columns` del profilo elenca le colonne che `preview` non mostra né
esporta mai:

```toml
[profiles.example]
hidden_columns = ["example_email", "example_phone"]
```

```bash
pynteracta-dtm config set hidden_columns "example_email,example_phone"
pynteracta-dtm --hidden-columns "example_email" preview EXAMPLE_TABLE
```

I nomi si confrontano senza badare a maiuscole e minuscole, e solo sulle colonne di primo livello;
i nomi che l'oggetto non ha vengono ignorati. Se tutte le colonne dell'oggetto sono nascoste, il
comando esce con 2. `hidden_columns` vale per `preview`; una query mostra le colonne che seleziona.

L'opzione globale `--hidden-columns` e la variabile `PYNTERACTA_DTM_HIDDEN_COLUMNS` possono solo
renderle più strette: le colonne nascoste sono l'unione di file, variabile e opzione, e un valore
vuoto non ne toglie nessuna. Solo il file di configurazione può mostrare di nuovo una colonna.

Questi limiti proteggono dal mostrare dati per errore o per scorciatoia; non sono una barriera di
sicurezza. Chi può eseguire comandi può comunque cambiare il profilo con `config set`, scegliere un
altro file o un altro profilo con `--config-file` e `--profile`, oppure selezionare la colonna in
una `query`.

## Scrivere le righe in un file { #write-the-rows-to-a-file }

`--export PATH` scrive le righe in un file invece che sullo schermo; lo standard output resta vuoto
e un riepilogo va sullo standard error:

```bash
pynteracta-dtm query --export example_rows.csv --file example_query.sql
pynteracta-dtm preview --export example_rows.parquet EXAMPLE_TABLE
pynteracta-dtm query --export example_rows.out --export-format json "SELECT 1 AS example_one"
```

```text
Wrote 2500 rows to example_rows.csv (csv)
```

Il formato si ricava dall'estensione: `.csv`, `.json`, `.yaml` o `.yml`, `.parquet`;
`--export-format` lo sceglie per qualsiasi altro nome. Un formato sconosciuto dà codice di uscita 2
prima di ogni richiesta a BigQuery.

- `query --export` scrive **tutte** le righe del risultato, pagina per pagina: la memoria resta
  costante e `max_rows` non si applica. Il tetto ai byte fatturati invece sì.
- `preview --export` scrive le righe dell'anteprima, senza le colonne nascoste.

Le cartelle mancanti e un file temporaneo accanto alla destinazione si creano prima che parta la
query, quindi un percorso su cui non si può scrivere dà codice di uscita 1 senza avviare nessuna
query. Un file esistente viene sostituito solo quando quello nuovo è completo, e ne conserva i
permessi; un file nuovo prende i permessi abituali dati dalla propria umask. Se la query o la
scrittura falliscono, il vecchio file resta com'era, e le cartelle create per l'esportazione si
eliminano se vuote.

### Formati { #formats }

| Formato | Contenuto | Richiede |
| --- | --- | --- |
| `csv` | intestazione con i nomi delle colonne, una linea per riga | nulla |
| `json` | un array di oggetti, uno per riga | nulla |
| `yaml` | un elenco di mappe, una per riga | l'extra `yaml` (`ruamel.yaml`) |
| `parquet` | colonne tipizzate, record annidati ed elenchi conservati | l'extra `parquet` (`pyarrow`) |

Gli extra si installano con `pip install 'pynteracta-dtm[yaml]'`, `[parquet]`, oppure `[export]`
per entrambi; si veda [installazione](../getting-started/installation.md). Senza la libreria,
l'esportazione esce con 3 prima di ogni richiesta a BigQuery e dice cosa installare.

I valori si scrivono come segue; `--output json` sullo schermo usa la colonna JSON:

| Tipo BigQuery | CSV e tabella sullo schermo | JSON e YAML | Parquet |
| --- | --- | --- | --- |
| `NULL` | vuoto | `null` | null |
| `BOOL` | `true` / `false` | booleano | boolean |
| `INT64`, `FLOAT64` | numero | numero | int64, double |
| `FLOAT64` NaN e infiniti | `NaN`, `Infinity`, `-Infinity` | gli stessi, come testo | double |
| `NUMERIC`, `BIGNUMERIC` | testo | testo, per conservare ogni cifra | decimal |
| `STRING`, `JSON`, `GEOGRAPHY` | testo | testo | string |
| `BYTES` | base64 | base64 | binary |
| `DATE`, `TIME`, `DATETIME` | ISO 8601 | testo ISO 8601 | date, time, timestamp |
| `TIMESTAMP` | ISO 8601 con offset | testo ISO 8601 con offset | timestamp in UTC |
| `RECORD`, ripetuti | JSON compatto | oggetti ed elenchi annidati | struct, list |

Un valore che non entra nel suo tipo Parquet, come un `BIGNUMERIC` oltre le 38 cifre intere, ferma
l'esportazione con codice di uscita 2 e lascia il vecchio file com'era; in quel caso si usa un
altro formato.

## Da Python { #from-python }

Le stesse funzioni sono disponibili dalla libreria; si vedano l'[API di lettura](../api/reading.md)
e l'[API di esportazione](../api/export.md):

```python
from pathlib import Path

from pynteracta_dtm import export, reading
from pynteracta_dtm.config import resolve_profile

profile = resolve_profile("example")
plan = reading.dry_run(profile, "SELECT example_id FROM EXAMPLE_TABLE")
result = reading.run_query(profile, "SELECT example_id FROM EXAMPLE_TABLE", max_rows=10)
for row in result.rows:
    print(row["example_id"])

rows = reading.preview(profile, "EXAMPLE_TABLE", fields=("example_name", "example_id"))
export.export_query(profile, "SELECT * FROM EXAMPLE_TABLE", Path("example_rows.parquet"))
```

`run_query` senza `max_rows` restituisce tutte le righe. Le funzioni non stampano né leggono mai
dal terminale; gli errori derivano da `DtmError`: `QueryRejectedError`, `CostLimitError`,
`PreviewError`, `FieldSelectionError` per `fields` ed `ExportFormatError`, oltre a quelli del [catalogo](catalog.md#from-python).

## Log { #logs }

I log di questi comandi riportano l'id del job, i byte elaborati e fatturati, il numero di righe e
l'esito. Non contengono mai il testo SQL, le righe o il percorso dell'esportazione.

## Codici di uscita { #exit-codes }

Oltre ai [codici di uscita della configurazione](../getting-started/configuration.md#exit-codes):

| Codice | Significato |
| --- | --- |
| 1 | non si può scrivere il file dell'esportazione |
| 2 | il SQL non è una sola lettura; SQL dato sia come argomento sia con `--file`, o in nessuno dei due modi; `--dry-run` con `--export`; formato di esportazione sconosciuto o valore che Parquet non può contenere; tutte le colonne nascoste; una colonna di `--fields` nascosta o che non esiste, o nessuna colonna |
| 3 | manca `project` o `read_dataset`; `--dataset custom` senza `custom_dataset`; manca la libreria per l'esportazione |
| 4 | sessione Google mancante, scaduta o revocata: eseguire `pynteracta-dtm auth login` |
| 5 | oggetto mancante o negato, query rifiutata da BigQuery, errore di BigQuery o di rete |
| 6 | la query elaborerebbe più byte di `max_bytes_billed`, oppure BigQuery l'ha fermata al tetto |
