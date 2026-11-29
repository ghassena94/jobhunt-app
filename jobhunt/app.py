"""Composition root: `create_app(Deps)`. Routers are thin; modules get their dependencies from `Deps`."""
from __future__ import annotations

import logging
import threading
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Any, Callable, Mapping

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from . import __version__
from .clock import local_day, stamp, utc_now
from .config import Paths, install_log_redaction
from .errors import ApiError

log = logging.getLogger("jobhunt")

WEB_DIR = Path(__file__).parent / "web"
CSP = ("default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
       "object-src 'none'; base-uri 'none'")
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
HTTP_CODES = {400: "bad_request", 403: "forbidden", 404: "not_found", 405: "method_not_allowed",
              409: "conflict", 422: "invalid_request"}


@dataclass
class Deps:
    """Everything the app needs from outside. Tests build it with temp dirs and fakes."""

    paths: Paths
    clock: Callable[[], datetime] = utc_now
    store: Any = None
    config: Any = None
    provider_factory: Any = None
    compiler: Any = None
    git: Any = None
    executor: Any = None                 # for CV runs; None → a small thread pool
    fetch_posting: Any = None            # url → PostingText (posting.fetch_posting); tests pass a fake
    import_on_start: bool = True

    def stamp(self) -> str:
        """Now, as it is stored (`clock.stamp`)."""
        return stamp(self.clock())

    def today(self) -> date:
        """The user's calendar day (`clock.local_day`)."""
        return local_day(self.clock())

    def cv_repo(self) -> Path:
        """The CV repo in use: JOBHUNT_CV_REPO if given, else the Settings path, else the default."""
        if not self.paths.cv_repo_pinned and self.config is not None:
            chosen = self.config.load().cv_repo
            if chosen:
                return Path(chosen)
        return self.paths.cv_repo

    @classmethod
    def for_paths(cls, paths: Paths, *, clock: Callable[[], datetime] = utc_now,
                  provider_override: str | None = None, compiler: Any = None,
                  executor: Any = None, env: Mapping[str, str] | None = None, git: Any = None,
                  fetch_posting: Any = None) -> "Deps":
        """Default wiring for a set of paths (production and the `deps` test fixture). `env` is only
        read for ANTHROPIC_API_KEY (the fallback when no key is saved)."""
        from .ai import provider_factory
        from .config import ConfigStore
        from .cv.compile import TectonicCompiler
        from .store import Store
        from .gitrepo import SubprocessGitRepo
        override = provider_override or paths.provider_override
        config = ConfigStore(paths.home, env)
        deps = cls(paths=paths, clock=clock, store=Store(paths.db_path), config=config,
                   provider_factory=lambda: provider_factory(config.load(), override, claude_bin=paths.claude_bin),
                   compiler=compiler or TectonicCompiler(paths.tectonic_bin, paths.data_dir / "build"),
                   executor=executor, git=git)
        if deps.git is None:
            deps.git = SubprocessGitRepo(deps.cv_repo)
        deps.fetch_posting = fetch_posting or (_no_fetch if paths.no_fetch else _fetch)
        return deps


def _fetch(url: str):
    from .posting import fetch_posting
    return fetch_posting(url)


def _no_fetch(url: str):
    from .posting import PostingBlocked
    raise PostingBlocked("fetching is switched off (JOBHUNT_NO_FETCH)")


