"""T90 — the Git token of the CV workspace: one place (Keychain, else config.json 0600), never an argument,
never a log line, never an answer. The Keychain is a stand-in binary: no test touches the real one."""
import logging
import stat
from pathlib import Path

import pytest

from jobhunt.config import ConfigStore, install_log_redaction, redact, token_hint
from jobhunt.secrets import FileTokens, KeychainTokens, PreferKeychain, clean_token, default_tokens

FAKE_SECURITY = str(Path(__file__).parent / "fake_bin" / "security")
TOKEN = "olp_Ab3dEf6hIj9kLmN0pQrStUvWxYz12345"


@pytest.fixture
def keychain_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("FAKE_KEYCHAIN_DIR", str(tmp_path / "keychain"))
    return tmp_path / "keychain"


def test_keychain_set_get_delete(keychain_dir):
    tokens = KeychainTokens(FAKE_SECURITY)
    assert tokens.get() is None and tokens.where() is None
    assert tokens.set(TOKEN) == "keychain"
    assert tokens.get() == TOKEN and tokens.where() == "keychain"
    tokens.set(TOKEN + "x")                                         # a new token replaces the old one
    assert tokens.get() == TOKEN + "x"
    tokens.delete()
    assert tokens.get() is None


def test_the_token_is_never_an_argument(keychain_dir):
    KeychainTokens(FAKE_SECURITY).set(TOKEN)
    assert TOKEN not in (keychain_dir / "argv.log").read_text()     # it went in on standard input


def test_file_tokens_are_private_and_not_in_the_public_view(tmp_path):
    config = ConfigStore(tmp_path / "home")
    tokens = FileTokens(config)
    assert tokens.set(TOKEN) == "config"
    assert tokens.get() == TOKEN and tokens.where() == "config"
    assert stat.S_IMODE((tmp_path / "home" / "config.json").stat().st_mode) == 0o600
    assert TOKEN not in str(config.public_view()) and TOKEN not in repr(config.load())
    tokens.delete()
    assert tokens.get() is None and "olp_" not in (tmp_path / "home" / "config.json").read_text()


def test_keychain_is_preferred_and_the_file_stays_clean(tmp_path, keychain_dir):
    config = ConfigStore(tmp_path / "home")
    FileTokens(config).set("olp_AnOlderTokenFromTheFile123")
    tokens = PreferKeychain(KeychainTokens(FAKE_SECURITY), FileTokens(config))
    assert tokens.get() == "olp_AnOlderTokenFromTheFile123"
    assert tokens.set(TOKEN) == "keychain"
    assert config.load().git_token is None                          # one place only
    assert tokens.get() == TOKEN and tokens.where() == "keychain"
    tokens.delete()
    assert tokens.get() is None


def test_a_keychain_that_refuses_falls_back_to_the_file(tmp_path, keychain_dir, monkeypatch, caplog):
    monkeypatch.setenv("FAKE_KEYCHAIN_MODE", "refuse")
    config = ConfigStore(tmp_path / "home")
    tokens = PreferKeychain(KeychainTokens(FAKE_SECURITY), FileTokens(config))
    with caplog.at_level(logging.WARNING, logger="jobhunt"):
        assert tokens.set(TOKEN) == "config"
    assert tokens.get() == TOKEN and tokens.where() == "config"
    assert TOKEN not in caplog.text


def test_a_token_with_signs_the_keychain_line_can_not_take_goes_to_the_file(tmp_path, keychain_dir):
    odd = "tok'en\"with$odd;signs"
    tokens = PreferKeychain(KeychainTokens(FAKE_SECURITY), FileTokens(ConfigStore(tmp_path / "home")))
    assert tokens.set(odd) == "config" and tokens.get() == odd
    assert odd not in (keychain_dir / "argv.log").read_text()


def test_default_store(paths, keychain_dir):
    import dataclasses
    config = ConfigStore(paths.home)
    assert isinstance(default_tokens(paths, config), FileTokens)                  # tests: the Keychain is off
    on = dataclasses.replace(paths, keychain=True, security_bin=FAKE_SECURITY)
    assert isinstance(default_tokens(on, config), PreferKeychain)
    missing = dataclasses.replace(paths, keychain=True, security_bin="/nonexistent/security")
    assert isinstance(default_tokens(missing, config), FileTokens)                # not a Mac: the file


@pytest.mark.parametrize("bad", ["", "short", "two words here", "line\nbreak-token-123", None])
def test_what_is_not_a_token(bad):
    with pytest.raises(ValueError) as err:
        clean_token(bad)
    assert not bad or bad not in str(err.value)


def test_hint_and_redaction(tmp_path, caplog):
    assert token_hint(TOKEN) == "olp_…2345" and TOKEN[4:-4] not in token_hint(TOKEN)
    assert token_hint("short") == "…"
    assert TOKEN not in redact(f"fatal: Authentication failed for {TOKEN}")
    FileTokens(ConfigStore(tmp_path / "home")).set("ghp-style_token.without~prefix")       # any shape, once the app holds it
    install_log_redaction()
    with caplog.at_level(logging.INFO):
        logging.getLogger("jobhunt").info("pushing with %s and %s", TOKEN, "ghp-style_token.without~prefix")
    assert TOKEN not in caplog.text and "ghp-style_token" not in caplog.text
