# Verifica 10 – Letture tipizzate: i task

Data: 2026-12-21
Commit verificato: `2a6b2a4` (branch `spec_10_letture-tipizzate-task`)
Esito: **chiusa**. Tutti i task sono fatti, ogni criterio ha i suoi test, i controlli automatici
sono verdi, la copertura è sopra soglia, le regole non negoziabili sono rispettate e i "Requisiti
nuovi" sono nel PRD. Tre scostamenti dal piano, descritti sotto, non cambiano il comportamento
descritto dalla spec.

## Task

| Task | Stato |
|---|---|
| T01–T13, T15 | fatti, un commit ciascuno (`10-T01`…`10-T13`, `10-T15`) |
| T14 – Prova sui task del datamart reale (manuale, facoltativa) | fatta su richiesta del maintainer (`7a3080f`), esito in `tasks.md` |

T14 è stato fatto dopo T15, che ne dipendeva "se fatto": il suo esito non contraddice spec né
piano, e l'unica cosa utile a chi usa lo strumento (il datamart vede tutte le community, l'API solo
quelle dell'utente) è entrata in `docs/tasks.md` con lo stesso commit.

Che cosa ha dato la prova, come annotato in `tasks.md`:

- `tests/integration/test_tasks_live.py`: 2 test su 2; gli schemi reali delle quattro viste
  passano il controllo;
- elenco, nomi su richiesta, fuso a video e in UTC, `tasks get` di un id esistente e inesistente,
  export Parquet di tutti i task con i tipi attesi e `task_id` unico;
- la scadenza di un task coincide con l'API come istante;
- task senza community: meno dell'1 %; byte stimati di poco più alti con `--names`.

## Criteri → test

La mappa è ricavata dai marker `@pytest.mark.criterio`: 158 riferimenti ai criteri della spec 10,
nessuno cita un criterio inesistente, nessun criterio è senza test. I test stanno in `tests/unit/`
e passano; quello di `tests/integration/` è escluso dal giro normale. La spec non prevede verifiche
manuali obbligatorie; quella facoltativa è T14, con l'esito registrato.

