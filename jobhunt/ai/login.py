"""Log in to a subscription's command line from the app (#51): no terminal needed.

Claude: `claude auth login` prints a sign-in link, then reads the code the sign-in page shows from stdin.
Codex: `codex login --device-auth` prints a link and a one-time code, and waits until it is entered there.
The app runs the command, shows the link (and Codex's code), passes Claude's code on and reports the end.
It never stores or logs the code: the CLI keeps the login in its own folder (in data/, in Docker).

Checked against Claude Code 2.1.357 and Codex 0.180.0 on 23 Dec 2026.
"""
from __future__ import annotations

import os
import re
import subprocess
import threading
import time
from typing import Any, Callable

from ..config import redact

TTL_S = 15 * 60                           # Codex's device code expires after 15 minutes; Claude's link is not kept longer
WAIT_LINK_S = 20                          # how long "Log in" waits for the link
WAIT_END_S = 30                           # how long sending the code waits for the CLI's answer
STRIPPED_ENV = ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "OPENAI_API_KEY", "CODEX_API_KEY")
NAMES = {"claude_cli": "Claude", "codex_cli": "Codex"}

_ESCAPES = re.compile(r"\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)|\x1b\[[0-9;?]*[A-Za-z]")   # OSC 8 links, colours
_URL = re.compile(r"https://[^\s<>\"']+")
_DEVICE_CODE = re.compile(r"\b[A-Z0-9]{4}-[A-Z0-9]{4,6}\b")
_PROMPT = re.compile(r"^.*\bif prompted\s*>\s*")                     # Claude's "Paste code here if prompted > "


def plain(text: str) -> str:
    """The CLI's output without terminal escapes (an OSC 8 link keeps its visible text)."""
    return _ESCAPES.sub("", text)


def argv_for(provider: str, bin: str) -> list[str]:
    if provider == "claude_cli":
        return [bin, "auth", "login", "--claudeai"]
    if provider == "codex_cli":
        return [bin, "login", "--device-auth"]
    raise ValueError(f"No login for {provider}")


class CliLogin:
    """One login run. States: starting → waiting (link shown) → checking (code sent) → done | failed | cancelled."""

    def __init__(self, provider: str, argv: list[str], *, popen: Callable[..., Any] = subprocess.Popen,
                 ttl: float = TTL_S):
        self.provider = provider
        self.state, self.message, self.url, self.device_code = "starting", "", None, None
        self._out = ""
        self._changed = threading.Condition()
        env = {k: v for k, v in os.environ.items() if k not in STRIPPED_ENV}
        try:
            self.proc = popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                              env=env, bufsize=0)
        except (FileNotFoundError, OSError) as exc:
            self.proc = None
            self._end("failed", f"The {NAMES[provider]} command line could not be started ({type(exc).__name__}).")
            return
        threading.Thread(target=self._read, daemon=True).start()
        timer = threading.Timer(ttl, self.cancel, ["The login took too long and was stopped. Press Log in to start again."])
        timer.daemon = True
        timer.start()

    @property
    def needs_code(self) -> bool:
        return self.provider == "claude_cli"

    def _read(self) -> None:
        fd = self.proc.stdout.fileno()
        while True:
            try:
                chunk = os.read(fd, 4096)
            except OSError:
                chunk = b""
            if not chunk:
                break
            with self._changed:
                self._out += chunk.decode("utf-8", "replace")
                self._parse()
                self._changed.notify_all()
        code = self.proc.wait()
        with self._changed:
            if self.state not in ("cancelled", "failed"):
                if code == 0:
                    self._end("done", f"Logged in to {NAMES[self.provider]}. Press Test connection to check it.")
                else:
                    self._end("failed", self._failure())
            self._changed.notify_all()

    def _parse(self) -> None:
        text = plain(self._out)
        if self.url is None and (m := _URL.search(text)):
            self.url = m.group(0).rstrip(".,)")
        if self.provider == "codex_cli" and self.device_code is None:
            after = text[text.find(self.url) + len(self.url):] if self.url else ""
            if m := _DEVICE_CODE.search(after):
                self.device_code = m.group(0)
        ready = self.url is not None and (self.provider != "codex_cli" or self.device_code is not None)
        if self.state == "starting" and ready:
            self.state = "waiting"

    def _failure(self) -> str:
        lines = [_PROMPT.sub("", line).strip() for line in plain(self._out).splitlines()]
        lines = [line for line in lines if line]
        detail = redact(lines[-1])[:300] if lines else ""
        return f"The login did not go through{': ' + detail if detail else '.'} Press Log in to try again."

    def _end(self, state: str, message: str) -> None:
        self.state, self.message = state, message

    def wait(self, until: Callable[[], bool], timeout: float) -> None:
        end = time.monotonic() + timeout
        with self._changed:
            while not until() and self.state not in ("done", "failed", "cancelled"):
                left = end - time.monotonic()
                if left <= 0:
                    break
                self._changed.wait(min(left, 0.5))

    def send_code(self, code: str) -> None:
        """Claude's code from the sign-in page, to the CLI's stdin. Never logged or kept."""
        code = code.strip()
        if not self.needs_code or self.state != "waiting":
            raise ValueError("This login is not waiting for a code.")
        if not code or len(code) > 2000 or any(c in code for c in "\r\n\x00"):
            raise ValueError("Paste the code the sign-in page shows: one line.")
        with self._changed:
            self.state = "checking"
        try:
            self.proc.stdin.write(code.encode() + b"\n")
            self.proc.stdin.flush()
        except (BrokenPipeError, OSError):
            pass                                     # the reader sees the exit and reports it

    def cancel(self, message: str = "Login cancelled.") -> None:
        with self._changed:
            if self.state in ("done", "failed", "cancelled"):
                return
            self._end("cancelled", message)
            self._changed.notify_all()
        if self.proc is not None and self.proc.poll() is None:
            self.proc.kill()

    def view(self) -> dict[str, Any]:
        return {"provider": self.provider, "state": self.state, "url": self.url, "device_code": self.device_code,
                "needs_code": self.needs_code, "message": self.message}


class Logins:
    """At most one login per provider: a new one stops the old."""

    def __init__(self, bins: Callable[[], dict[str, str]], **options: Any):
        self.bins, self.options = bins, options
        self._runs: dict[str, CliLogin] = {}
        self._lock = threading.Lock()

    def start(self, provider: str) -> CliLogin:
        argv = argv_for(provider, self.bins()[provider])
        with self._lock:
            if (old := self._runs.get(provider)) is not None:
                old.cancel("A new login was started.")
            run = self._runs[provider] = CliLogin(provider, argv, **self.options)
        run.wait(lambda: run.state != "starting", WAIT_LINK_S)
        if run.state == "starting":
            run.cancel(f"The {NAMES[provider]} command line did not show a sign-in link. Try again, or log in "
                       "in a terminal (see the setup guide).")
        return run

    def get(self, provider: str) -> CliLogin | None:
        return self._runs.get(provider)

    def send_code(self, provider: str, code: str) -> CliLogin:
        run = self._runs.get(provider)
        if run is None:
            raise ValueError("No login is running. Press Log in first.")
        run.send_code(code)
        run.wait(lambda: False, WAIT_END_S)
        return run

    def cancel(self, provider: str) -> None:
        if (run := self._runs.get(provider)) is not None:
            run.cancel()

    def stop_all(self) -> None:
        for run in list(self._runs.values()):
            run.cancel()
