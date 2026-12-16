"""End-to-end tests against a live MISP. Run with: pytest -m integration

Requires MISP_URL and MISP_API_KEY (and MISP_VERIFY_SSL=false for the local self-signed stack).
"""

import json
import os
import uuid

import pytest

from misp_wrapper import MISPAuthError, MISPClient, MISPNotFoundError
from misp_wrapper.cli import main

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not (os.environ.get("MISP_URL") and os.environ.get("MISP_API_KEY")),
                       reason="MISP_URL / MISP_API_KEY not set"),
]


@pytest.fixture
def client():
    with MISPClient.from_env() as c:
        yield c


@pytest.fixture
def event(client):
    created = client.events.add(f"misp-wrapper test {uuid.uuid4()}", distribution=0, threat_level_id=4, analysis=0)
    yield created
    try:
        client.events.delete(created["id"])
    except MISPNotFoundError:
        pass


def test_bad_key_rejected(monkeypatch):
    monkeypatch.setenv("MISP_API_KEY", "x" * 40)
    with MISPClient.from_env() as bad, pytest.raises(MISPAuthError):
        bad.events.get(1)


def test_event_attribute_roundtrip(client, event):
    marker = uuid.uuid4().hex[:8]
    single = client.attributes.add(event["id"], "domain", f"{marker}.example.test", category="Network activity",
                                   to_ids=False, comment="single")
    assert single["value"] == f"{marker}.example.test"

    bulk = client.attributes.add_many(event["id"], [
        {"type": "ip-dst", "value": "192.0.2.10", "to_ids": False},
        {"type": "url", "value": f"https://{marker}.example.test/x"},
    ])
    assert len(bulk) == 2

    fetched = client.events.get(event["id"])
    values = {a["value"] for a in fetched["Attribute"]}
    assert {f"{marker}.example.test", "192.0.2.10", f"https://{marker}.example.test/x"} <= values

    found = client.attributes.search(eventid=event["id"], type="ip-dst")
    assert [a["value"] for a in found] == ["192.0.2.10"]
    assert client.attributes.get(single["id"])["comment"] == "single"


def test_cli_roundtrip(tmp_path, capsys):
    assert main(["event", "create", "--info", f"cli test {uuid.uuid4()}", "--distribution", "0"]) == 0
    event_id = json.loads(capsys.readouterr().out)["id"]
    try:
        iocs = tmp_path / "iocs.csv"
        iocs.write_text("type,value,to_ids\nip-dst,198.51.100.7,false\nsha256," + "a" * 64 + ",true\n")
        assert main(["attribute", "ingest", event_id, str(iocs)]) == 0
        assert json.loads(capsys.readouterr().out)["added"] == 2

        assert main(["api", "getEventById", "-p", f"eventId={event_id}"]) == 0
        attrs = json.loads(capsys.readouterr().out)["Event"]["Attribute"]
        assert {a["value"] for a in attrs} == {"198.51.100.7", "a" * 64}
    finally:
        main(["event", "delete", event_id, "--yes"])
        capsys.readouterr()
