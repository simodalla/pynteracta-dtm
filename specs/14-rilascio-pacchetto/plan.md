# Piano 14 – Rilascio del pacchetto su PyPI e GitHub

Stato: approvato
Spec: [spec.md](spec.md)

## Panoramica

Un workflow nuovo, `release.yml`, parte dal push di un tag `v*`. Controlla il tag, richiama `ci.yml`
così com'è, prova i test con due versioni di `pynteracta`, aspetta l'approvazione e pubblica su PyPI,
poi su GitHub. Pubblica i file che la CI ha già costruito e controllato in quella stessa esecuzione.
La logica che serve al workflow sta in uno script Python con i suoi test, `scripts/release.py`, e non
in comandi scritti nel YAML. `python-semantic-release` e `git-cliff` si usano in locale, sul branch di
rilascio, con la configurazione versionata. Il codice sotto `src/` non cambia.

## Moduli e file

| File | Nuovo o modificato | Responsabilità |
|---|---|---|
| `.github/workflows/release.yml` | nuovo | Avvio dal tag, ordine dei passi, permessi, approvazione, pubblicazione. |
| `.github/workflows/ci.yml` | modificato | Aggiunge `workflow_call` agli avvii, così il rilascio riusa gli stessi job. Il resto non cambia. |
| `scripts/release.py` | nuovo | Sottocomandi `check-tag`, `min-pynteracta`, `notes`, `check-pypi`. Solo libreria standard, più `git`. |
| `scripts/docs_site.py` | modificato | Il confronto dei README riconosce come gemelli anche gli indirizzi assoluti di `README.md` e `README.it.md` su GitHub. |
| `cliff.toml` | nuovo | Forma del changelog: quattro gruppi, il resto escluso. |
| `pyproject.toml`, `uv.lock` | modificati | Gruppo `dev` con `python-semantic-release` e `git-cliff`; `[tool.semantic_release]`; `[tool.uv] cache-keys`; stato "3 - Alpha"; indirizzo `Changelog`. La dipendenza da `pynteracta` non cambia. |
| `README.md`, `README.it.md` | modificati | Sezione di installazione da PyPI, link assoluti. |
| `docs/getting-started/installation.md` e `.it.md` | modificati | Installazione per nome, extra, passaggio da git, versione precisa su un server. |
| `docs/index.md` e `.it.md` | modificati | Frase sull'installazione, se serve dopo la modifica della guida. |
| `CONTRIBUTING.md` | modificato | Sezione "Releasing". |
| `SECURITY.md` | nuovo | Segnalazione privata e versioni corrette. |
| `.github/dependabot.yml` | modificato | Solo il commento che rimanda gli strumenti di rilascio a una spec futura. |
| `tests/unit/test_release_script.py` | nuovo | Test di `scripts/release.py`, con repository git temporanei e PyPI simulato. |
| `tests/unit/test_release_config.py` | nuovo | Calcolo della versione e changelog, lanciando gli strumenti veri su repository temporanei. |
| `tests/unit/test_release_workflow.py` | nuovo | Avvio, dipendenze, permessi e passi di `release.yml`. |
| `tests/unit/test_packaging.py`, `test_repository_files.py`, `test_docs_site.py`, `test_docs_languages.py` | modificati | Metadati, documenti, guida e confronto dei README. |

`CHANGELOG.md` non nasce in questa spec: lo genera il primo rilascio.

## Modello dati e migrazioni

Nessuna modifica.

## Flussi

### Workflow di rilascio

```text
push del tag v*
  └─ tag      check-tag: versione, main, changelog
       ├─ ci      ci.yml richiamato: lint, tipi, test 3.12–3.15, sito, build + check_dist ─► artefatto "dist"
       └─ compat  test con pynteracta minima | ultima (Python 3.12)
            └─ pypi    ambiente "pypi": attende l'approvazione; scarica "dist"; carica su PyPI
                 └─ github-release   scarica "dist"; check-pypi; notes; crea la release
```

