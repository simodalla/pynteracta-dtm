# Export API

Writing rows to CSV, JSON, YAML and Parquet files, as used by the `--export` option; see the
[reading guide](../usage/reading.md#write-the-rows-to-a-file). The docstrings are written in Italian,
like the rest of the source code.

YAML needs the `yaml` extra and Parquet the `parquet` extra; without them the functions raise
`ConfigurationError`. An unknown format raises `ExportFormatError`.

::: pynteracta_dtm.export
