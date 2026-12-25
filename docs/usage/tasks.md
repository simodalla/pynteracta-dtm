# Tasks

The `tasks list` and `tasks get` commands read the tasks of every community as typed records:
each task has the same fields, with clear names and types, whatever the columns of the datamart
are called. They read the global views that the Interacta platform provides to every customer, in
the read dataset of the profile, and never write anything.

They need a Google session for the profile; see [authentication](../getting-started/authentication.md). The examples
use the fake profile values of the [configuration](../getting-started/configuration.md) page.

## List the tasks

```bash
pynteracta-dtm tasks list
pynteracta-dtm --output json tasks list --state open --due-to 2030-01-31
pynteracta-dtm --output json tasks list --community 7 --community 8 --modified-since 2030-01-01
pynteracta-dtm --profile example tasks list --assignee-user 11 --timezone UTC
```

The tasks come ordered by `task_id`. Deleted tasks are left out; `--include-deleted` adds them.

| Option | Matches the tasks |
| --- | --- |
| `--state open`, `--state done`, `--state all` | open, completed, or both (the default) |
| `--community ID` | of the posts of that community |
| `--assignee-user ID` | assigned to that user |
| `--assignee-group ID` | assigned to that group |
| `--post ID` | of that post |
| `--due-from DATE` | due on or after the date |
| `--due-to DATE` | due on or before the date; a day includes the whole day |
| `--modified-since DATE` | modified on or after the date |
| `--include-deleted` | also the deleted ones |

Repeat `--community`, `--assignee-user`, `--assignee-group` or `--post` to give more ids: a task
matches if it has any of them. Different options must all match. A task without a due date does
not match `--due-from` or `--due-to`; a task whose post has no community does not match
`--community`.

A date is `2030-01-31`, `2030-01-31T09:30` or, with an offset, `2030-01-31T09:30+01:00`. Without
an offset it is read in the display time zone described below.

## Show one task

```bash
pynteracta-dtm tasks get 42
pynteracta-dtm --output json tasks get 42 --timezone Europe/Rome
```

`tasks get` shows one task as a field/value table or a JSON object, also when the task is deleted.
An id that does not exist exits with 1 and `task 42 not found`.

## The fields

| Field | From | Meaning |
| --- | --- | --- |
| `task_id` | `FACT_TASK.ID_TASK` | the task id |
| `post_id` | `FACT_TASK.ID_POST` | the id of the post of the task |
| `title` | `FACT_TASK.NOME_TASK` | the title |
| `state` | `FACT_TASK.DATA_EVSIONE` | `done` if the task has a completion date, `open` if it has not |
| `due_at` | `FACT_TASK.DATA_ASSEGNAZIONE` | the due date: despite its name, `DATA_ASSEGNAZIONE` holds when the task is due |
| `completed_at` | `FACT_TASK.DATA_EVSIONE` | when the task was completed |
| `modified_at` | `FACT_TASK.ULTIMA_MODIFICA` | the last change |
| `deleted` | `FACT_TASK.CANCELLATO` | whether the task is deleted |
| `type_id` | `FACT_TASK.TYPE_ID` | the type of the task, as the view gives it |
| `assignee_user_id` | `FACT_TASK.ID_USER` | the assignee, when it is a user |
| `assignee_group_id` | `FACT_TASK.ID_GROUP` | the assignee, when it is a group |
| `community_id` | `DATAMART_STATI_ACTUAL_CORE.ID_COMMUNITY` | the community of the post |
| `community_name` | `DATAMART_STATI_ACTUAL_CORE.NOME_COMMUNITY` | its name |
| `assignee_first_name` | `DIM_UTENTE.NOME_UTENTE` | first name of the assignee user; only with `--names` |
| `assignee_last_name` | `DIM_UTENTE.COGNOME_UTENTE` | last name; only with `--names` |
| `assignee_email` | `DIM_UTENTE.EMAIL` | email; only with `--names` |
| `assignee_group_name` | `DIM_GROUP.NOME_GROUP` | name of the assignee group; only with `--names` |

`task_id`, `post_id`, `assignee_user_id` and `assignee_group_id` are the same ids as the Interacta
API, so a task found here can be opened with the API or in the web application, if your user can
see it: the datamart holds the tasks of every community, while the API and the web application show
only those of the communities you have access to.

An empty field is `null` in JSON and an empty cell in tables and CSV. `community_id` and
`community_name` are empty when the post of the task is not in the view of the post states; the
task is listed anyway.

```json
{
  "task_id": 42,
  "post_id": 142,
  "title": "Example task",
  "state": "open",
  "due_at": "2030-01-31T10:30:00+01:00",
  "completed_at": null,
  "modified_at": "2030-01-30T09:15:02+01:00",
  "deleted": false,
  "type_id": 1,
  "assignee_user_id": 11,
  "assignee_group_id": null,
  "community_id": 7,
  "community_name": "Example community"
}
```

## Choose the fields

`--fields` takes the names of the fields to show, separated by commas, on `tasks list` and `tasks get`:

```bash
pynteracta-dtm tasks list --state open --fields title,due_at
pynteracta-dtm tasks get 42 --fields title,state --output json
pynteracta-dtm tasks list --names --fields task_id,assignee_email --export example_tasks.csv
```

