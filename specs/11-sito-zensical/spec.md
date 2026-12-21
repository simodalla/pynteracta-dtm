# 11 – Sito della documentazione con Zensical, in inglese e in italiano

Stato: approvata
Branch: `spec_11_sito-zensical`
Requisiti del PRD: RNF-011 (precisato dall'[ADR 0003](../adr/0003-sito-della-documentazione-con-zensical-bilingue.md)); toccati RNF-003 e RNF-010
Dipende da: [ADR 0003](../adr/0003-sito-della-documentazione-con-zensical-bilingue.md) (accettato); nessuna spec

## Scopo

Il sito pubblico della documentazione è costruito da Zensical invece che da Material for MkDocs,
che arriva a fine vita il 2027-05-05, ed esiste in inglese alla radice e in italiano sotto `/it/`,
con lo stesso impianto del sito di `pynteracta`. Le guide sono raggruppate in sezioni e i vecchi
indirizzi portano alle pagine nuove. Chi scrive la documentazione ha un solo comando che
costruisce le due lingue, blocca link e ancore rotti e blocca le traduzioni che divergono
dall'inglese, README compreso.

## Comportamento attuale

- `uv run mkdocs build --strict` costruisce il sito con il tema Material, variante unica, in sola
  lingua inglese. Lo stesso comando gira nel job `docs` di `ci.yml`, in `docs.yml` (che pubblica
  `site/` su GitHub Pages a ogni push su `main`) e nei controlli di verifica aggiuntivi della
  Configurazione SDD. Link e ancore rotti fanno fallire la build.
- Il sito ha 19 pagine e la `404.html`:
  - la home alla radice;
  - 9 guide sciolte alla radice: `installation/`, `configuration/`, `authentication/`,
    `catalog/`, `reading/`, `tasks/`, `views/`, `tables/`, `exports/`;
  - 9 pagine del riferimento API sotto `api/` (`config`, `auth`, `catalog`, `reading`, `export`,
    `tasks`, `views`, `tables`, `exports`), ciascuna con un breve testo introduttivo in inglese e
    gli oggetti generati da mkdocstrings dai docstring, che sono in italiano.
- Il menu ha le 10 pagine in fila e la sezione "API reference" con titoli uguali a quelli delle
  guide (Configuration, Authentication, Catalog…).
- Nessuna pagina ha una traduzione. Non esistono script del sito né partial del tema sovrascritti.
- Il `README.md`, in inglese, rimanda a 8 guide con gli URL pubblici di oggi e alla home del sito.
- `CONTRIBUTING.md` indica `uv run mkdocs serve` per l'anteprima in locale.
- `pyproject.toml` dichiara `mkdocs-material` e `mkdocstrings[python]` nel gruppo dev.

## Comportamento

### Chi legge il sito

Il sito è in due lingue: inglese alla radice, italiano sotto `/it/`, con le stesse pagine nello
stesso ordine. Un selettore di lingua nell'intestazione porta alla stessa pagina nell'altra
lingua, e i tag `<link rel="alternate" hreflang>` dell'head, letti dai motori di ricerca, fanno
lo stesso. Ogni pagina italiana dichiara la lingua italiana e ha la descrizione italiana del sito.

L'aspetto è quello predefinito di Zensical (variante `modern`), con la palette indigo di oggi.
Non c'è la riga delle tab: tutta la navigazione sta nel menu laterale, con le sezioni
richiudibili. Aprendo una pagina di una sezione è aperta solo quella sezione; sulla home nessuna.

Il menu, in inglese e in italiano:

| Voce inglese | Voce italiana | Pagina | URL |
|---|---|---|---|
| Home | Home | home | `/` |
| Getting started | Per iniziare | sezione | |
| Installation | Installazione | installazione | `/getting-started/installation/` |
| Configuration | Configurazione | configurazione | `/getting-started/configuration/` |
| Authentication | Autenticazione | autenticazione | `/getting-started/authentication/` |
| Usage | Uso | sezione | |
| Catalog | Catalogo | catalogo | `/usage/catalog/` |
| Reading | Lettura | lettura | `/usage/reading/` |
| Tasks | Task | task | `/usage/tasks/` |
| Views | Viste | viste | `/usage/views/` |
| Tables | Tabelle | tabelle | `/usage/tables/` |
| Exports | Esportazioni | esportazioni | `/usage/exports/` |
| API reference | Riferimento API | sezione | |
| `config` | `config` | API della configurazione | `/api/config/` |
| `auth` | `auth` | API dell'autenticazione | `/api/auth/` |
| `catalog` | `catalog` | API del catalogo | `/api/catalog/` |
| `reading` | `reading` | API della lettura | `/api/reading/` |
| `export` | `export` | API dei formati di export | `/api/export/` |
| `tasks` | `tasks` | API dei task | `/api/tasks/` |
| `views` | `views` | API delle viste | `/api/views/` |
| `tables` | `tables` | API delle tabelle | `/api/tables/` |
| `exports` | `exports` | API delle esportazioni | `/api/exports/` |

Gli URL italiani sono gli stessi con `/it` davanti. Le voci del riferimento API hanno il nome
corto della pagina, uguale nelle due lingue; il titolo della pagina resta quello di oggi.

Le 9 guide cambiano indirizzo. Ogni vecchio indirizzo (`/configuration/` e gli altri 8) resta
raggiungibile e porta alla pagina nuova (`/getting-started/configuration/`), conservando
l'ancora richiesta; vale anche sotto `/it/` (`/it/configuration/` →
`/it/getting-started/configuration/`). I vecchi indirizzi non compaiono nella sitemap né nella
ricerca. Le pagine del riferimento API e la home non cambiano indirizzo, e nessuna ancora cambia.

