from __future__ import annotations

from typing import TYPE_CHECKING, Any, Iterable, Mapping

from .exceptions import MISPAPIError

if TYPE_CHECKING:
    from .client import MISPClient


def _clean(fields: Mapping[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in fields.items() if v is not None}


def _unwrap(data: Any, key: str) -> Any:
    if isinstance(data, dict) and key in data:
        return data[key]
    return data


class _Resource:
    def __init__(self, client: "MISPClient"):
        self._client = client


class Events(_Resource):
    """MISP events (tag: Events)."""

    def add(
        self,
        info: str,
        *,
        distribution: int | None = None,
        threat_level_id: int | None = None,
        analysis: int | None = None,
        date: str | None = None,
        **extra: Any,
    ) -> dict[str, Any]:
        body = _clean({"info": info, "distribution": distribution, "threat_level_id": threat_level_id,
                       "analysis": analysis, "date": date, **extra})
        return _unwrap(self._client.call("addEvent", body=body), "Event")

    def get(self, event_id: int | str) -> dict[str, Any]:
        return _unwrap(self._client.call("getEventById", path_params={"eventId": event_id}), "Event")

    def edit(self, event_id: int | str, **fields: Any) -> dict[str, Any]:
        return _unwrap(self._client.call("editEvent", path_params={"eventId": event_id}, body=fields), "Event")

    def delete(self, event_id: int | str) -> Any:
        return self._client.call("deleteEvent", path_params={"eventId": event_id})

    def publish(self, event_id: int | str) -> Any:
        return self._client.call("publishEvent", path_params={"eventId": event_id})

    def unpublish(self, event_id: int | str) -> Any:
        return self._client.call("unpublishEvent", path_params={"eventId": event_id})

    def search(self, **filters: Any) -> list[dict[str, Any]]:
        """restSearch for events; returns a list of Event dicts."""
        body = {"returnFormat": "json", **filters}
        data = _unwrap(self._client.call("restSearchEvents", body=body), "response")
        return [_unwrap(item, "Event") for item in data or []]

    def tag(self, event_id: int | str, tag_id: int | str, *, local: bool = False) -> Any:
        return self._client.call("tagEvent", path_params={"eventId": event_id, "tagId": tag_id, "local": local})

    def untag(self, event_id: int | str, tag_id: int | str) -> Any:
        return self._client.call("untagEvent", path_params={"eventId": event_id, "tagId": tag_id})


class Attributes(_Resource):
    """MISP attributes (tag: Attributes)."""

    def add(
        self,
        event_id: int | str,
        type: str,
        value: str,
        *,
        category: str | None = None,
        to_ids: bool | None = None,
        comment: str | None = None,
        distribution: int | None = None,
        **extra: Any,
    ) -> dict[str, Any]:
        body = _clean({"type": type, "value": value, "category": category, "to_ids": to_ids,
                       "comment": comment, "distribution": distribution, **extra})
        return _unwrap(self._client.call("addAttribute", path_params={"eventId": event_id}, body=body), "Attribute")

    def add_many(self, event_id: int | str, attributes: Iterable[Mapping[str, Any]]) -> Any:
        """Bulk-add attributes in one request (MISP accepts a list on /attributes/add)."""
        body = [_clean(a) for a in attributes]
        if not body:
            return []
        return _unwrap(self._client.call("addAttribute", path_params={"eventId": event_id}, body=body), "Attribute")

    def get(self, attribute_id: int | str) -> dict[str, Any]:
        return _unwrap(self._client.call("getAttributeById", path_params={"attributeId": attribute_id}), "Attribute")

    def edit(self, attribute_id: int | str, **fields: Any) -> dict[str, Any]:
        data = self._client.call("editAttribute", path_params={"attributeId": attribute_id}, body=fields)
        return _unwrap(data, "Attribute")

    def delete(self, attribute_id: int | str) -> Any:
        return self._client.call("deleteAttribute", path_params={"attributeId": attribute_id})

    def search(self, **filters: Any) -> list[dict[str, Any]]:
        """restSearch for attributes; returns a list of Attribute dicts."""
        body = {"returnFormat": "json", **filters}
        data = _unwrap(self._client.call("restSearchAttributes", body=body), "response")
        return _unwrap(data, "Attribute") or []

    def describe_types(self) -> dict[str, Any]:
        return _unwrap(self._client.call("describeAttributeTypes"), "result")

    def tag(self, attribute_id: int | str, tag_id: int | str, *, local: bool = False) -> Any:
        return self._client.call(
            "tagAttribute", path_params={"attributeId": attribute_id, "tagId": tag_id, "local": local}
        )

    def untag(self, attribute_id: int | str, tag_id: int | str) -> Any:
        return self._client.call("untagAttribute", path_params={"attributeId": attribute_id, "tagId": tag_id})


def _unwrap_list(data: Any, key: str) -> list[Any]:
    return [_unwrap(item, key) for item in data or []]


class Users(_Resource):
    """MISP users (tag: Users). Requires site or org admin."""

    def list(self) -> list[dict[str, Any]]:
        return _unwrap_list(self._client.call("getUsers"), "User")

    def get(self, user_id: int | str) -> dict[str, Any]:
        return _unwrap(self._client.call("getUserById", path_params={"userId": user_id}), "User")

    def add(self, email: str, *, org_id: int | str | None = None, role_id: int | str | None = None,
            **fields: Any) -> dict[str, Any]:
        body = _clean({"email": email, "org_id": org_id, "role_id": role_id, **fields})
        return _unwrap(self._client.call("addUser", body=body), "User")

    def edit(self, user_id: int | str, **fields: Any) -> dict[str, Any]:
        return _unwrap(self._client.call("editUser", path_params={"userId": user_id}, body=fields), "User")

    def delete(self, user_id: int | str) -> Any:
        return self._client.call("deleteUser", path_params={"userId": user_id})

    def reset_password(self, user_id: int | str, *, first_time: bool = False) -> Any:
        return self._client.call("resetUserPassword", path_params={"userId": user_id, "firstTimeReset": first_time})

    def delete_totp(self, user_id: int | str) -> Any:
        return self._client.call("deleteUserTotp", path_params={"userId": user_id})


class Organisations(_Resource):
    """MISP organisations (tag: Organisations)."""

    def list(self) -> list[dict[str, Any]]:
        return _unwrap_list(self._client.call("getOrganisations"), "Organisation")

    def get(self, org_id: int | str) -> dict[str, Any]:
        return _unwrap(self._client.call("getOrganisationById", path_params={"organisationId": org_id}), "Organisation")

    def add(self, name: str, **fields: Any) -> dict[str, Any]:
        return _unwrap(self._client.call("addOrganisation", body={"name": name, **_clean(fields)}), "Organisation")

    def edit(self, org_id: int | str, **fields: Any) -> dict[str, Any]:
        data = self._client.call("editOrganisation", path_params={"organisationId": org_id}, body=fields)
        return _unwrap(data, "Organisation")

    def delete(self, org_id: int | str) -> Any:
        return self._client.call("deleteOrganisation", path_params={"organisationId": org_id})


class AuthKeys(_Resource):
    """API keys (tag: AuthKeys). The full key is only returned once, by ``add``, as ``authkey_raw``."""

    def list(self) -> list[dict[str, Any]]:
        return _unwrap_list(self._client.call("getAuthKeys"), "AuthKey")

    def search(self, **filters: Any) -> list[dict[str, Any]]:
        keys = _unwrap_list(self._client.call("searchAuthKeys", body=filters), "AuthKey")
        # MISP 3.0 does not apply the documented user_id filter (it also returns the caller's own keys).
        if filters.get("user_id") is not None:
            keys = [k for k in keys if str(k.get("user_id")) == str(filters["user_id"])]
        return keys

    def get(self, auth_key_id: int | str) -> dict[str, Any]:
        return _unwrap(self._client.call("getAuthKeyById", path_params={"authKeyId": auth_key_id}), "AuthKey")

    def add(self, user_id: int | str, *, comment: str | None = None, expiration: str | int | None = None,
            allowed_ips: list[str] | None = None, read_only: bool | None = None, **fields: Any) -> dict[str, Any]:
        body = _clean({"comment": comment, "expiration": expiration, "allowed_ips": allowed_ips,
                       "read_only": read_only, **fields})
        return _unwrap(self._client.call("addAuthKey", path_params={"userId": user_id}, body=body), "AuthKey")

    def edit(self, auth_key_id: int | str, **fields: Any) -> dict[str, Any]:
        data = self._client.call("editAuthKey", path_params={"authKeyId": auth_key_id}, body=fields)
        return _unwrap(data, "AuthKey")

    def delete(self, auth_key_id: int | str) -> Any:
        return self._client.call("deleteAuthKey", path_params={"authKeyId": auth_key_id})


class Servers(_Resource):
    """Sync servers (tag: Servers)."""

    def list(self) -> list[dict[str, Any]]:
        return _unwrap_list(self._client.call("getServers"), "Server")

    # With an encryption key configured, MISP 3.0 saves the server but then fails to JSON-encode its own
    # response (the stored authkey is encrypted binary) and answers HTTP 500. Both add and edit therefore
    # fall back to reading the saved server from the list, which leaves the authkey out.

    def add(self, name: str, url: str, authkey: str, remote_org_id: int | str, **fields: Any) -> dict[str, Any]:
        body = {"name": name, "url": url, "authkey": authkey, "remote_org_id": remote_org_id, **_clean(fields)}
        try:
            return _unwrap(self._client.call("addServer", body=body), "Server")
        except MISPAPIError as exc:
            if exc.status_code != 500:
                raise
            matches = [s for s in self.list() if s.get("name") == name and s.get("url") == url]
            if not matches:
                raise
            return max(matches, key=lambda s: int(s["id"]))

    def edit(self, server_id: int | str, **fields: Any) -> dict[str, Any]:
        try:
            return _unwrap(self._client.call("editServer", path_params={"serverId": server_id}, body=fields),
                           "Server")
        except MISPAPIError as exc:
            if exc.status_code != 500:
                raise
            saved = [s for s in self.list() if str(s["id"]) == str(server_id)]
            if not saved or any(str(saved[0].get(k)) != str(v) for k, v in fields.items() if k != "authkey"):
                raise
            return saved[0]

    def delete(self, server_id: int | str) -> Any:
        return self._client.call("deleteServer", path_params={"serverId": server_id})

    def pull(self, server_id: int | str, technique: str = "full") -> Any:
        return self._client.call("pullServer", path_params={"serverId": server_id, "pullTechnique": technique})

    def push(self, server_id: int | str, technique: str = "full") -> Any:
        return self._client.call("pushServer", path_params={"serverId": server_id, "pushTechnique": technique})

    def cache(self) -> Any:
        return self._client.call("cacheServer")


class Instance(_Resource):
    """This MISP instance: version, settings, workers and updates (tag: Servers)."""

    def version(self) -> dict[str, Any]:
        return self._client.call("getServerVersion")

    def uuid(self) -> Any:
        return self._client.call("getServerUuid")

    def pymisp_version(self) -> Any:
        return self._client.call("getPyMISPVersion")

    def settings(self) -> Any:
        return self._client.call("getServerSettings")

    def get_setting(self, name: str) -> Any:
        return self._client.call("getServerSetting", path_params={"settingName": name})

    def set_setting(self, name: str, value: Any, *, force: bool = False) -> Any:
        body = {"value": value, **({"force": True} if force else {})}
        return self._client.call("editServerSetting", path_params={"settingName": name}, body=body)

    def workers(self) -> Any:
        return self._client.call("getWorkers")

    def start_worker(self, worker_type: str) -> Any:
        return self._client.call("startWorker", path_params={"workerType": worker_type})

    def stop_worker(self, pid: int | str) -> Any:
        return self._client.call("stopWorker", path_params={"workerPid": pid})

    def restart_workers(self, *, dead_only: bool = False) -> Any:
        return self._client.call("restartDeadWorkers" if dead_only else "restartWorkers")

    def update(self) -> Any:
        return self._client.call("updateServer")

    def update_json(self) -> Any:
        """Update galaxies, taxonomies, object templates, noticelists and warninglists."""
        return self._client.call("updateServerJSON")


class Feeds(_Resource):
    """Feeds (tag: Feeds)."""

    def list(self) -> list[dict[str, Any]]:
        return _unwrap_list(self._client.call("getFeeds"), "Feed")

    def get(self, feed_id: int | str) -> dict[str, Any]:
        return _unwrap(self._client.call("getFeedById", path_params={"feedId": feed_id}), "Feed")

    def add(self, name: str, url: str, provider: str, *, source_format: str = "misp", **fields: Any) -> dict[str, Any]:
        body = {"name": name, "url": url, "provider": provider, "source_format": source_format, **_clean(fields)}
        return _unwrap(self._client.call("addFeed", body=body), "Feed")

    def edit(self, feed_id: int | str, **fields: Any) -> dict[str, Any]:
        return _unwrap(self._client.call("editFeed", path_params={"feedId": feed_id}, body=fields), "Feed")

    def enable(self, feed_id: int | str) -> Any:
        return self._client.call("enableFeed", path_params={"feedId": feed_id})

    def disable(self, feed_id: int | str) -> Any:
        return self._client.call("disableFeed", path_params={"feedId": feed_id})

    def fetch(self, feed_id: int | str | None = None) -> Any:
        """Fetch one feed, or all feeds when ``feed_id`` is None."""
        if feed_id is None:
            return self._client.call("fetchFromAllFeeds")
        return self._client.call("fetchFromFeed", path_params={"feedId": feed_id})

    def cache(self, scope: str = "all") -> Any:
        """Cache feeds; scope is 'all', 'freetext', 'misp' or a feed ID."""
        return self._client.call("cacheFeeds", path_params={"cacheFeedsScope": scope})
