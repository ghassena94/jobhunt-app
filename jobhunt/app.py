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
# frame-ancestors / X-Frame-Options: no other site may show the app in a frame and have the user click
# "Make CV" or "Commit & push" there without seeing it (review 2); the app frames its own PDFs. default-src covers neither
# frame-ancestors nor form-action.
CSP = ("default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
       "object-src 'none'; base-uri 'none'; frame-ancestors 'self'; form-action 'self'")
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
    fetch_page: Any = None               # url → posting.Page (posting.fetch_page): a job board's public listing (T183)
    budget: Any = None                   # budget.AiBudget — the daily limit of AI requests (T59)
    workspaces: Any = None               # workspace.Workspaces — where the CV repo comes from (T89)
    reveal: Any = None                   # path → None: show it in Finder (reveal.FinderReveal; tests record, T78)
    gmail: Any = None                    # secrets.TokenStore — the Google app password of the job-alert mailbox (T191)
    mail_connect: Any = None             # () → an IMAP connection (None: imap.gmail.com; tests pass a fake, T191)
    resolve_alert_link: Any = None       # a StepStone alert card's click link → job id | None (mailalerts.stepstone, T203)
    import_on_start: bool = True

    def stamp(self) -> str:
        """Now, as it is stored (`clock.stamp`)."""
        return stamp(self.clock())

    def today(self) -> date:
        """The user's calendar day (`clock.local_day`)."""
        return local_day(self.clock())

    def default_language(self) -> str:
        """Settings: what "Auto" means — "auto" (the posting's language), "en" or "de" (T63)."""
        return self.config.load().default_language if self.config is not None else "auto"

    def default_layout(self):
        """Settings: the link texts and section titles of every CV (`cv.layout.Layout`, T99)."""
        from .cv.layout import Layout
        return Layout.parse(self.config.load().cv_layout) if self.config is not None else Layout()

    def cv_language(self, lead_id: int) -> str | None:
        """The language of the job's newest CV version; None when it has none."""
        versions = self.store.list_versions(lead_id) if self.store is not None else []
        return versions[-1]["language"] if versions else None

    def language(self, lead: dict, posting: dict | None, asked: str = "auto", comment: str = "", *, follow_cv: bool = False):
        """The language of a document for this lead (`language.resolve`): every route that writes one asks here.
        `follow_cv` (T70): for what is sent with the CV — letter, answers, prep sheet, follow-up — "Auto" is the
        language of the CV the job already has."""
        from .language import for_lead
        return for_lead(lead, posting, self.default_language(), asked, comment=comment,
                        cv_language=self.cv_language(lead["id"]) if follow_cv else None)

    def cv_repo(self) -> Path:
        """The CV repo in use: the folder of the CV workspace (`workspace.Workspaces.folder`) — JOBHUNT_CV_REPO
        if given, else a connected Overleaf / GitHub clone, else the Settings path, else the default."""
        if self.workspaces is not None:
            return self.workspaces.folder()
        return self.paths.cv_repo

    @classmethod
    def for_paths(cls, paths: Paths, *, clock: Callable[[], datetime] = utc_now,
                  provider_override: str | None = None, compiler: Any = None,
                  executor: Any = None, env: Mapping[str, str] | None = None, git: Any = None,
                  fetch_posting: Any = None, reveal: Any = None, fetch_page: Any = None,
                  resolve_alert_link: Any = None) -> "Deps":
        """Default wiring for a set of paths (production and the `deps` test fixture). `env` is only
        read for ANTHROPIC_API_KEY (the fallback when no key is saved)."""
        from .ai import provider_factory
        from .config import ConfigStore
        from .cv.compile import TectonicCompiler
        from .store import Store
        override = provider_override or paths.provider_override
        from .secrets import default_tokens
        from .workspace import Workspaces
        config = ConfigStore(paths.home, env)
        deps = cls(paths=paths, clock=clock, store=Store(paths.db_path), config=config,
                   workspaces=Workspaces(paths, config, default_tokens(paths, config)),
                   provider_factory=lambda: provider_factory(config.load(), override, claude_bin=paths.claude_bin),
                   compiler=compiler or TectonicCompiler(paths.tectonic_bin, paths.data_dir / "build"),
                   executor=executor, git=git)
        if deps.git is None:
            deps.git = deps.workspaces.git()            # pull and push with the workspace's token, when it has one (T92)
        deps.fetch_posting = fetch_posting or (_no_fetch if paths.no_fetch else _fetch)
        deps.fetch_page = fetch_page or (_no_fetch if paths.no_fetch else _page)
        deps.resolve_alert_link = resolve_alert_link or (_no_alert_link if paths.no_fetch else _alert_link)
        from .reveal import FinderReveal, RecordingReveal
        deps.reveal = reveal or (RecordingReveal() if paths.no_reveal else FinderReveal())
        from .budget import AiBudget
        deps.budget = AiBudget(deps.store, limit=lambda: config.load().ai_daily_budget, today=deps.today)
        from .secrets import gmail_passwords
        deps.gmail = gmail_passwords(paths, config)
        return deps


