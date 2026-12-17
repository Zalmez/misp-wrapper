---
title: CLI reference
nav_order: 4
---

# CLI reference

All global options must appear **before** the command group:

```text
misp [--version] [-P PROFILE | --profile PROFILE] [--url URL] [-k | --insecure] <COMMAND> ...
```

- `-P, --profile`: Use only this profile from `config.toml`; environment variables are ignored.
- `--url`: Override the MISP base URL.
- `-k, --insecure`: Disable TLS certificate verification (use only for known self-signed/dev instances).

## `config` — Profiles and Settings

Settings (`SETTINGS`): `url`, `api_key`, `verify_ssl` (`true`, `false`, or CA bundle path), `timeout` (positive seconds, default `60.0`).
Environment variables (when `-P` is omitted): `MISP_URL`, `MISP_API_KEY`, `MISP_VERIFY_SSL`, `MISP_TIMEOUT`, `MISP_PROFILE`, `MISP_CONFIG`.

| Command | Purpose | Notes |
| --- | --- | --- |
| `misp config set <name> [<value>] [--plaintext]` | Set setting on active profile | For `api_key`, omit `<value>` to prompt or pass `-` for stdin; `--plaintext` writes key to `config.toml` instead of OS keyring |
| `misp config get <name>` | Print one setting | `api_key` is masked |
| `misp config unset <name>` | Remove setting from active profile | Also removes stored `api_key` from keyring |
| `misp config show` | Show all profiles & effective settings | API keys masked; lists active env overrides |
| `misp config use <name>` | Set default profile | Target profile must already exist |
| `misp config delete-profile <name> [-y\|--yes]` | Delete profile and its API key | **Destructive** — requires confirmation / `--yes` |
| `misp config path` | Print `config.toml` path | Read-only |
| `misp config test` | Verify URL + API key via `getServerVersion` | Read-only; returns `url`, `ok`, `version`, `perm_sync` |

## `ops` & `api` — OpenAPI Catalog (208 Operations)

| Command | Purpose | Options |
| --- | --- | --- |
| `misp ops list` | List spec operations | `--tag <Tag>`, `-s <substr>` / `--search <substr>`, `--json` |
| `misp ops show <operationId>` | Show method, path, params, body schema info | Read-only |
| `misp api <operationId>` | Call any operation by `operationId` | `-p/--param NAME=VALUE` (path), `-q/--query NAME=VALUE` (query), `-d/--data JSON\|@FILE\|@-` (body) |

## `event` — Events

`<id>` accepts numeric event ID or UUID.

| Command | Purpose | Options / Notes |
| --- | --- | --- |
| `misp event create` | Create an event | `--info <title>` (required), `--distribution {0..5}`, `--threat-level {1..4}`, `--analysis {0..2}`, `--date YYYY-MM-DD`, `-d/--data JSON\|@FILE` |
| `misp event get <id>` | Fetch event details | Read-only |
| `misp event edit <id>` | Edit event fields | `-s/--set NAME=VALUE` (repeatable), `-d/--data JSON\|@FILE` |
| `misp event delete <id> [-y\|--yes]` | Delete an event | **Destructive** — requires confirmation / `--yes` |
| `misp event publish <id>` | Publish an event | **High-impact** — triggers alerts, emails, sync |
| `misp event unpublish <id>` | Unpublish an event | Mutating |
| `misp event search` | `restSearch` events | `-f/--filter NAME=VALUE` (repeatable), `-d/--data JSON\|@FILE` |

Distribution levels: `0`=Your organisation only, `1`=This community only, `2`=Connected communities, `3`=All communities, `4`=Sharing group, `5`=Inherit event (attributes).
Threat levels: `1`=High, `2`=Medium, `3`=Low, `4`=Undefined.
Analysis levels: `0`=Initial, `1`=Ongoing, `2`=Completed.

## `attribute` — Attributes & Bulk Ingest

`<id>` accepts numeric attribute ID or UUID.

| Command | Purpose | Options / Notes |
| --- | --- | --- |
| `misp attribute add <event_id>` | Add one attribute | `--type` (required), `--value` (required), `--category`, `--to-ids \| --no-to-ids`, `--comment`, `--distribution {0..5}` |
| `misp attribute ingest <event_id> <file>` | Bulk-add attributes | `<file>` or `-` for stdin; `--type`, `--category`, `--batch-size` (default `500`), `--dry-run`, `-v/--verbose` |
| `misp attribute get <id>` | Fetch attribute details | Read-only |
| `misp attribute edit <id>` | Edit attribute fields | `-s/--set NAME=VALUE`, `-d/--data JSON\|@FILE` |
| `misp attribute delete <id> [-y\|--yes]` | Delete an attribute | **Destructive** — requires confirmation / `--yes` |
| `misp attribute search` | `restSearch` attributes | `-f/--filter NAME=VALUE`, `-d/--data JSON\|@FILE` |
| `misp attribute types` | List valid attribute types & categories | Read-only (`describeAttributeTypes`) |

### `ingest` Input Formats
- **JSON (`.json` or content starting with `[` or `{`):** List of attribute dicts or `{"Attribute": [...]}` / `{"attributes": [...]}`.
- **CSV (`.csv`):** Header columns among `type, value, category, to_ids, comment, distribution, first_seen, last_seen`. `to_ids` parses booleans (`true`/`false`/`1`/`0`/`yes`/`no`); `distribution` parses int.
- **Plain text (any other extension):** One value per line (`#` comments and blank lines skipped); `--type` is required.

