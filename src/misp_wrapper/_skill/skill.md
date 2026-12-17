---
name: misp-cli
description: Safely operate the `misp` CLI (`misp-wrapper`) for the MISP 3.0 Automation API — configuring profiles, searching and managing events, ingesting attributes/IOCs, administering users, organisations, API keys, sync servers, feeds, instance settings/workers, and invoking any of the 208 OpenAPI operations via `misp ops` and `misp api`. Use whenever running or planning `misp` CLI commands or interacting with a MISP instance from the shell. Do not use for non-MISP platforms or pure Python SDK refactoring unrelated to CLI usage.
---

# MISP CLI (`misp`)

Use this skill to operate the `misp` CLI (`misp-wrapper`, built on the MISP 3.0 OpenAPI spec with 208 operations) accurately and safely.

For the complete command syntax, flags, and file format specs, read `references/commands.md`.

## 1. Pre-Flight Checks

Before running operational commands:

1. **Locate the executable:** Use `misp` if on `PATH`, or the project virtualenv (e.g., `.venv\Scripts\misp` on Windows / `.venv/bin/misp` on Unix, or `python -m misp_wrapper.cli`).
2. **Verify target instance & profile (read-only):**
   ```bash
   misp config show
   misp config test
   ```
   - Never guess whether you are pointing at a test or production instance. Confirm `active_profile` and `effective.url` from `misp config show` (secrets are automatically masked).
   - Global flags (`-P <profile>`, `--url <url>`, `-k`/`--insecure`) **must precede** the subcommand: `misp -P prod event search -f limit=5`.
   - Passing `-P <profile>` ignores `MISP_URL`/`MISP_API_KEY`/`MISP_VERIFY_SSL`/`MISP_TIMEOUT` environment variables; omitting `-P` lets those env vars override the active profile (`$MISP_PROFILE` or `default_profile`).
   - Only use `-k`/`--insecure` on explicitly known self-signed local/test stacks (e.g., local Docker MISP).

## 2. Safety & Confirmation Rules (Mandatory)

`misp` runs in non-interactive mode under an agent (`sys.stdin` is not a TTY). Built-in destructive commands refuse to run without `-y`/`--yes` (exiting with code `2`), and many other mutating commands have **no** `--yes` flag at all.

**Never pass `-y`/`--yes` or run mutating/destructive commands autonomously.** Follow this safety workflow:

### Tier 1 — Read-Only (Safe to run directly)
- `misp config show|get|path|test`
- `misp ops list|show`
- `misp skill show [--reference]`
- `misp event get|search`
- `misp attribute get|search|types`
- `misp attribute ingest ... --dry-run`
- `misp user list|get`, `misp org list|get`, `misp authkey list|get`, `misp server list`, `misp feed list|get`
- `misp instance version|uuid|settings|setting get|worker list`
- `misp api <operationId>` **only after** verifying via `misp ops show <operationId>` that `method` is `GET` (and not a read-only-looking GET that triggers sync/cache side effects—always check `summary` and `path`).

### Tier 2 — Standard Mutations (Inspect first, ask user before executing unless explicitly requested)
- Creating/editing objects: `event create|edit`, `attribute add|ingest|edit`, `user add|edit`, `org add|edit`, `authkey add|edit`, `server add|edit`, `feed add|edit|enable|disable`, `skill install`.
- **Bulk ingest rule:** Always run `misp attribute ingest <event> <file> ... --dry-run` first, review the parsed count and sample attributes with the user, and only then run without `--dry-run`.
- **API key creation (`misp authkey add`):** MISP returns `authkey_raw` **only once**. Warn the user before/after creation so they store it securely; never log or persist raw keys in repo files.

### Tier 3 — Destructive, High-Impact, or Side-Effectful (ALWAYS require explicit user confirmation first)
Before executing any command below:
1. Run a read-only `get`/`list`/`search` to show the exact target ID, name/info, and affected instance/profile.
2. State the exact command and impact clearly and ask the user to confirm.
3. Only after confirmation, run the command (adding `--yes` where supported).

