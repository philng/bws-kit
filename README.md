# bws-kit

Small helpers around [Bitwarden Secrets Manager](https://bitwarden.com/products/secrets-manager/)
(`bws`) and the Bitwarden password manager CLI (`bw`), shared by several repos
and hosts: save the access token safely, run commands with secrets as
environment variables (from one or more projects), create secrets only when
they're missing, and copy secrets into your personal vault.

One Python file, standard library only (Python 3.9+). Nothing is cached on
disk except the access token.

## Install

On any Linux or macOS host, as your own user (no root):

```sh
curl -fsSLO https://raw.githubusercontent.com/philng/bws-kit/v0.1.0/install.sh
sh install.sh 0.1.0 --sha256 <sha256 from the release page>
```

It installs `bws-kit` and the `bws` version it's tested with (2.0.0, checked
against Bitwarden's published SHA-256) into `~/.local/bin`. Rerunning is safe.
`--no-bws` skips `bws` if you install it yourself. Pin the version and checksum
in whatever installs it (a bootstrap script, Ansible), so every host runs the
same code.

## Quick start

```sh
bws-kit login --project <project name>   # asks for the access token, creates the project if missing
bws-kit doctor                           # checks the tools, the token and the project
bws-kit run -- env | grep MY_SECRET      # run anything with the project's secrets
```

The access token comes from *Secrets Manager → Machine accounts → (yours) →
Access tokens*. If your account is on bitwarden.eu, add `--eu`. When Bitwarden
starts refusing the token (expired or revoked), run `bws-kit token`.

## Commands

| Command | What it does |
|---|---|
| `bws-kit login [--eu] [--project NAME]` | Save and test the access token. With `--project`, create the project if missing and save it as the default |
| `bws-kit token` | Replace the saved access token (asks for it, tests it first) |
| `bws-kit doctor [-p P]...` | Read-only check, one line per item, with the fix for each failure |
| `bws-kit run [-p P]... -- CMD ARG...` | Run CMD with the secrets of one or more projects as environment variables (a later `-p` wins on the same key). Arguments are passed through untouched. Keys that aren't valid variable names (like `tofu/state-passphrase`) are left out |
| `bws-kit keys [-p P]...` | List secret names, never values |
| `bws-kit get KEY [-p P]...` | Print one value (exit 3 if missing). For pipes, not for screens |
| `bws-kit ensure KEY SOURCE [-p P] [--note N]` | Create KEY only if it's missing, never overwrite. SOURCE is one of `--generate strong`, `--generate words:4`, `--ask "Label" [--hidden] [--default D \| --default-generate G]`, `--command 'sh…'` (runs with the project's secrets in its environment, so a value can be derived from another) or `--value-env VAR` |
| `bws-kit put KEY (--ask L [--hidden] \| --stdin) [-p P]` | Create KEY or replace its value |
| `bws-kit gen strong \| words [N]` | Print a new random value: 32 random bytes (URL-safe), or N words from the EFF large word list joined by hyphens |
| `bws-kit project NAME` | Print the project's ID, creating it if missing |
| `bws-kit creds get\|set NAME [VALUE]` | Read or write one saved credential (`BWS_ACCESS_TOKEN`, `BWS_PROJECT_ID`, `BWS_SERVER_URL`) |
| `bws-kit vault-sync CONFIG [--check] [--var K=V]...` | Copy secrets into your personal vault (below) |

`-p` takes a project name or ID. Without it, the saved `BWS_PROJECT_ID` is used.

## Where the access token is kept

`BWS_ACCESS_TOKEN`, `BWS_PROJECT_ID` and `BWS_SERVER_URL` are read from the
environment first, then from:

1. the macOS Keychain (service `$BWS_KIT_SERVICE`), or
2. the Linux Secret Service (`secret-tool`, when a desktop session is running), or
3. a mode-600 file, `~/.config/$BWS_KIT_SERVICE/bws.env`. Headless hosts and
   containers use this.

`BWS_KIT_SERVICE` defaults to `bws-kit`. Set it per repo (in its `mise.toml`
or wrapper script) to keep each repo's token apart, e.g. a read-only token for
a container and a read-write one on your laptop. `BWS_KIT_ENV_FILE=<path>`
uses that file instead (e.g. a repo's gitignored `.env`). `BWS_KIT_STORE=file`
forces the file even where a keychain exists.

Give each host its own machine account with read access to only the projects
it needs. A container that only backs up to Drive never needs to read your
network's secrets.

## vault-sync: secrets into your personal vault

Secrets Manager stays the source of truth. `vault-sync` copies chosen values
into your own vault (Password Manager): **Login** items so the browser
extension can fill them, and **secure notes** holding recovery keys, so you
can still decrypt backups or state if the Secrets Manager project is ever lost.

```json
{
  "marker": "my-repo",
  "folder": "Homelab",
  "project": "my-project",
  "api_key": {"client_id": "bitwarden/vault-client-id", "client_secret": "bitwarden/vault-client-secret"},
  "logins": [
    {"name": "App ({user})", "username": "{user}", "secret": "app/admin-password",
     "uris": ["http://app.home.arpa"], "notes": "optional"}
  ],
  "notes": [
    {"name": "my-repo recovery keys", "text": "What these decrypt and how to restore.",
     "keys": ["STATE_PASSPHRASE", "BACKUP_PASSWORD"]}
  ]
}
```

* `marker` tags every item it manages (a `managed-by` field). A managed item
  whose entry leaves the config is offered for deletion, to the trash.
* `{name}` placeholders are filled from `--var name=value`.
* `api_key` (optional) names the secrets holding your personal API key, so the
  vault logs in without your email and 2FA. Without it, `bw login` asks you.
  Your master password is always asked (or read from `BW_PASSWORD`), because
  Bitwarden has no way around it.
* `bw` keeps its own login in `~/.config/$BWS_KIT_SERVICE/bw-cli`, apart from
  any `bw` login of yours, and the vault is locked again when it's done.
* An item is created, updated (it says what changed: password, URLs…) or left
  unchanged. Anything else on an item, like a TOTP or your own fields, is kept.
  An existing item with the same name is adopted rather than duplicated.
* `--check` shows what would change. `--is-current` exits 0 if the last sync
  on this machine still matches Secrets Manager, without opening the vault:
  a setup script can use it to offer a sync only when one is needed.

## Development

```sh
mise install && mise run check
```

Releases: bump `VERSION` in `bws-kit`, then push a `vX.Y.Z` tag. The release
workflow checks, builds `bws-kit-X.Y.Z.tar.gz` and publishes it with its SHA-256.

## Security notes

* `bws` takes values as command-line arguments, so a value being written is
  briefly visible to other processes of the same user on that machine.
* `get` and `gen` print values by design. Nothing else does.
* `run` puts secrets in the environment of the command and its children,
  like `bws run`.
