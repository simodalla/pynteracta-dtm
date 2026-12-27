# Verifica 13 – Colonne non aggiornate delle viste invariate: avviso e `views deploy --refresh`

Data: 2026-12-27
Commit verificato: `567f019` (branch `spec_13_schema-viste-invariate`)
Esito: **chiusa**. Tutti i task sono fatti, ogni criterio ha almeno un test, i controlli automatici
sono verdi, la copertura è sopra soglia e le regole non negoziabili sono rispettate.

## Task

| Task | Stato |
|---|---|
| T01–T07, T09–T16 | fatti, un commit ciascuno (`13-T01`…`13-T07`, `13-T09`…`13-T16`) |
| T08 – Prova dal vivo su BigQuery (manuale) | lanciata dal maintainer il 2026-12-27: 5 test passati su 5; esito in `tasks.md` (commit di `13-T16`) |

## Criteri → test

La mappa è ricavata dai marker `@pytest.mark.criterio`: nessun criterio è senza test e nessun
riferimento cita un criterio inesistente. Dove non è detto altro i test stanno in `tests/unit/`.

| Criterio | Test | Esito |
|---|---|---|
| 13-C01 | `test_views_columns.py`: `test_same_sql_with_new_columns_is_a_warning`, `test_stale_columns_are_listed_like_the_changed_ones`, `test_cli_warns_of_stale_columns_and_exits_with_0` | passa |
| 13-C02 | `test_views_columns.py`: `test_changed_columns_are_a_warning` | passa |
| 13-C03 | `test_views_columns.py`: `test_result_says_which_columns_differ_and_if_they_are_stale`, `test_equal_columns_are_not_stale`, `test_views_that_are_not_compared_are_not_stale`, `test_legacy_view_is_not_compared`, `test_cli_warns_of_stale_columns_and_exits_with_0`<br>`test_views_library.py`: `test_json_of_check_has_these_keys_and_values` | passa |
| 13-C04 | `test_deploy_cli.py`: `test_stale_columns_without_refresh_are_only_a_warning`, `test_json_of_stale_columns_without_refresh`<br>`test_deploy_plan.py`: `test_equal_view_is_unchanged_or_only_marked`<br>`test_deploy_refresh.py`: `test_managed_view_with_stale_columns_is_unchanged_with_a_warning`, `test_nothing_is_written_for_a_view_with_stale_columns`, `test_view_to_mark_with_stale_columns_has_the_same_warning`, `test_changed_sql_has_no_warning_about_stale_columns`, `test_equal_columns_are_not_a_warning` | passa |
| 13-C05 | `test_deploy_cli.py`: `test_refresh_without_names_exits_2`<br>`test_deploy_plan.py`: `test_options_need_names` | passa |
| 13-C06 | `test_deploy_isolation.py`: `test_fake_computes_the_columns_again_when_the_sql_text_changes`, `test_fake_keeps_the_columns_when_the_sql_text_is_the_same`<br>`test_deploy_refresh.py`: `test_managed_view_with_stale_columns_is_to_be_refreshed`, `test_refresh_writes_the_view_once_with_another_text`, `test_after_a_refresh_the_view_is_equal_and_unchanged`, `test_second_refresh_sends_the_text_of_the_file_again`, `test_pasted_header_is_replaced_by_the_text_of_the_file`, `test_views_are_refreshed_in_the_order_of_their_dependencies`, `test_view_to_refresh_is_tried_again_after_the_view_it_uses`, `test_view_to_refresh_that_is_refused_after_the_view_it_uses_stops` | passa |
| 13-C07 | `test_deploy_refresh.py`: `test_view_with_fresh_columns_is_unchanged_with_refresh`, `test_order_of_the_columns_does_not_count_with_refresh`, `test_view_only_to_mark_with_fresh_columns_is_marked_with_refresh` | passa |
| 13-C08 | `test_deploy_refresh.py`: `test_changed_sql_is_planned_as_without_refresh`, `test_changed_sql_that_bigquery_refuses_is_invalid_with_refresh`, `test_unpublished_view_is_created_with_refresh`, `test_conflict_is_refused_with_refresh` | passa |
| 13-C09 | `test_deploy_refresh.py`: `test_view_that_is_not_managed_needs_its_option_too`, `test_adopt_and_force_alone_do_not_refresh`, `test_refresh_alone_writes_only_the_mark_of_a_view_that_is_not_managed`, `test_view_that_is_not_managed_is_refreshed_with_its_option` | passa |
| 13-C10 | `test_deploy_refresh.py`: `test_refresh_is_only_for_the_named_views`, `test_stale_view_that_is_not_named_is_not_written` | passa |
| 13-C11 | `test_deploy_cli.py`: `test_stale_outcome_is_a_warning_and_exits_0`<br>`test_deploy_isolation.py`: `test_fake_can_keep_the_columns_of_a_view`<br>`test_deploy_refresh.py`: `test_columns_that_bigquery_does_not_update_give_stale`, `test_columns_that_changed_again_give_stale` | passa |
| 13-C12 | `test_deploy_failures.py`: `test_uncertain_refresh_is_read_once_and_never_sent_again`, `test_refresh_of_a_view_changed_after_the_plan_is_refused`, `test_refresh_that_bigquery_refuses_fails` | passa |
| 13-C13 | `test_deploy_cli.py`: `test_stale_columns_of_a_downstream_view_are_a_warning`, `test_downstream_problems_after_a_refresh`, `test_report_warns_about_what_the_plan_did_not_say`<br>`test_deploy_downstream.py`: `test_plan_names_the_views_that_use_a_view_to_refresh`, `test_downstream_view_without_a_file_with_stale_columns`, `test_downstream_view_with_a_file_has_the_command`, `test_downstream_views_are_never_written_nor_read_again`, `test_downstream_view_that_is_not_valid_has_no_columns`, `test_downstream_columns_that_cannot_be_compared`, `test_view_refreshed_in_the_same_run_is_not_reported_as_stale`, `test_view_that_stays_stale_in_the_same_run_keeps_its_own_outcome`, `test_downstream_view_that_cannot_be_analysed_is_not_compared`, `test_downstream_views_that_cannot_be_checked_have_no_columns`, `test_json_of_the_downstream_views` | passa |
| 13-C14 | `test_deploy_secrets.py`: `test_refresh_leaves_an_event_with_action_and_outcome`, `test_plan_counts_the_views_with_stale_columns`, `test_counts_are_zero_without_stale_columns`, `test_logs_stay_clean_when_the_columns_are_not_updated`, `test_refresh_in_error_leaves_an_event_without_content`, `test_check_keeps_the_columns_out_of_the_logs` | passa |
| 13-C15 | `test_deploy_library.py`: `test_refresh_from_python_gives_the_actions_of_the_cli`, `test_refresh_without_names_is_an_error_of_the_package`, `test_json_of_a_plan_and_a_report_with_a_refresh`, `test_json_of_a_refresh_that_stays_stale`, `test_check_and_plan_have_the_new_fields`, `test_new_actions_and_outcomes_are_public`, `test_library_never_prints_nor_reads_with_a_refresh` | passa |
| 13-C16 | `test_docs_site.py`: `test_views_page_explains_the_columns_that_bigquery_does_not_update`, `test_views_page_covers_refresh`, `test_views_page_says_what_happens_to_the_views_downstream`, `test_catalog_and_reading_pages_point_to_the_views_page`, `test_translations_of_the_views_page_keep_the_anchors`<br>`test_guide.py`: `test_the_guide_tells_the_two_warnings_about_columns_apart`, `test_the_guide_says_what_to_tell_the_person_about_stale_columns`, `test_the_guide_says_when_an_agent_can_refresh`, `test_the_guide_explains_the_action_and_the_outcomes_of_a_refresh` | passa |
| 13-C17 | `tests/integration/test_deploy_live.py`: `test_refresh_updates_the_columns_that_bigquery_lists` | passa dal vivo, lanciato dal maintainer (T08) |
| 13-C18 | `test_deploy_refresh.py`: `test_only_the_description_differs_without_refresh`, `test_refused_view_whose_description_differs_keeps_the_warning`, `test_only_the_description_differs_with_refresh`, `test_description_of_a_view_that_is_not_managed_is_refused_as_today`, `test_description_with_fresh_columns_is_replaced_with_refresh`, `test_refresh_writes_the_description_too` | passa |
| 13-C19 | `test_deploy_refresh.py`: `test_columns_that_cannot_be_compared_are_a_warning`, `test_equal_file_that_is_not_valid_locally_is_not_tried`, `test_estimate_over_the_cap_with_columns_is_compared`, `test_other_errors_of_the_dry_run_are_errors`, `test_every_equal_view_is_tried_once_with_the_cap`, `test_columns_that_cannot_be_compared_are_not_refreshed`, `test_equal_file_that_is_not_valid_locally_is_not_refreshed` | passa |
| 13-C20 | `test_deploy_cli.py`: `test_columns_not_checked_again_are_a_warning_and_exit_0`<br>`test_deploy_isolation.py`: `test_fake_read_errors_start_after_the_write_of_the_view`<br>`test_deploy_refresh.py`: `test_columns_that_cannot_be_read_again_are_a_warning`, `test_interruption_while_reading_again_does_not_make_the_write_uncertain`, `test_view_tried_again_without_columns_is_not_checked_after_the_write` | passa |
| 13-C21 | `test_deploy_isolation.py`: `test_fake_still_refuses_every_other_field`, `test_refresh_writes_only_the_named_views_with_a_file`, `test_commands_that_do_not_refresh_write_nothing` | passa |
| 13-C22 | `test_deploy_isolation.py`: `test_spec_files_use_only_fake_values`, `test_live_test_is_skipped_without_its_variable`, `test_live_test_is_not_in_the_normal_run` | passa |
| 13-C23 | `test_deploy_cli.py`: `test_refresh_asks_once_and_shows_the_columns`, `test_refresh_that_is_not_confirmed_writes_nothing`, `test_dry_run_with_refresh_shows_the_plan_only`, `test_json_of_a_refresh_is_one_object`, `test_help_has_refresh` | passa |

