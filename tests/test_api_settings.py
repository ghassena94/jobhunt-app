"""Settings over HTTP: key handling, model choice, connection test, health."""
import logging
import shutil
import stat

from tests.conftest import make_client, make_deps
from tests.helpers import KEY, cli_client, codex_client


def mode(path) -> int:
    return stat.S_IMODE(path.stat().st_mode)


def test_saved_key_is_private_on_disk_and_masked_everywhere_else(client, paths, caplog):
    with caplog.at_level(logging.DEBUG):
        put = client.put("/api/settings", json={"provider": "anthropic", "anthropic_api_key": KEY})
        assert put.status_code == 200
        bodies = [put.text, client.get("/api/settings").text, client.get("/api/meta").text,
                  client.post("/api/settings/test", json={}).text, client.get("/api/settings/health").text,
                  client.put("/api/settings", json={"model": "nope"}).text,
                  client.put("/api/settings", json={"anthropic_api_key": KEY + "!!"}).text]
        logging.getLogger("jobhunt").warning("settings saved for %s", KEY)
    assert mode(paths.home) == 0o700 and mode(paths.home / "config.json") == 0o600
    assert KEY in (paths.home / "config.json").read_text()
    settings = client.get("/api/settings").json()
    assert settings["has_key"] is True and settings["key_hint"] == "sk-ant-…a1b2" and settings["key_source"] == "config"
    assert settings["provider"] == "anthropic" and "anthropic_api_key" not in settings
    for text in bodies + [caplog.text]:
        assert KEY not in text and "TESTKEY" not in text


def test_empty_key_deletes_it_and_the_environment_key_takes_over(paths, clock):
    env_key = "sk-ant-api03-FROMENV0123456789abcdefzz99"
    client = make_client(make_deps(paths, clock, env={"ANTHROPIC_API_KEY": env_key}))
    assert client.get("/api/settings").json()["key_source"] == "env"
    client.put("/api/settings", json={"anthropic_api_key": KEY})
    assert client.get("/api/settings").json()["key_source"] == "config"
    after = client.put("/api/settings", json={"anthropic_api_key": ""}).json()
    assert (after["key_source"], after["key_hint"], after["has_key"]) == ("env", "sk-ant-…zz99", True)
    assert "FROMENV" not in (paths.home / "config.json").read_text()


def test_model_select_offers_exactly_the_three_models_and_rejects_others(client):
    settings = client.get("/api/settings").json()
    assert settings["models"] == ["claude-fable-5-2", "claude-opus-5-5", "claude-sonnet-5-5"]
    assert settings["model"] == "claude-fable-5-2"
    assert client.put("/api/settings", json={"model": "claude-opus-5-5"}).json()["model"] == "claude-opus-5-5"
    r = client.put("/api/settings", json={"model": "claude-2"})
    assert r.status_code == 422 and r.json()["error"]["code"] == "invalid_request"
    assert client.get("/api/settings").json()["model"] == "claude-opus-5-5"
    assert client.put("/api/settings", json={"provider": "openai"}).status_code == 422
    assert client.put("/api/settings", json={"colour": "blue"}).status_code == 422


def test_malformed_key_is_rejected_without_being_echoed(client):
    r = client.put("/api/settings", json={"anthropic_api_key": "hunter2-secret"})
    assert r.status_code == 422 and "hunter2" not in r.text
    assert client.get("/api/settings").json()["has_key"] is False


def test_chosen_provider_is_what_meta_reports(paths, clock):
    client = make_client(make_deps(paths, clock, provider_override=None))
    assert client.get("/api/meta").json()["provider"]["connected"] is False
    client.put("/api/settings", json={"provider": "anthropic"})
    assert client.get("/api/meta").json()["provider"] == {
        "connected": False, "name": None, "model": None, "detail": "No Anthropic API key saved — open Settings"}
    client.put("/api/settings", json={"anthropic_api_key": KEY, "model": "claude-sonnet-5-5"})
    assert client.get("/api/meta").json()["provider"] == {
        "connected": True, "name": "anthropic", "model": "claude-sonnet-5-5",
        "detail": "Anthropic API key · claude-sonnet-5-5"}
    client.put("/api/settings", json={"provider": None})
    assert client.get("/api/meta").json()["provider"]["connected"] is False


def test_connection_test_makes_one_round_trip(client, deps):
    from jobhunt.ai.fake import FakeProvider
    provider = FakeProvider()
    deps.provider_factory = lambda: provider
    r = client.post("/api/settings/test", json={})
    assert r.status_code == 200 and r.json() == {"ok": True, "provider": "fake", "model": "fake-1",
                                                "fallback_used": False, "message": "Connection works."}
    assert [(q.task, q.effort) for q in provider.requests] == [("ping", "low")]


def test_connection_test_reports_an_actionable_error(paths, clock, deps):
    from jobhunt.ai import AIAuthError
    from jobhunt.ai.fake import FakeProvider
    none = make_client(make_deps(paths, clock, provider_override=None))
    assert none.post("/api/settings/test", json={}).json() == {
        "ok": False, "code": "no_provider", "message": "No AI connected — open Settings"}
    deps.provider_factory = lambda: FakeProvider([AIAuthError("Anthropic rejected the API key — check it in Settings.")])
    assert make_client(deps).post("/api/settings/test", json={}).json() == {
        "ok": False, "code": "provider_auth", "message": "Anthropic rejected the API key — check it in Settings."}


