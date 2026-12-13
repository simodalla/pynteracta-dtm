# pynteracta-dtm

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
a per-community view to Interacta fields, with their labels on request. The same features are
available from Python. See the
[configuration guide](https://simodalla.github.io/pynteracta-dtm/configuration/), the
[authentication guide](https://simodalla.github.io/pynteracta-dtm/authentication/) and the
[catalog guide](https://simodalla.github.io/pynteracta-dtm/catalog/). The planned features —
read-only queries with a cap on the bytes billed, custom views kept as SQL files, exports —
arrive one at a time.

## Documentation

The documentation is published at <https://simodalla.github.io/pynteracta-dtm/>.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for the development environment, the checks to run and the
commit conventions.

## License

[Apache-2.0](LICENSE).
