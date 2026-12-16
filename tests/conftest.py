import keyring
import pytest
from keyring.backend import KeyringBackend
from keyring.errors import PasswordDeleteError


class MemoryKeyring(KeyringBackend):
    priority = 1

    def __init__(self):
        super().__init__()
        self.store: dict[tuple[str, str], str] = {}

    def get_password(self, service, username):
        return self.store.get((service, username))

    def set_password(self, service, username, password):
        self.store[(service, username)] = password

    def delete_password(self, service, username):
        if self.store.pop((service, username), None) is None:
            raise PasswordDeleteError(username)


@pytest.fixture
def isolated(tmp_path, monkeypatch):
    """Point config at a temp file, clear MISP_* env vars and use an in-memory keyring."""
    for var in ("MISP_URL", "MISP_API_KEY", "MISP_VERIFY_SSL", "MISP_TIMEOUT", "MISP_PROFILE"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("MISP_CONFIG", str(tmp_path / "config.toml"))
    previous = keyring.get_keyring()
    backend = MemoryKeyring()
    keyring.set_keyring(backend)
    yield backend
    keyring.set_keyring(previous)
