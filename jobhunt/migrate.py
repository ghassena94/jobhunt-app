"""`python -m jobhunt migrate` — once, for an install from before the data/ folder: everything into data/.

An older JobHunt kept its settings and secrets in `~/.jobhunt`, the mailbox password (on a Mac) in the Keychain, and
read the CV repo from `../jobHunt`. From now on the app works only from `data/` (see `config.Paths`). This copies:

    ~/.jobhunt/config.json             → data/settings/config.json (0600; keys the app no longer has are left out)
    the Keychain's mailbox password    → into that file, when the file has none (macOS only; `--no-keychain` skips it)
    ~/.jobhunt/inbox_token, alerts_state.json → data/settings/
    ../jobHunt (without .git)          → data/cv_repo
    an old data folder (`--from-data`) → data/ (the database by SQLite's backup, the CVs and letters as files)

Nothing is moved or deleted: the old places stay as they were. Each step copies only what is not there yet, so a second
run changes nothing. No secret is printed.
"""
from __future__ import annotations

import argparse
import json
import shutil
import sqlite3
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from .config import Config, ConfigStore, Paths, _chmod, private_dir
from .workspace import has_bank

KEYCHAIN_SERVICE, KEYCHAIN_ACCOUNT = "JobHunt", "gmail-app-password"
SETTINGS_FILES = ("inbox_token", "alerts_state.json")
SKIP_IN_CV_REPO = {".git", "node_modules", ".DS_Store"}
DB_FILES = {"jobhunt.db", "jobhunt.db-wal", "jobhunt.db-shm"}


@dataclass
class Report:
    lines: list[tuple[str, str]] = field(default_factory=list)

    def add(self, what: str, outcome: str) -> None:
        self.lines.append((what, outcome))

    @property
    def changed(self) -> bool:
        return any(outcome.startswith("copied") for _, outcome in self.lines)

    def text(self) -> str:
        return "\n".join(f"  {what:<28} {outcome}" for what, outcome in self.lines)


def keychain_reader(security_bin: str = "security") -> Callable[[], str | None]:
    """The mailbox password an older JobHunt kept in the macOS Keychain — read once, never written or deleted."""
    def read() -> str | None:
        if not shutil.which(security_bin):
            return None
        try:
            done = subprocess.run([security_bin, "find-generic-password", "-s", KEYCHAIN_SERVICE, "-a", KEYCHAIN_ACCOUNT, "-w"],
                                  capture_output=True, text=True, timeout=30, stdin=subprocess.DEVNULL)
        except (OSError, subprocess.TimeoutExpired):
            return None
        return (done.stdout.strip() or None) if done.returncode == 0 else None
    return read


