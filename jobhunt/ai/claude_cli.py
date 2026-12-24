"""ClaudeCliProvider — "Use my Claude subscription": structured output through the local Claude Code CLI.

The app never sees credentials: it runs `claude -p` (print mode) with the user's own login. The call
has no tools, no MCP servers, no settings files, no saved session, an empty working directory, and an
environment without Anthropic API keys (so the subscription is used, not a stray key).
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import tempfile
from typing import Any, Callable

from ..config import MODELS, redact
from . import (AIAuthError, AIInvalidOutput, AIRateLimited, AIRefused, AIRequest, AIResult, AITimeout,
               AITruncated, AIUnavailable, ProviderStatus)

TIMEOUT_S = 300
STRIPPED_ENV = ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN")
EFFORTS = ("low", "medium", "high", "xhigh", "max")
LOGIN_HELP = ("Claude Code is not logged in. In Settings → AI connection press “Log in to Claude” (or in a terminal "
              "in the JobHunt folder run `docker compose exec jobhunt claude auth login`), and try again.")
NOT_FOUND = "Claude Code CLI not found — install Claude Code (or set JOBHUNT_CLAUDE_BIN), then try again."
_LOGIN = re.compile(r"log ?in|/login|authenticat|unauthori[sz]ed|invalid api key|credential", re.IGNORECASE)
_RATE = re.compile(r"rate.?limit|usage limit|too many requests|overloaded", re.IGNORECASE)


class ClaudeCliProvider:
    name = "claude_cli"

    def __init__(self, bin: str, model: str, runner: Callable[..., Any] = subprocess.run,
                 timeout: float = TIMEOUT_S):
        self.bin, self.model, self.runner, self.timeout = bin, model, runner, timeout

    def _env(self) -> dict[str, str]:
        return {k: v for k, v in os.environ.items() if k not in STRIPPED_ENV}

    def argv(self, req: AIRequest) -> list[str]:
        args = [self.bin, "-p", "--output-format", "json", "--json-schema", json.dumps(req.schema),
                "--model", self.model, "--system-prompt", req.system, "--tools", "", "--strict-mcp-config",
                "--setting-sources", "", "--no-session-persistence"]
        if req.effort in EFFORTS:
            args += ["--effort", req.effort]
        if fallbacks := fallbacks_for(self.model):
            args += ["--fallback-model", ",".join(fallbacks)]     # busy or unavailable: the next one answers
        return args                                   # the user prompt goes over stdin, never in argv

    def check(self) -> ProviderStatus:
        """`claude --version` — no model call, no login check."""
        try:
            proc = self.runner([self.bin, "--version"], capture_output=True, text=True, timeout=15,
                               stdin=subprocess.DEVNULL, env=self._env())
        except FileNotFoundError:
            return ProviderStatus(False, "Claude Code CLI not found")
        except (subprocess.TimeoutExpired, OSError) as exc:
            return ProviderStatus(False, f"Claude Code CLI did not start ({type(exc).__name__})")
        if proc.returncode != 0:
            return ProviderStatus(False, "Claude Code CLI did not report its version")
        return ProviderStatus(True, f"Claude Code CLI {self.version(proc.stdout)} · {self.model}")

    @staticmethod
    def version(output: str) -> str:
        """'2.1.332 (Claude Code)' → '2.1.332'."""
        return (output.strip().split() or ["(unknown version)"])[0]

    def complete_json(self, req: AIRequest) -> AIResult:
        with tempfile.TemporaryDirectory(prefix="jobhunt-claude-") as cwd:
            try:
                proc = self.runner(self.argv(req), input=req.user, capture_output=True, text=True,
                                   timeout=self.timeout, cwd=cwd, env=self._env())
            except FileNotFoundError:
                raise AIUnavailable(NOT_FOUND) from None
            except subprocess.TimeoutExpired:
                raise AITimeout() from None
            except OSError as exc:
                raise AIUnavailable(f"Claude Code CLI could not be started ({type(exc).__name__}).") from None

        out = _last_json_object(proc.stdout or "")
        stderr = (proc.stderr or "").strip()
        if out is None:
            if proc.returncode == 0:
                raise AIInvalidOutput()
            self._raise_failure(None, stderr or (proc.stdout or "").strip())
        if out.get("is_error") or proc.returncode != 0:
            self._raise_failure(out.get("api_error_status"), str(out.get("result") or "") or stderr)
        if out.get("stop_reason") == "refusal":
            raise AIRefused()
        if out.get("stop_reason") == "max_tokens":
            raise AITruncated()

        data = out.get("structured_output")
        if not isinstance(data, dict):
            data = _json_in(out.get("result"))
        if not isinstance(data, dict):
            raise AIInvalidOutput()
        usage = out.get("usage") if isinstance(out.get("usage"), dict) else None
        served, fell_back = answered_by(out.get("modelUsage"), self.model)
        return AIResult(data=data, model=served, fallback_used=fell_back, usage=usage,
                        request_id=out.get("session_id"))

    @staticmethod
    def _raise_failure(status: Any, text: str) -> None:
        if status in (401, 403) or (status is None and _LOGIN.search(text)):
            raise AIAuthError(LOGIN_HELP)
        if status == 429 or _RATE.search(text):
            raise AIRateLimited("Your Claude plan's limit is reached for now — try again later.")
        detail = redact(text)[:300]
        raise AIUnavailable(f"Claude Code CLI failed: {detail}" if detail else "Claude Code CLI failed.", maybe_sent=True)


def _last_json_object(stdout: str) -> dict | None:
    """The result object: the whole output, or its last line that is a JSON object."""
    for candidate in [stdout.strip(), *reversed(stdout.strip().splitlines())]:
        try:
            value = json.loads(candidate)
        except (json.JSONDecodeError, ValueError):
            continue
        if isinstance(value, dict):
            return value
        if isinstance(value, list):                   # a JSON array of events: take the result event
            results = [v for v in value if isinstance(v, dict) and v.get("type") == "result"]
            if results:
                return results[-1]
    return None


def _json_in(text: Any) -> Any:
    """JSON from the answer text: as it is, or the outermost {...} (models like to add a code fence)."""
    if not isinstance(text, str):
        return None
    for candidate in (text, text[text.find("{"): text.rfind("}") + 1]):
        try:
            return json.loads(candidate)
        except (json.JSONDecodeError, ValueError):
            continue
    return None


def fallbacks_for(model: str) -> list[str]:
    """The models that stand in when `model` is busy or unavailable: the nearest first, cheaper before dearer
    (MODELS is best first) — whoever chose a cheap model is not moved to the dearest one first."""
    if model not in MODELS:
        return [m for m in MODELS if m != model]
    i = MODELS.index(model)
    return list(MODELS[i + 1:]) + list(reversed(MODELS[:i]))


_SUFFIX = re.compile(r"(\[[^\]]*\]|-\d{8})$")      # "claude-fable-5-2[1m]", "claude-fable-5-2-20260801"


def answered_by(model_usage: Any, chosen: str) -> tuple[str, bool]:
    """(the model that wrote the answer, whether that was a fallback) from `modelUsage`. The chosen model counts as
    the writer whenever it wrote anything — a helper call of another model beside it is no fallback; only when it
    wrote nothing and another model did, that one answered."""
    if not isinstance(model_usage, dict):
        return chosen, False
    written: dict[str, float] = {}
    for name, usage in model_usage.items():
        tokens = usage.get("outputTokens", 0) if isinstance(usage, dict) else 0
        key = _SUFFIX.sub("", str(name))
        written[key] = written.get(key, 0) + (tokens if isinstance(tokens, (int, float)) else 0)
    if written.get(chosen, 0) > 0 or not any(written.values()):
        return chosen, False
    served = max(written, key=lambda name: written[name])
    return served, served != chosen
