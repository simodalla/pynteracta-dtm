# Piano 04 – Catalogo del datamart

Stato: approvato
Spec: [spec.md](spec.md)

## Panoramica

Il catalogo vive in un modulo pubblico `pynteracta_dtm.catalog`. Prende il client BigQuery del
profilo da `auth.bigquery_client` (spec 03) e usa solo due chiamate dei metadati di
`google-cloud-bigquery`:

- `list_tables` per l'elenco;
- `get_table` per lo schema e per la mappa dei campi.

Nessuna query, nessun job. Il riconoscimento dei nomi delle colonne è una funzione pura dello
stesso modulo, che lavora su uno schema già letto. Le etichette da Interacta stanno in un modulo
privato `_labels`, l'unico che importa `pynteracta` oltre al login. Usa `InteractaClient` sul
profilo `pynteracta_profile` e la definizione del post della community:

- i campi del post dalla facciata esistente `PostDefinition.field_definitions`;
- i campi delle schermate del workflow dalla facciata nuova della spec 20 di `pynteracta`.

Ogni errore di `pynteracta` diventa un motivo testuale, non un'eccezione.

La traduzione degli errori di BigQuery, oggi dentro la prova del login, passa in un modulo
privato `_bigquery`, condiviso da `auth` e `catalog`. La CLI aggiunge:

- il gruppo `catalog` con `list`, `schema` e `fields`, tutti dentro `auth_errors` (codici 3, 4 e
  5) e con `--output table|json`;
- per `fields`, il controllo del nome della vista (codice 2) e l'avviso sulle etichette su
  standard error.

Il sito guadagna la pagina "Catalog" e il riferimento API. In chiusura si aggiornano PRD,
`README.md` e la home.

## Moduli e file