## Controlli automatici

| Controllo | Esito |
|---|---|
| `uv run ruff check .` | verde |
| `uv run ruff format --check .` | verde, 152 file |
| `uv run ty check` | verde |
| `uv run pytest -m "not integration"` | verde, 3571 test passati, 1 saltato, 28 di integrazione esclusi |
| `uv run python scripts/docs_site.py build` | verde, 0 divergenze tra le lingue, due build riuscite |
| `uv run pre-commit run --all-files` | verde |

Dei test di integrazione è stato eseguito, dal maintainer, il solo `test_deploy_live.py` (T08).

## Copertura

Soglia della configurazione: totale ≥ 85 %. Totale: **99,23 %** (5721 istruzioni, 44 scoperte). File
di `src/` toccati dalla spec: 99,68 % (1241 istruzioni, 4 scoperte).

| File | Copertura | Righe scoperte |
|---|---|---|
| `_views.py` | 100 % | – |
| `views.py` | 99,33 % | 282, 321 |
| `deploy.py` | 99,79 % | 461 |
| `cli/views.py` | 99,40 % | 77 |

Le quattro righe scoperte sono codice delle spec precedenti: erano già scoperte nella verifica
della spec 12, con altri numeri di riga. Tutto il codice aggiunto da questa spec è coperto.

