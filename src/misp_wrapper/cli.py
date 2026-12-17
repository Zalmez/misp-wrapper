from __future__ import annotations

import argparse
import csv
import json
import os
import sys
from importlib import resources as pkg_resources
from pathlib import Path
from typing import Any, Iterable, Sequence

from . import __version__
from .client import MISPClient
from .config import ENV_VARS, SETTINGS, Config, config_path, mask
from .exceptions import MISPAPIError, MISPError
from .operations import load_catalog

ATTRIBUTE_FIELDS = ("type", "value", "category", "to_ids", "comment", "distribution", "first_seen", "last_seen")


def _parse_value(raw: str) -> Any:
    try:
        return json.loads(raw)
    except ValueError:
        return raw


def _pairs(items: Sequence[str] | None) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for item in items or []:
        key, sep, value = item.partition("=")
        if not sep or not key:
            raise argparse.ArgumentTypeError(f"expected NAME=VALUE, got {item!r}")
        result[key] = _parse_value(value)
    return result


def _read_text(source: str) -> str:
    if source == "-":
        return sys.stdin.read()
    return Path(source).read_text(encoding="utf-8-sig")


def _data(raw: str | None) -> Any:
    """Parse --data: inline JSON, @file or @- for stdin."""
    if raw is None:
        return None
    text = _read_text(raw[1:]) if raw.startswith("@") else raw
    try:
        return json.loads(text)
    except ValueError as exc:
        raise MISPError(f"--data is not valid JSON: {exc}") from None


def _bool(value: str) -> bool:
    lowered = value.strip().lower()
    if lowered in {"1", "true", "yes", "y"}:
        return True
    if lowered in {"0", "false", "no", "n", ""}:
        return False
    raise MISPError(f"invalid boolean: {value!r}")


def load_attributes(path: str, default_type: str | None = None, default_category: str | None = None) -> list[dict]:
    """Load attributes from a .json (list or {"Attribute": [...]}), .csv, or plain value-per-line file."""
    text = _read_text(path)
    suffix = Path(path).suffix.lower() if path != "-" else ""
    if suffix == ".json" or (suffix == "" and text.lstrip().startswith(("[", "{"))):
        try:
            data = json.loads(text)
        except ValueError as exc:
            raise MISPError(f"{path} is not valid JSON: {exc}") from None
        if isinstance(data, dict):
            data = data.get("Attribute", data.get("attributes"))
        if not isinstance(data, list):
            raise MISPError("JSON input must be a list of attributes or {\"Attribute\": [...]}")
        rows: Iterable[dict] = data
    elif suffix == ".csv":
        rows = []
        for row in csv.DictReader(text.splitlines()):
            clean = {k.strip(): (v or "").strip() for k, v in row.items() if k and k.strip() in ATTRIBUTE_FIELDS}
            if "to_ids" in clean:
                clean["to_ids"] = _bool(clean["to_ids"])
            if clean.get("distribution", "") != "":
                clean["distribution"] = int(clean["distribution"])
            rows.append({k: v for k, v in clean.items() if v != ""})
    else:
        if not default_type:
            raise MISPError("--type is required for plain-text input (one value per line)")
        rows = [{"value": line.strip()} for line in text.splitlines() if line.strip() and not line.lstrip().startswith("#")]

    attributes = []
    for index, row in enumerate(rows, start=1):
        attr = dict(row)
        if default_type:
            attr.setdefault("type", default_type)
        if default_category:
            attr.setdefault("category", default_category)
        if not attr.get("type") or not attr.get("value"):
            raise MISPError(f"attribute #{index} needs both 'type' and 'value'")
        attributes.append(attr)
    return attributes


def _client(args: argparse.Namespace) -> MISPClient:
    kwargs: dict[str, Any] = {}
    if args.insecure:
        kwargs["verify"] = False
    return MISPClient.from_config(args.profile, url=args.url, **kwargs)


