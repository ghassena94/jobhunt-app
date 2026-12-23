"""CodexCliProvider — "Use my ChatGPT subscription": structured output through OpenAI's Codex CLI.

The app never sees credentials: it runs `codex exec` (non-interactive) with the user's own ChatGPT login
(`codex login --device-auth`, in the container). The call reads the prompt from stdin, answers in the request's JSON schema
(`--output-schema`), runs in an empty working directory with a read-only sandbox, no approvals, no shell
tool, no web search, no user config (so no MCP servers of the user's), no saved session, and an environment
without OpenAI or Anthropic API keys (so the subscription is used, not a stray key).

Flags checked against the openai/codex source (codex-rs/exec/src/cli.rs, exec_events.rs,
protocol/src/error.rs, cli/src/login.rs) and developers.openai.com/codex on 23 Dec 2026.
"""
from __future__ import annotations

import errno
import json
import os
import re
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Callable

from ..config import redact
from . import (AIAuthError, AIInvalidOutput, AIRateLimited, AIRefused, AIRequest, AIResult, AITimeout,
               AITruncated, AIUnavailable, ProviderStatus)

TIMEOUT_S = 300
# No API key of either vendor reaches the child: the subscription login is used, and nothing else leaks to it
STRIPPED_ENV = ("OPENAI_API_KEY", "CODEX_API_KEY", "ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN")
# Codex's `model_reasoning_effort` levels depend on the model and plan: the app asks for at most `high`.
EFFORT = {"low": "low", "medium": "medium", "high": "high", "xhigh": "high", "max": "high"}
LOGIN_HELP = ("Codex is not logged in to your ChatGPT account. In Settings → AI connection press “Log in to ChatGPT "
              "(Codex)” (or in a terminal in the JobHunt folder run `docker compose exec jobhunt codex login "
              "--device-auth`), and try again.")
NOT_FOUND = "Codex CLI not found — install the Codex CLI (or set JOBHUNT_CODEX_BIN), then try again."
# Only Codex's own auth texts (exec/src/lib.rs, login/src/auth/manager.rs) and an HTTP 401 *status* ("unexpected
# status 401 Unauthorized: …", protocol/src/error.rs) — not a "401" in a request id or "login" in other text.
_LOGIN = re.compile(r"\bnot logged in\b|\bstatus:? 401\b|\b401 unauthorized\b|"
                    r"access token could not be refreshed|please (log out and )?sign in again", re.IGNORECASE)
_NOT_IN_PLAN = re.compile(r"upgrade to plus", re.IGNORECASE)
_RATE = re.compile(r"usage limit|rate.?limit|too many requests|\b429\b|quota exceeded", re.IGNORECASE)
# Not seen in a real run yet: how Codex words a refusal or a cut-off answer is a guess ("connection refused" is not one).
_REFUSED = re.compile(r"refusal|model refused|declined to|reason: content_filter", re.IGNORECASE)
# A cut-off answer; a prompt too big for the context window is not one (it stays a plain failure with its text).
_TRUNCATED = re.compile(r"max_output_tokens|incomplete response returned|truncat", re.IGNORECASE)
# Linux caps one argv element at 128 KiB (MAX_ARG_STRLEN, with its NUL); the system prompt is one element.
MAX_ARG_BYTES = 128 * 1024 - 1
TOO_LONG = ("The instructions for this request are too long for the Codex CLI (over 128 KB in one argument). "
            "Shorten the CV bank or the job text, or use another AI connection.")


