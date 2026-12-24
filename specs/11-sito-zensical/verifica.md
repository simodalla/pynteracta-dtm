# Verifica 11 – Sito della documentazione con Zensical, in inglese e in italiano

Data: 2026-12-24
Commit verificato: `b26291a` (branch `spec_11_sito-zensical`)
Esito: **chiusa**. Tutti i task sono fatti, ogni criterio ha almeno un test, i controlli automatici
sono verdi, la copertura è sopra soglia e le regole non negoziabili sono rispettate. Resta la
verifica manuale del sito pubblicato, possibile solo dopo il merge e il deploy.

## Task

| Task | Stato |
|---|---|
| T01–T11, T13 | fatti, un commit ciascuno (`11-T01`…`11-T11`, `11-T13`) |
| T12 – Rilettura delle traduzioni (manuale) | fatta dal maintainer il 2026-12-24 (`ecb97c6`), esito in `tasks.md` |

## Criteri → test

La mappa è ricavata dai marker `@pytest.mark.criterio`: nessun criterio è senza test e nessun
riferimento cita un criterio inesistente. I test stanno tutti in
`tests/unit/test_docs_languages.py`.

| Criterio | Test | Esito |
|---|---|---|
| 11-C01 | `test_site_has_exactly_the_published_pages`, `test_english_site_has_no_italian_source_pages` | passa |
| 11-C02 | `test_italian_pages_are_italian`, `test_italian_pages_have_the_text_of_their_translation` | passa |
| 11-C03 | `test_italian_heading_ids_match_english`, `test_every_page_has_its_translation_and_the_site_builds` | passa |
| 11-C04 | `test_italian_api_references_stay_italian` | passa |
| 11-C05 | `test_language_selector_and_hreflang_point_to_twin_page`, `test_moved_pages_point_to_their_twin` | passa |
| 11-C06 | `test_build_fails_on_broken_english_link` | passa |
| 11-C07 | `test_build_reports_italian_source_path`, `test_rewrite_paths_points_to_source` | passa |
| 11-C08 | `test_check_passes_on_matching_pages`, `test_check_fails_on_diverging_headings` | passa |
| 11-C09 | `test_check_fails_on_diverging_code_blocks`, `test_check_accepts_translated_code_comments` | passa |
| 11-C10 | `test_check_fails_on_diverging_links`, `test_check_accepts_links_in_another_order` | passa |
| 11-C11 | `test_check_fails_on_orphan_translation`, `test_check_accepts_untranslated_page`, `test_untranslated_page_is_english_under_it` | passa |
| 11-C12 | `test_check_fails_on_missing_italian_nav_title`, `test_check_accepts_italian_nav_title_equal_to_english`, `test_nav_titles_include_sections` | passa |
| 11-C13 | `test_check_accepts_italian_readme_with_italian_site_links`, `test_check_fails_on_diverging_italian_readme`, `test_check_fails_on_italian_readme_without_english`, `test_check_accepts_english_readme_without_translation`, `test_repository_readmes_match` | passa |
| 11-C14 | `test_pre_commit_runs_the_language_check`, `test_pre_commit_hook_watches_pages_config_and_readmes` | passa (e prova a mano, sotto) |
| 11-C15 | `test_dependencies_and_site_config` | passa |
| 11-C16 | `test_workflows_build_the_site_with_the_single_command`, `test_docs_workflow_publishes_the_whole_site` | passa |
| 11-C17 | `test_serve_builds_and_serves_both_languages` | passa |
| 11-C18 | `test_published_urls_still_exist`, `test_missing_published_url_is_named` | passa |
| 11-C19 | `test_redirect_reaches_the_moved_page` | passa |
| 11-C20 | `test_build_fails_on_redirect_to_missing_page` | passa |
| 11-C21 | `test_sitemap_and_search_have_only_the_new_addresses` | passa |
| 11-C22 | `test_menu_has_the_sections_in_order` | passa |
| 11-C23 | `test_only_the_current_section_is_open` | passa |
| 11-C24 | `test_readme_links_reach_the_published_site`, `test_readmes_point_to_each_other_before_the_first_section` | passa |
| 11-C25 | `test_every_page_has_its_translation_and_the_site_builds` | passa |

