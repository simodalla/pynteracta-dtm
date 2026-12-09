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
`--version`, `--help` and the `config` commands, which manage
[configuration profiles](configuration.md): BigQuery project, datasets, OAuth client, cap on the
bytes billed. Signing in and querying the datamart are not available yet. The features listed
above arrive one at a time; this page is updated as they land.

## Next steps

- [Installation](installation.md): install the command and check that it runs.
- [Configuration](configuration.md): set up a profile for your datamart.
- [Source code](https://github.com/simodalla/pynteracta-dtm): issues and contributions are
  welcome; see `CONTRIBUTING.md` in the repository.
