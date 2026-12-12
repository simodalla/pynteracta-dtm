# Verifica 03 – Autenticazione

Data: 2026-12-12
Commit verificato: `cd376d4` per il codice, più l'aggiornamento di spec e piano committato con
questo rapporto (branch `spec_03_autenticazione`)
Esito: **chiusa**. I controlli automatici sono tutti verdi, tutti i task sono fatti, ogni
criterio ha i suoi test e non ci sono problemi aperti. Resta un debito dichiarato, che non blocca
la chiusura: la prova di durata della sessione (T14, punto 4).

Una prima passata della verifica, sullo stesso codice, aveva trovato quattro comportamenti della
seconda revisione non descritti né nella spec né nel piano. Spec e piano sono stati aggiornati
(vedi "Problemi trovati, risolti"); il codice non è cambiato e i controlli sono stati rifatti.

## Task

| Task | Stato |
|---|---|
| T01–T13, T15 | fatti, un commit ciascuno (`03-T01`…`03-T13`, `03-T15`); correzioni delle due revisioni in `5f9546b` e `cd376d4` |
| T14 – Prove con Google e il datamart reali (manuale) | fatto, con l'esito compilato in `tasks.md` e in "Verifica manuale" della spec: punti 1–3 riusciti; punto 4 (durata della sessione dopo 24 ore) rinviato come debito, per decisione registrata nella spec |

## Criteri → test

La mappa è ricavata dai marker `@pytest.mark.criterio`, raccogliendo i test con pytest ed
eseguendoli. Ogni criterio ha almeno un test. Nessun marker cita un criterio che non esiste. Tutti
i test stanno in `tests/unit/`.

| Criterio | Test | Esito |
|---|---|---|
| 03-C01 | `test_auth_login.py`: `test_consent_asks_exactly_bigquery_and_email_in_order`, `test_successful_login_saves_the_session…`, `test_cli_login_prints_account_and_profile`, `test_cli_prints_the_consent_url_when_the_browser_does_not_open` e altri, 5 in tutto | passa |
| 03-C02 | `test_auth_login.py`: `test_client_file_of_another_client_stops_before_the_browser`, `test_cli_client_file_of_another_client_exits_3`, `test_cli_prompted_secret_is_not_echoed`, `test_cli_replace_client_secret_asks_again` e altri, 7 in tutto | passa |
| 03-C03 | `test_auth_login.py`: `test_granted_scopes_are_compared_as_a_set`, `test_missing_granted_scope_fails_and_saves_nothing`, `test_cli_insufficient_scopes_exit_4_and_say_what_to_allow` | passa |
| 03-C04 | `test_auth_login.py`: `test_failed_probe_saves_nothing_and_names_project_and_dataset`, `test_cli_failed_probe_exits_5`, `test_probe_reads_the_read_dataset_with_the_exchanged_token`, `test_probe_receives_profile_values` | passa |
| 03-C05 | `test_auth_login.py`: `test_missing_profile_field_stops_before_browser_listener_and_network`, `test_cli_missing_field_exits_3_before_the_browser` | passa |
| 03-C06 | `test_auth_login.py`: `test_failed_login_leaves_the_previous_session_untouched`, `test_successful_login_replaces_the_previous_session…`, `test_cli_denied_consent_exits_4`, `test_network_error_at_the_token_endpoint_is_a_bigquery_error` | passa |
| 03-C07 | `test_auth_login.py`: `test_begin_manual_login_makes_no_request_and_hides_the_url`, `test_cli_no_browser_login`, `test_cli_no_browser_with_an_invalid_url_exits_4`, `test_cli_timeout_is_refused_without_a_browser` e altri, 6 in tutto | passa |
| 03-C08 | `test_auth_file_store.py`: `test_file_holds_format_client_and_session`, `test_failed_replace_keeps_the_previous_file_and_leaves_no_temporary`, `test_delete_session_keeps_the_client_and_delete_client_secret_removes_the_file`, `test_file_store_without_session_dir_is_a_configuration_error` e altri, 9 in tutto | passa |
| 03-C09 | `test_auth_file_store.py`: `test_directory_with_wider_permissions_is_refused`, `test_file_with_wider_permissions_is_refused`, `test_files_of_another_user_are_refused`, `test_file_store_is_not_available_on_windows` e altri, 10 in tutto | passa |
| 03-C10 | `test_auth_keychain.py`: `test_keychain_store_uses_its_own_service_and_profile_entry`, `test_open_store_follows_session_store`, `test_unusable_keychain_is_refused_without_falling_back_to_a_file`; `test_auth_login.py`: il test di login con un portachiavi non utilizzabile | passa |
| 03-C11 | `test_auth_status_logout.py`: `test_status_with_a_session_needs_no_network`, `test_cli_status_table`, `test_cli_status_json`, `test_cli_status_with_unusable_keychain_exits_0`, `test_status_reports_a_store_that_fails_while_explaining_the_content` e altri, 9 in tutto | passa |
| 03-C12 | `test_auth_status_logout.py`: `test_check_renews_and_probes`, `test_check_with_a_rejected_session`, `test_check_probe_through_the_real_client`, `test_check_closes_the_http_session_and_the_bigquery_client` e altri, 8 in tutto | passa |
| 03-C13 | `test_auth_status_logout.py`: `test_logout_with_revoke_calls_google_and_removes_the_session`, `test_failed_revocation_still_removes_the_session`, `test_logout_removes_a_session_that_is_not_valid`, `test_forget_keeps_a_keychain_secret_shared_with_another_profile`; `test_auth_file_store.py`: `test_forgetting_the_secret_keeps_a_file_of_another_format` e altri; `test_auth_keychain.py`; 18 in tutto | passa |
| 03-C14 | `test_auth_credentials.py`: `test_bigquery_client_without_session_does_not_fall_back`, `test_credentials_refresh_through_the_saved_session` e altri; `test_auth_status_logout.py`: i test dell'invito al login, compresi `test_cli_login_hint_repeats_the_config_file_and_the_profile_options` e `test_cli_login_hint_omits_the_config_file_when_it_is_the_one_in_use`; 15 in tutto | passa |
| 03-C15 | `test_auth_secrets.py`: `test_browser_login_keeps_secrets_out`, `test_manual_login_keeps_the_pasted_url_out`, `test_logout_keeps_secrets_out`, `test_library_exceptions_carry_no_secret` e il test dello stato | passa |
| 03-C16 | `test_logging.py`: `test_default_level_is_warning`, `test_environment_variable_sets_the_level`, `test_configure_logging_writes_structlog_and_stdlib_to_stderr`, `test_google_logs_still_reach_stderr_after_google_api_core_setup` e altri, 10 in tutto | passa |
| 03-C17 | `test_auth_credentials.py`: `test_public_names_are_declared`, `test_library_never_writes_stdout_nor_reads_stdin`, `test_auth_errors_derive_from_the_package_base` | passa |
| 03-C18 | `test_docs_site.py`: `test_site_has_authentication_pages`, `test_api_page_documents_the_authentication_module`, `test_authentication_examples_use_only_fake_values`, `test_readme_and_home_mention_the_login` | passa |
| 03-C19 | `test_auth_isolation.py`: `test_simulated_commands_reach_only_the_simulated_google`, `test_status_check_without_simulation_is_blocked`, `test_bigquery_through_requests_is_blocked`, `test_test_keyrings_never_change_the_automatic_choice` | passa |

