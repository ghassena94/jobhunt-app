"""AnthropicProvider.complete_json with a fake client at the SDK boundary. No network."""
import json
from contextlib import contextmanager
from types import SimpleNamespace as NS

import anthropic
import httpx2
import pytest

from jobhunt.ai import AIAuthError, AIBadRequest, AIInvalidOutput, AIRateLimited, AIRefused, AIRequest, AITimeout, AITruncated, AIUnavailable, ask, provider_factory
from jobhunt.ai.anthropic_api import AnthropicProvider
from jobhunt.config import Config
from tests.helpers import GOOD, Recipe

KEY = "sk-ant-api03-TESTKEY0123456789abcdefa1b2"
SCHEMA = {"type": "object", "properties": {"ok": {"type": "boolean"}}, "required": ["ok"], "additionalProperties": False}
REQ = AIRequest(task="ping", system="SYSTEM RULES", user="USER TEXT", schema=SCHEMA, max_tokens=1234, effort="low")
HTTP_REQUEST = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")


def message(text='{"ok": true}', stop_reason="end_turn", model="claude-fable-5-2", iterations=None, stop_details=None,
            content=None):
    return NS(content=content if content is not None else [NS(type="text", text=text)], stop_reason=stop_reason,
              stop_details=stop_details, model=model, _request_id="req_123",
              usage=NS(input_tokens=11, output_tokens=7, cache_read_input_tokens=5, cache_creation_input_tokens=0,
                       iterations=iterations))


class FakeClient:
    """Stands in for anthropic.Anthropic: records the kwargs of beta.messages.stream."""

    def __init__(self, answer):
        self.answer, self.calls = answer, []
        self.beta = NS(messages=NS(stream=self._stream))

    @contextmanager
    def _stream(self, **kwargs):
        self.calls.append(kwargs)
        if isinstance(self.answer, BaseException):
            raise self.answer
        yield NS(get_final_message=lambda: self.answer)


def provider(answer, model="claude-fable-5-2"):
    client = FakeClient(answer)
    return AnthropicProvider(KEY, model, client=client), client


def status_error(cls, status, headers=None):
    return cls("boom", response=httpx2.Response(status, headers=headers or {}, request=HTTP_REQUEST), body=None)


def test_request_shape_for_the_default_model():
    p, client = provider(message())
    result = p.complete_json(REQ)
    assert result.data == {"ok": True}
    (kwargs,) = client.calls
    assert kwargs["model"] == "claude-fable-5-2" and kwargs["max_tokens"] == 1234
    assert kwargs["system"] == [{"type": "text", "text": "SYSTEM RULES", "cache_control": {"type": "ephemeral"}}]
    assert kwargs["messages"] == [{"role": "user", "content": "USER TEXT"}]
    assert kwargs["output_config"] == {"format": {"type": "json_schema", "schema": SCHEMA}, "effort": "low"}
    assert kwargs["betas"] == ["server-side-fallback-2026-07-01"] and kwargs["fallbacks"] == "default"
    assert set(kwargs) == {"model", "max_tokens", "system", "messages", "output_config", "betas", "fallbacks"}
    flat = json.dumps(kwargs)
    for forbidden in ("temperature", "top_p", "top_k", "budget_tokens", "assistant", "thinking"):
        assert forbidden not in flat


@pytest.mark.parametrize("model", ["claude-opus-5-5", "claude-sonnet-5-5"])
def test_other_models_are_sent_as_configured_with_the_same_fallback_opt_in(model):
    p, client = provider(message(model=model), model=model)
    assert p.complete_json(REQ).model == model
    assert client.calls[0]["model"] == model and client.calls[0]["fallbacks"] == "default"


def test_haiku_is_sent_without_the_server_side_fallback_it_does_not_support():
    p, client = provider(message(model="claude-haiku-5-5"), model="claude-haiku-5-5")
    assert p.complete_json(REQ).model == "claude-haiku-5-5"
    assert client.calls[0]["model"] == "claude-haiku-5-5"
    assert "betas" not in client.calls[0] and "fallbacks" not in client.calls[0]


def test_result_carries_model_usage_and_request_id():
    p, _ = provider(message())
    result = p.complete_json(REQ)
    assert (result.model, result.fallback_used, result.request_id) == ("claude-fable-5-2", False, "req_123")
    assert result.usage == {"input_tokens": 11, "output_tokens": 7, "cache_read_input_tokens": 5,
                            "cache_creation_input_tokens": 0}


