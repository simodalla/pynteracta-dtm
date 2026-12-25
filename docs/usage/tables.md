# Tables

A **materialized table** is a copy of a custom view, stored as a table of the custom dataset.
Reports and dashboards read the copy, which is faster and cheaper than running the view each time,
and a copy taken every day keeps the history of data that the datamart only shows as it is today.

Each table is declared by a file of the [content repository](views.md), next to the views. Two
commands work on them:

- `tables check` checks the declarations, with a dry run that costs nothing;
- `tables materialize` writes the tables, after you have seen what it is going to do and confirmed.

The commands need a Google session for the profile; see [authentication](../getting-started/authentication.md). The
examples below use the fake profile values of the [configuration](../getting-started/configuration.md) page: project
`example-project`, read dataset `example_read`, custom dataset `example_custom`.

## Declare a table

`content init` creates the `tables/` directory of the content repository, also in a repository
prepared before. A table is one file, `tables/<table name>.toml`: the name of the file without
`.toml` is the name of the table in the custom dataset.

```toml
# tables/example_open_tasks_daily.toml
source = "example_open_tasks"
mode = "history"
description = "Open tasks of the example community, one copy per day"
timezone = "Europe/Rome"
retention_days = 400
```

| Key | Meaning | Default |
| --- | --- | --- |
| `source` | the view to copy: a file of `views/`, published equal to its file | required |
| `mode` | `"replace"` or `"history"` | required |
| `description` | the description of the table in BigQuery | none |
| `max_bytes_billed` | cap on the bytes billed by the copy; it can only lower the one of the profile | the profile's |
| `date_column` | `history` only: the column with the day of each copy | `snapshot_date` |
| `timezone` | `history` only: the time zone of the day, as `Europe/Rome` | `UTC` |
| `retention_days` | `history` only: how many days of history BigQuery keeps | all of them |

Other keys are not valid. A table and a view cannot have the same name. The copy reads every column
of the source view: to copy fewer columns, or to rename them, write another view.

### The two modes

- **`replace`**: every run replaces the whole table with the rows of the view. The table can take
  any new column of the view; the plan shows the columns that change.
- **`history`**: the table is partitioned by day on `date_column`, which the tool adds in front of
  the columns of the view. Every run writes the day of today in `timezone`, and replaces only that
  day: running it twice on the same day leaves one copy, not two. There is no option to write
  another day.

A history only accepts new columns. If the view drops a column or changes its type, the table is
refused: write a new view, or change the table by hand. Once a table exists, its mode and its date
column cannot change: that would need a new table, and the tool never deletes one.

### How long the history is kept

With `retention_days`, BigQuery deletes the days older than that; changing the value changes the
expiration of the partitions, and removing it keeps every day from then on. Without it every day is
kept.

If the custom dataset has a **default expiration** for its partitions, BigQuery applies it to
history tables without `retention_days`, and the tool keeps it: removing `retention_days` goes back
to that default instead of keeping every day. A default expiration of the dataset for its tables
applies to the tables the tool creates, whatever the declaration says. Ask whoever manages the
dataset.

## Check the declarations

```bash
pynteracta-dtm tables check
pynteracta-dtm tables check example_open_tasks_daily
pynteracta-dtm --output json tables check
```

`tables check` reads the declarations and, for each one, runs a dry run of a read of the source view
with the cap of the table. It writes nothing. A declaration is not valid if a key is wrong, if the
source view has no file, if BigQuery refuses the dry run, or if the view already returns a column
with the name of the date column; the command then exits with 7. An estimate over the cap is a
warning, as is a column that changes from the existing table.

```json
{
  "tables": [
    {
      "name": "example_open_tasks_daily",
      "outcome": "valid",
      "reason": null,
      "warnings": []
    }
  ]
}
```

## Materialize the tables

```bash
pynteracta-dtm tables materialize --dry-run
pynteracta-dtm tables materialize
pynteracta-dtm tables materialize example_open_tasks_daily
```

`tables materialize` writes the tables, all of them or only those you name. It first makes a plan,
with metadata and dry runs only; then it asks once for confirmation and writes.

| Option | Meaning |
| --- | --- |
| `--dry-run` | show the plan, ask nothing and write nothing |
| `--yes`, `-y` | do not ask for confirmation; checks and refusals still apply |

Without an interactive terminal, or with the JSON output (`--output json` or the
`PYNTERACTA_DTM_OUTPUT` variable), the question cannot be asked: use `--yes` or `--dry-run`.

