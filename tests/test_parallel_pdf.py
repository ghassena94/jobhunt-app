"""T150 — a PDF somebody is reading is never taken away.

The tester's flaky 500 of `GET /api/cvs/general/pdf`: two requests found no cached PDF, both compiled, both wrote the
same `.{pid}.part`, and the cleanup of the second deleted the PDF the first was being served from. One document is
compiled by one request at a time (the others wait and take the cached file), a partial file has its own name, and the
file of the current version is never deleted. The letter's PDF had the same shape."""
import io
import os
import shutil
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

import pypdf
import pytest

from jobhunt.cv.compile import FakeCompiler
from jobhunt.library import cv_pdf
from jobhunt.store import Store
from tests.conftest import make_client, make_deps
from tests.test_api_leads import lead_of
from tests.test_api_letterpdf import write_letter
from tests.test_applications import MUELLER


@dataclass
class SlowCompiler(FakeCompiler):
    """Slow enough that every parallel request arrives while the first one is still compiling."""
    wait: float = 0.15

    def compile(self, tex, search_path):
        time.sleep(self.wait)
        return super().compile(tex, search_path)


def together(calls):
    """Run the calls at the same moment, each in its own thread; their results in order."""
    start = threading.Barrier(len(calls))

    def run(call):
        start.wait(timeout=10)
        return call()

    with ThreadPoolExecutor(max_workers=len(calls)) as pool:
        return [f.result(timeout=60) for f in [pool.submit(run, call) for call in calls]]


def test_six_parallel_requests_for_one_document_compile_it_once(cv_repo, tmp_path):
    compiler, data = SlowCompiler(), tmp_path / "data"
    store = Store(tmp_path / "t.db")

    def read():
        return cv_pdf("general", cv_repo=cv_repo, store=store, data_dir=data, compiler=compiler).read_bytes()

    got = together([read] * 6)
    assert len(compiler.calls) == 1                                     # the others waited and took the cached file
    assert len(set(got)) == 1 and got[0].startswith(b"%PDF")
    assert [p.name for p in (data / "cv" / "base").iterdir() if not p.name.endswith(".pdf")] == []      # no partial file left


def test_two_documents_do_not_wait_for_each_other(cv_repo, tmp_path):
    compiler, data = SlowCompiler(wait=0.3), tmp_path / "data"
    store = Store(tmp_path / "t.db")
    began = time.monotonic()
    together([lambda name=name: cv_pdf(name, cv_repo=cv_repo, store=store, data_dir=data, compiler=compiler) for name in ("general", "bank")])
    assert len(compiler.calls) == 2 and time.monotonic() - began < 0.55      # side by side, not one after the other


def test_pdf_and_ats_in_parallel_after_the_cache_is_deleted(paths, clock):
    """What the screenshot run does: the CVs view asks for every PDF and its ATS report at once."""
    compiler = SlowCompiler(wait=0.05)
    deps = make_deps(paths, clock, compiler=compiler)
    client = make_client(deps)
    assert client.get("/api/cvs/general/pdf").status_code == 200
    for round_ in range(3):
        shutil.rmtree(paths.data_dir / "cv" / "base")
        compiler.calls.clear()
        calls = [lambda: client.get("/api/cvs/general/pdf")] * 6 + [lambda: client.get("/api/cvs/general/ats")] * 2
        answers = together(calls)
        assert [r.status_code for r in answers] == [200] * 8, [r.text[:200] for r in answers if r.status_code != 200]
        assert all(len(pypdf.PdfReader(io.BytesIO(r.content)).pages) == 1 for r in answers[:6])
        assert len(compiler.calls) == 1


def test_a_new_version_of_the_document_replaces_the_cached_one_and_only_that(cv_repo, tmp_path):
    compiler, data = FakeCompiler(), tmp_path / "data"
    store = Store(tmp_path / "t.db")
    first = cv_pdf("general", cv_repo=cv_repo, store=store, data_dir=data, compiler=compiler)
    other = cv_pdf("bank", cv_repo=cv_repo, store=store, data_dir=data, compiler=compiler)
    tex = cv_repo / "main.tex"
    os.utime(tex, ns=(tex.stat().st_atime_ns, tex.stat().st_mtime_ns + 10 ** 9))
    second = cv_pdf("general", cv_repo=cv_repo, store=store, data_dir=data, compiler=compiler)
    assert second != first and second.is_file() and not first.exists() and other.is_file()
    assert cv_pdf("general", cv_repo=cv_repo, store=store, data_dir=data, compiler=compiler) == second and len(compiler.calls) == 3


# ---- the letter's PDF: the same shape ---------------------------------------------------------------------------------

def test_parallel_requests_for_a_letters_pdf_all_get_it(paths, clock):
    compiler = SlowCompiler(wait=0.05)
    deps = make_deps(paths, clock, compiler=compiler)
    client = make_client(deps)
    lead_id = lead_of(client, MUELLER)["id"]
    write_letter(client, lead_id)
    answers = together([lambda: client.get(f"/api/leads/{lead_id}/cover-letter/pdf")] * 6)
    assert [r.status_code for r in answers] == [200] * 6, [r.text[:200] for r in answers if r.status_code != 200]
    assert len({r.content for r in answers}) == 1
    assert len(compiler.calls) == len(set(compiler.calls))            # nothing was compiled twice: the others waited and took the file
    folder = paths.data_dir / "letters" / str(lead_id)
    assert sorted(p.suffix for p in folder.iterdir()) == [".pdf", ".tex"]


def test_compiling_the_same_letter_again_does_not_take_its_file_away(paths, clock):
    """`POST …/cover-letter/pdf` always compiles; a download of the same letter may be under way."""
    deps = make_deps(paths, clock)
    client = make_client(deps)
    lead_id = lead_of(client, MUELLER)["id"]
    write_letter(client, lead_id)
    assert client.post(f"/api/leads/{lead_id}/cover-letter/pdf").status_code == 200
    folder = paths.data_dir / "letters" / str(lead_id)
    before = {p.name: p.stat().st_ino for p in folder.iterdir()}
    assert client.post(f"/api/leads/{lead_id}/cover-letter/pdf").status_code == 200
    assert {p.name: p.stat().st_ino for p in folder.iterdir()} == before          # the very same files: never deleted, never rewritten
