# Views

The custom views of your organisation can live as SQL files in a directory, the **content
repository**, so that you can review them and keep them under version control. These commands
prepare the repository, import the views that already exist, check that every view still works,
show how the files differ from what is published and publish them.

Only [`views deploy`](#deploy-the-files) writes to BigQuery, after you have seen what it is going to
do and confirmed. The others read metadata and make dry runs, which cost nothing. The only files
these commands write are in the content repository.

The `views` commands need a Google session for the profile; see
[authentication](../getting-started/authentication.md). `content init` and `guide` do not.

The examples below use the fake profile values of the [configuration](../getting-started/configuration.md) page:
project `example-project`, read dataset `example_read`, custom dataset `example_custom`.

## Prepare the content repository

```bash
pynteracta-dtm config set content_dir ~/example-content
pynteracta-dtm content init
```

`content init` creates the directory if it is missing, with:

- `views/`, where the view files go;
- `tables/`, where the declarations of the [materialized tables](tables.md) go;
- `exports/`, where the declarations of the [exports to files](exports.md) go;
- `AGENTS.md`, a template for the conventions of your organisation: view names, objects to use,
  columns not to expose;
- `CLAUDE.md`, which points to `AGENTS.md`.

It never overwrites anything: what already exists is left as it is and listed as skipped. To
prepare another directory, use the global option:

```bash
pynteracta-dtm --content-dir ~/example-other content init
```

## The format of a view file

A view is one file, `views/<view name>.sql`. The name of the file without `.sql` is the name of the
view in the custom dataset, with the same letter case. Every name BigQuery allows is valid: letters,
digits, underscores, dashes and spaces. Other files and subdirectories of `views/` are ignored.

```sql
/* pynteracta-dtm
description = "Open tasks of the example community"
*/
SELECT task_id, title
FROM `example-project.example_read.EXAMPLE_TASKS`
WHERE status = 'OPEN'
```

- The **header** is optional. It is a comment at the very top of the file that opens with
  `/* pynteracta-dtm`. Its content is TOML, and the only key allowed is `description`, the
  description of the view in BigQuery.
- The **query** is a single read: a `SELECT`, possibly with `WITH` and set operations. A final `;`
  is allowed and is not part of the view.
- As BigQuery requires for views, tables and views are qualified at least with their dataset. There
  is no default dataset, unlike in the [`query`](reading.md) command.

### When two texts are equal

`views pull` and `views diff` ignore differences you cannot see: the kind of line ending, spaces and
tabs at the end of a line, blank lines at the top and at the bottom. Everything else counts,
comments and letter case included.

If you publish a view by pasting the whole file in the console, the header ends up in the published
SQL. It does not count as SQL, but BigQuery does not read the description from it: `views diff`
reports the description as different until you set it on the view.

## Import the published views

```bash
pynteracta-dtm views pull
pynteracta-dtm views pull example_open_tasks
pynteracta-dtm views pull --force example_open_tasks
```

`views pull` writes one file for each view of the custom dataset, or only for the views you name.
The outcome of each view is one of:

| Outcome | Meaning |
| --- | --- |
| `written` | the file was missing and has been written |
| `unchanged` | the file is equal to the published view |
| `different` | the file is different, or is not a valid view file; it was kept |
| `replaced` | as `different`, but `--force` replaced it with the published view |
| `skipped` | a materialized view, or a view in legacy SQL: they cannot be kept as files |

A file that differs is kept because it can hold work that is not published yet; a warning on
standard error reminds you of `views diff` and `--force`. A name that is not a standard view of the
custom dataset gives exit code 2, and no file is written. A file appears only when it is complete.

Two views whose names differ only in letter case cannot both have a file on a disk that ignores
case, as on macOS and Windows: the second one is reported as `different` and never overwrites the
first, not even with `--force`.

## Check the views

```bash
pynteracta-dtm views check
pynteracta-dtm views check example_open_tasks
pynteracta-dtm --output json views check
```

`views check` checks the **files**, without running them and without billing anything:

1. on your computer: file name, header, and a query that is a single read;
2. on BigQuery, with a dry run under the cap on the bytes billed of the profile.

Every view is reported, also when some are not valid; in that case the command exits with 7.

```json
[
  {
    "name": "example_open_tasks",
    "outcome": "invalid",
    "step": "dry_run",
    "reason": "Unrecognized name: example_status at [6:7]",
    "estimated_bytes": null,
    "over_limit": false,
    "depends_on": [],
    "affected_by": [],
    "columns": null,
    "stale_schema": false,
    "warnings": []
  }
]
```

`step` is the check that refused the view, `local` or `dry_run`. The positions given by BigQuery are
those of the file. A view that would process more bytes than `max_bytes_billed` is still valid: it
is marked with `over_limit` and a warning. `estimated_bytes` is `null` when BigQuery refuses the dry
run because of the cap. In the table the estimate has a unit, such as `1.0 GiB`; in JSON it is a
number of bytes.

BigQuery allows a query to return two columns with the same name, for example `SELECT title, *`, but
not a view: `views check` reports them as not valid and names the columns. Use an alias, or
`* EXCEPT (title)`. A column without a name, as in `SELECT COUNT(*)`, is not valid either: write
`SELECT COUNT(*) AS n`.

When the view is already published, `views check` compares the columns that the file returns with
those that BigQuery lists for the published view. A renamed column appears as one removed and one
added. The differences are in `columns` (`removed`, `added` and `retyped`; `null` when there are
none) and in a warning; they do not change the outcome or the exit code. `stale_schema` tells two
cases apart:

- `false`: the SQL of the file is different from the published one, and the warning lists the
  columns that the file would remove, add or change type;
- `true`: the SQL is the same, and it is BigQuery that lists columns the view does not return any
  more. See [Columns that BigQuery has not updated](#columns-that-bigquery-has-not-updated).

### Columns that BigQuery has not updated

BigQuery records the columns of a view when the view is saved, and does not compute them again when
what the view reads changes. Take a view, `example_all_tasks`, that reads everything from another
one:

```sql
SELECT * FROM example_custom.example_tasks
```

If `example_tasks` is replaced and now returns `example_due` in place of `example_deadline`,
`example_all_tasks` returns the new column at once, but BigQuery keeps listing the old one:

- a query that names the old column fails, because the view does not return it any more;
- `catalog schema`, `preview --fields`, the BigQuery console and the external tools that read the
  schema still show the old columns, and not the new ones.

The same happens to a view that reads everything from a view of the datamart, after a rename there.
`views check` reports it with a warning of its own, which names the columns and gives the remedy:

```text
Warning: 'example_all_tasks': BigQuery still lists the old columns of the published view, which already returns the new ones: removed 'example_deadline'; added 'example_due'. To update them: views deploy --refresh example_all_tasks
```

The description of the view does not count: the columns are not updated also when only the
description of the file differs. `views deploy` gives the same warning in its plan, and writes the
view again only when you ask for it: see
[Update the columns of a view that did not change](#update-the-columns-of-a-view-that-did-not-change).
`views check --published` does not compare the columns.

### Views that use other views

The references to other views of the custom dataset are listed in `depends_on`.

- `affected_by` lists the invalid views that a view depends on, directly or through others,
  including published views that have no file.
- The dry run only sees what is published. If a view uses another one whose file differs from the
  published view, or that is not published yet, a warning says that the outcome may change after
  publication.
- Views that depend on each other in a cycle are not valid.

When you name some views, the ones they depend on are checked too, but they are not listed and do
not change the exit code.

### Check the published views

```bash
pynteracta-dtm views check --published
```

With `--published` the command checks the views that are published in the custom dataset, with a dry
run of a read of each one. It does not look at the files. Run it after the nightly rebuild of the
datamart, when a column may have changed its name. From a timer or a script, exit code 7 stops the
next steps:

```bash
pynteracta-dtm --profile example views check --published && ./example-next-step.sh
```

## Compare files and published views

```bash
pynteracta-dtm views diff
pynteracta-dtm views diff example_open_tasks
pynteracta-dtm views diff --exit-code
```

| Outcome | Meaning |
| --- | --- |
| `equal` | the file and the published view are equal |
| `different` | the SQL, the description or both differ; `changed` says which |
| `only_in_file` | the view is not published |
| `unmanaged` | the view is published, but has no file |
| `conflict` | the name belongs to a table, a materialized view or a view in legacy SQL, or the file is not valid |

After the table, each different view is shown line by line, from the published view (`-`) to the
file (`+`); with `--output json` the same text is in `diff`.

For a different view, `edited` says what changed since the last `views deploy`:

| `edited` | Meaning |
| --- | --- |
| `file` | the file; the published view is as it was deployed |
| `published` | the published view, for example by hand in the console |
| `both` | the file and the published view |
| `unknown` | the published view does not come from `views deploy` |

`views diff` exits with 0 also when there are differences. With `--exit-code` it exits with 8 if at
least one view is not `equal`.

## Deploy the files

```bash
pynteracta-dtm views deploy --dry-run
pynteracta-dtm views deploy
pynteracta-dtm views deploy example_open_tasks
```

`views deploy` publishes the files as views of the custom dataset, all of them or only those you
name. It first makes a plan, with metadata and dry runs only; then it asks once for confirmation and
writes; at the end it checks the published views that depend on the replaced or refreshed ones.

| Option | Meaning |
| --- | --- |
| `--dry-run` | show the plan, ask nothing and write nothing |
| `--yes`, `-y` | do not ask for confirmation; checks and refusals still apply |
| `--adopt` | replace the named views even if they were not published by this tool |
| `--force` | replace the named views even if they were edited by hand after the last deploy |
| `--refresh` | write again the named views whose SQL is equal to the file, so that BigQuery updates the columns it lists for them |

Without an interactive terminal, or with the JSON output (`--output json` or the
`PYNTERACTA_DTM_OUTPUT` variable), the question cannot be asked: use `--yes` or `--dry-run`.

### Permissions

Your account needs these permissions on the custom dataset:

```text
bigquery.tables.create
bigquery.tables.get
bigquery.tables.list
bigquery.tables.update
```

It also needs to read what the views use and to run jobs in the project, for the dry runs. The
permission to delete is not needed: the command never deletes anything.

### The plan

The plan lists the views in the order in which they will be published, each one after those it
depends on:

| Action | Meaning |
| --- | --- |
| `create` | the view is not published |
| `replace` | the published view is different from the file |
| `refresh` | the published view is equal to the file, BigQuery has not updated its columns and you named it with `--refresh`: it is written again |
| `mark` | the published view is equal to the file; only the mark of this tool is written |
| `unchanged` | nothing to write |
| `invalid` | the view does not pass the checks of `views check` |
| `refused` | publishing would touch something to protect |

It also shows the differences line by line, the columns removed, added or with another type, the
published views that depend on the replaced or refreshed ones, and the warnings. **If even one view
is `invalid` or `refused`, nothing is published.** To publish the others, name them.

The views that are equal to the file get a dry run too, only to compare their columns with those
that BigQuery lists. A view whose columns [BigQuery has not updated](#columns-that-bigquery-has-not-updated)
stays `unchanged`: the plan shows the columns and the warning with the command, nothing is written
and the exit code is 0. If the dry run of such a view is refused, or goes over the cap without
giving the columns, a warning says that the columns could not be compared, and the plan is still
publishable.

A view that uses another one of the same plan can be refused by the dry run only because the other
is not published yet. The plan says that it is to be checked again, with the reason: the check is
repeated just before its turn, and the deploy stops there if it fails again.

When you name some views, only those are published. If one of them uses a view that is not in the plan
and whose file is different from the published one, a warning says so; if that view is not published
at all, the named one is not valid.

What is published is what the plan showed: files are not read again after the question.

### The mark, and what is protected

Each view published by this command carries a BigQuery label, `pynteracta-dtm`, whose value is a
fingerprint of its SQL and description. It lets the tool recognise what it published and notice later
changes. The SQL cannot be read back from it. Do not edit it.

- A published view **without a file** is never touched.
- A view **without the mark**, created from the console or with other tools, is replaced only with its
  name and `--adopt`. If it is equal to the file it is just marked.
- A view **edited by hand** after the last deploy is replaced only with its name and `--force`. See
  the changes with `views diff`, or bring them into the file with `views pull --force`.
- A **table**, a materialized view or a view in legacy SQL with the name of a file is never replaced,
  with any option.
- If somebody changes a view between the plan and the write, the write is refused and their version
  stays.

### What is kept of a replaced view

A view is updated in place, not deleted and created again, so its permissions and its authorisations
on other datasets are kept. Only the SQL, the description and the mark are sent: other labels and the
expiration stay as they are. If the file has no description, the published one is removed. In our test
on BigQuery, the description of a column set by hand was kept when the new SQL returned that column
with the same name and type. BigQuery does not document this, and these descriptions are not in the
file: do not rely on them.

### Update the columns of a view that did not change

```bash
pynteracta-dtm views deploy example_all_tasks --refresh --dry-run
pynteracta-dtm views deploy example_all_tasks --refresh
```

`--refresh` needs the names of the views. For each named view whose SQL is equal to the file and
whose columns BigQuery has not updated, the action is `refresh`: the view is written again in place,
and BigQuery computes its columns. Sending exactly the published text would change nothing, so the
text sent differs from it only in what [does not count](#when-two-texts-are-equal) when two texts
are compared: afterwards `views diff` still says `equal`, and the mark is the same.

- A named view whose columns are up to date stays `unchanged`: nothing is written.
- A named view whose SQL is different from the published one is replaced, or created, exactly as
  without the option.
- A view without the mark, or edited by hand, is refreshed only if you also give `--adopt` or
  `--force`. With `--refresh` alone only its mark is written, and a warning says which option is
  missing.
- If the file differs only in the description, one write updates the description and the columns.
- A view that you did not name is never written for its columns, even if the plan says that
  BigQuery has not updated them.

After the write the command reads the view once more:

- if BigQuery lists the new columns, the outcome is `refreshed`;
- if it still lists the old ones, the outcome is `stale`, with a warning. It is not an error: the
  write is not repeated and the exit code does not change. Save the view again from the BigQuery
  console;
- if the view cannot be read again, the outcome is `refreshed`, with a warning that the columns were
  not checked: run `views check`.

BigQuery limits how often the same view can be updated. A refresh that comes too soon after another
write of the same view is refused, with exit code 5: run the command again later.

### When a deploy stops

Every write is sent once, and never tried again automatically. At the first problem the command stops:
the following views are not tried, and those already published stay. The final report says what
happened to each view:

| Outcome | Meaning |
| --- | --- |
| `created`, `replaced`, `marked` | written |
| `refreshed` | written again to update its columns |
| `stale` | written again, but BigQuery still lists the old columns |
| `unchanged` | there was nothing to write |
| `invalid` | refused by the check repeated before its turn |
| `refused` | changed, or appeared, after the plan |
| `failed` | BigQuery refused the write, which did not happen |
| `uncertain` | no clear answer: the write may have happened |
| `not_attempted` | the deploy stopped before |

After an `uncertain` write the command reads the view again and reports what it finds: the new version
is published, or it is not known. Look at the view before you run the command again. Running it again
starts from where it stopped: the views already published are `unchanged`.

### Views that depend on the replaced ones

After the writes, also when the deploy stopped, the published views that depend on the replaced or
refreshed ones are checked with a dry run, as `views check --published` does. If one does not work
the command exits with 7, but the deploy stays: nothing is rolled back. With `--output json` they
are in `downstream`.

Replacing or refreshing a view can leave behind the columns that BigQuery lists for the views that
read it. For each of them that works, the command compares the columns: if BigQuery has not updated
them, the report gives the columns, `stale_schema: true` and a warning. The warning gives the
`views deploy --refresh` command when the view has a file; when it has none, save the view again
where it is managed. These views are never written by the deploy that reports them, and the exit
code does not change. A view named with `--refresh` in the same command can still be `unchanged`,
because at the time of the plan its columns were up to date: run the command once more.

### From a script

```bash
pynteracta-dtm --profile example --output json views deploy --yes
```

Standard output holds a single JSON object with `views`, `downstream`, `warnings` and, after the
writes, `stopped` (why the deploy stopped, or `null`) and `downstream_error`. With `--dry-run`, or
when nothing can be published, the object is the plan, and every `outcome` is `null`.

Every view has `columns` and `stale_schema`, as in `views check`. After a refresh `stale_schema` is
`false` for `refreshed`, `true` for `stale`, and `null` when the columns were not checked again. The
views in `downstream` have `name`, `outcome`, `reason`, `columns`, `stale_schema` and `warnings`; in
a plan only the name is known.

## Guide for coding agents

```bash
pynteracta-dtm guide
```

`guide` prints, in Markdown, how a coding agent should work with this tool: how to explore the
catalog, write a view file and check it, which limits apply and what the exit codes mean. It comes
with the installed package, so it always matches its version. The `AGENTS.md` created by
`content init` tells the agent to run it, and is the place for what is specific to your
organisation.

## From Python

The same functions are available from the library; see the [views API](../api/views.md):

```python
from pynteracta_dtm import content, views
from pynteracta_dtm.config import resolve_profile

profile = resolve_profile("example")
content.init_content(profile)
views.pull_views(profile)
for result in views.check_views(profile):
    if result.outcome == "invalid":
        print(result.name, result.step, result.reason)
different = [r for r in views.diff_views(profile) if r.outcome != "equal"]
```

To publish, make a plan, look at it and pass it on. `plan_views` writes nothing, and asking for a
confirmation is up to you:

```python
from pynteracta_dtm import deploy
from pynteracta_dtm.exceptions import DeployStoppedError

plan = deploy.plan_views(profile, ["example_open_tasks"])
if plan.publishable and not plan.empty:
    try:
        report = deploy.deploy_views(profile, plan)
    except DeployStoppedError as exc:
        report = exc.report
    for view in report.views:
        print(view.name, view.outcome)
```

To update the columns of a view, name it and pass `refresh=True`; without names `plan_views` raises
`DeployOptionError`, before any request:

```python
plan = deploy.plan_views(profile, ["example_all_tasks"], refresh=True)
```

`deploy_views` raises `DeployPlanError`, before any write, for a plan that cannot be published. When a
deploy stops it raises `DeployStoppedError`, or its subclass `UncertainWriteError` if it is not known
whether a write happened; both carry the `report`.

Invalid views and differences are results, not errors. The functions never print or read from the
terminal; errors derive from `DtmError`: `UnknownViewError` and `ViewFileError` on top of those of
the [catalog](catalog.md#from-python).

## Logs

The logs of these commands report view names, dry run job ids, bytes, counts and outcomes. They
never contain the SQL or the descriptions of the views, the names of the columns, nor the reasons
given by BigQuery. Every write of `views deploy` leaves an event with the dataset, the view, the
action and the outcome; the plan and the end of a deploy also say how many views have columns that
BigQuery has not updated.

## Exit codes

On top of the [configuration exit codes](../getting-started/configuration.md#exit-codes):

| Code | Meaning |
| --- | --- |
| 1 | a file or a directory cannot be written; `views deploy`: not confirmed |
| 2 | a name is not a view file, or not a published standard view; `views deploy`: options that cannot be used together, `--adopt`, `--force` or `--refresh` without names, or a confirmation that cannot be asked |
| 3 | `project`, `custom_dataset` or `content_dir` missing, or `content_dir` is not an existing directory |
| 4 | Google session missing, expired or revoked: run `pynteracta-dtm auth login` |
| 5 | custom dataset missing or denied, BigQuery or network error; `views deploy`: a write refused by BigQuery, or dependent views that could not be checked |
| 7 | `views check` and `views deploy`: at least one view is not valid |
| 8 | `views diff --exit-code`: at least one view is not equal |
| 9 | `views deploy`: refused, to protect what is published |
| 10 | `views deploy`: it is not known whether a write happened |
