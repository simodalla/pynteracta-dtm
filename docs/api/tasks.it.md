# API dei task { #tasks-api }

La lettura tipizzata dei task, come la usano i comandi `tasks`; si veda la
[guida ai task](../usage/tasks.md). I docstring sono in italiano, come il resto del codice
sorgente.

Le funzioni sollevano `ConfigurationError`, `AuthenticationError`, `BigQueryError` e
`CostLimitError` come l'[API della lettura](reading.md), più `ViewSchemaError` quando una vista
non ha le colonne attese, `TaskNotFoundError` da `get_task`, `TaskFilterError` per un filtro non
valido, `FieldSelectionError` per una scelta di `fields` non ammessa e `HiddenFieldsError` quando tutti i campi sono nascosti. Derivano tutte da `DtmError` e
sono documentate con l'[API della configurazione](config.md#pynteracta_dtm.exceptions).

::: pynteracta_dtm.tasks
