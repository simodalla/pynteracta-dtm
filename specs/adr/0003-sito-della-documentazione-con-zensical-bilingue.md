# 0003 – Sito della documentazione con Zensical, in inglese e in italiano

Data: 2026-12-21
Stato: accettato

## Contesto

Il sito pubblico della documentazione è costruito da `docs/` con MkDocs e il tema Material
(`mkdocs-material`, con `mkdocstrings` per il riferimento API), in sola lingua inglese, e
pubblicato su GitHub Pages a ogni push su `main`. `uv run mkdocs build --strict` gira nel job
`docs` di `ci.yml`, in `docs.yml` e tra i controlli di verifica aggiuntivi della Configurazione
SDD. Le "Deroghe al metodo" del `CLAUDE.md` fissano l'inglese come lingua della documentazione
pubblicata (`README.md` e `docs/`). Il PRD non dice nulla del sito, salvo RNF-011: stesso stack e
stesse convenzioni di `pynteracta`.

Il sito ha 19 pagine: la home, 9 guide sciolte alla radice (`/installation/`, `/configuration/`,
`/authentication/`, `/catalog/`, `/reading/`, `/tasks/`, `/views/`, `/tables/`, `/exports/`) e 9
pagine del riferimento API sotto `/api/`, ciascuna con un breve testo introduttivo e le direttive
di mkdocstrings. I docstring sono in italiano, come il resto del codice. Il `README.md` rimanda
alle guide con i loro URL pubblici.

Material for MkDocs arriva a fine vita il 2027-05-05. In `pynteracta` il passaggio a Zensical è
già fatto e chiuso (ADR 0009 e 0010 di quel repository, spec 22):

- due build da un solo `mkdocs.yml`: l'inglese alla radice, l'italiano sotto `/it/`, con le pagine
  `pagina.it.md` accanto alle originali e i titoli italiani della navigazione in `extra.i18n.it`;
- uno script `scripts/docs_site.py` (`check`, `build`, `serve`) che confronta le due lingue
  (titoli e ancore, blocchi di codice, link), assembla la cartella italiana e lancia
  `zensical build --strict` per ciascuna;
- partial sovrascritti in `overrides/` perché il selettore di lingua e gli `hreflang` portino
  alla stessa pagina nell'altra lingua;
- variante `modern` senza tab, pagine raggruppate in sezioni e redirect dai vecchi URL;
- Zensical bloccato alla versione minore, oggi la 0.1.7.

Gli utenti dello strumento sono in maggioranza operatori di enti italiani: il maintainer vuole la
parte descrittiva della documentazione anche in italiano, con i termini tecnici in inglese.

## Decisione

1. **Zensical sostituisce MkDocs e Material for MkDocs** per costruire il sito, in CI, nella
   pubblicazione e tra i controlli di verifica. MkDocs e il tema Material escono dalle
   dipendenze di sviluppo; mkdocstrings e autorefs restano, nella forma che Zensical supporta.
   Zensical è bloccato alla versione minore (`zensical ~= 0.1.7`): passare a una minore nuova è
   un cambiamento deliberato, con le correzioni nello stesso branch.
2. **Il sito è bilingue, con l'impostazione di `pynteracta`.** L'inglese sta alla radice e
   l'italiano sotto `/it/`. Valgono le regole dell'ADR 0009 di `pynteracta`:
   - le pagine italiane sono file `pagina.it.md` accanto agli originali, e i titoli italiani
     mantengono l'ancora inglese con `{ #id }`;
   - `mkdocs.yml` è l'unica fonte della navigazione e delle impostazioni, con i titoli italiani
     della navigazione e la descrizione italiana in `extra.i18n.it`;
   - uno script sotto `scripts/`, ripreso da quello di `pynteracta` con i suoi test, ricava la
     configurazione italiana, confronta le lingue e lancia le due build; un solo comando fa
     tutto e prende il posto di `uv run mkdocs build --strict`;
   - il selettore di lingua e gli `hreflang` portano alla stessa pagina nell'altra lingua, con
     partial sovrascritti in `overrides/`.
3. **Si traduce tutta la parte descrittiva.** Tutte le pagine di `docs/`, home e guide comprese,
   e il testo introduttivo delle pagine del riferimento API hanno la versione italiana. Il
   riferimento generato dai docstring è uguale nelle due lingue, perché i docstring sono già in
   italiano. Anche il `README.md` ha la sua traduzione, `README.it.md`, con un rimando reciproco
   in testa ai due file. Restano in inglese i termini tecnici, i nomi di comandi, opzioni, chiavi
   di configurazione, classi e funzioni, l'output della CLI e i blocchi di codice. Restano solo
   in inglese l'interfaccia della CLI e `CONTRIBUTING.md`.
4. **I controlli non si allentano.** Le due build girano con `--strict`, con link e ancore
   controllati. Il confronto tra pagine inglesi e italiane è bloccante: una pagina tradotta che
   diverge dall'inglese, una voce della navigazione senza titolo italiano o una traduzione senza
   la pagina inglese fanno fallire il controllo. Gira anche come hook di `pre-commit`.
