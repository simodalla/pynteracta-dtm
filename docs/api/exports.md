# Exports API

The declarations of the exports and the writing of their files, as used by the `export` commands;
see the [exports guide](../usage/exports.md). The docstrings are written in Italian, like the rest of the
source code.

The functions raise `ConfigurationError`, `AuthenticationError`, `BigQueryError` and
`UnknownExportError`. Running a plan adds `ExportPlanError` and `ExportStoppedError`. They are all
derived from `DtmError` and documented with the
[configuration API](config.md#pynteracta_dtm.exceptions).

::: pynteracta_dtm.exports

::: pynteracta_dtm.export_run
