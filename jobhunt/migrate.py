"""`python -m jobhunt migrate` — once, for an install from before the data/ folder: everything into data/.

An older JobHunt kept its settings and secrets in `~/.jobhunt`, the mailbox password (on a Mac) in the Keychain, and
read the CV repo from `../jobHunt`. From now on the app works only from `data/` (see `config.Paths`). This copies:

    ~/.jobhunt/config.json             → data/settings/config.json (0600; keys the app no longer has, or that are no
                                         longer valid, are left out — the API key and the mailbox always go along)
    the Keychain's mailbox password    → into that file, when the file has none (macOS only; `--no-keychain` skips it)
    ~/.jobhunt/inbox_token, alerts_state.json → data/settings/
    ../jobHunt (without .git)          → data/cv_repo
    an old data folder (`--from-data`) → data/ (the database by SQLite's backup of a copy, the CVs and letters as files)

Run it before the first start. Safe anyway:
- The old places are only read: the old database is copied (with its -wal) into a temporary folder and backed up from
  there, so not a byte of jobhunt.db, -wal or -shm changes.
- Every file lands under a temporary name and is renamed when complete, so an interrupted run leaves nothing half
  written and the next run does the rest. A second run of a finished migration changes nothing.
- What the app made by itself at a first start (an empty database, default settings, its own bookmarklet token) is
  replaced. What the user already changed in data/ is never overwritten: that part is not copied, the report says
  why and what to do, and the run ends "Not finished" (exit code 1) instead of "Done".
- No secret is printed.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from pydantic import ValidationError

from .config import Config, ConfigStore, Paths, _chmod, private_dir

KEYCHAIN_SERVICE, KEYCHAIN_ACCOUNT = "JobHunt", "gmail-app-password"
SETTINGS_FILES = ("inbox_token", "alerts_state.json")
SKIP_IN_CV_REPO = {".git", "node_modules", ".DS_Store"}
DB_FILES = {"jobhunt.db", "jobhunt.db-wal", "jobhunt.db-shm"}
SECRETS = ("anthropic_api_key", "gmail_address", "gmail_app_password")
CACHE_TABLES = {"app_state", "web_cache", "company_sources", "sqlite_sequence"}   # what a first start may fill by itself
PARTIAL = ".migrating"                                  # a file being copied; renamed when complete
LEFTOVER = re.compile(r"^\..+\.[A-Za-z0-9_]{8}" + re.escape(PARTIAL) + "$")   # _write_atomic's temp name
DONE_FILE = "migrated.json"                             # data/settings: the parts a migration finished


@dataclass
class Report:
    lines: list[tuple[str, str]] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)   # the parts that were not (fully) copied

    def add(self, what: str, outcome: str) -> None:
        self.lines.append((what, outcome))

    def problem(self, what: str, outcome: str) -> None:
        self.add(what, outcome)
        self.problems.append(what)

    @property
    def changed(self) -> bool:
        return any(outcome.startswith("copied") for _, outcome in self.lines)

    @property
    def finished(self) -> bool:
        return not self.problems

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


def _done(target: Paths) -> set[str]:
    try:
        return set(json.loads((target.home / DONE_FILE).read_text(encoding="utf-8")))
    except (OSError, ValueError, TypeError):
        return set()


def _mark_done(target: Paths, part: str) -> None:
    private_dir(target.home)
    _write_atomic(target.home / DONE_FILE, json.dumps(sorted(_done(target) | {part})).encode(), private=True)


def _write_atomic(dest: Path, data: bytes, private: bool = False) -> None:
    fd, tmp = tempfile.mkstemp(dir=dest.parent, prefix=f".{dest.name}.", suffix=PARTIAL)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        if private:
            _chmod(tmp, 0o600)
        os.replace(tmp, dest)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def _copy_file_atomic(source: Path, dest: Path, private: bool = False) -> None:
    """`source` to `dest` under a temporary name, renamed when complete (its times kept)."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=dest.parent, prefix=f".{dest.name}.", suffix=PARTIAL)
    os.close(fd)
    try:
        shutil.copy2(source, tmp)
        if private:
            _chmod(tmp, 0o600)
        os.replace(tmp, dest)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def _clear_leftovers(target: Paths) -> None:
    """The temp files of a run that was killed mid-copy (its `except` never ran): hidden `.<name>.<8 chars>.migrating`
    files, and a half-written `jobhunt.db.migrating`. Only names this module makes; data/home (the container's $HOME)
    is not searched."""
    target.db_path.with_name(target.db_path.name + PARTIAL).unlink(missing_ok=True)
    for root in {target.data_dir, target.home, target.cv_repo}:
        if not root.is_dir():
            continue
        for folder, dirs, files in os.walk(root):
            if Path(folder) == target.data_dir:
                dirs[:] = [d for d in dirs if d != "home"]
            for name in files:
                if LEFTOVER.match(name):
                    (Path(folder) / name).unlink(missing_ok=True)


