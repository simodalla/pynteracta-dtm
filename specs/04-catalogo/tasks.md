# Task 04 – Catalogo del datamart

Stato: approvati
Spec: [spec.md](spec.md) · Piano: [plan.md](plan.md)

Nota sui controlli: alla fine di ogni task i controlli bloccanti della Configurazione SDD sono
verdi, compresa la soglia di copertura (85 %). I test si scrivono prima del codice e si vedono
fallire. Ogni test porta `@pytest.mark.criterio("<id>")` del criterio che dimostra. Valori finti
del piano: `example-project`, `example_read`, `example_custom`, `DATAMART_COMM1234_POST_M`,
`id_101_example_text`, `wf_202_example_choice`, profilo `pynteracta` `example-interacta`
(RNF-003).

## Elenco

### [x] T01 – Traduzione condivisa degli errori di BigQuery e `ViewNameError`

- Criteri: 04-C10 (famiglia delle eccezioni); caratterizzazione di 03-C04
- Dipende da: nessuno
- Test:
  - `tests/unit/test_auth_login.py` (03-C04) resta verde senza modifiche: fissa messaggi ed esiti
    di `_probe_dataset` prima e dopo il passaggio (caratterizzazione prevista dal piano);
  - `tests/unit/test_catalog_library.py`: `ViewNameError` è sottoclasse di `DtmError` e di
    `ValueError`;
  - `tests/unit/test_bigquery_errors.py`: i testi esatti dei messaggi della prova (caratterizzazione,
    verde prima del passaggio), `READ_RETRY` e `READ_TIMEOUT` nella prova, `not_found`.
- Passi:
  1. Eseguire `test_auth_login.py` e vederlo verde sul codice di oggi.
  2. Scrivere il test di `ViewNameError` e vederlo fallire; aggiungere l'eccezione a
     `exceptions.py`, con docstring e `__all__`.
  3. Creare `src/pynteracta_dtm/_bigquery.py` con `READ_TIMEOUT`, `READ_RETRY` e
     `bigquery_errors(where, *, not_found=None)`, come nel piano.
  4. Far usare a `auth._probe_dataset` `bigquery_errors` e `READ_RETRY`; i test di 03-C04
     restano verdi con gli stessi messaggi.

### [x] T02 – Client BigQuery finto ed elenco degli oggetti nella libreria

