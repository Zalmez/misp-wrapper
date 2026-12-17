---
title: Getting started
nav_order: 2
---

# Getting started

## Prerequisites

- Python 3.11 or newer.
- A MISP 3.0 instance and an API key for it. Create a key in the MISP web interface under
  **Administration → List Auth Keys**, or ask your MISP administrator. The key's user must have a role that
  allows API access; admin commands (users, orgs, servers, instance) need an org or site admin.

## Install

```bash
pip install git+https://github.com/Zalmez/misp-wrapper.git
```

This installs the `misp_wrapper` Python package and the `misp` command.

## Connect

```bash
misp config set url https://misp.example.org
misp config set api_key        # you are prompted; the key goes to the OS credential store
misp config test               # checks the URL and key
```

If your instance uses a self-signed certificate, point `verify_ssl` at its CA bundle
(`misp config set verify_ssl /path/to/ca.pem`) or, for test instances only, `misp config set verify_ssl false`.

## First commands

```bash
# create an event and add indicators
misp event create --info "Phishing campaign" --distribution 0
misp attribute add 42 --type domain --value bad.example.com --to-ids
misp attribute ingest 42 iocs.csv --dry-run     # preview a bulk import
misp attribute ingest 42 iocs.csv

# search
misp attribute search -f type=ip-dst -f last=7d
misp event search -f tags='["tlp:amber"]' -f limit=10

# anything else in the API
misp ops list --tag Galaxies
misp api getGalaxies
```

## From Python

```python
from misp_wrapper import MISPClient

with MISPClient.from_config() as misp:
    event = misp.events.add("Phishing campaign", distribution=0)
    misp.attributes.add(event["id"], "domain", "bad.example.com", to_ids=True)
```

Next: [Configuration](configuration.md) · [CLI reference](cli.md) · [Python SDK](python.md)