Il testo italiano copre tutta la parte descrittiva: home, guide e introduzione delle pagine API.
Gli oggetti del riferimento API sono uguali nelle due lingue, perché vengono dai docstring, già in
italiano. Nel testo italiano:

- il lessico è quello del PRD: vista, tabella, profilo, portachiavi, repository dei contenuti,
  esportazione, anteprima, campo, community;
- restano in inglese i termini tecnici senza un uso italiano corrente (dataset, query, job,
  token, OAuth client, BigQuery, datamart, schema) e, sempre, i nomi di comandi, opzioni, chiavi
  di configurazione, variabili d'ambiente, classi, funzioni ed eccezioni;
- i blocchi di codice restano identici, tranne i commenti, che si traducono; l'output della CLI
  resta in inglese, com'è;
- i titoli tradotti mantengono l'ancora inglese, così un link con un'ancora vale nelle due lingue;
- nelle pagine italiane i rimandi al riferimento API portano alla copia sotto `/it/`.

Una pagina inglese che in futuro nascesse senza traduzione compare sotto `/it/` con il testo
inglese.

### Chi legge il README

`README.md` resta in inglese, `README.it.md` è la sua traduzione. Tutti e due si aprono con un
rimando all'altro. I link al sito puntano agli indirizzi nuovi delle pagine, non ai redirect:
quelli del `README.md` alle pagine inglesi, quelli del `README.it.md` alle pagine sotto `/it/`.
Nessun link del README porta ai file di `docs/` su GitHub.

### Chi scrive la documentazione

Un solo comando, uno script del progetto, in ordine:

1. confronta ogni pagina italiana con la sua pagina inglese, e `README.it.md` con `README.md`;
   controlla i titoli italiani della navigazione;
2. costruisce il sito inglese con `--strict`;
3. costruisce il sito italiano con `--strict`, dentro `/it/` del sito inglese;
4. finisce con codice 0 solo se tutto è passato, altrimenti con codice diverso da 0 e i problemi
   elencati.

Lo script va avanti anche dopo un problema: confronto e build riportano i propri problemi nella
stessa esecuzione.

Il confronto delle lingue considera divergente una traduzione quando:

- i titoli non coincidono con quelli inglesi per livello e ancora, nello stesso ordine; nel
  README solo per livello, perché GitHub e PyPI non leggono le ancore esplicite `{ #id }` e i
  titoli italiani del README hanno ancore italiane;
- i blocchi di codice non coincidono per numero, ordine e linguaggio dichiarato; il contenuto può
  differire, per esempio nei commenti tradotti;
