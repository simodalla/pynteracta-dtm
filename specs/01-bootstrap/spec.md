# 01 – Bootstrap

Stato: approvata
Branch: `spec_01_bootstrap`
Requisiti del PRD: RNF-003, RNF-009, RNF-010, RNF-011
Dipende da: nessuna

## Scopo

Dare al progetto l'ossatura su cui poggiano tutte le spec successive: un pacchetto installabile con
un comando che risponde, i controlli di qualità che il metodo considera bloccanti, la misura della
copertura, il modo di legare un test a un criterio, il sito di documentazione e la CI. Alla fine
ogni comando elencato nella Configurazione SDD del `CLAUDE.md` esiste e si può eseguire, e la spec
02 può cominciare a scrivere test e codice senza preparare altro.

## Comportamento attuale

Nessuno: il repository contiene solo i documenti del metodo (PRD, `CLAUDE.md`, configurazione del
plugin). Non c'è codice, non c'è un pacchetto, nessuno dei comandi della Configurazione SDD è
eseguibile, e il repository non ha un remoto.

## Comportamento

**Chi installa lo strumento.** Installato il pacchetto `pynteracta-dtm`, è disponibile il comando
`pynteracta-dtm`. Il comando sa fare due cose: dire la propria versione (`--version`) e mostrare
l'aiuto (`--help`, o nessun argomento). L'aiuto e i messaggi sono in inglese. Qualunque altro
comando o opzione è rifiutato con un messaggio di errore e un codice di uscita diverso da zero.

Fanno eccezione le due opzioni di completamento della shell che la libreria della CLI aggiunge da
sé a ogni comando, `--install-completion` e `--show-completion`, presenti anche in `pynteracta`:
compaiono nell'aiuto e restano come la libreria le fornisce. La prima, e solo quando l'utente la
chiede, scrive lo script di completamento nella configurazione della propria shell. A parte
questo, lo strumento non legge configurazione, non apre connessioni e non scrive file.

**Chi contribuisce.** Clonato il repository, un solo comando di `uv` prepara l'ambiente. Da lì:

- i quattro controlli bloccanti (lint, formato, tipi, test) si lanciano con i comandi della
  Configurazione SDD e passano;
- i test del giro normale non usano la rete: un test che prova a raggiungere un host esterno
  fallisce, invece di passare o fallire secondo la connessione di chi lo lancia;
- i test di integrazione hanno una cartella e un marker propri e restano fuori dal giro normale;
  in questa spec la cartella nasce senza test veri;
- un test dichiara il criterio che dimostra con il marker `criterio`, e un marker scritto male
  fa fallire la raccolta invece di essere ignorato;
- la copertura si misura con un comando che stampa il totale e il dettaglio per file, e che
  fallisce sotto l'85 %;
- `pre-commit` esegue gli stessi controlli di lint, formato e tipi prima del commit e rifiuta un
  messaggio di commit che non segue Conventional Commits;
- il sito di documentazione si costruisce in locale in modalità rigorosa.

Come si fa tutto questo è scritto in `CONTRIBUTING.md`. Il `README.md`, in inglese, dice cos'è lo
strumento, che non è ufficiale e come si installa.

**Chi legge la documentazione.** Il sito è in inglese e nasce con due pagine: la home e
l'installazione. Non pubblica PRD, ADR e spec. Il riferimento dell'API Python generato dai
docstring è predisposto ma nessuna pagina lo usa ancora: lo decide ogni spec che introduce
un'interfaccia pubblica.

**Sul repository GitHub.** A ogni push e a ogni pull request la CI esegue lint, formato, tipi e
test sulle versioni di Python da 3.12 a 3.15, la soglia di copertura, la build del pacchetto e la
build del sito; se un passo fallisce, fallisce la CI. A ogni push su `main` il sito viene
pubblicato su GitHub Pages. Dependabot propone ogni settimana gli aggiornamenti delle dipendenze
Python, delle azioni e delle revisioni degli hook di `pre-commit`, come in `pynteracta`.

**Nei documenti del metodo.** Alla chiusura il `CLAUDE.md` non descrive più lo stack come
"previsto" e la Configurazione SDD non porta più le diciture "(da preparare nella spec 01)".

## Criteri di accettazione