def test_health_shows_the_profile_per_category_and_the_tools(client, cv_repo):
    health = client.get("/api/settings/health").json()
    assert health["cv_repo"] == {"path": str(cv_repo), "ok": True, "pinned": False, "remote": None}
    assert [p["category"] for p in health["profiles"]] == ["technical", "hybrid", "business"]
    technical = health["profiles"][0]
    assert technical["ok"] is True and technical["error"] is None
    assert (technical["bullets"], technical["alternatives"], technical["base_bullets"]) == (23, 8, 15)
    assert [e["bullets"] for e in technical["entries"]] == [1, 4, 6, 7, 3, 1, 1]
    assert health["tools"]["tectonic"]["ok"] is bool(shutil.which("tectonic"))
    assert set(health["tools"]) == {"tectonic", "claude", "codex"}


def test_health_names_the_file_and_line_of_a_bank_error(client, cv_repo):
    bank = cv_repo / "master_cv.tex"
    bank.write_text(bank.read_text().replace("\\item Built AI agents", "\\item \\unknownmacro{x} Built AI agents"))
    profile = client.get("/api/settings/health").json()["profiles"][0]
    assert profile["ok"] is False and "master_cv.tex" in profile["error"] and "unknownmacro" in profile["error"]


def test_cv_repo_setting_moves_the_app_to_another_repo(client, cv_repo, tmp_path):
    other = tmp_path / "other_repo"
    shutil.copytree(cv_repo, other)
    r = client.put("/api/settings", json={"cv_repo": str(tmp_path / "missing")})
    assert r.status_code == 422 and "no folder at that path" in r.json()["error"]["message"]
    assert client.put("/api/settings", json={"cv_repo": "relative/folder"}).status_code == 422
    assert client.put("/api/settings", json={"cv_repo": str(other)}).json()["cv_repo"] == str(other)
    assert client.get("/api/meta").json()["cv_repo"]["path"] == str(other)
    assert len(client.get("/api/leads").json()["leads"]) == 16            # the jobs live in the database, not the repo
    assert client.put("/api/settings", json={"cv_repo": ""}).json()["cv_repo"] is None
    assert client.get("/api/meta").json()["cv_repo"]["path"] == str(cv_repo)


# ---- "Use my Claude subscription" (the fake `claude` executable) ---------------------------------



def test_claude_subscription_is_connected_when_the_cli_answers_its_version(paths, clock, monkeypatch, tmp_path):
    client = cli_client(paths, clock, monkeypatch, tmp_path)
    assert client.get("/api/meta").json()["provider"] == {
        "connected": True, "name": "claude_cli", "model": "claude-opus-5-5",
        "detail": "Claude Code CLI 2.1.332 · claude-opus-5-5"}
    claude = client.get("/api/settings/health").json()["tools"]["claude"]
    assert claude["ok"] is True and claude["version"] == "2.1.332"
    assert client.post("/api/settings/test", json={}).json()["ok"] is True


def test_claude_subscription_not_logged_in_is_an_actionable_test_result(paths, clock, monkeypatch, tmp_path):
    client = cli_client(paths, clock, monkeypatch, tmp_path, mode="auth")
    result = client.post("/api/settings/test", json={}).json()
    assert (result["ok"], result["code"]) == (False, "provider_auth")
    assert "run `claude`" in result["message"] and "/login" in result["message"]


def test_missing_cli_is_reported_in_meta_and_health(paths, clock, tmp_path):
    import dataclasses
    client = make_client(make_deps(dataclasses.replace(paths, claude_bin=str(tmp_path / "nope")), clock,
                                   provider_override=None))
    client.put("/api/settings", json={"provider": "claude_cli"})
    provider = client.get("/api/meta").json()["provider"]
    assert provider["connected"] is False and "not found" in provider["detail"]
    assert client.get("/api/settings/health").json()["tools"]["claude"]["ok"] is False


def test_make_cv_runs_through_the_claude_cli(paths, clock, monkeypatch, tmp_path, cv_repo):
    import json

    from jobhunt.profile import load_profile
    from tests.helpers import lead_of
    draft = load_profile(cv_repo, "technical").base_draft.model_dump()
    draft["rationale"] = "Kept the base CV."
    client = cli_client(paths, clock, monkeypatch, tmp_path, answer=draft)
    lead_id = lead_of(client, "Northwind AG")["id"]
    client.put(f"/api/leads/{lead_id}/posting", json={"text": "We need Odoo."})
    run_id = client.post(f"/api/leads/{lead_id}/cv-runs", json={"comment": "emphasize Odoo"}).json()["run_id"]
    run = client.get(f"/api/cv-runs/{run_id}").json()
    assert (run["status"], run["provider"], run["error"]) == ("done", "claude_cli", None)
    version = client.get(f"/api/cv-versions/{run['version_id']}").json()
    assert version["model"] == "claude-fable-5-2" and version["draft"]["rationale"] == "Kept the base CV."
    seen = json.loads((tmp_path / "claude-record.json").read_text())
    assert "<posting>\nWe need Odoo.\n</posting>" in seen["stdin"] and "<bank>" in seen["argv"][seen["argv"].index("--system-prompt") + 1]