Il test di integrazione `tests/integration/test_auth_live.py` non fa parte dei controlli: è
passato sul Mac durante T14 (punto 1) con la sessione reale.

## Controlli automatici

| Controllo | Esito |
|---|---|
| `uv run ruff check .` | uscita 0 |
| `uv run ruff format --check .` | uscita 0 |
| `uv run ty check` (e con `--python-version` 3.12, 3.13, 3.14, come la CI) | uscita 0 |
| `uv run pytest -m "not integration"` | 501 test, tutti passano (1 deselezionato: integrazione) |
| `uv run mkdocs build --strict` | uscita 0 |
| `uv run pre-commit run --all-files` | uscita 0 |
| `uv build` e `scripts/check_dist.py` (controllo della CI) | uscita 0, con le nuove dipendenze |

## Copertura

Comando: `uv run pytest -m "not integration" --cov --cov-report=term-missing`. Soglia: totale ≥
85 %.

| File | Copertura | Righe scoperte |
|---|---|---|
| `src/pynteracta_dtm/_session_store.py` | 98 % | 173 (percorso della sessione che non è un file regolare), 271 (aggiornamento del refresh token su un file senza sessione), 329 e 332 (rinnovo dal file senza sessione o senza secret: `credentials` lo intercetta prima), 360 (revoca dal file senza sessione) |
| `src/pynteracta_dtm/auth.py` | 99 % | 261 (rilancio di un errore di configurazione o di sessione dentro la prova su BigQuery), 599–600 (profilo del file che non si risolve, nel conteggio dei profili che condividono il secret) |
| `src/pynteracta_dtm/cli/__init__.py` | 100 % | – |
| `src/pynteracta_dtm/cli/_common.py` | 95 % | 111–112 (file di configurazione illeggibile mentre si compone l'invito al login), 136–137 (errore di sessione senza invito al login) |
| `src/pynteracta_dtm/cli/auth.py` | 100 % | – |
| `src/pynteracta_dtm/exceptions.py` | 100 % | – |
| `src/pynteracta_dtm/logging.py` | 92 % | 34–35 (errore di scrittura sullo standard error), 63 (livello non valido passato da Python) |
| **Totale** | **98,08 %** | soglia rispettata |

## Regole non negoziabili

| Regola | Esito |
|---|---|
| Segreti mai nei log (RNF-001) | rispettata: i tre eventi di log della spec (`auth.login_succeeded`, `auth.token_refreshed`, `auth.session_removed`) riportano solo profilo, custodia ed esito; i messaggi d'errore nominano campi, percorsi, progetto e dataset; refresh token, client secret, verificatore PKCE e indirizzo di consenso stanno fuori dai `repr`. Lo controlla 03-C15; la revisione di sicurezza del branch non ha trovato esposizioni |
| Sessione nel portachiavi o in file esplicito (RNF-002) | rispettata: portachiavi per impostazione predefinita, attraverso le funzioni pubbliche di `pynteracta`, con il rifiuto dei portachiavi non accettati e nessun ripiego (03-C10); file `0600` in cartella `0700`, permessi e proprietario controllati a ogni accesso e mai corretti (03-C08, 03-C09) |
| Nulla di un ente nel repository (RNF-003) | rispettata: test, esempi e documentazione usano valori `example…`; `git grep` non trova id di progetto, dataset, client o indirizzi reali, salvo l'eccezione ammessa del marketplace in `.claude/settings.json` e il nome del marketplace in `CLAUDE.md`. La guida alle prove manuali usa il nome di profilo `test` e segnaposto per i valori dell'ente |
| Scritture su BigQuery chiuse (RNF-004) | rispettata: l'unico accesso a BigQuery è la lettura dei metadati del dataset di lettura (`get_dataset`) |
| Nessuna scrittura ripetuta (RNF-005) | rispettata: l'unica richiesta ritentata è la lettura dei metadati; rinnovo e revoca presso Google sono richieste singole |
| Tetto ai costi (RNF-006) | non pertinente: nessuna query; la lettura dei metadati non è un job |
| Dati personali fuori dai log (RNF-007) | rispettata: l'email compare solo nell'uscita di login e stato, mai nei log né nei messaggi d'errore (03-C15) |
| Anteprima limitata (RNF-008) | non pertinente: nessuna lettura di righe |
| Test senza rete (RNF-009) | rispettata: Google, BigQuery, browser e portachiavi simulati; una guardia fa fallire i test che aprono connessioni (03-C19); il test di integrazione sta in `tests/integration/`, escluso dal giro normale, con valori da variabili `DTM_IT_*` non versionate |
| Soglie che non scendono (RNF-010) | rispettata: nessuna regola di lint, tipi o copertura cambiata; `pyproject.toml` aggiunge solo dipendenze e il percorso dei moduli di supporto dei test |

## Coerenza con spec, piano e PRD

- I "Requisiti nuovi" della spec sono entrati nel PRD con T15: RF-002…RF-005 confermati con le
  precisazioni, RF-023b e RF-025 aggiunti e confermati, §5 con `google-cloud-bigquery`, questione
  "Scope OAuth" chiusa, questione sulla durata della sessione aperta con l'esito parziale e il
  rinvio. Nessun ADR serve: la spec conferma sezioni del PRD ancora da confermare.
- Le correzioni della prima revisione (`5f9546b`) sono descritte nella spec: secret condiviso fra
  profili (Decisioni), `--help` con una variabile di livello non valida (Log).
- Le correzioni della seconda revisione (`cd376d4`) ora lo sono: Login senza browser
  (`--timeout`), Chiusura, Sessione scaduta o revocata (invito al login), casi limite e una riga in
  Decisioni; nel piano, la tabella della CLI, il file della sessione, il logout e l'invito al
  login. Gli altri effetti di quel commit (stato che riporta un errore della custodia, revoca che
  non nasconde l'errore del file, `session_dir` controllata senza `assert`) rientrano in quanto la
  spec già dice.

## Debiti aperti

- **Durata della sessione (T14, punto 4)**: `auth status --check` dopo almeno 24 ore dal login e,
  se l'ente la prevede, dopo il periodo di riautenticazione. Rinviata dopo la chiusura, per
  decisione registrata nella spec. Non copre criteri: l'uscita 4 su sessione decaduta è provata
  dai test di 03-C14. Il timer del server resta attivo; l'esito va riportato nella questione
  aperta del PRD.

## Problemi trovati, risolti

1. **Comportamenti fuori da spec e piano**, trovati dalla prima passata: il commit `cd376d4`
   aveva cambiato quattro comportamenti visibili che spec e piano non descrivevano (invito al
   login con `--config-file` e le opzioni del profilo; `auth logout` che toglie una sessione non
   valida; `--timeout` rifiutato con `--no-browser`; file di un altro formato lasciato da
   `--forget-client-secret`). Risolto aggiornando spec e piano, senza cambiare il codice; la
   verifica è stata rifatta con esito verde.

Nessun problema aperto.
