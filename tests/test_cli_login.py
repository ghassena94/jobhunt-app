"""#51: log in to Claude Code and Codex from the app — the CLI's link, Claude's code passed on, the end reported.

The CLIs are stand-in scripts that print what the real ones print (Claude Code 2.1.357, Codex 0.180.0).
"""
from __future__ import annotations

import dataclasses
import stat
import sys
import time
from pathlib import Path

from jobhunt.ai.login import plain
from tests.conftest import make_client, make_deps

CLAUDE = r'''
import sys
print("Opening browser to sign in…\nIf the browser didn't open, visit:")
url = "https://claude.ai/oauth/authorize?z-abc123"
sys.stdout.write("\x1b]8;;" + url + "\x07" + url + "\x1b]8;;\x07\nPaste code here if prompted > ")
sys.stdout.flush()
code = sys.stdin.readline().strip()
if code == "good-code#state":
    print("Login successful.")
    sys.exit(0)
print("Couldn't log in: That code wasn't accepted. Sign in again to get a new code.")
sys.exit(1)
'''

CODEX = r'''
import sys, time
print("\nFollow these steps to sign in with ChatGPT using device code authorization:\n\n"
      "1. Open this link in your browser and sign in to your account\n   \x1b[94mhttps://auth.openai.com/codex/device\x1b[0m\n\n"
      "2. Enter this one-time code \x1b[90m(expires in 15 minutes)\x1b[0m\n   \x1b[94mI7MS-1GY6S\x1b[0m\n", flush=True)
time.sleep(0.5)
print("Successfully logged in")
'''

SILENT = "import time\ntime.sleep(60)\n"


def _cli(tmp_path: Path, name: str, body: str) -> str:
    path = tmp_path / name
    path.write_text(f"#!{sys.executable}\n{body}", encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IEXEC)
    return str(path)


def _client(paths, clock, tmp_path, claude=CLAUDE, codex=CODEX):
    deps = make_deps(dataclasses.replace(paths, claude_bin=_cli(tmp_path, "claude", claude),
                                         codex_bin=_cli(tmp_path, "codex", codex)), clock)
    return make_client(deps), deps


def _until(client, provider, states, seconds=10):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        view = client.get(f"/api/settings/login/{provider}").json()
        if view["state"] in states:
            return view
        time.sleep(0.1)
    return view


def test_terminal_escapes_are_dropped_but_a_link_keeps_its_text():
    assert plain("\x1b]8;;https://x.example\x07https://x.example\x1b]8;;\x07 \x1b[94mAB12-CD34\x1b[0m") == \
        "https://x.example AB12-CD34"


def test_claude_shows_the_link_and_a_right_code_logs_in(paths, clock, tmp_path):
    client, deps = _client(paths, clock, tmp_path)
    started = client.post("/api/settings/login/claude_cli").json()
    assert started["state"] == "waiting" and started["needs_code"]
    assert started["url"] == "https://claude.ai/oauth/authorize?z-abc123"
    done = client.post("/api/settings/login/claude_cli/code", json={"code": "  good-code#state "}).json()
    assert done["state"] == "done" and "Test connection" in done["message"]
    deps.logins.stop_all()


def test_claude_a_wrong_code_says_why(paths, clock, tmp_path):
    client, _ = _client(paths, clock, tmp_path)
    client.post("/api/settings/login/claude_cli")
    failed = client.post("/api/settings/login/claude_cli/code", json={"code": "wrong"}).json()
    assert failed["state"] == "failed" and failed["message"].startswith("The login did not go through: Couldn't log in")
    assert "wrong" not in failed["message"] and "prompted" not in failed["message"]


def test_a_code_of_two_lines_or_without_a_login_is_refused(paths, clock, tmp_path):
    client, deps = _client(paths, clock, tmp_path)
    assert client.post("/api/settings/login/claude_cli/code", json={"code": "x"}).status_code == 409
    client.post("/api/settings/login/claude_cli")
    assert client.post("/api/settings/login/claude_cli/code", json={"code": "a\nb"}).status_code == 409
    assert client.get("/api/settings/login/claude_cli").json()["state"] == "waiting"      # still waiting for a good one
    deps.logins.stop_all()


def test_codex_shows_the_link_and_the_one_time_code_and_ends_by_itself(paths, clock, tmp_path):
    client, _ = _client(paths, clock, tmp_path)
    started = client.post("/api/settings/login/codex_cli").json()
    assert started["state"] == "waiting" and not started["needs_code"]
    assert (started["url"], started["device_code"]) == ("https://auth.openai.com/codex/device", "I7MS-1GY6S")
    assert _until(client, "codex_cli", {"done"})["state"] == "done"


def test_cancel_stops_the_cli_and_a_new_login_replaces_the_old(paths, clock, tmp_path):
    client, deps = _client(paths, clock, tmp_path)
    first = deps.logins.start("claude_cli")
    client.post("/api/settings/login/claude_cli")
    assert first.state == "cancelled" and first.proc.wait(5) is not None
    assert client.delete("/api/settings/login/claude_cli").json()["state"] == "cancelled"
    assert client.get("/api/settings/login/claude_cli").json()["state"] == "cancelled"


def test_a_cli_that_shows_no_link_is_stopped(paths, clock, tmp_path, monkeypatch):
    monkeypatch.setattr("jobhunt.ai.login.WAIT_LINK_S", 0.5)
    client, deps = _client(paths, clock, tmp_path, claude=SILENT)
    view = client.post("/api/settings/login/claude_cli").json()
    assert view["state"] == "cancelled" and "did not show a sign-in link" in view["message"]
    assert deps.logins.get("claude_cli").proc.wait(5) is not None


def test_a_missing_cli_and_an_unknown_provider(paths, clock, tmp_path):
    client = make_client(make_deps(dataclasses.replace(paths, claude_bin=str(tmp_path / "nope")), clock))
    view = client.post("/api/settings/login/claude_cli").json()
    assert view["state"] == "failed" and "could not be started" in view["message"]
    assert client.post("/api/settings/login/anthropic").status_code == 404
    assert client.get("/api/settings/login/codex_cli").json()["state"] == "none"
