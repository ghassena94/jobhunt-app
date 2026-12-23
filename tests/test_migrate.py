"""`python -m jobhunt migrate`: an install from before the data/ folder (settings and secrets in ~/.jobhunt, the
mailbox password in the macOS Keychain, the CV repo in ../jobHunt) is copied into data/ once. The old places are
never changed, a second run changes nothing, and no secret is printed."""
import json
import os
import stat
import subprocess
import sys
from pathlib import Path

from jobhunt.config import ConfigStore, Paths
from jobhunt.migrate import migrate
from tests.conftest import FIXTURE_REPO, FixedClock, make_client, make_deps
from tests.helpers import lead_of, snapshot

KEY = "sk-ant-api03-TESTKEY0123456789abcdefa1b2"
PASSWORD = "abcdEFGHijklMNOP"
APP = Path(__file__).resolve().parent.parent


def old_install(root: Path) -> dict[str, Path]:
    """The owner's layout before: ~/.jobhunt, ../jobHunt (a git clone) and data/ with the database."""
    import shutil

    from jobhunt.clock import stamp
    from jobhunt.store import Store
    from tests.conftest import NOW
    from tests.seed import seed_leads
    home = root / "home" / ".jobhunt"
    home.mkdir(parents=True)
    (home / "config.json").write_text(json.dumps({
        "provider": "anthropic", "anthropic_api_key": KEY, "model": "claude-opus-5-5", "cv_repo": str(root / "jobHunt"),
        "gmail_address": "me@gmail.com", "pull_on_start": True, "alert_places": ["Berlin", "Potsdam"], "weekly_goal": 7,
        "git_token": "olp_OldTokenOldTokenOldToken1234"}))
    (home / "inbox_token").write_text("an-inbox-token-of-the-old-install\n")
    (home / "alerts_state.json").write_text(json.dumps({"last": {"at": "2026-12-01T08:00:00Z"}}))
    repo = root / "jobHunt"
    shutil.copytree(FIXTURE_REPO, repo)
    (repo / ".git").mkdir()
    (repo / ".git" / "HEAD").write_text("ref: refs/heads/main\n")
    data = root / "jobhunt-app" / "data"
    seed_leads(Store(data / "jobhunt.db"), stamp(NOW))
    (data / "cv" / "1").mkdir(parents=True)
    (data / "cv" / "1" / "v1.pdf").write_bytes(b"%PDF-1.4 a cv")
    return {"home": home, "repo": repo, "data": data, "app": root / "jobhunt-app"}


def keychain(password=PASSWORD):
    calls = []

    def read():
        calls.append(1)
        return password
    read.calls = calls
    return read


def test_the_old_settings_secrets_and_cv_repo_end_up_in_data_and_the_old_places_stay(tmp_path):
    old = old_install(tmp_path)
    before = {name: snapshot(path) for name, path in old.items() if name in ("home", "repo")}
    target = Paths.from_env({}, app_root=old["app"])
    report = migrate(target, old_home=old["home"], keychain=keychain())
    assert report.changed

    config = ConfigStore(target.home).load()
    assert (config.provider, config.anthropic_api_key, config.model, config.weekly_goal) == ("anthropic", KEY, "claude-opus-5-5", 7)
    assert (config.gmail_address, config.gmail_app_password) == ("me@gmail.com", PASSWORD)    # from the Keychain
    assert config.alert_places == ["Berlin", "Potsdam"]
    saved = json.loads((target.home / "config.json").read_text())
    assert not {"cv_repo", "pull_on_start", "git_token"} & set(saved)
    mode = lambda p: stat.S_IMODE(p.stat().st_mode)
    assert mode(target.home) == 0o700 and all(mode(p) == 0o600 for p in target.home.iterdir())
    assert (target.home / "inbox_token").read_text() == "an-inbox-token-of-the-old-install\n"
    assert (target.home / "alerts_state.json").is_file()

    assert target.cv_repo == old["data"] / "cv_repo"
    assert snapshot(target.cv_repo) == {k: v for k, v in snapshot(old["repo"]).items() if not k.startswith(".git/")}
    assert not (target.cv_repo / ".git").exists()
    assert {name: snapshot(path) for name, path in old.items() if name in ("home", "repo")} == before   # nothing changed there
    assert KEY not in report.text() and PASSWORD not in report.text()

    import dataclasses
    client = make_client(make_deps(dataclasses.replace(target, tectonic_bin=sys.executable), FixedClock()))
    assert len(client.get("/api/leads").json()["leads"]) == 16                    # the jobs, from the same database
    assert client.get("/api/settings/health").json()["cv_repo"]["ok"] is True     # the bank, from data/cv_repo
    assert client.get("/api/alerts").json()["connected"] is True                  # the mailbox, with its password
    assert lead_of(client, "Northwind AG")
    assert config.profile_confirmed is True                                       # the owner's Profile is the defaults
    assert client.get("/api/meta").json()["setup"]["needed"] is False             # no first-run card for the owner


def test_running_it_twice_changes_nothing(tmp_path):
    old = old_install(tmp_path)
    target = Paths.from_env({}, app_root=old["app"])
    migrate(target, old_home=old["home"], keychain=keychain())
    first = snapshot(target.data_dir)
    again = keychain()
    report = migrate(target, old_home=old["home"], keychain=again)
    assert not report.changed and again.calls == []                    # the password is there: the Keychain is not asked
    assert snapshot(target.data_dir) == first


def test_settings_already_in_data_are_never_overwritten(tmp_path):
    old = old_install(tmp_path)
    target = Paths.from_env({}, app_root=old["app"])
    ConfigStore(target.home).update(weekly_goal=2)
    migrate(target, old_home=old["home"], keychain=keychain(None))
    assert ConfigStore(target.home).load().weekly_goal == 2


def test_a_database_in_another_data_folder_is_copied(tmp_path):
    old = old_install(tmp_path)
    target = Paths.from_env({"JOBHUNT_DATA_DIR": str(tmp_path / "new-data")}, app_root=old["app"])
    report = migrate(target, old_home=old["home"], old_data=old["data"])
    assert ("database", f"copied from {old['data']}") in report.lines
    assert (target.data_dir / "cv" / "1" / "v1.pdf").read_bytes() == b"%PDF-1.4 a cv"
    from jobhunt.store import Store
    assert len(Store(target.db_path).list_leads()) == 16
    assert not migrate(target, old_home=old["home"], old_data=old["data"]).changed


def test_a_fresh_machine_has_nothing_to_migrate(tmp_path):
    target = Paths.from_env({}, app_root=tmp_path / "jobhunt-app")
    report = migrate(target, old_home=tmp_path / "no-home", keychain=keychain())
    assert not report.changed and not (target.home / "config.json").exists()


def test_the_command_line_prints_no_secret(tmp_path):
    old = old_install(tmp_path)
    env = {**os.environ, "HOME": str(tmp_path / "home"), "JOBHUNT_DATA_DIR": str(old["data"])}
    env.pop("JOBHUNT_HOME", None), env.pop("JOBHUNT_CV_REPO", None)
    done = subprocess.run([sys.executable, "-m", "jobhunt", "migrate", "--no-keychain", "--from-cv-repo", str(old["repo"])],
                          cwd=APP, env=env, capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stderr
    assert "CV repo" in done.stdout and "copied" in done.stdout
    assert KEY not in done.stdout + done.stderr and "olp_" not in done.stdout + done.stderr
    assert (old["data"] / "cv_repo" / "master_cv.tex").is_file()
