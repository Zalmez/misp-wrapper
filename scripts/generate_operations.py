"""Generate the packaged operation catalog from a pinned MISP OpenAPI spec.

Usage:
    python scripts/generate_operations.py [spec/openapi-v3.0.0.yaml]
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_SPEC = ROOT / "spec" / "openapi-v3.0.0.yaml"
OUTPUT = ROOT / "src" / "misp_wrapper" / "_operations.json"
HTTP_METHODS = ("get", "put", "post", "delete", "patch", "head", "options", "trace")


def resolve(spec: dict[str, Any], node: Any) -> Any:
    while isinstance(node, dict) and "$ref" in node:
        ref = node["$ref"]
        if not ref.startswith("#/"):
            raise ValueError(f"External $ref not supported: {ref}")
        target: Any = spec
        for part in ref[2:].split("/"):
            target = target[part]
        node = target
    return node


def first_line(text: str | None) -> str:
    return (text or "").strip().splitlines()[0].strip() if (text or "").strip() else ""


def build_catalog(spec: dict[str, Any]) -> list[dict[str, Any]]:
    operations = []
    for path, item in spec["paths"].items():
        shared = item.get("parameters", [])
        for method in HTTP_METHODS:
            op = item.get(method)
            if op is None:
                continue
            params: dict[tuple[str, str], dict[str, Any]] = {}
            for raw in [*shared, *op.get("parameters", [])]:
                param = resolve(spec, raw)
                params[(param["in"], param["name"])] = param
            path_params, query_params = [], []
            for (location, name), param in params.items():
                entry = {
                    "name": name,
                    "required": bool(param.get("required", location == "path")),
                    "description": first_line(param.get("description")),
                }
                if location == "path":
                    path_params.append(entry)
                elif location == "query":
                    query_params.append(entry)
            body = resolve(spec, op["requestBody"]) if "requestBody" in op else None
            operations.append(
                {
                    "operation_id": op["operationId"],
                    "method": method.upper(),
                    "path": path,
                    "tag": (op.get("tags") or ["Other"])[0],
                    "summary": first_line(op.get("summary") or op.get("description")),
                    "deprecated": bool(op.get("deprecated", False)),
                    "path_params": path_params,
                    "query_params": query_params,
                    "has_body": body is not None,
                    "body_required": bool(body and body.get("required", False)),
                    "body_content_types": sorted((body or {}).get("content", {})),
                }
            )
    ids = [o["operation_id"] for o in operations]
    duplicates = {i for i in ids if ids.count(i) > 1}
    if duplicates:
        raise ValueError(f"Duplicate operationIds: {sorted(duplicates)}")
    return sorted(operations, key=lambda o: (o["tag"], o["path"], o["method"]))


def main() -> None:
    spec_path = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_SPEC
    raw = spec_path.read_bytes()
    spec = yaml.safe_load(raw)
    catalog = {
        "spec_file": spec_path.name,
        "spec_sha256": hashlib.sha256(raw).hexdigest(),
        "api_version": str(spec["info"]["version"]),
        "operations": build_catalog(spec),
    }
    OUTPUT.write_text(json.dumps(catalog, indent=1) + "\n", encoding="utf-8")
    print(f"Wrote {len(catalog['operations'])} operations to {OUTPUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