def _same(a: Path, b: Path) -> bool:
    try:
        return a.stat().st_size == b.stat().st_size and a.read_bytes() == b.read_bytes()
    except OSError:
        return False


@dataclass
class TreeCopy:
    copied: int = 0
    same: int = 0
    differ: list[str] = field(default_factory=list)       # files already in the target with other content: left alone
    unreadable: list[str] = field(default_factory=list)


def _copy_tree(source: Path, dest: Path, skip: set[str] = frozenset()) -> TreeCopy:
    """Every file of `source` that `dest` does not have yet, each one atomically; a file `dest` has with other content
    is left as it is and listed. An interrupted copy is completed by the next call."""
    out = TreeCopy()
    for folder, dirs, files in os.walk(source):
        dirs[:] = sorted(d for d in dirs if d not in skip and not os.path.islink(Path(folder) / d))
        here = Path(folder)
        for name in sorted(files) + sorted(d for d in os.listdir(here) if os.path.islink(here / d) and (here / d).is_dir()):
            if name in skip or name.endswith(PARTIAL):
                continue
            src = here / name
            rel = src.relative_to(source)
            target = dest / rel
            if src.is_symlink():
                if not target.is_symlink() and not target.exists():
                    target.parent.mkdir(parents=True, exist_ok=True)
                    os.symlink(os.readlink(src), target)
                    out.copied += 1
                continue
            if target.exists():
                if _same(src, target):
                    out.same += 1
                else:
                    out.differ.append(rel.as_posix())
                continue
            try:
                _copy_file_atomic(src, target)
                out.copied += 1
            except OSError:
                out.unreadable.append(rel.as_posix())
    return out


def _tree_outcome(what: str, copy: TreeCopy, origin: Path, dest: Path, report: Report, note: str = "") -> bool:
    """Says how a tree copy went; True when it is complete."""
    if copy.unreadable:
        report.problem(what, f"NOT finished: {len(copy.unreadable)} file(s) could not be read in {origin} (e.g. "
                             f"{copy.unreadable[0]}) — fix that and run the migration again")
        return False
    if copy.differ:
        report.problem(what, f"NOT copied: {len(copy.differ)} file(s) in {dest} differ from {origin} (e.g. {copy.differ[0]}) "
                             "and were left as they are — this install already has its own. Move that folder away "
                             "and run the migration again to take the old one")
        return False
    if copy.copied:
        report.add(what, f"copied from {origin}{note}")
    else:
        report.add(what, f"already there ({dest})")
    return True