def _confirm(args: argparse.Namespace, message: str) -> None:
    if getattr(args, "yes", False):
        return
    if not sys.stdin.isatty():
        raise MISPError(f"{message}: refusing without --yes in a non-interactive session")
    if input(f"{message}? [y/N] ").strip().lower() not in {"y", "yes"}:
        raise MISPError("aborted")


def _read_secret(prompt: str) -> str:
    if sys.stdin.isatty():
        import getpass

        return getpass.getpass(prompt)
    return sys.stdin.readline().strip()


def _fields(args: argparse.Namespace) -> dict[str, Any]:
    """Merge -d/--data JSON with repeatable --set NAME=VALUE pairs."""
    data = _data(getattr(args, "data", None)) or {}
    if not isinstance(data, dict):
        raise MISPError("--data must be a JSON object")
    return {**data, **_pairs(getattr(args, "set", None))}


def _run(fn, confirm: str | None = None):
    """Handler factory: optional confirmation, then fn(client, args) with a configured client."""
    def handler(args: argparse.Namespace) -> Any:
        if confirm:
            _confirm(args, confirm.format(**vars(args)))
        with _client(args) as client:
            return fn(client, args)
    return handler


# --- config -----------------------------------------------------------------

def _config_profile(args: argparse.Namespace, config: Config) -> str:
    return config.active_profile(args.profile)


def cmd_config_set(args: argparse.Namespace) -> Any:
    config = Config()
    profile = _config_profile(args, config)
    value = args.value
    if args.name == "api_key":
        if value not in (None, "-"):
            raise MISPError("don't pass API keys as arguments (they end up in shell history); "
                            "omit the value to be prompted, or use - to read stdin")
        value = _read_secret(f"API key for profile {profile!r}: ")
    elif value is None:
        raise MISPError(f"a value is required for {args.name}")
    config.set(profile, args.name, value, plaintext=args.plaintext)
    shown = mask(value) if args.name == "api_key" else config.get(profile, args.name)
    where = f" ({config.api_key_location(profile)})" if args.name == "api_key" else ""
    print(f"[{profile}] {args.name} = {shown}{where}", file=sys.stderr)
    return None


def cmd_config_get(args: argparse.Namespace) -> Any:
    config = Config()
    value = config.get(_config_profile(args, config), args.name)
    print(mask(value) if args.name == "api_key" else ("" if value is None else value))
    return None


def cmd_config_unset(args: argparse.Namespace) -> Any:
    config = Config()
    config.unset(_config_profile(args, config), args.name)
    return None


def cmd_config_show(args: argparse.Namespace) -> Any:
    config = Config()
    active = _config_profile(args, config)
    profiles = {}
    for name, section in config.profiles.items():
        entry = {k: v for k, v in section.items() if k != "api_key"}
        entry["api_key"] = mask(config.get(name, "api_key"))
        entry["api_key_store"] = config.api_key_location(name)
        profiles[name] = entry
    resolved = config.resolve(args.profile)
    overrides = [var for setting, var in ENV_VARS.items() if os.environ.get(var)] if not args.profile else []
    return {
        "config_file": str(config.path),
        "default_profile": config.default_profile,
        "active_profile": active,
        "environment_overrides": overrides,
        "effective": {"url": resolved.url, "api_key": mask(resolved.api_key), "verify_ssl": resolved.verify_ssl,
                      "timeout": resolved.timeout},
        "profiles": profiles,
    }


def cmd_config_use(args: argparse.Namespace) -> Any:
    Config().use(args.name)
    print(f"default profile is now {args.name!r}", file=sys.stderr)
    return None


def cmd_config_delete(args: argparse.Namespace) -> Any:
    _confirm(args, f"Delete profile {args.name!r} and its stored API key")
    Config().delete_profile(args.name)
    return None


def cmd_config_path(args: argparse.Namespace) -> Any:
    print(config_path())
    return None


def cmd_config_test(args: argparse.Namespace) -> Any:
    with _client(args) as client:
        version = client.instance.version()
        return {"url": client.url, "ok": True, "version": version.get("version") if isinstance(version, dict) else version,
                "perm_sync": version.get("perm_sync") if isinstance(version, dict) else None}


