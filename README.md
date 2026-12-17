# misp-wrapper

[![PyPI](https://img.shields.io/pypi/v/misp-wrapper.svg)](https://pypi.org/project/misp-wrapper/)
[![CI](https://github.com/Zalmez/misp-wrapper/actions/workflows/ci.yml/badge.svg)](https://github.com/Zalmez/misp-wrapper/actions/workflows/ci.yml)
[![License](https://img.shields.io/badge/license-Apache%202.0-blue.svg)](https://github.com/Zalmez/misp-wrapper/blob/main/LICENSE)
![Python](https://img.shields.io/badge/python-3.11%20%7C%203.12%20%7C%203.13-blue.svg)

A Python SDK and command-line interface for the [MISP](https://www.misp-project.org/) 3.0 Automation API.

- **Full API reach** — all 208 operations in the MISP v3.0.0 OpenAPI spec, callable by `operationId`.
- **Helpers for everyday work** — events, attributes and bulk IOC ingest, users, organisations, API keys,
  sync servers, instance settings and workers, feeds.
- **API-key authentication with profiles** — keys live in the OS credential store, never on the command line.
- **Safe by default** — destructive commands ask for confirmation.

📖 **Documentation:** [zalmez.github.io/misp-wrapper](https://zalmez.github.io/misp-wrapper/) — [Getting started](https://github.com/Zalmez/misp-wrapper/blob/main/docs/getting-started.md) ·
[Configuration](https://github.com/Zalmez/misp-wrapper/blob/main/docs/configuration.md) · [CLI reference](https://github.com/Zalmez/misp-wrapper/blob/main/docs/cli.md) · [Python SDK](https://github.com/Zalmez/misp-wrapper/blob/main/docs/python.md) ·
[Agent skill](https://github.com/Zalmez/misp-wrapper/blob/main/docs/agent-skill.md) · [Development](https://github.com/Zalmez/misp-wrapper/blob/main/docs/development.md)

## Prerequisites

- Python 3.11+
- A MISP 3.0 instance and an API key for a user whose role allows API access
  (admin commands need an org or site admin)

## Installation

```bash
pip install misp-wrapper
```

## Command line

```bash
# connect once; the key is prompted for and stored in the OS credential store
misp config set url https://misp.example.org
misp config set api_key
misp config test

# events and indicators
misp event create --info "Phishing campaign" --distribution 0
misp attribute add 42 --type domain --value bad.example.com --to-ids
misp attribute ingest 42 iocs.csv --dry-run
misp attribute search -f type=ip-dst -f last=7d

# administration
misp user list
misp authkey add 7 --comment "SOAR integration" --allowed-ip 198.51.100.0/24
misp instance version

# anything else in the API
misp ops list --tag Galaxies
misp api getGalaxyClusterById -p galaxyClusterId=42

# several instances
misp -P prod config set url https://misp.example.org
misp -P prod event search -f limit=5
```

See the [CLI reference](https://github.com/Zalmez/misp-wrapper/blob/main/docs/cli.md) for every command and option.

## Python

```python
from misp_wrapper import MISPClient

with MISPClient.from_config() as misp:          # or from_config("prod"), from_env(), MISPClient(url, key)
    event = misp.events.add("Phishing campaign", distribution=0)
    misp.attributes.add_many(event["id"], [
        {"type": "domain", "value": "bad.example.com", "to_ids": True},
        {"type": "ip-dst", "value": "203.0.113.7", "to_ids": True},
    ])
    hits = misp.attributes.search(type="ip-dst", last="7d")

    galaxies = misp.call("getGalaxies")       # any operation by operationId
```

See the [Python SDK guide](https://github.com/Zalmez/misp-wrapper/blob/main/docs/python.md).

## Configuration

Settings (`url`, `api_key`, `verify_ssl`, `timeout`) are stored per profile. `MISP_URL`, `MISP_API_KEY`,
`MISP_VERIFY_SSL` and `MISP_TIMEOUT` override the active profile, which suits CI and containers; an explicit
`--profile` always uses only that profile. Details: [Configuration](https://github.com/Zalmez/misp-wrapper/blob/main/docs/configuration.md).

## Agent skill

A bundled `misp-cli` skill teaches AI coding agents to use the CLI safely:

```bash
misp skill install --agent opencode -g
```

See [Agent skill](https://github.com/Zalmez/misp-wrapper/blob/main/docs/agent-skill.md).

## Contributing

Issues and pull requests are welcome. See [Development](https://github.com/Zalmez/misp-wrapper/blob/main/docs/development.md) for setup and tests.

## License

Copyright 2026 Cato K. Myhre. Licensed under the [Apache License 2.0](https://github.com/Zalmez/misp-wrapper/blob/main/LICENSE).
Redistributions and derivative works must keep the copyright and [NOTICE](https://github.com/Zalmez/misp-wrapper/blob/main/NOTICE) attribution.

MISP is a project of the [MISP Project](https://www.misp-project.org/); this is an independent client.
