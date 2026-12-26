# Verifica 12 – Usabilità della CLI: opzioni, output e avanzamento

Data: 2026-12-26
Commit verificato: `db15644` (branch `spec_12_usabilita-cli`)
Esito: **chiusa**. Tutti i task sono fatti, ogni criterio ha almeno un test, i controlli automatici
sono verdi, la copertura è sopra soglia e le regole non negoziabili sono rispettate.

## Task

| Task | Stato |
|---|---|
| T01–T17, T19 | fatti, un commit ciascuno (`12-T01`…`12-T17`, `12-T19`) |
| T18 – Prova dell'avanzamento su un terminale vero (manuale) | fatta con il maintainer il 2026-12-26 (`db15644`), esito in `tasks.md` |

## Criteri → test

La mappa è ricavata dai marker `@pytest.mark.criterio`: nessun criterio è senza test e nessun
riferimento cita un criterio inesistente. I test stanno in `tests/unit/`.

| Criterio | Test | Esito |
|---|---|---|
| 12-C01 | `test_cli_output.py`: `test_the_option_works_before_and_after_the_command`, `test_an_unknown_format_is_a_usage_error_in_both_positions`, `test_a_command_without_a_format_refuses_the_option_after_it`, `test_the_option_is_exactly_where_the_format_has_an_effect` | passa |
| 12-C02 | `test_cli_output.py`: `test_the_option_after_the_command_wins` | passa |
| 12-C03 | `test_cli_output.py`: `test_the_variable_gives_the_format_without_options`, `test_an_option_wins_over_the_variable`, `test_an_empty_or_missing_variable_means_table`, `test_a_write_cannot_ask_when_the_variable_says_json` | passa |
| 12-C04 | `test_cli_output.py`: `test_an_invalid_variable_is_a_configuration_error_before_the_network`, `test_an_invalid_variable_does_not_matter_with_an_option`, `test_an_invalid_variable_does_not_matter_where_the_format_is_not_used`, `test_the_help_names_the_variable` | passa |
| 12-C05 | `test_cli_output.py`: `test_h_is_help`, `test_capital_v_is_version`<br>`test_deploy_cli.py`: `test_y_is_yes`<br>`test_materialize_cli.py`: `test_y_is_yes` | passa |
| 12-C06 | `test_fields.py`: `test_requested_names_are_cleaned_and_keep_their_order`, `test_chosen_fields_have_their_own_names_in_the_requested_order`<br>`test_tasks_cli.py`: `test_list_shows_the_chosen_fields_in_order`, `test_get_shows_the_chosen_fields_in_order`<br>`test_tasks_library.py`: `test_export_writes_the_chosen_fields_in_order`<br>`test_tasks_query.py`: `test_the_exact_query_without_a_choice_of_fields`, `test_only_the_columns_of_the_chosen_fields_are_read`, `test_the_join_of_a_chosen_name_is_the_only_one`, `test_a_filter_on_a_field_not_chosen_still_applies`, `test_the_state_alone_does_not_read_the_completion_date`, `test_a_missing_column_that_is_not_needed_is_not_an_error` | passa |
| 12-C07 | `test_reading_preview.py`: `test_table_with_chosen_columns_is_read_in_schema_order_and_shown_as_asked`, `test_view_with_chosen_columns_selects_only_those`, `test_a_nested_column_is_read_whole`, `test_preview_shows_and_exports_the_chosen_columns_in_order` | passa |
| 12-C08 | `test_fields.py`: `test_a_choice_without_names_is_refused`, `test_every_refused_field_is_named_with_its_reason`, `test_the_cli_exits_with_2`<br>`test_reading_preview.py`: `test_hidden_or_empty_choices_are_refused_without_requests`, `test_an_unknown_column_is_refused_after_the_metadata_only`, `test_a_view_with_a_stale_schema_does_not_offer_or_read_a_hidden_column`, `test_the_library_refuses_with_the_same_error`<br>`test_tasks_cli.py`: `test_refused_fields_exit_2_without_requests`, `test_refused_fields_leave_the_exported_file_as_it_was`<br>`test_tasks_library.py`: `test_pages_and_export_refuse_a_field_before_the_client`<br>`test_tasks_query.py`: `test_refused_fields_stop_before_the_client` | passa |
| 12-C09 | `test_tasks_cli.py`: `test_the_table_of_list_reads_and_shows_the_short_fields`, `test_json_export_and_get_keep_every_field`, `test_a_missing_column_that_the_table_does_not_show`, `test_the_help_of_list_names_the_fields_of_the_table` | passa |
| 12-C10 | `test_cli_output.py`: `test_a_long_value_wraps_in_its_cell_on_a_terminal`, `test_the_terminal_is_the_one_of_standard_output`, `test_a_table_has_one_line_for_each_row`, `test_a_table_without_rows_has_only_the_header`, `test_a_command_writes_whole_values_outside_a_terminal` | passa |
| 12-C11 | `test_cli_output.py`: `test_json_on_a_terminal_is_indented_and_readable`, `test_the_terminal_is_the_one_of_standard_output`, `test_json_is_one_compact_line_with_the_same_content`<br>`test_export_formats.py`: `test_json_file_byte_for_byte` | passa |
| 12-C12 | `test_cli_config.py`: `test_show_and_list_have_the_same_text_for_lists_and_bytes`<br>`test_cli_output.py`: `test_bytes_have_a_binary_unit`<br>`test_exports_cli.py`: `test_check_of_valid_declarations_exits_0`, `test_dry_run_shows_the_plan_and_touches_nothing`, `test_billed_bytes_have_a_unit_in_the_report_and_are_an_integer_in_json`<br>`test_materialize_cli.py`: `test_bytes_have_a_unit_in_the_tables_and_are_integers_in_json`, `test_bytes_that_are_not_known_are_an_empty_cell`<br>`test_reading_query.py`: `test_dry_run_option`<br>`test_tables_check.py`: `test_cli_check_leaves_unknown_bytes_empty`<br>`test_views_check.py`: `test_cli_check_reports_the_estimate_over_the_cap` | passa |
| 12-C13 | `test_cli_config.py`: `test_show_and_list_have_the_same_text_for_lists_and_bytes` | passa |
| 12-C14 | `test_progress.py`: `test_phases_of_pull_and_diff`, `test_phases_of_check`, `test_published_dependencies_add_to_the_count`, `test_phases_of_deploy`, `test_phases_of_tables`, `test_phases_of_exports`, `test_the_line_shows_phase_item_count_and_time`, `test_the_time_moves_without_new_steps`, `test_a_long_line_is_shortened_and_names_are_literal`, `test_the_line_goes_away_after_an_error`, `test_a_log_during_the_wait_is_whole`, `test_every_command_that_waits_shows_the_line`, `test_the_line_during_an_export_to_file`, `test_the_line_of_the_exports_has_name_and_count`, `test_the_line_of_the_session`, `test_the_line_goes_away_before_the_question_of_deploy`, `test_the_line_goes_away_before_the_question_of_materialize`, `test_the_line_goes_away_before_an_error_or_an_interruption` | passa (e prova a mano, T18) |
| 12-C15 | `test_progress.py`: `test_without_a_listener_a_report_does_nothing`, `test_the_listener_receives_the_steps_until_it_leaves`, `test_the_previous_listener_is_back_after_an_error`, `test_an_error_of_the_listener_stays_inside`, `test_phases_of_a_query`, `test_phases_of_a_preview`, `test_phases_of_the_tasks`, `test_phases_of_the_catalog`, `test_phases_of_the_labels`, `test_phases_of_the_session`, `test_the_library_writes_nothing_by_itself`, `test_a_broken_listener_does_not_change_the_outcome_of_a_write`, `test_a_broken_listener_does_not_change_the_outcome_of_a_deploy`, `test_standard_output_stays_where_it_is`, `test_nothing_on_a_dumb_terminal`, `test_nothing_without_a_terminal_whatever_the_environment`, `test_the_output_is_the_same_with_and_without_the_line` | passa |
| 12-C16 | `test_progress.py`: `test_no_value_in_the_line_or_in_the_logs`, `test_no_value_when_the_command_fails`, `test_a_refused_choice_names_fields_and_never_values`, `test_no_sql_while_writing_views`, `test_no_value_while_writing_tables`, `test_no_secret_while_checking_the_session` | passa |
| 12-C17 | `test_fields.py`: `test_the_error_is_a_public_value_error_of_the_package`<br>`test_reading_library.py`: `test_preview_accepts_a_choice_of_columns`<br>`test_tasks_library.py`: `test_read_fields_follows_the_choice`, `test_the_fields_not_chosen_are_among_the_missing_ones`, `test_export_writes_the_chosen_fields_in_order`, `test_pages_and_export_refuse_a_field_before_the_client`<br>`test_tasks_query.py`: `test_the_exact_query_without_a_choice_of_fields` | passa |
| 12-C18 | `test_docs_site.py`: `test_the_configuration_page_describes_output_and_progress`, `test_the_configuration_page_says_what_changes`, `test_the_reading_and_tasks_pages_describe_the_fields`, `test_the_tasks_page_lists_the_fields_of_the_table`, `test_the_pages_of_the_writes_name_the_short_form_of_yes`, `test_the_presentations_name_output_and_fields`<br>`test_guide.py`: `test_the_guide_advises_the_variable_of_the_output`, `test_the_examples_put_the_output_in_the_two_positions`, `test_the_guide_describes_the_choice_of_fields`, `test_the_examples_choose_the_fields_of_tasks_and_preview`, `test_the_guide_lists_the_fields_of_the_table_of_tasks` | passa |
| 12-C19 | `test_progress.py`: `test_no_value_in_the_line_or_in_the_logs`, `test_no_value_when_the_command_fails`, `test_no_sql_while_writing_views`, `test_no_value_while_writing_tables`, `test_no_secret_while_checking_the_session`<br>e la guardia di rete della suite | passa |