- gli indirizzi dei link non sono gli stessi dell'inglese, ciascuno lo stesso numero di volte,
  esterni compresi; l'ordine può cambiare. Nel README un link a una pagina del sito sotto `/it/`
  vale come il link alla stessa pagina inglese, e il rimando all'altro README vale come il suo
  gemello.

Il confronto blocca anche:

- un file `.it.md` senza la pagina inglese corrispondente;
- una voce della navigazione senza il titolo italiano; la tabella dei titoli italiani elenca ogni
  voce, anche quelle che restano uguali.

Una pagina inglese senza traduzione è ammessa.

Un errore trovato dalla build italiana è riportato col percorso del file sorgente (per esempio
`docs/usage/views.it.md`) e con la riga. L'output di Zensical non è filtrato per il resto. I
messaggi dello script sono in inglese, come quelli di Zensical e di `scripts/check_dist.py`.

Un redirect verso una pagina che non esiste fa fallire la build. Un elenco degli indirizzi
pubblicati, nelle due lingue, è la memoria degli URL da non rompere: dalla chiusura di questa
spec non se ne toglie nulla, e un test controlla che ognuno esista come pagina o come redirect.

Il comando unico prende il posto di `uv run mkdocs build --strict` nel job `docs` di `ci.yml`, in
`docs.yml` e, alla chiusura, nei controlli di verifica aggiuntivi della Configurazione SDD. Il
confronto delle lingue gira anche da solo come hook locale di pre-commit, quando cambiano pagine
di `docs/`, `mkdocs.yml`, `README.md` o `README.it.md`.

Per l'anteprima in locale lo script costruisce le due lingue e le serve su `127.0.0.1`, senza
ricarica automatica; `zensical serve` resta disponibile per le pagine inglesi con la ricarica
automatica. `CONTRIBUTING.md` spiega i due modi, il comando unico e la regola delle traduzioni.

Le dipendenze di sviluppo cambiano così: esce `mkdocs-material`; entra Zensical, bloccato alla
minore (`zensical ~= 0.1.7`); mkdocstrings resta.

## Criteri di accettazione

