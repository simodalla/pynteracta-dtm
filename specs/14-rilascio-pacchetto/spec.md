# 14 – Rilascio del pacchetto su PyPI e GitHub

Stato: approvata
Branch: `spec_14_rilascio-pacchetto`
Requisiti del PRD: RNF-001, RNF-003, RNF-010, RNF-011, RNF-012, RNF-013, RNF-014
Dipende da: spec 01 (build, `check_dist.py`, CI), spec 11 (sito nelle due lingue), ADR 0003, ADR 0004

## Scopo

Chi non ha il repository installa `pynteracta-dtm` per nome, da PyPI, e trova il comando nel PATH.
Ogni versione ha un numero che indica sempre lo stesso contenuto. Il maintainer pubblica con una
procedura scritta, che si ferma da sola se un controllo non passa e aspetta la sua approvazione prima
del passo che non si può annullare.

## Comportamento attuale

- Il pacchetto non è su PyPI e il repository non ha tag, release né un workflow di pubblicazione.
- La guida di installazione propone `uv tool install git+https://…`, che prende `main` com'è in quel
  momento. Chi lavora nel repository usa `uv run`.
- La versione è scritta nel sorgente ed è `0.1.0` dalla spec 01: installazioni di date diverse
  dichiarano lo stesso numero.
- La CI, a ogni push e pull request, esegue lint, formato, tipi, test con copertura, build con
  `check_dist.py` e sito. I test usano la `pynteracta` del lock, oggi la 0.21.0, che è anche la
  minima dichiarata; `check_dist.py` installa l'ultima ma prova solo `--version`.
- Il README ha link relativi, che su PyPI non portano a nulla. I metadati dichiarano lo stato
  "Pre-Alpha".

## Comportamento

### Installare

La guida, in inglese e in italiano, propone `uv tool install pynteracta-dtm` come via principale, poi
`pipx` e `pip`, con gli extra `yaml`, `parquet` ed `export`. Spiega come passare a PyPI per chi ha
installato da git e, per un server, come installare una versione precisa, aggiornarla di proposito e
tornare a quella precedente. L'extra `google` di `pynteracta` arriva sempre, senza chiederlo.

### Preparare un rilascio

1. Il maintainer apre un branch di rilascio da `main`.
2. `semantic-release` calcola il numero dai commit: prima della 1.0 `feat` e le incompatibilità alzano
   la minore, `fix` e `perf` la patch. Se non c'è nulla che alzi il numero, si rilascia una patch solo
   se il maintainer la chiede. Per il primo rilascio il numero, 0.2.0, si scrive a mano.
3. Sul branch si aggiornano il numero nel sorgente e `CHANGELOG.md`, generato dai commit.
4. Il branch passa dalla CI e si unisce a `main` con `--no-ff`. Il tag `vX.Y.Z` va sul commit unito.

Nulla esce dalla macchina senza un push esplicito del maintainer.

### Pubblicare

Il push del tag avvia il workflow di rilascio, che procede in quest'ordine:

1. **Controlli.** Il tag coincide con la versione nel sorgente, il commit sta su `main`, il changelog
   contiene quella versione. Girano tutti i controlli della CI e i test con la `pynteracta` minima e
   con l'ultima pubblicata.
2. **Build**, una sola, controllata da `check_dist.py`.
3. **Approvazione** del maintainer su GitHub.
4. **PyPI**, senza credenziali conservate.
5. **Release di GitHub**, con gli stessi file e le note di quella versione.

Se un passo fallisce, i successivi non partono.

### Dopo un guasto

Una persona rilancia i soli passi falliti: si usano i file già costruiti e si completa ciò che manca.
Se il contenuto è sbagliato si pubblica una patch nuova e la versione difettosa si ritira da PyPI
(yank): non è più scelta per nome, ma resta installabile da chi l'ha fissata. Un tag pubblicato non si
sposta e non si riusa, nemmeno se la pubblicazione è stata negata o non è mai arrivata a PyPI.

## Criteri di accettazione

