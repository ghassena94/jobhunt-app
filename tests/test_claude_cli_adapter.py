"""ClaudeCliProvider.complete_json against the fake `claude` executable (tests/fake_bin/claude)."""
import json
from pathlib import Path

import pytest

from jobhunt.ai import AIAuthError, AIInvalidOutput, AIRateLimited, AIRefused, AIRequest, AITimeout, AIUnavailable, ask, provider_factory
from jobhunt.ai.claude_cli import ClaudeCliProvider
from jobhunt.config import Config
from tests.helpers import GOOD, Recipe

FAKE = str(Path(__file__).parent / "fake_bin" / "claude")
SCHEMA = {"type": "object", "properties": {"ok": {"type": "boolean"}}, "required": ["ok"], "additionalProperties": False}
REQ = AIRequest(task="ping", system="SYSTEM RULES\nwith 'quotes' and $(dollar)", user="USER TEXT\nline 2 — ünïcode",
                schema=SCHEMA, effort="low")


@pytest.fixture
def cli(tmp_path, monkeypatch):
    """Run the adapter in `mode`; returns (result or raised error, what the fake recorded)."""
    record = tmp_path / "record.json"

    def run(mode="structured", answer=None, req=REQ, model="claude-fable-5-2", **kw):
        monkeypatch.setenv("FAKE_CLAUDE_MODE", mode)
        monkeypatch.setenv("FAKE_CLAUDE_RECORD", str(record))
        if answer is not None:
            monkeypatch.setenv("FAKE_CLAUDE_ANSWER", json.dumps(answer))
        try:
            outcome = ClaudeCliProvider(FAKE, model, **kw).complete_json(req)
        except Exception as exc:                      # the test asserts on it
            outcome = exc
        return outcome, (json.loads(record.read_text()) if record.exists() else None)
    return run


def option(argv, flag):
    return argv[argv.index(flag) + 1]


