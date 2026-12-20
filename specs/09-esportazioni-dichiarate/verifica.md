# Verifica 09 – Esportazioni dichiarate: `export check` e `export run`

Data: 2026-12-20
Commit verificato: `f2cb6ae` (branch `spec_09_esportazioni_dichiarate`)
Esito: **chiusa**. I controlli automatici sono verdi, tutti i task sono fatti, ogni criterio ha i suoi
test, i "Requisiti nuovi" sono nel PRD e la prova sul datamart reale è riuscita. Il primo giro della
verifica (stesso giorno, commit `c774a60`) non aveva trovato problemi ma aveva lasciato la spec
`approvata`, perché T16 non era fatto.

## Task

| Task | Stato |
|---|---|
| T01–T15, T17 | fatti, un commit ciascuno (`09-T01`…`09-T15`, `09-T17`) |
| T16 – Prova di esportazione sul datamart reale (manuale, facoltativa) | fatta su richiesta del maintainer (`44d4e2f`), 4 test su 4, nessun oggetto di prova rimasto, esito in `tasks.md` |
| Fuori task | `f2cb6ae`: correzione del solo test dal vivo, che rileggeva il job senza la località del dataset |

T16 è stato fatto dopo T17, che ne dipendeva "se fatto". L'esito non contraddice spec né piano e
non ha chiesto correzioni a spec, piano, codice o PRD: l'ordine invertito non ha conseguenze.

Che cosa ha dato la prova, come annotato in `tasks.md`:

- per la vista e per la tabella i quattro formati hanno le colonne e le righe attese, e
  l'esportazione con `dated` ha il giorno nel nome;
- le righe di una vista con `ORDER BY` si ritrovano nel file nello stesso ordine: un'osservazione
  su un esempio piccolo, che la documentazione di BigQuery non garantisce e che la spec non promette;
- i byte fatturati del resoconto coincidono con quelli del job;
- i job delle esportazioni non hanno una tabella di destinazione propria e portano il tetto.

Questa verifica non ha rilanciato il test dal vivo: ne riporta l'esito registrato.

## Criteri → test

La mappa è ricavata dai marker `@pytest.mark.criterio`: 211 riferimenti, nessuno cita un criterio
inesistente, nessun criterio è senza test. I test stanno in `tests/unit/` e passano; quelli di
`tests/integration/` sono esclusi dal giro normale. La spec non prevede verifiche manuali
obbligatorie; quella facoltativa è T16, con l'esito registrato.