- **`tag`**: `actions/checkout` con tutta la storia, poi `check-tag "$GITHUB_REF_NAME"`. Il nome del tag
  passa da una variabile d'ambiente, mai interpolato nel comando.
- **`ci`**: `uses: ./.github/workflows/ci.yml`. L'artefatto `dist` del job di build resta disponibile ai
  job successivi della stessa esecuzione: non c'è una seconda build.
- **`compat`**: `uv sync --frozen`, poi `uv pip install` di `pynteracta[google]` alla versione minima
  (`min-pynteracta`) o all'ultima, stampa della versione installata e
  `uv run --no-sync pytest -m "not integration"`. Il lock non si tocca. I due giri sono una matrice con
  `fail-fast: false`.
- **`pypi`**: `needs: [ci, compat]`, `environment: pypi`, solo `id-token: write`. Non fa il checkout:
  scarica `dist` e usa `pypa/gh-action-pypi-publish`, con `skip-existing` attivo solo quando
  `github.run_attempt` è maggiore di 1.
- **`github-release`**: `needs: pypi`, `contents: write`. `check-pypi` confronta gli SHA-256 dei file con
  quelli che PyPI dichiara per la versione; `notes` scrive la sezione del changelog;
  `softprops/action-gh-release` crea la release o completa quella esistente, con
  `fail_on_unmatched_files`.

Le esecuzioni dello stesso tag non si sovrappongono (`concurrency` per tag, senza cancellare quella in
corso).

### `scripts/release.py`

| Comando | Fa | Errore, con uscita 1 |
|---|---|---|
| `check-tag <tag>` | Legge `__version__` dal sorgente, confronta con il tag, controlla che `HEAD` sia antenato di `origin/main` e che il changelog abbia la sezione. Riporta tutti i problemi insieme. | `tag v0.3.0 does not match version 0.2.0`, `commit … is not on main`, `CHANGELOG.md has no section for 0.2.0` |
| `min-pynteracta` | Stampa la minima dichiarata in `pyproject.toml`. | Requisito assente o senza `>=`. |
| `notes <versione>` | Stampa la sezione di quella versione, senza il titolo. | Sezione assente. |
| `check-pypi <versione> <cartella>` | Legge il JSON pubblico di PyPI per quella versione e confronta nomi e SHA-256 con i file locali. È una lettura: si ripete per al più 2 minuti, perché un caricamento può comparire in ritardo. | File mancanti o diversi. |

### Preparazione di un rilascio, in locale

```text
main aggiornato ─ semantic-release --noop version --print            → X.Y.Z (uguale all'attuale = nulla da rilasciare)
git switch -c release_X_Y_Z
semantic-release version --no-commit --no-tag --no-changelog --no-push --no-vcs-release --skip-build
git-cliff --tag vX.Y.Z -o CHANGELOG.md
commit "chore: rilascio X.Y.Z" ─ push del branch, CI ─ merge --no-ff su main ─ push di main
tag annotato vX.Y.Z sul merge ─ push del tag
```

Una patch su richiesta aggiunge `--patch` ai due comandi. Per la 0.2.0 il secondo comando si salta e il
numero si scrive a mano. Se dopo il calcolo entrano altri commit su `main`, si ricomincia dal calcolo.

### Dopo un guasto

"Re-run failed jobs" su GitHub. I job riusciti non ripartono, quindi `dist` è quello di prima; dal secondo
tentativo PyPI accetta i file già presenti e carica quelli che mancano. Se qualcuno rilancia tutto, la
build rifà file identici, e `check-pypi` ferma la release se non lo fossero.

## Interfaccia

Nessun cambiamento alla CLI. I messaggi di `scripts/release.py` sono in inglese, come quelli degli altri
script. L'approvazione avviene nella pagina dell'esecuzione su GitHub.

La sezione "Releasing" di `CONTRIBUTING.md` comprende:

1. la preparazione iniziale: publisher su PyPI con repository, workflow `release.yml` e ambiente
   `pypi`; ambiente `pypi` su GitHub con approvatore e soli tag `v*`; segnalazioni private di sicurezza,
   oggi spente;
