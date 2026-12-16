from __future__ import annotations

import os
from typing import Any, Mapping

import httpx

from . import __version__
from .exceptions import MISPAPIError, MISPAuthError, MISPConfigError, MISPError, MISPForbiddenError, MISPNotFoundError
from .operations import Catalog, load_catalog

_FALSE = {"0", "false", "no", "off"}
_TRUE = {"1", "true", "yes", "on"}


def _verify_from_env(value: str | None) -> bool | str:
    if value is None or value.strip().lower() in _TRUE:
        return True
    if value.strip().lower() in _FALSE:
        return False
    return value  # path to a CA bundle


class MISPClient:
    """Low-level MISP 3.0 API client authenticated with an API key.

    Every operation in the pinned OpenAPI spec is reachable through ``call``;
    resource helpers such as ``client.events`` build on top of it.
    """

    def __init__(
        self,
        url: str,
        api_key: str,
        *,
        verify: bool | str = True,
        timeout: float = 60.0,
        transport: httpx.BaseTransport | None = None,
    ):
        if not url:
            raise MISPConfigError("MISP URL is required (set MISP_URL)")
        if not api_key:
            raise MISPConfigError("MISP API key is required (set MISP_API_KEY)")
        self.url = url.rstrip("/")
        self.catalog: Catalog = load_catalog()
        self._http = httpx.Client(
            base_url=self.url,
            headers={
                "Authorization": api_key,
                "Accept": "application/json",
                "User-Agent": f"misp-wrapper/{__version__}",
            },
            verify=verify,
            timeout=timeout,
            transport=transport,
        )

        from .resources import Attributes, AuthKeys, Events, Feeds, Instance, Organisations, Servers, Users

        self.events = Events(self)
        self.attributes = Attributes(self)
        self.users = Users(self)
        self.orgs = Organisations(self)
        self.auth_keys = AuthKeys(self)
        self.servers = Servers(self)
        self.instance = Instance(self)
        self.feeds = Feeds(self)

    @classmethod
    def from_env(cls, *, url: str | None = None, **kwargs: Any) -> "MISPClient":
        """Build a client from MISP_URL, MISP_API_KEY, MISP_VERIFY_SSL and MISP_TIMEOUT only."""
        kwargs.setdefault("verify", _verify_from_env(os.environ.get("MISP_VERIFY_SSL")))
        if "MISP_TIMEOUT" in os.environ:
            kwargs.setdefault("timeout", float(os.environ["MISP_TIMEOUT"]))
        return cls(url or os.environ.get("MISP_URL", ""), os.environ.get("MISP_API_KEY", ""), **kwargs)

    @classmethod
    def from_config(cls, profile: str | None = None, *, url: str | None = None, **kwargs: Any) -> "MISPClient":
        """Build a client from the saved config (``misp config``) layered with environment variables.

        See ``misp_wrapper.config`` for the resolution order.
        """
        from .config import Config

        resolved = Config().resolve(profile)
        kwargs.setdefault("verify", resolved.verify_ssl)
        if resolved.timeout is not None:
            kwargs.setdefault("timeout", resolved.timeout)
        if not (url or resolved.url):
            raise MISPConfigError(f"no MISP URL for profile {resolved.profile!r}: run 'misp config set url URL' or set MISP_URL")
        if not resolved.api_key:
            raise MISPConfigError(
                f"no API key for profile {resolved.profile!r}: run 'misp config set api_key' or set MISP_API_KEY"
            )
        return cls(url or resolved.url, resolved.api_key, **kwargs)

    def __repr__(self) -> str:
        return f"MISPClient(url={self.url!r})"

    def __enter__(self) -> "MISPClient":
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    def close(self) -> None:
        self._http.close()

    def request(
        self,
        method: str,
        path: str,
        *,
        params: Mapping[str, Any] | None = None,
        json: Any = None,
        content: str | bytes | None = None,
        content_type: str | None = None,
    ) -> Any:
        """Send a raw request relative to the MISP base URL and return the decoded body."""
        headers = {"Content-Type": content_type} if content_type else None
        try:
            response = self._http.request(
                method, path if path.startswith("/") else f"/{path}",
                params=params, json=json, content=content, headers=headers,
            )
        except httpx.HTTPError as exc:
            raise MISPError(f"request to {self.url} failed: {exc}") from exc
        return self._handle(response)

    def call(
        self,
        operation_id: str,
        *,
        path_params: Mapping[str, Any] | None = None,
        query: Mapping[str, Any] | None = None,
        body: Any = None,
        content_type: str | None = None,
    ) -> Any:
        """Invoke an operation from the OpenAPI spec by its operationId."""
        op = self.catalog.get(operation_id)
        path = op.render_path(dict(path_params or {}))
        if content_type is None and op.has_body and op.body_content_types and "application/json" not in op.body_content_types:
            content_type = op.body_content_types[0]
        if body is not None and content_type and content_type != "application/json":
            return self.request(op.method, path, params=query, content=body, content_type=content_type)
        if body is None and op.method in {"POST", "PUT"}:
            body = {} if op.has_body else None
        return self.request(op.method, path, params=query, json=body)

    @staticmethod
    def _handle(response: httpx.Response) -> Any:
        try:
            data: Any = response.json() if response.content else None
        except ValueError:
            data = response.text
        if response.is_success:
            return data
        message = response.reason_phrase or "error"
        if isinstance(data, dict):
            message = str(data.get("message") or data.get("name") or message)
            if data.get("errors"):
                message = f"{message} ({data['errors']})"
        elif isinstance(data, str) and data.strip():
            message = data.strip()[:300]
        error = {401: MISPAuthError, 403: MISPForbiddenError, 404: MISPNotFoundError}.get(response.status_code, MISPAPIError)
        # MISP answers a rejected API key with 403, not 401.
        if response.status_code == 403 and message.startswith("Authentication failed"):
            error = MISPAuthError
        raise error(response.status_code, message, data)