def cmd_authkey_add(args: argparse.Namespace) -> Any:
    with _client(args) as client:
        result = client.auth_keys.add(args.user_id, comment=args.comment, expiration=args.expiration,
                                      allowed_ips=args.allowed_ip, read_only=args.read_only or None)
    if isinstance(result, dict) and result.get("authkey_raw"):
        print("note: this is the only time MISP returns the full key (authkey_raw); store it now.", file=sys.stderr)
    return result


def cmd_server_add(args: argparse.Namespace) -> Any:
    authkey = _read_secret(f"API key of the remote server {args.name!r}: ")
    if not authkey:
        raise MISPError("the remote server's API key is required")
    with _client(args) as client:
        return client.servers.add(args.name, args.server_url, authkey, args.remote_org_id, **_fields(args))


# --- command handlers -------------------------------------------------------

def cmd_ops_list(args: argparse.Namespace) -> Any:
    needle = (args.search or "").lower()
    ops = [
        op for op in load_catalog()
        if (not args.tag or op.tag.lower() == args.tag.lower())
        and (not needle or needle in f"{op.operation_id} {op.path} {op.summary}".lower())
    ]
    if args.json:
        return [{"operation_id": o.operation_id, "method": o.method, "path": o.path, "tag": o.tag,
                 "summary": o.summary} for o in ops]
    width = max((len(o.operation_id) for o in ops), default=0)
    for op in ops:
        print(f"{op.operation_id:<{width}}  {op.method:<6} {op.path}")
    return None


def cmd_ops_show(args: argparse.Namespace) -> Any:
    op = load_catalog().get(args.operation_id)
    return {
        "operation_id": op.operation_id, "method": op.method, "path": op.path, "tag": op.tag,
        "summary": op.summary, "deprecated": op.deprecated,
        "path_params": [vars(p) for p in op.path_params],
        "query_params": [vars(p) for p in op.query_params],
        "body": {"accepted": op.has_body, "required": op.body_required, "content_types": list(op.body_content_types)},
    }


def cmd_api(args: argparse.Namespace) -> Any:
    with _client(args) as client:
        return client.call(
            args.operation_id,
            path_params=_pairs(args.param),
            query=_pairs(args.query) or None,
            body=_data(args.data),
        )


def cmd_event_create(args: argparse.Namespace) -> Any:
    extra = _data(args.data) or {}
    with _client(args) as client:
        return client.events.add(args.info, distribution=args.distribution, threat_level_id=args.threat_level,
                                 analysis=args.analysis, date=args.date, **extra)


def _search(resource: str):
    def handler(args: argparse.Namespace) -> Any:
        filters = {**(_data(args.data) or {}), **_pairs(args.filter)}
        with _client(args) as client:
            return getattr(client, resource).search(**filters)
    return handler


def cmd_attribute_add(args: argparse.Namespace) -> Any:
    with _client(args) as client:
        return client.attributes.add(args.event_id, args.type, args.value, category=args.category,
                                     to_ids=args.to_ids, comment=args.comment, distribution=args.distribution)


def cmd_attribute_ingest(args: argparse.Namespace) -> Any:
    attributes = load_attributes(args.file, args.type, args.category)
    if args.dry_run:
        return {"event_id": args.event_id, "count": len(attributes), "attributes": attributes}
    added: list[Any] = []
    with _client(args) as client:
        for start in range(0, len(attributes), args.batch_size):
            result = client.attributes.add_many(args.event_id, attributes[start:start + args.batch_size])
            added.extend(result if isinstance(result, list) else [result])
            print(f"ingested {min(start + args.batch_size, len(attributes))}/{len(attributes)}", file=sys.stderr)
    summary = {"event_id": args.event_id, "submitted": len(attributes), "added": len(added)}
    if args.verbose:
        summary["attributes"] = added
    return summary


def cmd_attribute_types(args: argparse.Namespace) -> Any:
    with _client(args) as client:
        return client.attributes.describe_types()


