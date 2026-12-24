"""AnthropicProvider — structured output from the Claude API with the user's own API key.

One streamed `beta.messages` call per request: JSON-schema output format, adaptive thinking (the
default, so `thinking` is not sent), no sampling parameters, no prefill, the system prompt cached,
and the server-side refusal fallback opted into. `stop_reason` is checked before the content is read.

Kwarg names verified against anthropic 2.14 (`resources/beta/messages/messages.py`: `stream(...,
fallbacks, output_config, betas, system, ...)`; `BetaFallbacksParam = Iterable[...] | "default"`).
"""
from __future__ import annotations

import json
from typing import Any

from ..config import KEY_SHAPE, MODELS, redact
from . import (AIAuthError, AIBadRequest, AIInvalidOutput, AIRateLimited, AIRefused, AIRequest, AIResult,
               AITimeout, AITruncated, AIUnavailable, ProviderStatus)

FALLBACK_BETA = "server-side-fallback-2026-07-01"
# `fallbacks="default"` lets the API re-run a declined request on the model Anthropic recommends for
# that refusal category. The beta supports Fable 5.2, Opus 5.5 and Sonnet 5.5, not Haiku 5.5 (platform docs, 23 Dec
# 2026): a request with Haiku is sent without it.
WITHOUT_SERVER_FALLBACK = frozenset({"claude-haiku-5-5"})
FALLBACK_MODELS = frozenset(MODELS) - WITHOUT_SERVER_FALLBACK
TIMEOUT_S = 300


class AnthropicProvider:
    name = "anthropic"

    def __init__(self, api_key: str, model: str, client: Any = None):
        self.api_key, self.model = api_key or "", model
        self._client = client                       # injectable: the test seam at the SDK boundary

    @property
    def client(self) -> Any:
        if self._client is None:
            import anthropic
            self._client = anthropic.Anthropic(api_key=self.api_key, max_retries=2, timeout=TIMEOUT_S)
        return self._client

    def check(self) -> ProviderStatus:
        if not self.api_key:
            return ProviderStatus(False, "No Anthropic API key saved")
        if not KEY_SHAPE.match(self.api_key):
            return ProviderStatus(False, "The saved key does not look like an Anthropic API key")
        return ProviderStatus(True, f"Anthropic API key · {self.model}")

    def request_kwargs(self, req: AIRequest) -> dict[str, Any]:
        kwargs: dict[str, Any] = dict(
            model=self.model,
            max_tokens=req.max_tokens,
            system=[{"type": "text", "text": req.system, "cache_control": {"type": "ephemeral"}}],
            messages=[{"role": "user", "content": req.user}],
            output_config={"format": {"type": "json_schema", "schema": req.schema}, "effort": req.effort},
        )
        if self.model in FALLBACK_MODELS:
            kwargs.update(betas=[FALLBACK_BETA], fallbacks="default")
        return kwargs

    def complete_json(self, req: AIRequest) -> AIResult:
        import anthropic
        try:
            with self.client.beta.messages.stream(**self.request_kwargs(req)) as stream:
                msg = stream.get_final_message()
        except (anthropic.AuthenticationError, anthropic.PermissionDeniedError):
            raise AIAuthError("Anthropic rejected the API key — check it in Settings.") from None
        except anthropic.RateLimitError as exc:
            raise AIRateLimited(retry_after=_retry_after(exc)) from None
        except anthropic.APITimeoutError:
            raise AITimeout() from None
        except anthropic.APIConnectionError:
            raise AIUnavailable("Could not reach the Anthropic API — check your internet connection.") from None
        except anthropic.APIStatusError as exc:
            if exc.status_code >= 500:
                raise AIUnavailable("The Anthropic API is having trouble right now — try again in a moment.",
                                    maybe_sent=True) from None
            detail = redact(str(getattr(exc, "message", "") or ""))[:300]
            raise AIBadRequest(f"Anthropic did not accept the request ({exc.status_code}): {detail}".rstrip(": ")) from None

        # stop_reason first: on a refusal the content is empty or partial and must not be used
        if msg.stop_reason == "refusal":
            details = msg.stop_details
            raise AIRefused(getattr(details, "category", None), getattr(details, "explanation", None))
        if msg.stop_reason == "max_tokens":
            raise AITruncated()
        text = next((block.text for block in msg.content if block.type == "text"), None)
        try:
            data = json.loads(text) if text else None
        except json.JSONDecodeError:
            data = None
        if not isinstance(data, dict):
            raise AIInvalidOutput()
        usage = msg.usage
        fallback_used = any(entry.type == "fallback_message" for entry in (getattr(usage, "iterations", None) or []))
        return AIResult(
            data=data, model=msg.model, fallback_used=fallback_used,
            usage={name: getattr(usage, name, None) for name in (
                "input_tokens", "output_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")},
            request_id=getattr(msg, "_request_id", None))


def _retry_after(exc: Any) -> float | None:
    try:
        return float(exc.response.headers.get("retry-after"))
    except (TypeError, ValueError, AttributeError):
        return None