## Controlli automatici

| Controllo | Esito |
|---|---|
| `uv run ruff check .` | verde |
| `uv run ruff format --check .` | verde, 151 file |
| `uv run ty check` | verde |
| `uv run pytest -m "not integration"` | verde, 3370 test passati, 1 saltato |
| `uv run python scripts/docs_site.py build` | verde, 0 divergenze tra le lingue, due build riuscite |
| `uv run pre-commit run --all-files` | verde |

La suite è stata eseguita in sei parti in parallelo, che insieme coprono tutti i test non di
integrazione. I test di integrazione non sono stati eseguiti.

## Copertura

Soglia della configurazione: totale ≥ 85 %. Totale: **99,21 %** (5598 istruzioni, 44 scoperte),
somma delle sei parti. File di `src/` toccati dalla spec: 99,53 % (4018 istruzioni, 19 scoperte). Sono al 100 %
tutti tranne:

| File | Copertura | Righe scoperte |
|---|---|---|
| `_typed_views.py` | 98,10 % | 102, 132 |
| `auth.py` | 99,10 % | 584-585 |
| `cli/_common.py` | 97,46 % | 195-196, 263-264, 364 |
| `cli/tables.py` | 99,07 % | 112 |
| `cli/views.py` | 99,38 % | 77 |
| `deploy.py` | 99,74 % | 384 |
| `materialize.py` | 99,03 % | 440, 535, 771, 846 |
| `tasks.py` | 99,69 % | 183 |
| `views.py` | 99,30 % | 267, 299 |

