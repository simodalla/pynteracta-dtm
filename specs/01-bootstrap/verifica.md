# Verifica 01 – Bootstrap

Data: 2026-12-08
Commit verificato: `a596ffe` (branch `spec_01_bootstrap`)
Esito: **chiusa**. Controlli automatici tutti verdi, tutti i task fatti, nessun problema aperto.

## Task

| Task | Stato |
|---|---|
| T01–T10, T12, T13 | fatti |
| T11 – Primo push e prove su GitHub (manuale) | fatto, con l'esito compilato per 01-C13, 01-C14 e 01-C15 |

## Criteri → test

Mappa ricavata dai marker `@pytest.mark.criterio`, raccogliendo i test con pytest. Tutti i test
del giro normale (63) portano un marker; nessun marker cita un criterio che non esiste. Il
`criterio("01-C99")` che compare in `tests/unit/test_pytest_setup.py` è il testo di un test finto
dato in pasto a un pytest annidato, non un riferimento.

| Criterio | Test o verifica | Esito |
|---|---|---|
| 01-C01 | `tests/unit/test_cli.py`: `test_version_prints_name_and_version`, `test_installed_command_prints_the_same_version`; `tests/unit/test_packaging.py`: `test_installed_version_matches_module_version` | passa |
| 01-C02 | `tests/unit/test_cli.py`: `test_help_is_shown_in_english`, `test_no_arguments_shows_the_same_help` | passa |
| 01-C03 | `tests/unit/test_cli.py`: `test_unknown_command_or_option_is_a_usage_error` (comando e opzione) | passa |
| 01-C04 | comando: `uv build` e `uv run python scripts/check_dist.py dist` | uscita 0 |
| 01-C05 | comando: i quattro controlli bloccanti (vedi sotto) | uscita 0 |
| 01-C06 | `tests/unit/test_pytest_setup.py`: `test_criterio_marker_is_registered`, `test_unregistered_marker_fails_collection` | passa |
| 01-C07 | `tests/unit/test_pytest_setup.py`: `test_normal_run_deselects_integration_and_blocks_network`, `test_integration_run_selects_the_integration_folder`, `test_connection_to_an_external_address_is_blocked`, `test_resolution_of_an_external_name_is_blocked`, `test_loopback_stays_reachable` | passa |
| 01-C08 | `tests/unit/test_pytest_setup.py`: `test_coverage_report_lists_every_file_and_fails_under_threshold`, `test_coverage_passes_when_every_file_is_tested` | passa |
| 01-C09 | `tests/unit/test_repository_files.py`: `test_pre_commit_runs_lint_format_and_types`, `test_pre_commit_checks_the_commit_message`, `test_pre_commit_installs_both_hook_types`; comando `uv run pre-commit run --all-files`; a mano: commit di prova "messaggio non conforme" | passa; uscita 0; commit rifiutato dall'hook `commit-msg`, `HEAD` invariato (riprovato in questa verifica) |
| 01-C10 | `tests/unit/test_docs_site.py`: `test_site_has_home_and_installation`, `test_site_is_declared_in_english`, `test_site_does_not_publish_method_documents`, `test_site_pages_do_not_quote_requirements_or_criteria`; comando `uv run mkdocs build --strict`; lingua delle due pagine riletta | passa; uscita 0; pagine in inglese |
| 01-C11 | `tests/unit/test_packaging.py`: `test_python_files_are_found`, `test_python_file_starts_with_spdx_header` (un caso per file) | passa |
| 01-C12 | `tests/unit/test_repository_files.py`: `test_readme_declares_the_tool_unofficial`, `test_sdd_configuration_lists_the_seven_check_commands`, `test_contributing_reports_the_check_commands_verbatim`; lingua di README e CONTRIBUTING riletta | passa; in inglese |
| 01-C13 | `tests/unit/test_repository_files.py`: `test_ci_runs_on_every_push_and_pull_request`, `test_ci_runs_every_check`, `test_ci_checks_types_and_tests_on_every_supported_python`, `test_ci_has_read_only_permissions`; a mano su GitHub (T11) | passa; sulla pull request di prova n. 1 la CI è passata con undici job verdi ed è fallita sul job Lint dopo un errore messo apposta |
| 01-C14 | `tests/unit/test_repository_files.py`: `test_docs_workflow_runs_on_push_to_main_only`, `test_docs_workflow_builds_strictly_and_deploys_to_pages`, `test_docs_workflow_has_only_the_permissions_pages_needs`; a mano su GitHub (T11) | passa; dopo il push di `main` il workflow Docs è riuscito e il sito risponde all'indirizzo di Pages, home e pagina di installazione |
| 01-C15 | `tests/unit/test_repository_files.py`: `test_dependabot_updates_every_ecosystem_weekly`, `test_dependabot_commits_follow_conventional_commits`; a mano su GitHub (T11) | passa; dopo il push di `main` Dependabot ha avviato un aggiornamento per ciascuno dei tre ecosistemi |
| 01-C16 | `tests/unit/test_repository_files.py`: `test_claude_md_has_nothing_left_to_prepare_in_spec_01`; comandi della Configurazione SDD eseguiti come sono scritti | passa; tutti con uscita 0 |
| 01-C17 | `tests/unit/test_packaging.py`: `test_sdist_is_built_from_the_package_source_only`; comando `scripts/check_dist.py` | passa; uscita 0, l'sdist contiene 8 file |

## Controlli automatici