# ---- "Use my ChatGPT subscription" (the fake `codex` executable) ---------------------------------

def test_chatgpt_subscription_offers_the_codex_models_and_switching_back_gives_claude_ones(paths, clock, monkeypatch, tmp_path):
    client = codex_client(paths, clock, monkeypatch, tmp_path)
    settings = client.get("/api/settings").json()
    assert settings["provider"] == "codex_cli" and settings["model"] == "gpt-6.2-sol"      # its own default
    assert settings["models"] == ["gpt-6.2-sol", "gpt-6.3-astra", "gpt-6-luna"]
    assert client.put("/api/settings", json={"model": "gpt-6.3-astra"}).json()["model"] == "gpt-6.3-astra"
    r = client.put("/api/settings", json={"model": "claude-opus-5-5"})                      # not a Codex model
    assert r.status_code == 422 and "gpt-6.2-sol" in r.json()["error"]["message"]
    back = client.put("/api/settings", json={"provider": "claude_cli"}).json()
    assert back["model"] == "claude-fable-5-2" and back["models"][0] == "claude-fable-5-2"
    assert client.put("/api/settings", json={"provider": "codex_cli", "model": "claude-opus-5-5"}).status_code == 422


def test_chatgpt_subscription_is_connected_when_codex_answers_its_version(paths, clock, monkeypatch, tmp_path):
    client = codex_client(paths, clock, monkeypatch, tmp_path)
    assert client.get("/api/meta").json()["provider"] == {
        "connected": True, "name": "codex_cli", "model": "gpt-6.2-sol", "detail": "Codex CLI 0.160.0 · gpt-6.2-sol"}
    codex = client.get("/api/settings/health").json()["tools"]["codex"]
    assert codex["ok"] is True and codex["version"] == "0.160.0"
    assert client.get("/api/settings").json()["ai_tested"] is False
    result = client.post("/api/settings/test", json={}).json()
    assert (result["ok"], result["provider"], result["model"]) == (True, "codex_cli", "gpt-6.2-sol")
    assert client.get("/api/settings").json()["ai_tested"] is True


def test_chatgpt_subscription_not_logged_in_is_an_actionable_test_result(paths, clock, monkeypatch, tmp_path):
    client = codex_client(paths, clock, monkeypatch, tmp_path, mode="not_logged_in")
    result = client.post("/api/settings/test", json={}).json()
    assert (result["ok"], result["code"]) == (False, "provider_auth") and "codex login --device-auth" in result["message"]
    assert client.get("/api/settings").json()["ai_tested"] is False


def test_missing_codex_is_reported_in_meta_and_health(paths, clock, tmp_path):
    import dataclasses
    client = make_client(make_deps(dataclasses.replace(paths, codex_bin=str(tmp_path / "nope")), clock,
                                   provider_override=None))
    client.put("/api/settings", json={"provider": "codex_cli"})
    provider = client.get("/api/meta").json()["provider"]
    assert provider["connected"] is False and "not found" in provider["detail"]
    codex = client.get("/api/settings/health").json()["tools"]["codex"]
    assert codex["ok"] is False and "ChatGPT subscription" in codex["detail"]


def test_setup_card_names_the_chatgpt_subscription(paths, clock, monkeypatch, tmp_path):
    from tests.helpers import steps
    client = codex_client(paths, clock, monkeypatch, tmp_path)
    assert steps(client)["ai"]["detail"] == "Connected: your ChatGPT subscription · gpt-6.2-sol"


def test_make_cv_runs_through_the_codex_cli(paths, clock, monkeypatch, tmp_path, cv_repo):
    import json

    from jobhunt.profile import load_profile
    from tests.helpers import lead_of
    draft = load_profile(cv_repo, "technical").base_draft.model_dump()
    draft["rationale"] = "Kept the base CV."
    client = codex_client(paths, clock, monkeypatch, tmp_path, answer=draft)
    lead_id = lead_of(client, "Northwind AG")["id"]
    client.put(f"/api/leads/{lead_id}/posting", json={"text": "We need Odoo."})
    run_id = client.post(f"/api/leads/{lead_id}/cv-runs", json={"comment": "emphasize Odoo"}).json()["run_id"]
    run = client.get(f"/api/cv-runs/{run_id}").json()
    assert (run["status"], run["provider"], run["error"]) == ("done", "codex_cli", None)
    assert client.get(f"/api/cv-versions/{run['version_id']}").json()["model"] == "gpt-6.2-sol"
    seen = json.loads((tmp_path / "codex-record.json").read_text())
    assert "<posting>\nWe need Odoo.\n</posting>" in seen["stdin"]
    assert any(arg.startswith("developer_instructions=") and "<bank>" in arg for arg in seen["argv"])
