"""Phase 1 (instance management) tests against a live MISP. Run with: pytest -m integration

Requires MISP_URL and MISP_API_KEY of a site admin (MISP_VERIFY_SSL=false for self-signed certificates).
Everything created here is throwaway and removed again; sync servers point at an unreachable
remote, so pull/push are not exercised.
"""

import json
import os
import uuid

import pytest

from misp_wrapper import MISPAPIError, MISPAuthError, MISPClient, MISPNotFoundError
from misp_wrapper.cli import main
from misp_wrapper.client import _verify_from_env

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not (os.environ.get("MISP_URL") and os.environ.get("MISP_API_KEY")),
                       reason="MISP_URL / MISP_API_KEY not set"),
]

USER_ROLE_ID = 3  # the built-in "User" role


def _marker() -> str:
    return uuid.uuid4().hex[:10]


def _quietly(fn, *args):
    try:
        fn(*args)
    except (MISPNotFoundError, MISPAPIError):
        pass


@pytest.fixture
def client():
    with MISPClient.from_env() as c:
        yield c


@pytest.fixture
def org(client):
    created = client.orgs.add(f"mw-test-org-{_marker()}", description="misp-wrapper integration test", local=True)
    yield created
    _quietly(client.orgs.delete, created["id"])


@pytest.fixture
def user(client, org):
    created = client.users.add(f"mw-{_marker()}@example.test", org_id=org["id"], role_id=USER_ROLE_ID)
    yield created
    _quietly(client.users.delete, created["id"])


@pytest.fixture
def feed(client):
    created = client.feeds.add(f"mw-test-feed-{_marker()}", "https://feed.example.test/misp", "misp-wrapper test",
                               enabled=False)
    yield created
    # The spec has no deleteFeed operation; MISP still serves /feeds/delete/{id}.
    _quietly(client.request, "POST", f"/feeds/delete/{created['id']}")


# --- instance -----------------------------------------------------------------------------------

def test_instance_info(client):
    version = client.instance.version()
    assert version["version"]
    assert version.get("perm_site_admin") in (True, None)

    instance_uuid = client.instance.uuid()
    value = instance_uuid.get("uuid") if isinstance(instance_uuid, dict) else instance_uuid
    uuid.UUID(str(value))

    baseurl = client.instance.get_setting("MISP.baseurl")
    assert baseurl["name"] == "MISP.baseurl"
    assert baseurl["value"].startswith("https://")


def test_instance_set_setting_roundtrip(client):
    name = "MISP.welcome_text_top"
    original = client.instance.get_setting(name).get("value") or ""
    text = f"misp-wrapper {_marker()}"
    try:
        client.instance.set_setting(name, text)
        assert client.instance.get_setting(name)["value"] == text
    finally:
        # MISP refuses an empty value unless forced.
        client.instance.set_setting(name, original, force=not original)


def test_instance_workers(client):
    workers = client.instance.workers()
    assert isinstance(workers, dict) and workers


# --- organisations ------------------------------------------------------------------------------

def test_org_crud(client, org):
    assert org["name"].startswith("mw-test-org-")
    assert client.orgs.get(org["id"])["name"] == org["name"]
    assert org["id"] in {o["id"] for o in client.orgs.list()}

    edited = client.orgs.edit(org["id"], description="edited")
    assert edited["description"] == "edited"
    assert client.orgs.get(org["id"])["description"] == "edited"

    client.orgs.delete(org["id"])
    with pytest.raises(MISPNotFoundError):
        client.orgs.get(org["id"])


# --- users --------------------------------------------------------------------------------------

def test_user_crud(client, org, user):
    assert user["org_id"] == org["id"]
    assert str(user["role_id"]) == str(USER_ROLE_ID)
    assert client.users.get(user["id"])["email"] == user["email"]
    assert user["id"] in {u["id"] for u in client.users.list()}

    edited = client.users.edit(user["id"], disabled=True)
    assert edited["disabled"] in (True, 1, "1")

    client.users.delete(user["id"])
    with pytest.raises(MISPNotFoundError):
        client.users.get(user["id"])


# --- API keys -----------------------------------------------------------------------------------

