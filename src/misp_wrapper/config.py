"""Persistent, profile-based configuration.

Non-secret settings live in a TOML file; API keys go to the OS credential store via ``keyring``
(Windows Credential Manager, macOS Keychain, Secret Service) unless stored with ``plaintext=True``.

Resolution order for a setting:
  * explicit profile (``--profile`` / ``profile=``): only that profile's values (environment ignored)
  * otherwise: environment variables (MISP_URL, MISP_API_KEY, ...), then the active profile
The active profile is ``$MISP_PROFILE`` or ``default_profile`` from the file (``"default"`` if unset).
"""

from __future__ import annotations

import os
import sys
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .exceptions import MISPConfigError

KEYRING_SERVICE = "misp-wrapper"
DEFAULT_PROFILE = "default"
SETTINGS = ("url", "api_key", "verify_ssl", "timeout")
ENV_VARS = {"url": "MISP_URL", "api_key": "MISP_API_KEY", "verify_ssl": "MISP_VERIFY_SSL", "timeout": "MISP_TIMEOUT"}
_TRUE = {"1", "true", "yes", "on"}
_FALSE = {"0", "false", "no", "off"}


def config_path() -> Path:
    if os.environ.get("MISP_CONFIG"):
        return Path(os.environ["MISP_CONFIG"])
    if sys.platform == "win32" and os.environ.get("APPDATA"):
        base = Path(os.environ["APPDATA"])
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    return base / "misp-wrapper" / "config.toml"


def parse_verify(value: Any) -> bool | str:
    """True/False, or a path to a CA bundle."""
    if isinstance(value, bool):
        return value
    text = str(value).strip()
    if text.lower() in _TRUE:
        return True
    if text.lower() in _FALSE:
        return False
    if not text:
        raise MISPConfigError("verify_ssl must be true, false or a CA bundle path")
    return text


def normalize(name: str, value: Any) -> Any:
    if name not in SETTINGS:
        raise MISPConfigError(f"unknown setting {name!r}; choose from: {', '.join(SETTINGS)}")
    if name == "verify_ssl":
        return parse_verify(value)
    if name == "timeout":
        try:
            timeout = float(value)
        except (TypeError, ValueError):
            raise MISPConfigError("timeout must be a number of seconds") from None
        if timeout <= 0:
            raise MISPConfigError("timeout must be positive")
        return timeout
    if name == "url":
        url = str(value).strip().rstrip("/")
        if not url.startswith(("http://", "https://")):
            raise MISPConfigError("url must start with http:// or https://")
        return url
    text = str(value).strip()
    if not text:
        raise MISPConfigError(f"{name} cannot be empty")
    return text


