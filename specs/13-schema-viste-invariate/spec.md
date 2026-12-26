# 13 – Colonne non aggiornate delle viste invariate: avviso e `views deploy --refresh`

Stato: approvata
Branch: `spec_13_schema-viste-invariate`
Requisiti del PRD: RF-017, RF-019, RF-020; toccati RF-013 (output), RF-014 (libreria), RF-023
(nessun codice di uscita nuovo), RF-024 (guida), RNF-003, RNF-004, RNF-005, RNF-006, RNF-007,
RNF-009; ADR 0002 (nomi che si possono citare) e ADR 0003 (documentazione in due lingue)
Dipende da: spec 06 (chiusa): regola dei testi uguali, controllo e dipendenze delle viste; spec 07
(chiusa): `views deploy`, contrassegno, piano, viste a valle e avviso sulle colonne, di cui questa
spec riprende un punto lasciato fuori ambito; spec 12 (chiusa): opzioni e output della CLI

## Scopo

Chi tiene le viste come file capisce, dall'avviso stesso, quando BigQuery riporta per una vista
colonne che non sono più quelle che la vista restituisce, e sa che cosa fare. Può poi far aggiornare
quelle colonne con un comando esplicito, vista per vista, senza cambiare il file e senza passare
dalla console.

## Comportamento attuale

BigQuery registra le colonne di una vista quando la vista viene salvata e non le ricalcola quando
cambia ciò che la vista legge. Succede di norma con `SELECT *` su un'altra vista del dataset
personalizzato che poi viene modificata, oppure dopo un cambiamento nel datamart. Da quel momento:

- la vista **restituisce** le colonne nuove: interrogare una colonna vecchia dà errore;
- BigQuery ne **riporta** ancora le colonne vecchie. Le leggono `catalog schema`,
  `preview --fields`, la console e gli strumenti esterni che si fidano dello schema registrato.

In questa spec una vista così ha le **colonne non aggiornate**: il SQL del file è uguale a quello
pubblicato, secondo la regola dei testi uguali (spec 06), e le colonne della prova a secco sono
diverse da quelle che BigQuery riporta. La descrizione non conta.

Oggi (spec 07):

- `views check` dà un avviso solo, con lo stesso testo, sia quando è il file a cambiare le colonne
  sia quando le colonne sono non aggiornate: «its columns differ from those of the published view»,
  con l'elenco. Non dice quale dei due casi è, né che cosa fare. In JSON l'elenco delle colonne è
  solo testo dentro `warnings`.
- `views deploy` dà la vista per `unchanged` senza provarla a secco e senza avvisi: il piano e
  `check` sembrano in disaccordo.
- Non c'è modo di far aggiornare le colonne con lo strumento: la spec 07 lo mette fuori ambito. Il
  rimedio è salvare di nuovo la vista dalla console.
- La documentazione dice che l'avviso può comparire anche a file uguale, ma non spiega la causa, le
  conseguenze né il rimedio.

Provato dal vivo, durante la stesura di questa spec, su viste di prova che non leggono il datamart:

- scrivere la sola etichetta dello strumento non fa ricalcolare le colonne;
- riscrivere la vista con lo stesso identico testo SQL non le fa ricalcolare, né da solo né insieme
  a descrizione ed etichette;
- riscriverla con un testo che differisce da quello pubblicato per un solo spazio in coda le fa
  ricalcolare, e BigQuery conserva quel testo così com'è;
- più aggiornamenti ravvicinati della stessa vista sono rifiutati da BigQuery per limite di
  frequenza.

Cambia: il testo dell'avviso di `views check` per le colonne non aggiornate e un dato in più nel
suo JSON; nel piano di `views deploy`, la prova a secco anche delle viste uguali al file, l'avviso e
l'opzione `--refresh`; il controllo delle viste a valle, che confronta anche le colonne. Restano
uguali gli esiti e i codici di uscita di `check`, le azioni e gli esiti di `deploy` quando
`--refresh` non è dato, i rifiuti e le protezioni della spec 07.

## Comportamento

### Chi la usa

Gli attori sono quelli di `views deploy` (spec 07), che il maintainer conferma per questo ambito:

- **Operatore**: legge l'avviso, decide se le colonne nuove sono quelle volute e, se sì, le fa
  aggiornare.
