"""CodexCliProvider.complete_json against the fake `codex` executable (tests/fake_bin/codex)."""
import json
import tomllib
from pathlib import Path

import pytest

from jobhunt.ai import (AIAuthError, AIInvalidOutput, AIRateLimited, AIRefused, AIRequest, AITimeout, AITruncated,
                        AIUnavailable, ask, provider_factory)
from jobhunt.ai.codex_cli import CodexCliProvider, toml_value
from jobhunt.config import Config
from tests.helpers import GOOD, Recipe

FAKE = str(Path(__file__).parent / "fake_bin" / "codex")
SCHEMA = {"type": "object", "properties": {"ok": {"type": "boolean"}}, "required": ["ok"], "additionalProperties": False}
REQ = AIRequest(task="ping", system='SYSTEM RULES\nwith "quotes", \'single\', a = sign, \\backslash, $(dollar)\tand ünïcode',
                user="USER TEXT\nline 2 — ünïcode", schema=SCHEMA, effort="low")


@pytest.fixture
def cli(tmp_path, monkeypatch):
    """Run the adapter in `mode`; returns (result or raised error, what the fake recorded)."""
    record = tmp_path / "record.json"

    def run(mode="structured", answer=None, req=REQ, model="gpt-6.2-sol", **kw):
        monkeypatch.setenv("FAKE_CODEX_MODE", mode)
        monkeypatch.setenv("FAKE_CODEX_RECORD", str(record))
        if answer is not None:
            monkeypatch.setenv("FAKE_CODEX_ANSWER", json.dumps(answer))
        try:
            outcome = CodexCliProvider(FAKE, model, **kw).complete_json(req)
        except Exception as exc:                      # the test asserts on it
            outcome = exc
        return outcome, (json.loads(record.read_text()) if record.exists() else None)
    return run


def option(argv, flag):
    return argv[argv.index(flag) + 1]


def overrides(argv) -> dict:
    """The `-c key=value` overrides, parsed as TOML the way Codex parses them."""
    out = {}
    for i, arg in enumerate(argv):
        if arg == "-c":
            key, value = argv[i + 1].split("=", 1)
            out[key] = tomllib.loads(f"v = {value}")["v"]
    return out


