# API dell'autenticazione { #authentication-api }

Accesso, stato della sessione, uscita e credenziali BigQuery di un profilo, come li usano i
comandi `auth`. I docstring sono in italiano, come il resto del codice sorgente.

Le eccezioni sollevate qui (`ConfigurationError`, `AuthenticationError`, `BigQueryError`, tutte
derivate da `DtmError`) sono documentate con
l'[API della configurazione](config.md#pynteracta_dtm.exceptions).

::: pynteracta_dtm.auth