| Id | Criterio | Requisiti |
|---|---|---|
| 01-C01 | Quando il pacchetto è installato, `pynteracta-dtm --version` stampa il nome dello strumento e la versione, uguale a `pynteracta_dtm.__version__`, ed esce con codice 0. | RNF-011 |
| 01-C02 | `pynteracta-dtm --help` mostra l'aiuto in inglese ed esce con codice 0; `pynteracta-dtm` senza argomenti mostra lo stesso aiuto. | RNF-011 |
| 01-C03 | Quando si passa un comando o un'opzione che non esiste, il comando scrive un messaggio sullo standard error ed esce con codice 2. | RNF-011 |
| 01-C04 | `uv build` produce un sdist e un wheel che contengono `LICENSE` e dichiarano Python ≥ 3.12 e licenza Apache-2.0; installato il wheel in un ambiente pulito, `pynteracta-dtm --version` risponde come in 01-C01. | RNF-011 |
| 01-C05 | Sul repository appena preparato, `uv run ruff check .`, `uv run ruff format --check .`, `uv run ty check` e `uv run pytest -m "not integration"` escono tutti con codice 0. | RNF-010 |
| 01-C06 | Un test marcato `@pytest.mark.criterio("<id>")` viene raccolto ed eseguito senza avvisi; un test con un marker non registrato fa fallire la raccolta. | RNF-010 |
| 01-C07 | `uv run pytest -m "not integration"` non raccoglie i test della cartella dei test di integrazione; un test del giro normale che apre una connessione verso un host esterno fallisce. | RNF-009 |
| 01-C08 | `uv run pytest -m "not integration" --cov --cov-report=term-missing` stampa la copertura totale e quella di ogni file del pacchetto, compresi i file senza test, ed esce con codice diverso da 0 quando il totale è sotto l'85 %. | RNF-010 |
| 01-C09 | `uv run pre-commit run --all-files` esce con codice 0; con gli hook installati, un commit il cui messaggio non segue Conventional Commits viene rifiutato. | RNF-010 |
| 01-C10 | `uv run mkdocs build --strict` esce con codice 0; il sito prodotto ha la home e la pagina di installazione in inglese e non contiene il PRD, gli ADR o le spec. | RNF-003, RNF-011 |
| 01-C11 | Ogni file `.py` del pacchetto e dei test comincia con la riga `# SPDX-License-Identifier: Apache-2.0`. | RNF-011 |
| 01-C12 | Il `README.md` è in inglese e dichiara che lo strumento non è ufficiale; `CONTRIBUTING.md` riporta, uguali, i comandi dei controlli della Configurazione SDD. | RNF-011 |
| 01-C13 | A ogni push e a ogni pull request la CI esegue lint, formato, tipi e test su Python 3.12, 3.13, 3.14 e 3.15, la soglia di copertura, la build del pacchetto e la build rigorosa del sito, e il suo esito è negativo se uno di questi passi fallisce. | RNF-010, RNF-011 |
| 01-C14 | A ogni push su `main` il sito viene costruito e pubblicato su GitHub Pages. | RNF-011 |
| 01-C15 | Dependabot è configurato per proporre ogni settimana gli aggiornamenti delle dipendenze Python, delle azioni di GitHub e delle revisioni degli hook di `pre-commit`. | RNF-011 |
| 01-C16 | Alla chiusura della spec il `CLAUDE.md` non contiene più la dicitura "(da preparare nella spec 01)" e ogni comando della Configurazione SDD si esegue così come è scritto. | RNF-010 |
| 01-C17 | L'sdist prodotto da `uv build` contiene solo il sorgente del pacchetto, `LICENSE`, `README.md` e i file di metadati; non contiene i documenti del metodo (`specs/`, `CLAUDE.md`), la cartella `.claude/` né altri file presenti nella cartella di lavoro. | RNF-003 |

## Casi limite

- Comando lanciato senza argomenti → mostra l'aiuto, non un errore (01-C02).
- Marker `criterio` scritto con un refuso (per esempio `criteri`) → la raccolta dei test fallisce
  (01-C06): un criterio non può restare scoperto in silenzio.
- File del pacchetto mai importato da un test → compare nel report con copertura zero e pesa sul
  totale (01-C08).
