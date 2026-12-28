# pynteracta-dtm

*Versione inglese: [README.md](https://github.com/simodalla/pynteracta-dtm/blob/main/README.md).*

Libreria Python e client a riga di comando, non ufficiali e di terze parti, per il datamart
BigQuery che la piattaforma Interacta™ mette a disposizione dei propri clienti.

Affianca [`pynteracta`](https://github.com/simodalla/pynteracta), il client non ufficiale
dell'API REST di Interacta.

> **Progetto non ufficiale.** `pynteracta-dtm` non è affiliato, approvato o supportato dal
> produttore di Interacta. Interacta™ è un marchio del rispettivo proprietario. Lo si usa a
> proprio rischio.

## Stato

Fase iniziale. La versione attuale offre il comando `pynteracta-dtm` con `--version` e `--help`;
i comandi `config`, che gestiscono i profili di configurazione (progetto BigQuery, dataset, OAuth
client, tetto ai byte fatturati); i comandi `auth`: `auth login` fa l'accesso a Google con
l'OAuth client del proprio ente e tiene la sessione nel portachiavi di sistema (su un server, in
un file a permessi stretti se il profilo lo chiede), `auth status` e `auth logout` la controllano
e la chiudono; e i comandi `catalog`: `catalog list` elenca tabelle e viste dei dataset,
`catalog schema` mostra le colonne di una di esse, `catalog fields` fa corrispondere le colonne
di una vista per community ai campi di Interacta, con le loro etichette su richiesta. `query`
esegue query SQL di sola lettura sotto il tetto ai byte fatturati, e `preview` mostra alcune
righe di una tabella o di una vista senza le colonne che il profilo nasconde; tutti e due
esportano le righe in CSV, JSON, YAML (extra `[yaml]`) o Parquet (extra `[parquet]`, oppure
`[export]` per entrambi). `tasks list` elenca i task di ogni community come record tipizzati,
con filtri su stato, community, assegnatario, post e date, e `tasks get` ne mostra uno; i nomi
degli assegnatari arrivano solo su richiesta. Le viste personalizzate si possono tenere come
file SQL: `content init` prepara la cartella, `views pull` importa le viste pubblicate,
`views check` controlla senza costi che funzionino, `views diff` confronta i file con ciò che è
pubblicato, `views deploy` le pubblica dopo aver mostrato un piano e chiesto conferma, e `guide`
stampa una guida per i coding agent. Una vista si può copiare in una tabella del
dataset personalizzato, sostituita a ogni esecuzione o tenuta come storico giornaliero:
`tables check` controlla le dichiarazioni e `tables materialize` scrive le tabelle. Viste e
tabelle si possono scrivere in file CSV, JSON, YAML o Parquet per i programmi che non leggono
BigQuery, anche con il giorno nel nome del file: `export check` controlla le dichiarazioni ed
`export run` scrive i file.
Ogni comando che stampa dati scrive una tabella o JSON: `--output` va prima o dopo il comando, e
`PYNTERACTA_DTM_OUTPUT` sceglie il formato una volta sola. `--fields` sceglie i campi di `tasks` e
`preview`, e a terminale una riga mostra l'avanzamento delle operazioni lunghe.
Le stesse funzioni sono disponibili da Python. Si vedano la
[guida alla configurazione](https://simodalla.github.io/pynteracta-dtm/it/getting-started/configuration/),
la [guida all'autenticazione](https://simodalla.github.io/pynteracta-dtm/it/getting-started/authentication/),
la [guida al catalogo](https://simodalla.github.io/pynteracta-dtm/it/usage/catalog/),
la [guida alla lettura](https://simodalla.github.io/pynteracta-dtm/it/usage/reading/),
la [guida ai task](https://simodalla.github.io/pynteracta-dtm/it/usage/tasks/),
la [guida alle viste](https://simodalla.github.io/pynteracta-dtm/it/usage/views/),
la [guida alle tabelle](https://simodalla.github.io/pynteracta-dtm/it/usage/tables/) e la
[guida alle esportazioni](https://simodalla.github.io/pynteracta-dtm/it/usage/exports/). Le
funzioni previste arrivano una alla volta.

## Installazione

Il pacchetto è su [PyPI](https://pypi.org/project/pynteracta-dtm/) e richiede Python 3.12 o
successivo. Con [`uv`](https://docs.astral.sh/uv/), come comando disponibile nel `PATH`:

```bash
uv tool install pynteracta-dtm
pynteracta-dtm --version
```

La [guida di installazione](https://simodalla.github.io/pynteracta-dtm/it/getting-started/installation/)
spiega anche `pipx` e `pip`, gli extra facoltativi per YAML e Parquet, e come installare una versione
precisa su un server.

## Documentazione

La documentazione è pubblicata su <https://simodalla.github.io/pynteracta-dtm/it/>.

## Contribuire

[CONTRIBUTING.md](https://github.com/simodalla/pynteracta-dtm/blob/main/CONTRIBUTING.md), in inglese,
descrive l'ambiente di sviluppo, i controlli da eseguire e le convenzioni dei commit.

## Licenza

[Apache-2.0](https://github.com/simodalla/pynteracta-dtm/blob/main/LICENSE).