| File | Nuovo o modificato | Responsabilità |
|---|---|---|
| `pyproject.toml`, `uv.lock` | modificato | `pynteracta[google]>=0.21.0` (rilascio con la facciata delle schermate, spec 20 di `pynteracta`), aggiornata con `uv add` quando il rilascio esiste (task delle etichette `wf`) |
| `src/pynteracta_dtm/exceptions.py` | modificato | aggiunge `ViewNameError(DtmError, ValueError)`: il nome non è di una vista per community (codice 2 nella CLI) |
| `src/pynteracta_dtm/_bigquery.py` | nuovo, privato | `READ_TIMEOUT = 30.0`, `READ_RETRY` (`bigquery.DEFAULT_RETRY.with_timeout(READ_TIMEOUT)`: solo letture, RNF-005); gestore di contesto `bigquery_errors(where: str, *, not_found: str \| None = None)`: lascia passare `AuthenticationError` e `ConfigurationError`, traduce `Forbidden`, `NotFound` e ogni altra eccezione in `BigQueryError` con testo fisso più `where`, `from None` |
| `src/pynteracta_dtm/auth.py` | modificato | `_probe_dataset` usa `_bigquery.bigquery_errors` e `READ_RETRY`; messaggi invariati (03-C04) |
| `src/pynteracta_dtm/catalog.py` | nuovo, pubblico | tipi `DatasetRole`, `CatalogObject`, `Column`, `TableSchema`, `FieldColumns`, `Field`, `FieldMap`; funzioni `list_objects()`, `table_schema()`, `field_map()`, `parse_columns()`, `community_id()`, `to_json()`; costante `COMMUNITY_VIEW_PATTERN`; `__all__` |
| `src/pynteracta_dtm/_labels.py` | nuovo, privato | `FieldInfo` (label, tipo), `Labels` (due mappe id → `FieldInfo`, per `post` e `workflow`), `fetch_labels(profile_name, community_id) -> Labels \| str` (il motivo, se non arrivano); unico punto che costruisce `InteractaClient` |
| `src/pynteracta_dtm/cli/catalog.py` | nuovo | app Typer `catalog` (`no_args_is_help=True`) con `list`, `schema`, `fields`; enum `DatasetChoice` (`read`, `custom`); stampa in tabella o JSON; avviso delle etichette su stderr |
| `src/pynteracta_dtm/cli/__init__.py` | modificato | registra `catalog` |
| `tests/unit/bigquery_fakes.py` | nuovo | `FakeBigQueryClient`: dataset → oggetti (`TableListItem` e `Table` veri, costruiti da risorse API finte); registra le chiamate; `query`, `load_table_from_*`, `insert_rows*`, `create_*`, `delete_*`, `update_*`, `copy_table`, `extract_table` falliscono il test; errori programmabili per dataset o oggetto |
| `tests/unit/interacta_fakes.py` | nuovo | definizione del post finta (facciate vere di `pynteracta` costruite da dizionari finti) e `FakeInteractaClient` con errori programmabili |
| `tests/unit/conftest.py` | modificato | fixture `fake_bigquery` (sostituisce `catalog.auth.bigquery_client`), `fake_interacta` (sostituisce la fabbrica del client di `_labels`), `pynteracta_config` (`PYNTERACTA_CONFIG_FILE` in `tmp_path`, con un profilo `example-interacta` finto); l'autouse `_isolated_config` esistente resta |
| `tests/unit/test_catalog_list.py` | nuovo | 04-C01, 04-C02 |
| `tests/unit/test_catalog_schema.py` | nuovo | 04-C03, 04-C04 |
| `tests/unit/test_catalog_fields.py` | nuovo | 04-C05, 04-C06, 04-C15 |
| `tests/unit/test_catalog_labels.py` | nuovo | 04-C07, 04-C08 |
| `tests/unit/test_catalog_errors.py` | nuovo | 04-C09 |
| `tests/unit/test_catalog_library.py` | nuovo | 04-C10, 04-C11 |
| `tests/unit/test_catalog_secrets.py` | nuovo | 04-C12 |
| `tests/unit/test_catalog_isolation.py` | nuovo | 04-C14 |
| `tests/unit/test_docs_site.py` | modificato | 04-C13 |
| `tests/integration/test_catalog_live.py` | nuovo | facoltativo: elenco del dataset di lettura, schema di un oggetto, mappa di `DTM_IT_COMMUNITY_VIEW` se c'è |
| `docs/catalog.md`, `docs/api/catalog.md` | nuovo | pagina "Catalog" e riferimento API di `pynteracta_dtm.catalog` e di `ViewNameError` |
| `mkdocs.yml`, `docs/index.md`, `README.md` | modificato | navigazione; superficie del pacchetto |
| `CONTRIBUTING.md` | modificato | variabile `DTM_IT_COMMUNITY_VIEW` dei test di integrazione |
| `specs/prd.md` | modificato | in chiusura: RF-006…RF-009 confermati e precisati, questioni aperte sulle tabelle di metadati dei campi, storia |

## Modello dati e migrazioni

Nessun campo nuovo nel profilo e nulla su disco. Tipi pubblici di `catalog`: dataclass congelate
con `slots`, come in `auth`.

| Tipo | Campi |
|---|---|
| `DatasetRole` | `Literal["read", "custom"]` |
| `CatalogObject` | `dataset: DatasetRole`, `dataset_id: str`, `name: str`, `type: str` (il `table_type` di BigQuery: `TABLE`, `VIEW`, `MATERIALIZED_VIEW`, `EXTERNAL`, `SNAPSHOT`…), `created: datetime \| None` (UTC, con fuso) |
| `Column` | `name`, `path` (puntato dalla radice), `type` (`field_type` di BigQuery: `STRING`, `INTEGER`, `RECORD`…), `mode` (`NULLABLE`, `REQUIRED`, `REPEATED`), `description: str \| None`, `fields: tuple[Column, ...]` |
| `TableSchema` | `dataset`, `dataset_id`, `name`, `type`, `columns: tuple[Column, ...]` (primo livello, con i sottocampi annidati); metodo `flat()` → tutte le colonne in ordine di schema, contenitori compresi |
| `FieldColumns` | `value: str \| None`, `plain: str \| None`, `formatted: str \| None`, `link_label: str \| None`, `link_url: str \| None`: i nomi delle colonne per ruolo |
| `Field` | `origin: Literal["post", "workflow"]`, `field_id: int`, `column_label: str` (il nome dalla colonna), `type: str` (della colonna del valore, o della prima variante), `multiple: bool`, `columns: FieldColumns`, `label: str \| None`, `interacta_type: str \| None`, `found: bool \| None` (`None` senza etichette) |
| `FieldMap` | `dataset`, `dataset_id`, `view`, `community_id: int`, `fields: tuple[Field, ...]`, `fixed_columns: tuple[Column, ...]`, `labels: Literal["none", "loaded", "unavailable"]`, `labels_problem: str \| None` |