- Test del giro normale che si connette alla macchina locale → questa spec non lo vincola: il
  blocco di 01-C07 riguarda gli host esterni. Se e come permetterlo lo decide la spec che ne ha
  bisogno, per esempio quella del login con indirizzo di ritorno locale.
- Cartella dei test di integrazione senza test → `uv run pytest -m integration` non esegue nulla
  e non è un errore dei controlli bloccanti, che non lo lanciano.
- Cartella di lavoro con file non tracciati (bozze, cartelle di altri strumenti) → non entrano
  nell'sdist, che si costruisce da un elenco di ciò che include e non da ciò che esclude (01-C17).
- Versione dichiarata in più punti → non deve succedere: la versione stampata dal comando, quella
  del modulo e quella dei pacchetti costruiti sono la stessa (01-C01, 01-C04).
- Repository non ancora su GitHub → CI, pubblicazione del sito e Dependabot non girano; i file che
  li configurano esistono e si verificano al primo push (vedi Verifica manuale).

## Dati personali e segreti

Non pertinente per i dati personali: lo strumento, in questa spec, non legge e non scrive dati.

Nessun segreto entra nel repository né nella CI: i workflow non usano segreti propri, solo il
token che GitHub fornisce da sé per pubblicare il sito. Vale RNF-003: `README.md`,
`CONTRIBUTING.md`, pagine del sito, test e configurazione non contengono id di progetto, id di
community, nomi di campi, indirizzi o client OAuth di un ente reale. L'indirizzo del repository
pubblico su GitHub e quello del sito non sono dati di un ente.

## Requisiti nuovi

Nessuno.

## Fuori ambito

- Profili e configurazione (RF-001), autenticazione, catalogo, query e ogni accesso a BigQuery:
  spec successive, nell'ordine indicato dal PRD.
- La dipendenza da `pynteracta` (RNF-012): entra con la prima spec che ne usa l'interfaccia,
  insieme alla versione minima che serve.
- Le dipendenze di esecuzione che lo scheletro non usa (`pydantic-settings`, `structlog`,
  `platformdirs`, `tomlkit`, la libreria client di BigQuery): ognuna entra con la spec che la usa.
- Rilasci: `python-semantic-release`, `git-cliff` e `CHANGELOG.md`, pubblicazione del pacchetto,
  `SECURITY.md`. Una spec dedicata, quando c'è qualcosa da rilasciare.
- Mirror del repository sul GitLab interno.
- Test di integrazione veri, e la decisione sulle scritture nei test di integrazione (questione
  aperta del PRD): qui nascono solo la cartella e il marker.
- Creazione del repository su GitHub, primo push e attivazione di GitHub Pages: li fa il
  maintainer.
- Pagine del sito oltre a home e installazione, e pagine che mostrano docstring generati.

## Decisioni