class CodexCliProvider:
    name = "codex_cli"

    def __init__(self, bin: str, model: str, runner: Callable[..., Any] = subprocess.run,
                 timeout: float = TIMEOUT_S):
        self.bin, self.model, self.runner, self.timeout = bin, model, runner, timeout

    def _env(self) -> dict[str, str]:
        return {k: v for k, v in os.environ.items() if k not in STRIPPED_ENV}

    def argv(self, req: AIRequest, schema_file: str) -> list[str]:
        def config(key: str, value: Any) -> list[str]:
            return ["-c", f"{key}={toml_value(value)}"]
        args = [self.bin, "exec", "--json", "--output-schema", schema_file, "--model", self.model,
                "--sandbox", "read-only", "--skip-git-repo-check", "--ephemeral", "--ignore-user-config",
                "--ignore-rules", "--color", "never",
                *config("approval_policy", "never"), *config("web_search", "disabled"),
                *config("features.shell_tool", False), *config("project_doc_max_bytes", 0),
                *config("developer_instructions", req.system)]
        if req.effort in EFFORT:
            args += config("model_reasoning_effort", EFFORT[req.effort])
        return args + ["-"]                           # "-": the prompt is read from stdin, never put in argv

    def check(self) -> ProviderStatus:
        """`codex --version` — no model call, no login check."""
        try:
            proc = self.runner([self.bin, "--version"], capture_output=True, text=True, timeout=15,
                               stdin=subprocess.DEVNULL, env=self._env())
        except FileNotFoundError:
            return ProviderStatus(False, "Codex CLI not found")
        except (subprocess.TimeoutExpired, OSError) as exc:
            return ProviderStatus(False, f"Codex CLI did not start ({type(exc).__name__})")
        if proc.returncode != 0:
            return ProviderStatus(False, "Codex CLI did not report its version")
        return ProviderStatus(True, f"Codex CLI {self.version(proc.stdout)} · {self.model}")

    @staticmethod
    def version(output: str) -> str:
        """'codex-cli 0.160.0' → '0.160.0' (the first word that starts with a digit)."""
        words = output.strip().split()
        return next((w for w in words if w[:1].isdigit()), words[-1] if words else "(unknown version)")

    def complete_json(self, req: AIRequest) -> AIResult:
        with tempfile.TemporaryDirectory(prefix="jobhunt-codex-schema-") as schema_dir, \
                tempfile.TemporaryDirectory(prefix="jobhunt-codex-") as cwd:
            schema_file = Path(schema_dir) / "schema.json"          # outside the (empty) working directory
            schema_file.write_text(json.dumps(req.schema), encoding="utf-8")
            argv = self.argv(req, str(schema_file))
            if any(len(arg.encode("utf-8")) > MAX_ARG_BYTES for arg in argv):
                raise AIUnavailable(TOO_LONG)
            try:
                proc = self.runner(argv, input=req.user, capture_output=True,
                                   text=True, timeout=self.timeout, cwd=cwd, env=self._env())
            except FileNotFoundError:
                raise AIUnavailable(NOT_FOUND) from None
            except subprocess.TimeoutExpired:
                raise AITimeout() from None
            except OSError as exc:
                if exc.errno == errno.E2BIG:                        # the whole argv and environment over the limit
                    raise AIUnavailable(TOO_LONG) from None
                raise AIUnavailable(f"Codex CLI could not be started ({type(exc).__name__}).") from None

        events = _events(proc.stdout or "")
        stderr = (proc.stderr or "").strip()
        failure = _failure(events)
        if failure is not None or proc.returncode != 0:
            self._raise_failure(failure or stderr or (proc.stdout or "").strip())

        messages = [e["item"] for e in events if e.get("type") == "item.completed"
                    and isinstance(e.get("item"), dict) and e["item"].get("type") == "agent_message"]
        if not messages:
            raise AIInvalidOutput()
        data = _json_in(messages[-1].get("text"))
        if not isinstance(data, dict):
            raise AIInvalidOutput()
        done = [e for e in events if e.get("type") == "turn.completed"]
        usage = done[-1].get("usage") if done and isinstance(done[-1].get("usage"), dict) else None
        thread = next((e.get("thread_id") for e in events if e.get("type") == "thread.started"), None)
        return AIResult(data=data, model=self.model, usage=usage, request_id=thread)

    @staticmethod
    def _raise_failure(text: str) -> None:
        if _RATE.search(text):
            raise AIRateLimited("Your ChatGPT plan's Codex limit is reached for now — try again later.")
        if _NOT_IN_PLAN.search(text):
            raise AIAuthError("Your ChatGPT plan does not include Codex — JobHunt needs a plan with Codex "
                              "(see chatgpt.com/explore/plus).")
        if _LOGIN.search(text):
            raise AIAuthError(LOGIN_HELP)
        if _REFUSED.search(text):
            raise AIRefused()
        if _TRUNCATED.search(text):
            raise AITruncated()
        detail = redact(text)[:300]
        raise AIUnavailable(f"Codex CLI failed: {detail}" if detail else "Codex CLI failed.", maybe_sent=True)


def toml_value(value: Any) -> str:
    """A TOML value for `-c key=value` (Codex parses it as TOML). Strings are basic strings with every
    control character escaped, so a prompt with quotes, newlines or `=` stays one string."""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        return str(value)
    out = []
    for ch in str(value):
        if ch in ('"', "\\"):
            out.append("\\" + ch)
        elif ch == "\n":
            out.append("\\n")
        elif ch == "\t":
            out.append("\\t")
        elif ord(ch) < 0x20 or ord(ch) == 0x7F:
            out.append(f"\\u{ord(ch):04X}")
        else:
            out.append(ch)
    return '"' + "".join(out) + '"'


def _events(stdout: str) -> list[dict]:
    """The JSONL events of `codex exec --json`: one JSON object per line; other lines are skipped."""
    events = []
    for line in stdout.splitlines():
        try:
            value = json.loads(line)
        except (json.JSONDecodeError, ValueError):
            continue
        if isinstance(value, dict):
            events.append(value)
    return events


def _failure(events: list[dict]) -> str | None:
    """The message of a `turn.failed` or `error` event, if the run had one."""
    for event in reversed(events):
        if event.get("type") == "turn.failed":
            error = event.get("error")
            return str((error or {}).get("message") if isinstance(error, dict) else error or "turn failed")
        if event.get("type") == "error":
            return str(event.get("message") or "error")
    return None


def _json_in(text: Any) -> Any:
    """JSON from the answer text: as it is, or the outermost {...} (in case of a code fence)."""
    if not isinstance(text, str):
        return None
    for candidate in (text, text[text.find("{"): text.rfind("}") + 1]):
        try:
            return json.loads(candidate)
        except (json.JSONDecodeError, ValueError):
            continue
    return None
