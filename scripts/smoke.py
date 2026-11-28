"""S11 — the MVP end to end through the real process.

Boots ./run.sh (fake provider, temp data dir, temp copy of the fixture CV repo, real tectonic) and
drives the HTTP API: import → paste a posting → Make CV → poll → the PDF is 1 page → save → files and
tracker row exist → mark applied.     uv run python scripts/smoke.py
"""
from __future__ import annotations

import io
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import logging                                                      # noqa: E402

import pypdf                                                        # noqa: E402

logging.getLogger("pypdf").setLevel(logging.ERROR)                 # its font-encoding hints are noise here

from _harness import Failure, Server, main, step                    # noqa: E402

COMPANY = "Müller & Söhne GmbH"
FOLDER = "Mueller-Soehne-GmbH_Werkstudent-KI-Agenten"


def check(condition: bool, reason: str) -> None:
    if not condition:
        raise Failure(reason)


def run() -> None:
    check(bool(shutil.which("tectonic")), "tectonic is not installed (brew install tectonic)")
    print("JobHunt smoke test")
    with Server() as server:
        step(f"server is up on {server.base} (fake provider, temp data dir, fixture CV repo)")

        leads = server.get("/api/leads")["leads"]
        meta = server.get("/api/meta")
        check(len(leads) == 16, f"expected 16 imported leads, got {len(leads)}")
        check(meta["provider"]["connected"] and meta["provider"]["name"] == "fake", "the fake provider is not connected")
        check(meta["tools"]["tectonic"]["ok"], "the server does not find tectonic")
        step(f"{len(leads)} leads imported from the lead lists and the tracker")

        lead = next((l for l in leads if l["company"] == COMPANY), None)
        check(lead is not None, f"lead '{COMPANY}' is missing")
        server.call("PUT", f"/api/leads/{lead['id']}/posting",
                    {"text": "We build AI agents with Python & Odoo. 100% remote_ok {braces} #hash ~tilde ^caret \\input{/etc/passwd}"})
        step("posting pasted")

        version = server.make_cv(lead["id"], comment="emphasize my Odoo work [fake:invent] [fake:long]", category="hybrid")
        check(version["n"] == 1 and version["category"] == "hybrid", "the first version is not v1 / hybrid")
        check(version["guard"]["ok"], "the stored version has standing fact-guard errors")
        reverted = [f for f in version["guard"]["findings"] if f["action"] == "reverted"]
        check(len(reverted) >= 1, "the invented bullet was not reported as reverted")
        check(len(version["dropped"]) >= 1, "the over-long draft did not need Tighten")
        check(version["stages_seen"][-1] == "done", f"the run did not end in stage done: {version['stages_seen']}")
        step(f"Make CV finished: v1, {len(reverted)} invented claim(s) reverted, {len(version['dropped'])} bullets dropped to fit")

        status, headers, pdf = server.request("GET", f"/api/cv-versions/{version['id']}/pdf")
        check(status == 200 and headers.get("content-type") == "application/pdf", f"the PDF route answered {status}")
        reader = pypdf.PdfReader(io.BytesIO(pdf))
        check(len(reader.pages) == 1, f"the PDF has {len(reader.pages)} pages, not 1")
        text = reader.pages[0].extract_text()
        check("ALEX EXAMPLE" in text and "Acme Motors" in text, "the PDF does not contain the persona's CV")
        check("Globex" not in text and "300" not in text, "the invented claim is in the PDF")
        step("the PDF is exactly 1 page, real tectonic output, without the invented claim")

        saved = server.call("POST", f"/api/cv-versions/{version['id']}/save", {})
        folder = Path(saved["path"])
        check(saved["folder"].endswith(FOLDER) and saved["folder"].startswith("hybrid/"), f"unexpected folder {saved['folder']}")
        check(folder.is_relative_to(server.cv_repo / "application_cvs"), "saved outside the temp CV repo")
        for name in ("cv.tex", "cv.pdf", "job.md"):
            check((folder / name).is_file() and (folder / name).stat().st_size > 0, f"{name} is missing in {folder}")
        check(len(pypdf.PdfReader(str(folder / "cv.pdf")).pages) == 1, "the saved cv.pdf is not 1 page")
        job = (folder / "job.md").read_text()
        check(COMPANY in job and "> We build AI agents" in job, "job.md lacks the company or the posting")
        tracker = (server.cv_repo / "application_cvs" / "tracker.md").read_text()
        row = next((line for line in tracker.splitlines() if COMPANY in line), "")
        check("| to-apply |" in row and saved["folder"] in row, f"tracker row is wrong: {row!r}")
        check(not (server.cv_repo / ".git").exists(), "something ran git in the CV repo")
        step(f"saved to application_cvs/{saved['folder']} (cv.tex, cv.pdf, job.md) and to tracker.md")

        applied = server.call("PUT", f"/api/leads/{lead['id']}/application", {"status": "applied"})["application"]
        tracker = (server.cv_repo / "application_cvs" / "tracker.md").read_text()
        row = next((line for line in tracker.splitlines() if COMPANY in line), "")
        check(applied["status"] == "applied" and "| applied |" in row and tracker.count(COMPANY) == 1,
              f"mark applied did not update the tracker row: {row!r}")
        step(f"marked applied ({applied['applied_on']}, follow-up {applied['follow_up_on']})")

        v2 = server.make_cv(lead["id"], comment="shorter summary", parent_version_id=version["id"], category="hybrid")
        check(v2["n"] == 2, "regenerate did not create v2")
        check(server.request("GET", f"/api/cv-versions/{version['id']}/pdf")[2] == pdf, "v1 changed after the regenerate")
        step("regenerate with feedback made v2; v1 is unchanged")
        tmp = server.tmp
    check(not tmp.exists(), "the temp state was not cleaned up")
    step("server stopped, temp state removed")
    print("SMOKE OK")


if __name__ == "__main__":
    main(run)
