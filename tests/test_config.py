import io
import json
import os

import httpx
import pytest

from misp_wrapper import MISPClient, MISPConfigError
from misp_wrapper.cli import main
from misp_wrapper.config import Config, config_path

KEY = "A" * 36 + "WXYZ"


def stdin(monkeypatch, text):
    monkeypatch.setattr("sys.stdin", io.StringIO(text))


def test_set_and_resolve_default_profile(isolated, monkeypatch, capsys):
    assert main(["config", "set", "url", "https://misp.local/"]) == 0
    assert main(["config", "set", "verify_ssl", "false"]) == 0
    stdin(monkeypatch, KEY + "\n")
    assert main(["config", "set", "api_key"]) == 0
    assert KEY not in capsys.readouterr().err

    text = config_path().read_text()
    assert "https://misp.local" in text and KEY not in text
    assert isolated.store[("misp-wrapper", "default")] == KEY

    resolved = Config().resolve()
    assert (resolved.url, resolved.api_key, resolved.verify_ssl) == ("https://misp.local", KEY, False)


def test_api_key_never_accepted_as_argument(isolated, capsys):
    assert main(["config", "set", "api_key", KEY]) == 2
    assert "shell history" in capsys.readouterr().err
    assert not isolated.store


def test_plaintext_key(isolated, monkeypatch):
    stdin(monkeypatch, KEY + "\n")
    assert main(["config", "set", "api_key", "-", "--plaintext"]) == 0
    assert KEY in config_path().read_text()
    assert not isolated.store
    assert Config().api_key_location("default") == "config file (plaintext)"


def test_profiles_and_precedence(isolated, monkeypatch):
    cfg = Config()
    cfg.set("default", "url", "https://test.local")
    cfg.set("default", "api_key", "t" * 40)
    cfg.set("prod", "url", "https://prod.local")
    cfg.set("prod", "api_key", "p" * 40)

    monkeypatch.setenv("MISP_URL", "https://env.local")
    assert Config().resolve().url == "https://env.local"          # env beats active profile
    assert Config().resolve("prod").url == "https://prod.local"   # explicit profile ignores env
    assert Config().resolve("prod").api_key == "p" * 40
    monkeypatch.delenv("MISP_URL")

    monkeypatch.setenv("MISP_PROFILE", "prod")
    assert Config().resolve().url == "https://prod.local"
    monkeypatch.delenv("MISP_PROFILE")

    Config().use("prod")
    assert Config().resolve().profile == "prod"
    with pytest.raises(MISPConfigError):
        Config().resolve("missing")


def test_delete_profile_removes_secret(isolated):
    cfg = Config()
    cfg.set("prod", "url", "https://prod.local")
    cfg.set("prod", "api_key", "p" * 40)
    assert main(["config", "delete-profile", "prod", "--yes"]) == 0
    assert "prod" not in Config().profiles
    assert not isolated.store


def test_show_masks_key(isolated, capsys):
    Config().set("default", "url", "https://misp.local")
    Config().set("default", "api_key", KEY)
    capsys.readouterr()
    assert main(["config", "show"]) == 0
    out = capsys.readouterr().out
    assert KEY not in out
    assert json.loads(out)["profiles"]["default"]["api_key"] == "AAAA…WXYZ"


def test_invalid_values(isolated):
    cfg = Config()
    with pytest.raises(MISPConfigError):
        cfg.set("default", "url", "misp.local")
    with pytest.raises(MISPConfigError):
        cfg.set("default", "timeout", "-1")
    with pytest.raises(MISPConfigError):
        cfg.set("default", "colour", "x")


def test_from_config_builds_client(isolated):
    Config().set("default", "url", "https://misp.local")
    Config().set("default", "api_key", KEY)
    seen = []
    transport = httpx.MockTransport(lambda r: seen.append(r) or httpx.Response(200, json={"version": "3.0.0"}))
    with MISPClient.from_config(transport=transport) as client:
        assert client.instance.version()["version"] == "3.0.0"
    assert seen[0].headers["Authorization"] == KEY
    assert str(seen[0].url) == "https://misp.local/servers/getVersion"


def test_from_config_missing(isolated):
    with pytest.raises(MISPConfigError, match="config set url"):
        MISPClient.from_config()


def test_config_path_override(isolated):
    assert config_path() == type(config_path())(os.environ["MISP_CONFIG"])
