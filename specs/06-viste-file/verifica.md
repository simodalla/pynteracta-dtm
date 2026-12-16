# Verifica 06 – Viste come file: repository dei contenuti, pull, check e diff

Data: 2026-12-16
Commit verificato: `542daf2` (branch `spec_06_viste_file`)
Esito: **chiusa**. I controlli automatici sono verdi, tutti i task sono fatti e ogni criterio ha i
suoi test. Resta una questione da provare su BigQuery reale, che non è una violazione della spec.

## Task

| Task | Stato |
|---|---|
| T01–T17, T19 | fatti, un commit ciascuno (`06-T01`…`06-T17`, `06-T19`) |
| T18 – Prova sul datamart reale (manuale, facoltativa) | fatta dal maintainer (`06-T18`), 2 test su 2, esito in `tasks.md` |
| T20 – Correzioni della revisione del codice | fatto dopo T19 (`3719b89`, con l'unione di `main`, e `542daf2`), registrato in `tasks.md` |

## Criteri → test

La mappa è ricavata dai marker `@pytest.mark.criterio`. Nessun marker cita un criterio inesistente.
Tutti i test stanno in `tests/unit/` e passano. La spec non prevede verifiche manuali obbligatorie.

| Criterio | Test | Esito |
|---|---|---|
| 06-C01 | `test_content_init.py`: `test_creates_a_missing_directory`, `test_second_run_leaves_everything_as_it_was`, `test_existing_directory_gets_only_what_is_missing`, `test_dangling_link_is_not_followed`, `test_without_content_dir_exits_with_3`, `test_directory_that_cannot_be_created_exits_with_1`, `test_views_that_is_a_file_is_a_configuration_error` | passa |
| 06-C02 | `test_guide.py`: `test_prints_the_guide_without_reading_the_profile`, `test_json_has_the_version_and_the_text`, `test_guide_covers`, `test_every_command_in_the_guide_exists`, `test_guide_lists_every_exit_code`, `test_the_example_in_the_guide_is_a_valid_view_file` | passa |
| 06-C03 | `test_content_files.py`: `test_names_allowed_by_bigquery`, `test_written_description_reads_back`, `test_no_header_without_description`, `test_indentation_of_the_first_line_is_kept`; `test_views_names.py`: `test_a_decomposed_name_is_matched_to_its_file`, `test_both_forms_can_be_given`; `test_views_pull.py`: `test_writes_one_file_per_standard_view`, `test_empty_description_gives_no_header`, `test_empty_dataset_writes_nothing`, `test_names_with_dashes_spaces_and_accents`, `test_cli_pull_prints_only_the_outcomes` | passa |
| 06-C04 | `test_content_files.py`: `test_header_in_the_published_sql_is_not_repeated`, `test_same_text_ignores_invisible_differences`, `test_same_text_sees_every_other_difference`; `test_views_diff.py`: `test_everything_is_equal_after_a_pull`; `test_views_pull.py`: `test_same_file_is_not_touched`, `test_different_file_is_kept_unless_forced`, `test_name_that_is_not_a_standard_view_writes_nothing`, `test_failed_write_keeps_what_was_written`, `test_header_in_the_published_sql_is_not_written_twice`, `test_names_that_differ_only_in_case_never_overwrite`, `test_cli_pull_warns_about_different_files`, `test_cli_pull_of_an_unknown_name`, `test_cli_pull_that_cannot_write`, `test_a_path_that_is_not_a_file_has_its_own_reason` | passa |
| 06-C05 | `test_views_errors.py`: `test_only_metadata_and_capped_dry_runs_reach_bigquery`; `test_views_pull.py`: `test_materialized_and_legacy_views_are_skipped`, `test_cli_pull_warns_about_skipped_views` | passa |
| 06-C06 | `test_content_files.py`: `test_any_other_comment_is_part_of_the_sql`, `test_invalid_files_give_a_reason_without_their_content`, `test_unreadable_file_is_invalid`, `test_invalid_view_names`, `test_invalid_file_name_is_an_invalid_file`; `test_views_check.py`: `test_file_refused_by_the_local_check`, `test_other_files_and_folders_are_ignored`, `test_missing_views_directory_is_empty`, `test_cli_check_exits_with_7_and_reports_every_view` | passa |
| 06-C07 | `test_bigquery_errors.py`: `test_report_reason_falls_back_to_the_exception_text`, `test_refusal_reason_is_the_first_reason_or_the_exception_text`; `test_sql_references.py`: `test_strip_final_semicolon`; `test_views_check.py`: `test_dry_run_has_the_cap_and_no_default_dataset`, `test_positions_given_by_bigquery_are_those_of_the_file`, `test_view_refused_by_bigquery_does_not_stop_the_others`, `test_statement_that_bigquery_does_not_call_a_read_is_invalid`, `test_estimate_over_the_cap_is_only_reported`, `test_dry_run_refused_for_the_cap_is_a_valid_view`, `test_names_limit_the_check`, `test_name_without_a_file_is_an_error_before_any_request`, `test_cli_check_of_valid_views`, `test_cli_check_exits_with_7_and_reports_every_view`, `test_cli_check_reports_the_estimate_over_the_cap` | passa |
| 06-C08 | `test_views_check.py`: `test_published_views_are_read_and_files_are_not`, `test_published_view_that_no_longer_works`, `test_published_names`, `test_name_that_is_not_a_published_standard_view`, `test_cli_check_of_published_views`; `test_views_dependencies.py`: `test_published_views_touched_by_an_invalid_one`; `test_views_names.py`: `test_bigquery_receives_the_name_it_published`, `test_two_published_names_that_differ_only_in_form_are_both_kept` | passa |
| 06-C09 | `test_sql_references.py`: `test_table_references`, `test_table_references_of_a_text_that_cannot_be_parsed`; `test_views_check.py`: `test_cli_check_of_a_valid_view_that_depends_on_an_invalid_one`, `test_cli_check_prints_the_warnings`; `test_views_dependencies.py`: `test_views_touched_by_an_invalid_one`, `test_named_view_checks_what_it_depends_on_without_listing_it`, `test_locally_invalid_dependency_touches_the_others`, `test_only_views_of_the_custom_dataset_are_dependencies`, `test_warning_when_the_dependency_is_not_as_published`, `test_invisible_differences_and_descriptions_give_no_warning`, `test_views_in_a_cycle_are_invalid`, `test_cycle_reason_names_only_its_own_views`, `test_published_views_touched_by_an_invalid_one`, `test_published_sql_that_cannot_be_parsed_is_still_checked`, `test_header_in_the_published_sql_does_not_hide_dependencies`, `test_dependencies_go_through_published_views_without_a_file`, `test_published_views_that_depend_on_each_other_do_not_loop`, `test_unmanaged_view_that_cannot_be_parsed_gives_a_warning`, `test_a_chain_through_files_and_published_views_is_followed_to_the_end` | passa |
| 06-C10 | `test_content_files.py`: `test_no_text_is_the_same_as_empty_text`; `test_views_diff.py`: `test_every_outcome`, `test_conflicts_have_a_reason`, `test_unified_difference_goes_from_published_to_file`, `test_header_in_the_published_sql_leaves_only_the_description`, `test_empty_dataset_and_missing_directory`, `test_cli_diff_shows_outcomes_and_differences`, `test_cli_diff_prints_the_sql_as_it_is`; `test_views_names.py`: `test_a_decomposed_name_is_matched_to_its_file` | passa |
| 06-C11 | `test_views_diff.py`: `test_names_limit_the_comparison`, `test_name_that_is_neither_a_file_nor_a_view`, `test_cli_diff_exit_code`, `test_cli_diff_of_an_unknown_name` | passa |
| 06-C12 | `test_content_init.py`: `test_content_dir_that_is_a_file_exits_with_3`; `test_views_check.py`: `test_other_errors_name_the_view`, `test_denied_dataset_is_an_error_even_without_files`; `test_views_errors.py`: `test_missing_field_exits_3_before_the_client`, `test_content_dir_that_is_not_a_directory_exits_3`, `test_views_that_is_a_file_exits_3`, `test_read_dataset_is_not_needed`, `test_missing_session_exits_4`, `test_revoked_session_exits_4`, `test_metadata_error_exits_5_without_partial_results`, `test_dry_run_error_exits_5_without_partial_results`, `test_views_that_cannot_be_read_is_not_reported_as_a_write`; `test_views_pull.py`: `test_bigquery_error_on_one_view_writes_nothing` | passa |
| 06-C13 | `test_views_errors.py`: `test_only_metadata_and_capped_dry_runs_reach_bigquery`; `test_views_isolation.py`: `test_fake_views_have_sql_description_and_dialect`, `test_dry_runs_are_programmed_by_text`, `test_everything_but_metadata_and_dry_runs_is_forbidden` | passa |
| 06-C14 | `test_sql_references.py`: `test_the_sql_never_reaches_logs_or_screen`; `test_views_secrets.py`: `test_successful_runs_log_names_counts_and_outcomes_only`, `test_bigquery_reasons_go_only_to_the_result`, `test_denied_requests_keep_secrets_out`, `test_failing_commands_keep_tokens_out` | passa |
| 06-C15 | `test_content_init.py`: `test_creates_a_missing_directory`; `test_guide.py`: `test_json_has_the_version_and_the_text`; `test_views_library.py`: `test_json_of_the_cli_is_the_result_of_the_library`; `test_views_pull.py`: `test_cli_pull_prints_only_the_outcomes` | passa |
| 06-C16 | `test_content_files.py`: `test_file_without_header_is_a_view_without_description`, `test_header_gives_the_description`, `test_header_without_description`, `test_new_exceptions_belong_to_the_package`; `test_content_init.py`: `test_same_outcome_from_python`; `test_views_library.py`: `test_json_of_the_cli_is_the_result_of_the_library`, `test_library_never_prints`, `test_unknown_names_are_errors_and_other_outcomes_are_not`, `test_public_names_exist_and_are_documented` | passa |
| 06-C17 | `test_docs_site.py`: `test_views_examples_use_only_fake_values`; `test_views_isolation.py`: `test_a_command_without_the_fake_is_stopped_by_the_network_guard`, `test_guide_and_templates_use_only_fake_values`, `test_spec_files_use_only_fake_projects_and_emails` | passa |
| 06-C18 | `test_docs_site.py`: `test_site_has_views_pages`, `test_views_pages_are_in_the_navigation`, `test_api_page_documents_content_and_views`, `test_views_page_covers_commands_format_and_exit_codes`, `test_views_examples_use_only_fake_values`, `test_configuration_page_says_who_uses_content_dir`, `test_readme_and_home_mention_the_views` | passa |

## Controlli automatici

| Controllo | Esito |
|---|---|
| `uv run ruff check .` | verde |
| `uv run ruff format --check .` | verde (85 file) |
| `uv run ty check` | verde |
| `uv run pytest -m "not integration"` | verde: 1414 passati, 12 deselezionati (integrazione) |
| `uv run mkdocs build --strict` | verde |
| `uv run pre-commit run --all-files` | verde |
| `tests/integration/test_views_live.py` (facoltativo) | passato: 2 test su 2 con T18 e di nuovo il 2026-12-16 dopo le correzioni della revisione, lanciato dal maintainer |

## Copertura

Totale 99 % (soglia 85 %). File toccati dalla spec:

| File | Copertura |
|---|---|
| `_bigquery.py`, `_sql.py`, `exceptions.py`, `export.py`, `cli/__init__.py`, `cli/content.py` | 100 % |
| `views.py` | 99 %: scoperta 404 (nome di vista che BigQuery non ammette) |
| `content.py` | 98 %: scoperte 250–251 (SQL pubblicato con intestazione non chiusa) |
| `cli/views.py` | 98 %: scoperta 59 (avviso di `pull --force` su un file non scritto) |
| `cli/_common.py` | 98 %: scoperte 124–125, non toccate da questa spec |
| `_files.py` | 90 %: scoperte 26, 28 e 68–69, rami difensivi spostati da `export.py` |

## Regole non negoziabili

| Regola | Esito |
|---|---|
| Segreti mai nei log (RNF-001) | rispettata: 06-C14 cerca token, segreti ed email in log e standard error |
| Sessione Google nel portachiavi (RNF-002) | non toccata: il client viene solo da `auth.bigquery_client` |
| Nulla di un ente nel repository (RNF-003) | rispettata: progetto, dataset e client del profilo reale cercati nei commit del branch, nessuno presente; 06-C17 controlla test, guida, tracce e pagina |
| Scritture su BigQuery chiuse (RNF-004) | rispettata: solo `list_tables`, `get_table` e prove a secco; il client finto fa fallire ogni altra richiesta (06-C13) |
| Nessuna scrittura ripetuta (RNF-005) | rispettata: nessuna scrittura su BigQuery; le letture usano `READ_RETRY` |
| Tetto ai costi (RNF-006) | rispettata: ogni prova a secco ha `maximum_bytes_billed` (06-C07, 06-C13) |
| Dati personali fuori dai log (RNF-007) | rispettata: gli eventi `views.*` e `content.initialized` riportano dataset, nomi delle viste, id dei job, byte, conteggi ed esiti |
| Anteprima limitata (RNF-008, ADR 0001) | non toccata: nessun comando della spec mostra righe |
| Test senza rete (RNF-009) | rispettata: BigQuery simulato e guardia di rete attiva; il test dal vivo sta in `tests/integration/` |
| Soglie che non scendono (RNF-010) | rispettata: `pyproject.toml` e i controlli non sono cambiati |

## Coerenza

- Requisiti nuovi: RF-023d è nel PRD; RF-015…RF-018 e RF-024 sono confermati e precisati, RF-020 per
  la parte usata da `check`. Nessun ADR necessario.
- Nessuna dipendenza nuova: lo stack del `CLAUDE.md` resta com'è.
- In `test_export_formats.py` è cambiata una riga, che il piano voleva intatta: il test sostituiva
  una funzione attraverso un modulo che `export.py` non importa più. Il controllo è lo stesso.

## Problemi trovati, risolti

La revisione del codice ha trovato 8 problemi; 7 sono corretti con T20. Tre correzioni hanno
precisato la spec, con l'approvazione del maintainer del 2026-12-16:

1. `content init` esce con 3 se in `content_dir` esiste un file di nome `views`;
2. un commento dopo il `;` finale è ammesso e resta nel SQL, anche in `query` (spec 05);
3. `views check` segue le dipendenze anche attraverso le viste pubblicate senza file, e avvisa se il
   loro SQL non si può analizzare.

## Questione aperta

Non verificato su BigQuery: una vista su una tabella che richiede un filtro sulla partizione potrebbe
risultare non valida in `views check`, perché la prova non ha filtri. Il codice fa ciò che la spec
chiede; serve una prova reale per decidere se precisarla.
