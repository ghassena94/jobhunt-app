"""S11 — the MVP end to end through the real process.

Boots ./run.sh (fake provider, temp data dir, temp copy of the fixture CV repo, real tectonic) and
drives the HTTP API: import → paste a posting → Make CV → poll → the PDF is 1 page → save → files and
tracker row exist → mark applied → … → German CV → cover letter → interview prep → CVs and Research.
    uv run python scripts/smoke.py
"""
from __future__ import annotations

import io
import shutil
import sys
import urllib.parse
from datetime import date, timedelta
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
        check(version["draft"]["rationale"] == "fake (written after the CV was final)",
              f"the rationale was not written again after the drops and the revert: {version['draft']['rationale']!r}")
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

        posting = server.get(f"/api/leads/{lead['id']}")["posting"]
        check(posting["ws_check"] is not None and posting["source"] == "pasted", "the posting has no working-student check")
        status, _, raw = server.request("POST", f"/api/leads/{lead['id']}/posting/fetch", {})
        check(status == 409 and b"posting_blocked" in raw, f"the fetch route did not refuse offline (status {status})")
        analysis = server.call("POST", f"/api/leads/{lead['id']}/analysis", {})["analysis"]
        check(0 <= analysis["score"] <= 100 and "Python" in analysis["keywords"], f"odd fit analysis: {analysis}")
        coverage = server.get(f"/api/cv-versions/{version['id']}")["coverage"]
        check(coverage is not None and coverage["in_cv"] >= 1, f"no keyword coverage for v1: {coverage}")
        step(f"working-student check stored, fetch refused offline, fit {analysis['score']}/100, "
             f"{coverage['in_cv']}/{len(coverage['items'])} keywords in the CV")

        board = {a["company"]: a for a in server.get("/api/applications")["applications"]}
        check(board[COMPANY]["status"] == "applied" and board[COMPANY]["follow_up_due"] is False, "the pipeline card is wrong")
        server.call("PUT", f"/api/leads/{lead['id']}/application", {"status": "interview", "next_step": "Tech interview"})
        kinds = [e["kind"] for e in server.get(f"/api/leads/{lead['id']}")["events"]]
        check(kinds == ["cv_saved", "status", "status", "next_step"], f"unexpected timeline: {kinds}")
        step("pipeline: moved to interview, timeline has cv_saved → applied → interview → next step")

        added = server.call("POST", "/api/leads", {"company": "Alpine Ski House", "title": "Working Student Data Platform",
                                                   "url": "https://alpineskihouse.example/jobs/42", "category": "technical"},
                            expect=201)
        app_list = (server.cv_repo / "application_cvs" / "job_leads_app.md").read_text()
        check(added["created"] and "Alpine Ski House" in app_list, "the added job is not in job_leads_app.md")
        synced = server.call("POST", "/api/import", {"pull": False})
        check(synced["import"]["stats"]["lists"]["app"] == {"rows": 1, "new": 0, "merged": 0, "gone": 0},
              f"the re-import duplicated the added job: {synced['import']['stats']['lists']}")
        check(len(server.get("/api/leads")["leads"]) == 17, "expected 17 leads after adding one")
        git = server.get("/api/git/status")
        check(git["repo"] is False and not (server.cv_repo / ".git").exists(), "the CV repo copy became a git repository")
        step("job added by hand → job_leads_app.md; Sync re-imports without duplicates; no git repository touched")

        v2 = server.make_cv(lead["id"], comment="shorter summary", parent_version_id=version["id"], category="hybrid")
        check(v2["n"] == 2, "regenerate did not create v2")
        check(server.request("GET", f"/api/cv-versions/{version['id']}/pdf")[2] == pdf, "v1 changed after the regenerate")
        step("regenerate with feedback made v2; v1 is unchanged")

        german = server.make_cv(lead["id"], comment="", language="de", category="hybrid")
        text = pypdf.PdfReader(io.BytesIO(server.request("GET", f"/api/cv-versions/{german['id']}/pdf")[2])).pages[0].extract_text()
        check(german["language"] == "de" and "BERUFSERFAHRUNG" in text and "AUSBILDUNG" in text and "heute" in text,
              "the German CV lacks German section titles or dates")
        check("Working Student Engineering Support" in text, "the German CV translated an entry title")
        check("Englisch (C1)" in text and "Spanisch (Muttersprache)" in text, "the German CV's languages line is not German")
        step("German CV: v3 with Berufserfahrung / Ausbildung / heute, entry titles untouched, 1 page")

        letter = server.call("POST", f"/api/leads/{lead['id']}/cover-letter", {"comment": "[fake:invent]", "language": "en"})["cover_letter"]
        check(COMPANY in letter["text"] and "Globex" not in letter["text"], "the cover letter is wrong or kept the invented claim")
        check(any(f["action"] == "removed" for f in letter["findings"]), "the invented sentence was not reported as removed")
        edited = letter["text"].replace("Dear Hiring Team,", "Dear Ms Müller,")
        server.call("PUT", f"/api/leads/{lead['id']}/cover-letter", {"text": edited})
        stored = server.call("POST", f"/api/leads/{lead['id']}/cover-letter/save", {})
        check((folder / "cover_letter.md").read_text(encoding="utf-8") == edited + "\n", "cover_letter.md is not the edited letter")
        check(stored["cover_letter"]["saved_path"] == f"{saved['folder']}/cover_letter.md", "the letter's saved path is wrong")
        step(f"cover letter: {len(letter['findings'])} invented claim(s) removed, edit kept, saved next to cv.pdf")

        prep = server.call("POST", f"/api/leads/{lead['id']}/interview-prep", {})["interview_prep"]
        check(len(prep["questions"]) >= 3 and all(q["bullets"] for q in prep["questions"]), "prep questions lack bank bullets")
        check(server.get(f"/api/leads/{lead['id']}")["docs"]["interview_prep"] == prep, "the prep sheet is not stored")
        step(f"interview prep: {len(prep['questions'])} questions tied to bank bullets, {len(prep['gaps'])} gap(s), stored")

        checklist = server.get(f"/api/leads/{lead['id']}")["checklist"]
        done = [s["key"] for s in checklist["steps"] if s["done"]]
        check(done == ["cv_saved", "cover_letter", "applied", "follow_up"] and checklist["next"] == "pushed",
              f"apply checklist: done {done}, next {checklist['next']}")
        mail = server.call("POST", f"/api/leads/{lead['id']}/follow-up", {"language": "en"})["follow_up"]
        check(COMPANY in mail["text"] and applied["applied_on"] in mail["text"] and mail["subject"] and not mail["findings"],
              f"odd follow-up draft: {mail}")
        step(f"apply checklist {len(done)}/6 (next: Commit & push); follow-up e-mail drafted from the day of the application")

        token = server.get("/api/postings/inbox/bookmarklet")["token"]
        handed = server.call("POST", "/api/postings/inbox", {
            "token": token, "url": "https://www.linkedin.com/jobs/search/?currentJobId=4000000021",
            "text": "Working Student AI agent development, 16-20 hours per week, 15 € pro Stunde, ab sofort."})
        check(handed["matched"] and handed["lead"]["company"] == "Blue Yonder Labs", f"the bookmarklet text did not find its lead: {handed}")
        facts = next(l for l in server.get("/api/leads")["leads"] if l["id"] == handed["lead"]["id"])["posting_facts"]
        check((facts["hours"], facts["max_hours"], facts["pay"], facts["start"]) == ("16–20 h/week", 20, "15 €/h", "now"),
              f"posting facts: {facts}")
        status, _, raw = server.request("POST", "/api/postings/inbox", {"token": "wrong", "url": "https://x.example/1", "text": "text"})
        check(status == 403 and b"bad_token" in raw, f"the inbox accepted a wrong token (status {status})")
        groups = server.get("/api/settings/health")["profiles"][0]["variant_groups"]
        check(len(groups) == 3 and all(g["source"] == "detected" for g in groups), f"variant groups: {groups}")
        step("posting from the browser lands on its lead (wrong token refused); chips 16–20 h/week · 15 €/h · start now; "
             "3 variant groups in the bank")

        # ---- iteration 2: auto-analysis (T32), deadline (T31), apply pack (T33) ----------------------
        blue = handed["lead"]["id"]
        marked = server.call("PATCH", f"/api/leads/{blue}", {"saved": True})
        check(marked["auto_analysis"] is True, "bookmarking a job with a posting did not queue its fit analysis")
        scored = server.wait_for("the automatic fit analysis", lambda: (
            lambda d: d if not d["auto_analysis"]["pending"] else None)(server.get(f"/api/leads/{blue}")))
        check(scored["analysis"] is not None and scored["auto_analysis"]["error"] is None and scored["lead"]["fit_score"] is not None,
              f"the automatic analysis left no score: {scored['auto_analysis']}, analysis {scored['analysis']}, score {scored['lead']['fit_score']}")
        again = server.call("PATCH", f"/api/leads/{blue}", {"saved": True})
        check(again["auto_analysis"] is False, "the same posting was queued for analysis twice")
        closes = date.today() + timedelta(days=3)
        with_deadline = server.call("PUT", f"/api/leads/{blue}/posting", {
            "text": f"Working Student AI agent development, 16-20 hours per week. Bewerbungsfrist: {closes:%d.%m.%Y}"})
        check(with_deadline["posting"]["facts"]["deadline"] == closes.isoformat(), f"deadline: {with_deadline['posting']['facts']}")
        server.wait_for("the analysis of the changed posting", lambda: not server.get(f"/api/leads/{blue}")["auto_analysis"]["pending"])
        card = next(l for l in server.get("/api/leads")["leads"] if l["id"] == blue)
        check((card["closes_on"], card["closes_in_days"], card["closing_soon"]) == (closes.isoformat(), 3, True),
              f"closing soon: {card['closes_on']}, {card['closes_in_days']}, {card['closing_soon']}")
        step(f"saved job analysed without a click (fit {scored['lead']['fit_score']}/100, not twice); "
             f"deadline {closes.isoformat()} read from the posting → closing soon")

        packed = server.apply_pack(blue, comment="start 1 February", language="en", questions=["When can you start?"])
        check(packed["status"] == "done" and packed["pack_result"] == {"cv": "made", "letter": "made", "answers": "made", "errors": {}},
              f"apply pack: {packed['status']} {packed['pack_result']} {packed['error']}")
        check(packed["stages_seen"][-1] == "done" and packed["version_id"], f"apply pack stages: {packed['stages_seen']}")
        docs = server.get(f"/api/leads/{blue}")["docs"]
        check("Blue Yonder Labs" in docs["cover_letter"]["text"], "the pack's cover letter is missing")
        answers = docs["form_answers"]["answers"]
        check(len(answers) == 4 and answers[3]["question"] == "When can you start?" and all(a["answer"] for a in answers),
              f"the pack's form answers: {answers}")
        status, _, raw = server.request("POST", f"/api/leads/{blue}/form-answers/save", {})
        check(status == 409 and b"no_application" in raw, f"answers were saved without an application folder ({status})")
        blue_folder = Path(server.call("POST", f"/api/cv-versions/{packed['version_id']}/save", {})["path"])
        server.call("POST", f"/api/leads/{blue}/form-answers/save", {})
        check((blue_folder / "form_answers.md").read_text(encoding="utf-8").count("\n## ") == 4, "form_answers.md lacks the four answers")
        second = server.apply_pack(blue)
        check(second["pack_result"] == {"cv": "kept", "letter": "kept", "answers": "made", "errors": {}} and second["version_id"] is None,
              f"second apply pack: {second['pack_result']}")
        step("apply pack: CV v1 + cover letter + 4 form answers in one run; saved next to cv.pdf; a second run keeps CV and letter")

        cvs = server.get("/api/cvs")["cvs"]
        check([c["name"] for c in cvs][:5] == ["general", "bank", "base-technical", "base-hybrid", "base-business"],
              f"the base documents are not listed: {[c['name'] for c in cvs]}")
        check(sorted(c["lead_id"] for c in cvs if c["kind"] == "tailored") == sorted([lead["id"], blue]), "the saved tailored CVs are not listed")
        status, headers, bank = server.request("GET", "/api/cvs/bank/pdf")
        check(status == 200 and headers.get("content-type") == "application/pdf", f"the bank PDF answered {status}")
        check("ALEX EXAMPLE" in pypdf.PdfReader(io.BytesIO(bank)).pages[0].extract_text(), "the bank PDF is not the bank")
        check(server.request("GET", "/api/cvs/bank/pdf")[2] == bank, "the cached bank PDF differs")
        tailored = next(c for c in cvs if c["kind"] == "tailored" and c["lead_id"] == lead["id"])
        check(server.request("GET", tailored["pdf_url"])[2] == (folder / "cv.pdf").read_bytes(), "the tailored preview is not cv.pdf")
        reports = server.get("/api/reports")["reports"]
        check(len(reports) == 1 and reports[0]["title"].startswith("Aim for AI deployment roles"), f"reports: {reports}")
        report = server.get("/api/reports/" + urllib.parse.quote(reports[0]["name"]))
        check("<script>" in report["markdown"], "the report is not returned as raw markdown data")
        step(f"CVs view: {len(cvs)} documents, bank compiled on demand and cached; Research: 1 report as data")
        tmp = server.tmp
    check(not tmp.exists(), "the temp state was not cleaned up")
    step("server stopped, temp state removed")
    print("SMOKE OK")


if __name__ == "__main__":
    main(run)