def test_argv_stdin_cwd_and_environment_of_the_child(cli, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-proj-STRAYKEY000000000000")
    monkeypatch.setenv("CODEX_API_KEY", "sk-STRAY-CODEX-KEY")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-STRAY-ANTHROPIC-KEY")
    monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", "stray-anthropic-token")
    monkeypatch.setenv("KEEP_ME", "yes")
    result, seen = cli(model="gpt-6.3-astra")
    assert result.data == {"ok": True}
    argv = seen["argv"]
    assert argv[0] == "exec" and argv[-1] == "-"                        # "-": the prompt comes from stdin
    assert "--json" in argv and "--skip-git-repo-check" in argv and "--ephemeral" in argv
    assert "--ignore-user-config" in argv and "--ignore-rules" in argv
    assert option(argv, "--sandbox") == "read-only" and option(argv, "--model") == "gpt-6.3-astra"
    assert seen["schema"] == SCHEMA and not Path(option(argv, "--output-schema")).exists()   # removed afterwards
    assert overrides(argv) == {"approval_policy": "never", "web_search": "disabled", "features.shell_tool": False,
                               "project_doc_max_bytes": 0, "developer_instructions": REQ.system,
                               "model_reasoning_effort": "low"}
    for flag in ("--dangerously-bypass-approvals-and-sandbox", "--yolo", "--full-auto"):
        assert flag not in argv
    assert REQ.user not in " ".join(argv) and seen["stdin"] == REQ.user  # the prompt goes over stdin
    assert seen["cwd_files"] == [] and Path(seen["cwd"]) != Path.cwd()   # the schema file is not in it
    assert not Path(seen["cwd"]).exists()                               # the temp dir is gone afterwards
    for name in ("OPENAI_API_KEY", "CODEX_API_KEY", "ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN"):
        assert name not in seen["env"], name
    assert seen["env"]["KEEP_ME"] == "yes" and "PATH" in seen["env"]


def test_the_highest_efforts_are_capped_at_high_and_an_unknown_one_is_left_out(cli):
    from dataclasses import replace
    _, seen = cli(req=replace(REQ, effort="max"))
    assert overrides(seen["argv"])["model_reasoning_effort"] == "high"
    _, seen = cli(req=replace(REQ, effort="whatever"))
    assert "model_reasoning_effort" not in overrides(seen["argv"])


def test_toml_value_keeps_any_text_one_string():
    for text in ("", "plain", 'a "quoted" = b', "back\\slash", "line\nbreak\r\x00\x7f\x1b", "ünï ☃ 😀", "true", "42"):
        assert tomllib.loads(f"v = {toml_value(text)}")["v"] == text
    assert (toml_value(False), toml_value(0)) == ("false", "0")


def test_the_last_agent_message_is_the_data_with_usage_and_thread(cli):
    result, _ = cli(answer={"ok": False})
    assert result.data == {"ok": False}
    assert (result.model, result.fallback_used, result.request_id) == ("gpt-6.2-sol", False, "t-1")
    assert result.usage == {"input_tokens": 9, "cached_input_tokens": 0, "output_tokens": 4, "reasoning_output_tokens": 2}


def test_a_fenced_answer_is_still_parsed(cli):
    assert cli("fenced", answer={"ok": True})[0].data == {"ok": True}


def test_no_message_or_no_json_is_invalid_output(cli):
    for mode in ("no_message", "not_json", "garbage"):
        outcome, _ = cli(mode)
        assert type(outcome) is AIInvalidOutput, mode


def test_missing_binary_is_unavailable_and_names_codex(tmp_path):
    provider = CodexCliProvider(str(tmp_path / "no-such-codex"), "gpt-6.2-sol")
    with pytest.raises(AIUnavailable) as err:
        provider.complete_json(REQ)
    assert err.value.code == "provider_unavailable" and "Codex CLI not found" in err.value.user_message
    assert err.value.maybe_sent is False
    status = provider.check()
    assert status.ok is False and "not found" in status.detail


def test_not_logged_in_and_401_tell_the_user_to_run_codex_login(cli):
    for mode in ("not_logged_in", "auth"):
        outcome, _ = cli(mode)
        assert type(outcome) is AIAuthError, mode
        assert "`docker compose exec jobhunt codex login --device-auth`" in outcome.user_message


@pytest.mark.parametrize("text", [
    "Not logged in. Run `codex login` or set CODEX_API_KEY.",
    "unexpected status 401 Unauthorized: Missing bearer or basic authentication in header",
    "Your access token could not be refreshed because your refresh token has expired. Please log out and sign in again.",
    "Your access token could not be refreshed. Please log out and sign in again.",
])
def test_real_auth_messages_are_auth_errors(text):
    with pytest.raises(AIAuthError):
        CodexCliProvider._raise_failure(text)


@pytest.mark.parametrize("text", [
    "unexpected status 500 Internal Server Error: Unknown error, request id: req_8401f2",
    "unexpected status 502 Bad Gateway: Unknown error, cf-ray: 94012ab401c",
    "stream disconnected before completion: see your login page for plans",
    "unexpected status 400 Bad Request: the field 'login' is invalid",
])
def test_other_failures_that_mention_401_or_login_are_not_auth_errors(text):
    with pytest.raises(AIUnavailable):
        CodexCliProvider._raise_failure(text)


def test_a_full_context_window_is_not_a_cut_off_answer_and_a_content_filter_is_a_refusal():
    with pytest.raises(AIUnavailable):
        CodexCliProvider._raise_failure("Codex ran out of room in the model's context window. Start a new thread "
                                        "or clear earlier history before retrying.")
    with pytest.raises(AIRefused):
        CodexCliProvider._raise_failure("stream disconnected before completion: Incomplete response returned, "
                                        "reason: content_filter")
    with pytest.raises(AITruncated):
        CodexCliProvider._raise_failure("Incomplete response returned, reason: max_output_tokens")


def test_a_system_prompt_too_long_for_one_argument_is_a_clear_error_and_nothing_runs(cli):
    from dataclasses import replace
    outcome, seen = cli(req=replace(REQ, system="x" * 140_000))
    assert type(outcome) is AIUnavailable and outcome.maybe_sent is False
    assert "too long" in outcome.user_message and seen is None


def test_a_plan_without_codex_is_an_auth_error_that_says_so(cli):
    outcome, _ = cli("not_in_plan")
    assert type(outcome) is AIAuthError and "does not include Codex" in outcome.user_message


def test_usage_limit_is_rate_limited(cli):
    outcome, _ = cli("rate")
    assert type(outcome) is AIRateLimited and "ChatGPT plan" in outcome.user_message


def test_refusal_and_truncation(cli):
    assert type(cli("refusal")[0]) is AIRefused
    assert type(cli("truncated")[0]) is AITruncated


def test_other_failures_are_unavailable_with_a_short_stderr(cli):
    outcome, _ = cli("crash")
    assert type(outcome) is AIUnavailable and outcome.maybe_sent is True
    assert "Segmentation fault in module xyz" in outcome.user_message and len(outcome.user_message) < 420


def test_timeout_is_mapped(cli):
    outcome, _ = cli("slow", timeout=0.4)
    assert type(outcome) is AITimeout


def test_check_reports_the_version_without_a_model_call(tmp_path, monkeypatch):
    monkeypatch.setenv("FAKE_CODEX_RECORD", str(tmp_path / "never.json"))
    monkeypatch.setenv("FAKE_CODEX_MODE", "structured")
    status = CodexCliProvider(FAKE, "gpt-6.2-sol").check()
    assert status.ok is True and status.detail == "Codex CLI 0.160.0 · gpt-6.2-sol"
    assert not (tmp_path / "never.json").exists()                       # only --version was run
    monkeypatch.setenv("FAKE_CODEX_MODE", "broken_version")
    assert CodexCliProvider(FAKE, "gpt-6.2-sol").check().ok is False


def test_ask_gets_a_validated_model_through_the_cli(monkeypatch):
    monkeypatch.setenv("FAKE_CODEX_MODE", "structured")
    monkeypatch.setenv("FAKE_CODEX_ANSWER", json.dumps(GOOD))
    recipe, result = ask(CodexCliProvider(FAKE, "gpt-6.2-sol"), "recipe", "s", "u", Recipe)
    assert recipe.title == "Soup" and result.model == "gpt-6.2-sol"


def test_factory_builds_the_codex_adapter_with_the_configured_binary_and_model():
    provider = provider_factory(Config(provider="codex_cli", model="gpt-6-luna"), codex_bin=FAKE)
    assert (provider.name, provider.model, provider.bin) == ("codex_cli", "gpt-6-luna", FAKE)


def test_the_daily_budget_counts_codex_requests(tmp_path, clock, monkeypatch):
    from jobhunt.budget import AIBudgetReached, AiBudget, BudgetedProvider
    from jobhunt.store import Store
    monkeypatch.setenv("FAKE_CODEX_MODE", "structured")
    budget = AiBudget(Store(tmp_path / "b.db"), limit=lambda: 1, today=lambda: clock().date())
    provider = BudgetedProvider(CodexCliProvider(FAKE, "gpt-6.2-sol"), budget)
    assert provider.complete_json(REQ).data == {"ok": True}
    assert budget.usage()["used"] == 1
    with pytest.raises(AIBudgetReached):
        provider.complete_json(REQ)