Only the columns that those fields, the filters and the order need are read from BigQuery. The fields
come in the order you give, in the table, in JSON and in the exported file. Letter case, spaces around
the names, empty names and repetitions do not matter. The tasks stay ordered by `task_id`, and the
filters also work on fields you do not ask for.

Without `--fields`, the table of `tasks list` shows only these fields, to stay readable:

`task_id`, `post_id`, `title`, `state`, `due_at`, `assignee_user_id`, `assignee_group_id`,
`community_id`

and, with `--names`, also the four name fields. JSON, exported files and `tasks get` have all the
fields.

`--fields` never shows more than you could see without it. The command exits with 2 before any
request, and says which field and why, when a field does not exist, is
[hidden](#names-only-on-request) by the profile, or is a name field and `--names` is missing; also
when the list has no name at all.

## Names only on request

The names and emails of the assignees are personal data. Without `--names` the commands do not
read the views of users and groups at all, and the four name fields are left out. Ask for them
only when you need them; a coding agent is told to use `--names` only when the person asks.

Columns listed in `hidden_columns` of the profile are never read nor shown. A name in that list
can be a field name, such as `assignee_email`, or a column name, such as `EMAIL`, in any case.
Hiding `DATA_EVSIONE` hides both `completed_at` and `state`. A filter still works on a hidden
field, and if every field is hidden the command exits with 2.

## Dates and time zones

The datamart keeps the dates in UTC. On screen, in the table and in JSON, the commands show them
with their offset in the time zone of the machine, or in the one given with `--timezone` (an IANA
name such as `Europe/Rome` or `UTC`). The same zone is used to read the dates of the filters that
have no offset.

In an export the dates are in UTC with their offset, unless `--timezone` is given; in Parquet
they are timestamps with that time zone.

## Rows on screen and export

On screen, `tasks list` shows at most `max_rows` tasks of the profile (`--max-rows` can only show
fewer); when there are more, a warning on standard error tells how many and suggests `--export`.

`--export PATH` writes every matching task to a file, beyond `max_rows`, in CSV, JSON, YAML or
Parquet, from the extension or `--export-format`; the columns are named as the fields, and the
hidden fields are left out. Standard output stays empty and a summary goes to standard error.

```bash
pynteracta-dtm tasks list --state open --export example_open_tasks.csv
pynteracta-dtm tasks list --names --export example_tasks.parquet --timezone Europe/Rome
```

## Cost and checks

Before reading, the commands check from the metadata, at no cost, that the views have the columns
and types they expect. If the platform removes a column or changes its type, they stop with exit
code 7 and name the view, the column, and the expected and found types: a new version of
`pynteracta-dtm` is needed. Columns added to the views do not matter.

The query then follows the rules of [reading](reading.md): a dry run, the cap of
`max_bytes_billed` and a job without a destination table. The filter values travel as query
parameters, never inside the SQL text.

## From Python

```python
from datetime import UTC, datetime
from pathlib import Path

from pynteracta_dtm import tasks
from pynteracta_dtm.config import resolve_profile

profile = resolve_profile("example")

result = tasks.list_tasks(profile, tasks.TaskFilter(state="open", community_ids=(7,)))
for task in result.tasks:
    print(task.task_id, task.due_at)

task = tasks.get_task(profile, 42)
due = tasks.list_tasks(profile, fields=("task_id", "due_at"))
for page in tasks.iter_tasks(profile, tasks.TaskFilter(modified_since=datetime(2030, 1, 1, tzinfo=UTC))):
    print(len(page))
tasks.export_tasks(profile, Path("example_tasks.parquet"))
```

`list_tasks` returns a `TaskList` with the tasks, the total, whether the list was cut by its
`limit`, the hidden fields, the job id and the bytes. The `fields` argument works in all four functions. Without `limit` it returns every task:
`max_rows` applies only on screen. Dates are timezone-aware, in UTC. The functions never print or
read from the terminal. A wrong view schema raises `ViewSchemaError`, a missing task
`TaskNotFoundError`, an invalid filter `TaskFilterError`, a choice of `fields` that is not allowed
`FieldSelectionError`; see the [tasks API](../api/tasks.md).

## Logs

The logs report the job id, the bytes, the number of rows and the names of the filters used. They
never contain the SQL text, the filter values or the rows.

## Exit codes

On top of the [configuration exit codes](../getting-started/configuration.md#exit-codes):

| Code | Meaning |
| --- | --- |
| 1 | `tasks get`: the task does not exist; the export file cannot be written |
| 2 | a date, id, state or time zone that cannot be read; `--due-from` after `--due-to`; every field hidden; a field in `--fields` that does not exist, is hidden or needs `--names`, or no field; unknown export format |
| 3 | `project` or `read_dataset` missing; export library missing |
| 4 | Google session missing, expired or revoked: run `pynteracta-dtm auth login` |
| 5 | a view missing or denied, BigQuery or network error |
| 6 | the query would process more bytes than `max_bytes_billed`, or BigQuery stopped it at the cap |
| 7 | a view does not have the expected columns, or a row is not valid |