A copy can take many minutes: on a terminal, a line shows the
[progress](../getting-started/configuration.md#progress), with the name of the table and the time elapsed.

### Permissions

Your account needs these permissions on the custom dataset:

```text
bigquery.tables.create
bigquery.tables.get
bigquery.tables.list
bigquery.tables.update
bigquery.tables.updateData
```

and this one on the project, to run the dry runs and the copy jobs:

```text
bigquery.jobs.create
```

It also needs to read the source views and what they use. The permission to delete is not needed:
the command never deletes anything.

### The plan

| Action | Meaning |
| --- | --- |
| `create` | the table does not exist |
| `update` | the table was created by this tool, and is written again |
| `invalid` | the declaration does not pass the checks of `tables check` |
| `refused` | writing would touch something to protect |
| `over_limit` | the copy would process more bytes than the cap of the table |

For each table the plan shows the source view, the mode, the day that a history will write, the
estimate of bytes and the cap, then the columns that change and what changes in the declaration
(`source`, `timezone`, `description`, `retention_days`). It never shows rows of data. In the table
the bytes have a unit, such as `1.0 GiB`; in JSON they are whole numbers.

**If even one table is not `create` or `update`, nothing is written**: the command exits with 7 if
one is not valid, otherwise with 9 if one is refused, otherwise with 6. To write the others, name
them.

### What is protected

Each table created by this command carries a BigQuery label, `pynteracta-dtm`, that lets the tool
recognise it. Do not edit it.

- A table **without a declaration** is never touched, also when its declaration has been removed.
- A name that belongs to a view, or to a table this tool did not create, is a conflict: the table
  is refused, with any option.
- The **source view** must be published equal to its file and carry the mark of `views deploy`.
  Otherwise the table is refused: compare the view with `views diff` and publish it with
  `views deploy`.
- If the table or the source view change between the plan and the write, the write is refused.

A table is written in place: its description and the mark are updated, and the rows are replaced by
a query job that copies the view. Labels set by others stay.

### When a run stops

Every write is sent once, and never tried again automatically. At the first problem the command
stops: the following tables are not tried, and those already written stay. The final report gives,
for each table, the outcome, the day, the rows written, the bytes billed and the id of the copy job:

| Outcome | Meaning |
| --- | --- |
| `created`, `updated` | written |
| `refused` | changed, or appeared, after the plan |
| `failed` | BigQuery refused the write, or the copy job ended with an error: the data did not change |
| `uncertain` | no clear answer: the write may have happened |
| `not_attempted` | the run stopped before |

After an `uncertain` write the command reads the copy job once and reports what it finds:
`succeeded`, `failed`, `running`, or `unknown`. Look at the table and at the job before you run the
command again. Running it again does not duplicate rows: it replaces the same table, or the same
day of a history.

### From a timer

A history needs one run a day. A systemd timer, or cron, can run the command with `--yes` once
somebody has seen the plan:

```ini
# ~/.config/systemd/user/example-tables.service
[Service]
Type=oneshot
ExecStart=%h/.local/bin/pynteracta-dtm --profile example --output json tables materialize --yes
```

```ini
# ~/.config/systemd/user/example-tables.timer
[Timer]
OnCalendar=*-*-* 06:00
Persistent=true

[Install]
WantedBy=timers.target
```

To write a table to a file after it is materialized, declare an [export](exports.md) and add
`export run` to the same unit, after `tables materialize`.

On a server the session of the profile lives in a file; see [authentication](../getting-started/authentication.md).
Standard output holds a single JSON object with `tables`, `warnings` and, after the writes,
`stopped` (why the run stopped, or `null`). With `--dry-run`, or when nothing can be written, the
object is the plan, and every `outcome` is `null`.

## From Python

The same functions are available from the library; see the [tables API](../api/tables.md):

```python
from pynteracta_dtm import materialize, tables
from pynteracta_dtm.config import resolve_profile
from pynteracta_dtm.exceptions import MaterializeStoppedError

profile = resolve_profile("example")
for result in tables.check_tables(profile):
    print(result.name, result.outcome, result.reason)

plan = materialize.plan_tables(profile, ["example_open_tasks_daily"])
if plan.executable and not plan.empty:
    try:
        report = materialize.materialize_tables(profile, plan)
    except MaterializeStoppedError as exc:
        report = exc.report
    for table in report.tables:
        print(table.name, table.outcome, table.rows)
```

`materialize_tables` raises `MaterializePlanError`, before any write, for a plan that cannot be
executed. When a run stops it raises `MaterializeStoppedError`, or its subclass
`UncertainMaterializeError` if it is not known whether a write happened; both carry the `report`.
The functions never print or read from the terminal.

## Logs

The logs report table names, job ids, counts, rows written, bytes and outcomes. They never contain
the rows, the SQL, the descriptions or the reasons given by BigQuery. Every write leaves an event
with the dataset, the table, the action, the day, the outcome, the job id, the rows and the bytes.

## Exit codes

On top of the [configuration exit codes](../getting-started/configuration.md#exit-codes):

| Code | Meaning |
| --- | --- |
| 1 | `tables materialize`: not confirmed, or interrupted between two tables |
| 2 | a name without a declaration; `tables materialize`: `--dry-run` with `--yes`, or a confirmation that cannot be asked |
| 3 | `project`, `custom_dataset` or `content_dir` missing, or `content_dir` is not an existing directory |
| 4 | Google session missing, expired or revoked: run `pynteracta-dtm auth login` |
| 5 | BigQuery or network error; `tables materialize`: a write that BigQuery refused |
| 6 | `tables materialize`: a copy over the cap, before writing or stopped by BigQuery |
| 7 | at least one declaration is not valid |
| 9 | `tables materialize`: refused, to protect what is there |
| 10 | `tables materialize`: it is not known whether a write happened |