- Criteri: 04-C01, 04-C02 (libreria), 04-C11 (il finto rifiuta scritture e job)
- Dipende da: T01
- Test:
  - `tests/unit/test_catalog_list.py`, a livello di libreria: `list_objects` su due dataset
    finti con oggetti in ordine sparso e tipi `TABLE`, `VIEW`, `MATERIALIZED_VIEW` restituisce
    `CatalogObject` ordinati per ruolo e nome, con `created` in UTC; `dataset="read"` e `"custom"`
    filtrano; senza `custom_dataset` solo `read`, con `dataset="custom"` `ConfigurationError`
    senza chiamate; `NotFound` e `Forbidden` del personalizzato → `BigQueryError` con
    `example-project` e `example_custom`;
  - `tests/unit/test_catalog_isolation.py`: chiamare sul finto `query` o un metodo di scrittura
    fa fallire il test (verificato con `pytest.raises` sull'errore del finto); ogni chiamata
    registrata ha `retry` e `timeout`.
- Passi:
  1. Creare `tests/unit/bigquery_fakes.py` con `FakeBigQueryClient`: oggetti `TableListItem` e
     `Table` veri da `from_api_repr`, chiamate registrate, errori programmabili, metodi di
     scrittura e job che falliscono.
  2. Aggiungere a `tests/unit/conftest.py` la fixture `fake_bigquery`, che sostituisce
     `catalog.auth.bigquery_client`.
  3. Scrivere i test e vederli fallire.
  4. Creare `src/pynteracta_dtm/catalog.py` con `DatasetRole`, `CatalogObject`, `to_json` e
     `list_objects` (controlli di profilo prima della rete, `DatasetReference`, `READ_RETRY`,
     `bigquery_errors`, `client.close()`, log `catalog.listed`).

### [x] T03 – Gruppo `catalog` e comando `catalog list`

- Criteri: 04-C01, 04-C02
- Dipende da: T02
- Test: `tests/unit/test_catalog_list.py`, parte CLI:
  - tabella con `Dataset`, `Name`, `Type`, `Created`, righe nell'ordine atteso, uscita 0;
    `--dataset read|custom` filtra;
  - `--output json`: `json.loads(stdout)` riesce, con i campi del piano e la data `+00:00`;
  - profilo senza `custom_dataset`: solo `read` e 0; `--dataset custom` → 3 con
    `custom_dataset` in stderr e nessuna chiamata al finto;
  - `NotFound` e `Forbidden` del personalizzato → 5, stderr con progetto e dataset, stdout
    vuoto.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. Creare `src/pynteracta_dtm/cli/catalog.py` (app `catalog`, `no_args_is_help=True`, enum
     `DatasetChoice`) con `list` dentro `auth_errors`, stampa con `print_table` e `print_json`.
  3. Registrare `catalog` in `cli/__init__.py`; `test_cli.py`, `test_cli_config.py` e
     `test_config_isolation.py` restano verdi.

### [x] T04 – Schema di un oggetto: `table_schema` e `catalog schema`

- Criteri: 04-C03, 04-C04
- Dipende da: T03
- Test: `tests/unit/test_catalog_schema.py`:
  - vista con una colonna `RECORD` `REPEATED` che contiene un `RECORD` con una foglia: righe
    `parent`, `parent.child`, `parent.child.leaf` con tipo, modo e descrizione; JSON con
    `columns[…].fields[…].fields[…]`; `TableSchema.flat()` nello stesso ordine;
  - `--dataset custom` chiede l'oggetto al personalizzato (chiamate registrate);
  - oggetto `NotFound` e `Forbidden` → 5 con dataset e oggetto in stderr; nome con `.` → 5
    senza chiamate; `--dataset custom` senza `custom_dataset` → 3.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. In `catalog.py`: `Column`, `TableSchema` con `flat()`, conversione ricorsiva da
     `SchemaField`, `table_schema` con `TableReference`, controllo del `.` senza rete, log
     `catalog.schema_read`.
  3. In `cli/catalog.py`: comando `schema NAME [--dataset]` (predefinito `read`), tabella con
     titolo `<project>.<dataset>.<name> (<type>)` e JSON annidato.

### [x] T05 – Riconoscimento delle viste per community e delle colonne dei campi

- Criteri: 04-C05 (riconoscimento), 04-C06 (libreria)
- Dipende da: T04
- Test: `tests/unit/test_catalog_fields.py`, funzioni pure:
  - `parse_columns` sui casi del piano: colonne fisse, `id_101_example_text` con `_plain` e
    `_delta`, `id_102_example_list` `REPEATED` `RECORD`, `wf_202_example_choice`,
    `wf_101_example_flag` distinto da `id_101`, `id_7`, `xx_9_other`, una sola
    `id_103_example_note_plain`; due colonne del valore con la stessa chiave (la seconda tra le
    fisse); ordine `post` prima di `workflow`, poi id;
  - `community_id("DATAMART_COMM1234_POST_M") == 1234`; parametrizzato su `EXAMPLE_VIEW`,
    `DATAMART_COMMabc_POST_M`, `datamart_comm1_post_m` → `ViewNameError`.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. In `catalog.py`: `FieldColumns`, `Field`, `COMMUNITY_VIEW_PATTERN`, `_FIELD`,
     `community_id`, `parse_columns`, come nel piano.

### [x] T06 – Mappa dei campi senza etichette: `field_map` e `catalog fields`

- Criteri: 04-C05, 04-C06
- Dipende da: T05
- Test: `tests/unit/test_catalog_fields.py`, parte CLI e libreria:
  - `catalog fields DATAMART_COMM1234_POST_M` sulla vista finta di T05: community 1234, tabella
    dei campi (`Origin`, `Field id`, `Column label`, `Type`, `Multiple`, `Value`, `Plain`,
    `Formatted`) e tabella `Fixed columns`; JSON con lo stesso contenuto e `labels == "none"`;
  - nomi sbagliati di T05 → 2, stderr con la forma `DATAMART_COMM<id>_POST_M`,
    `fake_bigquery.calls` vuoto e `auth.bigquery_client` mai chiamato.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. In `catalog.py`: `FieldMap` e `field_map(resolved, view, *, dataset="read")`; il parametro
     `labels` arriva con T08; log `catalog.fields_mapped`.
  3. In `cli/catalog.py`: comando `fields VIEW [--dataset]`, controllo del nome con
     `typer.BadParameter` prima di `auth_errors`, le due tabelle e il JSON.

### [x] T07 – Errori comuni ai tre comandi e rete chiusa

- Criteri: 04-C09, 04-C11, 04-C14 (guardia di rete)
- Dipende da: T06
- Test:
  - `tests/unit/test_catalog_errors.py`, parametrizzato su `list`, `schema`, `fields`: profilo
    senza `project` o `read_dataset` → 3 e `auth.bigquery_client` mai chiamato; con il
    `bigquery.Client` vero, `memory_keychain` con una sessione e `respx` che risponde
    `invalid_grant` al rinnovo → 4 con `pynteracta-dtm auth login` in stderr; senza sessione →
    4; finto che solleva `requests.ConnectionError` → 5;
  - `tests/unit/test_catalog_isolation.py`: dopo i tre comandi `fake_bigquery.calls` contiene
    solo `list_tables`, `get_table` e `close`; i tre comandi senza `fake_bigquery`, con sessione
    valida e rinnovo simulato da `respx`, sono fermati dalla guardia di rete ed escono con 5.
- Passi:
  1. Scrivere i test e vederli fallire dove il comportamento manca.
  2. Correggere in `catalog.py` o in `_bigquery.py` solo ciò che i test mostrano mancante
     (per esempio la traduzione di `NetworkAccessBlocked`), senza toccare i messaggi di 03-C04.
     Esito: nessuna correzione necessaria; il caso con `--labels` di 04-C11 si aggiunge con T09.

### [x] T08 – Dipendenza da `pynteracta` 0.21.0 ed etichette da Interacta

- Criteri: 04-C07 (libreria)
- Dipende da: T06
- Test: `tests/unit/test_catalog_labels.py`, a livello di `_labels` e di `field_map`:
  - `fetch_labels("example-interacta", 1234)` con la definizione finta (campi del post 101 e
    102, campo delle schermate 202) restituisce le mappe `post` e `workflow` con etichette e
    nomi dei tipi;
  - `field_map(..., labels=True)` con `pynteracta_profile = "example-interacta"`: i campi `post`
    hanno etichetta e tipo, `wf_202` ha l'etichetta, `wf_101` ha `found` falso;
    `labels == "loaded"`;
  - con `labels=False` la fabbrica del client finto non è mai chiamata.
- Passi:
  1. `uv add 'pynteracta[google]>=0.21.0'`; `uv.lock` aggiornato e controlli verdi.
  2. Creare `tests/unit/interacta_fakes.py` (facciate vere di `pynteracta` costruite da
     dizionari finti, `FakeInteractaClient` con errori programmabili) e le fixture
     `fake_interacta` e `pynteracta_config` in `tests/unit/conftest.py`.
  3. Scrivere i test e vederli fallire.
  4. Creare `src/pynteracta_dtm/_labels.py` (`FieldInfo`, `Labels`, `fetch_labels` con
     `field_definitions` e `workflow_screen_fields`) e completare `field_map` con le etichette.

### [x] T09 – Etichette in CLI e mappa senza etichette quando Interacta non risponde

- Criteri: 04-C07 (CLI), 04-C08, 04-C10
- Dipende da: T08
- Test:
  - `tests/unit/test_catalog_labels.py`: `catalog fields … --labels` aggiunge `Label` e
    `Interacta type`, con `(not found)` per `wf_101`; parametrizzato su `pynteracta_profile`
    assente, profilo `pynteracta` inesistente (configurazione vera in `tmp_path`, client vero
    fino a `resolve_profile`), `AuthenticationError`, `NotFoundError`, `ServerError`,
    `httpx.ConnectError`: uscita 0, mappa senza etichette, stderr con
    `Warning: labels not available:` e il motivo (per la sessione, con
    `pynteracta --profile example-interacta auth login`); con `--output json` stdout è JSON
    valido con `labels == "unavailable"`;
  - `tests/unit/test_catalog_library.py`: `catalog.__all__` con i nomi del piano; con `capsys` e
    `sys.stdin` che fallisce se letto, le funzioni pubbliche non scrivono su stdout; eccezioni
    sollevate sottoclassi di `DtmError`; `field_map(labels=True)` con Interacta in errore
    restituisce `"unavailable"` e un motivo senza eccezione; i tipi sono dataclass congelate.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. In `_labels.py`: la traduzione degli errori in motivi a testo fisso, come nel piano.
  3. In `cli/catalog.py`: opzione `--labels`, colonne in più, avviso su stderr.

### [x] T10 – Segreti, etichette e dati di un ente fuori dalle uscite

- Criteri: 04-C12, 04-C14 (valori finti)
- Dipende da: T09
- Test:
  - `tests/unit/test_catalog_secrets.py`: valori riconoscibili (`AT-SECRET-…` nelle credenziali
    finte, `user@example.com` nella sessione, `LABEL-SECRET-…` nella definizione finta) su
    `list`, `schema` e `fields --labels`, riusciti e falliti: assenti dai log catturati
    (`structlog.testing.capture_logs`, `caplog`) e da stderr; le etichette compaiono solo nello
    stdout di `fields --labels`;
  - `tests/unit/test_catalog_isolation.py`: nei file nuovi di `tests/` e `docs/` della spec i
    nomi di colonne, viste e dataset sono solo quelli finti del piano o colonne fisse dichiarate
    finte.
- Passi:
  1. Scrivere i test e vederli fallire dove il comportamento manca.
  2. Correggere log e messaggi che lasciano passare valori, se i test lo mostrano.
     Esito: nessuna correzione necessaria.

### [x] T11 – Test di integrazione del catalogo

- Criteri: verifica manuale della spec (parte ripetibile, facoltativa)
- Dipende da: T09
- Test: `tests/integration/test_catalog_live.py`, marcato `integration` ed escluso dal giro
  normale: sul profilo `DTM_IT_PROFILE` elenca il dataset di lettura, legge lo schema del primo
  oggetto e, con `DTM_IT_COMMUNITY_VIEW`, mappa una vista per community; salta senza variabili.
- Passi:
  1. Scrivere il test riusando `tests/integration/conftest.py`.
  2. Verificare che `uv run pytest -m "not integration"` non lo raccolga e che senza variabili
     salti.

### [x] T12 – Documentazione

- Criteri: 04-C13
- Dipende da: T09
- Test: `tests/unit/test_docs_site.py`: la build produce `catalog/index.html` e
  `api/catalog/index.html`; la pagina API contiene `list_objects`, `table_schema`, `field_map`,
  `parse_columns`, `ViewNameError`; i blocchi di codice di `docs/catalog.md` usano solo valori
  `example` e `DATAMART_COMM1234_POST_M`; README e `docs/index.md` citano `catalog`.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. Scrivere `docs/catalog.md` (in inglese: i tre comandi, i dataset predefiniti, la forma delle
     viste e delle colonne, `--labels` e l'avviso, i codici di uscita) e `docs/api/catalog.md`.
  3. Aggiornare `mkdocs.yml`, `docs/index.md`, `README.md` e, per `DTM_IT_COMMUNITY_VIEW`,
     `CONTRIBUTING.md`; `uv run mkdocs build --strict` riesce.

### [x] T13 – Prova sul datamart reale (manuale, facoltativa)

- Criteri: verifica manuale della spec (facoltativa)
- Chi: maintainer
- Cosa fare: con un profilo del proprio ente, eseguire `pynteracta-dtm catalog list`,
  `catalog schema <una vista>` e `catalog fields <una vista per community> --labels`, oppure
  `uv run pytest -m integration tests/integration/test_catalog_live.py` con `DTM_IT_PROFILE` e
  `DTM_IT_COMMUNITY_VIEW`; controllare codici di uscita, colonne riconosciute ed etichette.
- Esito (2026-12-14, maintainer e assistente, profilo del datamart dell'ente; solo conteggi):
  - `catalog list`: uscita 0, 146 oggetti del dataset di lettura (121 viste per community, altre
    viste e 2 tabelle), ordinati, data in UTC. Poi, con un `custom_dataset` aggiunto al profilo:
    `catalog list` senza opzioni dà 163 oggetti, 146 con ruolo `read` e 17 con ruolo `custom`
    (15 viste, 2 tabelle); `--dataset custom` dà solo i 17; `catalog schema --dataset custom` su
    una vista del personalizzato riesce (uscita 0), lo stesso nome con `--dataset read` esce con 5;
    `catalog fields --dataset custom` sulla vista per community, che nel personalizzato non c'è,
    esce con 5 nominando il dataset. Il personalizzato non ha viste per community: la mappa dei
    campi su quel dataset non si è potuta provare dal vivo.
  - `catalog schema` su una vista per community: uscita 0, colonne ripetute con i sottocampi e il
    percorso puntato, descrizioni delle colonne presenti.
  - `catalog fields --labels` sulla stessa vista: uscita 0, 36 campi (32 del post, 4 delle
    schermate del workflow), varianti `_plain`/`_delta` e campi multipli riconosciuti. Senza
    `pynteracta_profile`, e poi con un nome di profilo sbagliato, avviso con il motivo e mappa
    senza etichette, uscita 0. Con il profilo giusto: etichette caricate, 30 campi trovati (4 su 4
    del workflow, dalla facciata di `pynteracta` 0.21.0) e 6 non trovati, che dai nomi sembrano
    campi tolti dalla definizione.
  - Difetti trovati e corretti con T15: un campo link aveva la colonna `_url` tra le fisse; i
    campi di testo con varianti avevano l'infisso `_column_<id>` nel nome. Dopo T15 la stessa
    vista dà un solo campo link con tipo Interacta `LINK`, nessun infisso e nessuna colonna
    `id_`/`wf_` tra le fisse.
  - Il test di integrazione `test_catalog_live.py`, con le variabili `DTM_IT_*` del profilo
    dell'ente e la stessa vista per community, passa: 2 test su 2 (dopo T15).

### [x] T14 – Chiusura: PRD e documenti

- Criteri: Requisiti nuovi della spec
- Dipende da: T12 (e T13, se svolto)
- Test: nessuno; si verifica con i controlli bloccanti e con i controlli di verifica aggiuntivi
  (`mkdocs build --strict`, `pre-commit run --all-files`) verdi.
- Passi:
  1. In `specs/prd.md`: confermare e precisare RF-006…RF-009 con i comandi `catalog list`,
     `schema`, `fields`, i dataset predefiniti, la forma delle viste per community e delle
     colonne dei campi e il comportamento di `--labels`; aggiungere alle questioni aperte le
     tabelle di metadati dei campi e la vista delle colonne delle schermate; aggiornare la
     storia.
  2. Controllare che `CLAUDE.md` (stack: `pynteracta` ≥ 0.21.0 per le etichette) e `README.md`
     siano coerenti con il lavoro fatto.

### [x] T15 – Campi link e infisso `_column_<id>` (correzione dopo T13)

- Criteri: 04-C15
- Dipende da: T09, T12, T14
- Test: `tests/unit/test_catalog_fields.py`: `parse_columns` e `catalog fields` sui casi del piano
  per 04-C15 (campo link con `_label` e `_url`, `_label` da sola, infisso `_column_<id>` con l'id
  del campo e con un id diverso); tabella con `Link label` e `Link URL` solo se un campo ha il
  link; JSON con `link_label` e `link_url`. `test_docs_site.py` resta verde con la pagina aggiornata.
- Passi:
  1. Scrivere i test e vederli fallire.
  2. In `catalog.py`: ruoli `link_label` e `link_url` in `FieldColumns`, riconosciuti solo in
     coppia; tolta la coda `_column_<id>` del campo dal nome dalla colonna.
  3. In `cli/catalog.py`: le due colonne del link nella tabella, solo quando servono.
  4. Aggiornare `docs/catalog.md` (colonne `_label`/`_url`) e, nel PRD, RF-008 e la storia.

## Copertura dei criteri

| Criterio | Task |
|---|---|
| 04-C01 | T02, T03 |
| 04-C02 | T02, T03 |
| 04-C03 | T04 |
| 04-C04 | T04 |
| 04-C05 | T05, T06 |
| 04-C06 | T05, T06 |
| 04-C07 | T08, T09 |
| 04-C08 | T09 |
| 04-C09 | T07 |
| 04-C10 | T01, T09 |
| 04-C11 | T02, T07 |
| 04-C12 | T10 |
| 04-C13 | T12 |
| 04-C14 | T07, T10 |
| 04-C15 | T15 |
| Verifica manuale (facoltativa) | T11, T13 |
