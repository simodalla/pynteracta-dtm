# Contributing to pynteracta-dtm

## Development environment

You need Python 3.12 or later and [`uv`](https://docs.astral.sh/uv/).

```bash
git clone git@github.com:simodalla/pynteracta-dtm.git
cd pynteracta-dtm
uv sync
uv run pre-commit install
```

`uv sync` creates `.venv` from `uv.lock`. `pre-commit install` sets up both the `pre-commit` and
the `commit-msg` hooks.

## Branch and commit conventions

- Work happens on a branch, never on `main`. Every change of behaviour follows a written spec and
  lives on that spec's branch, named `spec_<nn>_<name>` (for example `spec_01_bootstrap`).
- Commits follow [Conventional Commits](https://www.conventionalcommits.org/): `feat:`, `fix:`,
  `perf:`, `refactor:`, `docs:`, `test:`, `build:`, `ci:`, `chore:`. The `commit-msg` hook rejects
  a message that does not.
- The description after the prefix is written in Italian, like comments, docstrings and the
  project's internal documents. The command-line interface is in English. `README.md` and the
  pages under `docs/` are written in English and translated into Italian; see
  [Documentation](#documentation).
- Names of classes, functions and variables are in English.

## Checks

All of these must pass before a change is merged. The CI runs them on every push and pull request,
on Python 3.12 to 3.15.

```bash
uv run ruff check .
uv run ruff format --check .
uv run ty check
uv run pytest -m "not integration"
```

Coverage is measured on the whole package, including files no test imports. The command prints
the total and the detail per file, and fails when the total is under 85 %:

```bash
uv run pytest -m "not integration" --cov --cov-report=term-missing
```

Two more checks cover the documentation site and the hooks on every file:

```bash
uv run python scripts/docs_site.py build
uv run pre-commit run --all-files
```

These thresholds and rules are not relaxed to make a change pass.

Every Python file under `src/`, `tests/` and `scripts/` starts with
`# SPDX-License-Identifier: Apache-2.0`.

## Tests

### Linking a test to an acceptance criterion

Each acceptance criterion of a spec has an id such as `01-C04`. A test declares the criterion it
demonstrates with the `criterio` marker:

```python
import pytest


@pytest.mark.criterio("01-C04")
def test_something():
    ...
```

Markers are checked strictly: a misspelled marker fails the collection instead of being ignored.

### No network in the normal run

The normal run (`-m "not integration"`) never uses the network. A guard in `tests/conftest.py`
makes a test fail with `NetworkAccessBlocked` when it resolves a non-local host name or connects
to an address that is not loopback. Do not work around it: replace the network call with a fake.

### Integration tests

Integration tests use a real BigQuery project. They live in `tests/integration/`, receive the
`integration` marker automatically from their location, and are never part of the normal run or of
the CI. They run only on request:

```bash
uv run pytest -m integration
```

They read the profile from environment variables that are not versioned, and skip when any is
missing:

| Variable | Value |
| --- | --- |
| `DTM_IT_PROFILE` | name of a profile whose Google session is already open in the system keychain |
| `DTM_IT_PROJECT` | BigQuery project of that profile |
| `DTM_IT_READ_DATASET` | read dataset of that profile |
| `DTM_IT_CLIENT_ID` | id of the OAuth client used to open the session |
| `DTM_IT_COMMUNITY_VIEW` | optional: a per-community view of the read dataset, for the catalog field map |
| `DTM_IT_PREVIEW_TABLE` | optional: a table of the read dataset, for the preview test |
| `DTM_IT_PREVIEW_VIEW` | optional: a view of the read dataset, for the preview test |
| `DTM_IT_CUSTOM_DATASET` | optional: custom dataset of that profile, for the views test, which only reads it, and the tests that write |
| `DTM_IT_ALLOW_WRITES` | optional: `1` allows the deploy, materialization and export tests to write to the custom dataset; see below |

Open the session first, then run the tests:

```bash
uv run pynteracta-dtm --profile <name> auth login
```

```bash
DTM_IT_PROFILE=<name> DTM_IT_PROJECT=<project> DTM_IT_READ_DATASET=<dataset> \
  DTM_IT_CLIENT_ID=<client-id> uv run pytest -m integration
```

Without `DTM_IT_ALLOW_WRITES` the tests only read: they renew the session, look up the read
dataset, read the catalog metadata, run small read-only queries (a dry run first, always under the bytes billed cap) and
preview a few rows; the views test reads the metadata of the custom dataset and only makes dry runs.
`tests/integration/test_tasks_live.py` checks the schemas of the global task views, lists a few
tasks modified in the last 30 days and reads one of them by id, checking only types and time
zones.
The export and views tests write only to a temporary folder. Never commit identifiers, credentials
or data of a real organisation, in tests, examples or documentation. Example values must be fake
and recognisable as such.

#### The tests that write

`tests/integration/test_deploy_live.py` publishes views to the real custom dataset,
`tests/integration/test_materialize_live.py` materializes tables there, and
`tests/integration/test_exports_live.py` creates two views and a table there to export them to a
temporary folder. They are skipped unless `DTM_IT_ALLOW_WRITES=1`. Set it only for these tests,
together with the other variables:

```bash
DTM_IT_ALLOW_WRITES=1 uv run pytest -m integration tests/integration/test_deploy_live.py
```

```bash
DTM_IT_ALLOW_WRITES=1 uv run pytest -m integration -s tests/integration/test_materialize_live.py
```

```bash
DTM_IT_ALLOW_WRITES=1 uv run pytest -m integration -s tests/integration/test_exports_live.py
```

- They create views and tables named `zz_pynteracta_dtm_test_<random>_…`, which read no data of the
  datamart: the rows of the materialization test are fake and come from `UNNEST`. If an object with
  one of those names exists already, they stop before writing.
- At the end, also after an error, they delete the objects with the names of that run, and no other.
  If some are left, they fail and say how many: delete them by hand, looking for the prefix. If the
  process is killed, the cleanup does not run: look for the prefix then too.
- The account needs the permission to delete in the custom dataset, which `views deploy` and
  `tables materialize` themselves do not need.
- The deploy test also checks, twice in a row, that `views deploy --refresh` makes BigQuery update
  the columns it lists for a view that reads everything from another one. It waits some seconds
  between the two rounds, because BigQuery refuses updates of the same view that are too close.
- The materialization test checks that a replaced table keeps its description and labels, that a
  second run on the same day does not duplicate the rows of a history, and that the expiration of
  the partitions is set and removed. With `-s` it also prints what BigQuery does not document: the
  rows reported for a history, and whether the dataset has a default expiration that applies to
  the tables it creates.
- The export test writes a view and a table of fake rows to CSV, JSON, YAML and Parquet files and
  checks their rows and columns; the exports themselves only read from BigQuery. With `-s` it also
  prints whether the rows of a view with `ORDER BY` keep their order in the file, and the bytes
  billed that the report gives next to those of the job. It needs the `export` extra.

## Building the package

```bash
uv build
uv run python scripts/check_dist.py dist
```

`check_dist.py` checks that the sdist and the wheel contain `LICENSE`, declare Python 3.12 or
later and the Apache-2.0 license, and carry the version written in
`src/pynteracta_dtm/__init__.py`, and that the sdist holds nothing but the package source and
its metadata files; then it installs the wheel in a clean virtual environment and runs
`pynteracta-dtm --version`. It expects exactly one sdist and one wheel in the folder: remove
older builds from `dist/` first.

## Documentation

The site is built with [Zensical](https://zensical.org/) from `docs/` and `mkdocs.yml`, and is
published to GitHub Pages on every push to `main`: in English at the root, in Italian under `/it/`.
One command compares the two languages, then builds both sites in strict mode, so broken links and
anchors fail. It reports every problem it finds before it stops:

```bash
uv run python scripts/docs_site.py build
```

### Previewing

To see both languages, build and serve them on <http://127.0.0.1:8000/>. The pages do not reload
by themselves: after a change run the `build` command above in another terminal, then reload the
page.

```bash
uv run python scripts/docs_site.py serve
```

To write an English page with automatic reload, use Zensical directly. It uses the same port, does
not show the Italian site and removes it from `site/`: run `build` again afterwards.

```bash
uv run zensical serve
```

### Translations

The Italian version of `page.md` is `page.it.md`, in the same folder; the Italian version of
`README.md` is `README.it.md`. When you change a page, change its translation in the same commit.
This command compares the two languages without building the site, and runs as a pre-commit hook
too:

```bash
uv run python scripts/docs_site.py check
```

- Headings have the same levels and order. In `docs/`, each Italian heading keeps the English
  anchor: `## Colonne nascoste { #hidden-columns }`. In the README leave the anchor out, because
  GitHub and PyPI would show it as text.
- Code blocks have the same number, order and language. Translate only the comments inside them.
- Links have the same addresses, each the same number of times. In `README.it.md` the links to the
  site go to the pages under `/it/`.
- Each entry of `nav` in `mkdocs.yml` has its Italian title in `extra.i18n.it.nav`, even when the
  title does not change.
- An `.it.md` file needs its English page. An English page without a translation is accepted, and
  appears in English under `/it/`.
- Technical terms, and names of commands, options, configuration keys and classes, stay in English.

### Moving a page

Published addresses must keep working. When you move or rename a page, move its translation too,
add a line to `redirect_maps` in `mkdocs.yml` from the old path to the new one, and add the new
addresses, in both languages, to `tests/fixtures/docs_site/published_urls.txt`. Do not remove
anything from that list: a test checks that each address is still a page or a redirect.

### Internal documents

Specs, the requirements document and the decision records under `specs/` are internal working
documents and are not part of the site.

## Dependency updates

Dependabot opens grouped pull requests every Monday for Python dependencies (`pyproject.toml` and
`uv.lock`), GitHub Actions and pre-commit hook revisions. Its commits already carry a Conventional
Commits prefix (`build:` for runtime dependencies, `chore:` for development dependencies and
hooks, `ci:` for actions), so they pass the commit-message hook as they are. Review them like any
other pull request: the full CI runs on them.

To update by hand:

```bash
uv lock --upgrade                 # all dependencies
uv lock --upgrade-package typer   # a single one
uv run pre-commit autoupdate      # pre-commit hook revisions
```

`ty` is pinned to a minor version: `ty~=1.3.0` in the `dev` group of `pyproject.toml` and
`rev: v1.3.0` for the `astral-sh/ty-pre-commit` hook. Moving to a new minor is a deliberate
change: bump both together and fix the new diagnostics in the same branch. Do not accept a
Dependabot pull request, or keep a revision from `autoupdate`, that changes only one of the two.

## License

Contributions are accepted under the [Apache-2.0 license](LICENSE).
