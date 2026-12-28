# pynteracta-dtm

*Read this in Italian: [README.it.md](https://github.com/simodalla/pynteracta-dtm/blob/main/README.it.md).*

Unofficial, third-party Python library and command-line client for the BigQuery datamart that the
Interacta™ platform makes available to its customers.

It is a companion to [`pynteracta`](https://github.com/simodalla/pynteracta), the unofficial client
for the Interacta REST API.

> **Unofficial project.** `pynteracta-dtm` is not affiliated with, endorsed by, or supported by the
> vendor of Interacta. Interacta™ is a trademark of its respective owner. Use it at your own risk.

## Status

Early stage. The current version provides the `pynteracta-dtm` command with `--version`, `--help`,
the `config` commands, which manage configuration profiles (BigQuery project, datasets, OAuth
client, cap on the bytes billed), the `auth` commands: `auth login` signs in to Google with
your organisation's OAuth client and keeps the session in the system keychain (on a server, in a
file with strict permissions if the profile asks for it), `auth status` and `auth logout` check
and close it, and the `catalog` commands: `catalog list` lists the tables and views of the
datasets, `catalog schema` shows the columns of one of them, `catalog fields` maps the columns of
a per-community view to Interacta fields, with their labels on request, `query` runs read-only
SQL queries under the cap on the bytes billed, and `preview` shows a few rows of a table or view
without the columns the profile hides; both export rows to CSV, JSON, YAML (extra `[yaml]`) or
Parquet (extra `[parquet]`, or `[export]` for both). `tasks list` lists the tasks of every
community as typed records, with filters on state, community, assignee, post and dates, and
`tasks get` shows one of them; the names of the assignees come only on request. Custom views can be kept as SQL files:
`content init` prepares the directory, `views pull` imports the published views, `views check`
checks at no cost that they work, `views diff` compares the files with what is published,
`views deploy` publishes them after showing a plan and asking for confirmation, and `guide` prints a guide for coding agents.
A view can be copied into a table of the custom dataset, replaced at every run or kept as a daily
history: `tables check` checks the declarations and `tables materialize` writes the tables.
Views and tables can be written to CSV, JSON, YAML or Parquet files for the programs that do not
read BigQuery, also with the day in the name of the file: `export check` checks the declarations
and `export run` writes the files.
Every command that prints data writes a table or JSON: `--output` goes before or after the
command, and `PYNTERACTA_DTM_OUTPUT` sets the format once. `--fields` chooses the fields of `tasks` and
`preview`, and on a terminal a line shows the progress of the long operations.
The same features are available from Python. See the
[configuration guide](https://simodalla.github.io/pynteracta-dtm/getting-started/configuration/), the
[authentication guide](https://simodalla.github.io/pynteracta-dtm/getting-started/authentication/), the
[catalog guide](https://simodalla.github.io/pynteracta-dtm/usage/catalog/), the
[reading guide](https://simodalla.github.io/pynteracta-dtm/usage/reading/), the
[tasks guide](https://simodalla.github.io/pynteracta-dtm/usage/tasks/), the
[views guide](https://simodalla.github.io/pynteracta-dtm/usage/views/), the
[tables guide](https://simodalla.github.io/pynteracta-dtm/usage/tables/) and the
[exports guide](https://simodalla.github.io/pynteracta-dtm/usage/exports/). The planned features arrive one
at a time.

## Installation

The package is on [PyPI](https://pypi.org/project/pynteracta-dtm/) and needs Python 3.12 or later.
With [`uv`](https://docs.astral.sh/uv/), as a command available on your `PATH`:

```bash
uv tool install pynteracta-dtm
pynteracta-dtm --version
```

The [installation guide](https://simodalla.github.io/pynteracta-dtm/getting-started/installation/)
covers `pipx` and `pip`, the optional extras for YAML and Parquet, and how to install a given version
on a server.

## Documentation

The documentation is published at <https://simodalla.github.io/pynteracta-dtm/>.

## Contributing

See [CONTRIBUTING.md](https://github.com/simodalla/pynteracta-dtm/blob/main/CONTRIBUTING.md) for the
development environment, the checks to run and the commit conventions.

## License

[Apache-2.0](https://github.com/simodalla/pynteracta-dtm/blob/main/LICENSE).
