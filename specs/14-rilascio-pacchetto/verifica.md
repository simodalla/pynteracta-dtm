# Verifica 14 – Rilascio del pacchetto su PyPI e GitHub

Data: 2026-12-28
Commit verificato: `b6d3261` (branch `spec_14_rilascio-pacchetto`)
Esito: **chiusa, con un debito dichiarato dalla spec**: il primo rilascio (T11), possibile solo dopo
il merge. Tutto il resto è fatto: i controlli automatici sono verdi, la copertura è sopra soglia e le
regole non negoziabili sono rispettate. Il workflow di rilascio non è mai girato su GitHub.

## Task

| Task | Stato |
|---|---|
| T01–T09, T12 | fatti, un commit ciascuno (`14-T01`…`14-T09`, `14-T12`) |
| T10 – Preparazione di PyPI e GitHub (manuale) | fatta dal maintainer il 2026-12-28, esito in `tasks.md` |
| T11 – Primo rilascio, 0.2.0 (manuale) | **da fare dopo il merge**: è il debito di questa verifica |

La spec mette il primo rilascio fuori ambito ("segue la chiusura della spec") e chiede di riportarne
le prove come debito: per questo si chiude con T11 aperto, come la spec 11 con il sito pubblicato.

## Criteri → test

La mappa è ricavata dai marker `@pytest.mark.criterio`: nessun riferimento cita un criterio
inesistente e solo 14-C16 è senza test, come dichiara la spec. I test stanno in `tests/unit/`. Quelli
sul workflow leggono il file YAML: "sul campo con T11" vuol dire che il comportamento vero su GitHub e
PyPI resta da osservare.

