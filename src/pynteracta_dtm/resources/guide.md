# Working on datamart views with pynteracta-dtm

This guide is for coding agents, and for the people who work with them. It explains how to explore
an Interacta BigQuery datamart and how to write custom views as SQL files with the
`pynteracta-dtm` command.

The conventions of your organisation (view names, datasets and objects to use, columns not to
expose) are in the `AGENTS.md` file of the content repository. Read it before you write a view;
when it is stricter than this guide, follow it.

## What you work with

- The **read dataset** holds the datamart. It is read-only.
- The **custom dataset** holds the views of your organisation.
- The **content repository** is a directory, usually under version control, that keeps those views
  as files in `views/`, in `tables/` the declarations of the tables that copy some of them, and in
  `exports/` the declarations of the files written from views and tables. The profile names it with
  `content_dir`.
- The **export directory** is a directory on the computer that runs the command, where `export run`
  writes those files. The profile names it with `export_dir`.

Only `views deploy` and `tables materialize` write to BigQuery: the first only views of the custom
dataset that have a file, the second only tables of the custom dataset that have a declaration.
`export run` only reads from BigQuery and writes files in the export directory. The
commands need a profile and an open Google session: if one exits with 3 or 4, ask the person you work with to fix the profile or to run
`pynteracta-dtm auth login`. Do not try to log in yourself.

Set `PYNTERACTA_DTM_OUTPUT=json` in your environment once, and every command that shows data prints
JSON on standard output. For a single command use `--output json`, or `-o json`, before or after the
command; when both positions are used, the one after the command wins. An option wins over the
variable. Warnings, logs and errors are always text, on standard error.

```bash
export PYNTERACTA_DTM_OUTPUT=json
pynteracta-dtm catalog list
```

## Workflow

1. Explore the catalog and find the objects and columns you need.
2. Write or change a file in `views/`.
3. Run `views check` until every view is valid.
4. Run `views diff` and read what would change.
5. Run `views deploy --dry-run`, show the plan to the person you work with and wait.
6. If they say yes, publish with `views deploy --yes` and report the outcome of every view.

## Explore

```bash
pynteracta-dtm --output json catalog list
pynteracta-dtm catalog list --output json
pynteracta-dtm --output json catalog schema EXAMPLE_TASKS
pynteracta-dtm --output json catalog fields DATAMART_COMM1234_POST_M
```

- `catalog list` lists the tables and views of the two datasets. The first two lines do the same.
- `catalog schema` shows the columns of one of them; add `--dataset custom` for a custom view.
- `catalog fields` maps the columns of a community view to the Interacta fields.

Prefer the catalog to the data: it costs nothing and shows no rows. When you need to see values:

```bash
pynteracta-dtm preview EXAMPLE_TASKS --max-rows 3 --fields task_id,status
pynteracta-dtm query --dry-run "SELECT task_id FROM example_read.EXAMPLE_TASKS"
pynteracta-dtm query "SELECT status, COUNT(*) AS n FROM example_read.EXAMPLE_TASKS GROUP BY status"
```

- `preview` shows a few rows of a table or view. `--fields` takes the names of the columns you need,
  separated by commas: only those are read and shown, in that order.
- `query` runs a single read. `query --dry-run` only estimates its bytes.

Rows can contain personal data, and what a command prints reaches you. Read as few rows and columns
as you can, and prefer counts to single rows.

## Tasks

To read the tasks of every community, use the typed commands instead of writing a query: they know
the global views of the platform and give each task with the same fields.

```bash
pynteracta-dtm --output json tasks list --state open --due-to 2030-01-31
pynteracta-dtm --output json tasks list --community 7 --modified-since 2030-01-01
pynteracta-dtm --output json tasks list --state open --fields task_id,title,due_at
pynteracta-dtm --output json tasks get 42 --fields title,state
```

- `tasks list` lists the tasks, ordered by id. Deleted tasks are left out; `--include-deleted`
  adds them.
