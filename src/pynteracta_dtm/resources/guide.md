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
  as files in `views/`, and in `tables/` the declarations of the tables that copy some of them. The
  profile names it with `content_dir`.

Only `views deploy` and `tables materialize` write to BigQuery: the first only views of the custom
dataset that have a file, the second only tables of the custom dataset that have a declaration. The
commands need a profile and an open Google session: if one exits with 3 or 4, ask the person you work with to fix the profile or to run
`pynteracta-dtm auth login`. Do not try to log in yourself.

Add `--output json` right after `pynteracta-dtm` to get JSON on standard output. Warnings and logs
go to standard error.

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
pynteracta-dtm --output json catalog schema EXAMPLE_TASKS
pynteracta-dtm --output json catalog fields DATAMART_COMM1234_POST_M
```

- `catalog list` lists the tables and views of the two datasets.
- `catalog schema` shows the columns of one of them; add `--dataset custom` for a custom view.
- `catalog fields` maps the columns of a community view to the Interacta fields.

Prefer the catalog to the data: it costs nothing and shows no rows. When you need to see values:

```bash
pynteracta-dtm preview EXAMPLE_TASKS --max-rows 3
pynteracta-dtm query --dry-run "SELECT task_id FROM example_read.EXAMPLE_TASKS"
pynteracta-dtm query "SELECT status, COUNT(*) AS n FROM example_read.EXAMPLE_TASKS GROUP BY status"
```

- `preview` shows a few rows of a table or view.
- `query` runs a single read. `query --dry-run` only estimates its bytes.

Rows can contain personal data, and what a command prints reaches you. Read as few rows and columns
as you can, and prefer counts to single rows.

## Limits

The profile sets these limits. Options and environment variables can make `max_rows` and
`hidden_columns` stricter, never looser. Do not change the profile to get around a limit: ask.

- `max_rows`: the most rows shown on screen by `query` and `preview`.
- `hidden_columns`: columns that `preview` never reads or shows. Do not select them with `query`,
  and do not put them in a view, unless you are asked to.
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
- A warning also lists the columns that a published view would lose, gain or change type. Who uses
  that view may depend on them: tell the person.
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
  that depend on the replaced ones (`downstream`) and the warnings.
- `--yes` publishes without asking. Use it only after the person has seen the plan and said yes, and
  for the same views. If the files change after that, show a new plan.
- `--adopt` replaces a published view that was not published by this tool. `--force` replaces one that
  was edited by hand after the last deploy. Both need the names of the views, and both overwrite the
  work of somebody else: use them only if the person asks for it after seeing the plan.

In the plan, `action` is `create`, `replace`, `mark` (the view is equal to the file, only the mark of
this tool is written), `unchanged`, `invalid` or `refused`. If one view is `invalid` or `refused`
nothing is published: fix it, or name the other views. `recheck` means that the view uses another one
of the same plan and is checked again before it is published.

After a deploy, `outcome` says what happened to each view. A deploy stops at the first problem and
does not go back: the views already published stay, the others are `not_attempted`.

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

## Exit codes

| Code | Meaning |
| --- | --- |
| 0 | success |
| 1 | generic error, for example a file that cannot be written |
| 2 | wrong usage: unknown option or view name, SQL that is not a single read |
| 3 | profile not valid or incomplete, or content repository missing |
| 4 | Google session missing, expired or revoked |
| 5 | error from BigQuery or from the network; in a deploy or materialization, also a write that BigQuery refused |
| 6 | query refused because of its cost; in `tables materialize`, also a copy over the limit |
| 7 | `views check`, `views deploy`, `tables check` or `tables materialize` found at least one view or table that is not valid |
| 8 | `views diff --exit-code` found at least one view that is not equal |
| 9 | `views deploy` or `tables materialize` was refused, to protect what is there |
| 10 | `views deploy` or `tables materialize`: it is not known whether a write happened |
