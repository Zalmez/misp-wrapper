---
title: Home
nav_order: 1
---

# misp-wrapper

A Python SDK and command-line interface for the [MISP](https://www.misp-project.org/) 3.0 Automation API.

- **Full API reach:** all 208 operations in the MISP v3.0.0 OpenAPI spec can be called by `operationId`,
  from Python (`client.call(...)`) or the shell (`misp api ...`).
- **Friendly helpers** for everyday work: events, attributes and bulk IOC ingest, users, organisations,
  API keys, sync servers, instance settings and workers, and feeds.
- **API-key authentication** with persistent, profile-based configuration. Keys are stored in the OS
  credential store, never on the command line.
- **Safe by default:** destructive commands ask for confirmation.

## Contents

| Page | What it covers |
| --- | --- |
| [Getting started](getting-started.md) | Install, connect to MISP, first commands |
| [Configuration](configuration.md) | Profiles, credential storage, environment variables, TLS |
| [CLI reference](cli.md) | Every `misp` command and option |
| [Python SDK](python.md) | `MISPClient`, resource helpers, errors |
| [Agent skill](agent-skill.md) | Using `misp` from AI coding agents |
| [Development](development.md) | Running the tests, releasing |