def test_fallback_iteration_marks_the_result_and_reports_the_serving_model():
    p, _ = provider(message(model="claude-opus-4-8", iterations=[NS(type="message"), NS(type="fallback_message")]))
    result = p.complete_json(REQ)
    assert result.fallback_used is True and result.model == "claude-opus-4-8"


def test_refusal_raises_without_reading_the_content():
    class Explodes:
        def __iter__(self):
            raise AssertionError("content must not be read on a refusal")
    p, _ = provider(message(stop_reason="refusal", content=Explodes(),
                            stop_details=NS(category="cyber", explanation="Declined for policy reasons.")))
    with pytest.raises(AIRefused) as err:
        p.complete_json(REQ)
    assert (err.value.category, err.value.explanation) == ("cyber", "Declined for policy reasons.")
    assert err.value.code == "provider_refused"


def test_refusal_without_details_still_raises():
    p, _ = provider(message(stop_reason="refusal", content=[], stop_details=None))
    with pytest.raises(AIRefused) as err:
        p.complete_json(REQ)
    assert err.value.category is None


def test_max_tokens_is_truncated():
    p, _ = provider(message(text='{"ok": tr', stop_reason="max_tokens"))
    with pytest.raises(AITruncated):
        p.complete_json(REQ)


def test_text_that_is_not_json_or_missing_is_invalid_output():
    for answer in (message(text="Sure! Here you go"), message(content=[NS(type="thinking", thinking="…")]),
                   message(text="[1, 2]")):
        p, _ = provider(answer)
        with pytest.raises(AIInvalidOutput):
            p.complete_json(REQ)


def test_json_is_read_from_the_first_text_block_after_thinking():
    p, _ = provider(message(content=[NS(type="thinking", thinking=""), NS(type="text", text='{"ok": false}')]))
    assert p.complete_json(REQ).data == {"ok": False}


def test_sdk_exceptions_are_mapped():
    cases = [
        (status_error(anthropic.AuthenticationError, 401), AIAuthError),
        (status_error(anthropic.PermissionDeniedError, 403), AIAuthError),
        (status_error(anthropic.BadRequestError, 400), AIBadRequest),
        (status_error(anthropic.NotFoundError, 404), AIBadRequest),
        (status_error(anthropic.InternalServerError, 500), AIUnavailable),
        (status_error(anthropic.OverloadedError, 529), AIUnavailable),
        (anthropic.APIConnectionError(request=HTTP_REQUEST), AIUnavailable),
        (anthropic.APITimeoutError(request=HTTP_REQUEST), AITimeout),
    ]
    for sdk_error, expected in cases:
        p, _ = provider(sdk_error)
        with pytest.raises(expected) as err:
            p.complete_json(REQ)
        assert type(err.value) is expected
        assert KEY not in err.value.user_message


def test_rate_limit_carries_retry_after():
    p, _ = provider(status_error(anthropic.RateLimitError, 429, {"retry-after": "17"}))
    with pytest.raises(AIRateLimited) as err:
        p.complete_json(REQ)
    assert err.value.retry_after == 17
    p, _ = provider(status_error(anthropic.RateLimitError, 429))
    with pytest.raises(AIRateLimited) as err:
        p.complete_json(REQ)
    assert err.value.retry_after is None


def test_error_message_from_the_api_is_shown_without_any_key():
    error = anthropic.BadRequestError(f"model: not found (key {KEY})",
                                      response=httpx2.Response(400, request=HTTP_REQUEST), body=None)
    p, _ = provider(error)
    with pytest.raises(AIBadRequest) as err:
        p.complete_json(REQ)
    assert "model: not found" in err.value.user_message and "TESTKEY" not in err.value.user_message


def test_ask_validates_the_adapters_answer_against_the_model():
    p, client = provider(message(text=json.dumps(GOOD)))
    recipe, result = ask(p, "recipe", "s", "u", Recipe)
    assert recipe.title == "Soup" and result.model == "claude-fable-5-2"
    assert client.calls[0]["output_config"]["format"]["schema"]["additionalProperties"] is False