| Criterio | Test | Esito |
|---|---|---|
| 09-C01 | `test_exports_cli.py`: `test_the_table_shows_the_plan_and_then_the_report`; `test_exports_run.py`: `test_a_csv_export_of_a_view_writes_every_row_and_column`, `test_the_job_reads_the_published_object_with_the_limit_and_no_destination`, `test_one_client_for_the_whole_run_closed_at_the_end`; `test_reading_library.py`: `test_query_pages_without_a_client_reads_every_page_and_closes_nothing` | passa |
| 09-C02 | `test_exports_declarations.py`: `test_the_file_name_comes_from_the_name_the_day_and_the_format`, `test_the_same_source_in_two_formats_or_with_two_names_is_allowed`; `test_exports_run.py`: `test_every_format_writes_what_query_export_writes`, `test_nested_values_dates_numbers_bytes_and_nulls_in_json`, `test_an_empty_result_gives_the_empty_file_of_the_format`, `test_the_same_source_in_two_formats_writes_two_files`, `test_the_rows_are_written_page_by_page` | passa |
| 09-C03 | `test_exports_check.py`: `test_a_table_is_read_like_a_view`; `test_exports_declarations.py`: `test_the_source_is_a_view_or_a_table_and_the_view_wins`; `test_exports_plan.py`: `test_a_source_declared_in_tables_is_a_table`; `test_exports_run.py`: `test_a_declared_table_is_read_and_written_whole` | passa |
| 09-C04 | `test_exports_declarations.py`: `test_the_zone_is_utc_unless_declared_and_only_when_dated`, `test_the_file_name_comes_from_the_name_the_day_and_the_format`, `test_the_day_is_the_one_of_the_declared_zone`, `test_the_clock_gives_an_instant_with_a_zone`; `test_exports_plan.py`: `test_the_plan_has_the_file_and_the_day_of_the_clock`, `test_the_instant_can_be_given`; `test_exports_run.py`: `test_the_dated_file_has_the_day_of_the_declared_zone`, `test_the_same_day_replaces_the_file_and_the_next_day_writes_a_new_one`, `test_the_day_is_the_one_of_the_plan_even_after_midnight` | passa |
| 09-C05 | `test_exports_check.py`: `test_a_valid_declaration_reads_the_published_source`, `test_a_dry_run_refused_by_bigquery_makes_it_not_valid`, `test_local_problems_and_valid_ones_together`, `test_names_select_the_declarations`; `test_exports_cli.py`: `test_check_of_valid_declarations_exits_0`, `test_check_exits_7_and_shows_every_export`, `test_check_of_a_refused_dry_run_exits_7`; `test_exports_declarations.py`: `test_a_declaration_with_the_defaults`, `test_a_declaration_with_every_key`, `test_declarations_that_are_not_valid`, `test_bytes_that_are_not_utf8_and_a_bad_name`, `test_errors_belong_to_the_package_family`, `test_local_problems_of_the_source`, `test_other_files_and_folders_in_exports_are_ignored` | passa |
| 09-C06 | `test_exports_check.py`: `test_two_exports_of_the_same_file_are_both_not_valid`, `test_the_day_of_the_duplicates_can_be_given`; `test_exports_cli.py`: `test_check_of_two_exports_of_the_same_file`; `test_exports_declarations.py`: `test_a_dated_export_and_a_name_that_ends_with_the_same_date`, `test_names_that_differ_only_by_case`, `test_the_same_file_name_without_telling_case_apart`, `test_one_of_two_duplicates_alone_is_valid`, `test_a_declaration_with_another_problem_keeps_its_reason`; `test_exports_plan.py`: `test_two_exports_of_the_same_file_are_not_valid_in_the_plan` | passa |
| 09-C07 | `test_exports_cli.py`: `test_a_source_that_differs_from_the_repository_warns_and_is_exported`; `test_exports_plan.py`: `test_a_source_not_aligned_with_the_repository_is_a_warning`, `test_an_aligned_source_gives_no_warning`, `test_a_source_missing_from_the_list_of_objects_gives_no_warning` | passa |
| 09-C08 | `test_exports_check.py`: `test_an_estimate_over_the_limit_is_a_warning`, `test_a_dry_run_stopped_at_the_limit_is_a_warning_too`, `test_the_limit_of_the_declaration_is_used_only_when_lower`; `test_exports_cli.py`: `test_check_warns_on_stderr_and_exits_0_over_the_limit`, `test_check_uses_the_lower_declared_limit`, `test_a_plan_that_cannot_run_exits_7_then_6`; `test_exports_plan.py`: `test_an_estimate_over_the_limit_is_not_to_be_written`, `test_the_limit_of_the_declaration_is_used_only_when_lower` | passa |
| 09-C09 | `test_exports_cli.py`: `test_a_plan_that_cannot_run_exits_7_then_6`, `test_the_table_shows_every_problem_of_the_plan`, `test_naming_only_the_good_exports_writes_them`; `test_exports_plan.py`: `test_every_problem_is_in_the_plan_and_nothing_is_run`, `test_the_names_of_the_good_ones_give_a_plan_that_can_run` | passa |
| 09-C10 | `test_exports_cli.py`: `test_a_failed_export_gives_its_code_after_the_report`, `test_a_destination_that_is_a_directory_exits_1`, `test_a_disk_error_exits_1`, `test_a_value_that_parquet_cannot_hold_exits_2`, `test_with_two_failures_the_first_by_name_gives_the_code`, `test_the_exit_code_after_the_run`; `test_exports_failures.py`: `test_a_bigquery_error_fails_that_export_and_the_others_are_written`, `test_a_job_stopped_at_the_limit_fails_with_cost`, `test_a_disk_error_in_the_middle_fails_with_file`, `test_a_temporary_file_that_cannot_be_created_fails_before_the_job`, `test_a_destination_that_is_a_directory_fails_without_a_job`, `test_a_value_that_parquet_cannot_hold_fails_with_format`, `test_two_failures_are_both_in_the_report`, `test_a_network_error_on_every_export_changes_no_file`, `test_a_failure_is_logged_without_its_reason`; `test_reading_library.py`: `test_query_pages_without_a_client_translates_a_failing_page` | passa |
| 09-C11 | `test_exports_cli.py`: `test_the_exit_code_after_the_run`, `test_a_refused_session_exits_4_with_the_report`, `test_a_refused_session_after_another_failure_still_exits_4`; `test_exports_failures.py`: `test_a_refused_session_stops_the_run`, `test_a_refused_session_after_a_failure_still_stops_with_session`, `test_a_session_that_expired_after_the_plan_writes_nothing` | passa |
| 09-C12 | `test_cli_config.py`: `test_export_dir_from_file_variable_and_option`, `test_export_dir_without_a_value_has_no_source`, `test_export_dir_with_config_set_get_and_show`; `test_config_validation.py`: `test_export_dir_has_no_default_and_expands_the_user_directory`, `test_a_config_file_without_export_dir_stays_valid`; `test_config_write.py`: `test_export_dir_is_written_as_given_and_resolved_expanded`; `test_exports_check.py`: `test_check_does_not_need_the_export_directory`; `test_exports_cli.py`: `test_check_works_without_an_export_dir`, `test_run_without_an_export_dir_exits_3`, `test_a_missing_export_dir_is_created_with_its_parents`, `test_the_export_dir_also_comes_from_the_environment`, `test_an_export_dir_that_is_a_file_exits_1_without_jobs`, `test_an_export_dir_that_is_not_writable_exits_1_without_jobs`; `test_exports_failures.py`: `test_an_export_dir_that_is_a_file_is_an_error_without_jobs`, `test_an_export_dir_under_a_file_cannot_be_created`, `test_an_export_dir_that_is_not_writable_is_an_error_without_jobs`; `test_exports_plan.py`: `test_without_the_export_directory_nothing_is_asked`; `test_exports_run.py`: `test_a_missing_directory_is_created_with_its_parents`, `test_an_empty_plan_writes_nothing_and_creates_nothing` | passa |
| 09-C13 | `test_exports_isolation.py`: `test_a_run_only_reads_and_only_writes_its_files`, `test_files_of_removed_or_changed_declarations_stay`, `test_check_and_dry_run_start_no_job_and_touch_no_file`, `test_a_plan_that_cannot_run_starts_no_job_and_touches_no_file`, `test_the_export_modules_name_no_write_and_no_deletion`; `test_exports_run.py`: `test_other_files_in_the_directory_are_left_alone` | passa |
| 09-C14 | `test_exports_cli.py`: `test_an_interruption_shows_the_report_and_exits_1`; `test_exports_failures.py`: `test_a_disk_error_in_the_middle_fails_with_file`, `test_an_interruption_fails_that_export_and_stops`; `test_exports_run.py`: `test_a_replaced_file_keeps_its_mode_and_a_new_one_follows_the_umask`, `test_the_previous_file_is_there_until_the_new_one_is_complete` | passa |
| 09-C15 | `test_exports_cli.py`: `test_dry_run_shows_the_plan_and_touches_nothing`, `test_dry_run_exits_0_7_or_6`; `test_exports_plan.py`: `test_a_valid_export_is_to_be_written`, `test_the_plan_sends_only_metadata_reads_and_dry_runs` | passa |
| 09-C16 | `test_exports_check.py`: `test_no_client_without_declarations_to_try`; `test_exports_cli.py`: `test_run_asks_nothing_with_or_without_a_terminal`, `test_there_is_no_yes_option`, `test_no_declarations_says_so_and_exits_0`; `test_exports_declarations.py`: `test_a_missing_exports_folder_means_no_declarations_and_a_file_is_an_error`; `test_exports_plan.py`: `test_without_declarations_the_plan_is_empty`, `test_no_client_when_nothing_is_valid_locally` | passa |
| 09-C17 | `test_exports_secrets.py`: `test_the_file_has_every_column_and_row_and_the_output_none`, `test_check_and_dry_run_show_no_rows`, `test_a_failed_run_shows_no_rows_and_logs_no_reason`, `test_a_value_that_parquet_cannot_hold_is_not_shown` | passa |
| 09-C18 | `test_exports_check.py`: `test_the_check_logs_names_outcomes_and_counts`; `test_exports_failures.py`: `test_a_failure_is_logged_without_its_reason`; `test_exports_plan.py`: `test_the_plan_logs_names_actions_and_counts`; `test_exports_run.py`: `test_every_export_leaves_an_event_and_the_run_the_counts`; `test_exports_secrets.py`: `test_a_failed_run_shows_no_rows_and_logs_no_reason`, `test_a_successful_run_logs_no_content`, `test_check_logs_no_content`, `test_every_export_leaves_an_event_with_its_numbers`, `test_dry_run_refusal_reasons_go_only_to_the_result`, `test_a_failing_command_keeps_tokens_out` | passa |
| 09-C19 | `test_exports_check.py`: `test_the_check_as_json`; `test_exports_cli.py`: `test_check_as_json_is_one_object`, `test_the_table_shows_the_plan_and_then_the_report`, `test_json_after_a_run_is_only_the_report`; `test_exports_library.py`: `test_check_as_json`, `test_plan_as_json`, `test_report_as_json`, `test_a_failure_and_a_stop_as_json` | passa |
| 09-C20 | `test_exports_declarations.py`: `test_public_names_of_the_declarations`; `test_exports_failures.py`: `test_a_refused_session_stops_the_run`; `test_exports_library.py`: `test_the_library_uses_no_standard_streams`, `test_the_types_are_frozen_and_typed`, `test_the_plan_runs_no_job_and_touches_no_disk`, `test_a_plan_that_cannot_run_raises_before_any_request`, `test_running_without_an_export_dir_is_a_configuration_error`, `test_a_failed_export_is_an_outcome_and_a_refused_session_an_exception`, `test_public_names`; `test_exports_plan.py`: `test_the_types_are_frozen_dataclasses`; `test_exports_run.py`: `test_the_report_is_a_frozen_dataclass` | passa |
| 09-C21 | `test_exports_check.py`: `test_a_missing_format_library_stops_before_the_client`, `test_an_unknown_name_before_the_network`, `test_another_bigquery_error_is_raised`, `test_a_refused_session_is_raised`; `test_exports_cli.py`: `test_check_without_declarations_exits_0`, `test_check_of_an_unknown_name_exits_2`, `test_check_without_a_field_exits_3`, `test_check_without_the_library_of_a_format_exits_3`, `test_check_without_a_session_exits_4`, `test_check_with_a_bigquery_error_exits_5`, `test_the_export_group_lists_its_commands`, `test_run_without_a_field_exits_3`, `test_run_without_the_library_of_a_format_exits_3`, `test_only_the_libraries_of_the_exports_considered_count`, `test_run_without_a_session_exits_4`, `test_run_with_a_bigquery_error_in_the_plan_exits_5`, `test_run_of_an_unknown_name_exits_2`; `test_exports_declarations.py`: `test_a_name_without_a_declaration_is_a_usage_error`; `test_exports_plan.py`: `test_an_unknown_name_before_the_network` | passa |
| 09-C22 | `test_exports_isolation.py`: `test_a_run_only_reads_and_only_writes_its_files`, `test_check_and_dry_run_start_no_job_and_touch_no_file`, `test_a_plan_that_cannot_run_starts_no_job_and_touches_no_file`, `test_the_export_modules_name_no_write_and_no_deletion`; `test_exports_plan.py`: `test_the_plan_sends_only_metadata_reads_and_dry_runs`; `test_exports_run.py`: `test_the_job_reads_the_published_object_with_the_limit_and_no_destination` | passa |
| 09-C23 | `test_content_init.py`: `test_creates_exports_in_a_new_directory`, `test_creates_exports_in_a_repository_prepared_before`, `test_existing_exports_is_skipped_and_kept`, `test_exports_that_is_a_file_is_a_configuration_error`, `test_the_agents_template_has_a_section_on_exports` | passa |
| 09-C24 | `test_docs_site.py`: `test_site_has_exports_pages`, `test_exports_pages_are_in_the_navigation`, `test_api_page_documents_exports_and_export_run`, `test_exports_page_covers_declarations_commands_and_exit_codes`, `test_exports_page_speaks_of_personal_data_and_retention`, `test_configuration_page_describes_export_dir`, `test_readme_and_home_mention_the_exports`, `test_views_and_tables_pages_point_to_the_exports`; `test_guide.py`: `test_the_guide_cites_the_export_commands`, `test_the_exports_section_covers`, `test_what_you_work_with_names_the_exports`, `test_the_guide_says_when_an_agent_can_export`, `test_the_guide_explains_the_exit_codes_of_the_exports`, `test_the_example_export_in_the_guide_is_valid` | passa |
| 09-C25 | `test_docs_site.py`: `test_exports_examples_use_only_fake_values`; `test_exports_isolation.py`: `test_the_command_without_the_fake_is_stopped_by_the_network_guard`, `test_spec_files_use_only_fake_values`, `test_live_test_is_skipped_without_its_variable`, `test_live_test_is_not_in_the_normal_run`, `test_cleanup_of_the_live_test_deletes_only_its_objects` | passa |