| Criterio | Test | Esito |
|---|---|---|
| 14-C01 | `test_release_workflow.py`: `test_only_the_push_of_a_version_tag_starts_a_release`, `test_runs_of_the_same_tag_never_overlap` | passa; sul campo con T11 |
| 14-C02 | `test_release_script.py`: `test_check_tag_accepts_the_released_version_on_main`, `test_check_tag_accepts_a_commit_that_main_has_already_passed`, `test_check_tag_rejects_a_tag_that_is_not_the_version`, `test_check_tag_rejects_a_commit_outside_main`, `test_check_tag_does_not_mistake_a_git_failure_for_a_commit_outside_main`, `test_check_tag_reports_every_problem_at_once`<br>`test_release_workflow.py`: `test_the_tag_is_checked_before_anything_else`, `test_no_command_contains_a_value_chosen_by_who_pushes` | passa |
| 14-C03 | `test_release_workflow.py`: `test_a_release_runs_the_same_checks_as_the_ci`, `test_checks_can_only_read`, `test_nothing_is_published_before_checks_and_approval` | passa |
| 14-C04 | `test_release_script.py`: `test_min_pynteracta_is_the_minimum_of_the_metadata`, `test_min_pynteracta_fails_without_a_declared_minimum`<br>`test_release_workflow.py`: `test_the_tests_run_with_the_oldest_and_the_newest_pynteracta`, `test_checks_can_only_read`, `test_nothing_is_published_before_checks_and_approval` | passa |
| 14-C05 | `test_release_workflow.py`: `test_nothing_is_published_before_checks_and_approval`, `test_the_github_release_comes_after_pypi` | passa; sul campo con T11 |
| 14-C06 | `test_release_script.py`: `test_check_pypi_accepts_the_same_files`, `test_check_pypi_waits_for_files_that_appear_late`, `test_check_pypi_rejects_different_contents_at_once`, `test_check_pypi_gives_up_on_a_missing_file`, `test_check_pypi_rejects_an_unexpected_file_on_pypi`, `test_check_pypi_fails_on_an_empty_folder`<br>`test_release_workflow.py`: `test_what_is_published_is_what_the_ci_built_and_checked`, `test_the_github_release_has_the_files_of_pypi_and_the_notes` | passa; sul campo con T11 |
| 14-C07 | `test_release_script.py`: `test_notes_are_the_section_of_that_version_only`, `test_notes_fail_for_a_version_the_changelog_does_not_have`<br>`test_release_workflow.py`: `test_the_github_release_comes_after_pypi`, `test_the_github_release_has_the_files_of_pypi_and_the_notes` | passa; sul campo con T11 |
| 14-C08 | `test_release_workflow.py`: `test_files_already_on_pypi_are_accepted_only_when_a_person_reruns`, `test_publishing_never_retries_by_itself` | passa |
| 14-C09 | `test_release_workflow.py`: `test_checks_can_only_read`, `test_each_publishing_job_has_only_its_own_permission`, `test_no_workflow_uses_a_stored_credential`, `test_publishing_actions_are_pinned_to_a_commit` | passa; sul campo con T11 |
| 14-C10 | `test_release_config.py`: `test_changelog_keeps_only_what_users_need`, `test_changelog_has_a_section_for_a_patch_without_visible_changes`, `test_changelog_passes_the_whitespace_hooks`<br>`test_release_script.py`: `test_check_tag_rejects_a_version_without_changelog` | passa |
| 14-C11 | `test_release_config.py`: `test_next_version_comes_from_the_commits`, `test_version_is_written_on_a_release_branch_without_commit_or_tag` | passa |
| 14-C12 | `test_packaging.py`: `test_pynteracta_is_required_with_google_a_minimum_and_no_upper_bound`, `test_metadata_declare_alpha_status_and_the_changelog` | passa |
| 14-C13 | `test_docs_languages.py`: `test_check_accepts_readmes_that_link_each_other_with_absolute_addresses`, `test_check_rejects_a_wrong_absolute_link_to_the_other_readme`<br>`test_repository_files.py`: `test_readme_has_no_relative_links`, `test_readme_shows_how_to_install_from_pypi` | passa |
| 14-C14 | `test_docs_site.py`: `test_installation_guide_has_the_command`, `test_installation_guide_is_translated`, `test_installation_guide_goes_back_to_the_previous_version`, `test_installation_guide_no_longer_installs_from_git` | passa |
| 14-C15 | `test_repository_files.py`: `test_contributing_describes_each_part_of_a_release`, `test_security_policy_is_private_and_covers_the_latest_minor` | passa |
| 14-C16 | nessuno: installazione da PyPI in un ambiente pulito | **da fare con T11** |

## Controlli automatici

| Controllo | Esito |
|---|---|
| `uv run ruff check .` | verde |
| `uv run ruff format --check .` | verde, 156 file |
| `uv run ty check` | verde |
| `uv run pytest -m "not integration"` | verde, 3667 test passati, 1 saltato, quelli di integrazione esclusi; lanciato in 8 gruppi paralleli |
| `uv run python scripts/docs_site.py build` | verde, 0 divergenze tra le lingue, due build riuscite |
| `uv run pre-commit run --all-files` | verde |
| `uv build` e `scripts/check_dist.py` (non richiesto dalla configurazione) | verde |
| `actionlint` sui workflow (non richiesto dalla configurazione) | nessun rilievo |

## Copertura

Soglia della configurazione: totale ≥ 85 %. Totale: **99,23 %** (5723 istruzioni, 44 scoperte), con i
gruppi riuniti. La spec non tocca `src/`.

Gli script non rientrano nella copertura del progetto. Misurato a parte con i suoi test,
`scripts/release.py` è al 90 %; righe scoperte: 58 (sorgente senza `__version__`), 110–120 (lettura
vera di PyPI, provata a mano dal vivo durante T04 con una versione di `pynteracta` e con una
inesistente) e 210 (avvio come comando).

## Regole non negoziabili