5. **Variante `modern`, senza tab, con le pagine in sezioni.** Come l'ADR 0010 di `pynteracta`:
   le guide sciolte si spostano in sezioni (per iniziare: installazione, configurazione,
   autenticazione; uso: catalogo, lettura, task, viste, tabelle, esportazioni), con la loro
   traduzione, e il loro URL segue la sezione. La home resta alla radice e il riferimento API
   resta sotto `/api/`. La composizione esatta delle sezioni la fissa la spec.
6. **Nessun indirizzo pubblicato si rompe.** Una pagina spostata lascia al vecchio indirizzo un
   redirect alla nuova pagina, nella stessa lingua e con la stessa ancora. La regola vale anche
   per gli spostamenti futuri; un elenco degli URL pubblicati, da cui non si toglie nulla, lo
   rende controllabile.
7. **Una sola spec, la 11, fa il passaggio** (configurazione, script e test, override,
   spostamenti e redirect, traduzioni, workflow, documenti). Finché la spec non è chiusa, MkDocs
   resta lo strumento del sito e `uv run mkdocs build --strict` il controllo di verifica.

## Alternative considerate

- **Restare con Material for MkDocs**: scartata. Dopo il 2027-05-05 il sito pubblico
  dipenderebbe da uno strumento senza aggiornamenti di sicurezza, e RNF-011 chiede le stesse
  convenzioni di `pynteracta`, che è già passato.
- **Zensical con il solo inglese**: scartata dal maintainer il 2026-12-21. È il passaggio più
  semplice, ma lascia fuori la lingua di chi usa lo strumento.
- **Sito solo in italiano**, come quello di `ucrls_deployer` (`zensical.toml` nativo, una
  lingua): scartata. Il pacchetto è pubblico, la documentazione pubblicata in inglese esiste già
  e i suoi URL sono citati.
- **Configurazione nativa `zensical.toml`, o due file scritti a mano**: scartata. Lo script di
  `pynteracta` legge `mkdocs.yml`; con due file la navigazione andrebbe tenuta allineata in due
  posti, cosa già scartata in `pynteracta`.
- **Variante `classic` agli URL di oggi**: scartata dal maintainer il 2026-12-21, a favore
  dell'aspetto predefinito di Zensical e dello stesso impianto di `pynteracta`.
- **Variante `modern` con le pagine dove sono oggi**: scartata dal maintainer il 2026-12-21.
  Nove guide sciolte in un unico menu non mostrano la differenza tra il primo avvio e l'uso.
- **Tradurre solo le guide, lasciando in inglese il riferimento API e il README**: scartata dal
  maintainer il 2026-12-21. Le introduzioni API sono brevi e il README è la prima pagina che si
  legge del progetto.
- **Confronto delle lingue solo come avviso**: scartato, come in `pynteracta`: un controllo che
  nessuno è tenuto a guardare lascia divergere le traduzioni.

## Conseguenze

- **`specs/prd.md`:** RNF-011 è precisato: le convenzioni comuni con `pynteracta` comprendono il
  sito della documentazione, costruito da Zensical, in inglese e in italiano, con i controlli di
  questo ADR. C'è una riga nella storia del documento.
- **`CLAUDE.md`:** lo stack dice che Zensical sostituirà `mkdocs-material` con la spec 11, e la
  sezione "Lingua" e la deroga sulla lingua della documentazione pubblicata dicono che le pagine
  di `docs/` e il README hanno anche la versione italiana dalla spec 11. Il controllo di verifica
  aggiuntivo e la voce della checklist sulle pagine di `docs/` li aggiorna la spec alla chiusura.
- **Nella spec 11:**
  - `pyproject.toml` e `uv.lock`, `.gitignore`, `.pre-commit-config.yaml`;
  - `mkdocs.yml` con variante, `custom_dir`, `extra.alternate`, `extra.i18n.it`,
    `exclude_docs`, redirect e navigazione in sezioni;
  - `scripts/docs_site.py` con i suoi test, e `overrides/`;
  - le pagine spostate e tutte le traduzioni `.it.md`, `README.it.md`;
  - lo step del sito in `ci.yml` e in `docs.yml`;
  - `CONTRIBUTING.md` e i link del `README.md` verso le nuove pagine.
- **Più facile:** il sito non dipende da strumenti a fine vita, ha la stessa impostazione di
  quello di `pynteracta` e si legge nella lingua di chi usa lo strumento; il confronto delle
  lingue è un controllo, non una verifica a mano.
- **Più difficile:** ogni cambiamento della documentazione si scrive in due lingue, e una spec
  che tocca `docs/` aggiorna anche le traduzioni. Il sito dipende da uno script e da partial del
  tema propri del progetto, da riallineare a ogni minore di Zensical e a ogni correzione dello
  stesso script in `pynteracta`.