## Controlli automatici

| Controllo | Esito |
|---|---|
| `uv run ruff check .` | verde |
| `uv run ruff format --check .` | verde, 130 file |
| `uv run ty check` | verde |
| `uv run pytest -m "not integration"` | verde, 2413 test passati, 1 saltato, 25 esclusi |
| `uv run mkdocs build --strict` | verde |
| `uv run pre-commit run --all-files` | verde |

Il test saltato è `test_exports_declarations.py`, il caso dei due file di dichiarazione che
differiscono solo per maiuscole e minuscole: su un file system che non le distingue (macOS) i due
file non possono esistere insieme. Gira su Linux, quindi nella CI; la stessa regola è provata anche
dal test della funzione che trova i doppioni, che non dipende dal file system.

## Copertura

Totale 99,14 %, soglia 85 % (RNF-010): rispettata. Prima della spec era 99,02 %.

| File toccato | Copertura | Righe scoperte |
|---|---|---|
| `src/pynteracta_dtm/_exports.py` (nuovo) | 100 % | – |
| `src/pynteracta_dtm/exports.py` (nuovo) | 100 % | – |
| `src/pynteracta_dtm/export_run.py` (nuovo) | 100 % | – |
| `src/pynteracta_dtm/cli/export.py` (nuovo) | 100 % | – |
| `src/pynteracta_dtm/export.py` | 100 % | – |
| `src/pynteracta_dtm/exceptions.py` | 100 % | – |
| `src/pynteracta_dtm/_views.py` | 100 % | – |
| `src/pynteracta_dtm/cli/__init__.py` | 100 % | – |
| `src/pynteracta_dtm/_tables.py` | 99 % | 230, 265, 372 |
| `src/pynteracta_dtm/materialize.py` | 99 % | 440, 534, 751, 826 |
| `src/pynteracta_dtm/config.py` | 98 % | 140, 145, 157, 425, 522-524 |
| `src/pynteracta_dtm/content.py` | 98 % | 142, 266-267 |
| `src/pynteracta_dtm/cli/_common.py` | 97 % | 131-132, 199-200, 245 |