- **Agente di programmazione assistita**: riporta l'avviso alla persona; usa `--refresh` solo se la
  persona lo chiede dopo aver visto il piano, come per `--adopt` e `--force`.
- **Utenza di servizio**, da timer o script: può usare `--refresh` con `--yes`, sempre con i nomi.
- **Sviluppatore di automazioni**: ha le stesse informazioni e la stessa scelta da Python.

### `views check`

Per ogni file valido la cui vista standard è già pubblicata `check` confronta, come oggi, le
colonne della prova a secco con quelle che BigQuery riporta. Quando sono diverse l'avviso dipende
dal caso:

- **il SQL del file è diverso da quello pubblicato**: resta l'avviso di oggi, con lo stesso testo.
  Pubblicare il file cambierebbe le colonne;
- **le colonne sono non aggiornate**: un avviso diverso dice che BigQuery riporta ancora le colonne
  vecchie, che la vista restituisce già quelle nuove, le elenca con le regole di oggi (tolte,
  aggiunte, con il tipo cambiato) e indica il rimedio con il nome della vista:
  `views deploy --refresh <nome>`.

Per esempio, con una vista finta `example_open_orders` che legge tutto da un'altra vista in cui la
colonna `example_old` è stata rinominata in `example_new`:

```text
BigQuery still lists the old columns of the published view, which already returns the new ones:
removed example_old; added example_new. To update them: views deploy --refresh example_open_orders
```

In entrambi i casi l'avviso non cambia l'esito né il codice di uscita.

Con `--output json` ogni vista porta due campi in più:

- `columns`: le colonne che differiscono, nella stessa forma del piano di `views deploy` (`removed`,
  `added`, `retyped` con nome, tipo pubblicato e tipo del file); `null` se non differiscono o se non
  si possono confrontare;
- `stale_schema`: `true` se le colonne sono non aggiornate, `false` altrimenti.

Il testo dell'avviso resta anche in `warnings`. Con `--published` nulla cambia.

### `views deploy` senza `--refresh`

Il piano prova a secco anche le viste uguali al file, cioè quelle che oggi dà per invariate o da
contrassegnare: la prova è gratuita e porta il tetto ai byte, ma il piano impiega più o meno quanto
`views check`. Se le colonne di una vista sono non aggiornate:

- l'azione resta quella di oggi (`unchanged`, `mark`, oppure `replace` se cambia la sola
  descrizione) e nessuna scrittura in più parte;
- la vista porta nel piano le colonne che differiscono, `stale_schema: true` e lo stesso avviso di
  `check`, con il rimedio.

Il piano resta pubblicabile e il codice di uscita non cambia. Se non c'è nulla da scrivere il
comando non chiede conferma, come oggi, ma mostra gli avvisi.

La prova a secco di una vista uguale al file non ne cambia mai l'azione. Se BigQuery la rifiuta, o
se la stima supera il tetto ai byte e le colonne non si conoscono, la vista resta com'è nel piano e
un avviso dice che le sue colonne non si sono potute confrontare e rimanda a `views check`.

### `views deploy --refresh`

`pynteracta-dtm views deploy NOMI… --refresh [--adopt] [--force] [--dry-run] [--yes]`

`--refresh` vale solo per le viste nominate: senza nomi è un errore d'uso (2), prima di ogni
richiesta di rete. Si può dare insieme a `--adopt` e `--force`. Per ogni vista nominata:

| Situazione | Azione nel piano |
|---|---|
| colonne non aggiornate, vista gestita | **`refresh`**: da aggiornare |
| colonne non aggiornate, vista senza contrassegno | `mark` con un avviso: per aggiornare le colonne serve anche `--adopt`. Con `--adopt`: `refresh` |
| colonne non aggiornate, vista modificata a mano | `mark` con un avviso: serve anche `--force`. Con `--force`: `refresh` |
| colonne già aggiornate | l'azione di oggi (`unchanged` o `mark`): nessuna scrittura per le colonne |
| SQL del file diverso da quello pubblicato | `replace`, con i controlli e i rifiuti di oggi: sostituire fa già ricalcolare le colonne |
| vista non pubblicata | `create`, come oggi |
| colonne non confrontabili | l'azione di oggi, con l'avviso descritto sopra |

Una vista da aggiornare si scrive una volta sola, sul posto, come una vista da sostituire:

- il SQL pubblicato resta uguale al file secondo la regola dei testi uguali: può differire da
  quello di prima solo in ciò che quella regola ignora. Dopo, `views diff` dà `equal` e un nuovo
  `views deploy` dà `unchanged`, senza scritture e senza avvisi sulle colonne;
- il contrassegno corrisponde a ciò che è pubblicato: la vista è gestita;
- se anche la descrizione del file è diversa da quella pubblicata, la stessa scrittura la aggiorna e
  il piano ne mostra la differenza. In questo caso, per una vista senza contrassegno o modificata a
  mano, valgono i rifiuti di oggi;
- le altre etichette, i permessi e gli altri metadati non si toccano.

Il piano mostra per la vista da aggiornare le colonne che cambiano e chiede la solita, unica
conferma. `--yes`, `--dry-run`, l'assenza di un terminale, l'ordine delle dipendenze e la regola del
tutto o niente prima di scrivere valgono come nella spec 07.

**Dopo la scrittura** il comando rilegge una volta le colonne che BigQuery riporta:

- sono quelle nuove: esito **`refreshed`**;
- sono ancora quelle vecchie: esito **`stale`**, con un avviso che dice che BigQuery non le ha
  ricalcolate e che resta la console. La scrittura è avvenuta e non si ripete. Non è un errore: il
  comando prosegue e il codice di uscita non cambia;
- la rilettura non riesce: esito `refreshed`, con un avviso che dice che le colonne non sono state
  ricontrollate e rimanda a `views check`; il codice di uscita non cambia.

Nel JSON del resoconto `stale_schema` vale `false` dopo `refreshed` verificato, `true` dopo `stale`
e `null` se la rilettura non è riuscita.

**Errori.** Valgono le regole della spec 07, senza eccezioni: ogni scrittura si invia una volta sola
(RNF-005); se BigQuery la rifiuta, anche per il limite di frequenza degli aggiornamenti, è fallita e
il comando si ferma con 5; se l'esito è incerto si ferma con 10 dopo una rilettura; se la vista è
cambiata dopo il piano la scrittura è rifiutata e si ferma con 9.

### Le viste a valle

Le viste a valle di una vista da aggiornare si trattano come quelle a valle di una da sostituire: il
piano le nomina e, dopo la pubblicazione, il comando le riprova a secco. Una non valida compare nel
resoconto ed esce con 7, come oggi.

In più, per ogni vista a valle che risulta valida il comando confronta le colonne della prova con
quelle che BigQuery riporta. Se sono diverse, la vista a valle porta nel resoconto le colonne,
`stale_schema: true` e un avviso:

- se ha un file, con il rimedio `views deploy --refresh <nome>`;
- se non ha un file, senza comando: lo strumento non la tocca, va salvata di nuovo da chi la
  gestisce.

Il comando non scrive nulla sulle viste a valle e l'avviso non cambia il codice di uscita.

### Output

Come gli altri comandi `views`. In tabella gli avvisi nuovi compaiono dove compaiono gli altri. Con
`--output json` lo standard output resta un solo oggetto JSON. I valori nuovi `refresh` (azione),
`refreshed` e `stale` (esiti) compaiono solo se `--refresh` è dato; `stale_schema` e `columns`
compaiono sempre, per ogni vista del piano e, dopo la pubblicazione, per ogni vista a valle. Le
informazioni non dipendono mai dal solo colore.

### Log

Ogni scrittura lascia l'evento di oggi, con dataset, nome della vista, azione (`refresh`) ed esito;
il piano e la fine riportano anche quante viste hanno le colonne non aggiornate. Mai nomi di
colonne, SQL, descrizioni, motivi di BigQuery, token o email (RNF-001, RNF-007).

### Dalla libreria

Da Python il piano si chiede con la stessa scelta di `--refresh`, che senza nomi è un errore prima
di ogni richiesta. Il risultato del controllo, il piano e il resoconto espongono, tipizzati, le
colonne che differiscono, l'indicazione delle colonne non aggiornate, l'azione e gli esiti nuovi. La
libreria non chiede conferme (RF-014).

### Documentazione

In inglese e in italiano (ADR 0003), con valori finti e riconoscibili (RNF-003):

- `docs/usage/views.md` e `.it.md`: perché le colonne riportate restano indietro, con un esempio di
  `SELECT *` su un'altra vista; che cosa comporta (le colonne vecchie non si possono più
  interrogare; schema registrato e strumenti esterni mostrano ancora quelle vecchie); i due avvisi
  di `check`; `views deploy --refresh`, con l'azione e gli esiti nuovi nelle tabelle del piano e del
  resoconto, e quando servono `--adopt` o `--force`; le viste a valle;
