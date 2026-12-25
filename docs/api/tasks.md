# Tasks API

The typed reading of the tasks, as used by the `tasks` commands; see the
[tasks guide](../usage/tasks.md). The docstrings are written in Italian, like the rest of the source
code.

The functions raise `ConfigurationError`, `AuthenticationError`, `BigQueryError` and
`CostLimitError` like the [reading API](reading.md), plus `ViewSchemaError` when a view does not
have the expected columns, `TaskNotFoundError` from `get_task`, `TaskFilterError` for an invalid
filter, `FieldSelectionError` for a choice of `fields` that is not allowed and `HiddenFieldsError`
when every field is hidden. They are all derived from `DtmError`
and documented with the [configuration API](config.md#pynteracta_dtm.exceptions).

::: pynteracta_dtm.tasks
