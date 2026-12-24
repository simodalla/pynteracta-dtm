# API delle esportazioni { #exports-api }

Le dichiarazioni delle esportazioni e la scrittura dei loro file, come le usano i comandi
`export`; si veda la [guida alle esportazioni](../usage/exports.md). I docstring sono in
italiano, come il resto del codice sorgente.

Le funzioni sollevano `ConfigurationError`, `AuthenticationError`, `BigQueryError` e
`UnknownExportError`. L'esecuzione di un piano aggiunge `ExportPlanError` ed
`ExportStoppedError`. Derivano tutte da `DtmError` e sono documentate con
l'[API della configurazione](config.md#pynteracta_dtm.exceptions).

::: pynteracta_dtm.exports

::: pynteracta_dtm.export_run