- `docs/usage/catalog.md` e `docs/usage/reading.md`, con le traduzioni: una nota dice che per una
  vista del dataset personalizzato `catalog schema` e `preview --fields` usano le colonne che
  BigQuery riporta, e rimanda alla pagina delle viste;
- la guida per gli agenti: i due avvisi, che cosa dire alla persona e la regola su `--refresh`;
- `CONTRIBUTING.md`, se serve: che cosa prova in più il test di integrazione che scrive.

## Criteri di accettazione

In tutti i criteri BigQuery è simulato, salvo 13-C17.

| Id | Criterio | Requisiti |
|---|---|---|
| 13-C01 | Con un file il cui SQL è uguale a quello pubblicato e una prova a secco che dà colonne diverse da quelle riportate, `views check` dà per quella vista un avviso che elenca le colonne tolte, aggiunte e con il tipo cambiato, dice che la vista restituisce già quelle nuove e contiene `views deploy --refresh <nome della vista>`; l'esito è valido e il comando esce con 0. Vale anche se la descrizione del file è diversa da quella pubblicata. | RF-017 |
| 13-C02 | Con un file il cui SQL è diverso da quello pubblicato e colonne diverse, `views check` dà l'avviso con il testo della spec 07, senza `--refresh`; esito e codice di uscita come oggi. | RF-017 |
| 13-C03 | Con `--output json`, `views check` dà per ogni vista `columns` (con `removed`, `added` e `retyped`, oppure `null`) e `stale_schema`: `true` nel caso di 13-C01, `false` nel caso di 13-C02 e quando le colonne sono uguali; il testo dell'avviso resta in `warnings`. | RF-013, RF-017 |
| 13-C04 | Con una vista gestita, uguale al file e con le colonne non aggiornate, `views deploy --yes` e `views deploy --dry-run` danno l'azione `unchanged` con le colonne, `stale_schema: true` e l'avviso con il rimedio; non parte alcuna scrittura, non è chiesta conferma e il comando esce con 0. | RF-019 |
| 13-C05 | `views deploy --refresh` senza nomi esce con 2 senza alcuna richiesta a BigQuery. | RF-019 |
| 13-C06 | Con una vista gestita e con le colonne non aggiornate, `views deploy <nome> --refresh --yes` dà l'azione `refresh` e invia una sola scrittura su quella vista: il SQL inviato è uguale al file secondo la regola dei testi uguali e diverso, carattere per carattere, da quello pubblicato; le etichette di altri restano; non parte alcuna eliminazione. Se la rilettura dà le colonne nuove l'esito è `refreshed`, il comando esce con 0, un `views diff` successivo dà `equal` e un nuovo `views deploy` dà `unchanged` senza scritture. | RF-019, RNF-004 |
| 13-C07 | Con una vista gestita, uguale al file e con le colonne già aggiornate, `views deploy <nome> --refresh --yes` dà `unchanged` e non invia scritture. | RF-019 |
| 13-C08 | Con `--refresh` su una vista il cui SQL è diverso da quello pubblicato l'azione è `replace`, con gli stessi controlli e rifiuti di quando l'opzione non è data; su una vista non pubblicata è `create`. | RF-019 |
| 13-C09 | Con una vista senza contrassegno, uguale al file e con le colonne non aggiornate, `views deploy <nome> --refresh --yes` scrive il solo contrassegno (azione `mark`) e avvisa che serve anche `--adopt`; con `--adopt` l'azione è `refresh`. Con una vista modificata a mano vale lo stesso con `--force`. | RF-019, RNF-004 |
| 13-C10 | In `views deploy A --refresh --yes`, una vista B con le colonne non aggiornate e non nominata non riceve scritture, che abbia un file o no. | RNF-004 |
| 13-C11 | Se dopo la scrittura di una vista da aggiornare la rilettura dà ancora le colonne vecchie, l'esito è `stale` con un avviso, `stale_schema` resta `true`, la scrittura non si ripete, le viste successive si pubblicano e il codice di uscita è quello che il comando avrebbe dato con `refreshed`. | RF-019, RNF-005 |
| 13-C12 | Per una vista da aggiornare: se la risposta alla scrittura non arriva, la richiesta parte una sola volta, l'esito è `uncertain` e il comando esce con 10; se la vista è cambiata dopo il piano la scrittura è rifiutata e il comando esce con 9; se BigQuery rifiuta la scrittura, anche per il limite di frequenza, esce con 5. In nessun caso tenta altre viste. | RF-023, RNF-005 |
| 13-C13 | Dopo `replace` o `refresh` di una vista, per ogni vista a valle valida le cui colonne della prova a secco sono diverse da quelle riportate, il resoconto dà le colonne, `stale_schema: true` e un avviso: con `views deploy --refresh <nome>` se la vista ha un file, senza comando se non lo ha. Nessuna scrittura parte sulle viste a valle e il codice di uscita non cambia; una vista a valle non valida fa uscire con 7, come oggi. | RF-020 |
| 13-C14 | Con log al livello `DEBUG`, la scrittura di una vista da aggiornare lascia un evento con dataset, nome della vista, azione ed esito; nei log non compaiono nomi di colonne, SQL, descrizioni, motivi di BigQuery, token ed email. | RNF-001, RNF-007 |
| 13-C15 | Da Python il piano chiesto con la scelta di aggiornare le colonne dà le stesse azioni della CLI, e senza nomi solleva un'eccezione del pacchetto prima di ogni richiesta; risultato del controllo, piano e resoconto espongono colonne, indicazione delle colonne non aggiornate, azione ed esiti nuovi, senza usare standard output e input. | RF-014, RF-019 |
| 13-C16 | Le pagine `docs/usage/views.md`, `catalog.md` e `reading.md`, con le loro traduzioni, e la guida descrivono ciò che dice la sezione "Documentazione"; la guida dice che un agente usa `--refresh` solo se la persona lo chiede dopo aver visto il piano; `uv run python scripts/docs_site.py build` riesce. | RF-024 |
| 13-C17 | Dal vivo, con due viste di prova in cui la seconda legge tutto dalla prima: dopo una modifica della prima, `views check` segnala le colonne non aggiornate della seconda; `views deploy <seconda> --refresh --yes` dà `refreshed` e BigQuery riporta le colonne nuove; `views diff` dà `equal`. Ripetendo modifica e aggiornamento una seconda volta l'esito è ancora `refreshed`. | RF-019, RNF-009 |
| 13-C18 | Con una vista gestita, con le colonne non aggiornate e un file che differisce solo nella descrizione: senza `--refresh` l'azione è `replace`, si scrive la descrizione e l'avviso sulle colonne resta nel resoconto; con il nome e `--refresh` l'azione è `refresh`, il piano mostra la differenza di descrizione e una sola scrittura aggiorna descrizione e colonne. | RF-019 |
| 13-C19 | Se la prova a secco di una vista uguale al file è rifiutata da BigQuery, o supera il tetto ai byte senza dare le colonne, l'azione della vista è quella che avrebbe senza la prova, un avviso dice che le colonne non si sono potute confrontare, il piano resta pubblicabile e, anche con `--refresh`, nessuna scrittura parte per le colonne. | RF-019, RNF-006 |
| 13-C20 | Se la rilettura dopo la scrittura di una vista da aggiornare non riesce, l'esito è `refreshed` con un avviso che dice che le colonne non sono state ricontrollate, `stale_schema` è `null` e il codice di uscita non cambia. | RF-019 |
| 13-C21 | In ogni caso provato, le sole scritture ricevute dal client BigQuery simulato sono creazioni e aggiornamenti di viste del dataset personalizzato che hanno un file; un aggiornamento per le colonne riguarda solo viste nominate con `--refresh`; nessuna eliminazione, nessun job che non sia una prova a secco, e ogni prova a secco porta il tetto ai byte. `views check` e `views deploy --dry-run` non inviano scritture. | RNF-004, RNF-006 |
| 13-C22 | I test normali di questa spec non chiamano BigQuery, Google né Interacta; nomi di viste, dataset e colonne in test, guida, documentazione e in questa spec sono finti. Il test di 13-C17 è escluso dal giro normale e si salta se manca la variabile che autorizza le scritture. | RNF-003, RNF-009 |
| 13-C23 | Con un piano che ha solo una vista da aggiornare: in un terminale interattivo il comando mostra le colonne che cambiano e chiede una sola conferma, e con un no esce con 1 senza scrivere; con `--dry-run` esce con 0 senza scrivere; con `--output json` lo standard output è un solo oggetto JSON in cui la vista ha l'azione `refresh`. | RF-013, RF-019 |