def test_argv_stdin_cwd_and_environment_of_the_child(cli, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-api03-STRAYKEY000000000000")
    monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", "stray-token")
    monkeypatch.setenv("KEEP_ME", "yes")
    result, seen = cli(model="claude-opus-5-5")
    assert result.data == {"ok": True}
    argv = seen["argv"]
    assert "-p" in argv and "--strict-mcp-config" in argv and "--no-session-persistence" in argv
    assert option(argv, "--output-format") == "json"
    assert json.loads(option(argv, "--json-schema")) == SCHEMA
    assert option(argv, "--model") == "claude-opus-5-5"
    assert option(argv, "--system-prompt") == REQ.system
    assert option(argv, "--tools") == "" and option(argv, "--setting-sources") == ""
    assert option(argv, "--effort") == "low"
    assert "--bare" not in argv and "--dangerously-skip-permissions" not in argv
    assert REQ.user not in argv and seen["stdin"] == REQ.user          # the prompt goes over stdin
    assert seen["cwd_files"] == [] and Path(seen["cwd"]) != Path.cwd()
    assert not Path(seen["cwd"]).exists()                               # the temp dir is gone afterwards
    assert "ANTHROPIC_API_KEY" not in seen["env"] and "ANTHROPIC_AUTH_TOKEN" not in seen["env"]
    assert seen["env"]["KEEP_ME"] == "yes" and "PATH" in seen["env"]


def test_structured_output_is_the_data_with_model_and_usage(cli):
    result, _ = cli(answer={"ok": False})
    assert result.data == {"ok": False}
    assert (result.model, result.fallback_used) == ("claude-fable-5-2", False)
    assert result.usage == {"input_tokens": 9, "output_tokens": 4}


def test_result_text_is_parsed_when_there_is_no_structured_output(cli):
    result, _ = cli("result_only", answer={"ok": True})                 # the fake wraps it in a ```json fence
    assert result.data == {"ok": True}


def test_neither_structured_output_nor_json_text_is_invalid_output(cli):
    for mode in ("neither", "not_json"):
        outcome, _ = cli(mode)
        assert type(outcome) is AIInvalidOutput


def test_missing_binary_is_unavailable_and_names_claude_code(tmp_path):
    provider = ClaudeCliProvider(str(tmp_path / "no-such-claude"), "claude-fable-5-2")
    with pytest.raises(AIUnavailable) as err:
        provider.complete_json(REQ)
    assert err.value.code == "provider_unavailable" and "Claude Code" in err.value.user_message
    status = provider.check()
    assert status.ok is False and "not found" in status.detail


def test_401_and_not_logged_in_tell_the_user_to_log_in(cli):
    for mode in ("auth", "not_logged_in"):
        outcome, _ = cli(mode)
        assert type(outcome) is AIAuthError
        assert "Log in to Claude" in outcome.user_message and "exec jobhunt claude auth login`" in outcome.user_message


def test_429_is_rate_limited_and_a_refusal_is_a_refusal(cli):
    assert type(cli("rate")[0]) is AIRateLimited
    assert type(cli("refusal")[0]) is AIRefused


def test_other_failures_are_unavailable_with_a_short_stderr(cli):
    outcome, _ = cli("crash")
    assert type(outcome) is AIUnavailable
    assert "Segmentation fault in module xyz" in outcome.user_message and len(outcome.user_message) < 420


def test_timeout_is_mapped(cli):
    outcome, _ = cli("slow", timeout=0.4)
    assert type(outcome) is AITimeout


def test_check_reports_the_version_without_a_model_call(cli, tmp_path, monkeypatch):
    monkeypatch.setenv("FAKE_CLAUDE_RECORD", str(tmp_path / "never.json"))
    status = ClaudeCliProvider(FAKE, "claude-fable-5-2").check()
    assert status.ok is True and status.detail == "Claude Code CLI 2.1.332 · claude-fable-5-2"
    assert not (tmp_path / "never.json").exists()                       # only --version was run
    monkeypatch.setenv("FAKE_CLAUDE_MODE", "broken_version")
    assert ClaudeCliProvider(FAKE, "claude-fable-5-2").check().ok is False


def test_ask_gets_a_validated_model_through_the_cli(cli, monkeypatch, tmp_path):
    monkeypatch.setenv("FAKE_CLAUDE_MODE", "structured")
    monkeypatch.setenv("FAKE_CLAUDE_ANSWER", json.dumps(GOOD))
    recipe, result = ask(ClaudeCliProvider(FAKE, "claude-fable-5-2"), "recipe", "s", "u", Recipe)
    assert recipe.title == "Soup" and result.model == "claude-fable-5-2"


def test_factory_builds_the_cli_adapter_with_the_configured_binary_and_model():
    provider = provider_factory(Config(provider="claude_cli", model="claude-sonnet-5-5"), claude_bin=FAKE)
    assert (provider.name, provider.model, provider.bin) == ("claude_cli", "claude-sonnet-5-5", FAKE)


# ---- reliability: the other Claude models stand in when the chosen one is busy or not on the plan -----------------

def test_the_fallbacks_are_the_nearest_models_cheaper_ones_first(cli):
    expected = {"claude-fable-5-2": "claude-opus-5-5,claude-sonnet-5-5,claude-haiku-5-5",
                "claude-opus-5-5": "claude-sonnet-5-5,claude-haiku-5-5,claude-fable-5-2",
                "claude-sonnet-5-5": "claude-haiku-5-5,claude-opus-5-5,claude-fable-5-2",
                "claude-haiku-5-5": "claude-sonnet-5-5,claude-opus-5-5,claude-fable-5-2"}
    for model, fallbacks in expected.items():
        _, seen = cli(model=model)
        assert option(seen["argv"], "--fallback-model") == fallbacks, model


@pytest.mark.parametrize(("usage", "served", "fell_back"), [
    ({"claude-fable-5-2": 12, "claude-haiku-5-5": 40}, "claude-fable-5-2", False),    # a helper call beside the answer
    ({"claude-fable-5-2[1m]": 30}, "claude-fable-5-2", False),                        # a suffixed name is the same model
    ({"claude-fable-5-2-20260801": 30}, "claude-fable-5-2", False),
    ({"claude-fable-5-2": 0, "claude-sonnet-5-5": 300}, "claude-sonnet-5-5", True),   # Fable wrote nothing: a fallback
    ({"claude-sonnet-5-5": 300}, "claude-sonnet-5-5", True),
    ({"claude-fable-5-2": 0, "claude-sonnet-5-5": 0}, "claude-fable-5-2", False),     # nothing written: no claim
    ({}, "claude-fable-5-2", False),
])
def test_who_answered_and_whether_it_was_a_fallback(usage, served, fell_back):
    from jobhunt.ai.claude_cli import answered_by
    model_usage = {name: {"inputTokens": 5, "outputTokens": n} for name, n in usage.items()}
    assert answered_by(model_usage, "claude-fable-5-2") == (served, fell_back)


def test_an_answer_from_a_fallback_model_says_so(cli, monkeypatch):
    outcome, _ = cli(model="claude-fable-5-2")
    assert (outcome.model, outcome.fallback_used) == ("claude-fable-5-2", False)
    monkeypatch.setenv("FAKE_CLAUDE_SERVED", "claude-sonnet-5-5")
    outcome, _ = cli(model="claude-fable-5-2")
    assert (outcome.model, outcome.fallback_used) == ("claude-sonnet-5-5", True)