| Id | Criterio | Requisiti |
|---|---|---|
| 11-C01 | Quando il comando unico costruisce il sito, `site/` contiene alla radice le 19 pagine della tabella del menu agli URL indicati, sotto `site/it/` le stesse 19 pagine, le due `404.html` e i 18 redirect dei vecchi indirizzi delle guide, e nessun'altra pagina HTML; né `site/` né le sitemap né gli indici di ricerca contengono pagine il cui URL finisce in `.it/`. | RNF-011 |
| 11-C02 | Quando il comando unico costruisce il sito, ogni pagina sotto `site/it/` ha `lang="it"` e la descrizione italiana di `mkdocs.yml`; una pagina con un `.it.md` ha il testo del file italiano. | RNF-011 |
| 11-C03 | Quando il comando unico costruisce il sito, gli id dei titoli di ogni pagina sotto `site/it/` sono gli stessi, nello stesso ordine, degli id della pagina inglese corrispondente. | RNF-011 |
| 11-C04 | Quando il comando unico costruisce il sito, ogni rimando a un oggetto del riferimento API in una pagina sotto `site/it/` punta a una pagina sotto `/it/`, e nessun rimando resta irrisolto, in tutte e due le lingue. | RNF-011 |
| 11-C05 | Quando il comando unico costruisce il sito, in ogni pagina il selettore di lingua e i tag `<link rel="alternate" hreflang>` puntano alla stessa pagina nell'altra lingua (`usage/views/` → `it/usage/views/` e ritorno), non alla home né a un redirect. | RNF-011 |
| 11-C06 | Quando una pagina inglese ha un link a una pagina o a un'ancora inesistenti, il comando unico finisce con codice diverso da 0 e l'output nomina la pagina. | RNF-011 |
| 11-C07 | Quando una pagina italiana (`.it.md`) ha un link o un'ancora rotti che la pagina inglese non ha, il comando unico finisce con codice diverso da 0 e l'output nomina `docs/<percorso>.it.md` con la riga del problema. | RNF-011 |
| 11-C08 | Quando i titoli di una pagina italiana differiscono da quelli inglesi per numero, livello, ancora o ordine, il confronto delle lingue finisce con codice diverso da 0 e l'output nomina la pagina e il primo titolo diverso. | RNF-011 |
| 11-C09 | Quando i blocchi di codice di una pagina italiana differiscono da quelli inglesi per numero, ordine o linguaggio dichiarato, il confronto delle lingue finisce con codice diverso da 0 e nomina la pagina; quando differiscono solo nel contenuto (un commento tradotto), il confronto passa. | RNF-011 |
| 11-C10 | Quando gli indirizzi dei link di una pagina italiana differiscono da quelli inglesi, anche solo nel numero di volte che un indirizzo compare o in un link esterno, il confronto delle lingue finisce con codice diverso da 0 e nomina la pagina e l'indirizzo; quando cambia solo l'ordine, il confronto passa. | RNF-011 |
| 11-C11 | Quando esiste un file `.it.md` senza la pagina inglese corrispondente, il confronto delle lingue finisce con codice diverso da 0 e nomina il file; quando una pagina inglese non ha la traduzione, il confronto passa e la pagina compare sotto `/it/` con il testo inglese. | RNF-011 |
| 11-C12 | Quando una voce della navigazione di `mkdocs.yml` non ha il titolo nella tabella italiana, il comando unico finisce con codice diverso da 0 e nomina la voce; una voce con il titolo italiano uguale a quello inglese passa. | RNF-011 |
| 11-C13 | Quando `README.it.md` differisce da `README.md` per titoli (numero, livello o ordine; le ancore no), blocchi di codice o indirizzi dei link, con le regole di 11-C09 e 11-C10, il confronto delle lingue finisce con codice diverso da 0 e nomina `README.it.md`; un link a una pagina del sito sotto `/it/` al posto della stessa pagina inglese, e il rimando all'altro README, non sono una differenza. | RNF-011 |
| 11-C14 | Quando si committa una modifica a `docs/`, `mkdocs.yml` o a uno dei due README che rende divergente una traduzione, l'hook di pre-commit del confronto delle lingue fallisce e il commit non avviene; senza divergenze l'hook passa. | RNF-011, RNF-010 |
| 11-C15 | `pyproject.toml` non dichiara `mkdocs-material` e dichiara `zensical ~= 0.1.7` nel gruppo dev; `mkdocs.yml` non ha il plugin `i18n`, ha `theme.variant: modern` e tra le `features` del tema non ha `navigation.tabs`, `navigation.sections` né `navigation.expand`. | RNF-011 |
| 11-C16 | Il job `docs` di `ci.yml` e il workflow `docs.yml` lanciano il comando unico al posto di `mkdocs build --strict`, e `docs.yml` pubblica `site/` con dentro `it/`. | RNF-011, RNF-010 |
| 11-C17 | Quando si lancia il comando di anteprima dello script, il sito delle due lingue è costruito e servito su `127.0.0.1`: una richiesta a `/` e una a `/it/` rispondono con la home della lingua. | RNF-011 |
| 11-C18 | Quando il comando unico costruisce il sito, ogni URL dell'elenco degli indirizzi pubblicati (quelli di oggi e quelli nuovi, nelle due lingue) esiste come pagina o come redirect; se un indirizzo dell'elenco manca, il test fallisce e lo nomina. | RNF-011 |
| 11-C19 | Quando si apre il vecchio indirizzo di una guida spostata, il redirect porta al nuovo indirizzo della stessa pagina nella stessa lingua (`configuration/` → `getting-started/configuration/`, `it/configuration/` → `it/getting-started/configuration/`) e conserva l'ancora richiesta; la pagina di arrivo esiste. | RNF-011 |
| 11-C20 | Quando un redirect di `mkdocs.yml` punta a una pagina inesistente, il comando unico finisce con codice diverso da 0. | RNF-011 |
| 11-C21 | Quando il comando unico costruisce il sito, i 9 vecchi indirizzi delle guide non compaiono nelle sitemap né negli indici di ricerca delle due lingue, e gli indirizzi nuovi vi compaiono. | RNF-011 |
| 11-C22 | Quando il comando unico costruisce il sito, il menu ha le sezioni e le pagine della tabella del menu, in quell'ordine, con i titoli inglesi alla radice e quelli italiani sotto `/it/`. | RNF-011 |
| 11-C23 | Quando si apre una pagina di una sezione, nel menu è aperta solo quella sezione; nella home non ne è aperta nessuna. | RNF-011 |
| 11-C24 | Nessun link dei due README punta a `docs/` su GitHub; ogni link di `README.md` al sito pubblicato corrisponde a una pagina inglese costruita, non a un redirect, e a un'ancora che vi esiste, e ogni link di `README.it.md` al sito fa lo stesso con una pagina sotto `/it/`; ciascun README rimanda all'altro prima del primo titolo di secondo livello. | RNF-011 |
| 11-C25 | Sulla documentazione del repository alla chiusura della spec, ogni pagina di `docs/` ha il suo `.it.md`, `README.it.md` esiste e il comando unico finisce con codice 0. | RNF-011, RNF-003 |

