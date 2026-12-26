# Authentication

`pynteracta-dtm` reaches BigQuery with the Google account of the person who signs in, through
the OAuth client of your organisation. Access to the datamart comes from the Google group your
organisation was given by Interacta: the tool does not use service accounts, `gcloud` credentials
or the default credentials of the environment.

Each [profile](configuration.md) has its own session. Signing in once is enough: the session is
kept and renewed by itself until it is revoked or expires.

## Why an OAuth client is needed

In an OAuth sign-in Google always wants to know which application asks for access, not only
which person. The application is identified by an OAuth client: `google_client_id` is its public
name, the client secret its password.

- **At sign-in**, the consent address carries the client id. Google shows the consent page of
  that client, with your organisation's name, and applies the rules your Google Workspace
  administrator set for it: whether it is trusted and which scopes it may ask for.
- **When the authorization code is exchanged**, the tool presents the client id and secret to
  get the tokens.
- **At every renewal**, the session belongs to the client that obtained it: renewing it needs the
  same client id and secret, otherwise Google refuses. This is why a saved session works only
  with its client, and why the login checks that the file given with `--client-file` belongs to
  the client of the profile.

`pynteracta-dtm` is an unofficial project and has no OAuth client of its own to hand out. Each
organisation uses its own, created in its own Google Cloud project and approved by its own
administrator. The client id is not a secret and lives in the profile; the client secret is kept
only in the system keychain or in the session file with owner-only permissions. The same client
can be shared with `pynteracta`, so one client approved by your organisation serves both tools.

There is no fallback to `gcloud` credentials or to the default credentials of the environment: the
session is always the one of the person who signed in, through the client of the organisation.

## Before you start

You need, in the profile:

- `google_client_id`: the id of your organisation's OAuth client of type "Desktop";
- `project` and `read_dataset`: the login checks that your account can read that dataset.

```bash
pynteracta-dtm config set google_client_id 000000000000-example.apps.googleusercontent.com
pynteracta-dtm config set project example-project
pynteracta-dtm config set read_dataset example_read
```

You also need the **client secret** of the same OAuth client. It never goes in the config file.
At the first login, give it in one of two ways:

- `--client-file PATH`: the JSON file of the client, as downloaded from the Google Cloud console.
  Its client id must match `google_client_id`, otherwise the login stops before opening the
  browser;
- typed at the hidden prompt that appears when no secret is saved and no file is given.

The secret is saved next to the session and reused at the next logins.
`--replace-client-secret` asks for it again, for example after it is rotated.

## Scopes

The login asks Google for two scopes, and fails if either is not granted:

