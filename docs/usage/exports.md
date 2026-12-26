# Exports

An **export** writes the rows of a custom view, or of a [materialized table](tables.md), to a file
on the computer that runs the command. It is meant for the programs that cannot read BigQuery: a
spreadsheet, a reporting tool, a script that loads a CSV file every morning.

Each export is declared by a file of the [content repository](views.md), next to the views and the
tables. Two commands work on them:

- `export check` checks the declarations, with a dry run that costs nothing;
- `export run` writes the files, after showing what it is going to do.

Nothing is written to BigQuery: both commands only read. The commands need a Google session for the
profile; see [authentication](../getting-started/authentication.md). The examples below use the fake profile values of
the [configuration](../getting-started/configuration.md) page: project `example-project`, read dataset `example_read`,
custom dataset `example_custom`.

## Declare an export

`content init` creates the `exports/` directory of the content repository, also in a repository
prepared before. An export is one file, `exports/<export name>.toml`: the name of the file without
`.toml` is the name of the export, and of the file it writes.

```toml
# exports/example_open_tasks_daily.toml
source = "example_open_tasks"
format = "csv"
dated = true
timezone = "Europe/Rome"
```

| Key | Meaning | Default |
| --- | --- | --- |
| `source` | what to export: a view with a file in `views/`, or a table declared in `tables/` | required |
| `format` | `"csv"`, `"json"`, `"yaml"` or `"parquet"` | required |
| `dated` | `true` puts the day of the run in the name of the file | `false` |
| `timezone` | only with `dated = true`: the time zone of the day, as `Europe/Rome` | `UTC` |
| `max_bytes_billed` | cap on the bytes billed by the read; it can only lower the one of the profile | the profile's |

Other keys are not valid. A declaration cannot name a directory or a path: whoever writes the
content repository does not decide where files are written on the disk. Files of `exports/` that do
not end with `.toml`, and its subdirectories, are ignored.

### What is exported

The export reads **what is published** in the custom dataset under the name of `source`, with all
its columns and all its rows, in the order BigQuery returns them. Publish a view with
`views deploy`, and write a table with `tables materialize`, before you export it.

- Of a table everything is exported; of a history, every day. To export a part, write a view that
  filters it and export that view.
- To export fewer columns, or to rename them, write another view.
- `hidden_columns` and `max_rows` do not apply, as for `query --export`: no row is shown on the
  screen, and the columns are decided by a file of the content repository.

### The file

| Declaration | File |
| --- | --- |
| without `dated`, or `dated = false` | `<name>.<extension>` |
| `dated = true` | `<name>_<YYYY-MM-DD>.<extension>` |

The extension comes from the format: `.csv`, `.json`, `.yaml`, `.parquet`. The day is today in
`timezone`, taken once when the plan is made: a run that ends after midnight still writes the file
of the day it started.

Every run replaces the whole file of that name. With `dated = true`, running again on the same day
replaces the file of that day, the next day a new file is written, and the files of the days before
stay as they are. There is no option to write the file of another day. Two exports cannot write the
same file: both are then not valid.

