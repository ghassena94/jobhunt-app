"""Shared fixtures. Tests never touch the real CV repo, ~/.jobhunt or the network."""
from __future__ import annotations

import shutil
from datetime import datetime, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from jobhunt.app import Deps, create_app
from jobhunt.config import Paths
from jobhunt.targets import FORMER_CATEGORIES

FIXTURE_REPO = Path(__file__).parent / "fixtures" / "cv_repo"
TECTONIC = shutil.which("tectonic")
NOW = datetime(2026, 11, 28, 12, 0, 0, tzinfo=timezone.utc)


class FixedClock:
    """The injected clock; tests move it by assigning `.now`."""

    def __init__(self, now: datetime = NOW):
        self.now = now

    def __call__(self) -> datetime:
        return self.now


def pytest_collection_modifyitems(config, items):
    if TECTONIC:
        return
    skip = pytest.mark.skip(reason="tectonic binary not installed")
    for item in items:
        if "tectonic" in item.keywords:
            item.add_marker(skip)


@pytest.fixture
def cv_repo(tmp_path: Path) -> Path:
    dest = tmp_path / "cv_repo"
    shutil.copytree(FIXTURE_REPO, dest)
    return dest


@pytest.fixture
def clock() -> FixedClock:
    return FixedClock()


@pytest.fixture
def paths(tmp_path: Path, cv_repo: Path) -> Paths:
    paths = Paths(
        app_root=tmp_path,
        home=tmp_path / "home",
        data_dir=tmp_path / "data",
        cv_repo=cv_repo,
        port=8765,
    )
    # the jobs a user already has, in the database
    from jobhunt.clock import stamp
    from jobhunt.store import Store
    from tests.seed import seed_leads
    seed_leads(Store(paths.db_path), stamp(NOW))
    return paths


def no_network(url: str):
    """The default posting fetcher of every test: nothing is ever requested."""
    from jobhunt.posting import PostingBlocked
    raise PostingBlocked("tests do not use the network")


def make_deps(paths: Paths, clock, provider_override: str | None = "fake", **kw) -> Deps:
    """Test wiring: fake provider, fake compiler, CV runs executed inline."""
    from jobhunt.cv.compile import FakeCompiler
    from jobhunt.cv.runs import InlineExecutor
    kw.setdefault("compiler", FakeCompiler())
    kw.setdefault("executor", InlineExecutor())
    kw.setdefault("fetch_posting", no_network)
    kw.setdefault("fetch_page", no_network)
    kw.setdefault("resolve_alert_link", lambda link: None)      # no test asks click.stepstone.de
    deps = Deps.for_paths(paths, clock=clock, provider_override=provider_override, **kw)
    if deps.store.list_leads() and not deps.targets():          # the seeded jobs are sorted into the three former categories
        deps.config.update(targets=[t.model_dump() for t in FORMER_CATEGORIES])
    return deps


@pytest.fixture
def deps(paths: Paths, clock: FixedClock) -> Deps:
    return make_deps(paths, clock)


def make_client(deps: Deps) -> TestClient:
    return TestClient(
        create_app(deps),
        base_url=f"http://127.0.0.1:{deps.paths.port}",
        headers={"X-JobHunt": "1"},
    )


@pytest.fixture
def client(deps: Deps) -> TestClient:
    return make_client(deps)


# ---- helpers for tests that change a CV draft ------------------------------------------------------------

AGENTS = "Built AI agents with **Claude Code** to automate recurring invoice checks, reducing review effort by **50%**."


def entry_of(draft, entry_id):
    return next(e for e in draft.entries if e.entry_id == entry_id)


def bank_id(profile, entry_id, starts_with) -> str:
    return next(b.id for b in profile.entry(entry_id).bullets if b.text.startswith(starts_with))


def reword(draft, entry_id, index, text) -> str:
    bullet = entry_of(draft, entry_id).bullets[index]
    bullet.text = text
    return bullet.source_id
