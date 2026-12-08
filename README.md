# pynteracta-dtm

Unofficial, third-party Python library and command-line client for the BigQuery datamart that the
Interacta™ platform makes available to its customers.

It is a companion to [`pynteracta`](https://github.com/simodalla/pynteracta), the unofficial client
for the Interacta REST API.

> **Unofficial project.** `pynteracta-dtm` is not affiliated with, endorsed by, or supported by the
> vendor of Interacta. Interacta™ is a trademark of its respective owner. Use it at your own risk.

## Status

Early stage. The current version only provides the package skeleton: the `pynteracta-dtm` command
answers to `--version` and `--help`. The planned features — browsing the datamart, read-only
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