| Criterio | Test | Esito |
|---|---|---|
| 10-C01 | `test_reading_query.py`: `test_query_and_view_preview_send_no_query_parameters`; `test_tasks_cli.py`: `test_list_as_json`, `test_list_with_no_task`, `test_list_as_a_table`; `test_tasks_query.py`: `test_list_checks_schemas_then_dry_runs_and_runs_one_capped_job` | passa |
| 10-C02 | `test_reading_library.py`: `test_run_sends_the_parameters_to_the_dry_run_and_the_job`; `test_reading_query.py`: `test_query_and_view_preview_send_no_query_parameters`; `test_tasks_cli.py`: `test_list_filters_become_parameters`; `test_tasks_query.py`: `test_each_filter_is_a_condition_with_its_values_as_parameters`, `test_filters_combine_with_and_and_empty_filters_add_nothing`, `test_deleted_tasks_are_excluded_unless_included` | passa |
| 10-C03 | `test_tasks_cli.py`: `test_list_dates_are_read_in_the_display_zone`, `test_list_usage_errors_exit_2_without_requests`, `test_get_usage_errors_exit_2`; `test_tasks_model.py`: `test_an_unknown_zone_is_a_value_error`, `test_localize_reads_a_naive_value_in_the_zone_or_the_machine`, `test_filter_defaults`, `test_filter_ids_lose_their_repetitions`, `test_invalid_filters_are_refused_without_the_value`, `test_an_invalid_filter_from_json_is_refused_without_the_value`, `test_a_valid_filter_is_read_the_same_way_in_every_form`, `test_a_filter_from_strings_is_checked_like_the_others`, `test_a_copy_without_changes_is_equal` | passa |
| 10-C04 | `test_tasks_cli.py`: `test_list_with_names`, `test_list_without_names_reads_no_name_view`; `test_tasks_query.py`: `test_names_join_users_and_groups_only_when_asked`, `test_without_names_the_name_fields_are_missing` | passa |
| 10-C05 | `test_tasks_cli.py`: `test_list_leaves_out_hidden_fields`, `test_list_with_every_field_hidden_exits_2`, `test_get_leaves_out_hidden_fields`; `test_tasks_library.py`: `test_export_leaves_out_hidden_fields`, `test_read_fields_without_network`; `test_tasks_model.py`: `test_hidden_fields_match_field_or_column_names`; `test_tasks_query.py`: `test_a_hidden_field_is_not_selected`, `test_a_view_whose_fields_are_all_hidden_is_not_joined`, `test_a_filter_on_a_hidden_field_still_applies`, `test_the_state_needs_no_completion_date_when_that_is_hidden`, `test_the_completion_column_hides_date_and_state`, `test_every_field_hidden_reads_nothing` | passa |
| 10-C06 | `test_tasks_cli.py`: `test_missing_view_exits_5`, `test_wrong_schema_exits_7_without_dry_run`, `test_a_row_without_task_id_exits_7`, `test_get_with_two_rows_exits_7`; `test_tasks_library.py`: `test_iter_tasks_finds_a_task_repeated_across_pages`, `test_iter_tasks_closes_the_client_when_the_schema_is_wrong`, `test_get_task_with_two_rows_is_a_schema_error`; `test_tasks_model.py`: `test_rows_become_models_and_unread_fields_stay_empty`, `test_an_empty_required_column_is_a_schema_error`, `test_a_required_column_not_read_is_not_checked`, `test_a_value_of_the_wrong_type_is_reported_without_the_value`, `test_a_repeated_unique_field_is_a_schema_error`, `test_repeated_values_are_found_across_calls_with_the_same_seen_set`; `test_tasks_query.py`: `test_expected_schemas_pass_with_metadata_reads_only`, `test_extra_columns_and_legacy_type_names_are_accepted`, `test_every_missing_or_retyped_column_is_reported`, `test_datetime_turned_timestamp_is_a_different_type`, `test_missing_or_denied_view_is_a_bigquery_error`, `test_a_wrong_schema_stops_before_the_dry_run`, `test_a_missing_hidden_column_is_not_an_error`, `test_a_missing_filter_column_is_an_error_even_if_hidden`, `test_a_row_without_a_required_id_is_a_schema_error`, `test_a_repeated_task_is_a_schema_error` | passa |
| 10-C07 | `test_tasks_cli.py`: `test_list_rows_on_screen_are_capped` | passa |
| 10-C08 | `test_tasks_cli.py`: `test_list_export_writes_every_task`, `test_list_export_in_utc_or_the_given_zone`, `test_list_export_format_option`, `test_list_export_without_the_extra_exits_3`, `test_list_export_with_an_unknown_format_exits_2`, `test_list_export_to_an_unwritable_path_exits_1`; `test_tasks_library.py`: `test_export_writes_every_task_with_field_names`, `test_export_parquet_has_the_types_of_the_plan`, `test_export_checks_the_format_before_the_client`, `test_export_checks_the_library_before_the_client`, `test_export_keeps_the_previous_file_when_a_page_fails`, `test_export_leaves_out_hidden_fields`; `test_tasks_model.py`: `test_export_schema_follows_the_field_types` | passa |
| 10-C09 | `test_export_formats.py`: `test_parquet_timestamp_columns_take_the_given_timezone`, `test_parquet_timestamp_columns_default_to_utc`, `test_the_timezone_does_not_change_text_formats`; `test_tasks_cli.py`: `test_list_dates_on_screen_in_the_chosen_zone`, `test_list_export_in_utc_or_the_given_zone`; `test_tasks_library.py`: `test_export_dates_are_utc_or_in_the_given_zone`, `test_export_parquet_has_the_types_of_the_plan`, `test_export_checks_the_zone_before_the_client`; `test_tasks_model.py`: `test_display_zone_by_name_or_the_machine`, `test_in_zone_keeps_the_instant`, `test_task_from_a_row_has_utc_dates_and_derived_values` | passa |
| 10-C10 | `test_tasks_model.py`: `test_task_from_a_row_has_utc_dates_and_derived_values`, `test_deleted_comes_from_zero_and_one`, `test_a_row_with_every_optional_value_empty`, `test_state_is_empty_when_the_completion_date_is_not_read`; `test_tasks_query.py`: `test_a_repeated_task_is_a_schema_error`, `test_a_task_without_community_and_optional_values` | passa |
| 10-C11 | `test_tasks_cli.py`: `test_get_as_json`, `test_get_as_a_table_with_names_and_timezone`, `test_get_of_a_missing_task_exits_1`; `test_tasks_library.py`: `test_get_task_reads_one_task_by_id_even_if_deleted`, `test_get_task_with_names`, `test_get_task_not_found`, `test_get_task_with_two_rows_is_a_schema_error`, `test_get_task_refuses_an_id_that_is_not_an_integer`, `test_get_task_reads_zero_and_negative_ids_like_the_others` | passa |
| 10-C12 | `test_docs_site.py`: `test_api_page_documents_the_tasks_module`; `test_tasks_library.py`: `test_new_errors_derive_from_the_package_base`, `test_usage_errors_are_value_errors_and_the_others_are_not`, `test_view_schema_error_carries_view_column_and_types`, `test_task_not_found_error_carries_the_id`, `test_list_returns_a_typed_result_with_job_and_bytes`, `test_a_limit_truncates_and_keeps_the_total`, `test_without_a_limit_every_row_is_returned_whatever_max_rows`, `test_task_list_is_frozen`, `test_iter_tasks_gives_pages_of_tasks_and_closes_the_client`, `test_iter_tasks_close_without_reading_closes_the_client`, `test_iter_tasks_closes_the_client_when_a_page_fails`; `test_tasks_model.py`: `test_task_has_the_fields_of_the_spec_in_order`, `test_task_is_frozen_and_strict_on_shape`, `test_public_names_of_the_tasks_module`, `test_task_rejects_values_of_another_type_without_converting_them`, `test_task_reads_the_deleted_flag_of_the_view_as_a_boolean` | passa |
| 10-C13 | `test_tasks_cli.py`: `test_missing_project_or_read_dataset_exits_3`, `test_rejected_session_exits_4`, `test_missing_session_exits_4`, `test_network_error_exits_5`, `test_estimate_over_the_cap_exits_6_without_job`, `test_job_stopped_for_the_cap_exits_6` | passa |
| 10-C14 | `test_tasks_model.py`: `test_a_value_of_the_wrong_type_is_reported_without_the_value`; `test_tasks_secrets.py`: `test_listing_logs_job_bytes_rows_and_filter_names`, `test_the_listed_event_has_only_the_expected_fields`, `test_get_keeps_values_out_of_logs`, `test_export_keeps_values_and_path_out_of_logs`, `test_wrong_schema_keeps_values_out`, `test_invalid_row_keeps_values_out_of_logs_and_message`, `test_bigquery_error_keeps_values_out`, `test_invalid_filter_keeps_the_value_out`, `test_library_errors_carry_no_values`, `test_failing_commands_keep_tokens_out` | passa |
| 10-C15 | `test_tasks_isolation.py`: `test_commands_only_read_with_a_cap_and_no_destination`, `test_export_only_reads_with_a_cap`, `test_library_functions_only_read_with_a_cap`, `test_a_command_without_the_fake_is_stopped_by_the_network_guard`, `test_helpers_use_the_real_view_names`, `test_helper_rows_have_recognizable_fake_values`, `test_task_files_are_found`, `test_task_files_use_only_platform_or_fake_names`, `test_the_task_modules_name_no_write`, `test_live_test_is_not_in_the_normal_run`, `test_live_test_is_skipped_without_its_variables` | passa |
| 10-C16 | `test_docs_site.py`: `test_site_has_tasks_pages`, `test_tasks_pages_are_in_the_navigation`, `test_api_page_documents_the_tasks_module`, `test_tasks_page_covers_fields_filters_zones_and_exit_codes`, `test_tasks_examples_use_only_fake_values`, `test_readme_and_home_mention_the_tasks`, `test_reading_page_points_to_the_tasks`; `test_guide.py`: `test_the_guide_cites_the_task_commands`, `test_the_tasks_section_covers`, `test_the_guide_says_names_only_when_asked`, `test_the_guide_explains_the_exit_codes_of_the_tasks` | passa |