`to_json(obj)` restituisce un dizionario adatto a `json.dumps`: `dataclasses.asdict`, con le date
in ISO 8601 (`isoformat()`, con fuso). Per `TableSchema` le colonne restano annidate in `fields`.

Riconoscimento delle colonne (`parse_columns(columns: Sequence[Column]) -> tuple[list[Field],
list[Column]]`), solo sulle colonne di primo livello:

- `_FIELD = re.compile(r"^(id|wf)_([0-9]+)_(.+)$")`: `id` → `post`, `wf` → `workflow`;
- su `<resto>`: se finisce con `_plain` → ruolo `plain`, se con `_delta` → `formatted`, se con
  `_label` → candidato `link_label`, se con `_url` → candidato `link_url`, altrimenti `value`; il
  nome dalla colonna è `<resto>` senza il suffisso;
- i candidati del link diventano `link_label` e `link_url` solo se lo stesso campo li ha tutti e
  due; altrimenti la colonna torna `value`, con il nome intero (suffisso compreso), e segue la
  regola del primo nome per ruolo;
- dal nome dalla colonna si toglie una coda `_column_<id>` uguale all'id del campo (04-C15);
- le colonne si raggruppano per (origine, id), nell'ordine dello schema. Il primo nome per ruolo
  vince; una seconda colonna con lo stesso ruolo e la stessa chiave va tra le fisse, così nessuna
  colonna sparisce;
- `column_label` viene dalla colonna del valore, altrimenti dalla prima variante;
- `type` e `multiple` (`mode == "REPEATED"`) vengono dalla colonna del valore, altrimenti dalla
  prima variante;
- ordine dei campi: `post` prima di `workflow`, poi `field_id`;
- tutto il resto (forma diversa, `id_<n>` senza resto, altri prefissi) è una colonna fissa,
  nell'ordine dello schema.

`COMMUNITY_VIEW_PATTERN = re.compile(r"^DATAMART_COMM([0-9]+)_POST_M$")`. `community_id(name) ->
int` solleva `ViewNameError` se il nome non corrisponde.

## Flussi

Elenco:

```text
list_objects(resolved, dataset=None) -> list[CatalogObject]
  project = require("project"); read = require("read_dataset")      # mancante → ConfigurationError (3), prima della rete
  ruoli = [dataset] se dato, altrimenti ["read"] + (["custom"] se custom_dataset)
  "custom" senza custom_dataset → ConfigurationError("… custom_dataset …") (3)
  client = auth.bigquery_client(resolved)                          # sessione assente → AuthenticationError (4)
  try:
    per ogni ruolo, nell'ordine:
      with bigquery_errors(f"dataset '{d}' of project '{p}'"):
        items = list(client.list_tables(DatasetReference(p, d), retry=READ_RETRY, timeout=READ_TIMEOUT))
        # la paginazione la fa l'iteratore; rinnovo rifiutato → AuthenticationError (4)
      → CatalogObject(ruolo, d, item.table_id, item.table_type, item.created)
  finally: client.close()
  ordina per (ruolo read prima, nome); log catalog.listed(dataset=ruolo, count=n) per ruolo
  # un errore su qualunque ruolo risale: la CLI non ha ancora stampato nulla
```

Schema:

```text
table_schema(resolved, name, *, dataset="read") -> TableSchema
  project, dataset_id come sopra (custom senza custom_dataset → 3)
  nome con '.' o vuoto → BigQueryError("BigQuery did not find '<name>' in dataset '<d>' of project '<p>'"), senza rete
  client = auth.bigquery_client(resolved)
  with bigquery_errors(where, not_found=…):
    table = client.get_table(TableReference(DatasetReference(p, d), name), retry=READ_RETRY, timeout=READ_TIMEOUT)
  colonne: SchemaField → Column, ricorsivo su .fields, con path padre.figlio
  log catalog.schema_read(dataset=ruolo, object=name, columns=n)
```

Mappa dei campi:

```text
field_map(resolved, view, *, dataset="read", labels=False) -> FieldMap
  cid = community_id(view)                                         # ViewNameError, prima di tutto
  schema = table_schema(resolved, view, dataset=dataset)           # stessi errori
  fields, fixed = parse_columns(schema.columns)
  labels=False → FieldMap(..., labels="none")
  labels=True:
    name = resolved.settings.pynteracta_profile
    None → FieldMap(..., labels="unavailable", labels_problem="no pynteracta_profile in profile '<p>'")
    result = _labels.fetch_labels(name, cid)
    str → unavailable con quel motivo
    Labels → per ogni campo: info = labels.post|workflow .get(field_id)
             info → label, interacta_type, found=True; altrimenti found=False
  log catalog.fields_mapped(community=cid, fields=n, labels=stato)  # mai le etichette
```

Etichette:

```text
fetch_labels(profile_name, community_id) -> Labels | str
  try:
    with _client_factory(profile_name) as client:                  # InteractaClient(profile_name=…)
      definition = client.communities.post_definition(community_id)
      post = {f.id: FieldInfo(f.label, f.type.name if f.type else None) for f in definition.field_definitions if f.id}
      workflow = {s.id: FieldInfo(s.label, s.type.name if s.type else None) for s in definition.workflow_screen_fields if s.id}
      return Labels(post, workflow)
  except KeyError, pydantic.ValidationError, pynteracta.ConfigurationError
        → "the pynteracta profile '<n>' is missing or not valid"
  except pynteracta.AuthenticationError
        → "the Interacta session of pynteracta profile '<n>' is missing or expired: run 'pynteracta --profile <n> auth login'"
  except pynteracta.NotFoundError, PermissionError
        → "Interacta did not return the post definition of community <id>"
  except pynteracta.InteractaError, httpx.HTTPError, OSError
        → "Interacta did not respond (<TipoEccezione>)"
  # i messaggi sono testi fissi con nome del profilo e id: nessun testo di Interacta
```

CLI:

```text
catalog list [--dataset read|custom]
  with auth_errors(state): objects = catalog.list_objects(state.resolve(), dataset)
  json: print_json([to_json(o) for o in objects]); tabella: Dataset, Name, Type, Created
catalog schema NAME [--dataset read|custom]  (predefinito read)
  with auth_errors(state): s = catalog.table_schema(...)
  json: print_json(to_json(s)); tabella con titolo "<project>.<dataset>.<name> (<type>)":
        Column (path), Type, Mode, Description; una riga per ogni voce di s.flat()
catalog fields VIEW [--dataset read|custom] [--labels]
  try: catalog.community_id(VIEW) except ViewNameError → raise typer.BadParameter(…, param_hint="VIEW")  # 2, nessuna rete
  with auth_errors(state): m = catalog.field_map(...)
  m.labels == "unavailable" → stderr "Warning: labels not available: <motivo>"
  json: print_json(to_json(m)); tabella "Fields of <view> (community <id>)":
        Origin, Field id, Column label, Type, Multiple, Value, Plain, Formatted [, Link label, Link URL]
        (le colonne del link solo se almeno un campo le ha) [, Label, Interacta type]
        (con --labels; un campo non trovato ha Label "(not found)"), poi una tabella "Fixed columns": Column, Type, Mode
```

## Interfaccia

Comandi, con aiuto in inglese:

