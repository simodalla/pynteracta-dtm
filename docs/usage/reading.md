# Reading

The `query` and `preview` commands read data from the datamart: `query` runs a SQL query of your
own, `preview` shows a few rows of a table or view. Both can write the rows to a file instead of
the screen.

Reading is the only thing these commands do. Every query is checked twice before it runs, and
every query runs under a cap on the bytes billed. They need a Google session for the profile; see
[authentication](../getting-started/authentication.md).

To read the tasks of every community there is no need to write a query: the
[tasks](tasks.md) commands give them as typed records.

The examples below use the fake profile values of the [configuration](../getting-started/configuration.md) page:
project `example-project`, read dataset `example_read`, custom dataset `example_custom`.

## Run a query

```bash
pynteracta-dtm query "SELECT example_id, example_name FROM EXAMPLE_TABLE LIMIT 5"
pynteracta-dtm query --file example_query.sql
cat example_query.sql | pynteracta-dtm query --file -
pynteracta-dtm --output json query "SELECT example_id FROM EXAMPLE_TABLE"
```

Give the SQL either as an argument or with `--file PATH` (`-` reads standard input), not both.
Table names without a dataset are looked up in the read dataset of the profile; write
`` `example_custom.example_view` `` to read from the custom dataset.

### Only reads

A query must be a single read: a `SELECT`, possibly with `WITH` and set operations such as
`UNION ALL`. Anything else is refused with exit code 2 before any job is created:
`INSERT`, `UPDATE`, `DELETE`, `MERGE`, `CREATE`, `DROP`, `CALL`, scripts, several statements
separated by `;`, and text that cannot be parsed. The check runs twice:

1. on your computer, by parsing the SQL with the BigQuery dialect;
2. on BigQuery, with a dry run that must report a `SELECT`.

A syntax error found by BigQuery, such as an unknown column, gives exit code 5 with the reason
given by BigQuery.

### The cap on the bytes billed

Before running, the dry run estimates the bytes the query would process. If the estimate is over
`max_bytes_billed` of the profile (1 GiB by default), the query does not run and the command exits
with 6, printing the estimate and the cap. The job itself also carries the cap, so BigQuery stops
it if it would bill more; that also gives exit code 6.

To raise the cap for one command, use the global option:

```bash
pynteracta-dtm --max-bytes-billed 2147483648 query --file example_query.sql
```

### Estimate only

`--dry-run` runs the two checks and prints the estimate, without running the query and without
billing anything:

```bash
pynteracta-dtm query --dry-run "SELECT example_id FROM EXAMPLE_TABLE"
pynteracta-dtm --output json query --dry-run "SELECT example_id FROM EXAMPLE_TABLE"
```

```json
{
  "statement_type": "SELECT",
  "estimated_bytes": 104857600,
  "limit": 1073741824,
  "over_limit": false
}
```

In the table the bytes have a unit, such as `100.0 MiB` and `1.0 GiB`; in JSON they are whole numbers.
An estimate over the cap is shown with `over_limit` set to `true` and exit code 0: nothing ran.
`--dry-run` cannot be combined with `--export` (exit code 2).

### Rows on the screen

On the screen a query shows at most `max_rows` rows (100 by default, from the profile). The
command option `--max-rows N` shows fewer; it never shows more than the profile allows. When some
rows are left out, a warning on standard error says how many there are:

```text
Warning: showing 100 of 2500 rows; use --export to write them all
```

Two options share the name, in different places, and both can only make the limit stricter:

- the **global** option, before the command (`pynteracta-dtm --max-rows 20 query …`), and the
  `PYNTERACTA_DTM_MAX_ROWS` variable lower `max_rows` of the profile: the lowest value wins, so
  `--max-rows 500` with `max_rows = 100` in the file still shows 100 rows;
- the **command** option, after the command (`pynteracta-dtm query --max-rows 5 …`), lowers it
  for that command.

To show more rows, raise `max_rows` in the config file with `config set max_rows`.

## Preview a table or view