def _toml_value(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return repr(value)
    escaped = str(value).replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'


def _toml_key(key: str) -> str:
    return key if key.replace("-", "").replace("_", "").isalnum() else _toml_value(key)


@dataclass
class ResolvedConfig:
    profile: str
    url: str | None
    api_key: str | None
    verify_ssl: bool | str
    timeout: float | None


class Config:
    """Read/write access to the config file and the API keys in the credential store."""

    def __init__(self, path: Path | None = None):
        self.path = path or config_path()
        self.data: dict[str, Any] = {}
        if self.path.exists():
            try:
                self.data = tomllib.loads(self.path.read_text(encoding="utf-8"))
            except tomllib.TOMLDecodeError as exc:
                raise MISPConfigError(f"{self.path} is not valid TOML: {exc}") from None
        self.data.setdefault("profiles", {})

    # --- profiles ---------------------------------------------------------
    @property
    def profiles(self) -> dict[str, dict[str, Any]]:
        return self.data["profiles"]

    @property
    def default_profile(self) -> str:
        return self.data.get("default_profile", DEFAULT_PROFILE)

    def active_profile(self, explicit: str | None = None) -> str:
        return explicit or os.environ.get("MISP_PROFILE") or self.default_profile

    def use(self, profile: str) -> None:
        if profile not in self.profiles:
            raise MISPConfigError(f"no such profile: {profile}")
        self.data["default_profile"] = profile
        self.save()

    def delete_profile(self, profile: str) -> None:
        if profile not in self.profiles:
            raise MISPConfigError(f"no such profile: {profile}")
        self._delete_secret(profile)
        del self.profiles[profile]
        if self.data.get("default_profile") == profile:
            self.data.pop("default_profile")
        self.save()

    # --- settings ---------------------------------------------------------
    def set(self, profile: str, name: str, value: Any, *, plaintext: bool = False) -> None:
        value = normalize(name, value)
        section = self.profiles.setdefault(profile, {})
        if name == "api_key":
            section.pop("api_key", None)
            if plaintext:
                section["api_key"] = value
            else:
                self._set_secret(profile, value)
        else:
            section[name] = value
        self.save()

    def unset(self, profile: str, name: str) -> None:
        if name not in SETTINGS:
            raise MISPConfigError(f"unknown setting {name!r}; choose from: {', '.join(SETTINGS)}")
        section = self.profiles.get(profile, {})
        section.pop(name, None)
        if name == "api_key":
            self._delete_secret(profile)
        self.save()

    def get(self, profile: str, name: str) -> Any:
        if name not in SETTINGS:
            raise MISPConfigError(f"unknown setting {name!r}; choose from: {', '.join(SETTINGS)}")
        section = self.profiles.get(profile, {})
        if name == "api_key":
            return section.get("api_key") or self._get_secret(profile)
        return section.get(name)

    def api_key_location(self, profile: str) -> str | None:
        if self.profiles.get(profile, {}).get("api_key"):
            return "config file (plaintext)"
        if self._get_secret(profile):
            return "credential store"
        return None

    def resolve(self, profile: str | None = None) -> ResolvedConfig:
        name = self.active_profile(profile)
        if profile and profile not in self.profiles:
            raise MISPConfigError(f"no such profile: {profile} (create it with: misp config set url URL --profile {profile})")

        def pick(setting: str) -> Any:
            stored = self.get(name, setting)
            if profile:  # an explicit profile never mixes in environment values
                return stored
            env = os.environ.get(ENV_VARS[setting])
            return env if env else stored

        verify = pick("verify_ssl")
        timeout = pick("timeout")
        return ResolvedConfig(
            profile=name,
            url=pick("url"),
            api_key=pick("api_key"),
            verify_ssl=True if verify is None else parse_verify(verify),
            timeout=None if timeout is None else float(timeout),
        )

    def save(self) -> None:
        lines = []
        if "default_profile" in self.data:
            lines.append(f"default_profile = {_toml_value(self.data['default_profile'])}")
        for profile, section in self.profiles.items():
            lines += ["", f"[profiles.{_toml_key(profile)}]"]
            lines += [f"{key} = {_toml_value(value)}" for key, value in section.items()]
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text("\n".join(lines).lstrip() + "\n", encoding="utf-8")
        if os.name != "nt":
            self.path.chmod(0o600)

    # --- credential store -------------------------------------------------
    @staticmethod
    def _keyring():
        try:
            import keyring
            import keyring.errors
        except ImportError:  # pragma: no cover
            return None
        return keyring

    def _set_secret(self, profile: str, value: str) -> None:
        kr = self._keyring()
        try:
            if kr is None:
                raise RuntimeError("keyring is not installed")
            kr.set_password(KEYRING_SERVICE, profile, value)
        except Exception as exc:
            raise MISPConfigError(
                f"could not store the API key in the OS credential store ({exc}); "
                "use --plaintext to store it in the config file instead"
            ) from None

    def _get_secret(self, profile: str) -> str | None:
        kr = self._keyring()
        if kr is None:
            return None
        try:
            return kr.get_password(KEYRING_SERVICE, profile)
        except Exception:
            return None

    def _delete_secret(self, profile: str) -> None:
        kr = self._keyring()
        if kr is None:
            return
        try:
            kr.delete_password(KEYRING_SERVICE, profile)
        except Exception:
            pass


def mask(secret: str | None) -> str | None:
    if not secret:
        return None
    return f"{secret[:4]}…{secret[-4:]}" if len(secret) > 12 else "****"
