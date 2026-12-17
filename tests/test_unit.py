import json

import httpx
import pytest

from misp_wrapper import MISPAuthError, MISPClient, MISPConfigError, MISPForbiddenError, MISPOperationError, load_catalog
from misp_wrapper.cli import load_attributes, main


class Recorder:
    def __init__(self, responses=None):
        self.requests: list[httpx.Request] = []
        self.responses = list(responses or [])

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if self.responses:
            return self.responses.pop(0)
        return httpx.Response(200, json={})


def make_client(recorder: Recorder) -> MISPClient:
    return MISPClient("https://misp.test/", "secret-key", transport=httpx.MockTransport(recorder))


def test_catalog_covers_spec():
    catalog = load_catalog()
    assert len(catalog) == 208
    assert catalog.api_version == "3.0"
    assert catalog.get("addEvent").path == "/events/add"


def test_api_key_sent_in_authorization_header():
    rec = Recorder([httpx.Response(200, json={"Event": {"id": "1"}})])
    with make_client(rec) as client:
        client.events.get(1)
    request = rec.requests[0]
    assert request.headers["Authorization"] == "secret-key"
    assert request.headers["Accept"] == "application/json"
    assert str(request.url) == "https://misp.test/events/view/1"


def test_repr_does_not_leak_key():
    with make_client(Recorder()) as client:
        assert "secret-key" not in repr(client)


def test_missing_config(monkeypatch):
    monkeypatch.delenv("MISP_URL", raising=False)
    monkeypatch.delenv("MISP_API_KEY", raising=False)
    with pytest.raises(MISPConfigError):
        MISPClient.from_env()


def test_path_params_validated_and_quoted():
    op = load_catalog().get("tagEvent")
    assert op.render_path({"eventId": 5, "tagId": "a/b", "local": True}) == "/events/addTag/5/a%2Fb/local:1"
    with pytest.raises(MISPOperationError, match="missing"):
        op.render_path({"eventId": 5})
    with pytest.raises(MISPOperationError, match="unknown"):
        op.render_path({"eventId": 5, "tagId": 1, "local": 0, "extra": 1})


def test_unknown_operation():
    with make_client(Recorder()) as client, pytest.raises(MISPOperationError):
        client.call("doesNotExist")


def test_add_event_body_and_unwrap():
    rec = Recorder([httpx.Response(200, json={"Event": {"id": "7", "info": "x"}})])
    with make_client(rec) as client:
        event = client.events.add("x", distribution=0)
    assert event == {"id": "7", "info": "x"}
    assert rec.requests[0].method == "POST"
    assert json.loads(rec.requests[0].content) == {"info": "x", "distribution": 0}


def test_add_many_posts_list():
    rec = Recorder([httpx.Response(200, json={"Attribute": [{"id": "1"}, {"id": "2"}]})])
    with make_client(rec) as client:
        result = client.attributes.add_many(3, [{"type": "ip-dst", "value": "1.1.1.1", "comment": None},
                                                {"type": "domain", "value": "x.test"}])
    assert len(result) == 2
    assert str(rec.requests[0].url).endswith("/attributes/add/3")
    assert json.loads(rec.requests[0].content) == [{"type": "ip-dst", "value": "1.1.1.1"},
                                                   {"type": "domain", "value": "x.test"}]


def test_search_unwraps_response():
    rec = Recorder([httpx.Response(200, json={"response": {"Attribute": [{"value": "a"}]}}),
                    httpx.Response(200, json={"response": [{"Event": {"id": "1"}}]})])
    with make_client(rec) as client:
        assert client.attributes.search(value="a") == [{"value": "a"}]
        assert client.events.search(eventid=1) == [{"id": "1"}]
    assert json.loads(rec.requests[0].content) == {"returnFormat": "json", "value": "a"}


