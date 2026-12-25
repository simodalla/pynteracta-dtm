# Reading API

Queries, dry runs and previews of the datamart, as used by the `query` and `preview` commands;
see the [reading guide](../usage/reading.md). The docstrings are written in Italian, like the rest of
the source code.

The functions raise `ConfigurationError`, `AuthenticationError`, `BigQueryError` and, for the
reading, `QueryRejectedError`, `CostLimitError`, `PreviewError` and `FieldSelectionError`, all derived from `DtmError`
and documented with the [configuration API](config.md#pynteracta_dtm.exceptions).

::: pynteracta_dtm.reading