def _fetch(url: str):
    from .posting import fetch_posting
    return fetch_posting(url)


def _alert_link(link: str):
    from .mailalerts.stepstone import resolve_click
    return resolve_click(link)


def _no_alert_link(link: str):
    return None                                             # JOBHUNT_NO_FETCH: no other site is requested


def _page(url: str):
    from .posting import fetch_page
    return fetch_page(url)


def _no_fetch(url: str):
    from .posting import FetchingOff
    raise FetchingOff("fetching is switched off (JOBHUNT_NO_FETCH)")


def envelope(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse({"error": {"code": code, "message": message}}, status_code=status)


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
        response.headers["X-Frame-Options"] = "SAMEORIGIN"
        response.headers["Referrer-Policy"] = "no-referrer"
        if not request.url.path.startswith("/api/"):
            # T187: the page and its scripts are checked again on every load (a 304 when unchanged) — after a restart
            # with new code the browser never keeps running the old modules
            response.headers.setdefault("Cache-Control", "no-cache")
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
    if deps.budget is not None and deps.provider_factory is not None:
        from .budget import budgeted
        deps.provider_factory = budgeted(deps.provider_factory, deps.budget)   # the one seam every AI request passes (T59)
    app.state.runs = RunService(store=deps.store, data_dir=deps.paths.data_dir, cv_repo=deps.cv_repo,
                                provider_factory=lambda: deps.provider_factory(), compiler=deps.compiler,
                                clock=deps.clock, executor=executor,
                                fetch_posting=lambda url: deps.fetch_posting(url),
                                facts=lambda: deps.config.load().application_facts if deps.config is not None else {},
                                strict_names=lambda: deps.config is not None and deps.config.load().strict_names,
                                default_language=deps.default_language, default_layout=deps.default_layout)
    app.state.auto = AutoAnalyser(store=deps.store, cv_repo=deps.cv_repo, provider_factory=lambda: deps.provider_factory(),
                                  clock=deps.clock, executor=executor,
                                  enabled=lambda: (deps.config is None or deps.config.load().auto_analyse)
                                  and (deps.budget is None or deps.budget.left() != 0))
    from .cv.shortlist import PackQueue
    app.state.shortlist = PackQueue(store=deps.store, runs=app.state.runs, executor=executor, clock=deps.clock,
                                    budget=deps.budget)
    from .cvimport.service import ImportService
    app.state.cv_import = ImportService(deps.cv_repo)           # import any CV (T95)
    app.state.runs.recover()
    app.state.shortlist.resume()                                # goes on after a quick restart, else waits for a click (T41, T51)
    from .api import alerts as alerts_api, bank as bank_api, careers as careers_api, linkedin as linkedin_api, projects as projects_api, workspace as workspace_api
    for api in (leads_api, cv_api, applications_api, settings_api, extras_api, docs_api, library_api, sync_api, today_api,
                linkedin_api, workspace_api, bank_api, projects_api, careers_api, alerts_api):
        app.include_router(api.router)

    from .posting import backfill_facts
    backfill_facts(deps.store)                                  # postings saved before facts existed (T28)

    from .sync import import_leads, pull_cv_repo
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

    # T187: the page asks for its stylesheet and scripts under /v/<build>/ — a new address whenever the files change,
    # so no browser cache can keep running old modules after an update (a hard reload did not always help).
    import hashlib
    from fastapi.responses import HTMLResponse
    build = hashlib.sha256("".join(f"{f.relative_to(WEB_DIR)}:{f.stat().st_mtime_ns}" for f in sorted(WEB_DIR.rglob("*"))
                                   if f.is_file()).encode()).hexdigest()[:12]
    page = ((WEB_DIR / "index.html").read_text(encoding="utf-8")
            .replace('href="/app.css"', f'href="/v/{build}/app.css"').replace('src="/js/app.js"', f'src="/v/{build}/js/app.js"'))

    @app.get("/", include_in_schema=False)
    @app.get("/index.html", include_in_schema=False)
    def index():
        return HTMLResponse(page, headers={"Cache-Control": "no-cache"})

    app.mount(f"/v/{build}", StaticFiles(directory=WEB_DIR), name="web-build")
    app.mount("/", StaticFiles(directory=WEB_DIR, html=True), name="web")
    return app
