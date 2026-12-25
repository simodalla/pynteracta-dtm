# pynteracta-dtm

`pynteracta-dtm` is an unofficial, third-party Python library and command-line client for the
BigQuery datamart that the Interacta™ platform makes available to its customers. It is a companion
to [`pynteracta`](https://github.com/simodalla/pynteracta), the unofficial client for the Interacta
REST API.

!!! warning "Unofficial project"

    This project is not affiliated with, endorsed by, or supported by the vendor of Interacta.
    Interacta™ is a trademark of its respective owner. Use it at your own risk.

## What it is for

The datamart exposes, as BigQuery tables and views, data that the REST API does not offer in a
convenient form for analysis. `pynteracta-dtm` aims to make that data easy to explore and to
reuse from the terminal, from Python and from scheduled jobs:

- browse the datasets, tables and columns of the datamart;
- run read-only queries with a cap on the bytes billed;
- keep custom views as SQL files under version control, and publish them to the dataset your
  organisation is allowed to write to;
- materialise and export query results.

## Project status

The project is at an early stage. The current release provides the `pynteracta-dtm` command with
`--version`, `--help`, the `config` commands, which manage
[configuration profiles](getting-started/configuration.md) (BigQuery project, datasets, OAuth client, cap on the
bytes billed), and the `auth` commands: `auth login` signs in to Google with your organisation's
OAuth client, `auth status` and `auth logout` check and close the session; see
[authentication](getting-started/authentication.md). The `catalog` commands browse the datamart: `catalog list`,
`catalog schema` and `catalog fields`, which maps the columns of a per-community view to
Interacta fields; see [catalog](usage/catalog.md). The `query` command runs read-only SQL queries under
the cap on the bytes billed, `preview` shows a few rows of a table or view without the columns the
profile hides, and both export rows to CSV, JSON, YAML (extra `[yaml]`) or Parquet (extra
`[parquet]`, or `[export]` for both); see [reading](usage/reading.md). `tasks list` lists the tasks of
every community as typed records, with filters on state, community, assignee, post and dates, and
`tasks get` shows one of them, with the names of the assignees only on request; see
[tasks](usage/tasks.md). Custom views can be kept as SQL
files: `content init` prepares the directory, `views pull` imports the published views,
`views check` checks at no cost that they work, `views diff` compares the files with what is
published, `views deploy` publishes them after showing a plan and asking for confirmation, and
`guide` prints a guide for coding agents; see [views](usage/views.md). A view can be copied into a
table of the custom dataset, replaced at every run or kept as a daily history: `tables check`
checks the declarations and `tables materialize` writes the tables after showing a plan; see
[tables](usage/tables.md). Views and tables can be written to files for the programs that do not read
BigQuery, in CSV, JSON, YAML or Parquet, also with the day in the name: `export check` checks the
declarations and `export run` writes the files; see [exports](usage/exports.md).
Every command that prints data writes a table or JSON, see
[configuration](getting-started/configuration.md#output-format): `--output` goes before or after the
command, and `PYNTERACTA_DTM_OUTPUT` sets the format once. `--fields` chooses the fields of `tasks` and
`preview`, and on a terminal a line shows the progress of the long operations.
From Python, the library gives an authenticated BigQuery client
and the same catalog, query, task, export and view functions. The features
listed above arrive one at a time; this page is updated as they land.

## Next steps

- [Installation](getting-started/installation.md): install the command and check that it runs.
- [Configuration](getting-started/configuration.md): set up a profile for your datamart.
- [Authentication](getting-started/authentication.md): sign in with `pynteracta-dtm auth login`.
- [Catalog](usage/catalog.md): browse the tables, views and fields of the datamart.
- [Reading](usage/reading.md): query, preview and export the data.
- [Tasks](usage/tasks.md): list and show the tasks of every community, with typed fields.
- [Views](usage/views.md): keep the custom views as SQL files, check, compare and publish them.
- [Tables](usage/tables.md): copy views into tables, replaced at every run or kept as a daily history.
- [Exports](usage/exports.md): write views and tables to files, also one file a day.
- [Source code](https://github.com/simodalla/pynteracta-dtm): issues and contributions are
  welcome; see `CONTRIBUTING.md` in the repository.