## `user` — Users (Admin)

| Command | Purpose | Options / Notes |
| --- | --- | --- |
| `misp user list` | List all users | Read-only |
| `misp user get <id>` | Show a user | Read-only |
| `misp user add` | Create user | `--email` (required), `--org-id`, `--role-id`, `-s/--set`, `-d/--data` |
| `misp user edit <id>` | Edit user fields | `-s/--set`, `-d/--data` |
| `misp user delete <id> [-y\|--yes]` | Delete user | **Destructive** — requires confirmation / `--yes` |
| `misp user reset-password <id>` | Send password reset email | `--first-time` sends welcome email; **triggers email** |
| `misp user delete-totp <id> [-y\|--yes]` | Remove user's TOTP | **Destructive** — disables 2FA; requires `--yes` |

## `org` — Organisations

| Command | Purpose | Options / Notes |
| --- | --- | --- |
| `misp org list` | List organisations | Read-only |
| `misp org get <id>` | Show organisation (`id` or UUID) | Read-only |
| `misp org add` | Create organisation | `--name` (required), `-s/--set`, `-d/--data` |
| `misp org edit <id>` | Edit organisation | `-s/--set`, `-d/--data` |
| `misp org delete <id> [-y\|--yes]` | Delete organisation | **Destructive** — requires confirmation / `--yes` |

## `authkey` — API Keys

| Command | Purpose | Options / Notes |
| --- | --- | --- |
| `misp authkey list` | List API keys | `--user-id <id>` filters to one user |
| `misp authkey get <id>` | Show key metadata | Read-only |
| `misp authkey add <user_id>` | Create API key | `--comment`, `--expiration YYYY-MM-DD`, `--allowed-ip` (repeatable), `--read-only`. Full `authkey_raw` is returned **once** |
| `misp authkey edit <id>` | Edit key metadata | `-s/--set`, `-d/--data` |
| `misp authkey delete <id> [-y\|--yes]` | Revoke API key | **Destructive** — requires confirmation / `--yes` |

## `server` — Sync Servers

| Command | Purpose | Options / Notes |
| --- | --- | --- |
| `misp server list` | List sync servers | Read-only |
| `misp server add` | Add sync server | `--name`, `--server-url`, `--remote-org-id` (all required), `-s/--set`, `-d/--data`. Reads remote API key from prompt/stdin |
| `misp server edit <id>` | Edit sync server | `-s/--set`, `-d/--data` |
| `misp server delete <id> [-y\|--yes]` | Delete sync server | **Destructive** — requires confirmation / `--yes` |
| `misp server pull <id>` | Pull events from peer | `--technique {full,update,incremental}` (default `full`); **high-impact** |
| `misp server push <id>` | Push events to peer | `--technique {full,update,incremental}` (default `full`); **high-impact** |
| `misp server cache` | Cache all sync servers | Mutating / heavy operation |

## `instance` — Local MISP Instance Administration

| Command | Purpose | Options / Notes |
| --- | --- | --- |
| `misp instance version` | Version & caller permissions | Read-only |
| `misp instance uuid` | Instance UUID | Read-only |
| `misp instance settings` | All settings & diagnostics | Read-only |
| `misp instance setting get <name>` | Read one setting (e.g., `MISP.baseurl`) | Read-only |
| `misp instance setting set <name> <value> [-y\|--yes]` | Change one setting | `<value>` parsed as JSON when possible; `--force` overrides dangerous-setting guard; **requires `--yes`** |
| `misp instance worker list` | List background workers | Read-only |
| `misp instance worker start <type>` | Start worker (`default`, `email`, `cache`, `prio`, `update`) | Mutating |
| `misp instance worker stop <pid> [-y\|--yes]` | Stop worker by PID | **Destructive** — requires `--yes` |
| `misp instance worker restart [-y\|--yes]` | Restart workers | `--dead-only` restarts only dead workers; **requires `--yes`** |
| `misp instance update [-y\|--yes]` | Update MISP (`git pull` on server) | **Destructive** — requires `--yes` |
| `misp instance update-json` | Update galaxies, taxonomies, warninglists, etc. | Mutating / server-wide |

## `feed` — Threat Intel Feeds

| Command | Purpose | Options / Notes |
| --- | --- | --- |
| `misp feed list` | List feeds | Read-only |
| `misp feed get <id>` | Show one feed | Read-only |
| `misp feed add` | Add a feed | `--name`, `--feed-url`, `--provider` (required), `--source-format` (`misp`\|`freetext`\|`csv`, default `misp`), `-s/--set`, `-d/--data` |
| `misp feed edit <id>` | Edit a feed | `-s/--set`, `-d/--data` |
| `misp feed enable <id>` | Enable a feed | Mutating |
| `misp feed disable <id>` | Disable a feed | Mutating |
| `misp feed fetch (<id> \| --all)` | Fetch one or all feeds | **High-impact** — ingests events/attributes |
| `misp feed cache [<scope>]` | Cache feeds | `<scope>`: `all` (default), `freetext`, `misp`, or feed ID |

## `skill` — Bundled Agent Skill

| Command | Purpose | Options / Notes |
| --- | --- | --- |
| `misp skill show` | Print `SKILL.md` to stdout | `--reference` prints `references/commands.md` instead |
| `misp skill install` | Install skill for an agent | `--agent {agents,opencode,claude,codex}` (default `agents`), `-g/--global`, `--dir PATH`, `--force` (overwrite existing) |