```bash
pynteracta-dtm preview EXAMPLE_TABLE
pynteracta-dtm preview --max-rows 3 EXAMPLE_VIEW
pynteracta-dtm preview --dataset custom example_view
```

`preview` shows the first 10 rows (or `--max-rows N`, never more than `max_rows`) of a table or
view of the read dataset, or of the custom dataset with `--dataset custom`. Give the name alone,
without project or dataset.

- A **table** is read directly through the BigQuery API: no query runs and nothing is billed.
- A **view** (or any other object) is read with a query limited to the requested rows, which
  goes through the same dry run and cap as `query`. The hidden columns are also removed from its
  result, because the schema BigQuery keeps for a view can miss columns added later to its
  tables.

When the object has more rows than the preview shows, a warning on standard error says how many
there are; `preview --export` writes only the rows of the preview, so to write them all use
`query --export`.

A missing object gives exit code 5 with the dataset and the name; `--dataset custom` without
`custom_dataset` in the profile gives exit code 3.

### Choose the columns

`--fields` takes the names of the columns to show, separated by commas:

```bash
pynteracta-dtm preview EXAMPLE_TABLE --fields example_name,example_id
pynteracta-dtm preview EXAMPLE_TABLE --fields example_name,example_id --export example_rows.csv
```

Only those columns are read from BigQuery, shown and exported, in the order you give. Names are
matched without regard to case, on top-level columns only: a nested column comes whole. Spaces
around the names, empty names and repetitions are ignored.