| Comando | Opzioni | Uscita |
|---|---|---|
| `catalog list` | `--dataset read\|custom` (nessun predefinito: tutti e due) | table: `Dataset`, `Name`, `Type`, `Created` (ISO 8601 in UTC); json: elenco di `CatalogObject` |
| `catalog schema NAME` | `--dataset read\|custom` (predefinito `read`) | table: titolo con nome completo e tipo, colonne `Column`, `Type`, `Mode`, `Description`; json: `TableSchema` annidato |
| `catalog fields VIEW` | `--dataset read\|custom` (predefinito `read`), `--labels` | table: campi e colonne fisse, come nei flussi; json: `FieldMap`; avviso su stderr quando le etichette non arrivano |

Il nome sbagliato di `fields` dà, con Typer, `Invalid value for 'VIEW': expected a community view
named DATAMART_COMM<id>_POST_M` e codice 2.

Interfaccia pubblica nuova, nella pagina di riferimento API:

- `pynteracta_dtm.catalog.__all__`: i tipi e le funzioni della tabella dei file;
- `pynteracta_dtm.exceptions.ViewNameError`.

Interfaccia di `pynteracta` usata: `client.InteractaClient(profile_name=…)` come gestore di
contesto; `communities.post_definition(id)`; `PostDefinition.field_definitions` (`id`, `label`,
`type`); `PostDefinition.workflow_screen_fields` della spec 20 (rilascio 0.21.0), con `id`,
`label`, `type` (`FieldType` o `None`) e `type_raw` di ogni campo, lista vuota se la community
non ha workflow; le eccezioni pubbliche di `pynteracta.exceptions`.

## Configurazione

| Variabile | Uso | Predefinito |
|---|---|---|
| `DTM_IT_COMMUNITY_VIEW` | solo per i test di integrazione: una vista per community del dataset di lettura del progetto di prova | nessuno: senza, la parte sulla mappa salta |

Nessun campo nuovo nel profilo: si usano `project`, `read_dataset`, `custom_dataset` e
`pynteracta_profile`, che esistono dalla spec 02.

## Sicurezza e dati personali

- **RNF-004, RNF-005**: il catalogo chiama solo `list_tables` e `get_table`, sempre con
  `READ_RETRY`; nessuna scrittura. Il client finto dei test fa fallire ogni altro metodo
  (04-C11).
- **RNF-006**: nessun job, quindi nessun byte fatturabile. Il tetto resta per la spec della
  lettura.
- **RNF-001, RNF-007**:
  - gli eventi `catalog.listed`, `catalog.schema_read` e `catalog.fields_mapped` portano ruolo
    del dataset, nome dell'oggetto, id della community, conteggi ed esito delle etichette, mai
    le etichette;
  - i messaggi degli errori di BigQuery e di `pynteracta` sono testi fissi con nomi di progetto,
    dataset, oggetto, profilo e id: nessun testo delle risposte;
  - `from None` su ogni traduzione.
- **Credenziali**: il client BigQuery viene solo da `auth.bigquery_client`, senza ripiego. Il
  client di Interacta si costruisce solo con `--labels` e con il profilo `pynteracta` nominato.
- **RNF-003**: fixture, documentazione ed esempi usano `example-project`, `example_read`,
  `example_custom`, la vista `DATAMART_COMM1234_POST_M` e colonne come `id_101_example_text`,
  `wf_202_example_choice`, `ID_EXAMPLE`. Etichette finte: `Example text`, `Example choice`.
- **RNF-009**: BigQuery e Interacta finti; la guardia di rete autouse resta attiva. Il test con
  il `bigquery.Client` vero si ferma al rinnovo rifiutato, simulato da `respx`.

## Test di caratterizzazione