| Controllo | Esito |
|---|---|
| `uv run ruff check .` | uscita 0 |
| `uv run ruff format --check .` | uscita 0 |
| `uv run ty check` | uscita 0 |
| `uv run pytest -m "not integration"` | uscita 0, 63 test passati |
| `uv run mkdocs build --strict` | uscita 0 |
| `uv run pre-commit run --all-files` | uscita 0 |
| `uv build` e `uv run python scripts/check_dist.py dist` | uscita 0 |
| `uv run pytest -m integration` | nessun test eseguito (63 deselezionati), come previsto dalla spec |
| CI su GitHub | verde sulla pull request di prova (commit `6393e06`) e sui push di `spec_01_bootstrap` (`88aa343`) e di `main` (`1854857`, il merge della spec) |
| Workflow Docs su GitHub | riuscito al push di `main` (`1854857`) |

Il commit verificato aggiunge a `88aa343`, già passato dalla CI, solo l'esito di T11 in
`tasks.md`. Tutti i controlli di questa tabella sono stati rieseguiti in locale su quel contenuto.

## Copertura

Comando: `uv run pytest -m "not integration" --cov --cov-report=term-missing`. Soglia: totale ≥ 85 %.

| File | Istruzioni | Scoperte | Copertura |
|---|---|---|---|
| `src/pynteracta_dtm/__init__.py` | 2 | 0 | 100 % |
| `src/pynteracta_dtm/cli/__init__.py` | 12 | 0 | 100 % |
| **Totale** | 14 | 0 | **100 %** |

Soglia rispettata. `scripts/check_dist.py` non fa parte del pacchetto e non è misurato: lo
verificano la sua esecuzione qui e il job di build della CI.

## Regole non negoziabili

| Regola | Esito |
|---|---|
| Segreti mai nei log (RNF-001) | non pertinente: il pacchetto non ha log, non tratta segreti e i workflow non ne usano di propri |
| Sessione Google (RNF-002) | non pertinente: nessuna autenticazione in questa spec |
| Nulla di un ente nel repository (RNF-003) | rispettata: la ricerca di id di progetto, nomi di dataset e di campi, indirizzi e segreti trova solo l'indirizzo del marketplace in `.claude/settings.json`, l'eccezione ammessa, e il suo nome nel `CLAUDE.md`. L'sdist non contiene né l'uno né l'altro (01-C17) |
| Scritture su BigQuery chiuse (RNF-004) | non pertinente: nessun accesso a BigQuery |
| Nessuna scrittura ripetuta (RNF-005) | non pertinente |
| Tetto ai costi (RNF-006) | non pertinente: nessuna query |
| Dati personali fuori dai log (RNF-007) | non pertinente: nessun log e nessun dato |
| Anteprima limitata (RNF-008) | non pertinente: nessuna anteprima |
| Test senza rete (RNF-009) | rispettata: la guardia di `tests/conftest.py` fa fallire risoluzioni di nomi e connessioni verso host esterni; i test di integrazione hanno cartella e marker propri. `check_dist.py` scarica dipendenze ma non è un test di pytest |
| Soglie che non scendono (RNF-010) | rispettata: soglia all'85 % in `pyproject.toml`, regole di `ruff` e `ty` come in `pynteracta`. Tre soppressioni puntuali, tutte nei test: `N818` sul nome `NetworkAccessBlocked` fissato dal piano, `PLC0415` su un import dentro un test, `PLR2004` su un conteggio atteso |

## Coerenza con spec, piano e PRD

- Requisiti nuovi: nessuno, come dichiara la spec. Nessun ADR necessario.
- PRD aggiornato dal task di chiusura: RNF-003, RNF-009, RNF-010 e RNF-011 annotati come
  confermati, riga nella storia; tolta dalle questioni aperte la voce sul nome di lavoro, deciso
  dalla spec.
- `CLAUDE.md`: sezione Stack al presente, nessuna dicitura "da preparare".
- Il pacchetto non configura il logging all'importazione (RNF-011): la radice dei log resta senza
  handler dopo l'import.

Scostamenti dal piano, piccoli e non bloccanti, da conoscere:

- `pyproject.toml` dichiara `readme = "README.md"`, che la tabella del piano non elenca.
- `.gitignore` esclude anche `.uv-cache/`: la CI tiene lì la cache di `uv`, che altrimenti
  entrerebbe nel lint.
- `ci.yml` ha anche il trigger `workflow_dispatch` e produce il report di copertura in XML, come
  in `pynteracta`.
- `mkdocs.yml` abilita tre estensioni Markdown (`admonition`, `pymdownx.highlight`,
  `pymdownx.superfences`) per il riquadro di avviso della home.
- Il criterio 01-C17 e il task T13 sono stati aggiunti durante l'implementazione, con spec, piano
  e task corretti prima del codice.

Incoerenza trovata in questa verifica e risolta correggendo la spec: `pynteracta-dtm --help`
elenca anche `--install-completion` e `--show-completion`, che Typer aggiunge da sé, mentre la
spec diceva che il comando fa solo due cose e non scrive file. Il maintainer ha scelto di
ammetterle, come in `pynteracta`: spec e piano le descrivono dal commit `88aa343`, senza criteri
né codice nuovi.

## Storia della verifica

La spec è stata unita su `main` prima della chiusura, con il commit `1854857` e su conferma del
maintainer: 01-C14 e 01-C15 si possono provare solo quando `docs.yml` e `dependabot.yml` sono sul
branch predefinito. Una prima verifica, sul commit `bb2661b`, aveva trovato due problemi: T11
incompleto per questo motivo, e le due opzioni di completamento non descritte dalla spec. Il
secondo è stato risolto correggendo spec e piano (`88aa343`), il primo con il merge, il push e le
due prove su GitHub.

## Problemi trovati

Nessuno.