- Filters: `--state` (`open`, `done` or `all`); `--community`, `--assignee-user`,
  `--assignee-group` and `--post`, each followed by an id and repeatable (any of the ids matches);
  `--due-from`, `--due-to` and `--modified-since`, each followed by a date. Different filters must
  all match. A date is `2030-01-31` or `2030-01-31T09:30`; a day in `--due-to` includes the whole
  day.
- `due_at` is the due date of the task. `state` is `done` when the task has a completion date,
  `open` when it has not. Task and post ids are the same as in Interacta.
- `tasks get` shows one task by id, also a deleted one; an id that does not exist exits with 1.
- Dates are shown with their offset, in the time zone of the machine or of `--timezone`
  (an IANA name, for example `UTC`); dates without an offset in the filters are read in that zone.
- `max_rows` limits the tasks on screen; `--export` followed by a path writes every matching task to a file
  (csv, json, yaml or parquet), with dates in UTC unless `--timezone` is given.
- Ask only for the fields you need with `--fields`, followed by their names separated by commas, on
  `tasks list` and `tasks get`: only those are read, shown and exported, in that order. Filters also
  work on fields you do not ask for.
- Without `--fields`, the table of `tasks list` shows only `task_id`, `post_id`, `title`, `state`,
  `due_at`, `assignee_user_id`, `assignee_group_id` and `community_id`, and with `--names` also
  `assignee_first_name`, `assignee_last_name`, `assignee_email` and `assignee_group_name`; JSON and
  exported files have all the fields.
- Fields hidden by `hidden_columns`, by field name or by column name, are not read or shown.

Names and emails of the assignees are personal data, and `tasks list` and `tasks get` leave them
out. Use `--names` only when the person asks for names or emails, and prefer ids and counts
otherwise.

If the platform changes the columns of these views, the commands stop before reading any row: the
command exits with 7 and names the view and the column. Tell the person you work with: a new
version of `pynteracta-dtm` is needed. Do not work around it with `query`.

## Limits

The profile sets these limits. Options and environment variables can make `max_rows` and
`hidden_columns` stricter, never looser. Do not change the profile to get around a limit: ask.

- `max_rows`: the most rows shown on screen by `query` and `preview`.
- `hidden_columns`: columns that `preview` never reads or shows. Do not select them with `query`,
  and do not put them in a view, unless you are asked to.
- `--fields` never goes around a limit. A hidden field, a field that does not exist, or a name or
  email of the assignees without `--names` exits with 2, and the message says which field and why.
- `max_bytes_billed`: the most bytes a query can bill. A query over it does not run.

## View files

A view is one file, `views/<view name>.sql`, directly in `views/`. The name of the file without
`.sql` is the name of the view in the custom dataset, with the same letter case.

```sql
/* pynteracta-dtm
description = "Open tasks of the example community"
*/
SELECT task_id, title
FROM `example-project.example_read.EXAMPLE_TASKS`
WHERE status = 'OPEN'
```

- The header is optional. It is a comment at the very top of the file that opens with
  `/* pynteracta-dtm`; its content is TOML and `description` is the only key.
- The rest is a single read: one `SELECT`, also with `WITH` and set operations. No `CREATE VIEW`,
  no other statement.
- Every table or view is qualified with its dataset: `dataset.object` or `project.dataset.object`.
  There is no default dataset, unlike in `query`.
- Every column of the result has its own name; letter case does not count. With `SELECT title, *`
  write `* EXCEPT (title)`, or give an alias.
- To use another custom view, refer to it in the custom dataset:
  `example_custom.example_open_tasks`.

## Content repository commands

```bash
pynteracta-dtm content init
pynteracta-dtm views pull
pynteracta-dtm views check
pynteracta-dtm views diff
pynteracta-dtm views deploy --dry-run
```

The `views` commands accept view names; without names they work on all the views.

- `content init` prepares a new content repository. It never overwrites a file.
- `views pull` writes the published views to files. A file that differs from the published view is
  kept, because it can hold work that is not published yet. `--force` replaces it: use it only when
  you are asked to.