def _old_config(old_home: Path) -> tuple[Config | None, dict, list[str], str | None]:
    """The old config.json as the app reads it now, the raw keys, the settings left out because they are no longer
    valid, and why the file could not be used at all (None when it could). Keys the app no longer has are left out
    without a word; an invalid one is dropped and named — the secrets always come along when they are valid. The old
    file is only read: ConfigStore would rewrite it."""
    path = old_home / "config.json"
    if not path.is_file():
        return None, {}, [], None
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return None, {}, [], f"{path} could not be read ({type(exc).__name__})"
    if not isinstance(raw, dict):
        return None, {}, [], f"{path} is not a settings object"
    known = {k: v for k, v in raw.items() if k in Config.model_fields}
    dropped: list[str] = []
    for _ in range(len(known) + 1):
        try:
            return Config.model_validate(known), raw, dropped, None
        except ValidationError as exc:
            bad = {str(e["loc"][0]) for e in exc.errors() if e["loc"] and str(e["loc"][0]) in known}
            if not bad:                                       # a rule across fields: keep only the secrets
                bad = set(known) - set(SECRETS)
                if not bad:
                    break
            dropped += sorted(bad)
            known = {k: v for k, v in known.items() if k not in bad}
    return None, raw, dropped, f"{path}: its settings are no longer valid ({', '.join(dropped) or 'all'})"


def _is_default(config: Config) -> bool:
    """Settings as a first start leaves them: nothing the user chose (a Test connection or a Profile save counts)."""
    return config.model_dump() == Config().model_dump()


def _copy_settings(target: Paths, old_home: Path, keychain: Callable[[], str | None] | None, report: Report) -> None:
    store = ConfigStore(target.home)
    old, _, dropped, broken = _old_config(old_home)
    done = "settings" in _done(target)
    if done:
        report.add("settings", "already there")
    elif broken:
        report.problem("settings", f"NOT copied: {broken}. Enter the API key and the mailbox in Settings, or fix the "
                                   "file and run the migration again")
    elif old is None:
        report.add("settings", f"nothing to copy (no config.json in {old_home})")
    elif store.path.is_file() and not _is_default(store._saved()):
        mine = store._saved()
        missing = {k: getattr(old, k) for k in SECRETS if getattr(old, k) and not getattr(mine, k)}
        if missing:
            store.update(**missing)
        report.problem("settings", f"NOT copied: {store.path} was already changed in this install, so the old settings "
                                   f"were not put over it{' (only the missing API key / mailbox were added)' if missing else ''}. "
                                   "Set them in Settings, or delete that file and run the migration again")
    else:
        store._write(old.model_copy(update={"profile_confirmed": True}))     # the owner's Profile is the defaults
        _mark_done(target, "settings")
        note = f" — without {', '.join(dropped)} (no longer valid: set again in Settings)" if dropped else ""
        report.add("settings", f"copied from {old_home / 'config.json'}{note}")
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
        if not source.is_file():
            continue
        if dest.is_file() and _same(source, dest):
            report.add(name, "already there")
        elif dest.exists() and (name != "inbox_token" or f"file:{name}" in _done(target)):
            report.problem(name, f"NOT copied: {dest} is already there with other content — delete it and run the "
                                 "migration again to take the old one")
        else:                       # the token a first start made: the old one is the one in the bookmarks bar
            replaced = dest.exists()
            private_dir(target.home)
            _copy_file_atomic(source, dest, private=True)
            _mark_done(target, f"file:{name}")
            report.add(name, "copied" + (" (over the one this install made at its first start)" if replaced else ""))


def _copy_cv_repo(target: Paths, old_cv_repo: Path, report: Report) -> None:
    if not old_cv_repo.is_dir():
        report.add("CV repo", f"nothing to copy (no folder {old_cv_repo})")
        return
    copy = _copy_tree(old_cv_repo, target.cv_repo, SKIP_IN_CV_REPO)
    _tree_outcome("CV repo", copy, old_cv_repo, target.cv_repo, report, " (without .git)")


def _empty_database(path: Path) -> bool:
    """A database the app made at a first start: no row outside its caches. Read through a copy: not even the
    -shm of a database the app has open is touched."""
    with tempfile.TemporaryDirectory() as tmp:
        copy = _readable_copy(path, Path(tmp))
        db = sqlite3.connect(copy)
        try:
            tables = [r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")]
            return all(db.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0] == 0 for t in tables if t not in CACHE_TABLES)
        finally:
            db.close()


