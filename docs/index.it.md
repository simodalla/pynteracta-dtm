# pynteracta-dtm { #pynteracta-dtm }

`pynteracta-dtm` è una libreria Python e un client a riga di comando, non ufficiali e di terze
parti, per il datamart BigQuery che la piattaforma Interacta™ mette a disposizione dei propri
clienti. Affianca [`pynteracta`](https://github.com/simodalla/pynteracta), il client non ufficiale
dell'API REST di Interacta.

!!! warning "Progetto non ufficiale"

    Questo progetto non è affiliato, approvato né supportato dal produttore di Interacta.
    Interacta™ è un marchio del rispettivo titolare. Lo si usa a proprio rischio.

## A cosa serve { #what-it-is-for }

Il datamart espone, come tabelle e viste BigQuery, dati che l'API REST non offre in una forma
comoda per l'analisi. `pynteracta-dtm` punta a rendere questi dati facili da esplorare e da
riusare dal terminale, da Python e dai job pianificati:

- sfogliare dataset, tabelle e colonne del datamart;
- eseguire query di sola lettura con un tetto ai byte fatturati;
- tenere le viste personalizzate come file SQL sotto controllo di versione e pubblicarle nel
  dataset in cui il proprio ente può scrivere;
- materializzare ed esportare i risultati delle query.

## Stato del progetto { #project-status }

Il progetto è nelle prime fasi. La versione attuale fornisce il comando `pynteracta-dtm` con
`--version`, `--help`, i comandi `config`, che gestiscono i
[profili di configurazione](getting-started/configuration.md) (progetto BigQuery, dataset, OAuth
client, tetto ai byte fatturati), e i comandi `auth`: `auth login` esegue l'accesso a Google con
l'OAuth client del proprio ente, `auth status` e `auth logout` controllano e chiudono la sessione;
si veda [autenticazione](getting-started/authentication.md). I comandi `catalog` sfogliano il
datamart: `catalog list`, `catalog schema` e `catalog fields`, che associa le colonne di una vista
per community ai campi di Interacta; si veda [catalogo](usage/catalog.md). Il comando `query`
esegue query SQL di sola lettura entro il tetto ai byte fatturati, `preview` mostra alcune righe di
una tabella o di una vista senza le colonne che il profilo nasconde, ed entrambi esportano le righe
in CSV, JSON, YAML (extra `[yaml]`) o Parquet (extra `[parquet]`, oppure `[export]` per entrambi);
si veda [lettura](usage/reading.md). `tasks list` elenca i task di tutte le community come record
tipizzati, con filtri su stato, community, assegnatario, post e date, e `tasks get` ne mostra uno,
con i nomi degli assegnatari solo su richiesta; si veda [task](usage/tasks.md). Le viste
personalizzate si possono tenere come file SQL: `content init` prepara la cartella, `views pull`
importa le viste pubblicate, `views check` controlla senza costi che funzionino, `views diff`
confronta i file con ciò che è pubblicato, `views deploy` le pubblica dopo aver mostrato un piano e
chiesto conferma, e `guide` stampa una guida per i coding agent; si veda
[viste](usage/views.md). Una vista si può copiare in una tabella del dataset personalizzato,
sostituita a ogni esecuzione o tenuta come storico giornaliero: `tables check` controlla le
dichiarazioni e `tables materialize` scrive le tabelle dopo aver mostrato un piano; si veda
[tabelle](usage/tables.md). Viste e tabelle si possono scrivere su file per i programmi che non
leggono BigQuery, in CSV, JSON, YAML o Parquet, anche con il giorno nel nome: `export check`
controlla le dichiarazioni ed `export run` scrive i file; si veda
[esportazioni](usage/exports.md).
Ogni comando che stampa dati scrive una tabella o JSON, si veda
[configurazione](getting-started/configuration.md#output-format): `--output` va prima o dopo il comando, e
`PYNTERACTA_DTM_OUTPUT` sceglie il formato una volta sola. `--fields` sceglie i campi di `tasks` e
`preview`, e a terminale una riga mostra l'avanzamento delle operazioni lunghe.
Da Python, la libreria fornisce un client BigQuery autenticato e
le stesse funzioni per catalogo, query, task, esportazioni e viste. Le funzionalità elencate sopra
arrivano una alla volta; questa pagina si aggiorna man mano.

## Prossimi passi { #next-steps }

- [Installazione](getting-started/installation.md): installare il comando e controllare che
  funzioni.
- [Configurazione](getting-started/configuration.md): impostare un profilo per il proprio datamart.
- [Autenticazione](getting-started/authentication.md): accedere con `pynteracta-dtm auth login`.
- [Catalogo](usage/catalog.md): sfogliare tabelle, viste e campi del datamart.
- [Lettura](usage/reading.md): interrogare, vedere in anteprima ed esportare i dati.
- [Task](usage/tasks.md): elencare e mostrare i task di tutte le community, con campi tipizzati.
- [Viste](usage/views.md): tenere le viste personalizzate come file SQL, controllarle,
  confrontarle e pubblicarle.
- [Tabelle](usage/tables.md): copiare le viste in tabelle, sostituite a ogni esecuzione o tenute
  come storico giornaliero.
- [Esportazioni](usage/exports.md): scrivere viste e tabelle su file, anche un file al giorno.
- [Codice sorgente](https://github.com/simodalla/pynteracta-dtm): segnalazioni e contributi sono
  benvenuti; si veda `CONTRIBUTING.md` nel repository.
