# Verifica 02 – Profili e configurazione

Data: 2026-12-09
Commit verificato: `3e4df46` (branch `spec_02_profili_configurazione`)
Esito: **chiusa**. I controlli automatici sono tutti verdi, tutti i task sono fatti e non ci sono
problemi aperti. Resta una prova da fare in seguito, che non blocca la chiusura: quella reale su
Windows (T11, vedi sotto).

## Task

| Task | Stato |
|---|---|
| T01–T10, T12 | fatti, un commit ciascuno |
| T11 – Percorso su Windows (manuale) | fatto, rileggendo il codice per scelta del maintainer; esito compilato in `tasks.md`. La prova reale su una macchina Windows è segnata come da fare in seguito |

## Criteri → test

La mappa è ricavata dai marker `@pytest.mark.criterio`, raccogliendo i test con pytest ed
eseguendoli. Ogni criterio ha almeno un test. Nessun marker cita un criterio che non esiste. I
numeri tra parentesi indicano i casi parametrizzati.

| Criterio | Test | Esito |
|---|---|---|
| 02-C01 | `test_cli_config.py`: `test_show_without_file_reports_the_defaults`; `test_config_resolve.py`: `test_without_file_and_variables_the_default_profile_has_the_defaults`; `test_config_validation.py`: `test_profile_defaults` | passa |
| 02-C02 | `test_config_paths.py`: `test_default_path_follows_xdg_without_the_variable`, `test_default_path_uses_xdg_config_home`, `test_blank_xdg_config_home_is_ignored`, `test_environment_variable_overrides_the_default`, `test_argument_wins_over_the_environment_variable`, `test_windows_uses_the_platform_config_directory`; `test_cli_config.py`: `test_config_file_option_wins_over_the_variable`, `test_variable_selects_the_file_without_the_option`; parte su Windows: revisione del codice (T11) | passa; Windows: percorso `%LOCALAPPDATA%\pynteracta-dtm\config.toml` ricavato dal codice di `platformdirs`, prova reale da fare |
| 02-C03 | `test_cli_config.py`: `test_precedence_of_option_variable_and_file`, `test_every_field_has_a_global_option` (5); `test_config_resolve.py`: `test_precedence_is_file_then_environment_then_overrides`, `test_blank_environment_variable_counts_as_missing` (2), `test_none_overrides_are_ignored` | passa |
| 02-C04 | `test_cli_config.py`: `test_profile_choice`, `test_default_profile_without_current_profile`; `test_config_resolve.py`: `test_profile_choice_order`, `test_without_current_profile_the_default_profile_is_used` | passa |
| 02-C05 | `test_cli_config.py`: `test_missing_named_profile_exits_with_3` (3), `test_missing_default_profile_is_empty`, `test_get_on_a_missing_profile_exits_with_3`; `test_config_resolve.py`: `test_named_profile_missing_from_the_file_is_an_error` (3), `test_missing_default_profile_is_empty` | passa |
| 02-C06 | `test_cli_config.py`: `test_set_creates_file_directory_and_profile`, `test_set_keeps_the_rest_of_the_file`, `test_set_writes_an_integer_and_creates_a_named_profile`; `test_config_write.py`: `test_set_creates_file_directory_and_profile`, `test_set_keeps_comments_and_other_profiles`, `test_set_writes_integers_as_integers`, `test_set_on_a_named_profile_creates_it`, `test_set_returns_the_profile_name` | passa |
| 02-C07 | `test_cli_config.py`: `test_invalid_set_exits_with_3_and_keeps_the_file` (9), `test_invalid_set_does_not_create_the_file`; `test_config_write.py`: `test_invalid_set_leaves_the_file_untouched` (9), `test_invalid_set_does_not_create_the_file`; `test_config_validation.py`: regole di forma, tetto, custodia e campi di testo (dieci test, 46 casi) | passa |
| 02-C08 | `test_cli_config.py`: `test_session_dir_then_file_store_and_expanded_paths`; `test_config_write.py`: `test_session_dir_then_file_store`; `test_config_validation.py`: `test_session_dir_is_allowed_with_the_keychain_and_used_with_file`, `test_paths_expand_the_user_directory` (2) | passa |
| 02-C09 | `test_cli_config.py`: `test_invalid_variable_or_option_exits_with_3` (5); `test_config_resolve.py`: `test_invalid_environment_value_names_the_variable` (3), `test_invalid_override_names_the_option` (3), `test_cross_field_rule_names_every_source`, `test_file_session_without_directory_from_an_override` | passa |
| 02-C10 | `test_cli_config.py`: `test_reading_commands_reject_an_unreadable_file` (6), `test_writing_commands_never_touch_an_unreadable_file` (8); `test_config_write.py`: `test_writes_never_touch_an_unreadable_file` (8); `test_config_resolve.py`: `test_invalid_toml_names_the_file_and_the_line`, `test_unknown_key_names_the_file_the_profile_and_the_key`, `test_invalid_value_in_the_file_names_the_key`, `test_unknown_top_level_key_names_the_key`; `test_config_validation.py`: `test_unknown_keys_are_rejected` | passa |
| 02-C11 | `test_cli_config.py`: `test_get_prints_the_value_written_in_the_file`, `test_get_uses_the_chosen_profile`, `test_get_of_a_key_not_set_exits_with_1`, `test_get_without_file_exits_with_1`, `test_get_of_an_unknown_key_exits_with_3` | passa |
| 02-C12 | `test_cli_config.py`: `test_add_use_and_remove_profiles`; `test_config_write.py`: `test_add_profile`, `test_use_profile`, `test_use_profile_adds_current_profile_at_the_top_level`, `test_remove_a_profile_that_is_not_current`, `test_remove_the_current_profile_resets_to_default`, `test_remove_a_missing_profile_is_an_error` | passa |
| 02-C13 | `test_cli_config.py`: `test_show_as_a_table`, `test_list_as_json`, `test_list_as_a_table_marks_the_current_profile`, `test_list_without_file_is_empty`, `test_get_as_json`, `test_unknown_output_format_is_a_usage_error`, `test_config_without_subcommand_shows_help`. Il JSON di `show` è controllato anche dai test di 02-C01, 02-C03 e 02-C04 | passa |
| 02-C14 | `test_config_resolve.py`: `test_resolved_profile_is_typed_and_requires_fields`, `test_require_rejects_unknown_fields`, `test_resolution_uses_the_environment_config_file`; `test_config_validation.py`: `test_configuration_error_belongs_to_the_package_error_family` | passa |
| 02-C15 | `test_config_isolation.py`: `test_every_config_command_runs_without_network_or_keychain`, `test_no_source_file_imports_the_keychain_or_pynteracta` (provato in negativo durante T09 con un import temporaneo di `keyring`) | passa |
| 02-C16 | `test_docs_site.py`: `test_site_has_configuration_and_api_pages` (2), `test_api_page_documents_the_configuration_module`, `test_configuration_examples_use_only_fake_values`; restano verdi i test della spec 01 sul sito | passa |

