# API della lettura { #reading-api }

Query, prove a secco e anteprime del datamart, come le usano i comandi `query` e `preview`; si
veda la [guida alla lettura](../usage/reading.md). I docstring sono in italiano, come il resto
del codice sorgente.

Le funzioni sollevano `ConfigurationError`, `AuthenticationError`, `BigQueryError` e, per la
lettura, `QueryRejectedError`, `CostLimitError`, `PreviewError` e `FieldSelectionError`, tutte
derivate da `DtmError` e documentate con l'[API della configurazione](config.md#pynteracta_dtm.exceptions).

::: pynteracta_dtm.reading
