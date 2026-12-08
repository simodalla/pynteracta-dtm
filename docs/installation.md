# Installation

## Requirements

- Python 3.12 or later.
- [`uv`](https://docs.astral.sh/uv/) (recommended) or `pip`.

## Install the command

`pynteracta-dtm` is not published on PyPI yet: install it from the GitHub repository.

With `uv`, as a standalone tool available on your `PATH`:

```bash
uv tool install git+https://github.com/simodalla/pynteracta-dtm
```

With `pip`, inside a virtual environment:

```bash
python -m pip install git+https://github.com/simodalla/pynteracta-dtm
```

## Check the installation

```bash
pynteracta-dtm --version
```

The command prints its name and version, for example `pynteracta-dtm 0.1.0`. Run
`pynteracta-dtm --help` to see the available options.

## Upgrade or remove

```bash
uv tool upgrade pynteracta-dtm
uv tool uninstall pynteracta-dtm
```

## Working on the source code

To set up a development environment, clone the repository and follow `CONTRIBUTING.md`.