def envelope(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse({"error": {"code": code, "message": message}}, status_code=status)


def pull_cv_repo(deps: Deps) -> dict[str, Any]:
    """`git pull --ff-only` in the CV repo. Never raises: {"ok", "output", "at"}."""
    from .gitrepo import GitError
    at = deps.stamp()
    try:
        return {"ok": True, "output": deps.git.pull_ff(), "at": at}
    except GitError as exc:
        return {"ok": False, "output": exc.output, "at": at}
    except Exception as exc:                                  # a pull must never take the app down
        log.exception("pull failed")
        return {"ok": False, "output": str(exc), "at": at}


def import_leads(deps: Deps, pulled: bool = False) -> str | None:
    """Run the lead import; a missing or broken CV repo is reported, never fatal."""
    from .leads.importer import import_all
    cv_repo = deps.cv_repo()
    if not (cv_repo / "application_cvs").is_dir():
        return f"CV repo not found at {cv_repo}"
    try:
        now = deps.clock()
        import_all(cv_repo, deps.store, local_day(now), now=stamp(now), pulled=pulled)
    except Exception as exc:  # the app must still start so the user can fix the path in Settings
        log.exception("lead import failed")
        return f"Lead import failed: {exc}"
    return None


def create_app(deps: Deps) -> FastAPI:
    install_log_redaction()
    app = FastAPI(title="JobHunt", version=__version__, docs_url=None, redoc_url=None, openapi_url=None)
    app.state.deps = deps
    port = deps.paths.port
    hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
    origins = {f"http://{h}" for h in hosts}

    @app.middleware("http")
    async def security(request: Request, call_next):
        # DNS-rebinding: only our own loopback names. CSRF: custom header + own Origin on writes.
        if request.headers.get("host", "") not in hosts:
            response = envelope(400, "bad_host", "This app only answers on 127.0.0.1")
        elif request.method not in SAFE_METHODS and (
            request.headers.get("x-jobhunt") != "1"
            or request.headers.get("origin", next(iter(origins))) not in origins
        ):
            response = envelope(403, "csrf", "Request did not come from the JobHunt page")
        else:
            try:
                response = await call_next(request)
            except Exception:  # last resort: never leak a traceback to the browser
                log.exception("unhandled error on %s %s", request.method, request.url.path)
                response = envelope(500, "internal", "Something went wrong — see the server log")
        response.headers["Content-Security-Policy"] = CSP
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    @app.exception_handler(ApiError)
    async def on_api_error(_: Request, exc: ApiError):
        return envelope(exc.status, exc.code, exc.message)

    @app.exception_handler(StarletteHTTPException)
    async def on_http_error(_: Request, exc: StarletteHTTPException):
        code = HTTP_CODES.get(exc.status_code, "error")
        message = "Not found" if exc.status_code == 404 else str(exc.detail)
        return envelope(exc.status_code, code, message)

    @app.exception_handler(RequestValidationError)
    async def on_invalid(_: Request, exc: RequestValidationError):
        first = exc.errors()[0] if exc.errors() else {}
        where = ".".join(str(p) for p in first.get("loc", ()) if p != "body")
        return envelope(422, "invalid_request", f"{where}: {first.get('msg', 'invalid')}".strip(": "))

    @app.get("/api/health")
    def health():
        return {"ok": True, "version": __version__}

    from .api import (applications as applications_api, cv as cv_api, docs as docs_api, extras as extras_api, leads as leads_api,
                      library as library_api,
                      settings as settings_api, sync as sync_api, today as today_api)
    from concurrent.futures import ThreadPoolExecutor
    from .analysis import AutoAnalyser
    from .cv.runs import RunService
    executor = deps.executor or ThreadPoolExecutor(max_workers=2, thread_name_prefix="jobhunt")     # D-3: all long work
    app.state.runs = RunService(store=deps.store, data_dir=deps.paths.data_dir, cv_repo=deps.cv_repo,
                                provider_factory=lambda: deps.provider_factory(), compiler=deps.compiler,
                                clock=deps.clock, executor=executor,
                                fetch_posting=lambda url: deps.fetch_posting(url),
                                facts=lambda: deps.config.load().application_facts if deps.config is not None else {})
    app.state.auto = AutoAnalyser(store=deps.store, cv_repo=deps.cv_repo, provider_factory=lambda: deps.provider_factory(),
                                  clock=deps.clock, executor=executor,
                                  enabled=lambda: deps.config is None or deps.config.load().auto_analyse)
    from .cv.shortlist import PackQueue
    app.state.shortlist = PackQueue(store=deps.store, runs=app.state.runs, executor=executor, clock=deps.clock)
    app.state.runs.recover()
    app.state.shortlist.resume()                                # a queue that was running goes on (T41)
    for api in (leads_api, cv_api, applications_api, settings_api, extras_api, docs_api, library_api, sync_api, today_api):
        app.include_router(api.router)

    from .posting import backfill_facts
    backfill_facts(deps.store)                                  # postings saved before facts existed (T28)

    app.state.import_error = None
    app.state.last_pull = None
    if deps.import_on_start:
        app.state.import_error = import_leads(deps)             # what is on disk, at once
        if deps.config is not None and deps.config.load().pull_on_start and deps.git is not None and deps.git.is_repo():
            def pull_then_import() -> None:                     # the network must not delay the start
                app.state.last_pull = pull_cv_repo(deps)
                if app.state.last_pull["ok"]:
                    app.state.import_error = import_leads(deps, pulled=True)
            if deps.executor is not None:
                deps.executor.submit(pull_then_import)
            else:
                threading.Thread(target=pull_then_import, name="pull-on-start", daemon=True).start()

    app.mount("/", StaticFiles(directory=WEB_DIR, html=True), name="web")
    return app