# --- agent skill ------------------------------------------------------------

_SKILL_FILES = {
    "SKILL.md": "skill.md",
    "references/commands.md": "commands.md",
}


def _skill_root(agent: str, global_install: bool) -> Path:
    if not global_install:
        roots = {
            "agents": Path(".agents") / "skills",
            "opencode": Path(".opencode") / "skills",
            "claude": Path(".claude") / "skills",
            "codex": Path(".agents") / "skills",
        }
        return roots[agent]
    xdg = Path(os.environ["XDG_CONFIG_HOME"]) if os.environ.get("XDG_CONFIG_HOME") else Path.home() / ".config"
    roots = {
        "agents": Path.home() / ".agents" / "skills",
        "opencode": xdg / "opencode" / "skills",
        "claude": Path.home() / ".claude" / "skills",
        "codex": Path.home() / ".codex" / "skills",
    }
    return roots[agent]


def cmd_skill_show(args: argparse.Namespace) -> Any:
    src = "commands.md" if args.reference else "skill.md"
    text = pkg_resources.files(__package__).joinpath("_skill", src).read_text(encoding="utf-8")
    sys.stdout.write(text)
    if not text.endswith("\n"):
        sys.stdout.write("\n")
    return None


def cmd_skill_install(args: argparse.Namespace) -> Any:
    base = Path(args.dir) if args.dir else _skill_root(args.agent, args.global_install)
    dest = base / "misp-cli"
    if (dest / "SKILL.md").exists() and not args.force:
        raise MISPError(f"{dest} already exists (pass --force to overwrite)")
    skill_pkg = pkg_resources.files(__package__).joinpath("_skill")
    written: list[str] = []
    for rel_dest, src_name in _SKILL_FILES.items():
        target = dest / rel_dest
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(skill_pkg.joinpath(src_name).read_text(encoding="utf-8"), encoding="utf-8")
        written.append(rel_dest)
    return {"skill": "misp-cli", "path": str(dest), "files": written}


# --- parser -------------------------------------------------------------------

def _add_search_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("-f", "--filter", action="append", metavar="NAME=VALUE",
                        help="restSearch filter (repeatable); VALUE is parsed as JSON when possible")
    parser.add_argument("-d", "--data", metavar="JSON|@FILE", help="restSearch body as JSON, @file or @- for stdin")


def _add_fields_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("-s", "--set", action="append", metavar="NAME=VALUE",
                        help="field to set (repeatable); VALUE is parsed as JSON when possible")
    parser.add_argument("-d", "--data", metavar="JSON|@FILE", help="fields as a JSON object, @file or @- for stdin")


def _yes(parser: argparse.ArgumentParser) -> argparse.ArgumentParser:
    parser.add_argument("-y", "--yes", action="store_true", help="don't ask for confirmation")
    return parser


def _id_cmd(sub, name: str, help_text: str, fn, *, id_help: str = "ID", confirm: str | None = None) -> None:
    p = sub.add_parser(name, help=help_text)
    p.add_argument("id", help=id_help)
    if confirm:
        _yes(p)
    p.set_defaults(func=_run(fn, confirm))


def _edit_cmd(sub, resource: str, id_help: str = "ID") -> None:
    p = sub.add_parser("edit", help=f"edit fields of a {resource.rstrip('s')}")
    p.add_argument("id", help=id_help)
    _add_fields_args(p)
    p.set_defaults(func=_run(lambda c, a: getattr(c, resource).edit(a.id, **_require_fields(a))))


