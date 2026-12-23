"""The AI provider seam.

The rest of the app calls only `ask()`: it builds a strict JSON schema from a Pydantic model, calls
the provider adapter, validates the answer and retries once when the answer does not fit the model.
Adapters: `anthropic` (API key), `claude_cli` (the user's Claude subscription), `codex_cli` (the user's
ChatGPT subscription), `fake`.
"""
from __future__ import annotations

import copy
from dataclasses import dataclass
from typing import Any, Protocol, TypeVar

from pydantic import BaseModel, ValidationError

from ..config import Config

M = TypeVar("M", bound=BaseModel)


@dataclass(frozen=True)
class AIRequest:
    task: str
    system: str
    user: str
    schema: dict
    max_tokens: int = 16000
    effort: str = "medium"


@dataclass(frozen=True)
class AIResult:
    data: dict
    model: str
    fallback_used: bool = False
    usage: dict | None = None
    request_id: str | None = None


@dataclass(frozen=True)
class ProviderStatus:
    ok: bool
    detail: str


class AIProvider(Protocol):
    name: str                                    # "anthropic" | "claude_cli" | "codex_cli" | "fake"

    def complete_json(self, req: AIRequest) -> AIResult: ...

    def check(self) -> ProviderStatus: ...       # cheap, no model call


# ---- errors: `code` is shown with an action in the UI, `user_message` never contains secrets ----

class AIError(Exception):
    code = "provider_error"
    default_message = "The AI request failed."

    def __init__(self, user_message: str | None = None, *, code: str | None = None):
        self.user_message = user_message or self.default_message
        if code:
            self.code = code
        super().__init__(self.user_message)


class AIAuthError(AIError):
    code = "provider_auth"
    default_message = "The AI provider rejected the credentials — check Settings."


class AIRateLimited(AIError):
    code = "provider_rate_limited"
    default_message = "The AI provider is rate-limiting requests — try again in a moment."

    def __init__(self, user_message: str | None = None, *, retry_after: float | None = None):
        super().__init__(user_message)
        self.retry_after = retry_after


class AIRefused(AIError):
    code = "provider_refused"

    def __init__(self, category: str | None = None, explanation: str | None = None):
        detail = f" ({explanation})" if explanation else ""
        super().__init__(f"The model declined this request{detail}. Change the comment or the posting text and try again.")
        self.category, self.explanation = category, explanation


class AITruncated(AIError):
    code = "invalid_output"
    default_message = "The model's answer was cut off before it was complete — try again."


class AIInvalidOutput(AIError):
    code = "invalid_output"
    default_message = "The model's answer did not have the expected structure — try again."


class AIUnavailable(AIError):
    """`maybe_sent`: the request may have reached a model before it failed (a CLI that ran and exited with an
    error, a 5xx of the API) — the daily budget then keeps it counted."""

    code = "provider_unavailable"
    default_message = "The AI provider could not be reached."

    def __init__(self, user_message: str | None = None, *, code: str | None = None, maybe_sent: bool = False):
        super().__init__(user_message, code=code)
        self.maybe_sent = maybe_sent


class AITimeout(AIError):
    code = "provider_timeout"
    default_message = "The AI provider took too long to answer — try again."


class AIBadRequest(AIError):
    code = "provider_bad_request"
    default_message = "The AI provider did not accept the request — check the model in Settings."


# ---- schema ------------------------------------------------------------------------------------

_DROPPED = {"minLength", "maxLength", "minimum", "maximum", "exclusiveMinimum", "exclusiveMaximum",
            "pattern", "format", "minItems", "maxItems", "multipleOf", "title", "default"}


def strict_schema(model: type[BaseModel]) -> dict:
    """JSON schema for structured output: no $ref, `additionalProperties: false`, every property
    required, no length/range keywords (those are enforced when the answer is validated)."""
    raw = model.model_json_schema()
    defs = raw.get("$defs", {})

    def walk(node: Any) -> Any:
        if isinstance(node, list):
            return [walk(n) for n in node]
        if not isinstance(node, dict):
            return node
        if "$ref" in node:
            return walk(copy.deepcopy(defs[node["$ref"].rsplit("/", 1)[-1]]))
        out = {}
        for key, value in node.items():
            if key in _DROPPED or key == "$defs":
                continue
            out[key] = {name: walk(sub) for name, sub in value.items()} if key == "properties" else walk(value)
        if out.get("type") == "object" or "properties" in out:
            out["additionalProperties"] = False
            out["required"] = list(out.get("properties", {}))
        return out

    return walk(raw)


def ask(provider: AIProvider, task: str, system: str, user: str, output_model: type[M],
        **kw: Any) -> tuple[M, AIResult]:
    """Ask the provider for an `output_model`. One retry when the answer is not valid for the model."""
    req = AIRequest(task=task, system=system, user=user, schema=strict_schema(output_model), **kw)
    last: Exception | None = None
    for _ in range(2):
        try:
            result = provider.complete_json(req)
            return output_model.model_validate(result.data), result
        except (ValidationError, AIInvalidOutput) as exc:
            last = exc
    raise AIInvalidOutput() from last


def provider_factory(config: Config, override: str | None = None, *, claude_bin: str = "claude",
                     codex_bin: str = "codex") -> AIProvider:
    """The adapter for the current settings. `override="fake"` (JOBHUNT_PROVIDER) wins."""
    if override == "fake":
        from .fake import FakeProvider
        return FakeProvider()
    if config.provider == "anthropic":
        if not config.anthropic_api_key:
            raise AIUnavailable("No Anthropic API key saved — open Settings", code="no_provider")
        from .anthropic_api import AnthropicProvider
        return AnthropicProvider(config.anthropic_api_key, config.model)
    if config.provider == "claude_cli":
        from .claude_cli import ClaudeCliProvider
        return ClaudeCliProvider(claude_bin, config.model)
    if config.provider == "codex_cli":
        from .codex_cli import CodexCliProvider
        return CodexCliProvider(codex_bin, config.model)
    raise AIUnavailable("No AI connected — open Settings", code="no_provider")