def test_auth_key_lifecycle(client, user):
    created = client.auth_keys.add(user["id"], comment="mw test", allowed_ips=["127.0.0.1"], read_only=True)
    try:
        raw = created["authkey_raw"]
        assert len(raw) == 40
        assert str(created["read_only"]) in ("True", "true", "1")
        assert created["authkey_start"] == raw[:4] and created["authkey_end"] == raw[-4:]

        fetched = client.auth_keys.get(created["id"])
        assert fetched["comment"] == "mw test"
        assert "authkey_raw" not in fetched
        assert created["id"] in {k["id"] for k in client.auth_keys.search(user_id=user["id"])}
        assert created["id"] in {k["id"] for k in client.auth_keys.list()}

        assert client.auth_keys.edit(created["id"], comment="edited")["comment"] == "edited"
    finally:
        client.auth_keys.delete(created["id"])
    with pytest.raises(MISPNotFoundError):
        client.auth_keys.get(created["id"])


def test_new_key_authenticates_until_deleted(client, user):
    verify = _verify_from_env(os.environ.get("MISP_VERIFY_SSL"))
    created = client.auth_keys.add(user["id"], comment="mw login test")
    try:
        with MISPClient(client.url, created["authkey_raw"], verify=verify) as other:
            assert other.instance.version()["version"]
    finally:
        client.auth_keys.delete(created["id"])
    with MISPClient(client.url, created["authkey_raw"], verify=verify) as revoked, pytest.raises(MISPAuthError):
        revoked.instance.version()


# --- feeds --------------------------------------------------------------------------------------

def test_feed_lifecycle(client, feed):
    assert feed["name"].startswith("mw-test-feed-")
    assert client.feeds.get(feed["id"])["url"] == "https://feed.example.test/misp"
    assert feed["id"] in {f["id"] for f in client.feeds.list()}

    client.feeds.enable(feed["id"])
    assert client.feeds.get(feed["id"])["enabled"] in (True, 1, "1")
    client.feeds.disable(feed["id"])
    assert client.feeds.get(feed["id"])["enabled"] in (False, 0, "0")

    client.feeds.edit(feed["id"], provider="edited provider")
    assert client.feeds.get(feed["id"])["provider"] == "edited provider"


# --- sync servers (no remote: add/list/edit/delete only) ----------------------------------------

def test_server_lifecycle(client, org):
    name = f"mw-test-server-{_marker()}"
    created = client.servers.add(name, "https://peer.example.test", "r" * 40, org["id"], push=False, pull=False)
    try:
        assert created["name"] == name
        assert created["id"] in {s["id"] for s in client.servers.list()}
        assert client.servers.edit(created["id"], name=f"{name}-edited")["name"] == f"{name}-edited"
    finally:
        client.servers.delete(created["id"])
    assert created["id"] not in {s["id"] for s in client.servers.list()}


# --- CLI ----------------------------------------------------------------------------------------

def _run(args, capsys):
    assert main(args) == 0, capsys.readouterr().err
    return json.loads(capsys.readouterr().out)


def test_cli_org_user_authkey(capsys):
    org = _run(["org", "add", "--name", f"mw-cli-org-{_marker()}"], capsys)
    user = None
    try:
        user = _run(["user", "add", "--email", f"mw-cli-{_marker()}@example.test", "--org-id", org["id"],
                     "--role-id", str(USER_ROLE_ID)], capsys)
        key = _run(["authkey", "add", user["id"], "--comment", "cli", "--read-only"], capsys)
        assert len(key["authkey_raw"]) == 40
        listed = _run(["authkey", "list", "--user-id", user["id"]], capsys)
        # MISP 3.0 also gives every new user an auto-generated key.
        assert key["id"] in {k["id"] for k in listed}
        assert {k["user_id"] for k in listed} == {user["id"]}
        assert main(["authkey", "delete", key["id"], "--yes"]) == 0
        capsys.readouterr()
    finally:
        if user:
            main(["user", "delete", user["id"], "--yes"])
        main(["org", "delete", org["id"], "--yes"])
        capsys.readouterr()


def test_cli_instance_version(capsys):
    assert _run(["instance", "version"], capsys)["version"]


def test_cli_destructive_without_yes_is_refused(monkeypatch, capsys):
    import io
    monkeypatch.setattr("sys.stdin", io.StringIO(""))
    assert main(["org", "delete", "999999"]) == 2
    assert "--yes" in capsys.readouterr().err