def _readable_copy(db: Path, folder: Path) -> Path:
    """The database and its write-ahead log copied into `folder` (never its -shm, which SQLite rebuilds): what is
    opened there may be checkpointed and changed, the original never is."""
    copy = folder / db.name
    shutil.copy2(db, copy)
    wal = db.with_name(db.name + "-wal")
    if wal.is_file():
        shutil.copy2(wal, folder / wal.name)
    return copy


def _copy_database(source_db: Path, dest_db: Path) -> None:
    """A consistent copy of `source_db` (and its -wal) at `dest_db`, put in place by a rename when complete."""
    with tempfile.TemporaryDirectory() as tmp:
        copy = _readable_copy(source_db, Path(tmp))
        partial = dest_db.with_name(dest_db.name + PARTIAL)
        partial.unlink(missing_ok=True)
        source, out = sqlite3.connect(copy), sqlite3.connect(partial)
        try:
            source.backup(out)
            if out.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise sqlite3.DatabaseError("the copy of the database is damaged")
        finally:
            source.close()
            out.close()
    for extra in ("-wal", "-shm"):                     # of the empty database a first start made
        dest_db.with_name(dest_db.name + extra).unlink(missing_ok=True)
    os.replace(partial, dest_db)


def _copy_data(target: Paths, old_data: Path | None, report: Report) -> None:
    if old_data is None:
        return
    if old_data.resolve() == target.data_dir.resolve():
        report.add("database", "already in place")
        return
    if not (old_data / "jobhunt.db").is_file():
        report.add("database", f"nothing to copy (no jobhunt.db in {old_data})")
        return
    target.data_dir.mkdir(parents=True, exist_ok=True)
    if "database" in _done(target):
        report.add("database", "already there")
    elif target.db_path.exists() and not _empty_database(target.db_path):
        report.problem("database", f"NOT copied: {target.db_path} already has jobs of this install, so the old one was "
                                   "not put over it. Stop JobHunt, move that file away and run the migration again")
    else:
        _copy_database(old_data / "jobhunt.db", target.db_path)
        _mark_done(target, "database")
        report.add("database", f"copied from {old_data}")
    copy = _copy_tree(old_data, target.data_dir, DB_FILES | {"settings", "cv_repo", "home", f"jobhunt.db{PARTIAL}"})
    _tree_outcome("CVs and letters", copy, old_data, target.data_dir, report)


def migrate(target: Paths, *, old_home: Path, old_cv_repo: Path | None = None, old_data: Path | None = None,
            keychain: Callable[[], str | None] | None = None) -> Report:
    """Copy what an older install kept outside data/ into `target` (see the module). Safe to run again."""
    report = Report()
    target.data_dir.mkdir(parents=True, exist_ok=True)
    _clear_leftovers(target)
    _copy_data(target, old_data, report)
    _copy_settings(target, old_home, keychain, report)
    if old_cv_repo is None:
        _, raw, _, _ = _old_config(old_home)
        chosen = raw.get("cv_repo") if isinstance(raw.get("cv_repo"), str) else None
        old_cv_repo = Path(chosen).expanduser() if chosen else target.app_root.parent / "jobHunt"
    _copy_cv_repo(target, old_cv_repo, report)
    return report


def main(argv: list[str], env: dict, app_root: Path) -> int:
    parser = argparse.ArgumentParser(prog="python -m jobhunt migrate",
                                     description="Copy the settings, secrets and CV repo of an older install into data/. "
                                                 "Run it before the first start.")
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
    if not report.finished:
        print(f"Not finished — {len(report.problems)} part(s) were not copied: {', '.join(report.problems)} (see above). "
              "The old folders were not changed.")
        return 1
    print("Done — the old folders were not changed." if report.changed else "Nothing to do — everything is already in data/.")
    return 0