| Codice esistente | Comportamento da fissare | Test previsto |
|---|---|---|
| `auth._probe_dataset` | messaggi ed esiti per accesso negato, dataset non trovato, rete; `AuthenticationError` che passa | nessuno nuovo: `test_auth_login.py` (03-C04) li fissa già e resta verde dopo il passaggio a `_bigquery.bigquery_errors` |
| `cli/__init__.py`, registrazione dei gruppi | `--help`, gruppi `auth` e `config`, opzioni globali | coperti da `test_cli.py` e `test_cli_config.py`; restano verdi con `catalog` |
| `test_config_isolation.py` (02-C15) | i comandi `config` non aprono la rete e non toccano il portachiavi | resta verde: il gruppo nuovo non cambia `config` |

## Strategia di test

I test della CLI usano `CliRunner` con stdout e stderr separati, un `config.toml` in `tmp_path`
con il profilo `example`, e la fixture `fake_bigquery`. I dataset finti contengono
`TableListItem` e `Table` veri di `google-cloud-bigquery`, costruiti con `from_api_repr` da risorse
finte, così i tipi e i campi sono quelli della libreria. Interacta è simulato con
`fake_interacta`, che restituisce facciate vere di `pynteracta` costruite da dizionari finti.

| Criterio | Test previsto | Tipo |
|---|---|---|
| 04-C01 | due dataset finti, con oggetti in ordine sparso e tipi `TABLE`, `VIEW`, `MATERIALIZED_VIEW`: righe ordinate per ruolo e nome, colonne attese, uscita 0; `--dataset read` e `--dataset custom` filtrano; `--output json`: `json.loads(stdout)` riesce, elenco con `dataset`, `dataset_id`, `name`, `type`, `created` e data con fuso (`+00:00`) | unitario |
| 04-C02 | profilo senza `custom_dataset`: solo `read`, 0; `--dataset custom` → 3 con `custom_dataset` in stderr e nessuna chiamata al finto; parametrizzato su `NotFound` e `Forbidden` del dataset personalizzato: 5, stderr con `example-project` e `example_custom`, stdout vuoto | unitario |
| 04-C03 | vista con colonna `RECORD` `REPEATED` che contiene un `RECORD` con una foglia: tabella con le righe `parent`, `parent.child`, `parent.child.leaf`, tipo, modo, descrizione; `--dataset custom` chiede l'oggetto al dataset personalizzato (chiamate registrate); il JSON ha `columns[…].fields[…].fields[…]` | unitario |
| 04-C04 | oggetto assente (`NotFound`) e negato (`Forbidden`): 5, stderr con dataset e oggetto; nome con `.`: 5 senza chiamate; `--dataset custom` senza `custom_dataset`: 3 | unitario |
| 04-C05 | vista `DATAMART_COMM1234_POST_M` con colonne fisse, `id_101_example_text` + `_plain` + `_delta`, `id_102_example_list` `REPEATED` `RECORD`, `wf_202_example_choice`, `wf_101_example_flag` (stesso id di un campo del post), `id_7` senza resto, `xx_9_other`, una sola `id_103_example_note_plain`: community 1234; campi e ruoli attesi, `multiple` solo per 102, `wf_101` distinto da `id_101`, le ultime colonne strane tra le fisse; JSON con lo stesso contenuto. Più test diretti di `parse_columns` sugli stessi casi e su due colonne del valore con la stessa chiave | unitario |
| 04-C06 | parametrizzato su `EXAMPLE_VIEW`, `DATAMART_COMMabc_POST_M`, `datamart_comm1_post_m`: 2, stderr con la forma attesa, `fake_bigquery.calls` vuoto e `auth.bigquery_client` mai chiamato | unitario |
| 04-C07 | `pynteracta_profile = "example-interacta"`, definizione finta con campi 101 e 102 e schermata con campo 202 (non 101): etichette e tipi Interacta dei campi `post`, etichetta di `wf_202`, `wf_101` con `found` falso e "(not found)" in tabella; senza `--labels` la fabbrica di `fake_interacta` non è mai chiamata | unitario |
| 04-C08 | parametrizzato: `pynteracta_profile` assente, profilo `pynteracta` inesistente (config `pynteracta` vera in `tmp_path`, client vero fino a `resolve_profile`), `pynteracta.AuthenticationError`, `NotFoundError`, `ServerError`, `httpx.ConnectError`: 0, mappa senza etichette, stderr con `Warning: labels not available:` e il motivo (per la sessione con `pynteracta --profile example-interacta auth login`); con `--output json` stdout è JSON valido con `labels == "unavailable"` | unitario |
| 04-C09 | parametrizzato sui tre comandi: profilo senza `project` o `read_dataset` → 3 e `auth.bigquery_client` mai chiamato; con il `bigquery.Client` vero (nessun `fake_bigquery`), `memory_keychain` con una sessione e `respx` che risponde `invalid_grant` al rinnovo → 4 e stderr con `pynteracta-dtm auth login`; senza sessione → 4; con il finto che solleva `requests.ConnectionError` → 5 | unitario |
| 04-C10 | `catalog.__all__` contiene i nomi del piano; con `capsys` e `sys.stdin` che fallisce se letto, le quattro funzioni pubbliche girano senza scrivere su stdout; `ViewNameError`, `ConfigurationError`, `AuthenticationError`, `BigQueryError` sollevate sono sottoclassi di `DtmError`; `field_map(labels=True)` con Interacta in errore restituisce `labels == "unavailable"` e un motivo, senza eccezione; i tipi sono dataclass congelate | unitario |
| 04-C11 | dopo `list`, `schema` e `fields` (con e senza etichette), `fake_bigquery.calls` contiene solo `list_tables`, `get_table` e `close`; un metodo di scrittura o di job chiamato fa fallire il test (verificato con un test che lo chiama apposta); ogni chiamata riceve `retry` e `timeout` | unitario |
| 04-C12 | valori riconoscibili (`AT-SECRET-…` nel finto delle credenziali, email `user@example.com` nella sessione, etichette `LABEL-SECRET-…` dalla definizione finta) su `list`, `schema`, `fields --labels` riusciti e falliti: assenti dai log catturati (`structlog.testing.capture_logs`, `caplog`) e da stderr; le etichette presenti solo nello stdout di `fields --labels` | unitario |
| 04-C13 | la build del sito produce `catalog/index.html` e `api/catalog/index.html`; la pagina API contiene `list_objects`, `table_schema`, `field_map`, `parse_columns`, `ViewNameError`; i blocchi di codice di `docs/catalog.md` usano solo valori `example` e `DATAMART_COMM1234_POST_M`; README e `docs/index.md` citano `catalog` | unitario |
| 04-C14 | tutti i test sopra girano sotto la guardia di rete; un test esegue i tre comandi senza `fake_bigquery` ma con sessione valida e rinnovo simulato da `respx`, e controlla che la chiamata a BigQuery sia fermata dalla guardia (`NetworkAccessBlocked` tradotto in 5); un test di repository cerca nei file nuovi di `tests/` e `docs/` nomi di colonne che non siano `example`, `EXAMPLE` o colonne fisse dichiarate finte | unitario |
| 04-C15 | vista con `id_301_example_link_label` e `id_301_example_link_url`, `id_302_example_title_label` da sola, `id_101_example_text_column_101_plain`/`_delta` e `id_103_example_note_column_9_plain`: campo 301 con i due ruoli del link e nome `example_link`, nessuna delle due tra le fisse; 302 con valore `id_302_example_title_label` e nome `example_title_label`; 101 con nome `example_text`; 103 con nome `example_note_column_9`; tabella con `Link label` e `Link URL`, JSON con `link_label` e `link_url`; più test diretti di `parse_columns` | unitario |
| verifica manuale | nessuna obbligatoria; `tests/integration/test_catalog_live.py` sul profilo `DTM_IT_PROFILE` elenca il dataset di lettura, legge lo schema del primo oggetto e, con `DTM_IT_COMMUNITY_VIEW`, mappa una vista per community | integrazione |