## Casi limite

- Vista a valle di una sostituita, nominata nello stesso comando con `--refresh`: al momento del
  piano le sue colonne risultano aggiornate, quindi resta `unchanged`; dopo la pubblicazione il
  resoconto la segnala e un secondo lancio la aggiorna → 13-C07, 13-C13.
- Catena di viste con le colonne non aggiornate, nominate insieme: si aggiornano nell'ordine delle
  dipendenze, come le altre scritture → 13-C06.
- Colonne che differiscono solo per l'ordine o per le maiuscole → non sono diverse (spec 07): nessun
  avviso e niente da aggiornare → 13-C07.
- `--refresh` con un nome senza file → errore d'uso (2), come oggi.
- `--refresh` insieme a `--dry-run` → il piano mostra `refresh` e non scrive → 13-C23.
- Vista non valida o rifiutata nello stesso piano → nessuna scrittura, nemmeno per le colonne (spec
  07, tutto o niente).
- Conflitto: il nome è di una tabella o di un oggetto che non è una vista standard → rifiutata come
  oggi; `--refresh` non lo supera → 13-C08.
- Due aggiornamenti ravvicinati della stessa vista rifiutati da BigQuery per limite di frequenza →
  scrittura fallita, 5; si rilancia più tardi → 13-C12.
