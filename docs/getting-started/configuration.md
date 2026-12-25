# Configuration

`pynteracta-dtm` reads its settings from **profiles**. A profile says which BigQuery project and
datasets to use, which OAuth client of your organisation to sign in with, where the Google
session is kept, how many bytes a query may bill and where your content repository lives. You
can keep several profiles and switch between them.

Nothing here needs a network connection or a sign-in: configuration is local.

## The config file

The tool has its own file, separate from the one of `pynteracta`, named `config.toml`:

- Linux and macOS: `$XDG_CONFIG_HOME/pynteracta-dtm/config.toml`, that is
  `~/.config/pynteracta-dtm/config.toml` when `XDG_CONFIG_HOME` is not set (the XDG convention
  is used on macOS too);
- Windows: the user configuration directory of the platform, for example
  `%LOCALAPPDATA%\pynteracta-dtm\config.toml`;
- the `PYNTERACTA_DTM_CONFIG_FILE` environment variable or the `--config-file` option point to
  another file; the option wins over the variable.

The file holds a `current_profile` key and one `[profiles.<name>]` table per profile. All the
values below are fake:

```toml
current_profile = "example"

[profiles.example]
project = "example-project-123"
read_dataset = "example_read"
custom_dataset = "example_custom"
google_client_id = "000000000000-example.apps.googleusercontent.com"
max_bytes_billed = 1073741824
max_rows = 100
hidden_columns = ["example_email"]
content_dir = "~/example-content"
export_dir = "~/example-exports"
pynteracta_profile = "example"
```

If the file does not exist, the configuration is empty and the current profile is `default`.

## Profile keys

| Key | Meaning | Default | Rules |
|---|---|---|---|
| `project` | id of the BigQuery project of the datamart | none | 6 to 30 characters: lowercase letters, digits and hyphens; starts with a letter and does not end with a hyphen. Ids with a domain prefix (`example.com:example-project`) are not accepted |
| `read_dataset` | read-only dataset, with the views provided by Interacta | none | letters, digits and underscores, at most 1024 characters |
| `custom_dataset` | your organisation's custom dataset | none | same as `read_dataset`, and different from it |
| `google_client_id` | id of your organisation's "Desktop" OAuth client | none | not empty. It is not a secret; the client secret is never stored in this file |
| `session_store` | where the Google session is kept | `keychain` | `keychain` or `file` |
| `session_dir` | directory of the session when `session_store = "file"` | none | path; required with `file`, ignored with `keychain` |
| `max_bytes_billed` | cap on the bytes billed by each query | `1073741824` (1 GiB) | integer greater than zero |
| `max_rows` | most rows a query or a preview shows on the screen | `100` | integer greater than zero |
| `hidden_columns` | columns that `preview` never shows nor exports | none | list of column names; in `config set`, in environment variables and options, names separated by commas |
| `content_dir` | directory of the content repository, used by the `content`, [`views`](../usage/views.md), [`tables`](../usage/tables.md) and [`export`](../usage/exports.md) commands | none | path |
| `export_dir` | directory where `export run` writes the [exported files](../usage/exports.md); it is created if missing | none | path |
| `pynteracta_profile` | `pynteracta` profile used for field labels | none | not empty |

In paths, `~` stands for your home directory. Only the form of the values is checked: the tool
does not check that the project, the datasets, the client or the directories exist.

Any other key, in the file or in `config set`, is an error: secrets and tokens cannot end up in
the file by mistake.

Project, datasets and the other keys without a default are optional in the file, so that the
`config` commands work on a new or incomplete profile. A command that needs one of them fails
with a configuration error that says how to set it.

## Precedence

Each key is resolved from the weakest to the strongest source:

1. the default value in the table above;
2. the value in the profile of the config file;
3. the environment variable `PYNTERACTA_DTM_<KEY IN UPPER CASE>`, for example
   `PYNTERACTA_DTM_MAX_BYTES_BILLED`; an empty variable counts as unset;
4. the global command-line option, for example `--max-bytes-billed`, or the override passed
   from Python.

Two keys are an exception: `max_rows` and `hidden_columns`, the limits of the
[reading](../usage/reading.md) commands. The environment variable and the option can only make them
stricter, never looser; only the config file loosens them:

- `max_rows` is the lowest of the value in the file (or the default, 100) and those of the
  variable and the option. Raising it above 100 needs `config set max_rows`.
- `hidden_columns` is the union of the lists of the file, the variable and the option: they add
  columns, and an empty value removes none.

`config show` reports as source the one that decides the value: for `max_rows` the source of the
lowest value, for `hidden_columns` the strongest source that added a column.

```bash
pynteracta-dtm config set max_rows 50
pynteracta-dtm --max-rows 500 config show        # max_rows stays 50, source file
pynteracta-dtm --max-rows 20 config show         # max_rows is 20, source cli
pynteracta-dtm --hidden-columns "" config show   # the hidden columns of the file stay
```