def _old_config(old_home: Path) -> tuple[Config | None, dict]:
    """The old config.json as the app reads it now (unknown keys left out), and the raw keys. The old file is only
    read — ConfigStore would rewrite it."""
    try:
        raw = json.loads((old_home / "config.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None, {}
    if not isinstance(raw, dict):
        return None, {}
    try:
        return Config.model_validate({k: v for k, v in raw.items() if k in Config.model_fields}), raw
    except ValueError:
        return None, raw


def _copy_settings(target: Paths, old_home: Path, keychain: Callable[[], str | None] | None, report: Report) -> None:
    store = ConfigStore(target.home)
    old, _ = _old_config(old_home)
    if store.path.is_file():
        report.add("settings", "already there")
    elif old is None:
        report.add("settings", f"nothing to copy (no config.json in {old_home})")
    else:
        store._write(old.model_copy(update={"profile_confirmed": True}))     # the owner's Profile is the defaults
        report.add("settings", f"copied from {old_home / 'config.json'}")
    saved = store.load()
    if saved.gmail_address and not saved.gmail_app_password and keychain is not None:
        password = keychain()
        if password:
            store.update(gmail_app_password=password)
            report.add("mailbox password", "copied from the macOS Keychain")
        else:
            report.add("mailbox password", "not in the Keychain — enter it once in Settings → Job alerts")
    elif saved.gmail_app_password:
        report.add("mailbox password", "already there")
    for name in SETTINGS_FILES:
        source, dest = old_home / name, target.home / name
        if dest.exists():
            report.add(name, "already there")
        elif source.is_file():
            private_dir(target.home)
            shutil.copy2(source, dest)
            _chmod(dest, 0o600)
            report.add(name, "copied")


def _copy_cv_repo(target: Paths, old_cv_repo: Path, report: Report) -> None:
    dest = target.cv_repo
    if has_bank(dest) or (dest.is_dir() and any(dest.iterdir())):
        report.add("CV repo", f"already there ({dest})")
        return
    if not old_cv_repo.is_dir():
        report.add("CV repo", f"nothing to copy (no folder {old_cv_repo})")
        return
    shutil.copytree(old_cv_repo, dest, ignore=lambda _, names: [n for n in names if n in SKIP_IN_CV_REPO],
                    symlinks=True, dirs_exist_ok=True)
    report.add("CV repo", f"copied from {old_cv_repo} (without .git)")


def _copy_data(target: Paths, old_data: Path | None, report: Report) -> None:
    if old_data is None:
        return
    if old_data.resolve() == target.data_dir.resolve():
        report.add("database", "already in place")
        return
    if target.db_path.exists():
        report.add("database", "already there")
        return
    if not (old_data / "jobhunt.db").is_file():
        report.add("database", f"nothing to copy (no jobhunt.db in {old_data})")
        return
    target.data_dir.mkdir(parents=True, exist_ok=True)
    for entry in old_data.iterdir():                  # the CVs and letters the app made, and its other files
        if entry.name in DB_FILES or entry.name in {"settings", "cv_repo", "home"}:
            continue
        dest = target.data_dir / entry.name
        if dest.exists():
            continue
        if entry.is_dir():
            shutil.copytree(entry, dest, symlinks=True)
        else:
            shutil.copy2(entry, dest)
    source, copy = sqlite3.connect(old_data / "jobhunt.db"), sqlite3.connect(target.db_path)
    try:
        source.backup(copy)                           # consistent even with a write-ahead log beside it
    finally:
        source.close(), copy.close()
    report.add("database", f"copied from {old_data}")


def migrate(target: Paths, *, old_home: Path, old_cv_repo: Path | None = None, old_data: Path | None = None,
            keychain: Callable[[], str | None] | None = None) -> Report:
    """Copy what an older install kept outside data/ into `target` (see the module). Safe to run again."""
    report = Report()
    target.data_dir.mkdir(parents=True, exist_ok=True)
    _copy_data(target, old_data, report)
    _copy_settings(target, old_home, keychain, report)
    if old_cv_repo is None:
        old, raw = _old_config(old_home)
        chosen = raw.get("cv_repo") if isinstance(raw.get("cv_repo"), str) else None
        old_cv_repo = Path(chosen).expanduser() if chosen else target.app_root.parent / "jobHunt"
    _copy_cv_repo(target, old_cv_repo, report)
    return report


def main(argv: list[str], env: dict, app_root: Path) -> int:
    parser = argparse.ArgumentParser(prog="python -m jobhunt migrate",
                                     description="Copy the settings, secrets and CV repo of an older install into data/.")
    parser.add_argument("--from-home", type=Path, default=Path(env.get("HOME") or Path.home()) / ".jobhunt",
                        help="the old settings folder (default: ~/.jobhunt)")
    parser.add_argument("--from-cv-repo", type=Path, default=None,
                        help="the old CV repo (default: the path the old settings name, else ../jobHunt)")
    parser.add_argument("--from-data", type=Path, default=None,
                        help="an old data folder whose database should be copied (default: none — data/ is already in place)")
    parser.add_argument("--no-keychain", action="store_true", help="do not read the mailbox password from the macOS Keychain")
    args = parser.parse_args(argv)
    target = Paths.from_env(env, app_root=app_root)
    keychain = None if args.no_keychain or sys.platform != "darwin" else keychain_reader()
    report = migrate(target, old_home=args.from_home.expanduser(), old_cv_repo=args.from_cv_repo and args.from_cv_repo.expanduser(),
                     old_data=args.from_data and args.from_data.expanduser(), keychain=keychain)
    print(f"JobHunt data folder: {target.data_dir}\n{report.text()}")
    print("Done — the old folders were not changed." if report.changed else "Nothing to do — everything is already in data/.")
    return 0
