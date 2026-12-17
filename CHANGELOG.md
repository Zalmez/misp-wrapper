# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/).

## [1.0.0] - 2026-12-17

First public release on PyPI.

### Added
- `MISPClient` for the MISP 3.0 Automation API, authenticated with an API key.
- Catalog of all 208 operations in the MISP v3.0.0 OpenAPI spec, callable with
  `client.call(...)` or `misp api ...`; browsable with `misp ops`.
- Resource helpers: events, attributes (including bulk ingest), users,
  organisations, API keys, sync servers, instance management and feeds.
- `misp` CLI with persistent, profile-based configuration (`misp config`);
  API keys are stored in the OS credential store.
- Confirmation prompts and `--yes` for destructive commands.
- Bundled `misp-cli` agent skill (`misp skill show|install`).
