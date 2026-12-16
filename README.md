# misp-wrapper

Python client and `misp` CLI for the **MISP 3.0 Automation API**, built from the pinned upstream
OpenAPI spec (`spec/openapi-v3.0.0.yaml`, 208 operations). The CLI is a thin layer over the Python
package, so everything the CLI does is also available from code.

## Install

```powershell
python -m venv .venv
.\.venv\Scripts\pip install -e ".[dev]"
```

## Configure (API-key auth, profiles)

```powershell
misp config set url https://misp.example.test
misp config set verify_ssl false        # or a path to a CA bundle
misp config set api_key                 # prompted; stored in the OS credential store
misp config test                        # checks URL + key against MISP
misp config show                        # key is masked

# more instances
misp -P prod config set url https://misp-prod.example.test
misp -P prod config set api_key
misp config use prod                    # make prod the default
misp -P test event search -f limit=5    # pick a profile per command
```

- Settings file: `%APPDATA%\misp-wrapper\config.toml` (Windows) or `~/.config/misp-wrapper/config.toml`
  (override with `MISP_CONFIG`). API keys go to the OS credential store; `--plaintext` stores them in the file.
- API keys are never accepted as command-line arguments (shell history); you're prompted, or pass `-` to read stdin.
- Resolution: with `--profile`/`-P`, only that profile is used. Otherwise `MISP_URL`, `MISP_API_KEY`,
  `MISP_VERIFY_SSL`, `MISP_TIMEOUT` override the active profile (`MISP_PROFILE` or the default profile).

## Python

```python
from misp_wrapper import MISPClient

with MISPClient.from_config() as misp:            # or from_config("prod"), from_env(), MISPClient(url, key)
    event = misp.events.add("Phishing wave", distribution=0)
    misp.attributes.add_many(event["id"], [
        {"type": "domain", "value": "bad.example.test", "to_ids": True},
        {"type": "ip-dst", "value": "192.0.2.10"},
    ])
    hits = misp.attributes.search(eventid=event["id"], type="ip-dst")

    # any of the 208 operations by operationId
    misp.call("getEventById", path_params={"eventId": event["id"]})
```

Resources: `events`, `attributes`, `users`, `orgs`, `auth_keys`, `servers`, `instance`, `feeds`.
Errors: `MISPAuthError` (bad key), `MISPForbiddenError`, `MISPNotFoundError`, `MISPAPIError`, `MISPConfigError`.

## CLI

```text
misp config  set|get|unset|show|use|delete-profile|path|test
misp ops     list [--tag Events] [-s search] | show <operationId>
misp api     <operationId> [-p name=value] [-q name=value] [-d JSON|@file|@-]
misp event   create|get|edit|delete|publish|unpublish|search
misp attribute add|ingest|get|edit|delete|search|types
misp user    list|get|add|edit|delete|reset-password|delete-totp
misp org     list|get|add|edit|delete
misp authkey list|get|add|edit|delete
misp server  list|add|edit|delete|pull|push|cache
misp instance version|uuid|settings|setting get/set|worker list/start/stop/restart|update|update-json
misp feed    list|get|add|edit|enable|disable|fetch|cache
```

`misp attribute ingest <event> <file>` accepts JSON (list or `{"Attribute": [...]}`), CSV
(`type,value[,category,to_ids,comment,distribution]`) or one value per line with `--type`; batches with
`--batch-size`, preview with `--dry-run`. Destructive commands ask for confirmation; `--yes` skips it
(required in non-interactive sessions).

## Local MISP 3.0 + MariaDB test stack

```powershell
python scripts/dev_env.py                                  # docker/.env with random secrets (git-ignored)
docker compose -f docker/compose.yml --env-file docker/.env up -d --wait --wait-timeout 1800
```

Serves `https://localhost:18443` (self-signed). The public misp-docker images only ship the MySQL/MariaDB
driver and schema, so the stack uses MariaDB; PostgreSQL needs a custom `misp-core` build. Set
`CORE_IMAGE`, `NGINX_IMAGE`, `MODULES_IMAGE` in `docker/.env` to use your own builds. The admin key is
`ADMIN_KEY` in `docker/.env`.

## Tests

```powershell
.\.venv\Scripts\python -m pytest -q                        # unit tests (no network)
# integration: needs MISP_URL, MISP_API_KEY (MISP_VERIFY_SSL=false for the local stack)
.\.venv\Scripts\python -m pytest -m integration -q
```

Regenerate the operation catalog after updating the spec: `python scripts/generate_operations.py`.

---

## Status and plan

**Goal:** full coverage of the MISP 3.0 API as a Python wrapper, with a CLI on top (same repo), built bottom-up.

### Done
- [x] Project scaffold, `.venv`, packaging (`misp` entry point)
- [x] Pinned upstream `v3.0.0` OpenAPI spec → generated catalog of all **208 operations**
- [x] HTTP client: API key in `Authorization` header, TLS options, typed errors (MISP's 403
      "Authentication failed" maps to `MISPAuthError`), key never shown in `repr`
- [x] Generic access to every operation: `client.call(...)` / `misp api ...`, `misp ops list|show`
- [x] Events + attributes (incl. bulk ingest from JSON/CSV/text)
- [x] Local MISP 3.0 Docker stack on **MariaDB 10.11** (public misp-docker images have no PostgreSQL support)
- [x] Persistent config with **profiles**, keys in the OS credential store (`misp config ...`, `from_config()`)
- [x] Phase 1 – instance management: users, organisations, API keys, sync servers, instance
      (version/settings/workers/updates), feeds; confirmations + `--yes` on destructive commands
- [x] Unit tests (45). Integration tests for events/attributes + CLI ingest passed against the local stack

### Next
- [x] Integration tests for phase 1 written (`tests/test_integration_admin.py`: throwaway users/orgs/keys/feeds,
      sync servers without a remote, instance settings, CLI)
- [x] All integration tests pass against the local stack (15). Found and worked around two MISP 3.0 issues:
      `searchAuthKeys` ignores `user_id` (filtered client-side), and add/edit server answer HTTP 500 when an
      encryption key is set (the server is saved; the wrapper reads it back from the list)
- [ ] Phase 2 – threat intel, in order: tags, taxonomies, galaxies + clusters, sightings, objects,
      event reports, sharing groups (+ blueprints), warninglists, noticelists
- [ ] Phase 3 – MISP 3.0 additions: Values, Collections, Analyst Data, user settings, logs
- [ ] Coverage report: named method per operation (gaps stay reachable via `misp api`)
- [ ] CI (lint + unit tests), release/versioning
