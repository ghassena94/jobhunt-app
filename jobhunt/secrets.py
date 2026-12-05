"""Where the Git token of the CV workspace is kept (T90) — the `TokenStore` seam.

One token (the Overleaf Git authentication token), two places: the macOS Keychain (`KeychainTokens`, through
the `security` command line) or `~/.jobhunt/config.json`, 0600 (`FileTokens`). `default_tokens` prefers the
Keychain and falls back to the file when the Keychain is not there or refuses. The token is handed to
`security` on standard input, never as an argument (arguments are visible to every process of the Mac).
"""
from __future__ import annotations

import logging
import re
import shutil
import subprocess
from typing import Callable, Protocol

from .config import ConfigStore, Paths, remember_secret

log = logging.getLogger("jobhunt")

SERVICE = "JobHunt"
ACCOUNT = "cv-workspace-git-token"
# what can be written into one `security -i` line without quoting — every token Overleaf and GitHub issue fits
_PLAIN = re.compile(r"^[A-Za-z0-9_.~+/=-]{8,300}$")
TOKEN_SHAPE = re.compile(r"^[!-~]{8,300}$")          # printable, no space


class TokenStore(Protocol):
    def get(self) -> str | None: ...
    def set(self, token: str) -> str: ...            # → where it was put: "keychain" | "config"
    def delete(self) -> None: ...
    def where(self) -> str | None: ...               # "keychain" | "config" | None (no token)


def clean_token(token: str | None) -> str:
    """The token as pasted, or ValueError (which never repeats it)."""
    token = (token or "").strip()
    if not TOKEN_SHAPE.match(token):
        raise ValueError("that does not look like a Git token (one word of at least 8 signs — Overleaf's start with olp_)")
    return token


class FileTokens:
    """`git_token` (or another `field`) of ~/.jobhunt/config.json (0600, written atomically by ConfigStore)."""

    def __init__(self, config: ConfigStore, field: str = "git_token"):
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


class KeychainError(Exception):
    pass


class KeychainTokens:
    """A generic password of the login Keychain (service "JobHunt"). `get` → None when there is none;
    `set` raises KeychainError when the Keychain refuses or the token can not be written on one line."""

    def __init__(self, bin: str = "security", service: str = SERVICE, account: str = ACCOUNT,
                 runner: Callable = subprocess.run, timeout: int = 15):
        self.bin, self.service, self.account, self.runner, self.timeout = bin, service, account, runner, timeout

    def available(self) -> bool:
        return shutil.which(self.bin) is not None

    def _run(self, args: list[str], stdin: str | None = None) -> subprocess.CompletedProcess:
        try:
            return self.runner([self.bin, *args], input=stdin, capture_output=True, text=True, timeout=self.timeout,
                               **({} if stdin is not None else {"stdin": subprocess.DEVNULL}))
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise KeychainError(type(exc).__name__) from None

    def get(self) -> str | None:
        try:
            done = self._run(["find-generic-password", "-s", self.service, "-a", self.account, "-w"])
        except KeychainError:
            return None
        token = done.stdout.strip() if done.returncode == 0 else ""
        remember_secret(token)
        return token or None

    def set(self, token: str) -> str:
        remember_secret(token)
        if not _PLAIN.match(token):
            raise KeychainError("the token has signs the Keychain command can not take")
        done = self._run(["-i"], stdin=f"add-generic-password -U -s {self.service} -a {self.account} -w {token}\n")
        if done.returncode != 0 or self.get() != token:
            raise KeychainError("the Keychain did not keep the token")
        return "keychain"

    def delete(self) -> None:
        try:
            self._run(["delete-generic-password", "-s", self.service, "-a", self.account])
        except KeychainError:
            pass

    def where(self) -> str | None:
        return "keychain" if self.get() else None


class PreferKeychain:
    """The Keychain when it takes the token, else the file. A token is only ever in one of the two."""

    def __init__(self, keychain: KeychainTokens, file: FileTokens):
        self.keychain, self.file = keychain, file

    def get(self) -> str | None:
        return self.keychain.get() or self.file.get()

    def set(self, token: str) -> str:
        try:
            where = self.keychain.set(token)
        except KeychainError as exc:
            log.warning("Keychain not used for a secret (%s) — kept in config.json (0600) instead", exc)
            self.keychain.delete()
            return self.file.set(token)
        self.file.delete()
        return where

    def delete(self) -> None:
        self.keychain.delete()
        self.file.delete()

    def where(self) -> str | None:
        return self.keychain.where() or self.file.where()


def default_tokens(paths: Paths, config: ConfigStore) -> TokenStore:
    file = FileTokens(config)
    keychain = KeychainTokens(paths.security_bin)
    return PreferKeychain(keychain, file) if paths.keychain and keychain.available() else file


GMAIL_ACCOUNT = "gmail-app-password"


def gmail_passwords(paths: Paths, config: ConfigStore) -> TokenStore:
    """The Google app password of the job-alert mailbox (T191): the Keychain, else config.json (0600)."""
    file = FileTokens(config, "gmail_app_password")
    keychain = KeychainTokens(paths.security_bin, account=GMAIL_ACCOUNT)
    return PreferKeychain(keychain, file) if paths.keychain and keychain.available() else file