| Scope | Why |
|---|---|
| `https://www.googleapis.com/auth/bigquery` | the narrowest scope that allows reading the datamart and publishing views in your custom dataset, with [`views deploy`](../usage/views.md#deploy-the-files). The read-only scope does not allow running queries |
| `email` | to show which account the session belongs to |

## Signing in with a browser

```bash
pynteracta-dtm auth login
```

The command opens the browser on Google's consent page; if the browser does not open, it prints
the address on standard error. After the consent it:

1. checks that both scopes were granted;
2. reads the metadata of the read dataset of the profile, to check that your account can reach
   the datamart;
3. only then saves the session, replacing any previous one, and prints the account and the
   profile.

If any step fails, nothing is saved and the previous session, if any, stays as it was. The
command waits for the consent for 300 seconds; `--timeout SECONDS` changes it. The option does
not apply to `--no-browser`, which waits for you to paste the address.

For a profile other than the current one:

```bash
pynteracta-dtm --profile example auth login --client-file ~/Downloads/example-client.json
```

## Signing in without a browser

On a server, or on a machine reached over SSH, use `--no-browser`:

```bash
pynteracta-dtm --profile example auth login --no-browser
```

1. The command prints the consent address. Open it in a browser on another machine and give
   your consent.
2. The browser then fails to load a page on `127.0.0.1`: that is expected.
3. Copy the full address of that page from the address bar and paste it at the prompt, which
   does not show it.

An address that does not belong to this login is refused, without contacting Google. The option
works with both session stores.

## Where the session is kept

### System keychain (default)

With `session_store = "keychain"` the session is in the system keychain (macOS Keychain, Windows
Credential Locker, Secret Service on Linux), in the service `pynteracta-dtm`, entry
`google-session:<profile>`. The client secret is in the same service.

If no usable keychain is available, or the only one keeps secrets in clear text in a file, the
command fails with a configuration error: there is no silent fallback to a file.

### File with owner-only permissions

On a server without a keychain, ask for a file explicitly in the profile:

```bash
pynteracta-dtm --profile example config set session_store file
pynteracta-dtm --profile example config set session_dir ~/.local/state/pynteracta-dtm
```

The session is then in `<session_dir>/<profile>.json`, together with the client id and secret.

- The login creates `session_dir` with permissions `0700` and writes the file with permissions
  `0600`, atomically.
- Before every read or write the tool checks the permissions and the owner. If the directory is
  open to anyone but its owner, if the file allows more than owner read and write, or if either
  belongs to another user, the command stops with a configuration error that names the path, the
  permissions found and those expected. It does not read the file and does not fix the
  permissions by itself.
- The file store is not available on Windows.

## Checking the session

```bash
pynteracta-dtm auth status
```

shows, without using the network, the profile, the store and its location, whether a session
exists, the account and when you signed in. It also says when the keychain cannot be read or the
session file has wrong permissions, and when the saved session is there but cannot be read, so
you need to sign in again. It always exits with 0: it describes, it does not judge.

```bash
pynteracta-dtm auth status --check
```

also renews the session with Google and reads the read dataset again. It exits with 0 when both
work, 4 when the session is missing or refused by Google, 5 when BigQuery refuses access or the
network does not answer. Put it at the start of scheduled jobs. On a terminal, a line shows the
[progress](configuration.md#progress) while it waits.

With `--output json`, before or after the command, the status is a JSON document:

```json
{
  "profile": "example",
  "store": "keychain",
  "location": "pynteracta-dtm / google-session:example",
  "session": true,
  "account": "user@example.com",
  "login_at": "2026-01-01T09:00:00+00:00",
  "problem": null,
  "check": {"ok": true, "error": null, "message": null}
}
```

`check` is `null` without `--check`; `session` is `null` when the store cannot be read, and
`problem` then says why.

## Expired or revoked sessions

Commands get a fresh access token from the session when they need it. If the session is missing,
or Google refuses it (revoked, expired, password changed, periodic re-authentication required by
your organisation), the command says so, suggests the login command (with `--profile` when the
profile is not the current one) and exits with 4. Sign in again:

```bash
pynteracta-dtm --profile example auth login
```

## Signing out

```bash
pynteracta-dtm auth logout
```

removes the session of the profile from where it is kept, without using the network. The client
secret stays, so the next login does not ask for it; `--forget-client-secret` removes it too.
In the keychain the secret is stored once per OAuth client, so profiles with the same
`google_client_id` share it: if another profile uses the same client with the keychain, the
secret is kept and the command names that profile.
A session that `auth status` reports as not valid is removed too. Without a session, `logout`
says so and exits with 0.

```bash
pynteracta-dtm auth logout --revoke
```

also revokes the session at Google. The session is removed even if the revocation fails; the
command then says so and exits with 5.

!!! warning "Revoking ends other sessions too"

    The revocation withdraws the consent given to the OAuth client. Sessions of the same account
    with the same OAuth client end too, including those of `pynteracta` and those on other
    machines. Without `--revoke`, only the session of this profile on this machine is removed.

## Exit codes

On top of the [configuration exit codes](configuration.md#exit-codes):

| Code | Meaning |
|---|---|
| 4 | session missing, expired or revoked; login failed (consent denied, wrong pasted address, timeout, scopes not granted, client refused by Google) |
| 5 | BigQuery error (access denied, dataset not found) or network error towards Google or BigQuery |

## Logs

Logs go to standard error, from level `warning` up; change the level with the global option
`--log-level` or the environment variable `PYNTERACTA_DTM_LOG_LEVEL`:

```bash
pynteracta-dtm --log-level debug auth status --check
```

Standard output is kept for data: with `--output json` it holds only the JSON document. Logs
contain events, profile names and outcomes; never tokens, secrets, codes, consent or redirect
addresses, or e-mail addresses.

## From Python

The same operations are available from the library on a resolved profile; see the
[authentication API reference](../api/auth.md). The functions never read standard input nor write
standard output: errors are exceptions derived from `DtmError`.

```python
from pynteracta_dtm import auth
from pynteracta_dtm.config import resolve_profile
from pynteracta_dtm.exceptions import AuthenticationError

resolved = resolve_profile("example")
try:
    client = auth.bigquery_client(resolved)  # project of the profile, session of the profile
except AuthenticationError:
    print("Run 'pynteracta-dtm --profile example auth login'.")
```

| Exception | When |
|---|---|
| `ConfigurationError` | missing profile key, unusable keychain, wrong file permissions |
| `AuthenticationError` | missing or refused session, failed login |
| `BigQueryError` | BigQuery refused access, network errors |