def _require_fields(args: argparse.Namespace) -> dict[str, Any]:
    fields = _fields(args)
    if not fields:
        raise MISPError("nothing to change: pass --set NAME=VALUE or --data JSON")
    return fields


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="misp",
        description="CLI for the MISP 3.0 API. Configure once with 'misp config set url ...' and "
                    "'misp config set api_key'; MISP_URL / MISP_API_KEY environment variables also work.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument("-P", "--profile", help="config profile (default: $MISP_PROFILE or the default profile)")
    parser.add_argument("--url", help="override the MISP base URL")
    parser.add_argument("-k", "--insecure", action="store_true", help="skip TLS verification")
    groups = parser.add_subparsers(dest="group", required=True, metavar="COMMAND")

    # config
    cfg = groups.add_parser("config", help="persistent settings and profiles").add_subparsers(dest="action", required=True)
    p = cfg.add_parser("set", help="set a setting on the active profile (api_key is prompted for)")
    p.add_argument("name", choices=SETTINGS)
    p.add_argument("value", nargs="?", help="omit for api_key to be prompted; '-' reads stdin")
    p.add_argument("--plaintext", action="store_true",
                   help="store api_key in the config file instead of the OS credential store")
    p.set_defaults(func=cmd_config_set)
    p = cfg.add_parser("get", help="print one setting (api_key is masked)")
    p.add_argument("name", choices=SETTINGS)
    p.set_defaults(func=cmd_config_get)
    p = cfg.add_parser("unset", help="remove a setting from the active profile")
    p.add_argument("name", choices=SETTINGS)
    p.set_defaults(func=cmd_config_unset)
    cfg.add_parser("show", help="show profiles and the effective settings").set_defaults(func=cmd_config_show)
    p = cfg.add_parser("use", help="make a profile the default")
    p.add_argument("name")
    p.set_defaults(func=cmd_config_use)
    p = _yes(cfg.add_parser("delete-profile", help="delete a profile and its stored API key"))
    p.add_argument("name")
    p.set_defaults(func=cmd_config_delete)
    cfg.add_parser("path", help="print the config file location").set_defaults(func=cmd_config_path)
    cfg.add_parser("test", help="check the URL and API key against MISP").set_defaults(func=cmd_config_test)

    # ops / api
    ops = groups.add_parser("ops", help="browse the operations in the pinned OpenAPI spec").add_subparsers(
        dest="action", required=True)
    p = ops.add_parser("list", help="list operations")
    p.add_argument("--tag", help="only this tag, e.g. Events")
    p.add_argument("-s", "--search", help="substring match on id, path or summary")
    p.add_argument("--json", action="store_true", help="output JSON")
    p.set_defaults(func=cmd_ops_list)
    p = ops.add_parser("show", help="show parameters for one operation")
    p.add_argument("operation_id")
    p.set_defaults(func=cmd_ops_show)

    p = groups.add_parser("api", help="call any operation by operationId",
                          description="Example: misp api getEventById -p eventId=12")
    p.add_argument("operation_id")
    p.add_argument("-p", "--param", action="append", metavar="NAME=VALUE", help="path parameter (repeatable)")
    p.add_argument("-q", "--query", action="append", metavar="NAME=VALUE", help="query parameter (repeatable)")
    p.add_argument("-d", "--data", metavar="JSON|@FILE", help="request body as JSON, @file or @- for stdin")
    p.set_defaults(func=cmd_api)

    # events
    event = groups.add_parser("event", help="work with events").add_subparsers(dest="action", required=True)
    p = event.add_parser("create", help="create an event")
    p.add_argument("--info", required=True, help="event title")
    p.add_argument("--distribution", type=int, choices=range(0, 6), help="0=org .. 3=all, 4=sharing group, 5=inherit")
    p.add_argument("--threat-level", type=int, choices=range(1, 5), help="1=high .. 4=undefined")
    p.add_argument("--analysis", type=int, choices=range(0, 3), help="0=initial, 1=ongoing, 2=complete")
    p.add_argument("--date", help="YYYY-MM-DD")
    p.add_argument("-d", "--data", metavar="JSON|@FILE", help="extra event fields as JSON")
    p.set_defaults(func=cmd_event_create)
    ev = "event ID or UUID"
    _id_cmd(event, "get", "show an event", lambda c, a: c.events.get(a.id), id_help=ev)
    _edit_cmd(event, "events", ev)
    _id_cmd(event, "delete", "delete an event", lambda c, a: c.events.delete(a.id), id_help=ev,
            confirm="Delete event {id}")
    _id_cmd(event, "publish", "publish an event", lambda c, a: c.events.publish(a.id), id_help=ev)
    _id_cmd(event, "unpublish", "unpublish an event", lambda c, a: c.events.unpublish(a.id), id_help=ev)
    p = event.add_parser("search", help="restSearch events")
    _add_search_args(p)
    p.set_defaults(func=_search("events"))

    # attributes
    attr = groups.add_parser("attribute", help="work with attributes").add_subparsers(dest="action", required=True)
    p = attr.add_parser("add", help="add one attribute to an event")
    p.add_argument("event_id")
    p.add_argument("--type", required=True, help="e.g. ip-dst, domain, sha256")
    p.add_argument("--value", required=True)
    p.add_argument("--category")
    p.add_argument("--to-ids", action=argparse.BooleanOptionalAction, default=None)
    p.add_argument("--comment")
    p.add_argument("--distribution", type=int, choices=range(0, 6))
    p.set_defaults(func=cmd_attribute_add)
    p = attr.add_parser("ingest", help="bulk-add attributes from a JSON, CSV or text file",
                        description="JSON: list of attribute objects. CSV: header with type,value[,category,to_ids,"
                                    "comment,distribution]. Other files: one value per line, requires --type.")
    p.add_argument("event_id")
    p.add_argument("file", help="input file, or - for stdin")
    p.add_argument("--type", help="default type (required for plain-text input)")
    p.add_argument("--category", help="default category")
    p.add_argument("--batch-size", type=int, default=500)
    p.add_argument("--dry-run", action="store_true", help="parse and print without sending")
    p.add_argument("-v", "--verbose", action="store_true", help="include created attributes in the output")
    p.set_defaults(func=cmd_attribute_ingest)
    at = "attribute ID or UUID"
    _id_cmd(attr, "get", "show an attribute", lambda c, a: c.attributes.get(a.id), id_help=at)
    _edit_cmd(attr, "attributes", at)
    _id_cmd(attr, "delete", "delete an attribute", lambda c, a: c.attributes.delete(a.id), id_help=at,
            confirm="Delete attribute {id}")
    p = attr.add_parser("search", help="restSearch attributes")
    _add_search_args(p)
    p.set_defaults(func=_search("attributes"))
    p = attr.add_parser("types", help="list attribute types and categories")
    p.set_defaults(func=cmd_attribute_types)

    # users
    user = groups.add_parser("user", help="manage users (admin)").add_subparsers(dest="action", required=True)
    user.add_parser("list", help="list users").set_defaults(func=_run(lambda c, a: c.users.list()))
    _id_cmd(user, "get", "show a user", lambda c, a: c.users.get(a.id))
    p = user.add_parser("add", help="create a user")
    p.add_argument("--email", required=True)
    p.add_argument("--org-id")
    p.add_argument("--role-id")
    _add_fields_args(p)
    p.set_defaults(func=_run(lambda c, a: c.users.add(a.email, org_id=a.org_id, role_id=a.role_id, **_fields(a))))
    _edit_cmd(user, "users")
    _id_cmd(user, "delete", "delete a user", lambda c, a: c.users.delete(a.id), confirm="Delete user {id}")
    p = user.add_parser("reset-password", help="send a password reset email")
    p.add_argument("id")
    p.add_argument("--first-time", action="store_true", help="send the first-time welcome email instead")
    p.set_defaults(func=_run(lambda c, a: c.users.reset_password(a.id, first_time=a.first_time)))
    _id_cmd(user, "delete-totp", "remove a user's TOTP", lambda c, a: c.users.delete_totp(a.id),
            confirm="Remove TOTP for user {id}")

    # organisations
    org = groups.add_parser("org", help="manage organisations").add_subparsers(dest="action", required=True)
    org.add_parser("list", help="list organisations").set_defaults(func=_run(lambda c, a: c.orgs.list()))
    _id_cmd(org, "get", "show an organisation", lambda c, a: c.orgs.get(a.id), id_help="org ID or UUID")
    p = org.add_parser("add", help="create an organisation")
    p.add_argument("--name", required=True)
    _add_fields_args(p)
    p.set_defaults(func=_run(lambda c, a: c.orgs.add(a.name, **_fields(a))))
    _edit_cmd(org, "orgs")
    _id_cmd(org, "delete", "delete an organisation", lambda c, a: c.orgs.delete(a.id),
            confirm="Delete organisation {id}")

    # auth keys
    ak = groups.add_parser("authkey", help="manage API keys").add_subparsers(dest="action", required=True)
    p = ak.add_parser("list", help="list API keys")
    p.add_argument("--user-id", help="only keys of this user")
    p.set_defaults(func=_run(lambda c, a: c.auth_keys.search(user_id=a.user_id) if a.user_id else c.auth_keys.list()))
    _id_cmd(ak, "get", "show an API key's metadata", lambda c, a: c.auth_keys.get(a.id))
    p = ak.add_parser("add", help="create an API key for a user (full key is shown once)")
    p.add_argument("user_id")
    p.add_argument("--comment")
    p.add_argument("--expiration", help="YYYY-MM-DD")
    p.add_argument("--allowed-ip", action="append", help="allowed IP/CIDR (repeatable)")
    p.add_argument("--read-only", action="store_true")
    p.set_defaults(func=cmd_authkey_add)
    _edit_cmd(ak, "auth_keys")
    _id_cmd(ak, "delete", "revoke an API key", lambda c, a: c.auth_keys.delete(a.id), confirm="Delete API key {id}")

    # sync servers
    srv = groups.add_parser("server", help="manage sync servers").add_subparsers(dest="action", required=True)
    srv.add_parser("list", help="list sync servers").set_defaults(func=_run(lambda c, a: c.servers.list()))
    p = srv.add_parser("add", help="add a sync server (remote API key is prompted for, or read from stdin)")
    p.add_argument("--name", required=True)
    p.add_argument("--server-url", required=True, help="remote MISP base URL")
    p.add_argument("--remote-org-id", required=True)
    _add_fields_args(p)
    p.set_defaults(func=cmd_server_add)
    _edit_cmd(srv, "servers")
    _id_cmd(srv, "delete", "delete a sync server", lambda c, a: c.servers.delete(a.id), confirm="Delete server {id}")
    for name in ("pull", "push"):
        p = srv.add_parser(name, help=f"{name} events with a sync server")
        p.add_argument("id")
        p.add_argument("--technique", default="full", help="full (default), update or incremental")
        p.set_defaults(func=_run(lambda c, a, n=name: getattr(c.servers, n)(a.id, a.technique)))
    srv.add_parser("cache", help="cache all sync servers").set_defaults(func=_run(lambda c, a: c.servers.cache()))

    # instance
    inst = groups.add_parser("instance", help="this MISP instance").add_subparsers(dest="action", required=True)
    inst.add_parser("version", help="MISP version and your permissions").set_defaults(
        func=_run(lambda c, a: c.instance.version()))
    inst.add_parser("uuid", help="instance UUID").set_defaults(func=_run(lambda c, a: c.instance.uuid()))
    inst.add_parser("settings", help="all settings and diagnostics").set_defaults(
        func=_run(lambda c, a: c.instance.settings()))
    setting = inst.add_parser("setting", help="read or change one setting").add_subparsers(dest="sub", required=True)
    p = setting.add_parser("get")
    p.add_argument("name", help="e.g. MISP.baseurl")
    p.set_defaults(func=_run(lambda c, a: c.instance.get_setting(a.name)))
    p = _yes(setting.add_parser("set"))
    p.add_argument("name")
    p.add_argument("value", help="parsed as JSON when possible (true, 10, ...)")
    p.add_argument("--force", action="store_true", help="also set settings MISP flags as dangerous")
    p.set_defaults(func=_run(lambda c, a: c.instance.set_setting(a.name, _parse_value(a.value), force=a.force),
                             "Set {name} = {value}"))
    worker = inst.add_parser("worker", help="background workers").add_subparsers(dest="sub", required=True)
    worker.add_parser("list").set_defaults(func=_run(lambda c, a: c.instance.workers()))
    p = worker.add_parser("start")
    p.add_argument("type", help="e.g. default, email, cache, prio, update")
    p.set_defaults(func=_run(lambda c, a: c.instance.start_worker(a.type)))
    p = _yes(worker.add_parser("stop"))
    p.add_argument("pid")
    p.set_defaults(func=_run(lambda c, a: c.instance.stop_worker(a.pid), "Stop worker {pid}"))
    p = _yes(worker.add_parser("restart"))
    p.add_argument("--dead-only", action="store_true")
    p.set_defaults(func=_run(lambda c, a: c.instance.restart_workers(dead_only=a.dead_only), "Restart workers"))
    _yes(inst.add_parser("update", help="update MISP (git pull on the server)")).set_defaults(
        func=_run(lambda c, a: c.instance.update(), "Update the MISP instance"))
    inst.add_parser("update-json", help="update galaxies, taxonomies, warninglists, ...").set_defaults(
        func=_run(lambda c, a: c.instance.update_json()))

    # feeds
    feed = groups.add_parser("feed", help="manage feeds").add_subparsers(dest="action", required=True)
    feed.add_parser("list", help="list feeds").set_defaults(func=_run(lambda c, a: c.feeds.list()))
    _id_cmd(feed, "get", "show a feed", lambda c, a: c.feeds.get(a.id))
    p = feed.add_parser("add", help="add a feed")
    p.add_argument("--name", required=True)
    p.add_argument("--feed-url", required=True)
    p.add_argument("--provider", required=True)
    p.add_argument("--source-format", default="misp", help="misp (default), freetext or csv")
    _add_fields_args(p)
    p.set_defaults(func=_run(lambda c, a: c.feeds.add(a.name, a.feed_url, a.provider,
                                                      source_format=a.source_format, **_fields(a))))
    _edit_cmd(feed, "feeds")
    _id_cmd(feed, "enable", "enable a feed", lambda c, a: c.feeds.enable(a.id))
    _id_cmd(feed, "disable", "disable a feed", lambda c, a: c.feeds.disable(a.id))
    p = feed.add_parser("fetch", help="fetch one feed, or all with --all")
    group = p.add_mutually_exclusive_group(required=True)
    group.add_argument("id", nargs="?")
    group.add_argument("--all", action="store_true")
    p.set_defaults(func=_run(lambda c, a: c.feeds.fetch(None if a.all else a.id)))
    p = feed.add_parser("cache", help="cache feeds")
    p.add_argument("scope", nargs="?", default="all", help="all (default), freetext, misp or a feed ID")
    p.set_defaults(func=_run(lambda c, a: c.feeds.cache(a.scope)))

    # skill
    skill = groups.add_parser("skill", help="inspect or install the bundled misp-cli agent skill").add_subparsers(
        dest="action", required=True)
    p = skill.add_parser("show", help="print the bundled SKILL.md (or reference guide)")
    p.add_argument("--reference", action="store_true", help="print references/commands.md instead of SKILL.md")
    p.set_defaults(func=cmd_skill_show)
    p = skill.add_parser("install", help="install the misp-cli skill for an AI coding agent")
    p.add_argument("--agent", choices=("agents", "opencode", "claude", "codex"), default="agents",
                   help="target agent convention (default: agents -> .agents/skills)")
    p.add_argument("-g", "--global", dest="global_install", action="store_true",
                   help="install into the user-global skills directory instead of the current project")
    p.add_argument("--dir", help="custom skills directory (overrides --agent and --global)")
    p.add_argument("--force", action="store_true", help="overwrite an existing misp-cli skill installation")
    p.set_defaults(func=cmd_skill_install)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        result = args.func(args)
    except argparse.ArgumentTypeError as exc:
        parser.error(str(exc))
    except MISPAPIError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    except MISPError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if result is not None:
        json.dump(result, sys.stdout, indent=2, ensure_ascii=False)
        sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
