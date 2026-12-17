# Verifica 07 – Pubblicazione delle viste: `views deploy`

Data: 2026-12-17
Commit verificato: `4a43412` (branch `spec_07_pubblicazione_viste`)
Esito: **chiusa**. I controlli automatici sono verdi, tutti i task sono fatti, ogni criterio ha i suoi
test e la prova sul datamart reale è riuscita.

## Task

| Task | Stato |
|---|---|
| T01–T19, T21 | fatti, un commit ciascuno (`07-T01`…`07-T19`, `07-T21`) |
| T20 – Prova di pubblicazione sul datamart reale (manuale, facoltativa) | fatta dal maintainer dopo T21 (`07-T20`), 4 test su 4, esito in `tasks.md` |

## Criteri → test

La mappa è ricavata dai marker `@pytest.mark.criterio`. Nessun marker cita un criterio inesistente.
Tutti i test stanno in `tests/unit/` e passano. La spec non prevede verifiche manuali obbligatorie.

| Criterio | Test | Esito |
|---|---|---|
| 07-C01 | `test_deploy_cli.py`: `test_names_publish_only_those_views`; `test_deploy_plan.py`: `test_unpublished_file_is_to_be_created`; `test_deploy_write.py`: `test_new_view_is_created_with_sql_description_and_marker`, `test_second_run_writes_nothing`, `test_name_with_a_decomposed_accent` | passa |
| 07-C02 | `test_deploy_cli.py`: `test_names_publish_only_those_views`; `test_deploy_plan.py`: `test_managed_view_that_differs_is_to_be_replaced`; `test_deploy_write.py`: `test_replaced_view_keeps_everything_else`, `test_description_that_the_file_does_not_have_is_removed`, `test_only_the_description_changes` | passa |
| 07-C03 | `test_deploy_cli.py`: `test_nothing_to_publish_asks_nothing`; `test_deploy_plan.py`: `test_equal_view_is_unchanged_or_only_marked`, `test_equal_view_is_not_checked_even_if_its_sql_cannot_be_parsed`, `test_no_files_is_an_empty_plan`, `test_published_view_without_a_file_is_not_in_the_plan`; `test_deploy_write.py`: `test_equal_view_gets_only_the_marker`, `test_nothing_to_publish` | passa |
| 07-C04 | `test_deploy_cli.py`: `test_options_without_names_exit_2`, `test_protected_view_needs_its_option`; `test_deploy_plan.py`: `test_unmarked_view_that_differs_needs_adopt`, `test_options_need_names`; `test_deploy_write.py`: `test_protected_view_is_replaced_and_marked` | passa |
| 07-C05 | `test_deploy_cli.py`: `test_options_without_names_exit_2`, `test_protected_view_needs_its_option`; `test_deploy_plan.py`: `test_view_changed_by_hand_needs_force`, `test_options_need_names`; `test_deploy_write.py`: `test_protected_view_is_replaced_and_marked` | passa |
| 07-C06 | `test_deploy_order.py`: `test_cycle_through_a_published_view_is_invalid`; `test_deploy_plan.py`: `test_conflict_is_refused_whatever_the_options`, `test_invalid_file_stops_the_plan`, `test_every_problem_is_in_the_plan`, `test_invalid_view_to_protect_has_the_refusal_as_a_warning`, `test_unknown_name_is_an_error_before_any_request`, `test_estimate_over_the_cap_does_not_stop_the_plan` | passa |
| 07-C07 | `test_deploy_cli.py`: `test_deferred_view_still_refused_exits_7`; `test_deploy_isolation.py`: `test_fake_dry_runs_can_change_after_a_write`; `test_deploy_order.py`: `test_views_come_after_those_they_use`, `test_names_decide_between_independent_views`, `test_order_goes_through_a_published_view_without_a_file`, `test_order_goes_through_a_view_that_is_not_named`, `test_refused_view_that_uses_one_of_the_plan_is_to_be_checked_again`, `test_refused_view_through_a_published_one_is_to_be_checked_again`, `test_dependency_that_does_not_change_defers_nothing`, `test_local_refusals_are_never_deferred`, `test_views_are_written_in_order`, `test_deferred_view_is_checked_again_and_published`, `test_deferred_view_that_is_still_refused_stops_the_run`, `test_only_views_that_use_a_changed_one_are_checked_again` | passa |
| 07-C08 | `test_deploy_cli.py`: `test_unknown_name_exits_2`; `test_deploy_order.py`: `test_named_view_warns_about_a_dependency_with_a_different_file`, `test_named_view_does_not_warn_about_an_equal_dependency`, `test_named_view_with_an_unpublished_dependency_is_invalid` | passa |
| 07-C09 | `test_deploy_cli.py`: `test_plan_shows_order_actions_differences_columns_and_downstream`, `test_report_shows_outcomes_and_downstream`, `test_question_has_the_counts`, `test_yes_publishes_after_one_question`, `test_anything_else_writes_nothing`, `test_interrupted_question_writes_nothing`, `test_warnings_come_out_once`, `test_question_that_cannot_be_asked_exits_2`, `test_what_was_shown_is_published_even_if_the_file_changes`, `test_help_says_that_deploy_writes`; `test_deploy_write.py`: `test_the_content_of_the_plan_is_published_even_if_the_file_changes` | passa |
| 07-C10 | `test_deploy_cli.py`: `test_exit_code_of_a_report`, `test_dry_run_shows_the_plan_only`, `test_plan_with_problems_is_shown_and_exits_7_or_9`, `test_dry_run_and_yes_exclude_each_other` | passa |
| 07-C11 | `test_bigquery_errors.py`: `test_write_that_bigquery_refuses_has_failed`, `test_view_created_in_a_missing_dataset_has_failed`; `test_deploy_cli.py`: `test_stop_shows_the_report`; `test_deploy_failures.py`: `test_refused_write_stops_the_run`, `test_view_that_cannot_be_checked_again_is_not_attempted` | passa |
| 07-C12 | `test_bigquery_errors.py`: `test_every_other_write_error_is_uncertain`; `test_deploy_cli.py`: `test_stop_shows_the_report`; `test_deploy_failures.py`: `test_uncertain_write_is_read_once_and_never_sent_again`, `test_outcome_stays_unknown_if_the_view_cannot_be_read`, `test_uncertain_creation_and_marking`, `test_real_client_sends_a_write_once` | passa |
| 07-C13 | `test_bigquery_errors.py`: `test_write_on_something_that_changed_is_refused`; `test_deploy_cli.py`: `test_view_changed_during_the_question_exits_9`; `test_deploy_failures.py`: `test_view_changed_after_the_plan_is_not_replaced`, `test_view_deleted_after_the_plan_is_not_created`, `test_object_that_appeared_after_the_plan_is_not_replaced` | passa |
| 07-C14 | `test_deploy_cli.py`: `test_names_publish_only_those_views`; `test_deploy_order.py`: `test_columns_of_a_view_to_be_checked_again_are_not_known_yet`, `test_columns_of_a_deferred_view_are_in_the_report`; `test_deploy_plan.py`: `test_changed_columns_are_listed`, `test_no_changed_columns`; `test_deploy_write.py`: `test_changed_columns_stay_in_the_report`; `test_views_check.py`: `test_metadata_requests_of_the_check`; `test_views_columns.py`: `test_changed_columns_are_a_warning`, `test_other_differences_are_not_a_warning`, `test_same_sql_with_new_columns_is_a_warning`, `test_legacy_view_is_not_compared`, `test_published_check_does_not_compare_columns`, `test_cli_warns_and_keeps_the_exit_code` | passa |
| 07-C15 | `test_deploy_cli.py`: `test_names_publish_only_those_views`; `test_deploy_plan.py`: `test_column_without_a_name_is_invalid`; `test_views_columns.py`: `test_column_without_a_name_makes_the_view_invalid`, `test_explicit_name_like_an_automatic_one_is_valid`, `test_no_second_dry_run_without_suspect_names`, `test_nested_columns_without_a_name_are_allowed`, `test_other_errors_of_the_second_dry_run_are_errors`, `test_published_check_and_query_are_unchanged`, `test_cli_exits_with_7` | passa |
| 07-C16 | `test_deploy_cli.py`: `test_downstream_problems_do_not_undo_the_deploy`; `test_deploy_downstream.py`: `test_plan_names_the_views_that_use_a_replaced_one`, `test_views_written_by_the_plan_are_not_downstream`, `test_unchanged_and_marked_views_are_downstream`, `test_new_view_has_nothing_downstream`, `test_view_that_cannot_be_analysed_is_a_warning`, `test_downstream_views_are_checked_after_the_deploy`, `test_only_what_uses_a_replaced_view_is_checked_after_a_stop`, `test_nothing_is_checked_if_nothing_was_replaced`, `test_downstream_views_that_cannot_be_checked`, `test_interruption_while_checking_downstream_views`, `test_downstream_view_with_a_decomposed_accent` | passa |
| 07-C17 | `test_views_diff.py`: `test_diff_says_what_changed`, `test_description_is_part_of_the_marker`, `test_only_different_views_say_what_changed`, `test_fingerprint_follows_the_rule_of_equal_texts`, `test_marker_that_is_not_recognised_never_matches` | passa |
| 07-C18 | `test_deploy_isolation.py`: `test_fake_creates_a_view_and_never_replaces_one`, `test_fake_updates_only_the_named_fields_of_the_version_read`, `test_fake_forbids_other_writes`, `test_fake_write_errors_say_if_the_write_happened`, `test_only_views_with_a_file_are_written`, `test_other_commands_write_nothing`, `test_the_code_names_the_writing_methods_only_in_two_functions_of_deploy` | passa |
| 07-C19 | `test_deploy_plan.py`: `test_plan_does_not_show_its_content_in_repr`; `test_deploy_secrets.py`: `test_successful_deploy`, `test_every_write_leaves_an_event_without_content`, `test_reasons_of_bigquery_go_only_to_the_result`, `test_failing_command_keeps_tokens_out` | passa |
| 07-C20 | `test_deploy_library.py`: `test_json_of_a_plan`, `test_json_of_a_report`, `test_the_exception_of_a_stop_has_the_report`, `test_json_of_the_cli_is_the_result_of_the_library`, `test_json_is_one_object_after_an_interruption` | passa |
| 07-C21 | `test_deploy_library.py`: `test_the_exception_of_a_stop_has_the_report`, `test_library_never_prints_nor_reads`, `test_exceptions_belong_to_the_package`, `test_public_names_exist_and_are_documented`, `test_json_of_the_cli_is_the_result_of_the_library`; `test_deploy_write.py`: `test_plan_that_cannot_be_published` | passa |
| 07-C22 | `test_bigquery_errors.py`: `test_denied_write_asks_for_the_permission_to_write_views`, `test_forbidden_for_another_reason_keeps_it`, `test_errors_before_the_write_is_sent`; `test_deploy_cli.py`: `test_missing_field_exits_3`, `test_missing_session_exits_4`, `test_bigquery_error_in_the_plan_exits_5_without_output`, `test_session_that_expires_after_the_first_write_exits_4`, `test_stop_shows_the_report`; `test_deploy_failures.py`: `test_denied_write_says_which_permission_is_missing`, `test_error_before_the_second_write_is_sent`; `test_deploy_plan.py`: `test_bigquery_error_while_planning` | passa |
| 07-C23 | `test_docs_site.py`: `test_api_page_documents_deploy`, `test_views_page_covers_deploy`, `test_views_page_covers_the_news_of_check_and_diff`, `test_no_page_says_that_views_cannot_be_published`, `test_readme_and_home_mention_deploy`; `test_guide.py`: `test_the_workflow_goes_from_exploring_to_deploying`, `test_the_guide_says_when_an_agent_can_use_the_options`, `test_the_guide_forbids_running_again_after_an_uncertain_write`, `test_the_guide_does_not_say_that_the_tool_cannot_publish`, `test_the_template_of_agents_md_asks_who_approves_the_plan` | passa |
| 07-C24 | `test_deploy_isolation.py`: `test_the_command_without_the_fake_is_stopped_by_the_network_guard`, `test_spec_files_use_only_fake_values`, `test_live_test_is_skipped_without_its_variable`, `test_live_test_is_not_in_the_normal_run`, `test_cleanup_of_the_live_test_deletes_only_its_views` | passa |