### Prova a mano dell'hook (11-C14)

I test controllano la configurazione dell'hook e il comando che lancia. Il commit bloccato è stato
provato in un clone temporaneo con `pre-commit` installato:

- ancora di un titolo cambiata in `docs/usage/reading.it.md` → l'hook `docs-languages` fallisce,
  nomina pagina e titolo, e il commit non avviene;
- riga di testo aggiunta a `docs/index.it.md`, senza divergenze → l'hook passa e il commit avviene.

## Controlli automatici

| Controllo | Esito |
|---|---|
| `uv run ruff check .` | verde |
| `uv run ruff format --check .` | verde, 143 file |
| `uv run ty check` | verde |
| `uv run pytest -m "not integration"` | verde, 2843 test passati, 1 saltato |
| `uv run python scripts/docs_site.py build` | verde, 0 divergenze tra le lingue, due build riuscite |
| `uv run pre-commit run --all-files` | verde |

La suite è stata eseguita in quattro parti in parallelo, che insieme coprono tutti i file di test.
Il test saltato è quello già noto della spec 09 (due file che differiscono solo per maiuscole, che
macOS non distingue); gira su Linux, quindi nella CI.

## Copertura

Soglia della configurazione: totale ≥ 85 %. Totale: **99,18 %** (5350 istruzioni, 44 scoperte),
uguale alla spec 10. È la somma delle quattro parti; `test_pytest_setup.py`, che lancia a sua volta
`coverage`, è stato eseguito a parte e non vi contribuisce.

La spec non tocca `src/pynteracta_dtm`. `scripts/docs_site.py` è fuori dalla misura, come gli altri
script; lo provano i test di `test_docs_languages.py`.

## Regole non negoziabili

| Regola | Controllo |
|---|---|
| Nulla di un ente nel repository (RNF-003, ADR 0002) | nelle righe aggiunte dalla spec l'unico indirizzo email è `user@example.com`, l'unico id di client OAuth è quello finto `000000000000-example`, gli host sono quelli pubblici di progetto, strumenti e Google; i test sui valori finti e i test `*_isolation.py` leggono anche le pagine `.it.md` |
| Test senza rete (RNF-009) | le build girano in locale e il test dell'anteprima usa solo `127.0.0.1` |
| Soglie che non scendono (RNF-010) | copertura, lint e tipi non toccati; `mkdocs build --strict` sostituito da un comando con le due build `--strict` e il confronto delle lingue (ADR 0003); un hook in più |
| Segreti, sessione, scritture, costi, log, anteprima (RNF-001, RNF-002, RNF-004…RNF-008) | non toccate: nessuna modifica a `src/` |

## Coerenza con spec, piano e PRD

Il sito, lo script e i documenti fanno ciò che dicono spec e piano. L'ADR 0003 è accettato, RNF-011
lo riporta e la storia del PRD ha la riga della spec 11. La spec non ha requisiti nuovi.
`CLAUDE.md` e `CONTRIBUTING.md` indicano il comando unico.

Note:

- **Titoli del README senza ancore.** La spec è stata corretta durante T02, con l'approvazione del
  maintainer (`7761722`).
- **Voci API del menu.** Hanno il nome corto della pagina come testo semplice (`config`), non con lo
  stile del codice che un caso limite della spec lascia intendere. Nessun criterio lo chiede e il
  conflitto con i titoli delle guide è comunque evitato.
- **`zensical serve` toglie `site/it/`.** Riscrive `site/` con il solo sito inglese; dopo averlo
  usato si rilancia `build`. È scritto in `CONTRIBUTING.md`.

## Verifica manuale

| Voce | Esito |
|---|---|
| Rilettura delle traduzioni | fatta (T12) |
| Aspetto del sito | il maintainer ha usato l'anteprima in locale durante T12 e non ha segnalato problemi; nessun esito specifico registrato |
| Sito pubblicato: indirizzi nuovi, redirect dai vecchi, selettore di lingua | da fare dopo il merge e il deploy di `docs.yml` |

## Problemi

Nessuno.