- Vista già aggiornata una volta con `--refresh` e di nuovo indietro dopo un altro cambiamento a
  monte → si aggiorna ancora → 13-C17.
- Vista a valle con SQL che non si analizza o in SQL legacy → avviso della spec 07, nessun confronto
  di colonne → 13-C13.
- Controllo delle viste a valle non riuscito per un errore di BigQuery o di rete → come nella spec
  07 (5), senza confronto delle colonne → 13-C13.

## Dati personali e segreti

Passano nomi e tipi di colonne, che non sono dati personali ma possono essere nomi di campi di un
ente: compaiono a video e nel JSON, perché sono ciò che la persona deve valutare, e mai nei log.
Nessuna riga viene letta: le prove a secco e le letture di metadati non restituiscono dati. Su
BigQuery si scrive ciò che scrive già la spec 07: SQL, descrizione e impronta. Lo strumento non
conserva nulla in locale.

Il test di integrazione usa viste di prova che non leggono il datamart e non stampa nomi o
identificativi reali (RNF-003).

## Requisiti nuovi

Nessuno. Con il task di chiusura:

- RF-017 si precisa: l'avviso sulle colonne distingue il file che le cambierebbe dalle colonne non
  aggiornate, indica il rimedio e arriva anche come dato nel JSON;
- RF-019 si precisa: il piano prova a secco anche le viste uguali al file e segnala le colonne non
  aggiornate; `--refresh`, solo con i nomi, le fa aggiornare con una scrittura sul posto che lascia
  il SQL uguale al file; azione `refresh`, esiti `refreshed` e `stale`;
- RF-020 si precisa: dopo la pubblicazione il comando segnala le viste a valle con le colonne non
  aggiornate, senza scriverle;
- RNF-004 si precisa, senza allentarlo: aggiornare le colonne è sostituire una vista che ha un file,
  nominata, gestita o indicata con `--adopt` o `--force`;
- §2 del PRD: gli attori di `views deploy` si confermano per questo ambito;
- il registro del PRD dice, alla voce della spec 12, che «primo uso e scoperta dei comandi restano
  alla spec 13»: il numero 13 è ora di questa spec e quel rimando va corretto in «una spec
  successiva».

## Fuori ambito

- `views check --published`: non confronta le colonne, come oggi.
- Cambiare `catalog schema` e `preview`: continuano a usare le colonne che BigQuery riporta; solo
  una nota in documentazione.
- Aggiornare le colonne in automatico, o di viste non nominate, comprese quelle a valle.
- Viste pubblicate senza file: mai scritte.
- Stabilire se un cambiamento di colonne è voluto, e correggere il SQL delle viste: resta a chi
  scrive i file.
- Sapere chi usa le colonne vecchie fuori dal dataset personalizzato (report, fogli, script).
- Descrizioni delle colonne, eliminazioni e ripristino della versione precedente, come nella spec 07.

