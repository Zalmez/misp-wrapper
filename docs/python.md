---
title: Python SDK
nav_order: 5
---

# Python SDK

## Creating a client

```python
from misp_wrapper import MISPClient

# 1. From saved configuration (see Configuration), layered with MISP_* environment variables
misp = MISPClient.from_config()            # active profile
misp = MISPClient.from_config("prod")      # a named profile only

# 2. From environment variables only (MISP_URL, MISP_API_KEY, MISP_VERIFY_SSL, MISP_TIMEOUT)
misp = MISPClient.from_env()

# 3. Explicitly
misp = MISPClient("https://misp.example.org", api_key, verify="/path/to/ca.pem", timeout=30)
```

The client holds an HTTP connection pool; use it as a context manager or call `close()`:

```python
with MISPClient.from_config() as misp:
    print(misp.instance.version()["version"])
```

The API key is sent in the `Authorization` header and is never included in `repr(client)`.

## Resource helpers

Helpers return the unwrapped record (`{"id": ..., ...}` instead of `{"Event": {...}}`); list methods return a
list of records.

| Attribute | Methods |
| --- | --- |
| `misp.events` | `add`, `get`, `edit`, `delete`, `publish`, `unpublish`, `search`, `tag`, `untag` |
| `misp.attributes` | `add`, `add_many`, `get`, `edit`, `delete`, `search`, `describe_types`, `tag`, `untag` |
| `misp.users` | `list`, `get`, `add`, `edit`, `delete`, `reset_password`, `delete_totp` |
| `misp.orgs` | `list`, `get`, `add`, `edit`, `delete` |
| `misp.auth_keys` | `list`, `search`, `get`, `add`, `edit`, `delete` |
| `misp.servers` | `list`, `add`, `edit`, `delete`, `pull`, `push`, `cache` |
| `misp.instance` | `version`, `uuid`, `pymisp_version`, `settings`, `get_setting`, `set_setting`, `workers`, `start_worker`, `stop_worker`, `restart_workers`, `update`, `update_json` |
| `misp.feeds` | `list`, `get`, `add`, `edit`, `enable`, `disable`, `fetch`, `cache` |

### Events and attributes

```python
event = misp.events.add("Phishing campaign", distribution=0, threat_level_id=2, analysis=0)

misp.attributes.add(event["id"], "domain", "bad.example.com", category="Network activity", to_ids=True)

# bulk: one request per call
misp.attributes.add_many(event["id"], [
    {"type": "ip-dst", "value": "203.0.113.7", "to_ids": True},
    {"type": "sha256", "value": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"},
])

# restSearch: keyword arguments become the search body
hits = misp.attributes.search(type="ip-dst", last="7d", to_ids=True)
events = misp.events.search(tags=["tlp:amber"], limit=10)

misp.events.publish(event["id"])
```

### Administration

```python
org = misp.orgs.add("Example CERT", nationality="NO")
user = misp.users.add("analyst@example.org", org_id=org["id"], role_id=3)

key = misp.auth_keys.add(user["id"], comment="SOAR integration", allowed_ips=["198.51.100.0/24"])
print(key["authkey_raw"])        # returned only once - store it securely

misp.instance.set_setting("MISP.welcome_text_top", "Welcome")
misp.feeds.fetch()               # fetch all feeds
```

## Calling any operation

Every operation in the MISP v3.0.0 OpenAPI spec is available by its `operationId`:

```python
galaxies = misp.call("getGalaxies")
cluster = misp.call("getGalaxyClusterById", path_params={"galaxyClusterId": 42})
misp.call("addSighting", path_params={"attributeId": 1234})
```

`call()` validates path parameters against the spec and URL-encodes them. Browse the catalog with
`misp ops list` / `misp ops show <operationId>`, or in Python:

```python
from misp_wrapper import load_catalog

for op in load_catalog().by_tag()["Sightings"]:
    print(op.operation_id, op.method, op.path)
```

For endpoints outside the spec, `misp.request(method, path, params=..., json=...)` sends a raw request with
the same authentication and error handling.

## Errors

All exceptions derive from `MISPError`.

| Exception | Raised when |
| --- | --- |
| `MISPConfigError` | URL or API key missing, invalid setting |
| `MISPOperationError` | unknown `operationId` or wrong path parameters |
| `MISPAPIError` | MISP answered with an error status (`status_code`, `message`, `body`) |
| `MISPAuthError` | the API key was rejected (401, or MISP's 403 "Authentication failed") |
| `MISPForbiddenError` | other 403s: missing permission or a rejected write |
| `MISPNotFoundError` | 404 |

Connection and TLS failures are raised as `MISPError`.

```python
from misp_wrapper import MISPAuthError, MISPNotFoundError

try:
    misp.events.get(999999)
except MISPNotFoundError:
    ...
except MISPAuthError:
    ...
```