The values are written as by [`query --export`](reading.md#formats). YAML and Parquet need the
`yaml` and `parquet` extras (or `export`); see [installation](../getting-started/installation.md).

## The export directory

The files are written directly in the directory that the profile names with `export_dir`:

```bash
pynteracta-dtm config set export_dir ~/example-exports
```

As the other profile keys, it also comes from the environment variable `PYNTERACTA_DTM_EXPORT_DIR`
and from the global option `--export-dir`; see [configuration](../getting-started/configuration.md). `export run`
creates the directory if it is missing, with the directories above it. `export check` does not use
it.

## Check the declarations

```bash
pynteracta-dtm export check
pynteracta-dtm export check example_open_tasks_daily
pynteracta-dtm --output json export check
```

`export check` reads the declarations and, for each one, runs a dry run of the read of its source
with the cap of the export. It writes no file and costs nothing. A declaration is not valid if a key
is wrong, if the source has neither a file in `views/` nor a declaration in `tables/`, if that file
does not pass its own check, if BigQuery refuses the dry run (for example because the source is not
published), or if another export would write the same file; the command then exits with 7. An
estimate over the cap is a warning.

```json
{
  "exports": [
    {
      "name": "example_open_tasks_daily",
      "outcome": "valid",
      "reason": null,
      "warnings": []
    }
  ]
}
```

## Write the files

```bash
pynteracta-dtm export run --dry-run
pynteracta-dtm export run
pynteracta-dtm export run example_open_tasks_daily
```

`export run` writes the files, all of them or only those you name. It first makes a plan, with
metadata and dry runs only, and then writes. It does not ask for confirmation, and behaves in the
same way with and without an interactive terminal: it writes nothing to BigQuery, the cost is
limited by the cap on the bytes, and a file is replaced only when the new one is complete. On a
terminal, a line shows the [progress](../getting-started/configuration.md#progress), with the name of the
export and how many there are.

| Option | Meaning |
| --- | --- |
| `--dry-run` | show the plan and write nothing, not even the export directory |

### Permissions

Your account needs to read the custom dataset, the sources and what they use, and this permission
on the project, to run the dry runs and the read jobs:

```text
bigquery.jobs.create
```

No permission to write to BigQuery is needed.

### The plan

| Action | Meaning |
| --- | --- |
| `write` | the declaration is valid and the estimate is within the cap |
| `invalid` | the declaration does not pass the checks of `export check` |
| `over_limit` | the read would process more bytes than the cap of the export |

For each export the plan shows the source and its type (view or table), the format, the file, the
day of a dated export, the estimate of bytes and the cap. It never shows rows of data. In the table
the bytes have a unit, such as `1.0 GiB`; in JSON they are whole numbers.

**If even one export is not `write`, nothing is written**: the command exits with 7 if one is not
valid, otherwise with 6. To write the others, name them.

### When the source is not the one of the repository

The export reads what is published, also when it does not match the content repository. The plan
then gives a **warning** that says what is wrong, and the export still runs:

- a view differs from its file, was not published by `views deploy`, or was edited by hand after
  the last deploy: compare it with `views diff` and publish it with `views deploy`;
- a table was not created by `tables materialize`;
- the published object is of another type: a table where the repository has a view, or a view
  where it has a table.

If your organisation wants the guarantee that only reviewed SQL is exported, run
`views diff --exit-code` before `export run`, and stop when it does not exit with 0.

### When an export fails

An export that fails does not stop the others: they are independent reads. Its previous file stays
as it was, with no half-written file next to it. The final report gives, for each export, the
outcome, the file, the rows written, the bytes billed and the id of the read job:

| Outcome | Meaning |
| --- | --- |
| `written` | the file was written |
| `failed` | not written, with the reason; the previous file is unchanged |
| `not_attempted` | the run stopped before |

Only two things stop the run: a Google session that is not valid any more, because the following
exports would fail in the same way, and an interruption from the keyboard. Reads can be tried again
automatically; running the command again after an error writes the same files again.

### From a timer

A dated export needs one run a day. A systemd timer, or cron, can run it; when the export reads a
materialized table, run `tables materialize` first, in the same unit:

```ini
# ~/.config/systemd/user/example-exports.service
[Service]
Type=oneshot
ExecStart=%h/.local/bin/pynteracta-dtm --profile example --output json tables materialize --yes
ExecStart=%h/.local/bin/pynteracta-dtm --profile example --output json export run
```

```ini
# ~/.config/systemd/user/example-exports.timer
[Timer]
OnCalendar=*-*-* 06:30
Persistent=true

[Install]
WantedBy=timers.target
```

On a server the session of the profile lives in a file; see [authentication](../getting-started/authentication.md).
Standard output holds a single JSON object with `directory`, `exports` and, after the run,
`stopped` (why the run stopped, or `null`). With `--dry-run`, or when nothing can be written, the
object is the plan, and every `outcome` is `null`.

```json
{
  "directory": "/home/example/example-exports",
  "exports": [
    {
      "name": "example_open_tasks_daily",
      "source": "example_open_tasks",
      "source_kind": "view",
      "format": "csv",
      "file": "example_open_tasks_daily_2026-12-18.csv",
      "day": "2026-12-18",
      "estimated_bytes": 1000,
      "limit": 1073741824,
      "action": "write",
      "outcome": "written",
      "reason": null,
      "rows": 42,
      "bytes_billed": 10485760,
      "job_id": "example-job-1",
      "warnings": []
    }
  ],
  "stopped": null
}
```

## Personal data in the files

The exported files hold rows of the datamart: every column that the source returns. They **can
contain personal data**, and the limits of the profile that protect the screen do not apply to
them: `hidden_columns` and `max_rows` do not apply.

- What goes out is decided by the SQL of the view (for a table, of the view it copies), which is
  reviewed in the content repository. Export only the columns that are needed.
- The files stay in the export directory until somebody deletes them. The tool **never deletes a
  file**: not those of the days before, not those of an export whose declaration was removed or
  changed its `dated` or `format`. With `dated = true` one file a day piles up: your organisation
  decides how long the files are kept, and deletes the old ones with its own means.
- Keep the export directory readable only by who must read the files. A new file gets the usual
  permissions of your umask; a replaced file keeps its own.
- The tool shows no row in the plan, in the report, in the JSON output or in the logs. A coding
  agent would see the rows only by opening the files: the [guide for coding agents](views.md#guide-for-coding-agents)
  tells it not to do so on its own initiative.

## From Python

The same functions are available from the library; see the [exports API](../api/exports.md):

```python
from pynteracta_dtm import export_run, exports
from pynteracta_dtm.config import resolve_profile
from pynteracta_dtm.exceptions import ExportStoppedError

profile = resolve_profile("example")
for result in exports.check_exports(profile):
    print(result.name, result.outcome, result.reason)

plan = export_run.plan_exports(profile, ["example_open_tasks_daily"])
if plan.executable and not plan.empty:
    try:
        report = export_run.run_exports(profile, plan)
    except ExportStoppedError as exc:
        report = exc.report
    for item in report.exports:
        print(item.name, item.outcome, item.file, item.rows)
```

`plan_exports` runs no job and does not touch the disk. `run_exports` raises `ExportPlanError`,
before any job, for a plan that cannot be executed, and `OSError` if the export directory cannot be
created or written. An export that fails is an outcome of the report, not an exception; when the
run stops it raises `ExportStoppedError`, which carries the `report`. The functions never print or
read from the terminal.

## Logs

The logs report export names, formats, job ids, counts, rows written, bytes and outcomes. They never
contain the rows, the SQL, the paths of the files or the reasons given by BigQuery. Every export
leaves an event with its name, the format, the outcome, the job id, the rows and the bytes.

## Exit codes

On top of the [configuration exit codes](../getting-started/configuration.md#exit-codes):

| Code | Meaning |
| --- | --- |
| 1 | `export run`: the export directory cannot be created or written; the first export that failed could not write its file, or was interrupted |
| 2 | a name without a declaration; `export run`: the first export that failed has a value that does not fit a Parquet column |
| 3 | `project`, `custom_dataset` or `content_dir` missing, `content_dir` is not an existing directory, or the library of a format is not installed; `export run`: `export_dir` missing |
| 4 | Google session missing, expired or revoked, also during the run: run `pynteracta-dtm auth login` |
| 5 | BigQuery or network error; `export run`: the first export that failed for BigQuery or the network |
| 6 | `export run`: an estimate over the cap in the plan, or the first export that failed because BigQuery stopped its job at the cap |
| 7 | at least one declaration is not valid |

After a run, the code is the one of the **first export that failed, in name order**; a session
that is not valid any more gives 4 also when another export failed before.