## Casi limite

- Pagina inglese nuova senza traduzione → ammessa, in `/it/` in inglese (11-C11).
- `.it.md` rimasto dopo aver spostato o tolto la pagina inglese → bloccato (11-C11).
- Guida spostata senza la sua traduzione → `.it.md` orfano, confronto fallito (11-C11).
- Voce o sezione nuova della navigazione senza titolo italiano → bloccata (11-C12).
- Titolo italiano di una guida uguale a una voce API → impossibile: le voci API hanno il nome
  corto della pagina, scritto come codice, diverso da ogni titolo di guida (11-C22).
- Commento tradotto in un blocco di codice → ammesso (11-C09).
- Link con un'ancora che esiste in inglese ma non nella pagina italiana → bloccato dal confronto
  dei titoli (11-C08) e dalla build italiana (11-C07).
- Link interno rimasto al vecchio percorso di un file → build `--strict` fallita (11-C06,
  11-C07).
- Link del `README.it.md` a una pagina inglese invece che alla sua gemella `/it/` → non è una
  divergenza per il confronto (11-C13), ma il controllo dei link del README lo blocca (11-C24).
- Link del README a un vecchio indirizzo, cioè a un redirect → bloccato (11-C24).
- Vecchio indirizzo con un'ancora → l'ancora passa alla pagina nuova (11-C19). Senza JavaScript
  il redirect porta alla pagina ma perde l'ancora: è il comportamento della pagina di redirect di
  Zensical.
- Redirect verso una pagina rinominata → comando unico fallito (11-C20).
- Pagina spostata o tolta in futuro senza redirect → test degli indirizzi pubblicati fallito
  (11-C18).
- Errore nel testo di una pagina non tradotta → lo segnala la build inglese; se lo segnala anche
  la build italiana, il percorso riportato è quello della pagina inglese (11-C07).
- Più problemi in più pagine → riportati tutti nella stessa esecuzione (11-C06, 11-C07, 11-C08).
- Cartella italiana assemblata rimasta da un'esecuzione precedente → rigenerata da capo a ogni
  esecuzione e mai versionata, così una pagina tolta non sopravvive (11-C01, 11-C11).
- Zensical assente o di un'altra minore → il comando fallisce all'avvio; la minore è bloccata da
  `pyproject.toml` e `uv.lock` (11-C15).

## Dati personali e segreti

Non pertinente per i dati: il sito pubblica solo documentazione del repository, la build non
legge credenziali né dati personali e lo script non scrive log. Le traduzioni seguono RNF-003 e
l'ADR 0002 come le pagine inglesi: valori di esempio finti e riconoscibili, nomi di viste e
colonne della piattaforma ammessi, nessun nome di progetto, dataset, campo o valore di un ente
(11-C25 chiede che la documentazione alla chiusura sia quella del repository, rivista con questa
regola).

## Requisiti nuovi

Nessuno: RNF-011 è già precisato dall'ADR 0003.

## Fuori ambito

- Supporto multilingua nativo di Zensical: oggi non c'è; quando ci sarà, una spec potrà togliere
  lo script senza un nuovo ADR, purché URL, ancore e controlli restino gli stessi.
- Formato di configurazione nativo di Zensical (`zensical.toml`): `mkdocs.yml` resta la fonte.
- Traduzione inglese dei docstring: il riferimento API resta con i docstring in italiano nelle
  due lingue.
