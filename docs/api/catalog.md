# Catalog API

Tables, views, schemas and field maps of the datamart, as used by the `catalog` commands; see
the [catalog guide](../usage/catalog.md). The docstrings are written in Italian, like the rest of the
source code.

The functions raise `ConfigurationError`, `AuthenticationError`, `BigQueryError` and, for a name
that is not a community view, `ViewNameError`, all derived from `DtmError` and documented with
the [configuration API](config.md#pynteracta_dtm.exceptions).

::: pynteracta_dtm.catalog
