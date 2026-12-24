# API delle tabelle { #tables-api }

Le dichiarazioni delle tabelle materializzate e la loro materializzazione, come le usano i
comandi `tables`; si veda la [guida alle tabelle](../usage/tables.md). I docstring sono in
italiano, come il resto del codice sorgente.

Le funzioni sollevano `ConfigurationError`, `AuthenticationError`, `BigQueryError` e
`UnknownTableError`. La materializzazione aggiunge `MaterializePlanError`,
`MaterializeStoppedError` e `UncertainMaterializeError`. Derivano tutte da `DtmError` e sono
documentate con l'[API della configurazione](config.md#pynteracta_dtm.exceptions).

::: pynteracta_dtm.tables

::: pynteracta_dtm.materialize
