"""Where a secret of the app is kept — the `TokenStore` seam. Today: the Google app password of the job-alert mailbox.

One place: `data/settings/config.json`, 0600 in a 0700 folder (`FileTokens`), the same on every system the Docker
container runs on. (An older version kept it in the macOS Keychain; `python -m jobhunt migrate` copies it over once.)
"""
from __future__ import annotations

from typing import Protocol

from .config import ConfigStore, remember_secret


class TokenStore(Protocol):
    def get(self) -> str | None: ...
    def set(self, token: str) -> str: ...            # → where it was put: "config"
    def delete(self) -> None: ...
    def where(self) -> str | None: ...               # "config" | None (no token)


class FileTokens:
    """`field` of data/settings/config.json (0600, written atomically by ConfigStore)."""

    def __init__(self, config: ConfigStore, field: str):
        self.config, self.field = config, field

    def get(self) -> str | None:
        token = getattr(self.config.load(), self.field)
        remember_secret(token)
        return token

    def set(self, token: str) -> str:
        remember_secret(token)
        self.config.update(**{self.field: token})
        return "config"

    def delete(self) -> None:
        if getattr(self.config.load(), self.field):
            self.config.update(**{self.field: None})

    def where(self) -> str | None:
        return "config" if getattr(self.config.load(), self.field) else None


def gmail_passwords(config: ConfigStore) -> TokenStore:
    """The Google app password of the job-alert mailbox, in config.json (0600)."""
    return FileTokens(config, "gmail_app_password")