Le righe scoperte sono 41, come prima della spec: gli stessi rami di difesa, spostati dalle righe
aggiunte. La 265 di `_tables.py` è passata con T01 nella funzione estratta per il riuso ed era
scoperta anche prima. Nessuna è nel codice scritto per le esportazioni.

## Regole non negoziabili

| Regola | Controllo | Esito |
|---|---|---|
| Segreti mai nei log (RNF-001) | `test_exports_secrets.py` (09-C18): log a `DEBUG` senza token, SQL, percorsi e motivi di BigQuery, a esecuzione riuscita e fallita | rispettata |
| Sessione Google (RNF-002) | la spec non tocca la sessione | non toccata |
| Nulla di un ente (RNF-003) | ricerca nel diff di indirizzi, client OAuth, progetti e dataset reali: solo valori `example`; `test_spec_files_use_only_fake_values` e `test_exports_examples_use_only_fake_values` (09-C25), che coprono anche il test dal vivo | rispettata |
| Scritture su BigQuery chiuse (RNF-004) | i moduli delle esportazioni chiamano del client solo `query` (job senza tabella di destinazione), le prove a secco e le letture di metadati già esistenti, e `close`; nessuna creazione, modifica o eliminazione; `test_exports_isolation.py` (09-C22). Sul disco nessuna eliminazione di file esportati (09-C13) | rispettata |
| Nessuna scrittura ripetuta (RNF-005) | le esportazioni non scrivono su BigQuery; i job sono letture, con il ritentativo delle letture; un'esportazione fallita non si ritenta | rispettata |
| Tetto ai costi (RNF-006) | `maximum_bytes_billed` sulla prova a secco e sul job di ogni esportazione, con il tetto effettivo (09-C01, 09-C08, 09-C22) | rispettata |
| Dati personali fuori dai log (RNF-007) | i log riportano dataset, nome dell'esportazione, formato, esito, job, righe e byte; piano, resoconto e JSON non mostrano righe (09-C17, 09-C18) | rispettata |
| Anteprima limitata (RNF-008) | i comandi non mostrano righe a video; `max_rows` e `hidden_columns` non valgono per i file, come dice la spec (09-C17), e i limiti dell'anteprima non sono toccati | rispettata |
| Test senza rete (RNF-009) | guardia di rete nei test (09-C25); il test dal vivo è in `tests/integration/`, escluso dal giro normale e saltato senza `DTM_IT_ALLOW_WRITES=1` | rispettata |
| Soglie che non scendono (RNF-010) | soglia, regole di lint e dei tipi e controlli bloccanti invariati; nessun `noqa` nuovo nel codice del pacchetto | rispettata |