## Decisioni

| Decisione | Alternative scartate | Motivo |
|---|---|---|
| Fare sia l'avviso sia il rimedio, in una spec | Lasciare com'è; solo avviso e documentazione | Il caso si è presentato su viste vere; senza rimedio resta la console, fuori dallo strumento |
| Rimedio come opzione `--refresh` di `views deploy`, solo con i nomi | Aggiornare in automatico nel piano; un comando `views refresh` | È una scrittura scelta vista per vista, come `--adopt` e `--force`; riusa piano, conferma, ordine ed errori |
| Senza `--refresh` la vista resta `unchanged`, con avviso e colonne | Azione nuova anche senza l'opzione; nessun avviso in `deploy` | `check` e `deploy` dicono la stessa cosa; chi non chiede nulla non ottiene scritture in più |
| Il piano prova a secco anche le viste uguali al file | Provare solo quelle nominate con `--refresh` | Solo così l'avviso compare in `deploy`; la prova è gratuita, il costo è il tempo |
| La prova di una vista uguale al file non ne cambia l'azione | Darla per non valida se la prova è rifiutata | Una vista invariata e rotta oggi non ferma il piano: dire che è rotta spetta a `views check` |
| Colonne non aggiornate quando il SQL è uguale, qualunque sia la descrizione | File uguale in tutto alla pubblicata | Scrivere la sola descrizione non fa ricalcolare le colonne: la causa è la stessa |
| Con `--refresh` e descrizione diversa: una scrittura sola, azione `refresh` | `replace` e poi un secondo lancio | Chi ha nominato la vista ottiene ciò che ha chiesto con una conferma |
| Vista già aggiornata nominata con `--refresh`: nessuna scrittura | Riscrivere comunque; errore d'uso | Nessuna scrittura inutile; uno script può nominarla sempre |
| Vista non gestita: `--refresh` da solo scrive il contrassegno e avvisa | Contrassegno e colonne insieme | Riscrivere il SQL di una vista non gestita resta una scelta esplicita, dentro RNF-004 senza ADR |
| Dopo la scrittura una rilettura; se le colonne sono vecchie esito `stale`, senza errore | Fermarsi con un errore; non rileggere; `refreshed` con un avviso | Il comportamento di BigQuery non è documentato: l'esito dice ciò che si è visto, e chi legge il JSON lo distingue senza leggere gli avvisi |
| Rilettura non riuscita: `refreshed` con avviso | Esito incerto e stop | La scrittura è riuscita; manca solo la conferma, che `views check` può dare |
| Viste a valle: solo avviso con il rimedio | Aggiornarle nello stesso piano; non dire nulla | Nessuna vista si scrive senza essere stata nominata (spec 07) |
| JSON di `check`: `columns` e `stale_schema`, testo conservato | Solo testo in `warnings` | Uno script o un agente non deve interpretare una frase |
| `check --published`, `catalog schema` e `preview` invariati | Confronto anche lì; prova a secco in `catalog schema` | Ambito contenuto; una nota in documentazione basta a spiegare ciò che si vede |
| Il SQL inviato differisce da quello pubblicato solo in ciò che la regola dei testi uguali ignora | Inviare lo stesso testo; cambiare il file | Provato dal vivo: lo stesso testo non fa ricalcolare le colonne; così `diff` e contrassegno restano validi. Il modo lo fissa il piano |
| La prova dal vivo sta nel test di integrazione che già scrive | Solo BigQuery simulato | Il simulato non può dire che cosa fa BigQuery; variabile, prefisso e pulizia sono quelli della spec 07 |

## Verifica manuale

13-C17 non si può dimostrare con BigQuery simulato, perché riguarda ciò che BigQuery fa davvero. Lo
dimostra il test di integrazione che scrive, lanciato dal maintainer con la variabile che autorizza
le scritture (RNF-009): usa viste con il prefisso riservato che non leggono il datamart, distanzia
gli aggiornamenti della stessa vista per non incontrare il limite di frequenza ed elimina solo ciò
che ha creato. L'esito si annota in `tasks.md`.

Se il test mostra che BigQuery non ricalcola le colonne nel modo scelto dal piano, ci si ferma e si
torna al piano prima di chiudere la spec.

Tutti gli altri criteri si dimostrano con test automatici.

## Domande aperte

Nessuna.
