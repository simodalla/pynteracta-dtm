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
client, cap on the bytes billed), and the `auth` commands: `auth login` signs in to Google with
your organisation's OAuth client and keeps the session in the system keychain (on a server, in a
file with strict permissions if the profile asks for it), `auth status` and `auth logout` check
and close it. From Python, the library gives an authenticated BigQuery client for a profile. See
the
[configuration guide](https://simodalla.github.io/pynteracta-dtm/configuration/) and the
[authentication guide](https://simodalla.github.io/pynteracta-dtm/authentication/). The planned
features — browsing the datamart, read-only
queries with a cap on the bytes billed, custom views kept as SQL files, exports — arrive one at a
time.

## Installation

Python 3.12 or later is required. The package is not on PyPI yet: install it from this repository.

```bash
uv tool install git+https://github.com/simodalla/pynteracta-dtm
```

or, inside a virtual environment:

```bash
python -m pip install git+https://github.com/simodalla/pynteracta-dtm
```

Then check that the command runs:

```bash
pynteracta-dtm --version
pynteracta-dtm --help
```

## Documentation

The documentation is published at <https://simodalla.github.io/pynteracta-dtm/>.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for the development environment, the checks to run and the
commit conventions.

## License

[Apache-2.0](LICENSE).