A column that does not exist or that is [hidden](#hidden-columns), and a list without any name, exit
with 2: the message says which column and why, and no row is read. For a column that does not exist
it also lists those you can ask for, without the hidden ones.

For a view of the custom dataset, the columns you can ask for are those that BigQuery lists for it.
They can lag behind what the view returns, when something that the view reads has changed: see
[Columns that BigQuery has not updated](views.md#columns-that-bigquery-has-not-updated).

### Hidden columns

When this tool is used by an AI agent, the rows it shows reach the model. The `hidden_columns`
key of the profile lists the columns that `preview` never shows nor exports:

```toml
[profiles.example]
hidden_columns = ["example_email", "example_phone"]
```

```bash
pynteracta-dtm config set hidden_columns "example_email,example_phone"
pynteracta-dtm --hidden-columns "example_email" preview EXAMPLE_TABLE
```

Names are matched without regard to case and only on top-level columns; names that the object
does not have are ignored. If every column of the object is hidden, the command exits with 2.
`hidden_columns` applies to `preview`; a query shows the columns it selects.

The global `--hidden-columns` option and the `PYNTERACTA_DTM_HIDDEN_COLUMNS` variable can only
make them stricter: the hidden columns are the union of the file, the variable and the option,
and an empty value removes none. Only the config file can show a column again.

These limits protect against showing data by mistake or by shortcut; they are not a security
boundary. Whoever can run commands can still change the profile with `config set`, pick another
file or profile with `--config-file` and `--profile`, or select the column in a `query`.

## Write the rows to a file

`--export PATH` writes the rows to a file instead of the screen; standard output stays empty and
a summary goes to standard error:

```bash
pynteracta-dtm query --export example_rows.csv --file example_query.sql
pynteracta-dtm preview --export example_rows.parquet EXAMPLE_TABLE
pynteracta-dtm query --export example_rows.out --export-format json "SELECT 1 AS example_one"
```

```text
Wrote 2500 rows to example_rows.csv (csv)
```

The format comes from the extension: `.csv`, `.json`, `.yaml` or `.yml`, `.parquet`;
`--export-format` chooses it for any other name. An unknown format gives exit code 2 before any
request to BigQuery.

- `query --export` writes **every** row of the result, page by page: memory stays constant and
  `max_rows` does not apply. The cap on the bytes billed still does.
- `preview --export` writes the rows of the preview, without the hidden columns.

Missing directories and a temporary file next to the destination are created before the query
runs, so a path that cannot be written gives exit code 1 without starting any query. An existing
file is replaced only when the new one is complete, and keeps its permissions; a new file gets
the usual permissions of your umask. If the query or the writing fails, the old file is left as
it was, and the directories created for the export are removed when empty.

### Formats

| Format | Content | Needs |
| --- | --- | --- |
| `csv` | header with the column names, one line per row | nothing |
| `json` | an array of objects, one per row | nothing |
| `yaml` | a list of mappings, one per row | the `yaml` extra (`ruamel.yaml`) |
| `parquet` | typed columns, nested records and lists kept | the `parquet` extra (`pyarrow`) |

Install the extras with `pip install 'pynteracta-dtm[yaml]'`, `[parquet]`, or `[export]` for
both; see [installation](../getting-started/installation.md). Without the library, the export exits with 3 before
any request to BigQuery and says what to install.

Values are written as follows; `--output json` on the screen uses the JSON column:

| BigQuery type | CSV and table on screen | JSON and YAML | Parquet |
| --- | --- | --- | --- |
| `NULL` | empty | `null` | null |
| `BOOL` | `true` / `false` | boolean | boolean |
| `INT64`, `FLOAT64` | number | number | int64, double |
| `FLOAT64` NaN and infinities | `NaN`, `Infinity`, `-Infinity` | the same, as text | double |
| `NUMERIC`, `BIGNUMERIC` | text | text, to keep every digit | decimal |
| `STRING`, `JSON`, `GEOGRAPHY` | text | text | string |
| `BYTES` | base64 | base64 | binary |
| `DATE`, `TIME`, `DATETIME` | ISO 8601 | ISO 8601 text | date, time, timestamp |
| `TIMESTAMP` | ISO 8601 with offset | ISO 8601 text with offset | timestamp in UTC |
| `RECORD`, repeated | compact JSON | nested objects and lists | struct, list |

A value that does not fit its Parquet type, such as a `BIGNUMERIC` beyond 38 integer digits,
stops the export with exit code 2 and leaves the old file as it was; use another format.

## From Python

The same functions are available from the library; see the [reading API](../api/reading.md) and
the [export API](../api/export.md):

```python
from pathlib import Path

from pynteracta_dtm import export, reading
from pynteracta_dtm.config import resolve_profile

profile = resolve_profile("example")
plan = reading.dry_run(profile, "SELECT example_id FROM EXAMPLE_TABLE")
result = reading.run_query(profile, "SELECT example_id FROM EXAMPLE_TABLE", max_rows=10)
for row in result.rows:
    print(row["example_id"])

rows = reading.preview(profile, "EXAMPLE_TABLE", fields=("example_name", "example_id"))
export.export_query(profile, "SELECT * FROM EXAMPLE_TABLE", Path("example_rows.parquet"))
```

`run_query` without `max_rows` returns every row. The functions never print or read from the
terminal; errors derive from `DtmError`: `QueryRejectedError`, `CostLimitError`, `PreviewError`,
`FieldSelectionError` for `fields` and `ExportFormatError` on top of those of the [catalog](catalog.md#from-python).

## Logs

The logs of these commands report the job id, the bytes processed and billed, the number of rows
and the outcome. They never contain the SQL text, the rows or the export path.

## Exit codes

On top of the [configuration exit codes](../getting-started/configuration.md#exit-codes):

| Code | Meaning |
| --- | --- |
| 1 | the export file cannot be written |
| 2 | the SQL is not a single read; SQL given both as argument and `--file`, or neither; `--dry-run` with `--export`; unknown export format or a value Parquet cannot hold; every column hidden; a column in `--fields` that is hidden or does not exist, or no column |
| 3 | `project` or `read_dataset` missing; `--dataset custom` without `custom_dataset`; export library missing |
| 4 | Google session missing, expired or revoked: run `pynteracta-dtm auth login` |
| 5 | object missing or denied, query refused by BigQuery, BigQuery or network error |
| 6 | the query would process more bytes than `max_bytes_billed`, or BigQuery stopped it at the cap |
