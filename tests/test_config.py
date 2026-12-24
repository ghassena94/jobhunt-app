"""ConfigStore in a temp home: file modes, atomic update, masking, env fallback."""
import json
import logging
import stat

import pytest

from jobhunt.config import ConfigStore, install_log_redaction

KEY = "sk-ant-api03-TESTKEY0123456789abcdefa1b2"


def mode(path) -> int:
    return stat.S_IMODE(path.stat().st_mode)


def test_defaults_when_nothing_is_saved(tmp_path):
    store = ConfigStore(tmp_path / "home")
    config = store.load()
    assert (config.provider, config.anthropic_api_key, config.model) == (None, None, "claude-fable-5-2")
    assert store.public_view() == {"provider": None, "model": "claude-fable-5-2", "has_key": False,
                                   "key_hint": None, "key_source": "none",
                                   "alert_places": ["Berlin", "Potsdam", "Teltow"], "alert_remote": True,
                                   "remote_country": "Germany", "max_hours": 20, "languages": ["German", "English"], "student_level": "Master", "auto_analyse": True, "ai_daily_budget": 40, "weekly_goal": 5, "default_language": "auto", "ai_tested": False,
                                   "cv_layout": {"link_labels": {}, "section_titles": {}, "contact": {}}, "gmail_address": None,
                                   "application_facts": {"earliest_start": "", "hours_per_week": "", "pay": "", "notice": "", "remote": ""}}
    assert not (tmp_path / "home").exists()                    # reading creates nothing


def test_update_writes_a_private_file_in_a_private_dir(tmp_path):
    home = tmp_path / "home"
    store = ConfigStore(home)
    config = store.update(provider="anthropic", anthropic_api_key=KEY)
    assert config.anthropic_api_key == KEY and config.provider == "anthropic"
    assert mode(home) == 0o700 and mode(home / "config.json") == 0o600
    assert json.loads((home / "config.json").read_text()) == {
        "provider": "anthropic", "anthropic_api_key": KEY, "model": "claude-fable-5-2",
        "alert_places": ["Berlin", "Potsdam", "Teltow"], "alert_remote": True,
        "remote_country": "Germany", "max_hours": 20, "languages": ["German", "English"], "student_level": "Master",
        "auto_analyse": True, "application_facts": {}, "ai_daily_budget": 40, "weekly_goal": 5,
        "default_language": "auto", "ai_tested": None,
        "profile_confirmed": False, "cv_layout": {"link_labels": {}, "section_titles": {}, "contact": {}}, "gmail_address": None, "gmail_app_password": None}
    assert [p.name for p in home.iterdir()] == ["config.json"]   # no temp file left behind
    assert ConfigStore(home).load() == config                    # a new store reads the same


def test_a_config_file_with_the_old_fact_check_switches_still_loads(tmp_path):
    home = tmp_path / "home"
    home.mkdir(mode=0o700)
    (home / "config.json").write_text(json.dumps({"fact_check": True, "strict_names": True, "weekly_goal": 3}))
    (home / "config.json").chmod(0o600)
    store = ConfigStore(home)
    assert store.load().weekly_goal == 3
    assert "fact_check" not in store.public_view() and "strict_names" not in store.public_view()
    store.update(weekly_goal=4)
    saved = json.loads((home / "config.json").read_text())
    assert saved["weekly_goal"] == 4 and "fact_check" not in saved and "strict_names" not in saved


def test_an_old_config_with_the_removed_git_and_workspace_keys_loads_and_drops_them(tmp_path):
    """Settings the app no longer has (the Git token, the Overleaf workspace, the fact-check switches) load without
    error, never show, and are gone from the file after the next save."""
    home = tmp_path / "home"
    home.mkdir(mode=0o700)
    old = {"git_token": "olp_Ab3dEf6hIj9kLmN0pQrStUvWxYz12345",
           "workspace": {"kind": "overleaf", "url": "https://git.overleaf.com/0123456789abcdef01234567"},
           "fact_check": True, "strict_names": False, "weekly_goal": 3, "cv_repo": str(tmp_path / "cv")}
    (home / "config.json").write_text(json.dumps(old))
    (home / "config.json").chmod(0o600)
    store = ConfigStore(home)
    config = store.load()
    assert config.weekly_goal == 3
    removed = {"git_token", "workspace", "fact_check", "strict_names"}
    assert not removed & set(store.public_view()) and "olp_" not in str(store.public_view()) + repr(config)
    store.update(weekly_goal=4)
    saved = json.loads((home / "config.json").read_text())
    assert saved["weekly_goal"] == 4 and "cv_repo" not in saved
    assert not removed & set(saved) and "olp_" not in (home / "config.json").read_text()