| Id | Criterio | Requisiti |
|---|---|---|
| 14-C01 | Il push di un tag `v*` avvia il workflow di rilascio; il push di un branch e una pull request non lo avviano. | RNF-014 |
| 14-C02 | Quando il tag non è `v` seguito dalla versione scritta nel sorgente, o il suo commit non appartiene a `main`, il workflow fallisce con un messaggio che dice quale delle due cose non torna, e nessun passo di pubblicazione parte. | RNF-014 |
| 14-C03 | Ogni comando di controllo della CI (lint, formato, tipi e test su Python 3.12–3.15 con la soglia di copertura, build con `check_dist.py`, sito) gira sul commit del tag, e i passi di pubblicazione dipendono dal loro successo. | RNF-010, RNF-014 |
| 14-C04 | I test normali girano sul commit del tag con la versione minima di `pynteracta` dichiarata nei metadati e con l'ultima pubblicata, ciascun giro dichiara la versione usata, e i passi di pubblicazione dipendono dal successo di entrambi. | RNF-012, RNF-014 |
| 14-C05 | Con i controlli verdi e senza l'approvazione del maintainer, nessun file arriva su PyPI e nessuna release compare su GitHub. | RNF-014 |
| 14-C06 | La build avviene una volta sola per esecuzione; PyPI e la release di GitHub ricevono quei file, già passati da `check_dist.py`. | RNF-013, RNF-014 |
| 14-C07 | La release di GitHub si crea solo dopo il successo di PyPI e contiene il wheel, l'sdist e, come note, la sezione di `CHANGELOG.md` di quella versione. | RNF-013 |
| 14-C08 | Quando la pubblicazione si interrompe con un solo file su PyPI, o tra PyPI e GitHub, rilanciare i passi falliti completa ciò che manca con gli stessi file; nessun passo di pubblicazione si ritenta da solo. | RNF-014 |
| 14-C09 | I workflow non usano token o password di PyPI; il permesso per ottenere la credenziale temporanea sta solo nel passo di PyPI e quello di scrittura sul repository solo nel passo della release di GitHub. | RNF-001, RNF-014 |
| 14-C10 | `CHANGELOG.md` generato dai commit ha una sezione per versione, con titoli in inglese e le sole voci di novità, correzioni, prestazioni e incompatibilità; se manca la sezione della versione del tag, il workflow fallisce prima di pubblicare. | RNF-013, RNF-014 |
| 14-C11 | Dati i commit successivi all'ultimo tag, il calcolo della versione dà la minore successiva con almeno un `feat` o un'incompatibilità, la patch successiva con soli `fix` o `perf`, e nessuna versione nuova con soli altri tipi. | RNF-014 |
| 14-C12 | I metadati del wheel dichiarano `pynteracta` con l'extra `google`, versione minima 0.21.0 e nessun limite superiore, stato "3 - Alpha" e l'indirizzo del changelog. | RNF-012, RNF-013 |
| 14-C13 | Il `README.md`, che PyPI mostra come descrizione, non contiene link relativi e indica l'installazione da PyPI. | RNF-013 |
| 14-C14 | La guida di installazione, nelle due lingue, contiene i comandi per installare con `uv tool`, `pipx` e `pip`, anche con gli extra, per passare da un'installazione da git a PyPI, per installare una versione precisa, aggiornarla e tornare alla precedente; non dice più che il pacchetto manca da PyPI. | RNF-011, RNF-013 |
| 14-C15 | `CONTRIBUTING.md` descrive preparazione iniziale su PyPI e GitHub, rilascio, ripresa dopo un guasto e ritiro di una versione; `SECURITY.md`, in inglese, dice come segnalare in privato una vulnerabilità su GitHub e che riceve correzioni solo la minore più recente. | RNF-003, RNF-014 |
| 14-C16 | Dopo il primo rilascio, in un ambiente senza il repository, `uv tool install pynteracta-dtm` riesce e `pynteracta-dtm --version` stampa `pynteracta-dtm 0.2.0`. | RNF-013 |

## Casi limite

- Tag spinto per errore su un commit fuori da `main`, o con un numero diverso → il workflow fallisce
  prima di pubblicare (14-C02).
- Approvazione negata, o mai arrivata → nulla è pubblicato; per riprovare serve il numero successivo
  (14-C05).
- L'ultima `pynteracta` rompe un test → il rilascio si ferma; si corregge il codice e si rilascia con
  un numero nuovo (14-C04).
