# Authentication API

Sign-in, session status, sign-out and BigQuery credentials of a profile, as used by the
`auth` commands. The docstrings are written in Italian, like the rest of the source code.

The exceptions raised here (`ConfigurationError`, `AuthenticationError`, `BigQueryError`, all
derived from `DtmError`) are documented with the
[configuration API](config.md#pynteracta_dtm.exceptions).

::: pynteracta_dtm.auth