## Scelte tecniche

| Scelta | Alternative scartate | Motivo |
|---|---|---|
| Etichette `wf` dalla facciata delle schermate di una spec 20 di `pynteracta`, `pynteracta>=0.21.0` | convalidare da sé il DTO generato `PostWorkflowDefinitionDTO1` dal `raw` della definizione | scelta del maintainer (RNF-012): il DTO generato non ha una facciata stabile |
| Tipi pubblici come dataclass congelate con `to_json()` | modelli `pydantic` | scelta del maintainer: stesso stile di `auth`; il JSON è una funzione sola |
| Client BigQuery finto che registra le chiamate e rifiuta scritture e job, più un `bigquery.Client` vero per la sessione rifiutata | solo il finto | scelta del maintainer: il finto prova 04-C11 in modo diretto; il client vero prova che il rinnovo rifiutato arriva come `AuthenticationError` attraverso `google-auth` e `google-api-core` |
| `TableListItem` e `Table` veri costruiti da risorse API finte | oggetti finti scritti a mano | i nomi e i tipi dei campi (`table_type`, `created`, `schema`) restano quelli della libreria |
| Traduzione degli errori di BigQuery in `_bigquery`, condivisa con `auth` | copiare la logica di `_probe_dataset` | un solo punto per i messaggi (RNF-001); 03-C04 la tiene ferma |
| Riferimenti costruiti con `DatasetReference` e `TableReference` | stringhe `progetto.dataset.nome` | un nome con punti non viene interpretato da `google-cloud-bigquery`; il controllo del `.` lo trasforma in "non trovato" senza rete, come chiede la spec |
| Il controllo del nome di `fields` sta prima di ogni chiamata, con `typer.BadParameter` | lasciarlo alla libreria e tradurre `ViewNameError` in 2 dentro `auth_errors` | codice 2 come gli altri errori d'uso di Typer; la libreria solleva comunque `ViewNameError` |
| Il riconoscimento guarda solo le colonne di primo livello | anche i sottocampi | nelle viste per community le colonne dei campi sono di primo livello; i sottocampi delle colonne multiple non sono campi |
| `fetch_labels` restituisce il motivo come testo invece di sollevare | eccezioni catturate da `field_map` | le etichette sono facoltative: la mancanza è un esito, non un errore (04-C08, 04-C10) |
| Un solo `InteractaClient` per chiamata, con `profile_name` | riusarlo tra chiamate | una sola richiesta per mappa; nessuno stato tra comandi |