@pytest.mark.parametrize("status,exc", [(401, MISPAuthError), (403, MISPForbiddenError)])
def test_error_mapping(status, exc):
    rec = Recorder([httpx.Response(status, json={"name": "nope", "message": "Denied", "errors": {"value": ["bad"]}})])
    with make_client(rec) as client, pytest.raises(exc) as info:
        client.events.get(1)
    assert info.value.status_code == status
    assert "Denied" in str(info.value)


def test_misp_403_bad_key_is_auth_error():
    rec = Recorder([httpx.Response(403, json={"name": "Authentication failed. Please make sure you pass the API key",
                                              "message": "Authentication failed. Please make sure you pass the API key"})])
    with make_client(rec) as client, pytest.raises(MISPAuthError):
        client.events.get(1)


def test_load_attributes_formats(tmp_path):
    csv_file = tmp_path / "iocs.csv"
    csv_file.write_text("type,value,to_ids,comment\nip-dst,1.2.3.4,true,c2\ndomain,bad.test,false,\n")
    assert load_attributes(str(csv_file)) == [
        {"type": "ip-dst", "value": "1.2.3.4", "to_ids": True, "comment": "c2"},
        {"type": "domain", "value": "bad.test", "to_ids": False},
    ]
    txt = tmp_path / "hashes.txt"
    txt.write_text("# header\naaa\n\nbbb\n")
    assert load_attributes(str(txt), default_type="md5") == [{"value": "aaa", "type": "md5"},
                                                              {"value": "bbb", "type": "md5"}]
    js = tmp_path / "a.json"
    js.write_text(json.dumps({"Attribute": [{"type": "url", "value": "http://x.test"}]}))
    assert load_attributes(str(js)) == [{"type": "url", "value": "http://x.test"}]


def test_cli_ops_show(capsys):
    assert main(["ops", "show", "addAttribute"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["path"] == "/attributes/add/{eventId}"


def test_cli_ingest_dry_run(tmp_path, capsys):
    txt = tmp_path / "ips.txt"
    txt.write_text("1.1.1.1\n2.2.2.2\n")
    assert main(["attribute", "ingest", "5", str(txt), "--type", "ip-dst", "--dry-run"]) == 0
    assert json.loads(capsys.readouterr().out)["count"] == 2


def test_cli_missing_key(isolated, monkeypatch, capsys):
    monkeypatch.setenv("MISP_URL", "https://misp.test")
    assert main(["event", "get", "1"]) == 2
    assert "api_key" in capsys.readouterr().err


def test_cli_skill_show_and_install(tmp_path, capsys):
    from pathlib import Path

    assert main(["skill", "show"]) == 0
    skill_md = capsys.readouterr().out
    assert "name: misp-cli" in skill_md

    assert main(["skill", "show", "--reference"]) == 0
    ref_md = capsys.readouterr().out
    assert "# MISP CLI Command Reference" in ref_md

    assert main(["skill", "install", "--dir", str(tmp_path)]) == 0
    out = json.loads(capsys.readouterr().out)
    installed = Path(out["path"])
    assert (installed / "SKILL.md").read_text(encoding="utf-8") == skill_md
    assert (installed / "references" / "commands.md").read_text(encoding="utf-8") == ref_md

    # Refuses to overwrite without --force, succeeds with --force
    assert main(["skill", "install", "--dir", str(tmp_path)]) == 2
    assert "--force" in capsys.readouterr().err
    assert main(["skill", "install", "--dir", str(tmp_path), "--force"]) == 0


def test_bundled_skill_matches_repo_skill():
    from pathlib import Path

    repo_root = Path(__file__).resolve().parents[1]
    pkg_dir = repo_root / "src" / "misp_wrapper" / "_skill"
    skill_dir = repo_root / ".agents" / "skills" / "misp-cli"
    assert (pkg_dir / "skill.md").read_text(encoding="utf-8") == (skill_dir / "SKILL.md").read_text(encoding="utf-8")
    assert (pkg_dir / "commands.md").read_text(encoding="utf-8") == (
        skill_dir / "references" / "commands.md"
    ).read_text(encoding="utf-8")