## Controlli automatici

| Controllo | Esito |
|---|---|
| `uv run ruff check .` | verde |
| `uv run ruff format --check .` | verde, 141 file |
| `uv run ty check` | verde |
| `uv run pytest -m "not integration"` | verde, 2725 test passati, 1 saltato, 27 esclusi |
| `uv run mkdocs build --strict` | verde |
| `uv run pre-commit run --all-files` | verde |

Il test saltato è quello già noto della spec 09 (due file che differiscono solo per maiuscole, che
macOS non distingue); gira su Linux, quindi nella CI.

## Copertura

Soglia della configurazione: totale ≥ 85 %. Totale: **99,18 %** (5350 istruzioni, 44 scoperte).

| File toccato dalla spec | Copertura | Righe scoperte |
|---|---|---|
| `src/pynteracta_dtm/tasks.py` | 99 % | 183: `_unique` con un valore che non è una sequenza (lo rifiuta poi pydantic) |
| `src/pynteracta_dtm/_typed_views.py` | 98 % | 100: colonna ripetuta nell'elenco delle attese; 130: campo senza colonna d'origine nel messaggio |
| `src/pynteracta_dtm/cli/tasks.py` | 100 % | — |
| `src/pynteracta_dtm/exceptions.py` | 100 % | — |
| `src/pynteracta_dtm/reading.py` | 100 % | — |
| `src/pynteracta_dtm/export.py` | 100 % | — |
| `src/pynteracta_dtm/cli/__init__.py` | 100 % | — |
| `src/pynteracta_dtm/cli/_common.py` | 97 % | righe non toccate dalla spec |

## Regole non negoziabili