**Requires `--yes` in non-interactive shells:**
- `misp event delete <id> --yes` — permanently deletes event and its attributes.
- `misp attribute delete <id> --yes` — permanently deletes attribute.
- `misp user delete <id> --yes` — permanently deletes user.
- `misp user delete-totp <id> --yes` — strips 2FA/TOTP from a user account.
- `misp org delete <id> --yes` — permanently deletes organisation.
- `misp authkey delete <id> --yes` — immediately revokes an API key (may break integrations/automation).
- `misp server delete <id> --yes` — removes sync server configuration.
- `misp config delete-profile <name> --yes` — deletes local profile and removes its key from the OS credential store.
- `misp instance setting set <name> <value> [--force] --yes` — alters server-wide MISP settings (`--force` bypasses MISP's dangerous-setting block; treat `--force` with extreme caution).
- `misp instance worker stop <pid> --yes` / `restart [--dead-only] --yes` — interrupts background jobs (`--dead-only` is safer).
- `misp instance update --yes` — runs `git pull` on the MISP server itself.

**High-impact WITHOUT `--yes` (still require explicit user confirmation!):**
- `misp event publish <id>` / `unpublish <id>` — `publish` broadcasts events to sync peers, alerts, and notification channels.
- `misp user reset-password <id> [--first-time]` — sends password-reset/welcome email to user.
- `misp server pull|push <id>` / `cache` — transfers threat intelligence across MISP instances.
- `misp feed fetch <id|--all>` / `cache` — ingests external feed data (`--all` hits every feed).
- `misp instance worker start <type>` / `update-json` — modifies server workers or updates server-wide galaxies/taxonomies/warninglists.
- `misp api <operationId>` for **any `POST`, `PUT`, `PATCH`, or `DELETE` operation**, or any `GET` that triggers actions (e.g., `pullServer`, `pushServer`, `cache*`). Always verify with `misp ops show <operationId>` first.

## 3. Core Workflows

### A. Discovering & Calling Any of the 208 Operations
When a dedicated subcommand (`event`, `attribute`, `user`, etc.) does not exist (e.g., tags, galaxies, sightings, objects, sharing groups, warninglists):
1. Search the catalog: `misp ops list -s <keyword>` or `misp ops list --tag <Tag>`.
2. Inspect exact parameters and HTTP method: `misp ops show <operationId>`.
3. Confirm safety tier (read-only `GET` vs mutating/destructive).
4. Execute with `misp api`:
   - Path params: `-p name=value` (repeatable)
   - Query params: `-q name=value` (repeatable)
   - Body: `-d '{"key": "val"}'`, `-d @payload.json`, or `-d @-` (stdin)

### B. Secret & Key Handling Rules
- **Never** pass an API key as a CLI positional argument to `misp config set api_key <key>` — the CLI rejects this to protect shell history.
- In non-interactive shells, pipe via stdin (`... | misp config set api_key -` or `... | misp server add ...`) or set `MISP_API_KEY` in the environment without echoing it.
- Prefer OS credential store (default) over `--plaintext`.
- Never print raw API keys from env vars or files into responses.

### C. Parsing Input & Output
- **Output:** API commands emit JSON to `stdout`; status/progress/errors go to `stderr`. Pipe `stdout` to `jq` or Python for filtering.
- **Value parsing:** In `-s NAME=VALUE` (`--set`) and `-f NAME=VALUE` (`--filter`), `VALUE` is parsed as JSON when valid (`true`, `false`, `10`, `["a","b"]`), falling back to a plain string otherwise.
- **Combining `-d` and `-s`/`-f`:** Repeatable `-s`/`-f` flags merge on top of `-d`/`--data` JSON objects.
- **Exit codes:** `0` = success, `1` = `MISPAPIError` (HTTP error from MISP), `2` = `MISPError` / config / validation / CLI usage / missing `--yes` error.

## 4. Known MISP 3.0 Quirks Handled by the CLI

- `misp authkey list --user-id <id>`: MISP 3.0's `searchAuthKeys` ignores `user_id` server-side; the wrapper filters results client-side.
- `misp server add` / `edit`: When MISP has an encryption key configured, MISP 3.0 may save the server and then return HTTP 500 failing to JSON-encode the encrypted `authkey`; the wrapper automatically verifies and returns the saved server from `getServers`.
- `403` vs `401`: MISP 3.0 returns HTTP `403` ("Authentication failed...") for invalid API keys; `misp` maps this to `MISPAuthError` (exit code `1`).