The profile to use is the one given with `--profile`, otherwise `PYNTERACTA_DTM_PROFILE`,
otherwise `current_profile` in the file, otherwise `default`. A profile named in any of these
ways that does not exist in the file is an error, except `default`, which then counts as an
empty profile: on a server, environment variables alone are enough.

```bash
export PYNTERACTA_DTM_PROJECT=example-project-123
export PYNTERACTA_DTM_READ_DATASET=example_read
export PYNTERACTA_DTM_CUSTOM_DATASET=example_custom
pynteracta-dtm config show
```

Values from any source follow the same rules: an invalid environment variable or option is a
configuration error that names the variable or the option.

| Environment variable | Purpose |
|---|---|
| `PYNTERACTA_DTM_CONFIG_FILE` | path of the config file |
| `PYNTERACTA_DTM_PROFILE` | profile to use |
| `PYNTERACTA_DTM_OUTPUT` | [output format](#output-format) when no option gives it: `table` or `json` |
| `PYNTERACTA_DTM_LOG_LEVEL` | level of the logs, when `--log-level` is not given |
| `PYNTERACTA_DTM_PROJECT`, `PYNTERACTA_DTM_READ_DATASET`, `PYNTERACTA_DTM_CUSTOM_DATASET`, `PYNTERACTA_DTM_GOOGLE_CLIENT_ID`, `PYNTERACTA_DTM_SESSION_STORE`, `PYNTERACTA_DTM_SESSION_DIR`, `PYNTERACTA_DTM_MAX_BYTES_BILLED`, `PYNTERACTA_DTM_MAX_ROWS`, `PYNTERACTA_DTM_HIDDEN_COLUMNS`, `PYNTERACTA_DTM_CONTENT_DIR`, `PYNTERACTA_DTM_EXPORT_DIR`, `PYNTERACTA_DTM_PYNTERACTA_PROFILE` | one per profile key |

## Global options

Global options apply to every command and go **before** the command name:

```bash
pynteracta-dtm --profile example --output json config show
```

- `--profile NAME` and `--config-file PATH`;
- `--output table|json`, or `-o`: format of the commands that print data (default `table`); it is also
  accepted [after the command](#output-format);
- `--log-level LEVEL`: level of the logs on standard error, one of `debug`, `info`, `warning`
  (default), `error`, `critical`; without the option, the environment variable
  `PYNTERACTA_DTM_LOG_LEVEL` sets it, and an invalid value there is a configuration error
  (except for `--help`, which still works);
- `--version`, or `-V`: print the version and exit;
- one option per profile key: `--project`, `--read-dataset`, `--custom-dataset`,
  `--google-client-id`, `--session-store`, `--session-dir`, `--max-bytes-billed`,
  `--max-rows`, `--hidden-columns`, `--content-dir`, `--export-dir`, `--pynteracta-profile`.

`max_rows` and `hidden_columns` are used by the [reading](../usage/reading.md) commands. Their global
options can only make them stricter, as explained under [precedence](#precedence); the
`--max-rows` option of `query` and `preview`, after the command name, also can only lower the
rows shown.

`--help`, or `-h`, works on `pynteracta-dtm`, on every group and on every command. `-y` is the short
form of `--yes` in `views deploy` and `tables materialize`.

## Output format

The commands that print data write a table or, with `--output json`, a JSON document. Write the
option, or its short form `-o`, before or after the command: these lines do the same.

```bash
pynteracta-dtm --output json config show
pynteracta-dtm config show --output json
pynteracta-dtm config show -o json
```

To choose the format once, for example for a script or a coding agent, set the environment variable:

```bash
export PYNTERACTA_DTM_OUTPUT=json
pynteracta-dtm config show
```

The format comes from the first of these that is given: the option after the command, the option
before the command, the variable, `table`. An empty variable counts as unset, and letter case does
not matter. The format never changes by itself: without an option or the variable it is a table, also
when the output goes to a file or to another program.

An invalid value of the variable is a configuration error (3) for the commands that would use it;
`--help`, `--version`, an explicit option and the commands that do not print data still work.

After the command, `--output` is accepted only where it has an effect: not by `config set`,
`config add-profile`, `config remove-profile`, `config use-profile`, `auth login` and `auth logout`,
which only print a confirmation. Errors, warnings and logs are always text, on standard error.

### Tables and JSON

What a table and a JSON document look like depends on where standard output goes; the data are the
same.

| | On a terminal | To a file or another program |
|---|---|---|
| Table | fits the width of the terminal, long values wrap | as wide as needed: one line of text per row, whole values, line breaks written `\n` |
| JSON | indented | on a single line |

In tables, estimates, caps and bytes billed have a unit: `512 B`, `1.0 GiB`. In JSON they are whole
numbers of bytes, and the `config` commands always show `max_bytes_billed` as the number to write in
the profile.

## Progress

When standard error is a terminal, the commands that wait for BigQuery (`auth status --check` and the
`catalog`, `query`, `preview`, `tasks`, `views`, `tables` and `export` commands) show there one line
with what they are doing and the time elapsed; when they work on several objects, also which one and
how many there are:

```text
Copying example_table (2 of 5) 1m12s
```

The line disappears at the end, before a question, and after an error or an interruption. It never
shows rows, SQL text or values of the filters. When standard error is not a terminal, as in a timer or
under a coding agent, nothing is written. Standard output never changes, and the Python functions never
write the progress.

## What changed

Earlier versions had none of the above, except `--output` before the command. Commands, options and
exit codes that worked before still work. What looks different is only this:

1. outside a terminal, tables are as wide as needed instead of having a fixed width;
2. in tables, bytes have a unit;
3. the table of `tasks list` shows [fewer fields](../usage/tasks.md#choose-the-fields); JSON and exported
   files still have them all;
4. outside a terminal, JSON is on a single line; the content is the same.

A script that reads tables should read JSON instead.

## The `config` commands

They read and write the file chosen as above and work on the chosen profile.

| Command | What it does |
|---|---|
| `config set KEY VALUE` | writes the key in the profile, creating the file, its directory and the profile if needed. The key and the resulting profile are checked first; if they are invalid nothing is written. Comments, other profiles and formatting are kept |
| `config get KEY` | prints the value of the key as written in the file |
| `config list` | lists the profiles of the file and their keys; `*` marks the current profile |
| `config show` | shows the resolved profile: every key, its effective value and its source (`default`, `file`, `env`, `cli`) |
| `config add-profile NAME` | adds an empty profile |
| `config remove-profile NAME` | removes a profile; removing the current one resets the current profile to `default` |
| `config use-profile NAME` | makes an existing profile the current one |

```bash
pynteracta-dtm config add-profile example
pynteracta-dtm config use-profile example
pynteracta-dtm config set project example-project-123
pynteracta-dtm config set read_dataset example_read
pynteracta-dtm config set custom_dataset example_custom
pynteracta-dtm config set max_bytes_billed 2147483648
pynteracta-dtm config set hidden_columns "example_email,example_phone"
pynteracta-dtm config show
```

A value that starts with `-` goes after `--`: `pynteracta-dtm config set -- KEY -VALUE`.

To keep the session in a file, as on a server, set the directory first:

```bash
pynteracta-dtm config set session_dir /srv/example/session
pynteracta-dtm config set session_store file
```

No command ever rewrites a file it cannot read: fix the file by hand first.

### JSON output

With `--output json`, `list`, `get` and `show` print one JSON document on standard output and
nothing else. The examples in this documentation are indented as on a terminal.

`config list`:

```json
{
  "current_profile": "example",
  "profiles": {
    "example": {"project": "example-project-123", "max_bytes_billed": 2048}
  }
}
```

`config get project`:

```json
{"profile": "example", "key": "project", "value": "example-project-123"}
```

`config show` (paths expanded, `null` for keys without a value):

```json
{
  "profile": "example",
  "config_file": "/home/example/.config/pynteracta-dtm/config.toml",
  "fields": {
    "project": {"value": "example-project-123", "source": "file"},
    "max_bytes_billed": {"value": 1073741824, "source": "default"},
    "content_dir": {"value": null, "source": null}
  }
}
```

The real `show` output lists every key.

## Exit codes

| Code | Meaning |
|---|---|
| 0 | success |
| 1 | `config get` of a key that is not set in the file |
| 2 | usage error: unknown command or option, an `--output` value other than `table` and `json`, or `--output` after a command that does not accept it |
| 3 | configuration error: unreadable TOML, unknown key, invalid value from any source, `PYNTERACTA_DTM_OUTPUT` included, profile not found, profile already existing in `add-profile`; unusable keychain or wrong permissions of the session file |
| 4 | Google session missing, expired or revoked, or login failed; see [authentication](authentication.md#exit-codes) |
| 5 | BigQuery error or network error towards Google or BigQuery |
| 6 | query refused because it would bill more bytes than `max_bytes_billed`; see [reading](../usage/reading.md#exit-codes) |
| 7 | `views check` found at least one view that is not valid; see [views](../usage/views.md#exit-codes) |
| 8 | `views diff --exit-code` found at least one view that is not equal; see [views](../usage/views.md#exit-codes) |

Error messages go to standard error and say what to fix: the file and, when known, the profile,
the key, the environment variable or the option the wrong value comes from.

## From Python

The same resolution is available from the library; see the
[configuration API reference](../api/config.md).

```python
from pynteracta_dtm.config import resolve_profile

resolved = resolve_profile("example", overrides={"max_bytes_billed": 2_147_483_648})
project = resolved.require("project")  # raises ConfigurationError if missing
print(resolved.sources["max_bytes_billed"])  # "cli"
```
