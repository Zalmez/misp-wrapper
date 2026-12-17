---
title: Development
nav_order: 7
---

# Development

## Setup

```bash
git clone https://github.com/Zalmez/misp-wrapper.git
cd misp-wrapper
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
```

## Tests

Unit tests need no network and run by default:

```bash
pytest
```

Integration tests run against a real MISP 3.0 instance and create (then remove) throwaway events,
attributes, organisations, users, API keys, feeds and sync servers. **Never point them at production.**
They need a site-admin API key:

```bash
export MISP_URL=https://misp-test.example.org
export MISP_API_KEY=...            # site admin
export MISP_VERIFY_SSL=false       # only for self-signed test instances
pytest -m integration
```

## Project layout

| Path | Contents |
| --- | --- |
| `src/misp_wrapper/client.py` | `MISPClient`: HTTP, authentication, error mapping |
| `src/misp_wrapper/operations.py` | Operation catalog loaded from `_operations.json` |
| `src/misp_wrapper/resources.py` | Resource helpers (`events`, `attributes`, `users`, …) |
| `src/misp_wrapper/config.py` | Profiles, settings file, credential store |
| `src/misp_wrapper/cli.py` | The `misp` command |
| `src/misp_wrapper/_skill/` | Bundled copy of the agent skill |
| `.agents/skills/misp-cli/` | Agent skill source (kept identical to `_skill/` by a unit test) |
| `docs/` | This documentation (GitHub Pages) |

`_operations.json` is a compact catalog generated from the MISP v3.0.0 OpenAPI specification
(`app/webroot/doc/openapi.yaml` at the `v3.0.0` tag of [MISP/MISP](https://github.com/MISP/MISP)).

## Releasing

1. Update `version` in `pyproject.toml` and `__version__` in `src/misp_wrapper/__init__.py`.
2. Add a section to `CHANGELOG.md`.
3. Tag the release: `git tag v0.x.y && git push --tags`.
