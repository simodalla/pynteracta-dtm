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

## Optional extras

Exporting rows to YAML or Parquet needs an extra library, installed with an extra of the
package; CSV and JSON need nothing more:

| Extra | Adds | For |
| --- | --- | --- |
| `[yaml]` | `ruamel.yaml` | `--export` to `.yaml` and `.yml` files |
| `[parquet]` | `pyarrow` | `--export` to `.parquet` files |
| `[export]` | both | every export format |

```bash
uv tool install "pynteracta-dtm[export] @ git+https://github.com/simodalla/pynteracta-dtm"
python -m pip install "pynteracta-dtm[parquet] @ git+https://github.com/simodalla/pynteracta-dtm"
```

Without the extra, an export to that format stops before any query and says what to install;
see [reading](../usage/reading.md#formats) for the `query` and `preview` commands.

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
