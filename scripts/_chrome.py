"""A very small headless-Chrome driver (DevTools protocol over --remote-debugging-pipe, stdlib only).

Used by scripts/screenshot.py: open a page, wait for a selector, click, take a PNG.
"""
from __future__ import annotations

import base64
import fcntl
import json
import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

DEFAULT_CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"


class ChromeError(RuntimeError):
    pass


def chrome_binary() -> str:
    path = os.environ.get("CHROME_BIN") or DEFAULT_CHROME
    if not Path(path).exists():
        raise ChromeError(f"Chrome not found at {path} — set CHROME_BIN")
    return path


class Chrome:
    def __init__(self, width: int = 1440, height: int = 900, timeout: float = 20):
        self.timeout = timeout
        self.profile = tempfile.mkdtemp(prefix="jobhunt-chrome-")
        to_chrome_r, self._w = os.pipe()
        self._r, from_chrome_w = os.pipe()

        def wire() -> None:                       # Chrome reads commands on fd 3 and answers on fd 4
            a = fcntl.fcntl(to_chrome_r, fcntl.F_DUPFD, 10)
            b = fcntl.fcntl(from_chrome_w, fcntl.F_DUPFD, 10)
            os.dup2(a, 3)
            os.dup2(b, 4)

        self.proc = subprocess.Popen(
            [chrome_binary(), "--headless=new", "--remote-debugging-pipe", f"--user-data-dir={self.profile}",
             "--no-first-run", "--no-default-browser-check", "--disable-extensions", "--hide-scrollbars",
             "--disable-background-networking", "--disable-sync", "--disable-component-update",
             f"--window-size={width},{height}", "about:blank"],
            preexec_fn=wire, pass_fds=(3, 4), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL)
        os.close(to_chrome_r)
        os.close(from_chrome_w)
        self._buffer = b""
        self._id = 0
        self.session: str | None = None
        self.console: list[str] = []
        self.dialogs: list[str] = []            # native dialogs the page opened (each dismissed at once)
        target = self.call("Target.createTarget", url="about:blank")["targetId"]
        self.session = self.call("Target.attachToTarget", targetId=target, flatten=True)["sessionId"]
        self.call("Page.enable")
        self.call("Runtime.enable")
        self.call("Emulation.setDeviceMetricsOverride", width=width, height=height, deviceScaleFactor=1, mobile=False)

    # ---- protocol ------------------------------------------------------------------------
    def _read(self, deadline: float) -> dict:
        while b"\0" not in self._buffer:
            if time.monotonic() > deadline:
                raise ChromeError("Chrome did not answer in time")
            chunk = os.read(self._r, 1 << 16)
            if not chunk:
                raise ChromeError("Chrome exited")
            self._buffer += chunk
        raw, self._buffer = self._buffer.split(b"\0", 1)
        return json.loads(raw)

    def call(self, method: str, **params) -> dict:
        self._id += 1
        mine = self._id
        message = {"id": mine, "method": method, "params": params}
        if self.session:
            message["sessionId"] = self.session
        os.write(self._w, json.dumps(message).encode() + b"\0")
        deadline = time.monotonic() + self.timeout
        while True:
            answer = self._read(deadline)
            if answer.get("method") == "Runtime.exceptionThrown":
                details = answer["params"]["exceptionDetails"]
                self.console.append(details.get("exception", {}).get("description") or details.get("text", ""))
            elif answer.get("method") == "Page.javascriptDialogOpening":
                # T170: the app asks its questions in the page (`dialog.js`). A native alert / confirm / prompt would
                # block every further call: it is dismissed at once and reported, so a driver fails instead of hanging.
                self.dialogs.append(f"{answer['params'].get('type')}: {answer['params'].get('message', '')[:200]}")
                self._id += 1
                dismiss = {"id": self._id, "method": "Page.handleJavaScriptDialog", "params": {"accept": False}}
                if self.session:
                    dismiss["sessionId"] = self.session
                os.write(self._w, json.dumps(dismiss).encode() + b"\0")
            elif answer.get("method") == "Runtime.consoleAPICalled" and answer["params"]["type"] == "error":
                self.console.append(" ".join(str(a.get("value", a.get("description", ""))) for a in answer["params"]["args"]))
            if answer.get("id") == mine:
                if "error" in answer:
                    raise ChromeError(f"{method}: {answer['error'].get('message')}")
                return answer.get("result", {})

    # ---- what the scripts use ------------------------------------------------------------
    def goto(self, url: str) -> None:
        self.call("Page.navigate", url=url)

    def js(self, expression: str):
        result = self.call("Runtime.evaluate", expression=expression, returnByValue=True, awaitPromise=True)
        if "exceptionDetails" in result:
            raise ChromeError(f"JavaScript failed: {result['exceptionDetails'].get('text')} in {expression[:80]}")
        return result["result"].get("value")

    def wait_for(self, condition: str, what: str = "", timeout: float | None = None) -> None:
        """Wait until the JavaScript expression is truthy."""
        deadline = time.monotonic() + (timeout or self.timeout)
        while time.monotonic() < deadline:
            if self.js(f"!!({condition})"):
                return
            time.sleep(0.15)
        raise ChromeError(f"Timed out waiting for {what or condition}" +
                          (f" (page errors: {self.console[:3]})" if self.console else ""))

    def wait_for_selector(self, selector: str, timeout: float | None = None) -> None:
        self.wait_for(f"document.querySelector({json.dumps(selector)})", f"element {selector}", timeout)

    def click(self, selector: str) -> None:
        self.wait_for_selector(selector)
        self.js(f"document.querySelector({json.dumps(selector)}).click()")

    def fill(self, selector: str, text: str) -> None:
        self.wait_for_selector(selector)
        self.js(f"(()=>{{const e=document.querySelector({json.dumps(selector)});e.value={json.dumps(text)};"
                "e.dispatchEvent(new Event('input',{bubbles:true}));e.dispatchEvent(new Event('change',{bubbles:true}))})()")

    def resize(self, width: int, height: int) -> None:
        self.call("Emulation.setDeviceMetricsOverride", width=width, height=height, deviceScaleFactor=1, mobile=False)

    def screenshot(self, path: Path) -> bytes:
        png = base64.b64decode(self.call("Page.captureScreenshot", format="png")["data"])
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_bytes(png)
        return png

    def close(self) -> None:
        try:
            self.call("Browser.close")
        except Exception:
            pass
        try:
            self.proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            self.proc.kill()
        for fd in (self._r, self._w):
            try:
                os.close(fd)
            except OSError:
                pass
        shutil.rmtree(self.profile, ignore_errors=True)

    def __enter__(self) -> "Chrome":
        return self

    def __exit__(self, *exc) -> None:
        self.close()
