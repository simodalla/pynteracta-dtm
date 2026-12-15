# Verifica 05 – Lettura del datamart

Data: 2026-12-15
Commit verificato: `229ba83` (branch `spec_05_lettura`)
Esito: **chiusa**. I controlli automatici sono tutti verdi, tutti i task sono fatti (anche il
manuale, T18, con l'esito compilato), ogni criterio ha i suoi test e non restano problemi aperti.

## Task

| Task | Stato |
|---|---|
| T01–T17, T19 | fatti, un commit ciascuno (`05-T01`…`05-T17`, `05-T19`) |
| T18 – Prova sul datamart reale (manuale, facoltativa) | fatto (`05-T18`), esito in `tasks.md`: solo conteggi, codici ed esiti; eseguita da Claude su richiesta del maintainer, con il suo profilo |
| T20 – Correzioni della revisione del codice | fatto prima dell'aggiornamento di spec, piano e task (`f732fc6`), registrato in `tasks.md` |
| T21 – Limiti del profilo che si possono solo stringere (ADR 0001) | fatto (`05-T21`) |
| T22 – Chiusura: documentazione dei limiti | fatto (`05-T22`) |
| T23 – Seconda revisione del codice: umask e cartelle dell'export | fatto (`05-T23`) |
| T24 – Colonne nascoste nel risultato delle viste | fatto (`05-T24`), dopo la revisione di sicurezza |

## Criteri → test

La mappa è ricavata dai marker `@pytest.mark.criterio`. Ogni criterio ha almeno un test. Nessun
marker cita un criterio inesistente. Tutti i test stanno in `tests/unit/` e passano. La spec non
prevede verifiche manuali obbligatorie.

| Criterio | Test | Esito |
|---|---|---|
| 05-C01 | `test_reading_query.py`: `test_run_query_dry_runs_then_runs_with_cap_and_default_dataset`, `test_query_prints_a_table`, `test_query_as_json` | passa |
| 05-C02 | `test_packaging.py`: `test_sqlglot_is_a_direct_dependency_below_the_next_major`; `test_reading_query.py`: `test_dry_run_refuses_a_non_read_without_calls`, `test_a_dry_run_that_is_not_select_is_refused`, `test_query_refuses_non_reads_with_2`, `test_query_refused_by_the_dry_run`; `test_sql_check.py`: `test_reads_are_accepted`, `test_everything_else_is_refused_with_the_reason` | passa |
| 05-C03 | `test_reading_query.py`: `test_estimate_over_the_cap_runs_no_job`, `test_estimate_equal_to_the_cap_runs`, `test_job_stopped_by_bigquery_for_the_cap`, `test_the_cap_comes_from_the_profile`, `test_query_over_the_cap_exits_with_6`, `test_query_stopped_by_bigquery_exits_with_6`, `test_max_bytes_billed_option_changes_the_cap`; `test_bigquery_errors.py`: `test_bytes_billed_limit_becomes_cost_limit_error` | passa |
| 05-C04 | `test_reading_query.py`: `test_dry_run_reports_type_estimate_limit_and_excess`, `test_dry_run_option`, `test_dry_run_of_a_non_read_exits_with_2` | passa |
| 05-C05 | `test_reading_query.py`: `test_query_from_a_file_and_from_stdin`, `test_query_source_errors` | passa |
| 05-C06 | `test_reading_query.py`: `test_max_rows_limits_the_rows_returned`, `test_rows_on_screen_are_capped`, `test_no_warning_when_every_row_is_shown`, `test_max_rows_below_one_is_a_usage_error`, `test_query_warning_suggests_export` | passa |
| 05-C07 | `test_reading_preview.py`: `test_table_preview_reads_rows_without_jobs_and_without_hidden_columns`, `test_number_of_rows`, `test_custom_dataset`, `test_hidden_columns_match_without_case`, `test_empty_table`, `test_preview_hides_columns_on_screen`, `test_preview_rows`, `test_preview_custom_dataset_and_empty_table`, `test_preview_custom_without_custom_dataset_exits_with_3`, `test_preview_warning_does_not_promise_every_row_with_export` | passa |
| 05-C08 | `test_reading_preview.py`: `test_view_preview_is_a_capped_query_without_hidden_columns`, `test_view_with_a_stale_schema_never_shows_a_hidden_column`, `test_view_whose_result_has_only_hidden_columns_is_refused`, `test_view_preview_without_hidden_columns_has_no_except`, `test_view_preview_over_the_cap_runs_no_job`, `test_all_columns_hidden`, `test_missing_or_denied_object`, `test_preview_view_over_the_cap_exits_with_6`, `test_preview_with_every_column_hidden_exits_with_2`, `test_preview_of_a_missing_object_exits_with_5`; `test_sql_check.py`: `test_quote_identifier` | passa |
| 05-C09 | `test_export_formats.py`: `test_format_from_extension_or_override`, `test_unknown_format`, `test_export_query_writes_every_row_page_by_page`, `test_query_export`, `test_preview_export_writes_the_preview_without_hidden_columns`, `test_unknown_export_format_is_a_usage_error`, `test_export_format_without_export_is_ignored`, `test_dry_run_with_export_is_a_usage_error` | passa |
| 05-C10 | `test_export_formats.py`: `test_csv_values`, `test_json_values`, `test_yaml_values`, `test_json_value_conversion_is_recursive`, `test_empty_result`, `test_output_json_on_screen_uses_the_export_values`, `test_table_on_screen_uses_the_csv_text`, `test_non_finite_floats_are_valid_json`, `test_non_finite_floats_on_screen_are_valid_json` | passa |
| 05-C11 | `test_export_formats.py`: `test_parquet_keeps_nested_and_typed_values`, `test_parquet_of_an_empty_result_has_the_schema`, `test_parquet_other_types`, `test_parquet_value_out_of_range_is_an_export_error`, `test_parquet_value_out_of_range_exits_with_2` | passa |
| 05-C12 | `test_packaging.py`: `test_export_extras_are_declared`; `test_export_formats.py`: `test_yaml_without_ruamel`, `test_libraries_are_not_needed_for_csv_and_json`, `test_parquet_without_pyarrow`, `test_export_query_checks_the_library_before_the_client`, `test_missing_library_exits_with_3_before_the_client` | passa |
| 05-C13 | `test_export_formats.py`: `test_missing_directories_are_created_and_files_replaced`, `test_failure_halfway_keeps_the_previous_file`, `test_parquet_failure_halfway_keeps_the_previous_file`, `test_export_query_error_on_a_page_keeps_the_previous_file`, `test_export_creates_directories_and_replaces_files`, `test_unwritable_directory_exits_with_1`, `test_unwritable_directory_starts_no_query`, `test_writer_failing_before_the_first_page_closes_the_client`, `test_export_keeps_the_mode_of_the_replaced_file_or_follows_the_umask`, `test_export_never_changes_the_umask_of_the_process`, `test_rejected_query_leaves_no_new_directories` | passa |
| 05-C14 | `test_config_reading_fields.py`: `test_defaults`, `test_file_values`, `test_sources_combine_file_variable_option`, `test_invalid_max_rows_is_refused_and_the_file_kept`, `test_invalid_max_rows_from_a_variable_exits_with_3`, `test_set_hidden_columns_writes_a_list`, `test_set_max_rows_writes_an_integer`, `test_hidden_columns_as_text_in_tables_and_as_a_list_in_json`, `test_library_resolution` | passa |
| 05-C15 | `test_reading_library.py`: `test_usage_errors_are_package_value_errors`, `test_cost_limit_error_carries_estimate_and_limit`, `test_cost_limit_error_without_estimate`, `test_query_rejected_error_carries_the_reason`, `test_public_names`, `test_results_are_frozen_dataclasses`, `test_functions_do_not_use_stdout_or_stdin`, `test_iter_query_closes_the_client_when_the_query_is_refused`; `test_reading_query.py`: `test_to_json_of_a_dry_run`; `test_export_formats.py`: `test_export_query_checks_the_format_before_the_client` | passa |
| 05-C16 | `test_sql_check.py`: `test_sqlglot_warnings_never_reach_the_logs`; `test_reading_secrets.py`: `test_successful_query_logs_job_bytes_and_rows_only`, `test_other_commands_keep_sql_and_rows_out_of_logs`, `test_query_over_the_cap_keeps_sql_out`, `test_bigquery_reason_goes_to_stderr_only`, `test_export_keeps_rows_and_path_out_of_logs`, `test_failing_commands_keep_tokens_out` | passa |
| 05-C17 | `test_reading_query.py`: `test_missing_project_or_read_dataset_before_the_client`; `test_reading_errors.py`: `test_missing_project_or_read_dataset_exits_3_before_the_client`, `test_rejected_session_exits_4_with_the_login_command`, `test_missing_session_exits_4`, `test_network_error_exits_5`, `test_syntax_error_exits_5_with_the_reason`; `test_bigquery_errors.py`: `test_report_reason_adds_the_first_bigquery_reason`, `test_without_report_reason_bad_request_keeps_the_fixed_text` | passa |
| 05-C18 | `test_reading_isolation.py`: `test_reading_fake_records_queries_and_returns_real_rows`, `test_reading_fake_lists_rows_of_a_table`, `test_writes_stay_forbidden`, `test_reads_are_forbidden_by_default`, `test_a_command_without_the_fake_is_stopped_by_the_network_guard`, `test_spec_files_are_found`, `test_spec_files_use_only_fake_names` | passa |
| 05-C19 | `test_docs_site.py`: `test_site_has_reading_pages`, `test_reading_pages_are_in_the_navigation`, `test_api_pages_document_the_public_names`, `test_reading_page_covers_commands_limits_and_formats`, `test_reading_examples_use_only_fake_values`, `test_configuration_page_documents_the_reading_keys`, `test_readme_home_and_installation_mention_reading_and_extras` | passa |
| 05-C20 | `test_reading_preview.py`: `test_empty_hidden_columns_option_does_not_reveal_columns`; `test_config_reading_fields.py`: `test_sources_combine_file_variable_option`, `test_hidden_columns_are_the_union`, `test_hidden_columns_cannot_be_removed`, `test_max_rows_is_the_minimum`, `test_max_rows_above_the_default_needs_the_file`, `test_invalid_value_names_its_source_even_when_it_would_not_win`, `test_python_overrides_can_only_narrow`, `test_config_show_table_reports_the_deciding_source`; `test_docs_site.py`: `test_pages_say_that_the_reading_limits_can_only_be_narrowed` | passa |

Caratterizzazione: `test_cli_config.py` (T02) fissa `config show` e `config get` prima dei campi
nuovi del profilo, verde prima e dopo.

## Controlli automatici

| Controllo | Esito |
|---|---|
| `uv run ruff check .` | verde |
| `uv run ruff format --check .` | verde (65 file) |
| `uv run ty check` | verde |
| `uv run pytest -m "not integration"` | verde: 998 passati, 10 deselezionati (integrazione) |
| `uv run mkdocs build --strict` | verde |
| `uv run pre-commit run --all-files` | verde |
| `tests/integration/test_reading_live.py` (facoltativo) | non eseguito in questa verifica: le stesse letture sono state provate a mano sul datamart reale con T18 |

## Copertura

Totale 98,82 % (soglia 85 %). File toccati dalla spec:

| File | Copertura |
|---|---|
| `src/pynteracta_dtm/reading.py` | 100 % |
| `src/pynteracta_dtm/_sql.py` | 100 % |
| `src/pynteracta_dtm/_bigquery.py` | 100 % |
| `src/pynteracta_dtm/cli/reading.py` | 100 % |
| `src/pynteracta_dtm/cli/__init__.py` | 100 % |
| `src/pynteracta_dtm/cli/config.py` | 100 % |
| `src/pynteracta_dtm/exceptions.py` | 100 % |
| `src/pynteracta_dtm/export.py` | 98 %: scoperte 310 e 312 (nome del file temporaneo già esistente, ritentato) e 352–353 (cartella creata da altri prima della pulizia) |
| `src/pynteracta_dtm/config.py` | 98 %: scoperte 138, 143, 155, 423 e 520–522, rami difensivi della convalida e della scrittura del file |
| `src/pynteracta_dtm/cli/_common.py` | 98 %: scoperte 120–121, non toccate da questa spec |

## Regole non negoziabili

| Regola | Esito |
|---|---|
| Segreti mai nei log (RNF-001) | rispettata: 05-C15 e 05-C16 cercano token, codici e segreti in log, errori e uscite, anche negli errori di BigQuery e di pyarrow |
| Sessione Google nel portachiavi (RNF-002) | non toccata: il client viene solo da `auth.bigquery_client` |
| Nulla di un ente nel repository (RNF-003) | rispettata: diff cercato per indirizzi, id e nomi reali; 05-C18 controlla i nomi finti nei test della spec e 05-C19 gli esempi della documentazione; l'esito di T18 riporta solo conteggi ed esiti |
| Scritture su BigQuery chiuse (RNF-004) | rispettata: solo `get_table`, `list_rows` e job di query senza tabella di destinazione; il controllo locale accetta una sola `SELECT` e la prova a secco esige `statement_type == "SELECT"`; il client finto fa fallire ogni scrittura (05-C17, 05-C18) |
| Nessuna scrittura ripetuta (RNF-005) | rispettata: nessuna scrittura; le letture usano `READ_RETRY` |
| Tetto ai costi (RNF-006) | rispettata: ogni job ha `maximum_bytes_billed`, la stima della prova a secco si confronta prima con il tetto, superamento → 6 (05-C03, 05-C05, 05-C08) |
| Dati personali fuori dai log (RNF-007) | rispettata: gli eventi `reading.*` ed `export.written` riportano tipo di istruzione, id dei job, byte, conteggi, formato e nome dell'oggetto, mai SQL né valori; gli errori di Parquet non citano il valore |
| Anteprima limitata (RNF-008, ADR 0001) | rispettata: tetto `max_rows` (minimo tra file, variabile e opzione), colonne nascoste come unione, escluse nella richiesta e, per le viste, anche dal risultato (05-C07, 05-C08, 05-C14, 05-C20) |
| Test senza rete (RNF-009) | rispettata: BigQuery simulato e guardia di rete attiva; il test dal vivo sta in `tests/integration/` |
| Soglie che non scendono (RNF-010) | rispettata: nessuna soglia o regola allentata |

## Coerenza

- Il codice fa ciò che dicono spec e piano. Le correzioni nate dalle revisioni (T20, T23, T24)
  sono entrate prima in spec, piano e task, o insieme al loro commit, e sono registrate in
  `tasks.md`.
- L'ADR 0001 cambia RF-001 e RNF-008: il PRD e la regola "Anteprima limitata" del `CLAUDE.md` sono
  aggiornati, con la riga nella storia del PRD.
- Requisiti nuovi: RF-023c è entrato nel PRD; RF-001 è precisato con `max_rows` e
  `hidden_columns`; RF-010, RF-011, RF-013 e RNF-008 sono confermati; `CLAUDE.md` nomina nello
  stack `sqlglot` e gli extra dell'export.

## Problemi trovati, risolti

- La prima revisione del codice ha trovato che `--max-rows` e `--hidden-columns` globali potevano
  allargare i limiti del profilo: deciso con l'ADR 0001 e implementato con T21 e T22.
- Le altre correzioni della prima revisione (client chiuso senza pagine lette, NaN in JSON, errori
  di pyarrow, `--dry-run` con `--export`, permessi del file) sono in T20.
- La seconda revisione ha trovato la umask del processo cambiata per un attimo e le cartelle
  lasciate da un export fallito: T23.
- La revisione di sicurezza ha trovato che una vista con lo schema salvato non aggiornato poteva
  mostrare una colonna nascosta: T24.

## Note

- `--export-format` senza `--export` è ignorato, come dice la spec (casi limite, 05-C09), seguendo
  le convenzioni di `pynteracta`. La revisione l'ha segnalato come opzione ignorata in silenzio:
  cambiarlo richiede una nuova decisione del maintainer.
- Nella prova reale non si sono potuti osservare l'avviso di troncamento di `preview` né il job
  fermato da BigQuery per il tetto (la stima lo intercetta prima); i test simulati li coprono.