- `views check` checks the files without running them and at no cost: first on your computer, then
  with a BigQuery dry run. `--published` checks the published views instead of the files.
- `views diff` compares the files with the published views. Lines with `-` are published, lines with
  `+` are in the file. With `--exit-code` it exits with 8 when something differs.
- `views deploy` publishes the files as views of the custom dataset; see [Deploy](#deploy).

### Reading the result of `views check`

- `outcome` is `valid` or `invalid`. For an invalid view, `step` says which check refused it
  (`local` or `dry_run`) and `reason` says why. Line numbers given by BigQuery are those of the
  file.
- `over_limit` means that reading the view would process more bytes than `max_bytes_billed`. The
  view is still valid, but think about filters on partitioned columns.
- `affected_by` lists the invalid views this one depends on: fix those first.
- `warnings` tell you when the outcome could change. The dry run only sees what is published: a view
  that uses another view whose file changed is checked against the published one, and a view that
  uses one not published yet is refused until that one is published. `views deploy` publishes them in
  the right order and checks them again.
- `columns` lists the columns that differ from those that BigQuery lists for the published view
  (`removed`, `added`, `retyped`); a warning says the same in words. `stale_schema` tells two cases
  apart:
    - `false`: the SQL of the file changed, and once it is published the view would lose, gain or
      change type of those columns. Who uses that view may depend on them: tell the person.
    - `true`: the SQL is equal to the published one, but something that the view reads changed,
      typically behind a `SELECT *`. The view already returns the new columns, while BigQuery still
      lists the old columns: `catalog schema`, `preview --fields` and other tools show the old ones,
      and a query on a removed column fails. Tell the person which columns changed and that
      `views deploy --refresh` with the name of the view updates them; do not run it on your own.
- Every column needs a name: write `COUNT(*) AS n`, not `COUNT(*)`.

### Reading the result of `views diff`

- `equal`: the file and the published view are the same.
- `different`: `changed` says whether the SQL, the description or both differ.
- `only_in_file`: the view is not published yet.
- `unmanaged`: the view is published but has no file; `views pull` writes it.
- `conflict`: `reason` says why the file cannot be compared, for example because a table has that
  name.

For a different view, `edited` says what changed since the last deploy: the `file`, the `published`
view, `both`, or `unknown` if the view was not published by this tool. Unless it is `file`, somebody
may have edited the published view by hand: ask before you overwrite anything.

## Deploy

```bash
pynteracta-dtm --output json views deploy --dry-run
pynteracta-dtm --output json views deploy --yes example_open_tasks
```

`views deploy` makes a plan, asks for confirmation and publishes. You cannot answer the question, so
use one of these options:

- `--dry-run` shows the plan and writes nothing. You can always use it. Show the person the whole
  plan: what happens to each view, the differences, the columns that change, the published views
  that depend on the replaced or refreshed ones (`downstream`) and the warnings.
- `--yes` publishes without asking. Use it only after the person has seen the plan and said yes, and
  for the same views. If the files change after that, show a new plan.
- `--adopt` replaces a published view that was not published by this tool. `--force` replaces one that
  was edited by hand after the last deploy. Both need the names of the views, and both overwrite the
  work of somebody else: use them only if the person asks for it after seeing the plan.
- `--refresh` writes again a view whose SQL is equal to the file, so that BigQuery updates the
  columns it lists for it. It needs the names of the views; a view that was not published by this
  tool, or was edited by hand, also needs `--adopt` or `--force`, and without them only its mark is
  written. Use it only if the person asks for it after seeing the plan.

In the plan, `action` is `create`, `replace`, `refresh` (the view is written again, equal to the
file, to update its columns), `mark` (the view is equal to the file, only the mark of this tool is
written), `unchanged`, `invalid` or `refused`. If one view is `invalid` or `refused` nothing is
published: fix it, or name the other views. `recheck` means that the view uses another one of the
same plan and is checked again before it is published. `columns` and `stale_schema` mean what they
mean in `views check`: an `unchanged` view with `stale_schema: true` is not written, and its warning
gives the command to show to the person.

After a deploy, `outcome` says what happened to each view. A deploy stops at the first problem and
does not go back: the views already published stay, the others are `not_attempted`.

- For a view to refresh, `outcome` is `refreshed`, or `stale` if BigQuery still lists the old
  columns after the write: it is not an error and the command exits with 0. Do not run it again:
  report the warning. `stale_schema: null` means that the columns could not be read again after the
  write: check them with `views check`.
- The views in `downstream` are never written. One with `stale_schema: true` still works, but
  BigQuery lists its old columns: report its warning, which gives the command if the view has a
  file.

- If it exits with 9, something in the custom dataset is protected, or changed after the plan. Read
  `reason` and ask; do not add an option on your own.
- If it exits with 10, it is not known whether a write happened: do not run it again. Report `reason`
  and `found`, and let the person look at the published view.
- If it exits with 7 after publishing, a view in `downstream` does not work any more: report it at
  once.

## Materialized tables

A materialized table copies a view of the content repository into a table of the custom dataset, so
that reports read the copy instead of running the view each time. Each table is declared by a file
`tables/<name>.toml`, where `<name>` is the name of the table:

```toml
source = "example_open_tasks"   # a view in views/, published equal to its file
mode = "history"                # "replace" or "history"
description = "Open tasks, one copy per day"
date_column = "snapshot_date"   # history only; default snapshot_date
timezone = "Europe/Rome"        # history only; default UTC
retention_days = 400            # history only; days of history to keep; default: all
max_bytes_billed = 1000000000   # optional; can only lower the limit of the profile
```

- With `mode = "replace"` every run replaces the whole table with the rows of the view.
- With `mode = "history"` the table is partitioned by day on `date_column`, and every run replaces
  only the day of today in `timezone`, so the table keeps one copy of the view per day. With
  `retention_days` BigQuery deletes the days older than that; without it every day is kept, unless
  the custom dataset has a default expiration for its partitions, which then applies.
- The mode and the date column of an existing table cannot change. A history only accepts new
  columns: if the view drops or changes a column, the table is refused.

```bash
pynteracta-dtm --output json tables check
pynteracta-dtm --output json tables materialize --dry-run
pynteracta-dtm --output json tables materialize --yes example_open_tasks_history
```

`tables check` checks the declarations and runs a free dry run of the source views; it writes
nothing. Publish the source view with `views deploy` first: `tables materialize` copies only a view
that is published equal to its file.

`tables materialize` makes a plan, asks for confirmation and writes. As with `views deploy`:

- `--dry-run` shows the plan and writes nothing. You can always use it. Show the person the whole
  plan: the action for each table, the day of a history, the estimate of bytes, the columns that
  change, what changes in the declaration, and the warnings.
- `--yes` writes without asking. Use it only after the person has seen the plan and said yes, and
  for the same tables. A timer that runs every day also uses `--yes`, once the person has set it up.

In the plan, `action` is `create`, `update`, `invalid`, `refused` or `over_limit`. If one table is
not `create` or `update` nothing is written: the command exits with 7 if one is not valid,
otherwise exits with 9 if one is refused (the name belongs to something this tool did not create,
or the source view is not published equal to its file), otherwise exits with 6 if one would process
more bytes than its limit. Fix it, or name the other tables.

The tables are written one at a time, and the command stops at the first problem without going
back. After an error, running it again does not duplicate rows: it replaces the same table, or the
same day of a history.

- If it exits with 5 or 6, the table was not written: BigQuery refused it, or stopped the copy at the
  limit of bytes. Report `reason`.
- If it exits with 9 after the plan, something changed in the meantime. Read `reason` and ask.
- If it exits with 10, it is not known whether a write happened: do not run it again. Report
  `reason`, `found` (what the copy job did) and `job_id`, and let the person look at the table.

## Exports

An export writes all the rows and columns of a view or of a materialized table to a file, for
programs that do not read BigQuery. Each export is declared by a file `exports/<name>.toml`:

```toml
source = "example_open_tasks"   # a view in views/ or a table declared in tables/
format = "csv"                  # "csv", "json", "yaml" or "parquet"
dated = true                    # optional; puts the day of the run in the file name
timezone = "Europe/Rome"        # optional, only with dated = true; default UTC
max_bytes_billed = 1000000000   # optional; can only lower the limit of the profile
```

- `source` and `format` are required. `dated`, `timezone` and `max_bytes_billed` are optional, and
  there are no other keys: a declaration cannot choose a directory or a path.
- The file is `<name>.<extension>`, or `<name>_<YYYY-MM-DD>.<extension>` with `dated = true`, where
  the day is today in `timezone`. It is written directly in the directory that the profile names
  with `export_dir`, and it replaces the file of the same name. Files are never deleted: with
  `dated = true` there is one file per day, and the old ones stay.
- The export reads what is published in the custom dataset under the name of `source`. Publish a
  view with `views deploy`, and write a table with `tables materialize`, before you export it.
- `hidden_columns` and `max_rows` do not apply: the file holds every column and every row of the
  source. What goes out is decided by the SQL of the view.

```bash
pynteracta-dtm --output json export check
pynteracta-dtm --output json export run --dry-run
pynteracta-dtm --output json export run example_open_tasks_export
```

`export check` checks the declarations and runs a free dry run of the read of each source; it
writes nothing and exits with 7 if one declaration is not valid.

`export run` makes a plan and writes the files, without asking: it has no confirmation, because it
writes nothing to BigQuery. `export run --dry-run` shows the plan and writes nothing, not even the
export directory.

- You can always use `export check` and `export run --dry-run`.
- Run `export run` without `--dry-run` only when the person asks for it: it writes files with rows
  of the datamart on the computer, and each run is billed by BigQuery. A timer that runs every day
  also uses it, once the person has set it up.
- Do not read the exported files on your own initiative. They can contain personal data, and no
  limit of the profile applies to them. If you need to see values, use `preview` or `query`.

In the plan, `action` is `write`, `invalid` or `over_limit`. If one export is not `write` nothing
is written: the command exits with 7 if one is not valid, otherwise exits with 6 if one would
process more bytes than its limit. Fix it, or name the other exports. A warning tells you when the
published source is not the one of the content repository, for example a view that differs from
its file: the export still runs, so tell the person.

After a run, `outcome` is `written`, `failed` or `not_attempted`, and `reason` says why. An export
that fails does not stop the others, and its previous file stays as it was. The command exits with
the code of the first export that failed, in name order: 5 for an error from BigQuery or from the
network, 6 for a job that BigQuery stopped at the limit of bytes, 1 for a file that cannot be
written, 2 for a value that does not fit a Parquet column. If the Google session is not valid any
more, the command stops, the other exports are `not_attempted` and it exits with 4. Running it
again writes the same files again.

## Exit codes

| Code | Meaning |
| --- | --- |
| 0 | success |
| 1 | generic error, for example a file that cannot be written; `tasks get` of a task that does not exist |
| 2 | wrong usage: unknown option or view name, a field that `--fields` cannot read, SQL that is not a single read |
| 3 | profile not valid or incomplete, `PYNTERACTA_DTM_OUTPUT` not valid, or content repository missing |
| 4 | Google session missing, expired or revoked |
| 5 | error from BigQuery or from the network; in a deploy or materialization, also a write that BigQuery refused |
| 6 | query refused because of its cost; in `tables materialize` and `export run`, also a copy or an export over the limit |
| 7 | `views check`, `views deploy`, `tables check`, `tables materialize`, `export check` or `export run` found at least one view, table or export that is not valid; `tasks list` or `tasks get` found a global view without the expected columns |
| 8 | `views diff --exit-code` found at least one view that is not equal |
| 9 | `views deploy` or `tables materialize` was refused, to protect what is there |
| 10 | `views deploy` or `tables materialize`: it is not known whether a write happened |