def test_update_changes_only_what_is_given_and_tightens_loose_modes(tmp_path):
    home = tmp_path / "home"
    store = ConfigStore(home)
    store.update(provider="anthropic", anthropic_api_key=KEY)
    (home / "config.json").chmod(0o644)
    home.chmod(0o755)
    config = store.update(model="claude-opus-5-5")
    assert (config.provider, config.anthropic_api_key, config.model) == ("anthropic", KEY, "claude-opus-5-5")
    assert mode(home) == 0o700 and mode(home / "config.json") == 0o600


def test_public_view_and_repr_never_contain_the_key(tmp_path):
    store = ConfigStore(tmp_path / "home")
    config = store.update(provider="anthropic", anthropic_api_key=KEY)
    view = store.public_view()
    assert view["has_key"] is True and view["key_hint"] == "sk-ant-…a1b2" and view["key_source"] == "config"
    assert "anthropic_api_key" not in view
    for text in (json.dumps(view), repr(config), str(config), f"{config}"):
        assert KEY not in text and "TESTKEY" not in text


def test_empty_key_deletes_it(tmp_path):
    store = ConfigStore(tmp_path / "home")
    store.update(provider="anthropic", anthropic_api_key=KEY)
    config = store.update(anthropic_api_key="")
    assert config.anthropic_api_key is None
    assert store.public_view()["has_key"] is False and store.public_view()["key_source"] == "none"
    assert KEY not in (tmp_path / "home" / "config.json").read_text()


def test_environment_key_is_used_when_none_is_saved_and_is_never_written(tmp_path):
    env_key = "sk-ant-api03-FROMENV0123456789abcdefzz99"
    store = ConfigStore(tmp_path / "home", env={"ANTHROPIC_API_KEY": env_key})
    assert store.load().anthropic_api_key == env_key
    assert store.public_view()["key_source"] == "env" and store.public_view()["key_hint"] == "sk-ant-…zz99"
    store.update(provider="anthropic")
    assert "FROMENV" not in (tmp_path / "home" / "config.json").read_text()
    store.update(anthropic_api_key=KEY)                          # a saved key wins over the environment
    assert store.load().anthropic_api_key == KEY and store.public_view()["key_source"] == "config"


def test_unknown_model_provider_or_field_is_rejected_and_nothing_is_written(tmp_path):
    store = ConfigStore(tmp_path / "home")
    for bad in ({"model": "gpt-4"}, {"provider": "openai"}, {"colour": "blue"}, {"anthropic_api_key": "not-a-key"}):
        with pytest.raises(ValueError):
            store.update(**bad)
    assert not (tmp_path / "home" / "config.json").exists()


def test_broken_config_file_falls_back_to_defaults(tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    (home / "config.json").write_text("{not json")
    assert ConfigStore(home).load().provider is None


def test_log_records_have_keys_redacted(caplog):
    install_log_redaction()
    with caplog.at_level(logging.DEBUG):
        logging.getLogger("anything").warning("request failed with key %s", KEY)
        logging.getLogger("other").error(f"header x-api-key: {KEY}")
    assert KEY not in caplog.text and "TESTKEY" not in caplog.text
    assert caplog.text.count("sk-ant-***") == 2


@pytest.mark.parametrize("provider, model, fallback", [("codex_cli", "gpt-5-retired", "gpt-6.2-sol"),
                                                       ("anthropic", "claude-old-1", "claude-fable-5-2"),
                                                       ("claude_cli", "gpt-6.2-sol", "claude-fable-5-2")])
def test_a_saved_model_no_longer_listed_falls_back_to_the_default_and_keeps_every_other_value(
        tmp_path, provider, model, fallback):
    home = tmp_path / "home"
    home.mkdir()
    saved = {"provider": provider, "anthropic_api_key": KEY, "model": model, "gmail_address": "me@example.org",
             "gmail_app_password": "abcd efgh ijkl mnop", "weekly_goal": 9}
    (home / "config.json").write_text(json.dumps(saved))
    store = ConfigStore(home)
    config = store.load()
    assert (config.provider, config.model, config.anthropic_api_key, config.gmail_app_password, config.weekly_goal) == (
        provider, fallback, KEY, "abcd efgh ijkl mnop", 9)
    assert store.public_view()["model"] == fallback                  # Settings shows the model in use
    store.update(auto_analyse=False)                                  # any later save keeps the key and the password
    on_disk = json.loads((home / "config.json").read_text())
    assert (on_disk["anthropic_api_key"], on_disk["gmail_app_password"], on_disk["model"]) == (
        KEY, "abcd efgh ijkl mnop", fallback)


def test_a_bad_value_is_labelled_with_its_own_field(tmp_path):
    store = ConfigStore(tmp_path / "home")
    with pytest.raises(ValueError, match=r"^model: "):
        store.update(model="gpt-4")
    with pytest.raises(ValueError, match=r"^weekly_goal: "):
        store.update(weekly_goal=-1)
    store.update(provider="codex_cli")
    with pytest.raises(ValueError, match=r"^model: .*gpt-6.2-sol"):
        store.update(model="claude-opus-5-5")
