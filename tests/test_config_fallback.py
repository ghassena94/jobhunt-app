"""A config.json with one invalid value (an unknown provider, a bad student level, a hand edit) is not a broken
file: only that field falls back to its default; the API key, the mailbox password and every valid value stay —
also through the next save, which writes the whole file."""
import json

import pytest

from jobhunt.config import ConfigStore

KEY = "sk-ant-api03-TESTKEY0123456789abcdefa1b2"
PASSWORD = "abcd efgh ijkl mnop"
SAVED = {"provider": "anthropic", "anthropic_api_key": KEY, "gmail_address": "me@example.org",
         "gmail_app_password": PASSWORD, "weekly_goal": 9, "student_level": "Bachelor", "alert_places": ["Munich"]}


@pytest.mark.parametrize("bad, default", [({"provider": "gemini_cli"}, ("provider", None)),
                                          ({"student_level": "PhD"}, ("student_level", "Master")),
                                          ({"weekly_goal": "seven"}, ("weekly_goal", 5)),
                                          ({"default_language": "fr", "ai_tested": "nobody"}, ("default_language", "auto"))])
def test_an_invalid_field_falls_back_alone_and_the_secrets_survive_the_next_save(tmp_path, bad, default):
    home = tmp_path / "home"
    home.mkdir()
    (home / "config.json").write_text(json.dumps({**SAVED, **bad}))
    store = ConfigStore(home)
    config = store.load()
    field, value = default
    assert getattr(config, field) == value
    kept = {k: v for k, v in SAVED.items() if k not in bad}
    assert {k: getattr(config, k) for k in kept} == kept
    store.update(auto_analyse=False)                                    # any save writes the whole file
    on_disk = json.loads((home / "config.json").read_text())
    assert (on_disk["anthropic_api_key"], on_disk["gmail_app_password"], on_disk["gmail_address"]) == (
        KEY, PASSWORD, "me@example.org")
    assert {k: on_disk[k] for k in kept} == kept and on_disk[field] == value


def test_a_file_that_is_not_a_settings_object_still_gives_the_defaults(tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    for text in ("{not json", "[1, 2]", '"a string"'):
        (home / "config.json").write_text(text)
        assert ConfigStore(home).load().provider is None
