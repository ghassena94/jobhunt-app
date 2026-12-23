"""A secret of the app (the Google app password of the job-alert mailbox): one place, data/settings/config.json 0600
in a 0700 folder — the same on Windows, Linux and macOS (no Keychain) — never a log line, never an answer."""
import logging
import stat

from jobhunt.config import ConfigStore, install_log_redaction, redact
from jobhunt.secrets import FileTokens, gmail_passwords
from tests.conftest import make_client

TOKEN = "abcdEFGHijklMNOP"
FIELD = "gmail_app_password"


def mode(path) -> int:
    return stat.S_IMODE(path.stat().st_mode)


def test_file_tokens_are_private_and_not_in_the_public_view(tmp_path):
    config = ConfigStore(tmp_path / "home")
    tokens = FileTokens(config, FIELD)
    assert tokens.set(TOKEN) == "config"
    assert tokens.get() == TOKEN and tokens.where() == "config"
    assert mode(tmp_path / "home" / "config.json") == 0o600 and mode(tmp_path / "home") == 0o700
    assert TOKEN not in str(config.public_view()) and TOKEN not in repr(config.load())
    tokens.delete()
    assert tokens.get() is None and TOKEN not in (tmp_path / "home" / "config.json").read_text()


def test_the_mailbox_password_is_kept_in_the_settings_file(paths):
    assert isinstance(gmail_passwords(ConfigStore(paths.home)), FileTokens)


def test_secrets_written_through_the_app_are_owner_only_in_data_settings(deps):
    """The API key, the mailbox password and the bookmarklet's token: files only their owner can read."""
    from tests.helpers import FakeImap
    deps.mail_connect = FakeImap([], password=TOKEN)
    client = make_client(deps)
    assert client.put("/api/settings", json={"anthropic_api_key": "sk-ant-api03-TESTKEY0123456789abcdefa1b2"}).status_code == 200
    assert client.put("/api/alerts/account", json={"address": "me@gmail.com", "app_password": TOKEN}).status_code == 200
    assert client.get("/api/postings/inbox/bookmarklet").status_code == 200
    home = deps.paths.home
    assert mode(home) == 0o700
    assert {p.name: mode(p) for p in home.iterdir()} == {"config.json": 0o600, "inbox_token": 0o600}
    assert TOKEN not in client.get("/api/settings").text + client.get("/api/alerts").text


def test_redaction(tmp_path, caplog):
    assert "sk-ant-abc123" not in redact("failed for sk-ant-abc123")
    FileTokens(ConfigStore(tmp_path / "home"), FIELD).set("odd-style_secret.without~prefix")    # any shape, once the app holds it
    assert "odd-style_secret" not in redact("login with odd-style_secret.without~prefix")
    install_log_redaction()
    with caplog.at_level(logging.INFO):
        logging.getLogger("jobhunt").info("logging in with %s", "odd-style_secret.without~prefix")
    assert "odd-style_secret" not in caplog.text