## Controlli automatici

| Controllo | Esito |
|---|---|
| `uv run ruff check .` | verde |
| `uv run ruff format --check .` | verde (99 file) |
| `uv run ty check` | verde |
| `uv run pytest -m "not integration"` | verde: 1751 passati, 17 deselezionati (integrazione) |
| `uv run mkdocs build --strict` | verde |
| `uv run pre-commit run --all-files` | verde |
| `tests/integration/test_deploy_live.py` (facoltativo) | passato: 4 test su 4, lanciato dal maintainer il 2026-12-17 |

## Copertura

Totale 99 % (soglia 85 %). File toccati dalla spec:

| File | Copertura |
|---|---|
| `_views.py`, `_bigquery.py`, `exceptions.py` | 100 % |
| `deploy.py` | 99 %: scoperta 404 (avviso quando non si conoscono le dipendenze di una vista da cui un file dipende) |
| `views.py` | 99 %: scoperte 265 (nome di vista che BigQuery non ammette) e 297 (confronto delle colonne saltato se la prova a secco non dà lo schema) |
| `cli/views.py` | 99 %: scoperte 72 (avviso di `pull --force`, spec 06) e 276 (lettura del terminale, che i test sostituiscono) |
| `cli/_common.py` | 98 %: scoperte 127–128, non toccate da questa spec |

