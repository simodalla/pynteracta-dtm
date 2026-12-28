# Installation

## Requirements

- Python 3.12 or later.
- [`uv`](https://docs.astral.sh/uv/) (recommended), [`pipx`](https://pipx.pypa.io/) or `pip`.

## Install the command

`pynteracta-dtm` is published on [PyPI](https://pypi.org/project/pynteracta-dtm/).

With `uv`, as a standalone tool available on your `PATH`:

```bash
uv tool install pynteracta-dtm
```

With `pipx`, which works the same way:

```bash
pipx install pynteracta-dtm
```

With `pip`, inside a virtual environment. This is also the way to use the library from your own
Python code:

```bash
python -m pip install pynteracta-dtm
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
uv tool install "pynteracta-dtm[export]"
pipx install "pynteracta-dtm[export]"
python -m pip install "pynteracta-dtm[parquet]"
```

Without the extra, an export to that format stops before any query and says what to install;
see [reading](../usage/reading.md#formats) for the `query` and `preview` commands.

## Check the installation

```bash
pynteracta-dtm --version
```

The command prints its name and version, for example `pynteracta-dtm 0.2.0`. Run
`pynteracta-dtm --help` to see the available options.

## Upgrade or remove

```bash
uv tool upgrade pynteracta-dtm
uv tool uninstall pynteracta-dtm
```

What changed in each version is in the
[changelog](https://github.com/simodalla/pynteracta-dtm/blob/main/CHANGELOG.md). Before version 1.0 a
new minor version, such as 0.3.0 after 0.2.1, can contain incompatible changes.

### From an installation made from git

Before version 0.2.0 the package was installed from its git repository. To move to PyPI, ask for the
upgrade: without `--upgrade`, `uv` keeps the version it finds.

```bash
uv tool install --upgrade pynteracta-dtm
```

If you had an extra, name it again: `"pynteracta-dtm[export]"`. Profiles and sessions are not touched.

## Install a given version on a server

Where timers run the commands, install an exact version, so that it changes only when you decide:

```bash
uv tool install "pynteracta-dtm==0.2.0"
```

`uv tool upgrade` leaves an exact version alone. To move to another one, name it:

```bash
uv tool install "pynteracta-dtm==0.2.1"
```

If something does not work, go back to the previous version in the same way:

```bash
uv tool install "pynteracta-dtm==0.2.0"
```

With an extra, write it before the version: `"pynteracta-dtm[export]==0.2.0"`. The exact version covers
`pynteracta-dtm` only: each installation takes the versions of its dependencies available at that time.

## Working on the source code

To set up a development environment, clone the repository and follow `CONTRIBUTING.md`.