2. il rilascio, passo per passo, con il caso della 0.2.0;
3. la ripresa dopo un guasto e il ritiro di una versione (yank);
4. che cosa controllare dopo: installazione pulita e pagina della release.

## Configurazione

Nessuna variabile d'ambiente nuova per lo strumento.

- `[tool.semantic_release]`: `version_variables` su `src/pynteracta_dtm/__init__.py`, `tag_format`
  `v{version}`, parser `conventional`, `major_on_zero = false`, `allow_zero_version = true`; branch ammessi
  `main` e `release_.*`.
- `cliff.toml`: gruppi "Breaking changes", "Features", "Fixes", "Performance", in quest'ordine; ogni altro
  tipo è escluso. Un commit incompatibile entra nel primo gruppo qualunque sia il tipo.
- `[tool.uv] cache-keys`: `pyproject.toml` e `__init__.py`, così l'ambiente locale si aggiorna quando
  cambia il numero e il test 01-C01 non vede quello vecchio.

## Sicurezza e dati personali

- **RNF-001.** Nessun segreto nel repository o in GitHub. `id-token: write` sta solo in `pypi`,
  `contents: write` solo in `github-release`; il predefinito del workflow è `contents: read`.
- **Codice di terzi nei due job con permessi.** Le azioni di PyPI e della release sono fissate al commit,
  con la versione in un commento; Dependabot le aggiorna. Il job `pypi` non esegue codice del repository.
- **RNF-003.** Il contenuto dell'sdist resta quello di 01-C17, controllato da `check_dist.py`. `SECURITY.md`
  rimanda alla segnalazione privata di GitHub, senza indirizzi di posta.
- **RNF-005 e RNF-014.** Nessuna pubblicazione si ritenta da sola: si ripete solo la lettura di
  `check-pypi`.
- **RNF-009.** I test non usano la rete: git su cartelle temporanee, PyPI simulato.
- **RNF-010.** Soglie e controlli non cambiano.

## Test di caratterizzazione

| Codice esistente | Comportamento da fissare | Test previsto |
|---|---|---|
| `ci.yml` | Avvii, comandi, matrici e permessi | Già coperti dai test 01-C13. |
| `docs_site.py`, confronto dei README | Link relativi fra i due README e link al sito | Già coperti dai test 11-C13, che restano invariati. |

## Strategia di test

| Criterio | Test previsto | Tipo |
|---|---|---|
| 14-C01 | `release.yml` ha come solo avvio il push di tag `v*`, senza branch né pull request. | unitario; manuale al primo rilascio |
| 14-C02 | `check-tag` su repository temporanei: tag giusto, numero diverso, commit fuori da `main`, tutti e due. Tutti gli altri job dipendono da `tag`. | unitario |
| 14-C03 | `release.yml` richiama `ci.yml`, che ammette `workflow_call`; `pypi` dipende da `ci`. I comandi della CI li fissano i test 01-C13. | unitario |
| 14-C04 | `min-pynteracta` dà la minima dei metadati; `compat` ha i due giri, stampa la versione e usa `--no-sync`; `pypi` dipende da `compat`. | unitario |
| 14-C05 | `pypi` usa l'ambiente `pypi`; solo `pypi` e `github-release` pubblicano, e il secondo dipende dal primo. | unitario; manuale per le impostazioni di GitHub |
| 14-C06 | In `release.yml` non c'è nessuna build; i due job scaricano `dist`; in `ci.yml` `check_dist.py` precede il caricamento dell'artefatto. `check-pypi` accetta file uguali e rifiuta file mancanti o diversi. | unitario; manuale al primo rilascio |
| 14-C07 | `github-release` dipende da `pypi`, allega wheel e sdist e usa le note di `notes`; `notes` estrae la sola sezione chiesta, anche la prima e l'ultima. | unitario; manuale al primo rilascio |
| 14-C08 | `skip-existing` è attivo solo dal secondo tentativo; nessun passo di pubblicazione ha ripetizioni. | unitario; manuale se capita |
| 14-C09 | Permessi per job; nessun `password`, `user` o `secrets.` nei workflow; le due azioni sono fissate a un commit. | unitario |
| 14-C10 | `git-cliff` su un repository temporaneo con ogni tipo di commit: restano solo i quattro gruppi, con i titoli attesi. `check-tag` fallisce se manca la sezione. | unitario |
| 14-C11 | `semantic-release` su repository temporanei con tag `v0.2.0`: `feat` e incompatibilità danno 0.3.0, `fix` e `perf` 0.2.1, gli altri tipi 0.2.0, cioè nulla di nuovo. | unitario |
| 14-C12 | Metadati installati: `pynteracta[google]>=0.21.0` senza `<`, stato Alpha, indirizzo `Changelog`. | unitario |
| 14-C13 | Ogni link di `README.md` è assoluto; il README cita `uv tool install pynteracta-dtm`. Il confronto dei README accetta gli indirizzi assoluti. | unitario |
| 14-C14 | Le due guide contengono i comandi richiesti; nessuna dice che manca da PyPI. La parità delle lingue la controlla `docs_site.py check`. | unitario |
| 14-C15 | `CONTRIBUTING.md` contiene le quattro parti e i comandi; `SECURITY.md` rimanda alla segnalazione privata e alla minore più recente. | unitario |
| 14-C16 | Installazione da PyPI in un ambiente pulito. | manuale, dopo il primo rilascio |

