# Views API

The content repository and the custom views kept as files, as used by the `content`, `views` and
`guide` commands, and their publication with `views deploy`; see the [views guide](../usage/views.md).
The docstrings are written in Italian, like the rest of the source code.

The functions raise `ConfigurationError`, `AuthenticationError`, `BigQueryError` and, for the views,
`UnknownViewError` and `ViewFileError`. Publishing adds `DeployOptionError`, `DeployPlanError`,
`DeployStoppedError` and `UncertainWriteError`. They are all derived from `DtmError` and documented with the
[configuration API](config.md#pynteracta_dtm.exceptions).

::: pynteracta_dtm.content

::: pynteracta_dtm.views

::: pynteracta_dtm.deploy
