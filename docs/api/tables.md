# Tables API

The declarations of the materialized tables and their materialization, as used by the `tables`
commands; see the [tables guide](../usage/tables.md). The docstrings are written in Italian, like the rest
of the source code.

The functions raise `ConfigurationError`, `AuthenticationError`, `BigQueryError` and
`UnknownTableError`. Materializing adds `MaterializePlanError`, `MaterializeStoppedError` and
`UncertainMaterializeError`. They are all derived from `DtmError` and documented with the
[configuration API](config.md#pynteracta_dtm.exceptions).

::: pynteracta_dtm.tables

::: pynteracta_dtm.materialize
