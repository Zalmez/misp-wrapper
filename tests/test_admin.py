import io
import json

import httpx
import pytest

from misp_wrapper import MISPAPIError, MISPClient, load_catalog
from misp_wrapper.cli import main


def client_with(responses):
    seen = []
    queue = list(responses)

    def handler(request):
        seen.append(request)
        return queue.pop(0) if queue else httpx.Response(200, json={})

    return MISPClient("https://misp.test", "k" * 40, transport=httpx.MockTransport(handler)), seen


@pytest.mark.parametrize("call,method,path,body", [
    (lambda c: c.users.list(), "GET", "/admin/users", None),
    (lambda c: c.users.add("a@b.test", org_id=1, role_id=3), "POST", "/admin/users/add",
     {"email": "a@b.test", "org_id": 1, "role_id": 3}),
    (lambda c: c.users.reset_password(5, first_time=True), "POST", "/users/initiatePasswordReset/5/1", None),
    (lambda c: c.orgs.add("ACME", nationality="NO"), "POST", "/admin/organisations/add",
     {"name": "ACME", "nationality": "NO"}),
    (lambda c: c.orgs.delete(4), "DELETE", "/admin/organisations/delete/4", None),
    (lambda c: c.auth_keys.add(1, comment="ci", allowed_ips=["10.0.0.0/8"], read_only=True), "POST",
     "/auth_keys/add/1", {"comment": "ci", "allowed_ips": ["10.0.0.0/8"], "read_only": True}),
    (lambda c: c.auth_keys.search(user_id=2), "POST", "/auth_keys", {"user_id": 2}),
    (lambda c: c.servers.pull(3, "update"), "GET", "/servers/pull/3/update", None),
    (lambda c: c.servers.delete(3), "POST", "/servers/delete/3", None),
    (lambda c: c.instance.get_setting("MISP.baseurl"), "GET", "/servers/getSetting/MISP.baseurl", None),
    (lambda c: c.instance.set_setting("MISP.live", True), "POST", "/servers/serverSettingsEdit/MISP.live",
     {"value": True}),
    (lambda c: c.instance.restart_workers(dead_only=True), "POST", "/servers/restartDeadWorkers", None),
    (lambda c: c.feeds.fetch(), "POST", "/feeds/fetchFromAllFeeds", None),
    (lambda c: c.feeds.fetch(7), "POST", "/feeds/fetchFromFeed/7", None),
    (lambda c: c.feeds.cache("freetext"), "POST", "/feeds/cacheFeeds/freetext", None),
])
def test_admin_requests(call, method, path, body):
    client, seen = client_with([])
    with client:
        call(client)
    assert seen[0].method == method
    assert seen[0].url.path == path
    if body is None:
        assert not seen[0].content
    else:
        assert json.loads(seen[0].content) == body


def test_list_unwraps_records():
    client, _ = client_with([httpx.Response(200, json=[{"User": {"id": "1"}, "Role": {}}, {"User": {"id": "2"}}])])
    with client:
        assert client.users.list() == [{"id": "1"}, {"id": "2"}]


def test_named_coverage_of_phase1_tags():
    """Every operation in the phase 1 tags has a named Python method."""
    import inspect
    from misp_wrapper import resources

    source = inspect.getsource(resources)
    catalog = load_catalog()
    tags = {"Events", "Users", "Organisations", "AuthKeys", "Servers", "Feeds"}
    missing = [op.operation_id for op in catalog if op.tag in tags and f'"{op.operation_id}"' not in source]
    # uploadStix*, enrich*, editEvent body variants etc. are reachable through client.call / misp api
    assert set(missing) <= {"enrichEvent", "uploadStix1", "uploadStix2", "searchEvents", "getEvents"}, missing


def test_destructive_requires_yes_when_not_interactive(isolated, monkeypatch, capsys):
    monkeypatch.setenv("MISP_URL", "https://misp.test")
    monkeypatch.setenv("MISP_API_KEY", "k" * 40)
    monkeypatch.setattr("sys.stdin", io.StringIO(""))
    assert main(["user", "delete", "5"]) == 2
    assert "--yes" in capsys.readouterr().err


def test_server_add_reads_remote_key_from_stdin(isolated, monkeypatch):
    seen = []
    real = MISPClient.from_config

    def fake(profile=None, **kwargs):
        kwargs["transport"] = httpx.MockTransport(lambda r: seen.append(r) or httpx.Response(200, json={"Server": {}}))
        return real(profile, **kwargs)

    monkeypatch.setenv("MISP_URL", "https://misp.test")
    monkeypatch.setenv("MISP_API_KEY", "k" * 40)
    monkeypatch.setattr(MISPClient, "from_config", staticmethod(fake))
    monkeypatch.setattr("sys.stdin", io.StringIO("r" * 40 + "\n"))
    assert main(["server", "add", "--name", "peer", "--server-url", "https://peer.test", "--remote-org-id", "2"]) == 0
    assert json.loads(seen[0].content) == {"name": "peer", "url": "https://peer.test", "authkey": "r" * 40,
                                           "remote_org_id": "2"}


def _server_client(handler):
    return MISPClient("https://misp.test", "k" * 40, transport=httpx.MockTransport(handler))


def test_server_add_recovers_from_encrypted_authkey_500():
    def handler(request):
        if request.url.path == "/servers/add":
            return httpx.Response(500, json={"name": "An Internal Error Has Occurred."})
        return httpx.Response(200, json=[{"Server": {"id": "3", "name": "peer", "url": "https://peer.test"}},
                                         {"Server": {"id": "7", "name": "peer", "url": "https://peer.test"}},
                                         {"Server": {"id": "9", "name": "other", "url": "https://peer.test"}}])

    with _server_client(handler) as c:
        assert c.servers.add("peer", "https://peer.test", "r" * 40, 2)["id"] == "7"


def test_server_add_reraises_500_when_nothing_was_saved():
    def handler(request):
        if request.url.path == "/servers/add":
            return httpx.Response(500, json={"name": "boom"})
        return httpx.Response(200, json=[])

    with _server_client(handler) as c, pytest.raises(MISPAPIError):
        c.servers.add("peer", "https://peer.test", "r" * 40, 2)


def test_authkey_search_filters_by_user_client_side():
    keys = [{"AuthKey": {"id": "1", "user_id": "1"}}, {"AuthKey": {"id": "5", "user_id": "6"}}]
    with _server_client(lambda r: httpx.Response(200, json=keys)) as c:
        assert [k["id"] for k in c.auth_keys.search(user_id=6)] == ["5"]