def test_check_needs_a_well_formed_key_and_makes_no_call():
    p, client = provider(message())
    assert p.check().ok is True and client.calls == []
    assert AnthropicProvider("", "claude-fable-5-2", client=client).check().ok is False
    assert AnthropicProvider("abc", "claude-fable-5-2", client=client).check().ok is False


def test_factory_builds_the_anthropic_adapter_only_with_a_key():
    p = provider_factory(Config(provider="anthropic", anthropic_api_key=KEY, model="claude-opus-5-5"))
    assert (p.name, p.model) == ("anthropic", "claude-opus-5-5")
    with pytest.raises(AIUnavailable) as err:
        provider_factory(Config(provider="anthropic"))
    assert err.value.code == "no_provider" and "Settings" in err.value.user_message


# ---- the real SDK on a mock transport: the request it would put on the wire (still no network) ----

def sse(*events) -> bytes:
    return "".join(f"event: {e['type']}\ndata: {json.dumps(e)}\n\n" for e in events).encode()


def wire(stop_reason="end_turn", text='{"ok": true}', stop_details=None, served_by="claude-fable-5-2", iterations=None):
    seen = {}

    def handler(request: httpx2.Request) -> httpx2.Response:
        seen["url"], seen["headers"], seen["body"] = str(request.url), request.headers, json.loads(request.content)
        usage = {"input_tokens": 11, "output_tokens": 1}
        events = [{"type": "message_start", "message": {
            "id": "msg_1", "type": "message", "role": "assistant", "model": served_by, "content": [],
            "stop_reason": None, "stop_sequence": None, "usage": usage}}]
        if text is not None:
            events += [{"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}},
                       {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": text}},
                       {"type": "content_block_stop", "index": 0}]
        final_usage = {"output_tokens": 7, **({"iterations": iterations} if iterations else {})}
        events += [{"type": "message_delta", "delta": {"stop_reason": stop_reason, "stop_sequence": None,
                                                         "stop_details": stop_details}, "usage": final_usage},
                   {"type": "message_stop"}]
        return httpx2.Response(200, headers={"content-type": "text/event-stream", "request-id": "req_wire"},
                               content=sse(*events))

    client = anthropic.Anthropic(api_key=KEY, max_retries=0,
                                 http_client=anthropic.DefaultHttpxClient(transport=httpx2.MockTransport(handler)))
    return AnthropicProvider(KEY, "claude-fable-5-2", client=client), seen


def test_real_sdk_puts_the_expected_request_on_the_wire():
    p, seen = wire()
    result = p.complete_json(REQ)
    assert result.data == {"ok": True} and result.model == "claude-fable-5-2" and result.usage["output_tokens"] == 7
    assert seen["url"].startswith("https://api.anthropic.com/v1/messages")
    assert "server-side-fallback-2026-07-01" in seen["headers"]["anthropic-beta"]
    assert KEY in (seen["headers"].get("x-api-key") or seen["headers"].get("authorization"))   # the SDK's choice
    body = seen["body"]
    assert body["fallbacks"] == "default" and body["stream"] is True and body["model"] == "claude-fable-5-2"
    assert body["output_config"] == {"format": {"type": "json_schema", "schema": SCHEMA}, "effort": "low"}
    assert body["system"][0]["cache_control"] == {"type": "ephemeral"}
    assert [m["role"] for m in body["messages"]] == ["user"]
    assert not {"temperature", "top_p", "top_k", "thinking", "betas"} & set(body)


def test_real_sdk_refusal_from_the_stream_is_a_refusal():
    p, _ = wire(stop_reason="refusal", text=None,
                stop_details={"type": "refusal", "category": "cyber", "explanation": "Declined."})
    with pytest.raises(AIRefused) as err:
        p.complete_json(REQ)
    assert err.value.category == "cyber"


def test_real_sdk_401_is_an_auth_error():
    def handler(request):
        return httpx2.Response(401, json={"type": "error", "error": {"type": "authentication_error", "message": "invalid x-api-key"}})
    client = anthropic.Anthropic(api_key=KEY, max_retries=0,
                                 http_client=anthropic.DefaultHttpxClient(transport=httpx2.MockTransport(handler)))
    with pytest.raises(AIAuthError):
        AnthropicProvider(KEY, "claude-fable-5-2", client=client).complete_json(REQ)
