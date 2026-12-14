# Verifica 04 – Catalogo del datamart

Data: 2026-12-14
Commit verificato: `ed4b5ae` per il codice, più la correzione di un caso limite della spec
committata con questo rapporto (branch `spec_04_catalogo`)
Esito: **chiusa**. I controlli automatici sono tutti verdi, tutti i task sono fatti (anche il
manuale, T13, con l'esito compilato), ogni criterio ha i suoi test e non restano problemi aperti.

## Task

| Task | Stato |
|---|---|
| T01–T12, T14 | fatti, un commit ciascuno (`04-T01`…`04-T12`, `04-T14`) |
| T13 – Prova sul datamart reale (manuale) | fatto, esito in `tasks.md` e in "Verifica manuale" della spec, sul dataset di lettura e su quello personalizzato; ha trovato i campi link e l'infisso `_column_<id>` |
| T15 – Campi link e infisso `_column_<id>` | fatto (`04-T15`), dopo la correzione di spec, piano e task approvata dal maintainer (`4174c06`) e riprovato sullo stesso datamart reale |

## Criteri → test

La mappa è ricavata dai marker `@pytest.mark.criterio`. Ogni criterio ha almeno un test. Nessun
marker cita un criterio inesistente. Tutti i test stanno in `tests/unit/` e passano.

| Criterio | Test | Esito |
|---|---|---|
| 04-C01 | `test_catalog_list.py`: `test_lists_both_datasets_sorted_by_role_and_name`, `test_dataset_option_filters`, `test_to_json_gives_iso_dates_with_time_zone`, `test_cli_list_prints_one_row_per_object_in_order`, `test_cli_dataset_option_filters`, `test_cli_list_json` | passa |
| 04-C02 | `test_catalog_list.py`: `test_without_custom_dataset_only_the_read_dataset_is_listed`, `test_custom_without_custom_dataset_is_a_configuration_error`, `test_failing_custom_dataset_fails_the_whole_list`, `test_cli_without_custom_dataset_lists_only_read`, `test_cli_custom_without_custom_dataset_exits_3`, `test_cli_failing_custom_dataset_exits_5_without_partial_output` | passa |
| 04-C03 | `test_catalog_schema.py`: `test_schema_has_nested_columns_and_a_flat_view`, `test_custom_dataset_is_asked_for_the_object`, `test_cli_schema_prints_one_row_per_column_with_dotted_paths`, `test_cli_schema_json_keeps_columns_nested`, `test_cli_schema_custom_dataset` | passa |
| 04-C04 | `test_catalog_schema.py`: `test_missing_or_denied_object_names_dataset_and_object`, `test_qualified_or_empty_name_is_not_found_without_requests`, `test_custom_without_custom_dataset_is_a_configuration_error`, `test_cli_missing_or_denied_object_exits_5`, `test_cli_dotted_name_exits_5_without_requests`, `test_cli_custom_without_custom_dataset_exits_3` | passa |
| 04-C05 | `test_catalog_fields.py`: `test_parse_columns_groups_fields_by_origin_and_id`, `test_a_second_column_with_the_same_role_stays_among_the_fixed_columns`, `test_type_and_multiple_come_from_the_first_variant_without_a_value_column`, `test_community_id_comes_from_the_view_name`, `test_field_map_reads_the_view_and_recognises_fields`, `test_field_map_of_the_custom_dataset`, `test_cli_fields_prints_fields_and_fixed_columns`, `test_cli_fields_json_has_the_same_content` | passa |
| 04-C06 | `test_catalog_fields.py`: `test_other_names_are_a_view_name_error`, `test_cli_other_names_exit_2_without_requests`, `test_field_map_rejects_other_names_before_any_request` | passa |
| 04-C07 | `test_catalog_labels.py`: `test_fetch_labels_reads_post_and_screen_fields`, `test_without_workflow_the_screen_fields_are_empty`, `test_field_map_with_labels`, `test_without_labels_interacta_is_not_contacted`, `test_cli_labels_add_label_and_interacta_type`, `test_cli_without_labels_does_not_contact_interacta` | passa |
| 04-C08 | `test_catalog_labels.py`: `test_interacta_errors_become_a_reason`, `test_missing_pynteracta_profile_is_a_reason_with_the_real_client`, `test_cli_without_labels_warns_and_exits_0` (parametrizzato su 6 cause e sui due formati) | passa |
| 04-C09 | `test_catalog_errors.py`: `test_missing_project_or_read_dataset_exits_3_before_the_client`, `test_rejected_session_exits_4_with_the_login_command`, `test_missing_session_exits_4`, `test_network_error_exits_5` (ognuno sui tre comandi); `test_bigquery_errors.py`: `test_not_found_message_can_be_replaced` | passa |
| 04-C10 | `test_catalog_library.py`: `test_view_name_error_is_a_dtm_error_and_a_value_error`, `test_public_names`, `test_functions_return_typed_objects_and_print_nothing`, `test_unavailable_labels_are_a_result_not_an_exception`, `test_errors_derive_from_the_package_base`, `test_types_are_frozen_dataclasses`, `test_to_json_rejects_other_values` | passa |
| 04-C11 | `test_catalog_isolation.py`: `test_the_fake_fails_on_writes_jobs_and_rows_even_through_error_translation`, `test_list_calls_carry_the_read_retry_and_timeout`, `test_the_three_commands_only_read_metadata` (con e senza `--labels`); `test_bigquery_errors.py`: `test_probe_uses_the_read_retry_and_timeout` | passa |
| 04-C12 | `test_catalog_secrets.py`: `test_successful_commands_keep_secrets_and_labels_out_of_logs`, `test_failing_commands_keep_secrets_out`, `test_rejected_session_keeps_secrets_out`, `test_bigquery_texts_stay_out_of_messages`, `test_interacta_texts_stay_out_of_the_warning` | passa |
| 04-C13 | `test_docs_site.py`: `test_site_has_catalog_pages`, `test_catalog_pages_are_in_the_navigation`, `test_api_page_documents_the_catalog_module`, `test_catalog_examples_use_only_fake_values`, `test_readme_and_home_mention_the_catalog` | passa |
| 04-C14 | `test_catalog_isolation.py`: `test_a_command_without_the_fake_is_stopped_by_the_network_guard`, `test_spec_files_use_only_fake_names`; più la guardia di rete autouse su tutti i test | passa |
| 04-C15 | `test_catalog_fields.py`: `test_link_columns_are_one_field_and_the_column_infix_is_removed`, `test_a_lone_url_column_is_the_value`, `test_cli_shows_link_columns_only_when_needed`, `test_cli_without_links_has_no_link_columns`, `test_cli_json_has_link_roles` | passa |

Caratterizzazione: `test_bigquery_errors.py` fissa i testi esatti dei messaggi della prova del
login (03-C04), verdi prima e dopo il passaggio a `_bigquery.bigquery_errors`; `test_auth_login.py`
è rimasto verde senza modifiche.

## Controlli automatici

| Controllo | Esito |
|---|---|
| `uv run ruff check .` | verde |
| `uv run ruff format --check .` | verde (51 file) |
| `uv run ty check` | verde |
| `uv run pytest -m "not integration"` | verde: 690 passati, 3 deselezionati (integrazione) |
| `uv run mkdocs build --strict` | verde |
| `uv run pre-commit run --all-files` | verde |
| `uv run pytest -m integration tests/integration/test_catalog_live.py` (facoltativo, con le variabili `DTM_IT_*` non versionate) | verde: 2 passati sul datamart reale |

## Copertura

Totale 99 % (soglia 85 %). File della spec:

| File | Copertura |
|---|---|
| `src/pynteracta_dtm/catalog.py` | 100 % |
| `src/pynteracta_dtm/_labels.py` | 100 % |
| `src/pynteracta_dtm/_bigquery.py` | 100 % |
| `src/pynteracta_dtm/cli/catalog.py` | 100 % |
| `src/pynteracta_dtm/cli/__init__.py` | 100 % |
| `src/pynteracta_dtm/exceptions.py` | 100 % |
| `src/pynteracta_dtm/auth.py` | 99 %: scoperte le righe 581–582, di `session_status`, non toccate da questa spec |

## Regole non negoziabili

| Regola | Esito |
|---|---|
| Segreti mai nei log (RNF-001) | rispettata: 04-C12; i messaggi di BigQuery e di Interacta sono testi fissi, con `from None` |
| Sessione Google nel portachiavi (RNF-002) | non toccata: il client BigQuery viene solo da `auth.bigquery_client` |
| Nulla di un ente nel repository (RNF-003) | rispettata: il diff della spec non contiene nomi di progetto, dataset, colonne, etichette o indirizzi reali (cercati); 04-C14 e 04-C13 lo controllano sui test e sulla documentazione; l'esito di T13 riporta solo conteggi |
| Scritture su BigQuery chiuse (RNF-004) | rispettata: solo `list_tables` e `get_table`; il client finto fa fallire ogni scrittura (04-C11) |
| Nessuna scrittura ripetuta (RNF-005) | rispettata: nessuna scrittura; le letture usano `READ_RETRY` |
| Tetto ai costi (RNF-006) | non pertinente: nessuna query, nessun job |
| Dati personali fuori dai log (RNF-007) | rispettata: gli eventi `catalog.*` riportano ruoli, nomi degli oggetti, conteggi ed esiti, mai etichette |
| Anteprima limitata (RNF-008) | non pertinente: nessuna riga letta |
| Test senza rete (RNF-009) | rispettata: BigQuery e Interacta simulati, guardia di rete attiva; il test dal vivo sta in `tests/integration/` |
| Soglie che non scendono (RNF-010) | rispettata: nessuna regola allentata |

## Coerenza

- Il codice fa ciò che dicono spec e piano. Una sola deviazione dal piano, registrata in
  `tasks.md`: il parametro `labels` di `field_map` è arrivato con T08 invece che con un
  `NotImplementedError` provvisorio in T06.
- Il PRD è aggiornato: RF-006…RF-009 confermati e precisati (compresi i campi link di 04-C15),
  nuova questione aperta sulle fonti della mappa dei campi nel datamart, riga nella storia. La spec
  non introduce requisiti nuovi e non contraddice PRD o ADR: nessun ADR necessario.
- `CLAUDE.md`: lo stack nomina `pynteracta` ≥ 0.21.0 per le etichette.

## Problemi trovati, risolti

- Il caso limite "`custom_dataset` uguale a `read_dataset` → si elencano tutti e due" non può
  verificarsi: la configurazione della spec 02 rifiuta i due dataset uguali. Corretto nella spec,
  insieme a questo rapporto: il profilo è rifiutato con il codice 3 prima del catalogo.
- La prova sul datamart reale (T13) ha trovato i campi link divisi tra campi e colonne fisse e
  l'infisso `_column_<id>` nel nome dalla colonna: corretti con spec, piano e task (04-C15, T15).

## Note

- La tabella di `catalog fields` è larga: su un terminale stretto Rich tronca le celle. Il JSON
  resta completo.
- Le colonne delle viste per community hanno nella descrizione di BigQuery l'etichetta del campo:
  è una possibile fonte di etichette senza Interacta, da valutare con la questione aperta del PRD
  sulle fonti della mappa.