| Regola | Controllo |
|---|---|
| Segreti mai nei log (RNF-001) | `test_tasks_secrets.py`: token di accesso e di rinnovo, segreto del client e email della sessione assenti da log e stderr, anche nei comandi che falliscono |
| Sessione nel portachiavi (RNF-002) | non toccata: le letture usano `auth.bigquery_client` della spec 03 |
| Nulla di un ente nel repository (RNF-003, ADR 0002) | nomi reali solo per viste e colonne della piattaforma; `test_tasks_isolation.py` controlla nomi in maiuscolo, domini email e id di progetto nei file dei task e nella documentazione; nel diff nessun dominio, nome o valore reale; l'esito di T14 riporta solo forme e conteggi |
| Scritture su BigQuery chiuse (RNF-004) | solo `get_table`, prove a secco e job di query senza destinazione; `test_tasks_isolation.py` controlla `forbidden` vuoto e nessun metodo di scrittura nei moduli |
| Nessuna scrittura ripetuta (RNF-005) | nessuna scrittura; le letture usano `READ_RETRY` |
| Tetto ai costi (RNF-006) | ogni job porta `maximum_bytes_billed`; la stima della prova a secco si confronta con il tetto prima del job (uscita 6) |
| Dati personali fuori dai log (RNF-007) | i log `tasks.listed`, `tasks.read`, `tasks.exported` hanno solo id del job, byte, conteggi, formato e nomi dei filtri; gli errori di conversione delle righe non riportano l'input (`include_input=False`, `from None`) |
| Anteprima limitata (RNF-008, ADR 0001) | `max_rows` solo al ribasso a video; `hidden_columns` su campi e colonne, campo non letto; viste dei nomi lette solo con `--names` |
| Test senza rete (RNF-009) | guardia di rete attiva nei test dei comandi; test dal vivo escluso dal giro normale e saltato senza variabili, provato da `test_tasks_isolation.py` |
| Soglie che non scendono (RNF-010) | `pyproject.toml`, `pre-commit` e CI non toccati |

## Coerenza con spec, piano e PRD

Il codice fa ciò che dicono spec e piano. I "Requisiti nuovi" della spec sono nel PRD (T15):
RF-012 confermato e precisato, RF-023d, RNF-008, RF-024 e §6 precisati, questioni aperte sul fuso e
sulla stabilità dei nomi aggiornate, riga nella storia. ADR 0002 è accettato e richiamato. Il
`CLAUDE.md` non cambia: nessuna dipendenza nuova.

Correzioni dopo la revisione del codice, ciascuna con il suo test scritto prima:

- **`Task` con tipi stretti.** Il modello convertiva in intero un id scritto come testo, un numero
  con la virgola o un booleano, contro 10-C12 ("rifiuta valori del tipo sbagliato"). Ora i tipi
  sono stretti; solo `deleted` accetta anche `0` e `1`, come li dà la vista.
- **Giorno in forma compatta.** `--due-to 20300131` valeva dalla mezzanotte invece che per tutto
  il giorno, contro 10-C03: il giorno ora si riconosce in ogni forma di ISO 8601.
- **`tasks get -1`.** Click leggeva `-1` come un'opzione sconosciuta e usciva con 2, contro il caso
  limite della spec (id negativo letto, non trovato, uscita 1). Ora un numero negativo è l'id; le
  opzioni sconosciute restano un errore d'uso.
- **`TaskFilter` da ogni via.** `model_validate` e `model_validate_json` davano il messaggio
  ripetuto, e `model_copy(update=...)` non controllava i valori: una data senza fuso passava. Ora
  ogni via solleva `TaskFilterError` una volta, senza il valore.

Scostamenti dal piano, nessuno dei quali cambia il comportamento descritto dalla spec:

- **`tasks.read_fields` pubblica.** Il piano non la elenca tra i nomi del modulo. Dice, senza
  richieste di rete, quali campi legge una lettura con certi `hidden_columns` e `names`; la usa
  `tasks get` per sapere quali campi mostrare. È documentata nel riferimento API e provata.
- **`get_task` e gli id zero o negativi.** In T07 rifiutava gli id non positivi, contro il caso
  limite della spec ("letto come gli altri, non trovato, uscita 1"); corretto in T09 prima della
  chiusura. Ora rifiuta solo un id che non è un intero.
- **Tetto sulle prove a secco.** T10 chiedeva `maximum_bytes_billed` anche sulle prove a secco;
  dalla spec 05 la prova a secco non fattura e la sua stima si confronta con il tetto. Il test
  controlla il tetto sui job e che le prove a secco siano tali, come dice la spec ("stima
  confrontata con `max_bytes_billed` … job con il tetto").

## Problemi

Nessuno.
