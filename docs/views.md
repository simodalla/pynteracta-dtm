# Views

The custom views of your organisation can live as SQL files in a directory, the **content
repository**, so that you can review them and keep them under version control. These commands
prepare the repository, import the views that already exist, check that every view still works and
show how the files differ from what is published.

None of these commands writes to BigQuery. They read metadata and make dry runs, which cost
nothing; the only files they write are in the content repository. Publishing a view from its file
is not available yet: until it is, do it by hand, for example from the BigQuery console.

The `views` commands need a Google session for the profile; see
[authentication](authentication.md). `content init` and `guide` do not.

The examples below use the fake profile values of the [configuration](configuration.md) page:
project `example-project`, read dataset `example_read`, custom dataset `example_custom`.

## Prepare the content repository

```bash
pynteracta-dtm config set content_dir ~/example-content
pynteracta-dtm content init
```

`content init` creates the directory if it is missing, with:

- `views/`, where the view files go;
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
    "warnings": []
  }
]
```

`step` is the check that refused the view, `local` or `dry_run`. The positions given by BigQuery are
those of the file. A view that would process more bytes than `max_bytes_billed` is still valid: it
is marked with `over_limit` and a warning. `estimated_bytes` is `null` when BigQuery refuses the dry
run because of the cap.

BigQuery allows a query to return two columns with the same name, for example `SELECT title, *`, but
not a view: `views check` reports them as not valid and names the columns. Use an alias, or
`* EXCEPT (title)`.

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
file (`+`); with `--output json` the same text is in `diff`. The command does not say who made the
change, whether the file or the published view was edited.

`views diff` exits with 0 also when there are differences. With `--exit-code` it exits with 8 if at
least one view is not `equal`.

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

The same functions are available from the library; see the [views API](api/views.md):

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

Invalid views and differences are results, not errors. The functions never print or read from the
terminal; errors derive from `DtmError`: `UnknownViewError` and `ViewFileError` on top of those of
the [catalog](catalog.md#from-python).

## Logs

The logs of these commands report view names, dry run job ids, bytes, counts and outcomes. They
never contain the SQL or the descriptions of the views, nor the reasons given by BigQuery.

## Exit codes

On top of the [configuration exit codes](configuration.md#exit-codes):

| Code | Meaning |
| --- | --- |
| 1 | a file or a directory cannot be written |
| 2 | a name is not a view file, or not a published standard view |
| 3 | `project`, `custom_dataset` or `content_dir` missing, or `content_dir` is not an existing directory |
| 4 | Google session missing, expired or revoked: run `pynteracta-dtm auth login` |
| 5 | custom dataset missing or denied, BigQuery or network error |
| 7 | `views check`: at least one view is not valid |
| 8 | `views diff --exit-code`: at least one view is not equal |