| Decisione | Alternative scartate | Motivo |
|---|---|---|
| Pacchetto e comando si chiamano `pynteracta-dtm` (import `pynteracta_dtm`). | Comando breve `dtm`; un altro nome. | Rende evidente il legame con `pynteracta`; un nome breve rischia di collidere con altri programmi. |
| Lo scheletro risponde solo a `--version` e `--help`. | Includere già profili e configurazione (RF-001). | Basta ad avere codice vero su cui misurare test e copertura, senza mescolare l'ossatura con una prima funzione. |
| Le opzioni di completamento della shell fornite dalla libreria della CLI (`--install-completion`, `--show-completion`) restano attive (ammesse in fase di verifica, che le ha trovate non descritte). | Disattivarle, per reintrodurle con una spec. | Come `pynteracta`, che le ha; sono utili a chi usa il comando ogni giorno e scrivono solo su richiesta esplicita dell'utente. Il loro comportamento è della libreria: la spec non aggiunge criteri propri. |
| CI su GitHub Actions, come `pynteracta`. | GitHub più mirror su GitLab; nessuna CI per ora. | Il progetto è pubblico e vivrà su GitHub accanto a `pynteracta`; il mirror non serve adesso. |
| Gli strumenti di rilascio restano fuori. | Configurare `semantic-release` e `git-cliff` già nel bootstrap. | Non c'è ancora nulla da rilasciare; il formato dei commit, che servirà ai rilasci, è già imposto da `pre-commit`. |
| Docstring in italiano; `mkdocstrings` predisposto come in `pynteracta`, e ogni spec decide se una pagina mostra i docstring generati. | Docstring pubblici in inglese (richiede un ADR sulla sezione Lingua); nessun `mkdocstrings` per ora. | Tiene la regola del `CLAUDE.md` e fa come `pynteracta`, senza anticipare una scelta che oggi non ha un'API da documentare. |
| La dipendenza da `pynteracta` non entra in questa spec. | Dichiararla da subito con la versione corrente come minima. | Una dipendenza dichiarata e non usata è un debito, e la versione minima giusta si conosce solo quando si usa. |
| CI su Python 3.12–3.15 per tipi e test. | Solo 3.12 e l'ultima; solo 3.12. | Stessa matrice di `pynteracta`, da cui il pacchetto dipenderà. |
| Il sito si pubblica su GitHub Pages già da questa spec. | Solo la build in CI, pubblicazione con la spec dei rilasci. | Scelta del maintainer: il sito è disponibile dal primo push, anche se con due sole pagine. |
| Licenza Apache-2.0 con riga SPDX in ogni file sorgente e di test. | Apache-2.0 senza intestazioni; un'altra licenza. | Come `pynteracta`. |
| La soglia di copertura dell'85 % vale sul totale. | Anche su ogni file toccato da una spec. | È ciò che dice la Configurazione SDD e si fa rispettare in automatico, in locale e in CI. |
| File di accompagnamento: `README.md`, `LICENSE`, `CONTRIBUTING.md`, Dependabot. | Anche `SECURITY.md`. | `SECURITY.md` ha senso quando il pacchetto è distribuito: va con la spec dei rilasci. |
| Dependabot copre dipendenze Python, azioni e revisioni degli hook di `pre-commit`, con la stessa configurazione di `pynteracta` (decisa in fase di piano). | Solo dipendenze Python e azioni, hook aggiornati a mano con `pre-commit autoupdate`. | Allineamento a `pynteracta`: gli hook (`ruff`, `ty`, `conventional-pre-commit`) restano aggiornati senza un passo manuale. |
| L'sdist contiene solo il sorgente del pacchetto, la licenza, il README e i metadati (aggiunta durante l'implementazione, dopo T07). | Lasciare il contenuto predefinito di `hatchling`, cioè tutto ciò che `.gitignore` non esclude. | Il contenuto predefinito porta nel pacchetto distribuito i documenti del metodo e `.claude/settings.json` con l'indirizzo del marketplace interno, che l'eccezione di RNF-003 ammette solo nel repository; in locale ci finivano anche cartelle di lavoro non tracciate. |
| Nel giro normale dei test le connessioni verso host esterni sono bloccate. | Affidarsi solo all'esclusione dei test di integrazione. | Rende RNF-009 verificabile: un test che usa la rete fallisce ovunque, non solo dove la rete manca. |
| RNF-003, RNF-009, RNF-010 e RNF-011 sono confermati dal maintainer nel testo attuale del PRD. | Rileggerli e correggerli prima della spec. | Il resto della sezione 4 del PRD resta "Da confermare" e si conferma con le spec che lo toccano; la conferma si annota nel PRD con il task di chiusura. |

## Verifica manuale

- **01-C13, 01-C14, 01-C15.** Non hanno un test automatico locale perché dipendono da GitHub, e il
  repository oggi non ha un remoto. Si verificano al primo push, dopo che il maintainer ha creato
  il repository e attivato Pages: la CI gira e passa su una pull request di prova, e fallisce se
  si introduce apposta un errore di lint; dopo il push su `main` il sito risponde all'indirizzo di
  Pages; nelle impostazioni del repository Dependabot risulta attivo per i tre ecosistemi. Fino ad
  allora la verifica della spec controlla che i file di configurazione esistano e siano validi, e
  lo dichiara.
- **01-C09, seconda parte.** Il rifiuto di un messaggio di commit non conforme richiede gli hook
  installati nel clone: si prova a mano con un commit di prova dal messaggio sbagliato, che deve
  essere rifiutato senza creare il commit.
- **01-C04, 01-C05, 01-C10, 01-C16, 01-C17.** Non sono test di `pytest` ma comandi: li esegue
  `/sddpa:verifica`, e in CI i job corrispondenti, e l'esito è il loro codice di uscita.

## Domande aperte

Nessuna.
