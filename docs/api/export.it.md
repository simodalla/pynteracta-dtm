# API dell'export { #export-api }

Scrittura delle righe in file CSV, JSON, YAML e Parquet, come la usa l'opzione `--export`; si
veda la [guida alla lettura](../usage/reading.md#write-the-rows-to-a-file). I docstring sono in
italiano, come il resto del codice sorgente.

YAML richiede l'extra `yaml` e Parquet l'extra `parquet`; senza, le funzioni sollevano
`ConfigurationError`. Un formato sconosciuto solleva `ExportFormatError`.

::: pynteracta_dtm.export