| Regola | Controllo |
|---|---|
| Segreti mai nei log (RNF-001) | nessun `secrets.`, token o password nei workflow (test di 14-C09); nessun segreto nell'ambiente `pypi` né nel repository, letto con l'API di GitHub; `id-token: write` solo in `pypi`, `contents: write` solo in `github-release` |
| Sessione Google (RNF-002) | non toccata |
| Nulla di un ente nel repository (RNF-003, ADR 0002) | nel diff gli unici indirizzi di posta sono `test@example.org` dei repository di prova; `SECURITY.md` rimanda a GitHub; rilette le voci del changelog che la 0.2.0 pubblicherebbe: nessun nome o dato di un ente |
| Scritture su BigQuery, tentativi, tetto ai costi, dati personali, anteprima (RNF-004–RNF-008) | non toccati: `src/` è invariato. Anche il rilascio non ritenta scritture: si ripete solo la lettura di PyPI |
| Test senza rete (RNF-009) | git in cartelle temporanee, PyPI simulato |
| Soglie che non scendono (RNF-010) | soglia, regole di lint e tipi e `pre-commit` invariati; `ci.yml` ha in più solo `workflow_call` |

## Coerenza con spec, piano e PRD

Il risultato è quello descritto da spec, piano e ADR 0004. RNF-013 e RNF-014 sono nel PRD, confermati,
con la riga nella storia; Stack e Lingua del `CLAUDE.md` sono allineati. `pynteracta` resta usata dalla
sola interfaccia pubblica, con la stessa dipendenza di prima (RNF-012).

Note, nessuna bloccante:

- **Gruppi di `concurrency`**: quelli del rilascio, della CI richiamata e della CI normale sullo stesso
  tag sono distinti, quindi non si bloccano né si annullano a vicenda.
- **Changelog senza novità visibili**: `git-cliff` avrebbe omesso la sezione di una patch di sola
  manutenzione e `check-tag` l'avrebbe rifiutata. Ora la sezione c'è e lo dice; il PRD lo riporta.
- **Prova della procedura** (T09): seguita su una copia con un `origin` finto per 0.2.0, 0.3.0 e una
  patch su richiesta. Ha fatto emergere una riga vuota in fondo al changelog, che gli hook
  rifiutavano: corretta.
- **Criterio 11-C24**: il suo test chiedeva il rimando relativo fra i due README; ora chiede
  l'indirizzo assoluto, che funziona anche su PyPI. Il criterio non cambia.
- **Azioni non fissate al commit**: solo le due che pubblicano lo sono, come dice il piano. `zizmor` lo
  segnala per le altre, che girano senza permessi di pubblicazione; una scarica anche i file da
  pubblicare (`actions/download-artifact`, di GitHub).
- **`docs/index.md`** non è cambiato: il piano lo prevedeva solo se necessario.

## Verifica manuale

| Voce | Esito |
|---|---|
| 14-C05, impostazioni di GitHub | a posto il 2026-12-28 (T10): approvatore obbligatorio, nessuno scavalcamento, soli tag `v*` |
| 14-C09, publisher su PyPI | registrato, confermato dal maintainer; non leggibile da fuori, lo proverà T11 |
| 14-C08, recupero dopo un guasto | non provocabile; si osserva se e quando serve |
| 14-C16 e parte sul campo di 14-C01, 14-C05, 14-C06, 14-C07 e 14-C09 | **debito**: da fare con T11, dopo il merge |

T11 va fatto subito dopo il push di `main`: da quel momento il sito propone un'installazione da PyPI
che funziona solo a rilascio avvenuto. L'esito si annota in `tasks.md`.

## Problemi

Nessuno.

## Dopo il merge

2026-12-28: T11 è fatto e il debito è chiuso. La 0.2.0 è su PyPI e nella release di GitHub; 14-C16 e la
parte sul campo di 14-C01, 14-C05, 14-C06, 14-C07 e 14-C09 sono superate, publisher di PyPI compreso.
L'esito è in `tasks.md`. Resta da osservare, se capita, solo il recupero dopo un guasto (14-C08).