## Coerenza

- PRD: i "Requisiti nuovi" della spec sono entrati con T17 (RF-022 confermato e precisato; RF-001,
  RF-015, RF-023c, RF-023d, RF-024 e §6 precisati; elenco dei requisiti confermati e storia
  aggiornati). Nessun ADR nuovo serve: nulla allenta il PRD né una regola non negoziabile.
- `CLAUDE.md`: nessuna dipendenza nuova, lo Stack resta com'è.
- Spec e piano: non modificati dopo l'approvazione; durante il lavoro non sono risultati sbagliati
  o incompleti.
- Codice e piano: coerenti. `tests/unit/bigquery_fakes.py` non è stato modificato, come chiede il
  piano.
- Codice e spec: coerenti; nessun comportamento in più rispetto alla spec.

## Problemi

Nessuno aperto. Trovato con T16 e risolto:

- **Rilettura del job nel test dal vivo.** `test_what_bigquery_does_not_document` rileggeva il job
  con `get_job` senza località e, su un dataset fuori dalla località predefinita, non lo trovava:
  il test non falliva, ma non riportava i byte fatturati del job. Con `f2cb6ae` passa la località
  del dataset. È un difetto del solo test: il codice delle esportazioni non rilegge i job. Dopo la
  correzione i controlli sono stati rilanciati, tutti verdi.

