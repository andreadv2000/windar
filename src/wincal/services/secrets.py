"""Tokens live in Windows Credential Manager (via keyring), never in files."""

import contextlib
from typing import Protocol

import keyring
import keyring.errors

SERVICE = "WinCalendarWidget"
TODOIST_TOKEN = "todoist_token"  # noqa: S105 (key name, not a secret)
TODOIST_SIGN_IN = "todoist_sign_in"
GITHUB_TOKEN = "github_token"  # noqa: S105 (key name)
GITHUB_SIGN_IN = "github_sign_in"
CLAUDE_API_KEY = "claude_api_key"
GOOGLE_REFRESH_TOKEN = "google_refresh_token"  # noqa: S105 (key name)


class SecretStore(Protocol):
    def get(self, key: str) -> str | None: ...
    def set(self, key: str, value: str) -> None: ...
    def delete(self, key: str) -> None: ...


_PART = 1000
"""Credential Manager holds at most 1280 characters each; Microsoft's sign-ins can be longer."""
_PARTS = "windar-parts:"


class KeyringStore:
    def get(self, key: str) -> str | None:
        value: str | None = keyring.get_password(SERVICE, key)
        if value is None or not value.startswith(_PARTS):
            return value
        parts = [keyring.get_password(SERVICE, f"{key}#{n}") for n in range(int(value.removeprefix(_PARTS)))]
        return None if None in parts else "".join(p for p in parts if p)

    def set(self, key: str, value: str) -> None:
        old = self._count(key)
        if len(value) <= _PART:
            count = 0
            keyring.set_password(SERVICE, key, value)
        else:
            parts = [value[at : at + _PART] for at in range(0, len(value), _PART)]
            count = len(parts)
            for n, part in enumerate(parts):
                keyring.set_password(SERVICE, f"{key}#{n}", part)
            keyring.set_password(SERVICE, key, f"{_PARTS}{count}")
        for n in range(count, old):
            self._drop(f"{key}#{n}")

    def delete(self, key: str) -> None:
        for n in range(self._count(key)):
            self._drop(f"{key}#{n}")
        self._drop(key)

    @staticmethod
    def _count(key: str) -> int:
        value = keyring.get_password(SERVICE, key)
        return int(value.removeprefix(_PARTS)) if value and value.startswith(_PARTS) else 0

    @staticmethod
    def _drop(key: str) -> None:
        with contextlib.suppress(keyring.errors.PasswordDeleteError):  # already gone
            keyring.delete_password(SERVICE, key)


class MemoryStore:
    """For tests."""

    def __init__(self, initial: dict[str, str] | None = None) -> None:
        self.values = dict(initial or {})

    def get(self, key: str) -> str | None:
        return self.values.get(key)

    def set(self, key: str, value: str) -> None:
        self.values[key] = value

    def delete(self, key: str) -> None:
        self.values.pop(key, None)
