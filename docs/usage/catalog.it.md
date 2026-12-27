# Catalogo { #catalog }

I comandi `catalog` mostrano il contenuto del datamart: le tabelle e le viste dei dataset di un
[profilo](../getting-started/configuration.md), le colonne di ciascuna e, per le viste delle
singole community, il campo di Interacta a cui appartiene ogni colonna.

Leggono solo i metadati, attraverso l'API di BigQuery: non parte nessuna query, non si crea
nessun job e non si paga nulla. Serve una sessione Google per il profilo; si veda
[autenticazione](../getting-started/authentication.md).

Gli esempi che seguono usano i valori finti del profilo della pagina
[configurazione](../getting-started/configuration.md): progetto `example-project`, dataset di
lettura `example_read`, dataset personalizzato `example_custom`.

## I due dataset { #the-two-datasets }

Un profilo indica fino a due dataset:

- il dataset di **lettura** (`read_dataset`), con le tabelle e le viste fornite da Interacta;
- il dataset **personalizzato** (`custom_dataset`), dove l'ente tiene le proprie viste.

Di norma `catalog list` li guarda entrambi. `catalog schema` e `catalog fields` cercano solo nel
dataset di lettura, salvo con `--dataset custom`; non cercano mai in tutti e due.

## Elencare tabelle e viste { #list-tables-and-views }

```bash
pynteracta-dtm catalog list
pynteracta-dtm catalog list --dataset read
pynteracta-dtm --output json catalog list --dataset custom
```

Ogni riga riporta il dataset, il nome, il tipo BigQuery (`TABLE`, `VIEW`, `MATERIALIZED_VIEW`…) e
la data di creazione in UTC. Le righe sono ordinate per dataset (prima quello di lettura) e per
nome. Se il profilo non ha `custom_dataset` si elenca solo il dataset di lettura, e
`--dataset custom` fallisce con codice di uscita 3.

Se uno dei dataset da elencare manca o l'accesso è negato, il comando fallisce con codice di
uscita 5 e non scrive nulla sullo standard output: un elenco parziale potrebbe essere scambiato
per uno completo.

