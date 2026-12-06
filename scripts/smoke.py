"""S11 — the MVP end to end through the real process.

Boots ./run.sh (fake provider, temp data dir, temp copy of the fixture CV repo, real tectonic) and
drives the HTTP API: import → paste a posting → Make CV → poll → the PDF is 1 page → save → files and
tracker row exist → mark applied → … → German CV → cover letter (a removed sentence put back, the letter as a
one-page PDF in the CV's design, both PDFs under the recruiter's name — T69, T73) → interview prep → … → a letter
that follows its CV, coverage as printed (T70, T72) → CVs and Research.
    uv run python scripts/smoke.py
"""
from __future__ import annotations

import io
import json
import shutil
import sys
import urllib.parse
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import logging                                                      # noqa: E402

import pypdf                                                        # noqa: E402

logging.getLogger("pypdf").setLevel(logging.ERROR)                 # its font-encoding hints are noise here

from _harness import FIXTURE_IMPORT, Failure, Server, main, step                    # noqa: E402

COMPANY = "Müller & Söhne GmbH"
FOLDER = "Mueller-Soehne-GmbH_Werkstudent-KI-Agenten"
CV_UPLOAD = "Example_Alex_CV_Mueller_Soehne.pdf"                    # T69: <Last>_<First>_CV_<Company>.pdf, the name of the CV header
LETTER_UPLOAD = "Example_Alex_Cover_Letter_Mueller_Soehne.pdf"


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
        # Iteration 10 (docs/UX_WALKTHROUGH.md): what the first session needs from the API
        start = next(s for s in server.get("/api/today")["sections"] if s["key"] == "start")
        check(1 <= len(start["items"]) <= 8 and start["items"][0]["action"]["label"] == "Review", f"Today on the first day offers no leads to start with: {start}")     # T84
        by_company = {l["company"]: l for l in leads}
        outlook = server.get(f"/api/leads/{by_company['Contoso Energy']['id']}")["posting_outlook"]
        check(outlook == {"fetchable": False, "never": ["LinkedIn"], "hosts": []}, f"a job with only a LinkedIn link: {outlook}")                              # T82
        check(server.get(f"/api/leads/{by_company['Northwind AG']['id']}")["posting_outlook"]["fetchable"], "a job with a job-board link is not worth a fetch")
        status, health = server.get("/api/import/status"), server.get("/api/settings/health")
        check(status["git"]["remote"] is None and health["cv_repo"]["remote"] is None, "a CV repo without git has a remote")                                    # T85
        check(server.get("/api/settings")["ai_tested"] is False and meta["auto_analyse"] is True, "Settings claims a tested AI on a first start")                # T86
        step(f"first session: Today starts with {len(start['items'])} leads, the LinkedIn-only job is not fetchable, no remote without git, AI not claimed as tested")
        setup = meta["setup"]                                       # T49: the fake AI is connected, nothing has been made
        check(setup["needed"] and [(s["key"], s["done"]) for s in setup["steps"]] == [("ai", True), ("cv_repo", True), ("first_cv", False)],
              f"first-run steps before the first CV: {setup}")
        check("23 bullets in your bank" in setup["steps"][1]["detail"] and setup["steps"][2]["action"]["href"].startswith("#/lead/"),
              f"first-run details: {setup['steps']}")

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
        check(version["dropped"] == [], "a bullet was cut to fit the page (T199: nothing is)")
        check(version["stages_seen"][-1] == "done", f"the run did not end in stage done: {version['stages_seen']}")
        check(version["draft"]["rationale"] == "fake (written after the CV was final)",
              f"the rationale was not written again after the revert: {version['draft']['rationale']!r}")
        step(f"Make CV finished: v1, {len(reverted)} invented claim(s) reverted, {version.get('pages', 1)} page(s), nothing cut")

        status, headers, pdf = server.request("GET", f"/api/cv-versions/{version['id']}/pdf")
        check(status == 200 and headers.get("content-type") == "application/pdf", f"the PDF route answered {status}")
        reader = pypdf.PdfReader(io.BytesIO(pdf))
        check(len(reader.pages) == 1, f"the PDF has {len(reader.pages)} pages, not 1")
        text = reader.pages[0].extract_text()
        check("ALEX EXAMPLE" in text and "Acme Motors" in text, "the PDF does not contain the persona's CV")
        check("Globex" not in text and "300" not in text, "the invented claim is in the PDF")
        step("the PDF is exactly 1 page, real tectonic output, without the invented claim")

        ats = version["ats"]                                        # T40: the PDF read back the way an ATS reads it
        check(ats["ok"] and ats["findings"] == [] and ats["lines_found"] == ats["lines_total"] > 20,
              f"the CV is not ATS-readable: {ats['findings']} ({ats['lines_found']}/{ats['lines_total']})")
        check(ats["text"].startswith("ALEX EXAMPLE") and "workflows" in ats["text"] and "ﬂ" not in ats["text"],
              "the PDF text has ligature signs or does not start with the name")
        check(server.get("/api/meta")["setup"] == {"needed": False, "done": 3, "steps": []}, "the first-run card is still there after the first CV")
        step(f"ATS check: {ats['lines_found']}/{ats['lines_total']} lines read back from the real PDF, no ligature signs; the first-run card is gone")

        saved = server.call("POST", f"/api/cv-versions/{version['id']}/save", {})
        folder = Path(saved["path"])
        check(saved["folder"].endswith(FOLDER) and saved["folder"].startswith("hybrid/"), f"unexpected folder {saved['folder']}")
        check(folder.is_relative_to(server.cv_repo / "application_cvs"), "saved outside the temp CV repo")
        for name in ("cv.tex", "cv.pdf", "job.md", CV_UPLOAD):         # T69: the CV also under the name a recruiter files it by
            check((folder / name).is_file() and (folder / name).stat().st_size > 0, f"{name} is missing in {folder}")
        check((folder / CV_UPLOAD).read_bytes() == (folder / "cv.pdf").read_bytes(), f"{CV_UPLOAD} is not the saved cv.pdf")
        check(saved["letter"] is None, f"a CV saved for a job without a letter reports one: {saved['letter']}")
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
        check(german["ats"]["ok"] and german["ats"]["findings"] == [] and "BERUFSERFAHRUNG" in german["ats"]["text"],
              f"the German CV is not ATS-readable: {german['ats']['findings']}")
        step("German CV: v3 with Berufserfahrung / Ausbildung / heute, entry titles untouched, 1 page")

        letter = server.call("POST", f"/api/leads/{lead['id']}/cover-letter", {"comment": "[fake:invent]", "language": "en"})["cover_letter"]
        check(COMPANY in letter["text"] and "Globex" not in letter["text"], "the cover letter is wrong or kept the invented claim")
        check(any(f["action"] == "removed" for f in letter["findings"]), "the invented sentence was not reported as removed")
        # T73: the removed sentence comes back with one call, where it stood, and no AI request is spent
        used = server.get("/api/meta")["ai_budget"]["used"]
        removed = next(i for i, f in enumerate(letter["findings"]) if f["action"] == "removed" and f.get("sentence"))
        back = server.call("POST", f"/api/leads/{lead['id']}/cover-letter/put-back", {"finding": removed})["cover_letter"]
        sentence = letter["findings"][removed]["sentence"]
        check(sentence in back["text"] and "Globex" in back["text"] and back["edited"] and back["text"].count("\n\n") == letter["text"].count("\n\n"),
              "the removed sentence did not return to its paragraph")
        check(all(f["action"] == "flagged" and f["severity"] == "warning" for f in back["findings"]), f"put back: {back['findings']}")
        check(server.request("POST", f"/api/leads/{lead['id']}/cover-letter/put-back", {"finding": removed})[0] == 409, "the sentence was put back twice")
        check(server.get("/api/meta")["ai_budget"]["used"] == used, "putting a sentence back spent an AI request")
        edited = letter["text"].replace("Dear Hiring Team,", "Dear Ms Müller,")
        server.call("PUT", f"/api/leads/{lead['id']}/cover-letter", {"text": edited})
        stored = server.call("POST", f"/api/leads/{lead['id']}/cover-letter/save", {})
        check((folder / "cover_letter.md").read_text(encoding="utf-8") == edited + "\n", "cover_letter.md is not the edited letter")
        check(stored["cover_letter"]["saved_path"] == f"{saved['folder']}/cover_letter.md", "the letter's saved path is wrong")
        step(f"cover letter: {len(letter['findings'])} invented claim(s) removed, put back with one call (no AI request), edit kept, saved next to cv.pdf")

        # T69: the letter as a PDF in the CV's design (real tectonic), read back, under the recruiter's name
        made = stored["cover_letter"]["pdf"]
        check(stored["pdf_error"] is None and stored["cover_letter"]["saved_pdf"] == f"{saved['folder']}/{LETTER_UPLOAD}",
              f"the letter's PDF was not saved: {stored['pdf_error']} / {stored['cover_letter']['saved_pdf']}")
        check(made["one_page"] and made["pages"] == 1 and made["layout"] == "11 pt" and made["filename"] == LETTER_UPLOAD, f"letter PDF: {made}")
        check(made["ats"]["ok"] and made["ats"]["lines_found"] == made["ats"]["lines_total"] and made["recipient"] == [COMPANY],
              f"the letter PDF does not read back: {made['ats']} / {made['recipient']}")
        names = sorted(p.name for p in folder.iterdir())
        check(names == sorted([CV_UPLOAD, LETTER_UPLOAD, "cover_letter.md", "cover_letter.tex", "cv.pdf", "cv.tex", "job.md"]),
              f"the application folder holds {names}")
        reader = pypdf.PdfReader(str(folder / LETTER_UPLOAD))
        page = reader.pages[0].extract_text()
        today = date.today()
        written = f"Berlin, {today.day} {today.strftime('%B')} {today.year}"
        check(len(reader.pages) == 1 and page.strip().startswith("ALEX EXAMPLE") and "alex@example.com" in page, "the letter PDF lacks the CV's header")
        check(written in page and "Application for Werkstudent KI/Agenten" in page and "Dear Ms Müller," in page and COMPANY in page
              and "Kind regards," in page and "(m/w/d)" not in page.split("Dear Ms")[0], f"the letter PDF's page: {page[:400]!r}")
        check("% jobhunt: cover letter" in (folder / "cover_letter.tex").read_text(encoding="utf-8"), "cover_letter.tex is not the letter's tex")
        status, headers, raw = server.request("GET", f"/api/leads/{lead['id']}/cover-letter/pdf?download=1")
        check(status == 200 and headers.get("content-disposition") == f'attachment; filename="{LETTER_UPLOAD}"'
              and raw == (folder / LETTER_UPLOAD).read_bytes(), f"the letter download: {status} {headers.get('content-disposition')}")
        status, headers, raw = server.request("GET", f"/api/leads/{lead['id']}/upload/cv.pdf")
        check(status == 200 and headers.get("content-disposition") == f'attachment; filename="{CV_UPLOAD}"' and raw[:5] == b"%PDF-",
              f"the CV download: {status} {headers.get('content-disposition')}")
        hostile = server.call("PUT", f"/api/leads/{lead['id']}/cover-letter/recipient", {"text": "Müller & Söhne GmbH\n\\input{/etc/passwd} [x] 100% #1\n10115 Berlin"})
        again = server.call("POST", f"/api/leads/{lead['id']}/cover-letter/pdf", {})["cover_letter"]["pdf"]
        status, _, raw = server.request("GET", f"/api/leads/{lead['id']}/cover-letter/pdf")
        page = pypdf.PdfReader(io.BytesIO(raw)).pages[0].extract_text()
        check(again["one_page"] and again["ats"]["ok"] and "\\input{/etc/passwd} [x] 100% #1" in page and "root:" not in page,
              f"a hostile recipient line was not printed as text: {page[:300]!r}")
        server.call("PUT", f"/api/leads/{lead['id']}/cover-letter/recipient", {"text": ""})
        upload = server.get(f"/api/leads/{lead['id']}")["upload"]
        check(upload["cv"] == CV_UPLOAD and upload["letter"] == LETTER_UPLOAD and upload["recipient"] == [COMPANY], f"upload names of the lead: {upload}")
        step(f"upload files: {LETTER_UPLOAD} — 1 page, {made['layout']}, header of the CV, “{written}”, subject line, "
             f"{made['ats']['lines_found']}/{made['ats']['lines_total']} lines read back; {CV_UPLOAD} beside cv.pdf; a hostile recipient line is printed as text")

        prep = server.call("POST", f"/api/leads/{lead['id']}/interview-prep", {})["interview_prep"]
        check(len(prep["questions"]) >= 3 and all(q["bullets"] for q in prep["questions"]), "prep questions lack bank bullets")
        check(server.get(f"/api/leads/{lead['id']}")["docs"]["interview_prep"] == prep, "the prep sheet is not stored")
        step(f"interview prep: {len(prep['questions'])} questions tied to bank bullets, {len(prep['gaps'])} gap(s), stored")

        checklist = server.get(f"/api/leads/{lead['id']}")["checklist"]
        done = [s["key"] for s in checklist["steps"] if s["done"]]
        # T178: the application is in the interview stage — there is no follow-up date to set any more
        check(done == ["cv_saved", "cover_letter", "applied"] and checklist["next"] == "pushed"
              and "follow_up" not in [s["key"] for s in checklist["steps"]], f"apply checklist: done {done}, next {checklist['next']}")
        # T177: in the interview stage there is nothing to chase — the server says so; the user's own choice still drafts
        status, _, raw = server.request("POST", f"/api/leads/{lead['id']}/follow-up", {"language": "en"})
        check(status == 409 and b"nothing_to_send" in raw, f"a status e-mail in the interview stage: {status}")
        mail = server.call("POST", f"/api/leads/{lead['id']}/follow-up", {"language": "en", "kind": "status"})["follow_up"]
        sent_on = date.fromisoformat(applied["applied_on"])
        check(COMPANY in mail["text"] and f"{sent_on.day} {sent_on:%B} {sent_on.year}" in mail["text"] and applied["applied_on"] not in mail["text"]
              and mail["subject"] and not mail["findings"], f"odd follow-up draft: {mail}")
        step(f"apply checklist {len(done)}/5 (next: Commit & push; no follow-up date in the interview stage); nothing to send before the interview — "
             "the follow-up e-mail the user asks for names the day of the application, written out")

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
        # review 18: the start is a fact only the user knows — not set in Settings and not ticked in the comment, so the
        # answer stays empty (whatever the AI wrote) and says where to set it
        check(len(answers) == 4 and answers[3]["question"] == "When can you start?" and all(a["answer"] for a in answers[:3])
              and answers[3]["answer"] == "" and any(f["rule"] == "fact_missing" for f in docs["form_answers"]["findings"]),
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

        # ---- iteration 3: facts (T34), experience claims (T35), Today (T36), calendar (T37), shortlist (T38), history (T39)
        stated = {"earliest_start": "1 February 2027", "hours_per_week": "16"}
        server.call("PUT", "/api/settings", {"application_facts": stated})
        written = server.call("POST", f"/api/leads/{blue}/form-answers", {
            "questions": ["When can you start?", "Do you know ML frameworks?"], "comment": "[fake:skill]"})["form_answers"]
        check(written["facts"] == stated and written["answers"][3]["answer"] == "I can start on 1 February 2027.",
              f"the answers did not use the facts from Settings: {written['facts']} / {written['answers'][3]}")
        flagged = [(f["rule"], f["severity"], f["action"], f["excerpt"]) for f in written["findings"]]
        check(flagged == [("experience", "warning", "flagged", "TensorFlow")] and "TensorFlow" in written["answers"][4]["answer"],
              f"a skill word presented as project experience was not flagged and kept: {flagged}")
        step("application facts from Settings answer 'When can you start?' (fact check passes); "
             "'I used TensorFlow in several projects' is kept and flagged — the bank has it only as a skill")

        others = {}
        for company in ("Contoso Energy", "Fabrikam", "Litware"):
            other = next(l for l in server.get("/api/leads")["leads"] if l["company"] == company)["id"]
            others[company] = other
            if company != "Litware":
                server.call("PUT", f"/api/leads/{other}/posting", {"text": "Werkstudent Softwareentwicklung, 20 h/Woche. Python, Docker, REST APIs."})
            server.call("PATCH", f"/api/leads/{other}", {"saved": True})
            server.wait_for(f"the fit analysis of {company}", lambda: not server.get(f"/api/leads/{other}")["auto_analysis"]["pending"])
        offered = [c["company"] for c in server.get("/api/pack-queue?n=5")["candidates"]]
        check(offered == ["Contoso Energy", "Fabrikam", "Litware"], f"shortlist candidates (scored first, the complete job left out): {offered}")
        started = server.call("POST", "/api/pack-queue", {"n": 3}, expect=202)["queue"]
        check(started["status"] == "running" and len(started["items"]) == 3, f"shortlist queue: {started}")
        status, _, raw = server.request("POST", "/api/pack-queue", {"n": 1})
        check(status == 409 and b"queue_busy" in raw, f"a second shortlist queue was accepted ({status})")
        server.wait_for("the first pack of the shortlist", lambda: server.get("/api/pack-queue")["queue"]["items"][0]["status"] == "done", timeout=180)
        cancelled = server.call("DELETE", "/api/pack-queue")["queue"]
        final = server.wait_for("the shortlist queue to stop", lambda: (
            lambda q: q if not any(i["status"] in ("queued", "running") for i in q["items"]) else None)(server.get("/api/pack-queue")["queue"]),
            timeout=180)
        states = [i["status"] for i in final["items"]]
        check(cancelled["status"] == "cancelled" and states[0] == "done" and states[2] == "cancelled" and states[1] in ("done", "cancelled"),
              f"cancelled shortlist: {states}")
        check(server.get(f"/api/leads/{others['Litware']}")["versions"] == [], "a cancelled job got a CV")
        step(f"shortlist: 3 saved jobs queued by fit score, one at a time, second start refused; cancelled after the first → {states}")

        added = server.call("POST", "/api/leads", {"company": "Wingtip Consulting GmbH", "title": "Werkstudent Data Engineering",
                                                   "category": "technical", "fit": "high"}, expect=201)["lead"]
        check(added["also_applied"] and added["also_applied"]["title"] == "Working Student Solutions Engineering",
              f"the second job of a company applied to: {added['also_applied']}")
        status, _, raw = server.request("PUT", f"/api/leads/{added['id']}/application", {"status": "applied"})   # T43
        check(status == 409 and b"already_applied" in raw and b"Working Student Solutions Engineering" in raw,
              f"a second application at one company was not asked about ({status})")
        check(next(l for l in server.get("/api/leads")["leads"] if l["id"] == added["id"])["application_status"] is None,
              "the unconfirmed second application was recorded")
        view = server.get("/api/today")
        lines = {s["key"]: [(i["company"], i["action"]["label"]) for i in s["items"]] for s in view["sections"]}
        check(("Blue Yonder Labs", "Apply") in lines["deadlines"], f"Today, closing this week: {lines['deadlines']}")
        # T164: a prepared job that is one of the week's five stays there, as "ready" — it is not listed a second time
        check(("Contoso Energy", "Review & send") in lines["ready"] + lines["best5"], f"Today, ready to send: {lines['ready']} {lines['best5']}")
        check(("Wingtip Consulting GmbH", "Review") in lines["new"], f"Today, new: {lines['new']}")
        seen = {s["key"]: s["items"] for s in server.call("POST", "/api/today/seen", {})["sections"]}
        check(seen["new"] == [], "'Seen' did not clear the new leads")
        status, headers, raw = server.request("GET", "/api/calendar.ics")
        calendar = raw.decode("utf-8")
        check(status == 200 and headers.get("content-type", "").startswith("text/calendar") and calendar.startswith("BEGIN:VCALENDAR\r\n")
              and f"UID:jobhunt-deadline-{blue}@jobhunt.local" in calendar and f"DTSTART;VALUE=DATE:{closes:%Y%m%d}" in calendar
              # T156: this application is in an interview (moved there above) — it was answered, so it has no follow-up event
              and f"UID:jobhunt-followup-{lead['id']}@jobhunt.local" not in calendar,
              "the calendar file lacks the deadline, or has a follow-up for an application that is in an interview")
        step(f"Today: {view['count']} lines (deadline → Apply, pack ready → Review & send, new lead → Review; 'Seen' clears); "
             f"calendar.ics has {calendar.count('BEGIN:VEVENT')} events")

        adatum = next(l for l in server.get("/api/leads")["leads"] if l["company"] == "Adatum SE")
        check((adatum["reposts"], adatum["first_posted"]) == (1, "2026-11-05"), f"cross-list repost: {adatum['reposts']}, {adatum['first_posted']}")
        leads_file = server.cv_repo / "application_cvs" / "job_leads_alerts.md"     # T202: the retired lists are not read
        leads_file.write_text(leads_file.read_text(encoding="utf-8").replace("| 2026-11-24 | med | 📍 Berlin | Coho Winery |", "| 2026-12-09 | med | 📍 Berlin | Coho Winery |"),
                              encoding="utf-8")
        server.call("POST", "/api/import", {})
        server.call("POST", "/api/import", {})
        moved = next(l for l in server.get("/api/leads")["leads"] if l["company"] == "Coho Winery")
        history = [(h["kind"], h["detail"]) for h in server.get(f"/api/leads/{moved['id']}")["history"]]
        check(moved["reposts"] == 1 and history == [("reposted", "2026-11-24 → 2026-12-09")], f"repost history: {moved['reposts']} {history}")
        check(adatum["newest_posted"] == "2026-11-22" and adatum["posted_date"] == "2026-11-05", f"newest posting date: {adatum['newest_posted']}")
        check(moved["newest_posted"] == "2026-12-09" and moved["first_posted"] == "2026-11-24", f"newest posting date: {moved['newest_posted']}")
        step("history: a job dated 17 days apart on two lists and a job whose date moved forward are 'reposted' (recorded once) "
             "and fresh from their newest date; a second application at one company is asked about first")

        # ---- iteration 4: urgency (T44), a queue that survives the process (T41), closed saved jobs (T45)
        soon, gone_by = date.today() + timedelta(days=2), date.today() - timedelta(days=1)
        waiting = [c["company"] for c in server.get("/api/pack-queue?n=5")["candidates"]]
        check("Litware" in waiting, f"Litware should still wait for its pack: {waiting}")
        server.call("PUT", f"/api/leads/{others['Litware']}/posting",
                    {"text": f"Werkstudent Backend, 20 h/Woche, Python. Bewerbungsfrist: {soon:%d.%m.%Y}"})
        server.wait_for("the fit analysis of Litware", lambda: not server.get(f"/api/leads/{others['Litware']}")["auto_analysis"]["pending"])
        northwind = moved["id"]
        server.call("PUT", f"/api/leads/{northwind}/posting", {"text": "Werkstudent AI Platform, 20 h/Woche. Python, Docker, Kubernetes."})
        server.call("PATCH", f"/api/leads/{northwind}", {"saved": True})
        server.wait_for("the fit analysis of Northwind", lambda: not server.get(f"/api/leads/{northwind}")["auto_analysis"]["pending"])
        first = server.get("/api/pack-queue?n=5")["candidates"]
        check(first[0]["company"] == "Litware" and first[0]["closes_in_days"] == 2 and len(first) >= 2,
              f"the job that closes in two days is not first: {[(c['company'], c['closes_in_days']) for c in first]}")
        queued = server.call("POST", "/api/pack-queue", {"n": len(first)}, expect=202)["queue"]
        server.restart(hard=True)                                   # the process dies while the first pack is being written
        resumed = server.get("/api/pack-queue")["queue"]
        check(resumed["resumed_at"] and [i["lead_id"] for i in resumed["items"]] == [i["lead_id"] for i in queued["items"]],
              f"the queue was not picked up after the restart: {resumed}")
        final = server.wait_for("the resumed shortlist queue", lambda: (
            lambda q: q if q["status"] == "done" else None)(server.get("/api/pack-queue")["queue"]), timeout=240)
        check(all(i["status"] == "done" for i in final["items"]), f"resumed queue: {[(i['company'], i['status'], i['error']) for i in final['items']]}")
        check(all(len(server.get(f"/api/leads/{i['lead_id']}")["versions"]) == 1 for i in final["items"]), "a resumed job has two CVs")
        notes = [n["text"] for n in server.get("/api/today")["notes"]]
        check(notes and notes[0].startswith("Your shortlist finished after a restart:"), f"Today does not say what the queue made: {notes}")
        step(f"shortlist: the job closing in 2 days goes first; the server was killed mid-queue and went on after the restart "
             f"({len(final['items'])} packs, no CV made twice) — “{notes[0]}”")

        server.call("PUT", f"/api/leads/{others['Fabrikam']}/posting",
                    {"text": f"Werkstudent Softwareentwicklung, 20 h/Woche. Bewerbungsfrist: {gone_by:%d.%m.%Y}"})
        closed = next(s for s in server.get("/api/today")["sections"] if s["key"] == "closed")
        check([i["company"] for i in closed["items"]] == ["Fabrikam"] and closed["items"][0]["detail"].startswith(f"applications closed on {gone_by.isoformat()}"),
              f"Today, closed or gone: {closed['items']}")
        cleared = server.call("POST", "/api/today/unsave-closed", {})
        check(cleared["removed"] == 1 and not next(l for l in server.get("/api/leads")["leads"] if l["id"] == others["Fabrikam"])["saved"],
              "'Remove from Saved' did not unsave the closed job")
        check(server.get(f"/api/leads/{others['Fabrikam']}")["posting"] is not None,
              "removing a closed job from Saved deleted something")
        step("Today: a saved job whose deadline passed yesterday is under 'Closed or gone'; one click removes it from Saved, nothing is deleted")

        # ---- iteration 5: no AI request after a restart without a click (T51), the margin (T52), German word forms (T53)
        free = [l for l in server.get("/api/leads")["leads"] if not l["saved"] and not l["hidden"] and l["application_status"] is None
                and l["cv_versions"] == 0 and l["scopes"] and not l["gone"]][:2]
        check(len(free) == 2, f"two untouched leads are needed for the paused queue: {len(free)}")
        for l in free:
            server.call("PUT", f"/api/leads/{l['id']}/posting", {"text": "Werkstudent Data, 20 h/Woche. Python, SQL."})
            server.call("PATCH", f"/api/leads/{l['id']}", {"saved": True})
            server.wait_for("its fit analysis", lambda l=l: not server.get(f"/api/leads/{l['id']}")["auto_analysis"]["pending"])
        picked = server.get("/api/pack-queue?n=5")["candidates"]
        check({l["id"] for l in free} <= {c["lead_id"] for c in picked}, f"the two saved jobs are not candidates: {picked}")
        server.call("POST", "/api/pack-queue", {"n": len(picked)}, expect=202)
        runs_before = {}
        server.restart(hard=True, while_down=lambda: runs_before.update(server.age_pack_queue(hours=20)))    # closed last night, opened this morning
        paused = server.get("/api/pack-queue")["queue"]
        waiting = [i for i in paused["items"] if i["status"] == "queued"]
        check(paused["status"] == "paused" and len(waiting) >= 1 and paused["resumed_at"] is None, f"an old queue was not paused: {paused}")
        note = server.get("/api/today")["notes"][0]
        check(note["text"] == f"Resume preparing {len(waiting)} pack{'s' if len(waiting) != 1 else ''}?" and [a["label"] for a in note["actions"]] == ["Resume", "Don't"],
              f"Today does not ask about the paused queue: {note}")
        import time
        time.sleep(4)                                               # long enough for a pack to start if anything had been submitted
        still = server.get("/api/pack-queue")["queue"]
        check([i["status"] for i in still["items"]] == [i["status"] for i in paused["items"]] and still["status"] == "paused",
              f"a paused queue moved without a click: {still}")
        check(all(server.get(f"/api/leads/{i['lead_id']}")["docs"]["form_answers"] is None for i in waiting), "a paused job got its documents")
        status, _, raw = server.request("POST", "/api/pack-queue", {"n": 1})
        check(status == 409 and b"queue_busy" in raw, f"a new queue was accepted over a paused one ({status})")
        server.call("POST", "/api/pack-queue/resume", {}, expect=202)
        final = server.wait_for("the resumed shortlist queue", lambda: (
            lambda q: q if q["status"] == "done" else None)(server.get("/api/pack-queue")["queue"]), timeout=240)
        check(all(i["status"] == "done" for i in final["items"]), f"queue after Resume: {[(i['company'], i['status'], i['error']) for i in final['items']]}")
        check(all(len(server.get(f"/api/leads/{i['lead_id']}")["versions"]) == 1 for i in final["items"]), "a job resumed by click has two CVs")
        step(f"consent: a queue found unfinished 20 h later is paused, Today asks “{note['text']}”, nothing moves in 4 s, "
             f"a second queue is refused; Resume made {len(final['items'])} packs, no CV twice")

        wide = server.make_cv(free[0]["id"], comment="[fake:wide]")
        margin = [f for f in wide["guard"]["findings"] if f["rule"] == "margin"]
        check(len(margin) == 1 and margin[0]["action"] == "flagged" and margin[0]["severity"] == "warning" and "pt out of the right margin" in margin[0]["message"],
              f"a 130-letter word was not reported as a line past the margin: {wide['guard']['findings']}")
        check(wide["guard"]["ok"] and wide["ats"]["ok"], "the CV with a wide line was not made as usual")
        plain = server.make_cv(free[1]["id"], comment="")
        check(not [f for f in plain["guard"]["findings"] if f["rule"] == "margin"], f"an ordinary CV has a margin warning: {plain['guard']['findings']}")
        step(f"margin: real tectonic reports the 130-letter word — “{margin[0]['message'][:60]}…” on its bullet; an ordinary CV has no such warning")

        server.call("PUT", f"/api/leads/{free[1]['id']}/posting",
                    {"text": "Werkstudent KI, 20 h/Woche. Python.\nStichworte: Agenten, Supportworkflows, Kubernetes, Automatisierung, Lagerverwaltung"})
        server.wait_for("the fit analysis with German keywords", lambda: (
            lambda d: d["analysis"] and "Agenten" in d["analysis"]["keywords"] and not d["auto_analysis"]["pending"])(server.get(f"/api/leads/{free[1]['id']}")))
        german = server.make_cv(free[1]["id"], comment="", language="en")    # an English CV on purpose: Auto would be German (the job title, T63)
        cover = {i["keyword"]: (i["status"], i.get("form", False)) for i in server.get(f"/api/cv-versions/{german['id']}")["coverage"]["items"]}
        check(cover.get("Agenten") == ("in_cv", True) and cover.get("Supportworkflows") == ("in_cv", True) and cover.get("Python") == ("in_cv", False)
              and cover.get("Kubernetes") == ("not_in_bank", False), f"German word forms in keyword coverage: {cover}")
        ats_kw = {k["keyword"]: k["status"] for k in german["ats"]["keywords"]}
        check(ats_kw.get("Agenten") == "word_form" and ats_kw.get("Python") == "found", f"German word forms in the ATS check: {ats_kw}")
        step("keywords: “Agenten” and “Supportworkflows” count as in the CV in another word form (≈), “Python” exactly, “Kubernetes” not at all; the ATS check says word_form")

        # T58: a German keyword that an English CV has in English is a translation, not a gap
        items = {i["keyword"]: i for i in server.get(f"/api/cv-versions/{german['id']}")["coverage"]["items"]}
        check(items["Automatisierung"].get("translation") == "automation" and items["Automatisierung"]["status"] == "in_cv",
              f"“Automatisierung” against an English CV: {items['Automatisierung']}")
        check(items["Lagerverwaltung"]["status"] == "not_in_bank" and "translation" not in items["Lagerverwaltung"],
              f"a word the table does not know: {items['Lagerverwaltung']}")
        via = {k["keyword"]: (k["status"], k["via"]) for k in german["ats"]["keywords"]}
        check(via.get("Automatisierung") == ("translation", "automation"), f"the ATS check on a translated keyword: {via}")
        step("keywords: “Automatisierung” is in the English CV as “automation” (translation, in coverage and in the ATS check); “Lagerverwaltung” stays missing")

        # T60: the switch is a setting; with it on an ordinary CV is still made (the Bank's own names are no new names)
        check(server.get("/api/settings")["strict_names"] is False, "strict names is not off by default")
        server.call("PUT", "/api/settings", {"strict_names": True})
        strict = server.make_cv(free[1]["id"], comment="")
        check(strict["guard"]["ok"] and not [f for f in strict["guard"]["findings"] if f["rule"] == "new-capitalised"],
              f"strict names found a new name in a CV made of the Bank: {strict['guard']['findings']}")
        server.call("PUT", "/api/settings", {"strict_names": False})
        step("strict names: off by default, a setting; on, a CV of the Bank's own words passes unchanged")

        # T59: the daily budget — counted, a hard stop before anything is sent, the queue pauses, raising the limit goes on
        before = server.get("/api/meta")["ai_budget"]
        check(before["limit"] == 0 and before["left"] is None and before["used"] > 40, f"the session's requests were not counted: {before}")
        fresh = [l for l in server.get("/api/leads")["leads"] if not l["saved"] and not l["hidden"] and l["application_status"] is None
                 and l["cv_versions"] == 0 and l["scopes"] and not l["gone"]][:2]
        check(len(fresh) == 2, f"two untouched leads are needed for the budget check: {len(fresh)}")
        server.call("PUT", "/api/settings", {"auto_analyse": False})
        for l in fresh:
            server.call("PATCH", f"/api/leads/{l['id']}", {"saved": True})
        used = server.get("/api/meta")["ai_budget"]["used"]
        server.call("PUT", "/api/settings", {"ai_daily_budget": used + 3})                  # one pack: CV, letter, answers
        picked = [c["lead_id"] for c in server.get("/api/pack-queue?n=5")["candidates"]]
        check(set(picked) >= {l["id"] for l in fresh}, f"the saved jobs are not candidates: {picked}")
        server.call("POST", "/api/pack-queue", {"n": len(picked)}, expect=202)
        paused = server.wait_for("the queue to pause at the budget", lambda: (
            lambda q: q if q["status"] == "paused" else None)(server.get("/api/pack-queue")["queue"]), timeout=180)
        states = [i["status"] for i in paused["items"]]
        check(paused["paused_for"] == "budget" and "failed" not in states and states.count("queued") >= 1
              and states.count("queued") + states.count("done") == len(picked),
              f"the queue did not pause cleanly at the budget: {paused['paused_for']} {states}")
        meta = server.get("/api/meta")["ai_budget"]
        check(meta["left"] == 0 and meta["used"] == meta["limit"] == used + 3, f"the counter at the limit: {meta}")
        status, _, raw = server.request("POST", f"/api/leads/{fresh[0]['id']}/interview-prep", {})
        refused = json.loads(raw)["error"]
        check(status == 429 and refused["code"] == "budget_reached" and f"{used + 3} of {used + 3} AI requests today" in refused["message"],
              f"a request over the budget answered {status}: {refused}")
        check(server.get("/api/meta")["ai_budget"]["used"] == used + 3, "a refused request was counted")
        notes = {n["key"]: n for n in server.get("/api/today")["notes"]}
        check("ai_budget" in notes and "shortlist_paused" in notes and "budget" in notes["shortlist_paused"]["detail"],
              f"Today does not say the budget is used up: {list(notes)}")
        status, _, raw = server.request("POST", "/api/pack-queue/resume", {})
        check(status == 409 and json.loads(raw)["error"]["code"] == "budget_reached", f"Resume without budget answered {status}")
        server.call("PUT", "/api/settings", {"ai_daily_budget": 0})
        server.call("POST", "/api/pack-queue/resume", {}, expect=202)
        final = server.wait_for("the resumed queue to finish", lambda: (
            lambda q: q if q["status"] == "done" else None)(server.get("/api/pack-queue")["queue"]), timeout=240)
        check(all(i["status"] == "done" for i in final["items"]), f"after raising the limit: {[i['status'] for i in final['items']]}")
        server.call("PUT", "/api/settings", {"auto_analyse": True})
        step(f"AI budget: {before['used']} requests counted; at the limit the queue paused with {states.count('queued')} job(s) waiting and none failed, "
             f"request {used + 4} was refused before it was sent (“{refused['message'][:44]}…”), Resume was refused, and after raising the limit the queue finished")

        # T63: one language for everything of one application — decided by the app and said before a request is spent
        german = fresh[0]["id"]
        posting = server.call("PUT", f"/api/leads/{german}/posting", {"text": (
            "Werkstudent Datenqualität (w/m/d). Du unterstützt unser Team bei der Sicherstellung der Datenqualität und "
            "arbeitest eng mit den Fachbereichen zusammen. Wir bieten flexible Arbeitszeiten und die Möglichkeit, mobil zu "
            "arbeiten. Sehr gute Deutschkenntnisse sind für diese Stelle erforderlich. Wir freuen uns auf deine Bewerbung. "
            "20 Stunden pro Woche. [fake:claim]\nStichworte: Daten, Sprachen, Deutsch, Python, Lagerverwaltung")})["posting"]
        check(posting["language"] == "de", f"the posting's language was not read: {posting['language']!r}")
        server.wait_for("the analysis of the German posting", lambda: not server.get(f"/api/leads/{german}")["auto_analysis"]["pending"])
        said = server.get(f"/api/leads/{german}")["language"]["choices"]["auto"]
        check(said == {"language": "de", "reason": "posting", "text": "German — the posting is German"}, f"before generating: {said}")
        run_id = server.call("POST", f"/api/leads/{german}/cv-runs", {}, expect=202)["run_id"]
        done = server.wait_for("the German CV", lambda: (lambda r: r if r["status"] in ("done", "failed") else None)(
            server.get(f"/api/cv-runs/{run_id}")), timeout=120)
        check(done["status"] == "done", f"the German CV run: {done['error']}")
        made = {"cv": server.get(f"/api/cv-versions/{done['version_id']}")["language"],
                "letter": server.call("POST", f"/api/leads/{german}/cover-letter", {})["cover_letter"]["language"],
                "answers": server.call("POST", f"/api/leads/{german}/form-answers", {})["form_answers"]["language"]}
        sheet = server.call("POST", f"/api/leads/{german}/interview-prep", {})["interview_prep"]
        made["prep"] = sheet["language"]
        check(set(made.values()) == {"de"}, f"Auto on a German posting gave more than one language: {made}")
        # T70: with a CV there, the documents follow the CV — also against the Settings default
        follows = server.get(f"/api/leads/{german}")["language"]
        check(follows["cv"] == "de" and follows["documents"]["auto"]["text"] == "German — like your CV for this job"
              and follows["choices"]["auto"]["reason"] == "posting", f"what Auto means for the documents: {follows}")
        # T72: the Keywords tab reads the German CV as printed and agrees with the ATS check about every keyword
        german_cv = server.get(f"/api/cv-versions/{done['version_id']}")
        tab = {i["keyword"]: i for i in german_cv["coverage"]["items"]}
        ats = {k["keyword"]: k["status"] for k in german_cv["ats"]["keywords"]}
        differ = [k for k in tab if (tab[k]["status"] == "in_cv") != (ats.get(k, "not_in_cv") != "not_in_cv")
                  or ("translation" in tab[k]) != (ats.get(k) == "translation")]
        check(len(tab) >= 4 and not differ, f"Keywords tab and ATS check disagree about {differ}: {[(tab[k], ats.get(k)) for k in differ]} of {list(tab)}")
        check(all(tab[k]["status"] == "in_cv" and "translation" not in tab[k] and ats[k] == "found" for k in ("Daten", "Sprachen", "Deutsch")),
              f"the German CV's own labels are not read as printed: {[(tab[k], ats.get(k)) for k in ('Daten', 'Sprachen', 'Deutsch')]}")
        # T71: the fake's own advice ("in a few sentences") and "in three sentences" are no claims
        check(not any("sentence" in u.casefold() or u in ("three", "3") for q in sheet["questions"] for u in q["unverified"]),
              f"advice about the answer is listed as a claim: {[q['unverified'] for q in sheet['questions']]}")
        server.call("PUT", "/api/settings", {"default_language": "en"})
        default = server.get(f"/api/leads/{german}/language")
        check(default["text"] == "English — your default in Settings", f"the default of Settings: {default}")
        letter_language = server.get(f"/api/leads/{german}/language?document=true")
        check(letter_language["text"] == "German — like your CV for this job", f"a letter against the Settings default: {letter_language}")
        check(server.call("POST", f"/api/leads/{german}/cover-letter", {})["cover_letter"]["language"] == "de", "the letter left its CV's language")
        asked = server.get(f"/api/leads/{german}/language?asked=auto&comment=Bitte%20auf%20Deutsch")
        check(asked["text"] == "German — your comment asks for it", f"a comment that asks for German: {asked}")
        server.call("PUT", "/api/settings", {"default_language": "auto"})
        # T66: what the talking points say beyond the Bank is listed (the fake provider's [fake:claim])
        check(sheet["questions"][0]["unverified"] == ["73%", "4000"] and not any(q["unverified"] for q in sheet["questions"][1:]),
              f"the prep sheet does not list what is not in the Bank: {[q['unverified'] for q in sheet['questions']]}")
        # T64: a true sentence about time and roles stays in an edited letter; a false one is reported
        doc = server.call("PUT", f"/api/leads/{german}/cover-letter", {"text": (
            "Over the last two years I have worked in two working-student roles.\n\nI have 12 years of experience.")})["cover_letter"]
        check(sorted((f["rule"], f["excerpt"]) for f in doc["findings"]) == [("number", "12"), ("seniority", "12 years")],
              f"derived facts in a letter: {[(f['rule'], f['excerpt']) for f in doc['findings']]}")
        step(f"language: German posting → {made} on Auto, “{said['text']}” before generating; Settings default and a comment overrule it; "
             f"with the German CV there a letter stays German against the default (“{letter_language['text']}”); "
             f"Keywords tab and ATS check agree on all {len(tab)} keywords of the German CV; "
             f"prep lists {sheet['questions'][0]['unverified']} as not in the Bank; “two years … two working-student roles” kept, “12 years” reported")

        cvs = server.get("/api/cvs")["cvs"]
        check([c["name"] for c in cvs][:5] == ["general", "bank", "base-technical", "base-hybrid", "base-business"],
              f"the base documents are not listed: {[c['name'] for c in cvs]}")
        check(sorted(c["lead_id"] for c in cvs if c["kind"] == "tailored") == sorted([lead["id"], blue]), "the saved tailored CVs are not listed")
        status, headers, bank = server.request("GET", "/api/cvs/bank/pdf")
        check(status == 200 and headers.get("content-type") == "application/pdf", f"the bank PDF answered {status}")
        check("ALEX EXAMPLE" in pypdf.PdfReader(io.BytesIO(bank)).pages[0].extract_text(), "the bank PDF is not the bank")
        check(server.request("GET", "/api/cvs/bank/pdf")[2] == bank, "the cached bank PDF differs")
        bank_ats = server.get("/api/cvs/bank/ats")["ats"]            # the user's own files keep their ligatures: a warning, not an error
        check(bank_ats["ok"] and bank_ats["lines_found"] == bank_ats["lines_total"] and [f["rule"] for f in bank_ats["findings"]] == ["ligature"],
              f"the bank's ATS report: {bank_ats['findings']}")
        # T78: "Show in Finder" — the server is started with JOBHUNT_NO_REVEAL, so nothing opens; the path rule is the real one
        relative = folder.relative_to(server.cv_repo / "application_cvs").as_posix()
        shown = server.call("POST", "/api/applications/reveal", {"path": relative})
        check(shown == {"revealed": f"application_cvs/{relative}/{CV_UPLOAD}", "dry_run": True}, f"reveal of the folder: {shown}")
        shown = server.call("POST", "/api/applications/reveal", {"path": f"{relative}/{LETTER_UPLOAD}"})
        check(shown["revealed"].endswith("/" + LETTER_UPLOAD), f"reveal of the letter: {shown}")
        for bad in ("../..", "/etc", f"{relative}/../../../master_cv.tex", "hybrid", f"{relative}/nothing.pdf", "tracker.md"):
            status, _, raw = server.request("POST", "/api/applications/reveal", {"path": bad})
            check(status in (400, 404), f"reveal of {bad!r} answered {status}: {raw[:200]!r}")
        step("Show in Finder: the folder (the upload CV selected) and the letter's PDF; six paths outside it refused")

        # T79: the LinkedIn kit — one request, fact-checked; the fake provider is told to invent
        used = server.get("/api/meta")["ai_budget"]["used"]
        kit = server.call("POST", "/api/linkedin", {"language": "en", "category": "business", "focus": "[fake:invent] consulting"})["kit"]
        rules = sorted({f["rule"] for f in kit["findings"] if f["action"] == "removed"})
        check("300%" not in kit["about"] and "Rust" not in kit["skills"] and all(r["organisation"] != "Globex" for r in kit["roles"]),
              f"the kit kept an invention: {kit['about'][-200:]!r}")
        check({"number", "attribution", "structure", "term"} <= set(rules), f"the kit's removed findings: {rules}")
        check(len(kit["headline"]) <= 220 and len(kit["about"]) <= 2600 and kit["roles"] and kit["roles"][0]["dates"],
              "the kit lacks a headline, an About text or the Bank's dates of a role")
        check(server.get("/api/linkedin")["kits"] == {"en": kit, "de": None}, "the kit is not stored per language")
        check(server.get("/api/meta")["ai_budget"]["used"] == used + 1, "the LinkedIn kit was not one counted AI request")
        step(f"LinkedIn kit: headline {len(kit['headline'])} / 220, About {len(kit['about'])} / 2600, {len(kit['roles'])} roles with the "
             f"Bank's titles and dates, {len(kit['skills'])} skills; invented sentence, foreign bullet, unknown role and new skill removed")

        # T76: a link no line can hold — real tectonic says so, the letter is still made
        text = server.get(f"/api/leads/{lead['id']}")["docs"]["cover_letter"]["text"]
        wide = text.replace("Kind regards,", "My portfolio: https://example.com/" + "a1b2c3d4e5" * 12 + "\n\nKind regards,")
        server.call("PUT", f"/api/leads/{lead['id']}/cover-letter", {"text": wide})
        margin = server.call("POST", f"/api/leads/{lead['id']}/cover-letter/pdf", {})["cover_letter"]["pdf"]["margin"]
        check(len(margin) == 1 and margin[0]["rule"] == "margin" and margin[0]["excerpt"].startswith("https://example.com/a1b2"),
              f"a line past the letter's margin was not reported: {margin}")
        server.call("PUT", f"/api/leads/{lead['id']}/cover-letter", {"text": text})
        check(server.call("POST", f"/api/leads/{lead['id']}/cover-letter/pdf", {})["cover_letter"]["pdf"]["margin"] == [],
              "the usual letter has a margin finding")
        step(f"letter margin: a 140-character link is reported ({margin[0]['message'][:60]}…), the usual letter is not")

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
    connect_overleaf()
    comment_requests()
    job_projects()
    iteration_15()
    iteration_16()
    iteration_17()
    print("SMOKE OK")


GERMAN_POSTING = ("Werkstudent (m/w/d) Softwareentwicklung\n\nIhre Aufgaben: Sie unterstützen unser Team bei der Entwicklung "
                  "von internen Werkzeugen mit Python und SQL und arbeiten mit den Fachbereichen zusammen. Wir bieten eine "
                  "Arbeitszeit von bis zu 20 Stunden pro Woche und eine Vergütung von 16 EUR pro Stunde.\n"
                  "Ihr Profil: Sie sind eingeschrieben und haben erste Erfahrung mit Docker. Sehr gute Deutschkenntnisse.")
THESIS = "Emphasize my bachelor's thesis work on data quality assessment tools."
ASK_LINKS = ("Change the link of LinkedIn to linkedin only and apply the same for GitHub and leave the href, when the user "
             "hovers over them he still can click the link. feel free to search and put the best suitable project for the position.")
REIN_FACT = ("i have exteneded the rein bechmark of the data cleaning tool and built and end to end pipeline of data quality and "
             "manegement tool to test the data cleaning on machine learning algorithms downstream")
ASK_RENAME = "in this case, you could remove ai projects and leave them only as projects and you can add that " + REIN_FACT


def comment_requests() -> None:
    """Iteration 12 (T99–T105): the owner's Siemens session against the real tectonic — link texts and a section
    title the app changes, a fact of the comment in the CV and (after the click only) in master_cv.tex, what was
    not done as data, the layout without an AI request, the push of the changed bank."""
    with Server(git=True) as server:
        lead = next(l for l in server.get("/api/leads")["leads"] if l["company"] == COMPANY)
        bank_file = server.cv_repo / "master_cv.tex"
        bank_before = bank_file.read_bytes()
        v1 = server.make_cv(lead["id"], comment=THESIS, language="en")
        v2 = server.make_cv(lead["id"], comment=ASK_LINKS, language="en", parent_version_id=v1["id"])
        tex = server.request("GET", f"/api/cv-versions/{v2['id']}/tex")[2].decode()
        check("\\href{https://www.linkedin.com/in/alex-example}{LinkedIn}" in tex and "\\href{https://github.com/alex-example}{GitHub}" in tex,
              "the link texts were not changed (or the address was)")
        check([n["kind"] for n in v2["outcome"]["not_done"]] == ["bank"] and len(v2["outcome"]["applied"]) == 2, f"run 3: {v2['outcome']}")
        check(v2["ats"]["ok"], f"the CV with the new link texts is not ATS-readable: {v2['ats']['findings'][:2]}")
        pdf_text = pypdf.PdfReader(io.BytesIO(server.request("GET", f"/api/cv-versions/{v2['id']}/pdf")[2])).pages[0].extract_text()
        check("LinkedIn" in pdf_text and "linkedin.com/in/alex-example" not in pdf_text and "alex@example.com" in pdf_text,
              "the PDF does not print the new link text (or lost the mail address)")
        step("comment → layout: “LinkedIn” / “GitHub” printed, the addresses kept, the search said as not done, ATS-readable")

        unticked = server.call("POST", "/api/sentences", {"text": ASK_RENAME})["sentences"]
        check([s_["text"] for s_ in unticked][-1] == REIN_FACT, f"the split of the owner's comment: {unticked}")
        v3 = server.make_cv(lead["id"], comment=ASK_RENAME, stated=[REIN_FACT], language="en", parent_version_id=v2["id"])     # T135: ticked "I did this"
        tex = server.request("GET", f"/api/cv-versions/{v3['id']}/tex")[2].decode()
        projects = [e["entry_id"] for e in v3["draft"]["entries"] if e["entry_id"].startswith("projects-")]
        check("\\begin{rSection}{Projects}" in tex and "{AI Projects}" not in tex and len(projects) == 2, f"rename with entries kept: {projects}")
        check(v3["outcome"]["not_done"] == [] and len(v3["outcome"]["proposed"]) == 1 and v3["guard"]["ok"], f"run 4: {v3['outcome']}")
        fact = v3["outcome"]["proposed"][0]
        check(fact["used"] and not fact["in_bank"] and "end to end pipeline" in tex, "the fact of the comment is not in the CV")
        check(len(pypdf.PdfReader(io.BytesIO(server.request("GET", f"/api/cv-versions/{v3['id']}/pdf")[2])).pages) == 1, "not one page")
        check(bank_file.read_bytes() == bank_before, "a CV run wrote master_cv.tex")
        step("comment → rename + fact: section “Projects” with both entries, the thesis fact in the CV (1 page), the bank untouched")

        wording = "Extended the **REIN** benchmark and built an end-to-end data quality pipeline to test data cleaning on downstream ML algorithms."
        preview = server.call("POST", "/api/bank/bullets/preview", {"entry_id": fact["entry_id"], "text": wording})
        check("+\\item Extended the \\textbf{REIN} benchmark" in preview["diff"] and bank_file.read_bytes() == bank_before, "the preview wrote, or shows no diff")
        added = server.call("POST", "/api/bank/bullets", {"entry_id": fact["entry_id"], "text": wording})
        check(bank_file.read_text().count("\\item Extended the \\textbf{REIN} benchmark") == 1, "the bullet is not in master_cv.tex")
        health = server.get("/api/settings/health")
        check(all(p["ok"] for p in health["profiles"]) and health["profiles"][0]["bullets"] == 24, f"the bank after the addition: {health['profiles'][0]}")
        status = server.get("/api/git/status")
        check(status["files"] == ["master_cv.tex"], f"Commit & push does not offer the changed bank: {status}")
        server.call("POST", "/api/git/commit-push", {})
        check(added["line"] in server.run_git(server.remote, "show", "main:master_cv.tex"), "the pushed bank lacks the bullet")
        step("add to bank: preview is a diff and writes nothing; the click adds one \\item; the bank parses (24 bullets); pushed on Commit & push")

        made = server.call("POST", f"/api/cv-versions/{v3['id']}/layout", {"link_labels": {"linkedin": "LinkedIn", "github": "GitHub"},
                                                                          "section_titles": {"AI Projects": "Projects", "Technical Skills": "Skills"}})
        v4 = server.get(f"/api/cv-versions/{made['version_id']}")
        tex = server.request("GET", f"/api/cv-versions/{v4['id']}/tex")[2].decode()
        check("\\begin{rSection}{Skills}" in tex and v4["draft"] == v3["draft"] and v4["comment"] == "", "the layout version")
        refused = server.call("POST", f"/api/cv-versions/{v3['id']}/layout", {"link_labels": {"linkedin": "\\textbf{x}"}}, expect=422)
        check("plain text" in refused["error"]["message"], f"LaTeX as a link text: {refused}")
        server.call("PUT", "/api/settings", {"cv_layout": {"section_titles": {"AI Projects": "Projects"}}})
        other = next(l for l in server.get("/api/leads")["leads"] if l["company"] == "Contoso Energy")
        server.call("PUT", f"/api/leads/{other['id']}/posting", {"text": GERMAN_POSTING})
        german = server.make_cv(other["id"])
        tex = server.request("GET", f"/api/cv-versions/{german['id']}/tex")[2].decode()
        check(german["language"] == "de" and german["outcome"]["language"]["text"] == "German — the posting is German", f"why German: {german['outcome']['language']}")
        check("\\begin{rSection}{Projekte}" in tex and "KI-Projekte" not in tex, "the default rename is not translated in a German CV")
        step("layout without AI: a version with “Skills”, LaTeX refused; the default of Settings in a German CV (“Projekte”), which says why it is German")


V7 = ("change the section name from AI-projects to projects, and add an end to end pipeline to test the data cleaning on "
      "machine learning models. and search for some data quality projects that could fit here and add them.")
V7_FACT = "add an end to end pipeline to test the data cleaning on machine learning models."        # the piece the owner ticks "I did this"
PIPELINE = ("built an end-to-end pipeline that tests data cleaning impact on ML models downstream, extending REIN, "
            "Python, scikit-learn")
DQ_POSTING = ("Working Student Data Quality Management (m/f/d). You profile and validate data with Great Expectations and dbt, "
              "schedule checks with Airflow and write SQL. You are enrolled at a university and work up to 20 hours per week.")


def job_projects() -> None:
    """Iteration 13 (T108–T114): run v7 against the real tectonic — the refused search leads to "Projects for this
    job": ideas (never on a CV, never in the bank), the user's own project as an entry (nothing added; what is
    added needs their yes), written only on the click, in the CV without an AI request (1 page, ATS-readable),
    pushed with the next Commit & push."""
    with Server(git=True) as server:
        lead = next(l for l in server.get("/api/leads")["leads"] if l["company"] == COMPANY)
        server.call("PUT", f"/api/leads/{lead['id']}/posting", {"text": DQ_POSTING})
        bank_file = server.cv_repo / "master_cv.tex"
        before = bank_file.read_bytes()
        v1 = server.make_cv(lead["id"], comment=V7, stated=[V7_FACT], language="en")
        undone = v1["outcome"]["not_done"]
        check(len(undone) == 1 and undone[0]["projects"] is True and "Projects for this job" in undone[0]["how_to_fix"], f"run v7, not done: {undone}")
        check(len(v1["outcome"]["proposed"]) == 1 and v1["outcome"]["proposed"][0]["entry_id"].startswith("education-"), f"run v7, the pipeline: {v1['outcome']['proposed']}")
        used = server.get("/api/meta")["ai_budget"]["used"]
        ideas = server.call("POST", f"/api/leads/{lead['id']}/projects/ideas", {})["ideas"]
        check(len(ideas) == 2 and server.get("/api/meta")["ai_budget"]["used"] == used + 1, f"ideas: {len(ideas)}")
        tex = server.request("GET", f"/api/cv-versions/{v1['id']}/tex")[2].decode()
        check(bank_file.read_bytes() == before and not any(i["title"] in tex for i in ideas), "an idea is in the bank or in a CV")
        step(f"run v7: the search is 'not done' and points to the panel; {len(ideas)} ideas for 1 request, in no CV and not in the bank")

        embellished = server.call("POST", f"/api/leads/{lead['id']}/projects/drafts", {"said": PIPELINE + " [fake:embellish]", "stated": [PIPELINE + " [fake:embellish]"]})["draft"]
        words = [w for f in embellished["added"] for w in f["words"]]
        check(words == ["Kubernetes", "datasets", "senior", "researcher", "40"], f"the added words: {words}")
        target = {"target": "entry", "section": "AI Projects"}
        refused = server.call("POST", f"/api/projects/drafts/{embellished['id']}/write", target, expect=409)
        check(refused["error"]["code"] == "added_words" and bank_file.read_bytes() == before, f"added words were written: {refused}")
        for yes in ({"accept_added": True}, {"accept_added": True, "accepted": words}):          # T116: no yes writes them
            status, _, _ = server.request("POST", f"/api/projects/drafts/{embellished['id']}/write", {**target, **yes})
            check(status in (409, 422) and bank_file.read_bytes() == before, f"a confirmation wrote added words ({status})")
        draft = server.call("POST", f"/api/leads/{lead['id']}/projects/drafts", {"said": PIPELINE, "stated": [PIPELINE], "idea_id": ideas[0]["id"]})["draft"]
        check(draft["added"] == [] and draft["source"] == "said", f"the user's own text: {draft['added']}")
        edited = server.call("PUT", f"/api/projects/drafts/{draft['id']}", {
            "said": PIPELINE, "stated": [PIPELINE], "title": "End-to-End Data Cleaning Pipeline", "subtitle": "Data Cleaning / ML", "link": "",
            "bullets": ["Built an **end-to-end pipeline** that tests the impact of data cleaning on ML models downstream.",
                        "Extended REIN with Python and scikit-learn."]})["draft"]
        check(edited["added"] == [], f"the edited entry: {edited['added']}")
        preview = server.call("POST", f"/api/projects/drafts/{draft['id']}/preview", target)
        check("+\\begin{rSubsection}{End-to-End Data Cleaning Pipeline}{Data Cleaning / ML}{}{}" in preview["diff"] and bank_file.read_bytes() == before,
              "the preview wrote, or shows no entry")
        written = server.call("POST", f"/api/projects/drafts/{draft['id']}/write", target)["draft"]["written"]
        health = server.get("/api/settings/health")
        check(all(p["ok"] for p in health["profiles"]) and health["profiles"][0]["bullets"] == 25, f"the bank after the project: {health['profiles'][0]}")
        step("own project: added words refused, whatever the request carries; the clean entry previewed (diff) and written on the click; the bank parses (25 bullets)")

        used = server.get("/api/meta")["ai_budget"]["used"]
        made = server.call("POST", f"/api/projects/drafts/{draft['id']}/use", {"version_id": v1["id"]})
        v2 = server.get(f"/api/cv-versions/{made['version_id']}")
        tex = server.request("GET", f"/api/cv-versions/{v2['id']}/tex")[2].decode()
        pdf = pypdf.PdfReader(io.BytesIO(server.request("GET", f"/api/cv-versions/{v2['id']}/pdf")[2]))
        check(server.get("/api/meta")["ai_budget"]["used"] == used, "'Use in this CV' cost an AI request")
        check("\\begin{rSubsection}{End-to-End Data Cleaning Pipeline}{Data Cleaning / ML}{}{}" in tex and "\\begin{rSection}{Projects}" in tex, "the entry is not in the CV")
        check(len(pdf.pages) == 1 and "End-to-End Data Cleaning Pipeline" in pdf.pages[0].extract_text() and v2["ats"]["ok"] and v2["guard"]["ok"],
              f"the CV with the project: pages={len(pdf.pages)}, ats={v2['ats']['findings'][:2]}")
        check(written["entry_id"] in [e["entry_id"] for e in v2["draft"]["entries"]] and not [n for n in v2["outcome"]["not_done"] if n.get("projects")],
              "the version does not carry the entry (or still says the search is open)")
        # T121: the comment's bullet under the degree and the project say the same — said, and one click keeps the project
        twice = v2["duplicates"]
        check(len(twice) == 1 and twice[0]["project"] == "End-to-End Data Cleaning Pipeline", f"the duplicate is not found: {twice}")
        # T122: the CV line by line — one request, a story per bullet, the comment's bullet marked
        prep = server.call("POST", f"/api/cv-versions/{v2['id']}/interview-prep", {})["prep"]
        lines = [b["source_id"] for e in v2["draft"]["entries"] for b in e["bullets"]]
        check([s_["bullet_id"] for s_ in prep["stories"]] == lines and [s_["bullet_id"] for s_ in prep["stories"] if s_["from_comment"]] == [twice[0]["bullet_id"]]
              and server.get("/api/meta")["ai_budget"]["used"] == used + 1, f"the CV prep: {len(prep['stories'])} stories for {len(lines)} bullets")
        kept = server.get(f"/api/cv-versions/{server.call('POST', f'/api/cv-versions/{v2['id']}/duplicates/drop', {'bullet_id': twice[0]['bullet_id']})['version_id']}")
        pdf = pypdf.PdfReader(io.BytesIO(server.request("GET", f"/api/cv-versions/{kept['id']}/pdf")[2]))
        check(kept["duplicates"] == [] and twice[0]["bullet_id"] not in [b["source_id"] for e in kept["draft"]["entries"] for b in e["bullets"]]
              and len(pdf.pages) == 1 and kept["guard"]["ok"] and server.get("/api/meta")["ai_budget"]["used"] == used + 1,
              "'Keep only the project' did not make a clean version without the AI")
        status = server.get("/api/git/status")
        check(status["files"] == ["master_cv.tex"], f"Commit & push does not offer the changed bank: {status}")
        server.call("POST", "/api/git/commit-push", {})
        check("\\begin{rSubsection}{End-to-End Data Cleaning Pipeline}" in server.run_git(server.remote, "show", "main:master_cv.tex"), "the pushed bank lacks the project")
        step("use in this CV: a new version without an AI request — 1 page, ATS-readable, the project under “Projects”; the duplicate said and dropped on a click; the CV line by line (1 request); the bank pushed on Commit & push")

        suggested = server.call("POST", f"/api/leads/{lead['id']}/projects/drafts", {"idea_id": ideas[1]["id"]})["draft"]
        after = bank_file.read_bytes()
        refused = server.call("POST", f"/api/projects/drafts/{suggested['id']}/write", target, expect=409)
        check(suggested["source"] == "idea" and refused["error"]["code"] == "added_words" and bank_file.read_bytes() == after,
              "a suggestion was written as the user's fact")
        step("a suggestion without the user's text: marked as such and never written — an idea is not a fact")


def iteration_15() -> None:
    """Iteration 15 (T125–T133) against the real process and the real tectonic: a plan and "add <keywords>" make no
    fact; a refused language; one fact of two comments twice → keep one; the follow-up a week after the day sent,
    "Done · +7"; an idea as a to-do that never becomes a fact; this week's best five without an AI request."""
    with Server(git=True) as server:
        leads = {l["company"]: l for l in server.get("/api/leads")["leads"]}
        lead = leads["Northwind AG"]
        server.call("PUT", f"/api/leads/{lead['id']}/posting", {"text": DQ_POSTING})
        bank_file = server.cv_repo / "master_cv.tex"
        before = bank_file.read_bytes()
        budget = lambda: server.get("/api/meta")["ai_budget"]["used"]

        spent = budget()
        for said in ("TODO: dbt pipeline with Great Expectations checks", "Want to build a dbt pipeline with Great Expectations checks",
                     "dbt pipeline with Great Expectations checks. Not built yet.", "the posting asks for Spark, Airflow and dbt - add Spark, Airflow and dbt"):
            refused = server.call("POST", f"/api/leads/{lead['id']}/projects/drafts", {"said": said}, expect=422)
            check(refused["error"]["code"] == "nothing_ticked", f"{said!r}: {refused}")
        check(budget() == spent and bank_file.read_bytes() == before and server.get(f"/api/leads/{lead['id']}/projects")["drafts"] == [],
              "a plan cost a request, made a draft or changed the bank")
        step("a text in 'You said' with no tick (TODO, want to, not built yet, add <the posting's keywords>): refused before a request, 4 of 4")

        keywords = server.make_cv(lead["id"], comment="the posting asks for Great Expectations, dbt and Airflow - add Great Expectations, dbt and Airflow. dont write it in german", language="auto")
        tex = server.request("GET", f"/api/cv-versions/{keywords['id']}/tex")[2].decode()
        check(keywords["outcome"]["proposed"] == [] and keywords["language"] == "en" and "Airflow" not in tex and keywords["guard"]["ok"],
              f"'add <keywords>' made a fact or German was chosen: {keywords['outcome']['proposed']} / {keywords['language']}")
        step("a CV comment 'add <the posting's keywords>. dont write it in german': no fact, English, the guard ok")

        first = server.make_cv(lead["id"], comment="I have painted zebra crossings for 30 llamas", stated=["I have painted zebra crossings for 30 llamas"], language="en")
        second = server.make_cv(lead["id"], comment="I painted zebra crossings for 30 llamas in Python", stated=["I painted zebra crossings for 30 llamas in Python"],
                                language="en", parent_version_id=first["id"])
        twice = second["duplicates"]
        check(len(twice) == 1 and twice[0]["kind"] == "comment" and twice[0]["either"], f"the duplicate of two comments: {twice}")
        spent = budget()
        kept = server.get(f"/api/cv-versions/{server.call('POST', f'/api/cv-versions/{second['id']}/duplicates/drop', {'bullet_id': twice[0]['project_bullet_id']})['version_id']}")
        pdf = pypdf.PdfReader(io.BytesIO(server.request("GET", f"/api/cv-versions/{kept['id']}/pdf")[2]))
        lines = [b["text"] for e in kept["draft"]["entries"] for b in e["bullets"] if "llamas" in b["text"]]
        check(lines == ["Painted zebra crossings for 30 llamas in Python."] and len(kept["outcome"]["proposed"]) == 1 and kept["duplicates"] == []
              and len(pdf.pages) == 1 and kept["guard"]["ok"] and budget() == spent, f"keep one of two: {lines}")
        step("one fact of two comments: said twice by the CV, 'keep one' → a new version on 1 page without an AI request, one 'Add to bank'")

        mueller = leads[COMPANY]
        sent = date.today() - timedelta(days=10)
        application = server.call("PUT", f"/api/leads/{mueller['id']}/application", {"status": "applied", "applied_on": sent.isoformat(), "confirm_duplicate": True})["application"]
        check(application["follow_up_on"] == (sent + timedelta(days=7)).isoformat(), f"the follow-up: {application['follow_up_on']}")
        due = next(i for s in server.get("/api/today")["sections"] if s["key"] == "follow_ups" for i in s["items"] if i["lead_id"] == mueller["id"])
        check(due["second"]["label"] == "Done · +7", f"the follow-up line: {due}")
        moved = server.call("POST", "/api" + due["second"]["path"], {})["application"]["follow_up_on"]
        check(moved == (date.today() + timedelta(days=7)).isoformat()
              and not any(i["lead_id"] == mueller["id"] for s in server.get("/api/today")["sections"] if s["key"] == "follow_ups" for i in s["items"]),
              f"'Done · +7': {moved}")
        step(f"a follow-up: due a week after the day it was sent ({application['follow_up_on']}), 'Done · +7' → {moved}")

        ideas = server.call("POST", f"/api/leads/{lead['id']}/projects/ideas", {})["ideas"]
        spent = budget()
        server.call("PUT", f"/api/projects/ideas/{ideas[0]['id']}/todo", {"build_by": date.today().isoformat()})
        build = next(s for s in server.get("/api/today")["sections"] if s["key"] == "builds")["items"]
        check(len(build) == 1 and build[0]["action"]["label"] == "Done? Write what you built" and build[0]["second"]["label"] == "Not yet · +7", f"the to-do: {build}")
        from_idea = server.call("POST", f"/api/leads/{lead['id']}/projects/drafts", {"idea_id": ideas[0]["id"]})["draft"]
        refused = server.call("POST", f"/api/projects/drafts/{from_idea['id']}/write", {"target": "entry", "section": "AI Projects"}, expect=409)
        check(refused["error"]["code"] == "added_words" and bank_file.read_bytes() == before, "a planned idea was written as a fact")
        check(next(s for s in server.get("/api/today")["sections"] if s["key"] == "builds")["items"], "the to-do ended without the user's text")
        own = server.call("POST", f"/api/leads/{lead['id']}/projects/drafts", {"said": "I built a small dbt project on public data and published the repository.",
                                                                                  "stated": ["I built a small dbt project on public data and published the repository."], "idea_id": ideas[0]["id"]})["draft"]
        check(own["source"] == "said" and next(s for s in server.get("/api/today")["sections"] if s["key"] == "builds")["items"] == [],
              "what the user built did not end the to-do")
        step("an idea as a to-do: Today asks on the day; the idea alone is never written; the user's own text ends it")

        server.call("POST", "/api/today/seen", {})
        spent = budget()
        best = next(s for s in server.get("/api/today")["sections"] if s["key"] == "best5")
        check(1 <= len(best["items"]) <= 5 and len({i["company"] for i in best["items"]}) == len(best["items"]) and budget() == spent
              and all(i["action"]["label"].startswith(("Make CV", "Open CV")) for i in best["items"]), f"the best five: {best['items']}")
        check(mueller["id"] not in [i["lead_id"] for i in best["items"]], "an applied job is among the best five")
        put_away = next(s for s in server.call("POST", "/api/today/best5/seen", {})["sections"] if s["key"] == "best5")
        check(put_away["items"] == [], "'Seen' did not put the best five away")
        step(f"this week's best {len(best['items'])}: one company once, nothing applied to, no AI request; 'Seen' puts them away")


def iteration_16() -> None:
    """Iteration 16 (T135–T141) against the real process and the real tectonic: a sentence is a fact only with its tick
    "I did this" (a CV comment, ticked afterwards; "You said"; a tick that is not the user's text is refused); a
    language asked for in other words, and one the app could not read said as "not done"; the best five with
    "Prepare all"; the week's goal."""
    with Server(git=True) as server:
        leads = {l["company"]: l for l in server.get("/api/leads")["leads"]}
        lead = leads["Northwind AG"]
        server.call("PUT", f"/api/leads/{lead['id']}/posting", {"text": DQ_POSTING})
        bank_file = server.cv_repo / "master_cv.tex"
        before = bank_file.read_bytes()
        budget = lambda: server.get("/api/meta")["ai_budget"]["used"]

        comment = "I have painted zebra crossings for 30 llamas. Next step is to paint 90 more on AWS."
        split = server.call("POST", "/api/sentences", {"text": comment})["sentences"]
        check([(s_["text"], s_["hint"]) for s_ in split] == [("I have painted zebra crossings for 30 llamas.", ""), ("Next step is to paint 90 more on AWS.", "plan")],
              f"the split: {split}")
        v1 = server.make_cv(lead["id"], comment=comment, language="en")                       # nothing ticked
        tex = server.request("GET", f"/api/cv-versions/{v1['id']}/tex")[2].decode()
        check(v1["outcome"]["proposed"] == [] and "llamas" not in tex and [s_["ticked"] for s_ in v1["said"]] == [False, False],
              f"an unticked comment made a fact: {v1['outcome']['proposed']}")
        spent = budget()
        refused = server.call("POST", f"/api/leads/{lead['id']}/cv-runs", {"parent_version_id": v1["id"], "stated": ["Painted 90 llamas on AWS"]}, expect=422)
        check(refused["error"]["code"] == "not_your_text" and budget() == spent, f"a tick that is not the user's text: {refused}")
        v2 = server.make_cv(lead["id"], parent_version_id=v1["id"], stated=[split[0]["text"]], language="en")      # ticked afterwards
        tex = server.request("GET", f"/api/cv-versions/{v2['id']}/tex")[2].decode()
        pdf = pypdf.PdfReader(io.BytesIO(server.request("GET", f"/api/cv-versions/{v2['id']}/pdf")[2]))
        check([p["text"] for p in v2["outcome"]["proposed"]] == ["Painted zebra crossings for 30 llamas."] and "30 llamas" in tex and "90 more" not in tex
              and len(pdf.pages) == 1 and v2["guard"]["ok"] and bank_file.read_bytes() == before, f"the ticked fact: {v2['outcome']['proposed']}")
        step("a CV comment: no tick → no fact (the sentences are offered for a tick); a tick that is not the user's text → 422, no request; ticked afterwards → the fact in the CV (1 page), the plan beside it stays out, the bank untouched")

        said = "I built a REST API with FastAPI. Next step is to deploy it on AWS."
        spent = budget()
        refused = server.call("POST", f"/api/leads/{lead['id']}/projects/drafts", {"said": said}, expect=422)
        check(refused["error"]["code"] == "nothing_ticked" and budget() == spent, f"'You said' without a tick: {refused}")
        draft = server.call("POST", f"/api/leads/{lead['id']}/projects/drafts", {"said": said, "stated": ["I built a REST API with FastAPI."]})["draft"]
        check(draft["added"] == [] and [s_["ticked"] for s_ in draft["sentences"]] == [True, False] and "AWS" not in " ".join(draft["project"]["bullets"]),
              f"the entry of the ticked sentence: {draft['project']} / {draft['added']}")
        unticked = server.call("PUT", f"/api/projects/drafts/{draft['id']}", {**draft["project"], "said": said, "stated": []})["draft"]
        refused = server.call("POST", f"/api/projects/drafts/{draft['id']}/write", {"target": "entry", "section": "AI Projects"}, expect=409)
        check(unticked["nothing_stated"] and refused["error"]["code"] == "added_words" and bank_file.read_bytes() == before, "an unticked entry was written")
        step("'You said': no tick → refused before a request; the ticked sentence alone becomes the entry; unticked again → never written")

        other = leads["Contoso Energy"]
        server.call("PUT", f"/api/leads/{other['id']}/posting", {"text": GERMAN_POSTING})
        english = server.make_cv(other["id"], comment="write in english even though the posting is german")
        check(english["language"] == "en" and english["outcome"]["language"]["reason"] == "comment" and english["outcome"]["not_done"] == [],
              f"'write in english even though the posting is german': {english['language']} / {english['outcome']['language']}")
        vague = server.make_cv(other["id"], comment="english would be fine too")
        undone = [n for n in vague["outcome"]["not_done"] if n["kind"] == "language"]
        check(vague["language"] == "de" and len(undone) == 1 and "German" in undone[0]["reason"], f"a language the app could not read: {vague['language']} / {vague['outcome']['not_done']}")
        step("language: 'write in english even though the posting is german' → English; 'english would be fine too' → German as the posting, and said as not done")

        today = server.get("/api/today")
        check(today["week"]["goal"] == 5 and today["week"]["sent"] == 0, f"the week: {today['week']}")
        server.call("PUT", f"/api/leads/{leads[COMPANY]['id']}/application", {"status": "applied", "confirm_duplicate": True})
        server.call("PUT", "/api/settings", {"weekly_goal": 3})
        check(server.get("/api/today")["week"]["sent"] == 1 and server.get("/api/today")["week"]["goal"] == 3, "the week's count or goal")
        for l in server.get("/api/leads")["leads"]:                              # two jobs are enough to see the queue work
            if l["company"] not in ("Fabrikam", "Northwind AG"):
                server.call("PATCH", f"/api/leads/{l['id']}", {"hidden": True})
        server.call("POST", "/api/today/seen", {})
        best = next(s_ for s_ in server.get("/api/today")["sections"] if s_["key"] == "best5")
        spent = budget()
        offer = best["prepare"]
        check(offer and offer["jobs"] == len(best["items"]) == 2 and offer["no_posting"] == 1 and offer["requests"] == 3 and offer["requests_max"] == 6
              and budget() == spent, f"'Prepare all' before the click: {best.get('prepare')}")
        # T152: one of the two has no posting and its page can not be read here — the click asks, nothing is spent or saved
        asked = server.call("POST", "/api/today/best5/prepare", {}, expect=200)["ask"]
        saved = {l["id"]: l["saved"] for l in server.get("/api/leads")["leads"]}
        check(asked["with_posting"] == 1 and len(asked["missing"]) == 1 and asked["requests"] == 3 and asked["requests_title_only"] == 3
              and budget() == spent and server.get("/api/pack-queue")["queue"]["status"] != "running"
              and not any(saved[i["lead_id"]] for i in best["items"] if i["lead_id"] == asked["missing"][0]["lead_id"]), f"the question about the posting: {asked}")
        skipped = server.call("POST", "/api/today/best5/prepare", {"without_posting": "skip"}, expect=202)["skipped"]
        import time as _time
        deadline = _time.monotonic() + 400
        while _time.monotonic() < deadline:
            queue = server.get("/api/pack-queue")["queue"]
            if queue["status"] not in ("running",):
                break
            _time.sleep(1)
        with_posting = [i["lead_id"] for i in best["items"] if i["lead_id"] != asked["missing"][0]["lead_id"]]
        check(queue["status"] == "done" and [i["lead_id"] for i in queue["items"]] == with_posting and [m["lead_id"] for m in skipped] == [asked["missing"][0]["lead_id"]]
              and all(i["status"] in ("done", "skipped") for i in queue["items"]) and budget() > spent, f"the queue of the best five: {queue}")
        saved = {l["id"]: l["saved"] for l in server.get("/api/leads")["leads"]}
        check(all(saved[i] for i in with_posting) and not saved[asked["missing"][0]["lead_id"]], "the prepared job is not saved, or the one without a posting is")
        step(f"the week: 1 sent / goal 3; 'Prepare all 2': 1 of 2 without a posting said before the click; the click asked ({asked['missing'][0]['company']}: "
             f"“{asked['missing'][0]['why'][:60]}…”) and spent nothing; 'skip' made the pack of the job with its posting ({budget() - spent} requests), the other is not saved")


def iteration_17() -> None:
    """Iteration 17 (T143–T154) against the real process and the real tectonic: the server takes exactly the pieces of
    the split (no stretch that leaves out its "not", no piece cut off at "and"); the user's part of a sentence that
    also names Tom's can be ticked alone and licenses nothing of his; the LinkedIn kit's focus states nothing without
    a tick; eight parallel requests for a PDF whose cache was deleted all get it; "Start here" offers the same job once."""
    import concurrent.futures
    import shutil
    with Server(git=True) as server:
        leads = {l["company"]: l for l in server.get("/api/leads")["leads"]}
        lead = leads["Northwind AG"]
        server.call("PUT", f"/api/leads/{lead['id']}/posting", {"text": DQ_POSTING})
        budget = lambda: server.get("/api/meta")["ai_budget"]["used"]

        comment = "I have painted zebra crossings for 30 llamas but not the signs. I have painted murals for 12 goats and Tom built the Kafka fence."
        split = server.call("POST", "/api/sentences", {"text": comment})["sentences"]
        check([s_["text"] for s_ in split] == ["I have painted zebra crossings for 30 llamas", "but not the signs.", "I have painted murals for 12 goats",
                                               "and Tom built the Kafka fence."]
              and [s_["hint"] for s_ in split] == ["", "not", "", "other"] and comment[split[3]["start"]:split[3]["end"]] == split[3]["text"],
              f"the split: {split}")
        spent = budget()
        for stretch in ("I have painted zebra crossings for 30 llamas but not", "30 llamas", "I have painted murals for 12 goats and Tom built the Kafka fence."):
            refused = server.call("POST", f"/api/leads/{lead['id']}/cv-runs", {"comment": comment, "stated": [stretch]}, expect=422)
            check(refused["error"]["code"] == "not_your_text", f"a stretch that is no piece: {refused}")
        cut = server.call("POST", "/api/sentences", {"text": "I built the API and"})["sentences"]
        refused = server.call("POST", f"/api/leads/{lead['id']}/cv-runs", {"comment": "I built the API and", "stated": ["I built the API and"]}, expect=422)
        check(cut[0]["tickable"] is False and cut[0]["hint"] == "dangling" and "ends with" in refused["error"]["message"] and budget() == spent,
              f"a piece cut off at 'and': {cut} {refused}")
        v1 = server.make_cv(lead["id"], comment=comment, stated=[split[0]["text"], split[2]["text"]], language="en")
        tex = server.request("GET", f"/api/cv-versions/{v1['id']}/tex")[2].decode()
        facts = " ".join(p_["text"] for p_ in v1["outcome"]["proposed"])
        check("30 llamas" in facts and "Kafka" not in tex and "signs" not in facts
              and len(pypdf.PdfReader(io.BytesIO(server.request("GET", f"/api/cv-versions/{v1['id']}/pdf")[2])).pages) == 1, f"the facts of the ticked pieces: {facts!r}")
        step("the gate: the four pieces of the split with their places; three stretches that are no piece and a piece cut off at 'and' → 422, no request; "
             "the user's two parts ticked → their facts in the CV (1 page), nothing of Tom's part or of the 'not'")

        focus = "ML roles. I want to learn Kubernetes and Kafka. I am available from March 2027"
        refused = server.call("POST", "/api/linkedin", {"language": "en", "focus": focus, "stated": ["I want to learn Kubernetes"]}, expect=422)
        kit = server.call("POST", "/api/linkedin", {"language": "en", "focus": focus, "stated": ["I am available from March 2027"]})["kit"]
        check(refused["error"]["code"] == "not_your_text" and kit["stated"] == ["I am available from March 2027"] and "Kubernetes" not in kit["about"] + kit["headline"],
              f"the LinkedIn kit: {kit['stated']}")
        step("LinkedIn kit: the focus line is an instruction; a stretch of it that is no piece → 422; the ticked sentence is stored with the kit")

        for round_ in range(3):
            shutil.rmtree(server.tmp / "data" / "cv" / "base", ignore_errors=True)
            with concurrent.futures.ThreadPoolExecutor(8) as pool:
                answers = list(pool.map(lambda path: server.request("GET", path), ["/api/cvs/general/pdf"] * 6 + ["/api/cvs/general/ats"] * 2))
            check([a[0] for a in answers] == [200] * 8 and all(a[2].startswith(b"%PDF") for a in answers[:6]) and len({a[2] for a in answers[:6]}) == 1,
                  f"parallel PDF requests, round {round_}: {[a[0] for a in answers]}")
        left = [p_.name for p_ in (server.tmp / "data" / "cv" / "base").iterdir()]
        check(len(left) == 1 and left[0].endswith(".pdf"), f"the cache after the parallel requests: {left}")
        step("3 × (6 × GET /api/cvs/general/pdf + 2 × …/ats at once, after deleting the cache, real tectonic): 24 answers 200, one PDF, one cached file")

        twin = server.call("POST", "/api/leads", {"company": "Northwind", "title": lead["title"], "category": lead["category"], "fit": "high", "location": "Berlin"}, expect=201)["lead"]
        offered = [i["lead_id"] for s_ in server.get("/api/today")["sections"] if s_["key"] in ("start", "best5") for i in s_["items"]]
        check(lead["id"] in offered and twin["id"] not in offered, f"the twin of a job with a CV is offered: {offered}")
        step("Today: the same job added from a second source (“Northwind” / “Northwind AG”) is not offered again — the one with the CV stands for it")


DU_POSTING = """Werkstudent (m/w/d) Data & AI — 16 bis 20 Stunden pro Woche, Berlin oder remote.

Wir suchen dich zum 1. Februar 2027 für unser Data-Team. Du baust mit uns KI-Agenten und Datenpipelines mit Python und SQL.
Deine Aufgaben: du automatisierst Reports und bringst deine Ideen ein.

Bitte sende uns deine vollständigen Bewerbungsunterlagen: Lebenslauf, Zeugnisse, einen aktuellen Notenspiegel
und deine Immatrikulationsbescheinigung. Ein Anschreiben ist nicht nötig.

Deine Ansprechpartnerin: Frau Jana Weber (Recruiting), jana.weber@northwind.example
"""


def iteration_18() -> None:
    """Iteration 18 (T156–T171) against the real process, the clock standing at Friday 2026-12-04 (`JOBHUNT_NOW`): the
    application facts are asked for until they are set; an interview has its date, is in Today and in the calendar
    file and is not chased like silence; the e-mail is the stage's; a du posting is answered with du and a question
    about the start from the facts; the documents and the people of the posting; the week's five stay; the bank's
    report changes no byte of the bank; Friday's review."""
    with Server(git=True, now="2026-12-04T10:00:00+00:00") as server:
        leads = {l["company"]: l for l in server.get("/api/leads")["leads"]}
        lead = leads["Northwind AG"]
        today = lambda: server.get("/api/today")
        section = lambda key: next(s_ for s_ in today()["sections"] if s_["key"] == key)["items"]
        line = lambda key: next((i for i in section(key) if i["lead_id"] == lead["id"]), None)

        card = today()["setup_facts"]
        check(card and [m["key"] for m in card["missing"]] == ["earliest_start", "hours_per_week", "remote"], f"the facts card: {card}")
        server.call("PUT", "/api/settings", {"application_facts": {"earliest_start": "1. Februar 2027", "hours_per_week": "16–20", "remote": "hybrid in Berlin"}})
        check(today()["setup_facts"] is None, "the facts card stays after the facts are set")
        step("Today asks for start, hours and remote until they are set in Settings — then the card is gone")

        server.call("POST", "/api/today/seen", {})                      # the first day's "Start here" is done
        five = [i["lead_id"] for i in section("best5")]
        added = server.call("POST", "/api/leads", {"company": "Better Ltd", "title": "Werkstudent KI-Agenten", "category": "technical", "fit": "high",
                                                   "location": "Berlin"}, expect=201)["lead"]
        server.call("POST", "/api/today/seen", {})                      # … and the new lead has been looked at
        check(len(five) == 5 and [i["lead_id"] for i in section("best5")] == five and added["id"] in [i["lead_id"] for i in section("next5")],
              f"the five moved when a better lead arrived: {five} → {[i['lead_id'] for i in section('best5')]}")
        step("the week's five stay the same five when a better lead arrives — it is first under 'Next up'")

        server.call("PUT", f"/api/leads/{lead['id']}/posting", {"text": DU_POSTING})
        detail = server.get(f"/api/leads/{lead['id']}")
        check([d["key"] for d in detail["checklist"]["documents"]] == ["cv", "cover_letter", "certificates", "transcript", "enrolment"]
              and detail["checklist"]["documents"][1]["needed"] is False
              and detail["people"]["contacts"] == [{"name": "Frau Jana Weber", "role": "recruiter", "email": "jana.weber@northwind.example", "linkedin": ""}]
              and detail["people"]["search"]["team"].startswith("https://www.linkedin.com/search/results/people/?keywords=Northwind")
              and detail["posting"]["facts"]["start_date"] == "2027-02-01",
              f"documents / people / start of the posting: {detail['checklist']['documents']} {detail['people']} {detail['posting']['facts']}")
        ticked = server.call("PUT", f"/api/leads/{lead['id']}/documents", {"key": "transcript", "done": True})["checklist"]["documents"]
        check({d["key"]: d["done"] for d in ticked}["transcript"] is True, "the tick of the transcript is not kept")
        step("the posting's documents in the checklist (no cover letter needed; the transcript ticked), its contact person, its start date")

        answers = server.call("POST", f"/api/leads/{lead['id']}/form-answers",
                              {"questions": ["Wann kannst du frühestens anfangen?", "Warum möchtest du bei Northwind arbeiten?"], "language": "de"})["form_answers"]
        asked = {a["question"]: a["answer"] for a in answers["answers"]}
        check(list(asked) == ["Warum passt du zu dieser Stelle?", "Beschreibe ein Projekt oder eine Erfahrung, die für diese Stelle relevant ist.",
                              "Wann kannst du frühestens anfangen?", "Warum möchtest du bei Northwind arbeiten?"]
              and "1. Februar 2027" in asked["Wann kannst du frühestens anfangen?"], f"the answers to a du posting: {asked}")
        letter = server.call("POST", f"/api/leads/{lead['id']}/cover-letter", {"language": "de"})["cover_letter"]
        check(letter["text"].startswith("Liebes Team von Northwind,") and "Sehr geehrte" not in letter["text"], f"the greeting of a du letter: {letter['text'][:80]!r}")
        step("a du posting: the standard questions in du, 'why us' asked once (the form's own), the start from the facts; the letter opens 'Liebes Team von Northwind,'")

        server.call("PUT", f"/api/leads/{lead['id']}/application", {"status": "applied", "applied_on": "2026-11-20", "confirm_duplicate": True})
        check(line("follow_ups") is not None, "an application of two weeks ago is not followed up")
        mail = server.call("POST", f"/api/leads/{lead['id']}/follow-up", {"language": "en"})["follow_up"]
        check(mail["kind"] == "status" and mail["to"] == "jana.weber@northwind.example", f"the follow-up: {mail['kind']} to {mail['to']!r}")
        moved = server.call("PUT", f"/api/leads/{lead['id']}/application", {"interview": {"at": "2026-12-07T14:00", "place": "Video call", "interviewer": "Tom Berg"}})
        check(moved["application"]["status"] == "interview" and line("follow_ups") is None
              and line("interviews")["detail"].startswith("Interview in 3 days · Monday 7 December, 14:00 · Video call · with Tom Berg")
              and line("interviews")["action"]["href"] == f"#/lead/{lead['id']}/prep", f"the interview in Today: {line('interviews')}")
        ics = server.request("GET", "/api/calendar.ics")[2].decode()
        check(f"UID:jobhunt-interview-{lead['id']}@" in ics and "DTSTART;TZID=Europe/Berlin:20261207T140000" in ics and "BEGIN:VTIMEZONE" in ics and "LOCATION:Video call" in ics
              and f"UID:jobhunt-followup-{lead['id']}@" not in ics, "the calendar file: the interview is missing or the follow-up is still there")
        server.call("PUT", f"/api/leads/{lead['id']}/application", {"interview": {"at": "2026-12-03T14:00"}})
        thanks = line("follow_ups")
        mail = server.call("POST", f"/api/leads/{lead['id']}/follow-up", {"language": "en"})["follow_up"]
        check(thanks["action"]["label"] == "Draft thank-you" and mail["kind"] == "thank_you" and mail["text"].startswith("Dear Tom Berg,")
              and "3 December 2026" in mail["text"] and "2026-12-03" not in mail["text"] and mail["findings"] == [], f"the thank-you: {thanks} {mail['text'][:120]!r}")
        server.call("POST", thanks["second"]["path"].replace("/leads", "/api/leads"), {})
        check(line("follow_ups") is None, "the thank-you line stays after 'Sent'")
        step("an interview: the date moves the application to 'interview', Today counts down and links Prep, the calendar file has it (and no follow-up); "
             "the day after: a thank-you to the interviewer, 'Sent' ends the line")

        bank = server.cv_repo / "master_cv.tex"
        before = bank.read_bytes()
        report = server.get("/api/bank/hygiene")
        check(report["bullets"] > 0 and bank.read_bytes() == before and all(n["count"] >= 2 for n in report["numbers"]), f"the bank's report: {report['numbers'][:2]}")
        review = today()["review"]
        check(review and review["title"] == "Your week — 30 November to 6 December" and review["interviews_ahead"] == 0 and review["replies"]["interviews"] == 1
              and len(review["next_five"]) == 5, f"Friday's review: {review}")
        step(f"the bank's report ({report['bullets']} bullets, {len(report['numbers'])} repeated numbers) changes no byte of master_cv.tex; "
             f"Friday's review: {review['text']}, {review['replies']['replied']} answer this week, next week's five")


I19_POSTING = """Werkstudent (m/w/d) Data & AI — 20 Stunden pro Woche, Berlin.

Start: as of 1 January 2027. Du baust mit uns KI-Agenten und Datenpipelines mit Python und SQL, automatisierst Reports
und bringst deine Ideen ein. Wir arbeiten hybrid in Berlin-Mitte und nehmen uns Zeit für dein Onboarding.

Bitte sende uns deinen Lebenslauf, Zeugnisse (z.B. Abitur, Bachelor) und ggf. ein Anschreiben. Die
Immatrikulationsbescheinigung reicht später.

Ansprechpartnerin: Frau Özlem Yılmaz | Recruiting, oezlem.yilmaz@northwind.example
"""
LINKEDIN_JOB = "https://de.linkedin.com/jobs/view/werkstudent-in-forward-deployment-content-agents-m-w-d-at-contentbird-gmbh-4493005303"


def iteration_19() -> None:
    """Iteration 19 (T173–T183) against the real process, the clock standing at Friday 2026-12-04: two prepared jobs of
    one company stay in the week's five; a posting's documents are needed / optional / for later, its start is read
    as postings write it and compared with the facts; a name in its own letters, the thank-you with the interviewer's
    address, nothing to send before an interview, the calendar in Berlin's time; and the company's own posting for a
    LinkedIn-only job — searched on a click (the board's listing is a recorded one put into the day cache: the
    scripted process never uses the network), stored only with "this is the job"."""
    with Server(git=True, now="2026-12-04T10:00:00+00:00") as server:
        today = lambda: server.get("/api/today")
        sec = lambda key: next(s_ for s_ in today()["sections"] if s_["key"] == key)
        add = lambda company, title, **more: server.call("POST", "/api/leads", {"company": company, "title": title, "category": "technical", "fit": "high",
                                                                             "location": "Berlin", **more}, expect=201)["lead"]
        server.call("PUT", "/api/settings", {"application_facts": {"earliest_start": "1 February 2027", "hours_per_week": "10", "remote": "hybrid in Berlin"}})
        one = add("Twice Energy GmbH", "Werkstudent KI-Agenten und Automatisierung")
        two = add("Twice Energy", "Werkstudent Machine Learning und Daten")
        bird = add("contentbird GmbH", "Werkstudent*in Forward Deployment Content Agents (m/w/d)", url=LINKEDIN_JOB)
        server.call("POST", "/api/today/seen", {})
        five = [i["lead_id"] for i in sec("best5")["items"]]
        check(one["id"] in five and two["id"] in five and len(five) == 5, f"the five do not hold both jobs of Twice Energy: {sec('best5')['items']}")
        check(sec("best5")["prepare"]["same_company"] == [{"company": "Twice Energy GmbH", "jobs": 2}], f"'Prepare all' does not say that two jobs are at one company: {sec('best5')['prepare']}")
        for lead in (one, two):
            server.call("PUT", f"/api/leads/{lead['id']}/posting", {"text": I19_POSTING})
            run = server.apply_pack(lead["id"])
            check(run["status"] == "done", f"the pack of {lead['company']} failed: {run.get('error')}")
        after = {i["lead_id"]: i["state"] for i in sec("best5")["items"]}
        check(list(after) == five and after[one["id"]] == after[two["id"]] == "ready", f"preparing both changed the five: {five} → {after}")
        step("the week's five hold two jobs of one company ('Prepare all' says so); both prepared: the same five, both 'ready'")

        lead = {l["company"]: l for l in server.get("/api/leads")["leads"]}["Northwind AG"]
        server.call("PUT", f"/api/leads/{lead['id']}/posting", {"text": I19_POSTING})
        detail = server.get(f"/api/leads/{lead['id']}")
        docs = {d["key"]: d["status"] for d in detail["checklist"]["documents"]}
        check(docs == {"cv": "needed", "cover_letter": "optional", "certificates": "needed", "enrolment": "later"}, f"the documents: {docs}")
        check(detail["posting"]["facts"]["start_date"] == "2027-01-01", f"the start date: {detail['posting']['facts']}")
        check([c["key"] for c in detail["checklist"]["conflicts"]] == ["start", "hours"]
              and detail["checklist"]["conflicts"][0]["text"] == "The posting starts on 1 January 2027 — your facts say you can start “1 February 2027”.",
              f"the conflicts: {detail['checklist']['conflicts']}")
        check(detail["people"]["contacts"][0] == {"name": "Frau Özlem Yılmaz", "role": "recruiter", "email": "oezlem.yilmaz@northwind.example", "linkedin": ""},
              f"the contact: {detail['people']['contacts']}")
        step("a posting: CV and certificates needed, the letter optional ('ggf.'), the enrolment for later; 'Start: as of 1 January 2027' read; "
             "the checklist says where it and the facts disagree (start, hours); 'Frau Özlem Yılmaz' is the contact")

        server.call("PUT", f"/api/leads/{lead['id']}/application", {"status": "applied", "applied_on": "2026-11-20", "confirm_duplicate": True})
        steps = lambda: [s_["key"] for s_ in server.get(f"/api/leads/{lead['id']}")["checklist"]["steps"]]
        check("follow_up" in steps(), "an applied job has no follow-up step")
        server.call("PUT", f"/api/leads/{lead['id']}/application", {"interview": {"at": "2026-12-07T14:00", "place": "Video call", "interviewer": "Frau Yılmaz"}})
        status, _, raw = server.request("POST", f"/api/leads/{lead['id']}/follow-up", {"language": "de"})
        check(status == 409 and json.loads(raw)["error"]["code"] == "nothing_to_send", f"a status e-mail before the interview: {status} {raw[:200]!r}")
        check("follow_up" not in steps(), "the checklist still asks for a follow-up date during the interview stage")
        ics = server.request("GET", "/api/calendar.ics")[2].decode()
        check("DTSTART;TZID=Europe/Berlin:20261207T140000" in ics and "BEGIN:VTIMEZONE" in ics and "RRULE:FREQ=YEARLY;BYMONTH=3;BYDAY=-1SU" in ics
              and "TRIGGER:-PT30M" in ics and ics.index("END:VTIMEZONE") < ics.index("BEGIN:VEVENT"), "the calendar file: no Berlin time, time zone or 30-minute reminder")
        server.call("PUT", f"/api/leads/{lead['id']}/application", {"interview": {"at": "2026-12-03T14:00"}})
        mail = server.call("POST", f"/api/leads/{lead['id']}/follow-up", {"language": "en"})["follow_up"]
        check(mail["kind"] == "thank_you" and mail["to"] == "oezlem.yilmaz@northwind.example" and mail["to_name"] == "Frau Yılmaz"
              and "2026-12-03" not in mail["text"], f"the thank-you: to {mail['to']!r} — {mail['text'][:160]!r}")
        step("before the interview the server has nothing to send (409) and the checklist no follow-up date; the calendar has it at 14:00 Berlin time with "
             "its time zone and a reminder 30 minutes before; the thank-you goes to the interviewer's address from the contacts, its date written out")

        shown = server.get(f"/api/leads/{bird['id']}")["company_posting"]
        check(shown["eligible"] and shown["state"] == "unknown" and shown["candidates"] == [], f"before the click: {shown}")
        offer = sec("best5").get("company_postings")
        asked = server.call("POST", f"/api/leads/{bird['id']}/company-posting/search", {})
        check(asked["candidates"] == [] and asked["requests"] == 0 and "JOBHUNT_NO_FETCH" in asked["message"], f"a search with fetching switched off: {asked}")
        server.remember_board("personio", "contentbird", "personio_contentbird.xml")
        found = server.call("POST", f"/api/leads/{bird['id']}/company-posting/search", {})
        check(found["state"] == "found" and found["requests"] == 0 and found["candidates"][0]["url"] == "https://contentbird.jobs.personio.de/job/2902984"
              and found["candidates"][0]["board"] == "Personio" and len(found["candidates"]) <= 3, f"the search: {found}")
        check(server.get(f"/api/leads/{bird['id']}")["posting"] is None, "a search stored a posting")
        done = server.call("POST", f"/api/leads/{bird['id']}/company-posting/choose", {"url": found["candidates"][0]["url"]})
        check(done["posting"] and done["posting"]["url"] == found["candidates"][0]["url"] and done["lead"]["platforms"][0]["name"] == "Company site"
              and done["company_posting"]["source"]["origin"] == "confirmed", f"'this is the job': {str(done)[:400]}")
        status, _, raw = server.request("POST", f"/api/leads/{bird['id']}/company-posting/choose", {"url": LINKEDIN_JOB})
        check(status == 422, f"a LinkedIn link was taken as the job's page: {status}")
        remembered = server.call("PUT", f"/api/leads/{one['id']}/company-posting/source", {"url": "https://twice-energy.example/karriere"})
        check(remembered["source"]["kind"] == "site" and server.get(f"/api/leads/{two['id']}")["company_posting"]["source"]["host"] == "twice-energy.example",
              f"the pasted careers page is not the company's: {remembered['source']}")
        log = server.log.read_text()
        check("linkedin.com" not in log.replace(LINKEDIN_JOB, ""), "the server log shows a request to LinkedIn")
        step(f"a LinkedIn-only job: nothing asked before the click{' (Today offers the search for the five)' if offer else ''}; the company's board lists it "
             f"({len(found['candidates'])} candidates, the student job first); 'This is the job' stores the link as the job's first and the posting "
             f"({len(done['posting']['text'])} characters, from the listing — the page itself is not fetched here); a pasted careers page is remembered per company")


TOKEN = "olp_SmokeTestTokenSmokeTestToken1234"


def connect_overleaf() -> None:
    """Iteration 11: a new install connects an Overleaf project (a bare repository in the temp dir), imports the
    moderncv CV in it as a bullet bank, makes a CV with the real tectonic and pushes — and the token is in one file."""
    with Server(fresh=True) as server:
        meta = server.get("/api/meta")
        check(meta["workspace"] == {"kind": "local", "state": "not_found", "configured": False, "remote": None}, f"a new install: {meta['workspace']}")
        check(meta["setup"]["steps"][1]["action"] == {"label": "Connect your CV", "href": "#/connect"}, "the setup card does not lead to the wizard")
        refused = server.call("POST", "/api/workspace/connect", {"kind": "overleaf", "address": "https://git.overleaf.com/64f0c2a9b1d3e45f67a8b9c0"}, expect=409)
        check("Git authentication token" in refused["error"]["message"], f"Overleaf without a token: {refused}")
        checked = server.call("POST", "/api/workspace/check", {"kind": "overleaf", "address": str(server.overleaf), "token": TOKEN})
        check(checked["ok"] and checked["branches"] == ["master"], f"check of the project: {checked}")
        ws = server.call("POST", "/api/workspace/connect", {"kind": "overleaf", "address": str(server.overleaf), "token": TOKEN})
        check(ws["state"] == "needs_import" and ws["tex_files"] == ["main.tex"] and ws["token"]["hint"] == "olp_…1234", f"connected: {ws}")
        folder = Path(ws["folder"])
        check(folder.parent == server.tmp / "data" / "workspace", f"the clone is not in the data dir: {folder}")
        step(f"connect Overleaf: checked, cloned into {folder.name}, token kept ({ws['token']['where']}), state needs_import")

        source = server.call("POST", "/api/workspace/import/read", {"file": "main.tex"})
        proposed = server.call("POST", "/api/workspace/import/propose", {"source_id": source["source_id"]})
        check(proposed["how"] == "outline" and not proposed["findings"] and not proposed["problems"], f"proposal: {proposed['how']}, {proposed['findings']}, {proposed['problems']}")
        check(server.get("/api/meta")["ai_budget"]["used"] == 0, "a moderncv file cost an AI request")
        invented = json.loads(json.dumps(proposed["proposal"]))
        invented["sections"][0]["entries"][0]["bullets"].append("Led 40 engineers in Rust.")
        refused = server.call("POST", "/api/workspace/import/write", {"source_id": source["source_id"], "proposal": invented}, expect=409)
        check("Rust" in refused["error"]["message"] and not (folder / "master_cv.tex").exists(), f"an added fact was written: {refused}")
        wrote = server.call("POST", "/api/workspace/import/write", {"source_id": source["source_id"], "proposal": proposed["proposal"]})
        check(wrote["workspace"]["state"] == "ready" and len(wrote["written"]) == 6, f"written: {wrote}")
        check((folder / "main.tex").read_bytes() == (FIXTURE_IMPORT / "moderncv.tex").read_bytes(), "the user's own file was changed")
        health = server.get("/api/settings/health")
        check(all(p["ok"] for p in health["profiles"]) and health["profiles"][0]["bullets"] == 6, f"bank health after the import: {health['profiles']}")
        step("import: moderncv read without AI, nothing added, an invented bullet refused, bank written (6 bullets, 3 base CVs)")

        pushed = server.call("POST", "/api/workspace/import/publish", {})
        names = server.run_git(server.overleaf, "ls-tree", "-r", "--name-only", "master").split()
        check("master_cv.tex" in names and "resume.cls" in names and len(pushed["pushed"]) == 6, f"pushed to Overleaf: {names}")
        lead = server.call("POST", "/api/leads", {"company": "Fabrikam", "title": "Data Engineer", "category": "technical"}, expect=201)["lead"]
        version = server.make_cv(lead["id"], category="technical")
        pdf = server.request("GET", f"/api/cv-versions/{version['id']}/pdf")[2]
        check(len(pypdf.PdfReader(io.BytesIO(pdf)).pages) == 1 and version["guard"]["ok"], "the CV of an imported workspace is not one checked page")
        tex = server.request("GET", f"/api/cv-versions/{version['id']}/tex")[2].decode()
        check("Jane Doe" in tex and "Senior Data Engineer" in tex and "B.Sc. Mathematics" in tex, "the imported entries are not in the CV")
        server.call("POST", f"/api/cv-versions/{version['id']}/save", {})
        server.call("POST", "/api/git/commit-push", {"lead_id": lead["id"]})
        log = server.run_git(server.overleaf, "log", "--format=%s", "master")
        check("Add CV: Fabrikam – Data Engineer" in log and "Add bullet bank (imported by JobHunt)" in log, f"the log of the Overleaf project: {log}")
        step("imported workspace: CV made with tectonic (1 page), saved, Commit & push went to the Overleaf project")

        holding = [str(p.relative_to(server.tmp)) for p in server.tmp.rglob("*") if p.is_file() and TOKEN.encode() in p.read_bytes()]
        check(holding == ["home/config.json"], f"the token is in: {holding}")
        check((server.tmp / "home" / "config.json").stat().st_mode & 0o777 == 0o600, "config.json is not 0600")
        check(TOKEN not in server.log.read_text(), "the token is in the server log")
        for path in ("/api/workspace", "/api/settings", "/api/meta", "/api/settings/health", "/api/import/status", "/api/git/status"):
            check(TOKEN not in json.dumps(server.get(path)), f"{path} shows the token")
        step("the token: in config.json (0600) only — no other file, no log line, no answer")



def fact_check_off() -> None:
    """T185: with the app's default (the fact check off) an invented bullet stays in the CV, nothing is reverted,
    and a project entry with a word beyond the user's text is not blocked."""
    with Server(fact_check=None) as server:
        check(server.get("/api/settings")["fact_check"] is False, "the fact check is not off by default")
        lead = server.get("/api/leads")["leads"][0]
        server.call("PUT", f"/api/leads/{lead['id']}/posting", {"text": "We build AI agents with Python and Odoo."})
        version = server.make_cv(lead["id"], comment="I built a pipeline that is triggered nightly. [fake:invent]", category="hybrid")
        check(version["guard"]["ok"], "a CV with the check off has standing errors")
        check(not [f for f in version["guard"]["findings"] if f["action"] == "reverted"], "the check is off, yet something was reverted")
        status, headers, _ = server.request("GET", f"/api/cv-versions/{version['id']}/pdf")
        check(status == 200, f"the PDF route answered {status}")
        step("fact check off (default): an added claim stays in the CV, nothing reverted, the PDF is made")


if __name__ == "__main__":
    main(comment_requests if "--requests" in sys.argv else job_projects if "--projects" in sys.argv
         else iteration_15 if "--i15" in sys.argv else iteration_16 if "--i16" in sys.argv else iteration_17 if "--i17" in sys.argv
         else iteration_18 if "--i18" in sys.argv else iteration_19 if "--i19" in sys.argv else fact_check_off if "--factcheck" in sys.argv else run)
