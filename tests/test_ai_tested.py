"""T86 (UX W-10) — S2: Settings says what is true about the AI connection. Choosing "Use my Claude subscription"
showed CONNECTED at once — the CLI was found, but whether the login works is only known after a test."""
from tests.test_api_settings import KEY, cli_client
from tests.test_setup import steps


def proven(client) -> bool:
    return client.get("/api/settings").json()["ai_tested"]


def test_a_chosen_provider_is_not_tested_until_a_test_succeeded(paths, clock, monkeypatch, tmp_path):
    client = cli_client(paths, clock, monkeypatch, tmp_path)
    assert proven(client) is False
    assert client.post("/api/settings/test", json={}).json()["ok"] is True
    assert proven(client) is True
    client.put("/api/settings", json={"model": "claude-sonnet-5-5"})          # another model of the same login
    assert proven(client) is True


def test_a_failed_test_proves_nothing(paths, clock, monkeypatch, tmp_path):
    client = cli_client(paths, clock, monkeypatch, tmp_path, mode="auth")
    assert client.post("/api/settings/test", json={}).json()["ok"] is False
    assert proven(client) is False


def test_another_provider_or_another_key_has_to_be_tested_again(paths, clock, monkeypatch, tmp_path):
    client = cli_client(paths, clock, monkeypatch, tmp_path)
    client.post("/api/settings/test", json={})
    assert proven(client) is True
    client.put("/api/settings", json={"provider": "anthropic", "anthropic_api_key": KEY})
    assert proven(client) is False
    client.put("/api/settings", json={"provider": "claude_cli"})
    assert proven(client) is False                                             # what was proved is not remembered across a change


def test_tested_can_not_be_set_from_outside(client):
    assert client.put("/api/settings", json={"ai_tested": "claude_cli"}).status_code == 422


def test_setup_card_names_the_provider_as_the_user_knows_it(paths, clock, monkeypatch, tmp_path):
    client = cli_client(paths, clock, monkeypatch, tmp_path)
    assert steps(client)["ai"]["detail"] == "Connected: your Claude subscription · claude-opus-5-5"
