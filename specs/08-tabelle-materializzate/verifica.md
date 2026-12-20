# Verifica 08 – Tabelle materializzate: `tables check` e `tables materialize`

Data: 2026-12-20
Commit verificato: `caa204d` più la precisazione di spec e guida committata con questo rapporto
(branch `spec_08_tabelle_materializzate`)
Esito: **chiusa**. I controlli automatici sono verdi, tutti i task sono fatti, ogni criterio ha i suoi
test e la prova sul datamart reale è riuscita. Il primo giro della verifica (2026-12-19) aveva
trovato un problema, risolto come descritto in "Problemi".

## Task

| Task | Stato |
|---|---|
| T01–T18, T20 | fatti, un commit ciascuno (`08-T01`…`08-T18`, `08-T20`) |
| T19 – Prova di materializzazione sul datamart reale (manuale, facoltativa) | fatta dal maintainer (`08-T19`), 4 test su 4, esito in `tasks.md`; rilanciata con lo stesso esito dopo `caa204d` |
| Fuori task | `caa204d`: correzioni dalla review del codice (scadenza predefinita del dataset, vista d'origine eliminata dopo il piano) |

## Criteri → test

La mappa è ricavata dai marker `@pytest.mark.criterio`. Nessun marker cita un criterio inesistente.
I test stanno in `tests/unit/` e passano; quelli di `tests/integration/` sono esclusi dal giro
normale. La spec non prevede verifiche manuali obbligatorie.

| Criterio | Test | Esito |
|---|---|---|
| 08-C01 | `test_materialize_plan.py`: `test_a_free_name_is_created_and_a_managed_table_is_updated`; `test_materialize_write.py`: `test_a_new_table_is_created_and_filled`, `test_the_limit_of_the_declaration_goes_to_the_job`, `test_several_tables_in_order_of_name` | passa |
| 08-C02 | `test_materialize_plan.py`: `test_replace_takes_any_new_schema_with_a_warning`; `test_materialize_write.py`: `test_a_managed_table_is_replaced_in_place`, `test_a_changed_description_is_updated_and_a_removed_one_dropped`, `test_a_new_schema_replaces_the_old_one` | passa |
| 08-C03 | `test_materialize_history.py`: `test_the_first_run_creates_a_partitioned_table`, `test_the_declared_date_column_and_zone`; `test_materialize_plan.py`: `test_the_day_is_today_in_the_declared_zone` | passa |
| 08-C04 | `test_materialize_history.py`: `test_a_new_run_replaces_only_the_partition_of_the_day`, `test_there_is_no_option_for_another_day` | passa |
| 08-C05 | `test_materialize_history.py`: `test_an_added_column_is_added_to_the_table`, `test_a_removed_column_is_refused_without_writing`; `test_materialize_plan.py`: `test_history_refuses_removed_or_retyped_columns`, `test_history_accepts_added_columns_with_a_warning`, `test_order_and_case_of_columns_do_not_count` | passa |
| 08-C06 | `test_materialize_history.py`: `test_the_retention_is_set_changed_and_removed`, `test_the_default_partition_expiration_of_the_dataset_is_kept` | passa |
| 08-C07 | `test_tables_check.py`: `test_a_valid_declaration_reads_the_published_source`, `test_a_dry_run_refused_by_bigquery_makes_it_not_valid`, `test_the_date_column_already_returned_by_the_view`, `test_local_problems_and_valid_ones_together`, `test_columns_changed_from_the_existing_table_are_a_warning`, `test_unknown_name_before_the_network`, `test_no_client_without_declarations_to_try`, `test_names_select_the_declarations`, `test_cli_check_of_valid_declarations`, `test_cli_check_exits_7_and_shows_every_table`, `test_cli_check_as_json`; `test_tables_declarations.py`: `test_a_replace_declaration_with_the_defaults`, `test_a_history_declaration_with_every_key`, `test_history_defaults`, `test_declarations_that_are_not_valid`, `test_bytes_that_are_not_utf8_and_a_bad_name`, `test_local_problems_of_the_source_and_of_the_name`, `test_other_files_and_folders_in_tables_are_ignored`, `test_missing_tables_folder_means_no_declarations_and_a_file_is_an_error` | passa |
| 08-C08 | `test_materialize_plan.py`: `test_a_name_taken_by_something_else_is_a_conflict` | passa |
| 08-C09 | `test_materialize_plan.py`: `test_a_changed_mode_or_date_column_is_refused`, `test_a_history_marker_on_a_table_without_partition_is_refused`, `test_changes_of_the_declaration_are_shown`, `test_removing_description_and_retention_are_changes` | passa |
| 08-C10 | `test_materialize_plan.py`: `test_a_source_view_not_as_in_its_file_is_refused`, `test_the_source_with_a_description_equal_to_the_file` | passa |
| 08-C11 | `test_materialize_failures.py`: `test_a_job_stopped_by_the_limit_is_a_cost_failure`, `test_a_submission_refused_for_the_limit_is_a_cost_failure`; `test_materialize_plan.py`: `test_the_limit_of_the_declaration_in_the_plan`; `test_tables_check.py`: `test_estimate_over_the_limit_is_a_warning`, `test_the_limit_of_the_declaration_is_used_only_when_lower`, `test_cli_check_warns_on_stderr_and_exits_0_over_the_limit`; `test_tables_declarations.py`: `test_the_effective_limit_is_the_lower_one` | passa |
| 08-C12 | `test_materialize_cli.py`: `test_a_plan_that_cannot_run_exits_7_then_9_then_6`; `test_materialize_plan.py`: `test_one_problem_blocks_the_whole_plan`, `test_the_dry_run_is_made_also_for_a_refused_table`, `test_estimate_over_the_limit_blocks_the_plan`, `test_no_declarations_is_an_empty_plan_without_client` | passa |
| 08-C13 | `test_materialize_cli.py`: `test_a_yes_writes_after_one_question`, `test_anything_but_yes_writes_nothing`, `test_an_interrupted_question_writes_nothing`, `test_no_confirmation_possible_exits_2_before_the_network`, `test_dry_run_with_yes_is_a_usage_error`, `test_dry_run_shows_the_plan_and_writes_nothing`, `test_no_declarations_exits_0_without_asking` | passa |
| 08-C14 | `test_materialize_cli.py`: `test_the_exit_code_after_the_writes`, `test_a_failed_write_shows_the_report_and_exits_5`; `test_materialize_failures.py`: `test_refused_creation_stops_the_run`, `test_a_failed_job_stops_the_run_and_a_new_run_does_not_duplicate`, `test_errors_before_the_writes_of_a_table`, `test_a_source_that_cannot_be_read_again` | passa |
| 08-C15 | `test_materialize_cli.py`: `test_an_uncertain_write_exits_10_with_advice`; `test_materialize_failures.py`: `test_uncertain_job_is_read_once_and_never_sent_again`, `test_what_the_reading_of_the_job_finds`, `test_uncertain_metadata_write_is_unknown`, `test_interruption_between_tables`, `test_real_client_sends_the_copy_once` | passa |
| 08-C16 | `test_bigquery_errors.py`: `test_table_that_changed_after_the_plan_is_refused`; `test_materialize_failures.py`: `test_an_object_that_appeared_after_the_plan_is_not_replaced`, `test_a_table_changed_after_the_plan_is_not_written`, `test_a_source_view_changed_after_the_plan_stops`, `test_a_source_view_deleted_after_the_plan_stops`, `test_the_day_written_is_the_day_of_the_plan` | passa |
| 08-C17 | `test_deploy_isolation.py`: `test_the_code_names_the_writing_methods_only_in_the_writing_functions`; `test_materialize_isolation.py`: `test_fake_creates_and_updates_only_tables_of_the_custom_dataset`, `test_fake_copy_replaces_the_table_or_one_partition`, `test_fake_copy_refuses_what_the_tool_must_not_do`, `test_fake_copy_fails_on_a_missing_table_on_the_limit_and_on_the_schema`, `test_fake_job_errors_are_programmable_and_read_back`, `test_fake_records_the_retries_of_the_copy`, `test_only_declared_tables_are_written`, `test_a_refused_plan_writes_nothing`, `test_check_and_dry_run_write_nothing` | passa |
| 08-C18 | `test_materialize_secrets.py`: `test_successful_run`, `test_check`, `test_every_write_leaves_an_event_without_content`, `test_failures_keep_reasons_out_of_the_logs`, `test_dry_run_refusal_reasons_go_only_to_the_result`, `test_failing_command_keeps_tokens_out` | passa |
| 08-C19 | `test_materialize_cli.py`: `test_json_is_one_object_also_when_stopped_after_the_first_table`; `test_materialize_library.py`: `test_check_as_json`, `test_plan_as_json`, `test_report_as_json`, `test_an_interrupted_run_as_json` | passa |
| 08-C20 | `test_materialize_library.py`: `test_the_library_uses_no_standard_streams`, `test_a_plan_that_cannot_run_raises_before_any_request`, `test_stopped_and_uncertain_are_distinct_exceptions`, `test_public_names` | passa |
| 08-C21 | `test_bigquery_errors.py`: `test_denied_table_write_asks_for_the_permissions_on_tables_and_jobs`; `test_materialize_cli.py`: `test_an_expired_session_during_the_writes_exits_4_with_the_report`, `test_a_denied_write_names_the_permissions`, `test_a_missing_field_exits_3`, `test_without_a_session_exits_4`, `test_a_bigquery_error_in_the_plan_exits_5`, `test_an_unknown_name_exits_2`; `test_tables_check.py`: `test_cli_check_of_an_unknown_name_exits_2`, `test_cli_check_without_a_field_exits_3`, `test_cli_check_without_a_session_exits_4`, `test_cli_check_with_a_bigquery_error_exits_5` | passa |
| 08-C22 | `test_content_init.py`: `test_creates_tables_in_a_repository_prepared_before`, `test_existing_tables_is_skipped_and_kept`, `test_tables_that_is_a_file_is_a_configuration_error`, `test_the_agents_template_has_a_section_on_tables` | passa |
| 08-C23 | `test_docs_site.py`: `test_site_has_tables_pages`, `test_tables_pages_are_in_the_navigation`, `test_api_page_documents_tables_and_materialize`, `test_tables_page_covers_commands_keys_modes_and_exit_codes`, `test_readme_and_home_mention_the_tables`, `test_views_page_says_that_content_init_creates_tables`, `test_configuration_page_says_that_tables_use_content_dir`; `test_guide.py`: `test_the_tables_section_covers`, `test_the_guide_says_when_an_agent_can_materialize`, `test_the_guide_explains_the_exit_codes_of_materialize`, `test_the_example_declaration_in_the_guide_is_valid` | passa |
| 08-C24 | `test_docs_site.py`: `test_tables_examples_use_only_fake_values`; `test_materialize_isolation.py`: `test_the_command_without_the_fake_is_stopped_by_the_network_guard`, `test_spec_files_use_only_fake_values`, `test_live_test_is_skipped_without_its_variable`, `test_live_test_is_not_in_the_normal_run`, `test_cleanup_of_the_live_test_deletes_only_its_objects` | passa |

## Controlli automatici

| Controllo | Esito |
|---|---|
| `uv run ruff check .` | verde |
| `uv run ruff format --check .` | verde |
| `uv run ty check` | verde |
| `uv run pytest -m "not integration"` | verde, 2035 test passati, 21 esclusi |
| `uv run mkdocs build --strict` | verde |
| `uv run pre-commit run --all-files` | verde |

## Copertura

Totale 99,02 %, soglia 85 % (RNF-010): rispettata.

| File toccato | Copertura | Righe scoperte |
|---|---|---|
| `src/pynteracta_dtm/materialize.py` | 99 % | 455, 549, 766, 841 |
| `src/pynteracta_dtm/_tables.py` | 99 % | 230, 271, 364 |
| `src/pynteracta_dtm/tables.py` | 100 % | – |
| `src/pynteracta_dtm/cli/tables.py` | 99 % | 98 |
| `src/pynteracta_dtm/cli/_common.py` | 96 % | 129-130, 197-198, 225 |
| `src/pynteracta_dtm/content.py` | 98 % | 136, 260-261 |
| `src/pynteracta_dtm/_views.py` | 100 % | – |
| `src/pynteracta_dtm/_bigquery.py` | 100 % | – |
| `src/pynteracta_dtm/deploy.py` | 99 % | 382 |
| `src/pynteracta_dtm/exceptions.py` | 100 % | – |
| `src/pynteracta_dtm/cli/__init__.py` | 100 % | – |

Le righe scoperte sono rami di difesa: un errore di lettura non previsto che risale, un file di
dichiarazione illeggibile, un piano vuoto eseguito dalla libreria.

## Regole non negoziabili

| Regola | Controllo | Esito |
|---|---|---|
| Segreti mai nei log (RNF-001) | `test_materialize_secrets.py` (08-C18); nessun log nuovo con token o SQL | rispettata |
| Sessione Google (RNF-002) | la spec non tocca la sessione | non toccata |
| Nulla di un ente (RNF-003) | ricerca nel diff di progetto, dataset, client OAuth e indirizzi reali: solo valori `example`; test di isolamento sui valori finti | rispettata |
| Scritture su BigQuery chiuse (RNF-004) | le sole scritture sono `create_table` e `update_table` in `_create`/`_update` e il job di copia generato in `_start_copy`, verso tabelle dichiarate del dataset personalizzato; nessuna eliminazione; `test_materialize_isolation.py` e `test_deploy_isolation.py` (08-C17) | rispettata |
| Nessuna scrittura ripetuta (RNF-005) | `retry=None` e `job_retry=None` sulle scritture, `job_id` scelto prima, una sola rilettura del job; test con il client vero (08-C14) | rispettata |
| Tetto ai costi (RNF-006) | `maximum_bytes_billed` sulla prova a secco e sul job di copia | rispettata |
| Dati personali fuori dai log (RNF-007) | i log riportano dataset, tabella, azione, esito, job, righe e byte (08-C18) | rispettata |
| Anteprima limitata (RNF-008) | piano e resoconto non mostrano righe | rispettata |
| Test senza rete (RNF-009) | guardia di rete nei test; il test che scrive è in `tests/integration/`, con la variabile dedicata | rispettata |
| Soglie che non scendono (RNF-010) | soglia e regole invariate | rispettata |

## Coerenza

- PRD: i "Requisiti nuovi" della spec sono entrati con T20 (RF-021 confermato; RF-015, RF-023c,
  RF-023d, RF-023e, RF-024, RNF-004 e RNF-009 precisati; RNF-005 e §6 confermati; storia aggiornata).
  Nessun ADR nuovo serve: nulla allenta il PRD.
- `CLAUDE.md`: `tzdata` nello Stack.
- Codice e piano: coerenti; il piano registra fra i rischi la correzione di `caa204d`.
- Codice e spec: coerenti dopo la precisazione della spec descritta sotto.

## Problemi

Nessuno aperto. Trovato al primo giro e risolto:

1. **Scadenza predefinita delle partizioni del dataset.** La spec dice "Senza `retention_days` lo
   storico non scade" e "Se la chiave cambia o sparisce, la scadenza della tabella si aggiorna o si
   toglie" (sezione "I due modi", Conservazione; anche "Dati personali e segreti"). Dopo `caa204d`,
   se il dataset personalizzato ha una scadenza predefinita delle partizioni, lo storico senza
   `retention_days` ha quella scadenza, il piano non la segnala e togliere la chiave torna a quella
   predefinita. Il codice legge anche il dataset (`get_dataset`), una lettura che la spec non
   nomina. La guida (`resources/guide.md`, "without it every day is kept") dice lo stesso della spec;
   `docs/tables.md` è già aggiornato.

   Risolto con l'approvazione del maintainer: la spec (Conservazione e "Dati personali e segreti")
   descrive ora la scadenza predefinita del dataset e la lettura che la trova, e la guida dice che,
   senza `retention_days`, vale quella del dataset se c'è. 08-C06 resta valido così com'è (dataset
   senza scadenza predefinita); il comportamento con la scadenza predefinita è provato da
   `test_the_default_partition_expiration_of_the_dataset_is_kept`. Dopo la precisazione i controlli
   sono stati rilanciati, tutti verdi.