Da sapere, senza effetto sulla chiusura:

1. **Test della spec 08 adattato.** `test_guide.py::test_the_example_declaration_in_the_guide_is_valid`
   (08-C23) prendeva l'unico blocco TOML della guida; ora che la guida ne ha due prende quello
   della sezione sulle tabelle. Ciò che controlla non è cambiato.
2. **Due file temporanei per esportazione.** Come prescrive il piano, la scrittura passa da un
   file temporaneo dell'esportazione e, dentro, da quello di `export.write_pages`: tutti e due
   stanno in `export_dir` e spariscono sempre (09-C10, 09-C14), ma per un momento lo spazio
   occupato è doppio.
3. **Fuori dalla spec, non toccati**: l'aiuto del comando `content init` nomina `views/`,
   `AGENTS.md` e `CLAUDE.md` ma non `tables/` né `exports/`; le eccezioni della spec 08
   (`DeclarationError`, `UnknownTableError`, quelle di `materialize`) non sono in
   `exceptions.__all__`, mentre quelle della spec 09 ci sono.
4. **Fuori dalla spec, da valutare a parte.** `materialize._read_job` (spec 08) rilegge il job dopo
   un esito incerto con la stessa chiamata `get_job` senza località che T16 ha visto non trovare il
   job. Se vale anche lì, su un dataset fuori dalla località predefinita la rilettura dà sempre
   "sconosciuto": l'esito resta incerto e il comando esce con 10, quindi nulla di sbagliato viene
   scritto o dichiarato riuscito, ma la rilettura non serve allo scopo. Non è stato provato sul
   datamart reale.
