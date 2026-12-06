"""Shared by smoke.py and screenshot.py: boot the real server on throwaway state, talk to it, read PNGs.

The server is `./run.sh` on a free port with the fake provider, a temp data dir, a temp home and a
temp copy of the fixture CV repo — nothing of the user's is read or written.
"""
from __future__ import annotations

import json
import os
import shutil
import signal
import socket
import struct
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import zlib
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FIXTURE_REPO = ROOT / "tests" / "fixtures" / "cv_repo"
FIXTURE_REPORTS = ROOT / "tests" / "fixtures" / "reports"
FIXTURE_IMPORT = ROOT / "tests" / "fixtures" / "import"


class Failure(Exception):
    """A check failed; the message is the readable reason."""


def step(text: str) -> None:
    print(f"  ✓ {text}", flush=True)


def main(run) -> None:
    """Run a script body: exit 0, or 1 with the reason on one line."""
    try:
        run()
    except Failure as exc:
        print(f"\nFAILED: {exc}", file=sys.stderr)
        sys.exit(1)
    except Exception as exc:                      # a readable reason, not a traceback
        print(f"\nFAILED: {type(exc).__name__}: {exc}", file=sys.stderr)
        sys.exit(1)


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Server:
    """`with Server() as server:` — the app on http://127.0.0.1:<port> with throwaway state."""

    def __init__(self, git: bool = False, provider: str | None = "fake", budget: int | None = 0, fresh: bool = False,
                 now: str | None = None, fact_check: bool | None = True) -> None:
        # T185: the scripts check the never-invent rule, so they switch it on; None: the app's default (off)
        self.fact_check = fact_check
        self.now = now                    # T170: the moment the process's clock stands at (JOBHUNT_NOW); None: the real clock
        # fresh (iteration 11): a new install — no CV repo anywhere; `self.overleaf` is a bare repository that stands in
        # for an Overleaf project (branch master, one main.tex in moderncv). Nothing of the user's is near it.
        self.fresh = fresh
        self.git = git                    # make the temp CV repo a git repository with a local bare remote
        # T59: a scripted session makes far more than 40 AI requests (to the fake provider), so the daily budget is
        # switched off in the temp home; the scripts set a limit where they check it. None: the app's default.
        self.budget = budget
        self.provider = provider          # None: a first start — no AI connected (T49)
        self.tmp = Path(tempfile.mkdtemp(prefix="jobhunt-smoke-"))
        self.remote = self.tmp / "remote.git"
        self.overleaf = self.tmp / "overleaf" / "64f0c2a9b1d3e45f67a8b9c0"
        self.cv_repo = self.tmp / "cv_repo"
        self.port = free_port()
        self.base = f"http://127.0.0.1:{self.port}"
        self.proc: subprocess.Popen | None = None
        self.log = self.tmp / "server.log"

    def __enter__(self) -> "Server":
        if not self.fresh:
            shutil.copytree(FIXTURE_REPO, self.cv_repo)
            self._leads_of_the_retired_lists()
        shutil.copytree(FIXTURE_REPORTS, self.tmp / "reports")
        env = {k: v for k, v in os.environ.items() if not k.startswith(("JOBHUNT_", "ANTHROPIC_"))}
        env.update(GIT_CONFIG_GLOBAL="/dev/null", GIT_CONFIG_NOSYSTEM="1")       # the user's git config plays no part
        self.git_env = env.copy()
        if self.git:                      # everything stays inside the temp dir: no real remote is ever contacted
            self.run_git(self.tmp, "init", "-q", "--bare", "-b", "main", str(self.remote))
            for args in (("init", "-q", "-b", "main"), ("config", "user.name", "Alex Example"),
                         ("config", "user.email", "alex@example.com"), ("add", "-A"),
                         ("commit", "-q", "-m", "CV repo"), ("remote", "add", "origin", str(self.remote)),
                         ("push", "-q", "-u", "origin", "main")):
                self.run_git(self.cv_repo, *args)
        if self.fresh:
            self.overleaf.parent.mkdir(parents=True)
            seed = self.tmp / "overleaf-seed"
            seed.mkdir()
            shutil.copy(FIXTURE_IMPORT / "moderncv.tex", seed / "main.tex")
            self.run_git(self.tmp, "init", "-q", "--bare", "-b", "master", str(self.overleaf))
            for args in (("init", "-q", "-b", "master"), ("add", "-A"),
                         ("-c", "user.name=Jane Doe", "-c", "user.email=jane@example.org", "commit", "-q", "-m", "Created in Overleaf"),
                         ("push", "-q", str(self.overleaf), "master")):
                self.run_git(seed, *args)
        else:
            env.update(JOBHUNT_CV_REPO=str(self.cv_repo))
        env.update(JOBHUNT_PORT=str(self.port), JOBHUNT_KEYCHAIN="0",          # the real Keychain is never touched
                   JOBHUNT_DATA_DIR=str(self.tmp / "data"), JOBHUNT_HOME=str(self.tmp / "home"),
                   JOBHUNT_REPORTS_DIR=str(self.tmp / "reports"), JOBHUNT_NO_FETCH="1",
                   JOBHUNT_NO_REVEAL="1")
        if self.provider:
            env.update(JOBHUNT_PROVIDER=self.provider)
        if self.now:
            env.update(JOBHUNT_NOW=self.now)
        saved = {} if self.budget is None else {"ai_daily_budget": self.budget}
        if self.fact_check:               # T190: the app never checks facts — only the strict-mode smoke sections turn it on
            env.update(JOBHUNT_TEST_STRICT_FACTS="1")
        if self.fresh:                    # the default folder (../jobHunt beside the app) must not be what a fresh start finds
            saved["cv_repo"] = str(self.tmp / "no-cv-yet")
        if saved:
            home = self.tmp / "home"
            home.mkdir(mode=0o700, exist_ok=True)
            (home / "config.json").write_text(json.dumps(saved), encoding="utf-8")
        self.env = env
        try:
            self._start()
        except Failure:
            self.__exit__(None, None, None)
            raise
        return self

    def _leads_of_the_retired_lists(self) -> None:
        """T202: the app no longer reads job_leads.md / job_leads_remote.md; their leads are in the store already —
        as on the user's Mac — before the server starts."""
        sys.path.insert(0, str(ROOT))
        from jobhunt.clock import stamp
        from jobhunt.leads.importer import LIST_FILES, RETIRED_FILES, import_all
        from jobhunt.store import Store
        now = datetime.fromisoformat(self.now) if self.now else datetime.now(timezone.utc)
        if now.tzinfo is None:
            now = now.replace(tzinfo=timezone.utc)
        import_all(self.cv_repo, Store(self.tmp / "data" / "jobhunt.db"), now.date(), now=stamp(now),
                   lists={**LIST_FILES, **RETIRED_FILES})

    def _start(self) -> None:
        with open(self.log, "a") as log:
            self.proc = subprocess.Popen([str(ROOT / "run.sh")], cwd=ROOT, env=self.env, stdout=log, stderr=log,
                                         stdin=subprocess.DEVNULL, start_new_session=True)
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline:
            if self.proc.poll() is not None:
                raise Failure(f"the server exited at start:\n{self.log.read_text()[-1500:]}")
            try:
                if self.get("/api/health").get("ok"):
                    return
            except (urllib.error.URLError, ConnectionError, Failure):
                time.sleep(0.2)
        raise Failure(f"the server did not answer on {self.base} within 60 s:\n{self.log.read_text()[-1500:]}")

    def _stop(self, hard: bool = False) -> None:
        if self.proc and self.proc.poll() is None:
            try:
                os.killpg(self.proc.pid, signal.SIGKILL if hard else signal.SIGTERM)
                self.proc.wait(timeout=10)
            except (ProcessLookupError, subprocess.TimeoutExpired):
                try:
                    os.killpg(self.proc.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass

    def restart(self, hard: bool = True, while_down=None) -> None:
        """Stop the process — `hard`: killed at once, as when the laptop dies — and start it again on
        the same data dir, home and CV repo. `while_down()` runs in between (to age stored state)."""
        self._stop(hard=hard)
        if while_down is not None:
            while_down()
        self._start()

    def age_pack_queue(self, hours: float) -> dict:
        """Server stopped: make the stored shortlist queue look as if its last change was `hours` ago
        (T51 — the app was closed and opened again later). Returns the stored view."""
        import json
        import sqlite3
        from datetime import datetime, timedelta, timezone
        db = sqlite3.connect(self.tmp / "data" / "jobhunt.db")
        try:
            (value,) = db.execute("SELECT value FROM app_state WHERE key = 'pack_queue'").fetchone()
            view = json.loads(value)
            view["touched_at"] = (datetime.now(timezone.utc) - timedelta(hours=hours)).isoformat(timespec="seconds")
            db.execute("UPDATE app_state SET value = ? WHERE key = 'pack_queue'", (json.dumps(view),))
            db.commit()
        finally:
            db.close()
        return view

    def __exit__(self, *exc) -> None:
        self._stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_git(self, cwd: Path, *args: str) -> str:
        done = subprocess.run(["git", *args], cwd=cwd, env=self.git_env, capture_output=True, text=True)
        if done.returncode != 0:
            raise Failure(f"git {' '.join(args)} failed: {done.stderr.strip()[:300]}")
        return done.stdout

    # ---- HTTP (stdlib only) --------------------------------------------------------------
    def request(self, method: str, path: str, body: dict | None = None) -> tuple[int, dict, bytes]:
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(self.base + path, data=data, method=method,
                                     headers={"X-JobHunt": "1", "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=30) as response:
                return response.status, dict(response.headers), response.read()
        except urllib.error.HTTPError as err:
            return err.code, dict(err.headers), err.read()

    def call(self, method: str, path: str, body: dict | None = None, expect: int = 200) -> dict:
        status, _, raw = self.request(method, path, body)
        if status != expect:
            raise Failure(f"{method} {path} answered {status}, expected {expect}: {raw[:300].decode(errors='replace')}")
        return json.loads(raw)

    def get(self, path: str) -> dict:
        return self.call("GET", path)

    def make_cv(self, lead_id: int, timeout: float = 180, **body) -> dict:
        """Start a CV run, poll it like the browser does, return the finished version."""
        run_id = self.call("POST", f"/api/leads/{lead_id}/cv-runs", body, expect=202)["run_id"]
        deadline, stages = time.monotonic() + timeout, []
        while True:
            run = self.get(f"/api/cv-runs/{run_id}")
            if run["stage"] not in stages:
                stages.append(run["stage"])
            if run["status"] == "done":
                version = self.get(f"/api/cv-versions/{run['version_id']}")
                version["stages_seen"] = stages
                return version
            if run["status"] == "failed":
                raise Failure(f"the CV run failed: {run['error']['code']} — {run['error']['message'][:600]}")
            if time.monotonic() > deadline:
                raise Failure(f"the CV run was still '{run['stage']}' after {timeout:.0f} s")
            time.sleep(0.3)


    def apply_pack(self, lead_id: int, timeout: float = 180, **body) -> dict:
        """Start an apply-pack run and poll it to the end; the finished run with the stages seen."""
        run_id = self.call("POST", f"/api/leads/{lead_id}/apply-pack", body, expect=202)["run_id"]
        deadline, stages = time.monotonic() + timeout, []
        while True:
            run = self.get(f"/api/cv-runs/{run_id}")
            if run["stage"] not in stages:
                stages.append(run["stage"])
            if run["status"] in ("done", "failed"):
                return {**run, "stages_seen": stages}
            if time.monotonic() > deadline:
                raise Failure(f"the apply-pack run was still '{run['stage']}' after {timeout:.0f} s")
            time.sleep(0.2)

    def remember_board(self, kind: str, slug: str, fixture: str) -> str:
        """T183: put a job board's recorded listing (tests/fixtures/ats) into the temp database's day cache, as if the
        board had been asked a moment ago — the scripted process never uses the network (JOBHUNT_NO_FETCH), so this is
        how a search finds something. Returns the listing's address."""
        import sqlite3
        sys.path.insert(0, str(ROOT))
        from jobhunt import careers
        provider = careers._BY_KIND[kind]
        url = provider.listing(slug)
        offers = careers.parse_offers(kind, slug, (ROOT / "tests" / "fixtures" / "ats" / fixture).read_text(encoding="utf-8"))
        at = self.now or datetime.now(timezone.utc).isoformat(timespec="seconds")
        robots = "{0.scheme}://{0.netloc}/robots.txt".format(urllib.parse.urlsplit(url))
        with sqlite3.connect(self.tmp / "data" / "jobhunt.db", timeout=10) as db:
            for key, value in ((robots, {"status": 404, "text": ""}), (url, {"status": "board", "offers": offers})):
                db.execute("INSERT OR REPLACE INTO web_cache(url, at, value) VALUES (?, ?, ?)", (key, at, json.dumps(value, ensure_ascii=False)))
        return url

    def wait_for(self, what: str, ready, timeout: float = 30):
        """Poll `ready()` until it returns something true."""
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            value = ready()
            if value:
                return value
            time.sleep(0.2)
        raise Failure(f"{what} did not happen within {timeout:.0f} s")


# ---- PNG (enough to read one pixel; no imaging library) ------------------------------------------

def png_pixel(png: bytes, x: int, y: int) -> tuple[int, int, int]:
    """RGB of pixel (x, y) of an 8-bit RGB/RGBA, non-interlaced PNG (what Chrome writes)."""
    if png[:8] != b"\x89PNG\r\n\x1a\n":
        raise Failure("not a PNG file")
    pos, idat, header = 8, b"", None
    while pos < len(png):
        length, kind = struct.unpack(">I4s", png[pos:pos + 8])
        chunk = png[pos + 8:pos + 8 + length]
        if kind == b"IHDR":
            header = struct.unpack(">IIBBBBB", chunk)
        elif kind == b"IDAT":
            idat += chunk
        pos += 12 + length
    if header is None:
        raise Failure("PNG without a header")
    width, height, depth, colour, _, _, interlace = header
    if depth != 8 or colour not in (2, 6) or interlace:
        raise Failure(f"unsupported PNG format (depth {depth}, colour type {colour})")
    if not (0 <= x < width and 0 <= y < height):
        raise Failure(f"pixel ({x}, {y}) is outside the {width}×{height} image")
    bpp = 4 if colour == 6 else 3
    stride = width * bpp
    raw = zlib.decompressobj().decompress(idat, (stride + 1) * (y + 1))
    previous = bytearray(stride)
    for row in range(y + 1):
        start = row * (stride + 1)
        kind, line = raw[start], bytearray(raw[start + 1:start + 1 + stride])
        for i in range(stride):
            left = line[i - bpp] if i >= bpp else 0
            up = previous[i]
            upper_left = previous[i - bpp] if i >= bpp else 0
            if kind == 1:
                line[i] = (line[i] + left) & 255
            elif kind == 2:
                line[i] = (line[i] + up) & 255
            elif kind == 3:
                line[i] = (line[i] + (left + up) // 2) & 255
            elif kind == 4:
                p = left + up - upper_left
                pa, pb, pc = abs(p - left), abs(p - up), abs(p - upper_left)
                line[i] = (line[i] + (left if pa <= pb and pa <= pc else up if pb <= pc else upper_left)) & 255
        previous = line
    return tuple(previous[x * bpp:x * bpp + 3])


def png_size(png: bytes) -> tuple[int, int]:
    return struct.unpack(">II", png[16:24])