- PyPI riceve il wheel ma non l'sdist → il rilancio carica solo ciò che manca (14-C08).
- PyPI riesce e la release di GitHub no → la versione si installa già; il rilancio crea la release
  (14-C07, 14-C08).
- Dall'ultimo tag ci sono solo commit di documentazione o dipendenze → nessuna versione calcolata; la
  patch si fa solo su richiesta (14-C11).
- Chi ha una `0.1.0` installata da git → la 0.2.0 è un numero più alto; la guida dice come passare a
  PyPI (14-C14).
- Il nome su PyPI viene preso da altri prima della prima pubblicazione → la pubblicazione fallisce
  senza effetti; il nome si ridiscute con il maintainer (14-C05, 14-C16).

## Dati personali e segreti

- Nessun dato personale nuovo. Il nome dell'autore è già nei metadati pubblici del pacchetto.
- Nessuna credenziale di pubblicazione nel repository, nei segreti di GitHub o sulla postazione: PyPI
  rilascia al workflow un permesso temporaneo, che non compare nei log (RNF-001).
- Il pacchetto contiene solo il sorgente e i file di metadati, come oggi (01-C17). I messaggi dei
  commit entrano nel changelog e sono pubblici: valgono per loro le regole di RNF-003.

## Requisiti nuovi

Nessuno: RNF-013 e RNF-014 sono entrati nel PRD con l'ADR 0004.

## Fuori ambito

- TestPyPI, prove a vuoto del workflow e versioni di prova (alpha, beta, rc).
- Versione 1.0 e i suoi criteri.
- Mirror su GitLab, conda, immagini Docker, eseguibili autonomi.
- Avviso nella CLI quando esiste una versione più recente.
- Modifiche al rilascio di `pynteracta`.
- Il primo rilascio, che segue la chiusura della spec con la procedura scritta qui.

## Decisioni

Le scelte di fondo e le loro alternative stanno nell'ADR 0004. Qui quelle proprie della spec.

| Decisione | Alternative scartate | Motivo |
|---|---|---|
| Il workflow di rilascio riesegue tutti i controlli. | Controllare che la CI del commit sia già verde; solo build e versione. | L'esito non dipende da un'altra esecuzione, forse ancora in corso; costa circa tre minuti. |
| `pynteracta` provata con la minima e con l'ultima. | Solo la versione del lock. | Senza un tetto è l'unico modo per accorgersi di un'incompatibilità prima di pubblicare. Il 2026-12-27 i test passano anche con la 0.22.6. |
| 0.2.0 scritta a mano al primo rilascio. | Farla calcolare. | Senza tag precedenti `semantic-release` propone 0.1.0, anche forzando la minore (provato il 2026-12-27). |
| La sezione 0.2.0 del changelog raccoglie tutta la storia dall'inizio. | Una sola voce "prima versione pubblica". | Non esiste una versione precedente da cui partire, e il file resta tutto generato. |
| Riceve correzioni di sicurezza solo la minore più recente. | Anche la minore precedente. | Progetto in stato Alpha con un solo maintainer: aggiornare è la correzione. |
| Stato dichiarato "Alpha". | Restare a "Pre-Alpha"; "Beta". | Lo strumento si usa, ma l'interfaccia può ancora cambiare; come `pynteracta`. |
| Nessuna prova generale prima del primo rilascio. | Prova a vuoto del workflow; TestPyPI. | Scelta del maintainer: il primo rilascio vero fa da prova. |

## Verifica manuale

- **14-C16** e la parte sul campo di **14-C01, 14-C05, 14-C06, 14-C07 e 14-C09.** Dipendono da GitHub
  e PyPI, che i test senza rete non raggiungono (RNF-009). I test controllano avvio, ordine, dipendenze
  e permessi scritti nel workflow; il comportamento reale si osserva al primo rilascio, dopo il merge.
  Fino ad allora la verifica della spec li riporta come debito.
- **14-C05**, impostazioni di GitHub. L'approvatore e i soli tag `v*` ammessi si impostano fuori dal
  repository: si controllano leggendo le impostazioni dell'ambiente prima del primo tag.
- **14-C08.** Un guasto a metà non si provoca su PyPI. Un test controlla che il rilancio riusi i file
  già costruiti e accetti quelli già caricati; il recupero vero si osserva se e quando serve.

## Domande aperte

Nessuna.
