# 0004 – Rilasci su PyPI e GitHub, con versione dai commit e approvazione del maintainer

Data: 2026-12-27
Stato: accettato

## Contesto

Il PRD non dice nulla su distribuzione, installazione, numerazione e rilasci. RNF-011 chiede le
stesse convenzioni di `pynteracta` senza citare i rilasci, e la spec 01 li rimandava a una spec
dedicata, insieme a `python-semantic-release`, `git-cliff`, `CHANGELOG.md` e `SECURITY.md`.

Oggi il repository non ha tag né un workflow di pubblicazione. Lo strumento si installa da git,
prendendo `main` com'è in quel momento, e la versione è ferma a `0.1.0` dalla spec 01: due
installazioni diverse possono dichiarare lo stesso numero.

In `pynteracta` la versione viene dai Conventional Commits, il tag `vX.Y.Z` avvia `release.yml` e
il pacchetto va su PyPI con trusted publishing e in una release di GitHub. Quel workflow però non
esegue controlli, non confronta tag e versione, pubblica in parallelo sulle due destinazioni e non
chiede un'approvazione; il changelog si genera dopo il tag, che quindi non lo contiene.

Su PyPI il nome di un file non si può riusare, nemmeno dopo averlo eliminato: pubblicare è un passo
che non si annulla.

## Decisione

1. **Si pubblica su PyPI e in una release di GitHub**, con gli stessi file, costruiti una volta
   sola. La versione è il numero scritto nel sorgente e coincide con il tag `vX.Y.Z`.
2. **Il numero viene dai Conventional Commits**, calcolato da `python-semantic-release` con le
   regole di `pynteracta`: prima della 1.0 `feat` e le incompatibilità alzano la minore, `fix` e
   `perf` la patch. Se dall'ultima versione ci sono solo altri tipi di commit, si rilascia una
   patch solo se la chiede il maintainer. La prima versione pubblicata è la 0.2.0, scritta a mano
   solo per quella volta, perché 0.1.0 è già dichiarata da ogni installazione fatta da git.
3. **Il rilascio si prepara su un branch**, unito a `main` con `--no-ff` come le spec, e il tag va
   sul commit unito. Lo avvia il push del tag, fatto dal maintainer.
4. **Prima di pubblicare girano di nuovo tutti i controlli della CI** sul commit del tag, più il
   confronto fra tag e versione, l'appartenenza del commit a `main` e i test con la versione minima
   dichiarata di `pynteracta` e con l'ultima pubblicata. Se uno fallisce non si pubblica nulla.
5. **Il maintainer approva ogni pubblicazione** su GitHub, dopo i controlli e prima di PyPI.
6. **Nessuna credenziale conservata**: PyPI accetta il workflow con trusted publishing, che dà un
   permesso temporaneo a ogni pubblicazione.
7. **Prima PyPI, poi GitHub.** Dopo un guasto una persona rilancia i soli passi falliti, con i file
   già costruiti; nulla si ritenta da solo. Un tag pubblicato non si sposta e non si riusa: se la
   versione è sbagliata se ne pubblica un'altra, e quella difettosa si ritira da PyPI (yank).
8. **`CHANGELOG.md` si genera dai commit con `git-cliff`** ed è incluso nel tag; lo stesso testo va
   nella release di GitHub. Ha i titoli in inglese e le voci in italiano, come i messaggi dei
   commit, e riporta solo novità, correzioni, prestazioni e incompatibilità.
9. **La dipendenza da `pynteracta` non ha un tetto**: resta una versione minima, con l'extra
   `google` sempre incluso.

## Alternative considerate

- **Solo release di GitHub**: tutto si potrebbe ritirare, ma si installerebbe da un indirizzo
  lungo e gli aggiornamenti non si troverebbero per nome.
- **Solo PyPI**: mancherebbe una pagina con note e file accanto al codice.
- **Numero scelto a mano, o ricavato dal tag alla build**: il primo dipende da chi lo sceglie; il
  secondo cambia il modo in cui la build legge la versione e si allontana da `pynteracta`.
- **Avvio a mano da GitHub, o dalla creazione della release**: nel primo caso la CI dovrebbe poter
  scrivere su `main`; nel secondo la release esisterebbe anche se PyPI fallisse.
- **Nessuna approvazione, come in `pynteracta`**: un tag spinto per errore pubblicherebbe.
- **Token API di PyPI** nei segreti del repository o sulla postazione del maintainer: dura nel
  tempo, va custodito e ruotato.
- **Commit di rilascio direttamente su `main`, come in `pynteracta`**: chiede una deroga al metodo,
  e un errore finisce subito su `main`.
- **0.1.0 o 1.0.0 come prima versione**: la prima non si distingue dalle installazioni da git; la
  seconda promette una stabilità che il progetto non dichiara.
- **Una nuova patch dopo ogni guasto**: brucia un numero anche per un problema di rete.
- **Note di rilascio scritte a mano nelle due lingue**: più leggibili, ma sono lavoro a ogni
  rilascio e nessun controllo ne garantisce la completezza.
- **Tetto alla versione di `pynteracta`**: ogni sua minore, e ne escono spesso, chiederebbe un
  rilascio di questo pacchetto.
- **Prova generale, a vuoto o su TestPyPI**: scartata dal maintainer. Il primo rilascio vero fa da
  prova, come in `pynteracta`.

## Conseguenze

- **`specs/prd.md`:** entrano RNF-013 (distribuzione e installazione) e RNF-014 (rilasci
  ripetibili e approvati); RNF-011 comprende numerazione e strumenti dei rilasci; PyPI e GitHub
  entrano nelle integrazioni esterne; riga nella storia del documento.
- **`CLAUDE.md`:** lo Stack cita `python-semantic-release` e `git-cliff`, che arrivano con la spec
  14; la sezione Lingua dice la lingua di `CHANGELOG.md` e che `SECURITY.md` è solo in inglese.
- **Spec 14:** realizza workflow, changelog, metadati del pacchetto e documentazione.
- **Fuori dal repository**, a cura del maintainer prima del primo tag: registrare il publisher su
  PyPI, creare su GitHub l'ambiente di pubblicazione con il maintainer come approvatore e i soli tag
  `v*` ammessi, attivare le segnalazioni private di sicurezza. Fino alla prima pubblicazione il nome
  su PyPI non è riservato.
- **Più facile:** installare e aggiornare per nome, sapere quale codice c'è dietro un numero,
  tornare a una versione precedente.
- **Più difficile:** ogni rilascio passa da branch, merge, tag e approvazione. I messaggi dei commit
  diventano testo pubblico letto dagli utenti. Una minore incompatibile di `pynteracta` può rompere
  una versione già pubblicata finché non esce una patch.