## Regole non negoziabili

| Regola | Controllo |
|---|---|
| Segreti e dati personali fuori dai log (RNF-001, RNF-007) | nel diff cambia una sola chiamata ai log, che aggiunge il conteggio `stale_columns`; nomi di colonne e testi degli avvisi stanno solo nei risultati; test di 13-C14 con valori riconoscibili, anche dopo `stale`, dopo una rilettura fallita e dopo un errore |
| Sessione Google (RNF-002) | non toccata |
| Nulla di un ente nel repository (RNF-003, ADR 0002) | nel diff non ci sono nomi di progetto, dataset, client OAuth o indirizzi reali: l'esito di T08 riporta solo conteggi ed esiti; `spec.md`, `plan.md` e `tasks.md` della spec sono tra i file controllati; guardie `*_isolation.py` verdi |
| Scritture chiuse (RNF-004) | nessuna chiamata di scrittura nuova: `refresh` passa da `_update`, sugli stessi tre campi di una sostituzione, solo per viste nominate che hanno un file, gestite o indicate con `--adopt` o `--force`; nessuna scrittura sulle viste a valle; nessuna eliminazione (test di 13-C10, 13-C13 e 13-C21) |
| Nessuna scrittura ripetuta (RNF-005) | `retry=None` su ogni scrittura; dopo `stale` e dopo un esito incerto si rilegge soltanto (test di 13-C11 e 13-C12) |
| Tetto ai costi (RNF-006) | le prove a secco in più passano da `_views.dry_run`, con il tetto; i test di 13-C19 e 13-C21 lo controllano su ogni prova |
| Anteprima limitata (RNF-008, ADR 0001) | non toccata: nessuna riga viene letta |
| Test senza rete (RNF-009) | client finto e guardia di rete della suite; il test dal vivo è escluso dal giro normale e si salta senza `DTM_IT_ALLOW_WRITES` e le variabili del profilo |
| Soglie che non scendono (RNF-010) | `pyproject.toml`, `uv.lock`, la configurazione di `pre-commit` e il `CLAUDE.md` sono invariati; un solo `noqa` nuovo, puntuale, in un test |