I due moduli nuovi della libreria (`_fields.py`, `_progress.py`) e `cli/_progress.py` sono al 100 %.

## Regole non negoziabili

| Regola | Controllo |
|---|---|
| Segreti e dati personali fuori dai log (RNF-001, RNF-007) | la spec non aggiunge chiamate ai log; l'avanzamento riceve solo testi fissi, nomi di oggetti e interi; test di 12-C16 con valori riconoscibili |
| Sessione Google (RNF-002) | non toccata |
| Nulla di un ente nel repository (RNF-003, ADR 0002) | nelle righe aggiunte le sole email sono di `example.com`; nessun nome di vista, dataset o cartella usato nella prova T18; guardie `*_isolation.py` verdi |
| Scritture chiuse (RNF-004) | nessuna scrittura nuova; nelle funzioni che scrivono cambiano solo il conteggio e le chiamate a `report` |
| Nessuna scrittura ripetuta (RNF-005) | `report` precede l'invio e non lascia uscire errori dell'ascoltatore, con un test su materializzazione e pubblicazione |
| Tetto ai costi (RNF-006) | le query passano ancora da `reading`; `--fields` riduce le colonne lette |
| Anteprima limitata (RNF-008, ADR 0001) | `--fields` sceglie solo tra i campi ammessi da `hidden_columns` e `--names`; `max_rows` non è toccato |
| Test senza rete (RNF-009) | client finti e guardia di rete della suite |
| Soglie che non scendono (RNF-010) | configurazione di lint, tipi, copertura e controlli invariata; eccezioni `noqa` solo puntuali, sul numero di parametri e sulle costanti delle unità di byte |

## Coerenza con spec, piano e PRD

Il codice fa ciò che dicono spec e piano. RF-026 e RF-027 sono nel PRD e confermati; RF-012, RF-013 e
RF-024 sono precisati, con la riga nella storia. Nessun ADR è contraddetto e non ne serve uno nuovo.
Nessuna dipendenza nuova: `pyproject.toml`, `uv.lock` e lo Stack del `CLAUDE.md` sono invariati.

Note, nessuna bloccante:

- **`_views.py`** non era tra i file del piano: la fase `Listing objects` sta lì perché l'elenco degli
  oggetti è comune a viste, tabelle ed esportazioni.
- **T02**: test e codice sono stati scritti insieme; che i test fallissero senza il codice è stato
  controllato dopo.

## Verifica manuale

| Voce | Esito |
|---|---|
| Resa della riga su un terminale vero | superata (T18): aggiornamento, cancellazione, domanda di conferma, Ctrl-C e uscita su file. Per `export run --dry-run` si è visto solo un conteggio `1 of 1` |

## Problemi

Nessuno.