Sono senza marker solo `test_config_paths.py::test_tests_never_see_the_real_configuration`, che
controlla la fixture di isolamento, e `test_config_validation.py::test_config_defaults`: sono test
di supporto.

## Controlli automatici

| Controllo | Esito |
|---|---|
| `uv run ruff check .` | uscita 0 |
| `uv run ruff format --check .` | uscita 0 |
| `uv run ty check` (e con `--python-version` 3.12, 3.13, 3.14, come la CI) | uscita 0 |
| `uv run pytest -m "not integration"` | 259 test, tutti passano |
| `uv run mkdocs build --strict` | uscita 0 |
| `uv run pre-commit run --all-files` | uscita 0 |
| `uv build` e `scripts/check_dist.py` (controllo della CI) | uscita 0, con le nuove dipendenze |

## Copertura

Comando: `uv run pytest -m "not integration" --cov --cov-report=term-missing`. Soglia: totale ≥
85 %.

| File | Copertura | Righe scoperte |
|---|---|---|
| `src/pynteracta_dtm/config.py` | 98 % | 125 (ritorno dell'espansione dei percorsi per un valore che non è testo né percorso), 379 (override con un nome di campo sconosciuto, impossibile dalla CLI), 427–429 (pulizia del file temporaneo se `os.replace` fallisce) |
| `src/pynteracta_dtm/cli/__init__.py` | 100 % | – |
| `src/pynteracta_dtm/cli/_common.py` | 100 % | – |
| `src/pynteracta_dtm/cli/config.py` | 100 % | – |
| `src/pynteracta_dtm/exceptions.py` | 100 % | – |
| **Totale** | **98,76 %** | soglia rispettata |

## Regole non negoziabili

| Regola | Esito |
|---|---|
| Segreti mai nei log (RNF-001) | rispettata: la spec non scrive log. `extra="forbid"` rifiuta ogni chiave fuori dai campi del profilo, quindi un client secret o un token non può essere salvato. I messaggi contengono solo chiavi, percorsi e valori di configurazione |
| Sessione nel portachiavi o in file esplicito (RNF-002) | rispettata: la custodia è solo dichiarata, `keychain` è il predefinito e con `file` serve una `session_dir` esplicita. Nessuna lettura né scrittura della sessione (02-C15) |
| Nulla di un ente nel repository (RNF-003) | rispettata: esempi, test e documentazione usano solo valori `example…`, controllati da 02-C16; l'unico id di client OAuth è `000000000000-example.apps.googleusercontent.com` |
| Scritture su BigQuery chiuse (RNF-004) | non pertinente: nessun accesso a BigQuery |
| Nessuna scrittura ripetuta (RNF-005) | non pertinente |
| Tetto ai costi (RNF-006) | preparata: tetto predefinito di 1 GiB, maggiore di zero, nel profilo |
| Dati personali fuori dai log (RNF-007) | rispettata: nessun log |
| Anteprima limitata (RNF-008) | non pertinente |
| Test senza rete (RNF-009) | rispettata: guardia di rete su tutti i nuovi test, più l'isolamento di `HOME`, `XDG_CONFIG_HOME` e delle variabili `PYNTERACTA_DTM_*` |
| Soglie che non scendono (RNF-010) | rispettata: configurazione di `ruff`, `ty`, `pytest` e copertura invariata; nel diff di `pyproject.toml` ci sono solo le tre dipendenze nuove |
| Dipendenza pulita da `pynteracta` (RNF-012) | rispettata: nessun import di `pynteracta` (02-C15) |

## Coerenza

- Il codice segue spec e piano. Scostamenti minori, già riportati al maintainer:
  - `read_file_values()` è entrata nell'interfaccia pubblica: serve a `config get` e
    `config list`, che mostrano i valori come sono scritti nel file;
  - un valore che comincia con `-` va dopo `--`, per come Click legge gli argomenti; è scritto
    nella pagina Configuration;
  - togliere l'ultimo profilo lascia il file senza la tabella `profiles`, il che equivale a non
    avere profili.
- I docstring dell'interfaccia pubblica sono in italiano, come vuole il `CLAUDE.md`, e alimentano
  la pagina di riferimento API del sito, che è in inglese. La pagina lo dichiara. È la scelta del
  piano; se si vuole un riferimento API tutto in inglese, va deciso per il progetto intero.
- I requisiti nuovi sono entrati nel PRD con T12: RF-001a e RF-023a, con RF-001 precisato e
  RF-001, RF-014 confermati. Nessun ADR è necessario: la spec non cambia decisioni del PRD.
- `CLAUDE.md`: lo stack registra `pydantic`, `platformdirs` e `tomlkit`.

## Da fare in seguito

- Prova reale su una macchina Windows di `pynteracta-dtm config show --output json`, come
  descritta in T11, quando una macchina è disponibile.

## Problemi trovati

Nessuno.