Con `--output json`, [prima o dopo il comando](../getting-started/configuration.md#output-format), lo
standard output è un array JSON:

```json
[
  {
    "dataset": "read",
    "dataset_id": "example_read",
    "name": "DATAMART_COMM1234_POST_M",
    "type": "VIEW",
    "created": "2026-01-02T03:04:05+00:00"
  }
]
```

## Mostrare le colonne di una tabella o di una vista { #show-the-columns-of-a-table-or-view }

```bash
pynteracta-dtm catalog schema DATAMART_COMM1234_POST_M
pynteracta-dtm catalog schema example_view --dataset custom
```

La tabella mostra nome, tipo, modalità (`NULLABLE`, `REQUIRED`, `REPEATED`) e descrizione di ogni
colonna. Le colonne annidate hanno una riga ciascuna, con il percorso puntato dalla radice dello
schema (`parent.child.leaf`). Con `--output json` le colonne restano annidate: ognuna ha un elenco
`fields` con le sue sottocolonne.

Per una vista del dataset personalizzato queste sono le colonne che BigQuery ne riporta. Possono
restare indietro rispetto a ciò che la vista restituisce, quando è cambiato qualcosa che la vista
legge: si veda
[Colonne che BigQuery non ha aggiornato](views.md#columns-that-bigquery-has-not-updated).

Il nome va dato da solo, senza progetto né dataset: un nome che contiene `.` risulta non trovato.
Un oggetto che manca, o di cui non si possono leggere i metadati, dà codice di uscita 5, con il
dataset e l'oggetto nel messaggio.

## Mappare i campi di una vista di community { #map-the-fields-of-a-community-view }

Interacta fornisce una vista per ogni community, chiamata `DATAMART_COMM<id>_POST_M`, dove `<id>`
è l'id della community. Oltre a un gruppo di colonne fisse, la vista ha una o più colonne per ogni
campo:

| Colonna | Significato |
| --- | --- |
| `id_<field id>_<name>` | valore di un campo del post |
| `wf_<field id>_<name>` | valore di un campo delle schermate del workflow |
| `…_plain` | versione in testo semplice di un campo di testo |
| `…_delta` | versione formattata di un campo di testo |
| `…_label` e `…_url` | testo e indirizzo di un campo link, quando ci sono entrambi |

Un campo con più valori ha una colonna ripetuta (`ARRAY<STRUCT<…>>`). Un campo del post e un campo
di una schermata del workflow possono avere lo stesso id: sono campi diversi. Una colonna `…_label`
o `…_url` da sola è una normale colonna di valore: l'etichetta di un campo può finire con quelle
parole. I campi di testo con varianti hanno spesso nel nome una coda `_column_<field id>`; il nome
mostrato la toglie.

```bash
pynteracta-dtm catalog fields DATAMART_COMM1234_POST_M
```

Il comando stampa una riga per campo (origine `post` o `workflow`, id del campo, nome ricavato
dalla colonna, tipo, se è multiplo, e le colonne del valore, del testo semplice e del testo
formattato, più le colonne del link quando il campo le ha), poi le colonne fisse. Qualsiasi altro
nome dà codice di uscita 2 prima di ogni richiesta a BigQuery.

Per esempio, le colonne `id_101_example_text`, `id_101_example_text_plain`,
`id_101_example_text_delta` e `wf_202_example_choice` diventano due campi: il campo del post 101
con tre colonne e il campo del workflow 202 con una.

### Etichette da Interacta { #labels-from-interacta }

I nomi delle colonne riportano l'id del campo e un nome breve. Per vedere l'etichetta e il tipo di
ogni campo come li mostra Interacta, si aggiunge `--labels`:

```bash
pynteracta-dtm catalog fields DATAMART_COMM1234_POST_M --labels
```

Le etichette si leggono con [`pynteracta`](https://github.com/simodalla/pynteracta), usando il
profilo di `pynteracta` indicato da `pynteracta_profile` nel profilo: i campi del post vengono
dalla definizione dei post della community, i campi del workflow dalle schermate del workflow
della stessa definizione. Un campo che la definizione non ha compare come `(not found)`. Senza
`--labels` Interacta non viene mai contattata.

Le etichette sono facoltative. Se non si possono leggere (manca `pynteracta_profile`, il profilo
di `pynteracta` è sconosciuto, la sessione Interacta manca o è scaduta, Interacta non risponde),
il comando stampa comunque la mappa senza etichette, scrive un avviso con il motivo sullo standard
error ed esce con 0. Se la sessione è scaduta, l'avviso indica il comando per accedere di nuovo:

```bash
pynteracta --profile example auth login
```

Con `--output json` lo standard output resta un documento JSON valido, con `labels` a `none`,
`loaded` o `unavailable` e il motivo in `labels_problem`.

## Da Python { #from-python }

Le stesse funzioni sono disponibili dalla libreria; si veda l'[API del catalogo](../api/catalog.md):

```python
from pynteracta_dtm import catalog
from pynteracta_dtm.config import resolve_profile

profile = resolve_profile("example")
for obj in catalog.list_objects(profile):
    print(obj.dataset, obj.name, obj.type)

mapping = catalog.field_map(profile, "DATAMART_COMM1234_POST_M", labels=True)
for field in mapping.fields:
    print(field.origin, field.field_id, field.label)
```

Le funzioni non stampano né leggono mai dal terminale; gli errori derivano da `DtmError`.

## Codici di uscita { #exit-codes }

Oltre ai [codici di uscita della configurazione](../getting-started/configuration.md#exit-codes):

| Codice | Significato |
| --- | --- |
| 2 | `catalog fields` con un nome che non è `DATAMART_COMM<id>_POST_M` |
| 3 | manca `project` o `read_dataset`; `--dataset custom` senza `custom_dataset` |
| 4 | sessione Google mancante, scaduta o revocata: eseguire `pynteracta-dtm auth login` |
| 5 | dataset o oggetto mancante o negato, errore di BigQuery o di rete |