## Rischi

- **La facciata delle schermate è nuova** (`pynteracta` 0.21.0, spec 20): il piano ne usa solo
  `id`, `label` e `type` di `PostDefinition.workflow_screen_fields`. Mitigazione: i task delle
  etichette `wf` restano gli ultimi e i test le esercitano con definizioni simulate.
- **`InteractaClient` con `profile_name` risolve da sé la configurazione di `pynteracta`**
  (`PYNTERACTA_CONFIG_FILE` o la cartella dell'utente). Mitigazione: nei test la fixture
  `pynteracta_config` punta sempre a `tmp_path`, così non si legge mai la configurazione vera;
  nessun test costruisce il client senza la fixture.
- **Tipi di `google-cloud-bigquery` incompleti per `ty`** (`TableListItem.created`,
  `SchemaField.fields`). Mitigazione: conversione in un solo punto di `catalog.py` con
  annotazioni esplicite; se serve, `cast` locale, mai regole allentate (RNF-010).
- **`list_tables` su dataset grandi** pagina da sé: con l'iteratore completo la CLI aspetta tutte
  le pagine. Accettato: il datamart osservato ha meno di 200 oggetti per dataset.
- **La guardia di rete e il client vero**: un test che dimentica `fake_bigquery` arriva alla
  guardia, che lo ferma; 04-C14 lo verifica. Il rinnovo passa da `respx`, che intercetta `httpx`
  prima dei socket.
- **La forma delle colonne è osservata su un solo datamart**, ed è nelle questioni aperte del
  PRD. Mitigazione: le espressioni regolari stanno in un punto e sono pubbliche
  (`COMMUNITY_VIEW_PATTERN`); un cambio del datamart si corregge con una spec.