## Scelte tecniche

| Scelta | Alternative scartate | Motivo |
|---|---|---|
| Richiamare `ci.yml` dal rilascio. | Copiare i job; aspettare la CI del tag. | Un solo elenco di controlli. PyPI non accetta un workflow richiamato come publisher, quindi il job `pypi` sta in `release.yml`. |
| Pubblicare l'artefatto `dist` della CI. | Una build propria del rilascio. | È già passato da `check_dist.py`, e la build resta una. |
| `skip-existing` solo dal secondo tentativo. | Sempre attivo; mai, con nuova patch. | Al primo tentativo un file già presente è un errore vero e deve fermare tutto; al rilancio serve per completare. |
| `check-pypi` prima della release di GitHub. | Fidarsi di `skip-existing`. | `skip-existing` guarda il nome, non il contenuto: il confronto dimostra che le due destinazioni hanno gli stessi file. |
| Azioni di pubblicazione fissate al commit. | Solo la versione maggiore, come le altre azioni e `pynteracta`. | Girano con permessi di pubblicazione: un tag spostato da terzi non deve cambiare ciò che eseguiamo. |
| `semantic-release` solo per numero e sorgente. | Lasciargli commit, tag e release, come `pynteracta` per i primi due. | Numero e changelog stanno in un solo commit con un messaggio che l'hook accetta, e il tag va sul merge. |
| Logica in uno script Python. | Comandi nel YAML. | Si prova con `pytest`, senza GitHub. |
| `compat` solo su Python 3.12. | Tutta la matrice. | Le versioni di Python le prova già la CI; qui cambia solo `pynteracta`. |

## Rischi

- Il primo rilascio è anche la prima prova del workflow → i test ne controllano la struttura; prima di
  PyPI un guasto costa solo un numero.
- Il push del tag avvia anche la CI normale, oltre a quella richiamata → qualche minuto in più, nessun
  effetto sulla pubblicazione; i due gruppi di `concurrency` sono distinti.
- L'approvazione o il rilancio arrivano troppo tardi e l'artefatto è scaduto (30 giorni) → si rilascia
  con il numero successivo; lo dice `CONTRIBUTING.md`.
- Una versione nuova di `semantic-release` o `git-cliff` cambia il risultato → i test lanciano gli
  strumenti veri con le versioni del lock.
- `semantic-release` fallisce se il repository non ha un remoto `origin` → i repository dei test ne hanno
  uno finto.
- Il changelog della 0.2.0 è lungo (circa 120 voci, quasi tutte con l'id del task) → scelta della spec; il
  maintainer lo rilegge sul branch di rilascio.
