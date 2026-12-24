# API del catalogo { #catalog-api }

Tabelle, viste, schemi e mappe dei campi del datamart, come li usano i comandi `catalog`; si veda
la [guida al catalogo](../usage/catalog.md). I docstring sono in italiano, come il resto del
codice sorgente.

Le funzioni sollevano `ConfigurationError`, `AuthenticationError`, `BigQueryError` e, per un
nome che non è una vista per community, `ViewNameError`, tutte derivate da `DtmError` e
documentate con l'[API della configurazione](config.md#pynteracta_dtm.exceptions).

::: pynteracta_dtm.catalog