## Coerenza con spec, piano e PRD

Il codice fa ciò che dicono spec e piano. La spec non introduce requisiti nuovi: RF-017, RF-019,
RF-020 e RNF-004 sono precisati nel PRD, con la riga nella storia, e il rimando «spec 13» della voce
della spec 12 è corretto. Nessun ADR è contraddetto e non ne serve uno nuovo: RNF-004 è precisato
senza allentarlo. Nessuna dipendenza nuova: lo Stack del `CLAUDE.md` è invariato. I file toccati
sono quelli del piano.

Note, nessuna bloccante:

- **T09** non è stato di soli test: la rilettura dopo un esito incerto dava `published` anche a
  scrittura non avvenuta, perché il contrassegno di una vista da aggiornare non cambia. Ora conta
  anche che il testo pubblicato sia quello inviato.
- **Viste a valle**: il piano prevedeva `_views.compared_columns` con il SQL pubblicato al posto di
  quello del file; il codice usa `_views.changed_columns`, nello stesso modulo, che fa lo stesso
  confronto sulle colonne lette con il piano.
- **Log della fine**: senza nulla da pubblicare l'evento `views.deployed` non c'è, come prima della
  spec; in quel caso il conteggio delle colonne non aggiornate sta nel solo evento `views.planned`.
  Alla fine di una pubblicazione il conteggio comprende le viste a valle.
- **Controllo dei valori finti sui documenti del metodo** (T13): cerca i nomi tra apici inversi
  seguiti da un punto e nei tre file della spec trovava nomi di file e moduli del repository. Per
  quei soli file il test li toglie, presi dai file che esistono; per gli altri è invariato. Il piano
  nominava `spec.md` e `plan.md`: è entrato anche `tasks.md`.
- **`views check --published`**: il JSON ha le due chiavi nuove sempre a `null`, come previsto dal
  piano. La pagina delle viste dice che con `--published` le colonne non si confrontano, senza
  nominare le due chiavi.
- **PRD**: nel paragrafo di RNF-004 la precisazione ha lasciato una riga corta; la resa non cambia.
- **T08**: l'esito è stato annotato in `tasks.md` dall'uscita del terminale, su indicazione del
  maintainer, nel commit di T16.

## Verifica manuale

| Voce | Esito |
|---|---|
| 13-C17, prova dal vivo su BigQuery | superata (T08): in due giri di seguito la vista che legge tutto da un'altra è stata segnalata da `views check`, aggiornata con esito `refreshed`, e BigQuery ne ha riportato le colonne nuove; `views diff` ha dato `equal`. Tutte e due le forme del testo inviato fanno ricalcolare le colonne; nessun esito `stale`, nessun rifiuto per il limite di frequenza, nessuna vista di prova rimasta secondo la pulizia del test |

## Problemi

Nessuno.
