from __future__ import annotations

import json
import re
from dataclasses import dataclass
from functools import lru_cache
from importlib import resources
from typing import Any
from urllib.parse import quote

from .exceptions import MISPOperationError

_PLACEHOLDER = re.compile(r"{(\w+)}")


@dataclass(frozen=True)
class Parameter:
    name: str
    required: bool
    description: str


@dataclass(frozen=True)
class Operation:
    operation_id: str
    method: str
    path: str
    tag: str
    summary: str
    deprecated: bool
    path_params: tuple[Parameter, ...]
    query_params: tuple[Parameter, ...]
    has_body: bool
    body_required: bool
    body_content_types: tuple[str, ...]

    def render_path(self, path_params: dict[str, Any] | None = None) -> str:
        values = dict(path_params or {})
        expected = {p.name for p in self.path_params}
        missing = sorted(expected - values.keys())
        unknown = sorted(values.keys() - expected)
        if missing:
            raise MISPOperationError(f"{self.operation_id}: missing path parameter(s): {', '.join(missing)}")
        if unknown:
            raise MISPOperationError(f"{self.operation_id}: unknown path parameter(s): {', '.join(unknown)}")

        def substitute(match: re.Match[str]) -> str:
            value = values[match[1]]
            if isinstance(value, bool):
                value = int(value)
            return quote(str(value), safe="")

        return _PLACEHOLDER.sub(substitute, self.path)


@dataclass(frozen=True)
class Catalog:
    api_version: str
    spec_file: str
    spec_sha256: str
    operations: dict[str, Operation]

    def get(self, operation_id: str) -> Operation:
        try:
            return self.operations[operation_id]
        except KeyError:
            raise MISPOperationError(f"Unknown operation: {operation_id}") from None

    def __iter__(self):
        return iter(self.operations.values())

    def __len__(self) -> int:
        return len(self.operations)

    def by_tag(self) -> dict[str, list[Operation]]:
        grouped: dict[str, list[Operation]] = {}
        for op in self:
            grouped.setdefault(op.tag, []).append(op)
        return grouped


def _params(raw: list[dict[str, Any]]) -> tuple[Parameter, ...]:
    return tuple(Parameter(p["name"], p["required"], p["description"]) for p in raw)


@lru_cache(maxsize=1)
def load_catalog() -> Catalog:
    data = json.loads(resources.files(__package__).joinpath("_operations.json").read_text(encoding="utf-8"))
    operations = {
        raw["operation_id"]: Operation(
            operation_id=raw["operation_id"],
            method=raw["method"],
            path=raw["path"],
            tag=raw["tag"],
            summary=raw["summary"],
            deprecated=raw["deprecated"],
            path_params=_params(raw["path_params"]),
            query_params=_params(raw["query_params"]),
            has_body=raw["has_body"],
            body_required=raw["body_required"],
            body_content_types=tuple(raw["body_content_types"]),
        )
        for raw in data["operations"]
    }
    return Catalog(data["api_version"], data["spec_file"], data["spec_sha256"], operations)