- Interfaccia della CLI e `CONTRIBUTING.md` in italiano (ADR 0003).
- Riallineamento automatico con lo script di `pynteracta`: le correzioni di là si riportano a
  mano, con una spec.
- Cambi d'aspetto oltre alla variante `modern` e alla palette di oggi (logo, colori, font).
- La traduzione obbligatoria delle pagine future: resta ammessa la pagina senza traduzione.

## Decisioni

| Decisione | Alternative scartate | Motivo |
|---|---|---|
| Sezioni "Getting started" (`getting-started/`) e "Usage" (`usage/`), riferimento API a `api/` | Guide d'uso sotto `guides/`; tre sezioni (lettura e gestione dei contenuti separate) | Stessa forma del sito di `pynteracta` (RNF-011); separa il primo avvio dall'uso quotidiano. |
| Voci API del menu col nome corto della pagina (`config`, `auth`…), uguale nelle due lingue | Voci API tradotte; titoli italiani legati alla pagina invece che al testo | I titoli delle guide e delle voci API oggi coincidono, e lo script traduce per testo: i nomi di codice evitano il conflitto senza cambiare lo script di `pynteracta`. Il maintainer vuole le voci API in inglese. |
| Pagina inglese senza traduzione ammessa, in inglese sotto `/it/`; `.it.md` orfano bloccato | Traduzione obbligatoria; solo un avviso | Scelta del maintainer: stesso comportamento di `pynteracta`. Alla chiusura tutte le pagine sono comunque tradotte (11-C25). |
| README confrontato come le pagine, bloccante | Nessun controllo; solo i link | Il README è la prima pagina che si legge e cambia a ogni spec: senza controllo le due versioni divergono. |
| Link al sito del `README.it.md` verso le pagine sotto `/it/`, uguali per il confronto alle gemelle inglesi | Stessi link del `README.md` | Chi legge in italiano arriva alle guide italiane. |
| Lessico del PRD per il testo italiano, termini tecnici e nomi di codice in inglese | Più inglese possibile | Stesse parole dei documenti del metodo e della comunicazione del progetto. |
| Commenti tradotti nei blocchi di codice; blocchi confrontati per numero, ordine e linguaggio | Blocchi identici al carattere | I commenti spiegano: vanno letti nella lingua della pagina. Comandi e output restano identici per regola di scrittura, non per controllo. |
| Anteprima con il comando dello script per le due lingue, più `zensical serve` per l'inglese | Solo lo script | `zensical serve` non vede il sito italiano, ma ha la ricarica automatica. |
| Override anche dei tag `hreflang` dell'head, oltre al selettore | Lasciarli sulle due home | Il sito è pubblico: i motori di ricerca vedono la pagina gemella giusta. |
| Errori della build italiana riportati col percorso del file sorgente | Nome del file assemblato | Chi legge la CI sa subito quale file aprire. |
| Titoli del README confrontati per numero, livello e ordine, senza le ancore (corretto durante 11-T02, 2026-12-21) | Ancore esplicite `{ #id }` come nelle pagine; ancore HTML `<a id>` | GitHub e PyPI mostrerebbero `{ #id }` come testo, e le ancore HTML rendono il README meno leggibile; il README non ha link interni ad ancore. |
| Messaggi dello script in inglese; commenti e docstring in italiano | Messaggi in italiano | Come Zensical e `scripts/check_dist.py`: l'output della CI resta in una lingua. |

## Verifica manuale

- Dopo il merge e il deploy di `docs.yml`: il sito pubblicato risponde agli indirizzi nuovi in
  inglese e sotto `/it/`, i vecchi indirizzi delle guide portano alle pagine nuove e il selettore
  di lingua porta alla stessa pagina nelle due direzioni. Non si può automatizzare prima della
  pubblicazione su GitHub Pages.
- Rilettura delle traduzioni: correttezza e naturalezza dell'italiano, lessico del PRD, nessun
  dato di un ente. Il confronto delle lingue controlla la struttura, non il senso.
- Un'occhiata all'aspetto (variante `modern`, palette indigo, menu): l'aspetto non si misura con
  un test.

## Domande aperte

Nessuna.
