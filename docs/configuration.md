---
title: Configuration
nav_order: 3
---

# Configuration

## Settings

| Setting | Meaning | Default |
| --- | --- | --- |
| `url` | MISP base URL, e.g. `https://misp.example.org` | — (required) |
| `api_key` | MISP API key | — (required) |
| `verify_ssl` | `true`, `false`, or a path to a CA bundle | `true` |
| `timeout` | Request timeout in seconds | `60` |

```bash
misp config set url https://misp.example.org
misp config set api_key                  # prompted
misp config get url
misp config unset timeout
misp config show                         # all profiles and the effective settings (keys masked)
misp config path                         # where the settings file lives
misp config test                         # verify URL + key
```

## Profiles

Use one profile per MISP instance. Without `--profile`, commands use the **default profile**
(`default` unless changed).

```bash
misp -P prod config set url https://misp.example.org
misp -P prod config set api_key
misp -P test config set url https://misp-test.example.org
misp -P test config set api_key

misp config use prod                     # make prod the default
misp -P test event search -f limit=5     # pick a profile for one command
misp config delete-profile test          # also removes its stored key
```

Global options such as `-P/--profile`, `--url` and `-k/--insecure` go **before** the command group.

## Where things are stored

- **Settings file:** `%APPDATA%\misp-wrapper\config.toml` on Windows, `~/.config/misp-wrapper/config.toml`
  elsewhere (or `$XDG_CONFIG_HOME/misp-wrapper/config.toml`). Override the location with `MISP_CONFIG`.
- **API keys:** the OS credential store via [keyring](https://pypi.org/project/keyring/) — Windows Credential
  Manager, macOS Keychain, or Secret Service on Linux — under the service name `misp-wrapper`.
  On systems without a credential store, `misp config set api_key --plaintext` stores the key in the settings
  file instead (protect the file accordingly).

API keys are never accepted as command-line arguments, so they don't end up in shell history.
`misp config set api_key` prompts for the key, or reads it from standard input when given `-`:

```bash
printf '%s' "$MISP_KEY_FROM_VAULT" | misp config set api_key -
```

## Environment variables

| Variable | Purpose |
| --- | --- |
| `MISP_URL`, `MISP_API_KEY`, `MISP_VERIFY_SSL`, `MISP_TIMEOUT` | Override the corresponding setting |
| `MISP_PROFILE` | Select the active profile |
| `MISP_CONFIG` | Path to the settings file |

### Precedence

1. With `-P/--profile` (or `MISPClient.from_config("name")`), **only that profile is used** and the
   `MISP_URL`/`MISP_API_KEY`/… variables are ignored, so a key for one instance is never sent to another.
2. Otherwise, environment variables override the active profile (`MISP_PROFILE`, or the default profile).

This makes the environment the natural choice for CI and containers, and profiles the natural choice
for interactive use.