## Regole non negoziabili

| Regola | Esito |
|---|---|
| Segreti mai nei log (RNF-001) | rispettata: 07-C19 cerca token ed email nei log, nei casi riusciti e in quelli falliti |
| Sessione Google nel portachiavi (RNF-002) | non toccata: il client viene solo da `auth.bigquery_client` |
| Nulla di un ente nel repository (RNF-003) | rispettata: identificativi reali cercati nel diff del branch, nessuno presente; 07-C24 controlla i file della spec. L'esito di T20 non riporta nomi né valori |
| Scritture su BigQuery chiuse (RNF-004) | rispettata: nel pacchetto ci sono una sola `create_table` e una sola `update_table`, in `deploy.py`, sul dataset personalizzato e con il contenuto di un file; nessuna eliminazione né SQL di scrittura (07-C18). L'eliminazione delle viste di prova sta solo nel test di integrazione |
| Nessuna scrittura ripetuta (RNF-005) | rispettata: `retry=None` in tutte e due le scritture; un test con il client vero e un trasporto finto conta le richieste (07-C12) |
| Tetto ai costi (RNF-006) | rispettata: il solo job è la prova a secco di `_views.py`, con il tetto (07-C18) |
| Dati personali fuori dai log (RNF-007) | rispettata: gli eventi `views.*` riportano dataset, nomi delle viste, id dei job, byte, conteggi ed esiti, mai SQL, descrizioni o motivi (07-C19) |
| Anteprima limitata (RNF-008, ADR 0001) | non toccata: nessun comando della spec mostra righe |
| Test senza rete (RNF-009) | rispettata: BigQuery simulato e guardia di rete attiva; il test che scrive è escluso dal giro normale e salta senza `DTM_IT_ALLOW_WRITES` (07-C24) |
| Soglie che non scendono (RNF-010) | rispettata: `pyproject.toml`, hook e CI non sono cambiati |

## Coerenza

- Requisiti nuovi: RF-023e è nel PRD; RF-019 e RF-020 sono confermati, RF-017, RF-018, RF-024, RNF-004
  e RNF-009 precisati. La questione "Scritture nei test di integrazione" è chiusa. Nessun ADR
  necessario: RNF-004 si precisa senza allentarsi.
- Nessuna dipendenza nuova: lo stack del `CLAUDE.md` resta com'è.
- Durante T14 il piano è stato corretto: dava al codice 4 la precedenza sul 10, mentre la spec mette
  il 10 per primo. Il codice segue la spec.

## Problemi trovati

Nessuno che impedisca la chiusura.

Da sapere: se la sostituzione di una vista ha un esito incerto, le viste a valle di quella non si
riprovano, anche quando la rilettura trova la nuova versione. La spec chiede la riprova solo per le
viste sostituite, e il comando esce comunque con 10 e invita a guardare la vista pubblicata.
