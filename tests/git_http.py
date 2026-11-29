"""A git server on 127.0.0.1 that demands HTTP Basic auth — the stand-in for git.overleaf.com (T91).

`git http-backend` behind the standard library's HTTP server, in a thread of the test process. Loopback only:
nothing leaves the machine (SPEC D-33). `seen` records every Authorization header that arrived (decoded)."""
from __future__ import annotations

import base64
import os
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


def http_backend_available() -> bool:
    try:
        done = subprocess.run(["git", "http-backend"], capture_output=True, timeout=10,
                              env={**os.environ, "REQUEST_METHOD": "GET", "GIT_PROJECT_ROOT": "/nonexistent", "PATH_INFO": "/x"})
    except (OSError, subprocess.TimeoutExpired):
        return False
    return b"Status:" in done.stdout or done.returncode == 0


class GitHttpServer:
    def __init__(self, root: Path, user: str = "git", token: str = "olp_TestTokenTestTokenTestToken1234"):
        self.root, self.user, self.token = Path(root), user, token
        self.seen: list[str] = []
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):               # quiet
                pass

            def _serve(self):
                header = self.headers.get("Authorization", "")
                given = ""
                if header.startswith("Basic "):
                    given = base64.b64decode(header[6:]).decode(errors="replace")
                    outer.seen.append(given)
                if given != f"{outer.user}:{outer.token}":
                    code = 401 if not header else 403   # Overleaf answers 403 to a wrong token
                    self.send_response(code)
                    self.send_header("WWW-Authenticate", 'Basic realm="git"')
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                path, _, query = self.path.partition("?")
                body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                env = {**os.environ, "GIT_PROJECT_ROOT": str(outer.root), "GIT_HTTP_EXPORT_ALL": "1",
                       "REQUEST_METHOD": self.command, "PATH_INFO": path, "QUERY_STRING": query,
                       "CONTENT_TYPE": self.headers.get("Content-Type", ""), "CONTENT_LENGTH": str(len(body)),
                       "REMOTE_USER": outer.user, "REMOTE_ADDR": "127.0.0.1",
                       "HTTP_CONTENT_ENCODING": self.headers.get("Content-Encoding", ""),
                       "GIT_HTTP_MAX_REQUEST_BUFFER": "100M"}
                done = subprocess.run(["git", "http-backend"], input=body, capture_output=True, env=env)
                head, _, payload = done.stdout.partition(b"\r\n\r\n")
                status = 200
                headers = []
                for line in head.split(b"\r\n"):
                    name, _, value = line.decode().partition(": ")
                    if name.lower() == "status":
                        status = int(value.split()[0])
                    elif name:
                        headers.append((name, value))
                self.send_response(status)
                for name, value in headers:
                    self.send_header(name, value)
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            do_GET = do_POST = _serve

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.httpd.server_address[1]}"
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)

    def __enter__(self) -> "GitHttpServer":
        self.thread.start()
        return self

    def __exit__(self, *exc) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()
