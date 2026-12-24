# API delle viste { #views-api }

Il repository dei contenuti e le viste personalizzate tenute come file, come li usano i comandi
`content`, `views` e `guide`, e la loro pubblicazione con `views deploy`; si veda la
[guida alle viste](../usage/views.md). I docstring sono in italiano, come il resto del codice
sorgente.

Le funzioni sollevano `ConfigurationError`, `AuthenticationError`, `BigQueryError` e, per le
viste, `UnknownViewError` e `ViewFileError`. La pubblicazione aggiunge `DeployOptionError`,
`DeployPlanError`, `DeployStoppedError` e `UncertainWriteError`. Derivano tutte da `DtmError` e
sono documentate con l'[API della configurazione](config.md#pynteracta_dtm.exceptions).

::: pynteracta_dtm.content

::: pynteracta_dtm.views

::: pynteracta_dtm.deploy
