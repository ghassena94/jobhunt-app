"""S12 — the UI in headless Chrome against a throwaway server (see scripts/smoke.py).

Clicks through Make CV like a user (and since T20–T23: cover letter, interview prep, a German CV,
the CVs view and a research report with hostile markdown; since T25–T28: apply checklist,
follow-up draft, posting facts and filter, the bookmarklet hand-over, variant groups; since T29–T33: the
deadline chip, a fit score that arrives without a click, the apply pack and the Answers tab; since T34–T39:
application facts in Settings and in the answers, a flagged experience claim, the shortlist queue, Today on
Home, the calendar download, repost and "applied here" chips; since T63–T67: the language line of the CV and letter
tabs for a German posting, the Settings default, "+ keyword" into the feedback box, the prep sheet's "Not in your
bullet bank" line and a shortlist paused for the AI budget; since T69–T73: "Put back" on a removed sentence, the
letter's PDF panel, and the letter PDFs themselves as pictures — `letter-page.png`, `letter-page-de.png`), then writes the screenshots to
data/screens/ (gitignored) and checks: job cards rendered, brand present, no page errors, the PNGs
are real and the page background is the dashboard's #191919.     uv run python scripts/screenshot.py
"""
from __future__ import annotations

import json
import shutil
import sys
import time
import urllib.parse
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from _chrome import Chrome, ChromeError                             # noqa: E402
from _harness import ROOT, Failure, Server, main, png_pixel, png_size, step   # noqa: E402

SCREENS = ROOT / "data" / "screens"
WIDTH, HEIGHT = 1440, 900
BACKGROUND, TOLERANCE = (0x19, 0x19, 0x19), 4


def check(condition: bool, reason: str) -> None:
    if not condition:
        raise Failure(reason)


def shoot(chrome: Chrome, name: str, overlay: bool = False) -> None:
    """Screenshot + the checks every page must pass. `overlay`: a dialog dims the page, so the
    background colour is not checked."""
    chrome.js("document.querySelector('#toast').classList.remove('show')")   # a toast is not part of the page
    time.sleep(0.5)                                                  # fonts and transitions settle
    png = chrome.screenshot(SCREENS / f"{name}.png")
    check(len(png) > 10_000, f"{name}.png is suspiciously small ({len(png)} bytes)")
    check(png_size(png) == (WIDTH, HEIGHT), f"{name}.png is {png_size(png)}, expected {(WIDTH, HEIGHT)}")
    # Top-right corner: the page (or drawer) background. The top-left corner is the sidebar (#141414).
    pixel = png_pixel(png, WIDTH - 3, 3)
    check(overlay or all(abs(a - b) <= TOLERANCE for a, b in zip(pixel, BACKGROUND)),
          f"{name}.png: background is #{bytes(pixel).hex()}, expected #191919 — is the theme broken?")
    check(not chrome.console, f"{name}: page errors: {chrome.console[:3]}")
    step(f"{name}.png  ({len(png) // 1024} kB, background #{bytes(pixel).hex()})")


def tick(chrome: Chrome, box: str, containing: str = "") -> None:
    """T135: tick "I did this" in the list `box` — the sentence that contains `containing`, or every sentence. The list
    comes from the server a moment after the text was typed."""
    time.sleep(0.9)                                          # the list is split again 0.4 s after the last key
    chrome.wait_for(f"document.querySelectorAll('#{box} [data-tick]').length > 0", f"the tick list #{box}", timeout=20)
    done = chrome.js(f"""(() => {{ let n = 0;
        for (let i = 0; i < 40; i++) {{
            const row = [...document.querySelectorAll('#{box} .tick')].find(r => r.querySelector('[data-tick]:not(:disabled)') && !r.querySelector('[data-tick]').checked
                && r.innerText.includes({json.dumps(containing)}));
            if (!row) break;
            row.querySelector('[data-tick]').click(); n++;
            if ({json.dumps(bool(containing))}) break;
        }}
        return n; }})()""")
    check(done >= 1, f"nothing to tick in #{box} for {containing!r}")


def page_png(pdf: bytes, name: str) -> None:
    """T69: the PDF itself as a picture (`pdftoppm`), so that the page — not the browser's viewer — can be looked at:
    typography, umlauts, one page."""
    import subprocess
    import tempfile
    check(bool(shutil.which("pdftoppm")), "pdftoppm is not installed (brew install poppler)")
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp) / "page.pdf").write_bytes(pdf)
        subprocess.run(["pdftoppm", "-png", "-r", "110", str(Path(tmp) / "page.pdf"), str(Path(tmp) / "page")], check=True, timeout=60)
        pages = sorted(Path(tmp).glob("page-*.png"))
        check(len(pages) == 1, f"{name}: the PDF has {len(pages)} pages, expected one")
        png = pages[0].read_bytes()
    (SCREENS / f"{name}.png").write_bytes(png)
    width, height = png_size(png)
    check(len(png) > 20_000 and abs(height / width - 297 / 210) < 0.01, f"{name}.png is not an A4 page ({width}×{height}, {len(png)} bytes)")
    check(tuple(png_pixel(png, 5, 5)[:3]) == (255, 255, 255), f"{name}.png: the paper is not white")
    step(f"{name}.png  (the PDF page itself, {width}×{height}, {len(png) // 1024} kB)")


def run() -> None:
    check(bool(shutil.which("tectonic")), "tectonic is not installed (brew install tectonic)")
    print("JobHunt screenshots")
    SCREENS.mkdir(parents=True, exist_ok=True)
    with Server(git=True) as server, Chrome(WIDTH, HEIGHT) as chrome:
        try:
            chrome.goto(server.base + "/#/home")
            chrome.wait_for_selector(".hero")
            chrome.wait_for_selector(".card")
            check(chrome.js("document.querySelector('.brand').textContent.trim()") == "Jjobhunt", "the brand is missing")
            steps = chrome.js("[...document.querySelectorAll('#setup .setup-steps li')].map(li => li.dataset.step + ':' + li.className)")
            check(steps == ["ai:done", "cv_repo:done", "first_cv:next"], f"first-run card with an AI and no CV yet: {steps}")   # T49
            shoot(chrome, "home")

            chrome.js("location.hash = '#/jobs/all'")
            chrome.wait_for_selector(".grid .card")
            cards = chrome.js("document.querySelectorAll('.grid .card').length")
            check(cards >= 10, f"only {cards} job cards rendered")
            dom = chrome.js("document.documentElement.outerHTML")
            check('class="card' in dom and "jobhunt" in dom, "the DOM has no .card or no brand")
            check("<img src=x" not in dom, "a hostile lead title was rendered as HTML")
            shoot(chrome, "jobs")

            # Make CV like a user: card → drawer → comment → Generate → stages → PDF
            chrome.click(".grid .card a.btn.pri")
            # T83: a job with neither posting nor CV opens on its Posting tab; this run goes on without one, as before
            chrome.wait_for("location.hash.endsWith('/posting') && !!document.querySelector('#posting-text')", "Make CV → the Posting tab of a job without a posting")
            chrome.click('.tabs a[href$="/cv"]')
            chrome.wait_for_selector("#cv-generate")
            chrome.fill("#cv-comment", "emphasize my Odoo work [fake:invent] [fake:long]")
            chrome.click("#cv-generate")
            # T82: no posting — the app first tries the job's own link (fetching is off in this run), then asks
            chrome.wait_for_selector(".modal [data-m='extra']")
            asked = chrome.js("document.querySelector('.modal').innerText")
            check("Could not read the posting" in asked and "only the title" in asked, f"the question after a failed fetch: {asked!r}")
            chrome.click(".modal [data-m='extra']")                    # "Use the title only"
            chrome.wait_for_selector(".stages, iframe.pdf")
            chrome.wait_for_selector("iframe.pdf", timeout=180)
            chrome.wait_for("document.querySelectorAll('.review .chg').length > 5", "the What changed list")
            check(chrome.js("document.querySelector('.ok1').textContent").startswith("1 page"), "no '1 page' badge")
            check(chrome.js("document.querySelectorAll('.chg.dropped_for_fit').length") >= 1, "no dropped-to-fit bullet shown")
            mark = chrome.js("document.querySelector('.atsmark').textContent")
            check(mark == "ATS-readable ✓", f"no 'ATS-readable' mark beside '1 page': {mark!r}")              # T40
            time.sleep(2.0)                                          # the PDF viewer paints
            shoot(chrome, "cv")

            chrome.click(".atsmark")                                 # the mark opens the ATS tab
            chrome.wait_for_selector(".atstext")
            box = chrome.js("document.querySelector('.review .okbox').innerText")
            check("lines found in the PDF" in box and "umlauts and quotes intact" in box, f"the ATS tab does not say the PDF reads back: {box!r}")
            chrome.js("(() => { const d = document.querySelector('.atstext'); d.open = true; document.querySelector('.subtabs').scrollIntoView(); })()")
            read = chrome.js("document.querySelector('.atstext pre').innerText")
            check(read.startswith("ALEX EXAMPLE") and "workflows" in read and "ﬂ" not in read, "the text an ATS reads is not shown or has ligature signs")
            shoot(chrome, "cv-ats")

            chrome.js("document.querySelector('#cv-review').open = true"); chrome.click('[data-sub="guard"]')
            chrome.wait_for_selector(".findings li")
            check("reverted" in chrome.js("document.querySelector('.findings').innerText").lower(), "no reverted finding shown")
            chrome.js("document.querySelector('.subtabs').scrollIntoView()")
            shoot(chrome, "cv-factcheck")

            chrome.click("#cv-save")
            chrome.wait_for_selector("#cv-applied")
            chrome.js("document.querySelector('#cv-applied').scrollIntoView({block: 'center'})")
            # T78: "Show in Finder" beside the saved folder — the server runs with JOBHUNT_NO_REVEAL: it answers, opens nothing
            chrome.click(".okbox [data-reveal]")
            chrome.wait_for("document.querySelector('#toast').textContent.startsWith('Would show application_cvs/')", "the reveal answer")
            check("_CV_Northwind.pdf" in chrome.js("document.querySelector('#toast').textContent"), "Show in Finder did not select the upload CV")
            shoot(chrome, "cv-saved")

            # Commit & push — against the local bare remote of the temp repo, never a real one
            chrome.click("#cv-publish")
            chrome.wait_for_selector(".modal .files li")
            listed = chrome.js("[...document.querySelectorAll('.modal .files li')].map(li => li.textContent)")
            check(len(listed) == 5 and all(f.startswith("application_cvs/") for f in listed)                  # T69: + the CV under its upload name
                  and any(f.endswith("/Example_Alex_CV_Northwind.pdf") for f in listed), f"unexpected files to publish: {listed}")
            shoot(chrome, "publish-dialog", overlay=True)
            chrome.click('.modal [data-m="ok"]')
            chrome.wait_for("!document.querySelector('.modal-back') && !!document.querySelector('.gitout')", "the publish result")
            subject = server.run_git(server.remote, "log", "-1", "--format=%s").strip()
            check(subject.startswith("Add CV: "), f"the remote's last commit is {subject!r}")
            chrome.js("document.querySelector('#cv-publish').scrollIntoView({block: 'center'})")
            shoot(chrome, "cv-published")

            lead_hash = chrome.js("location.hash").rsplit("/", 1)[0]
            chrome.js(f"location.hash = '{lead_hash}/posting'")
            chrome.wait_for_selector("#posting-text")
            chrome.fill("#posting-text", "Werkstudent (m/w/d) Plattform, 16–20 h/Woche.\nYou build internal tools with Python, "
                                         "Docker and Airflow, run workloads on Kubernetes and write REST APIs with Node.js. "
                                         "Odoo experience and Claude Code are a plus. Vergütung: 15 € pro Stunde, Start ab sofort.")
            chrome.click("#posting-save")
            chrome.wait_for_selector("#ws-banner")
            chips = chrome.js("[...document.querySelectorAll('#posting-facts .chip.fact')].map(c => c.textContent)")
            check(chips == ["⏱ 16–20 h/week", "💶 15 €/h", "▶ start now"], f"posting facts chips: {chips}")
            check(bool(chrome.js("!!document.querySelector('#posting-paste')")), "no 'Paste from clipboard' button")
            shoot(chrome, "posting")

            chrome.js(f"location.hash = '{lead_hash}/fit'")
            chrome.wait_for_selector("#fit-run")
            chrome.click("#fit-run")
            chrome.wait_for_selector(".score", timeout=60)
            check(chrome.js("document.querySelectorAll('.chip.kw.not_in_bank').length") >= 1, "no keyword marked as not in the bank")
            shoot(chrome, "fit")

            chrome.js(f"location.hash = '{lead_hash}/cv'")
            chrome.wait_for_selector('[data-sub="keywords"]')
            chrome.js("document.querySelector('#cv-review').open = true"); chrome.click('[data-sub="keywords"]')
            chrome.wait_for_selector(".review .chip.kw")
            chrome.js("document.querySelector('.subtabs').scrollIntoView()")
            shoot(chrome, "cv-keywords")

            chrome.click("#cv-applied")
            chrome.wait_for("!document.querySelector('#cv-applied')", "the applied state")
            chrome.js(f"location.hash = '{lead_hash}/activity'")
            chrome.wait_for_selector(".timeline li")
            ticked = chrome.js("[...document.querySelectorAll('#checklist li.done .what')].map(e => e.firstChild.textContent.trim())")
            check(ticked == ["CV saved to applications", "Published to GitHub / Overleaf", "Marked applied", "Follow-up date set"],
                  f"apply checklist ticks: {ticked}")
            chrome.click("#followup-write")
            chrome.wait_for("!!document.querySelector('#followup-text') && document.querySelector('#followup-text').value.length > 80",
                            "the follow-up draft", timeout=60)
            check("follow-up" in chrome.js("document.querySelector('#followup-subject').textContent"), "the follow-up has no subject")
            chrome.js("document.querySelector('#checklist').scrollIntoView()")
            shoot(chrome, "activity")
            chrome.js("document.querySelector('.timeline').scrollIntoView(false)")
            shoot(chrome, "activity-timeline")

            chrome.js("location.hash = '#/jobs/all'")
            chrome.wait_for_selector(".grid .card")
            chrome.click('[data-f="hideDone"]')                       # the job is applied by now: show it
            chrome.click('[data-f="max20"]')
            chrome.wait_for("document.querySelectorAll('.grid .card').length === 1", "the ≤ 20 h filter")
            check(chrome.js("document.querySelectorAll('.grid .card .chip.fact').length") == 3, "the card shows no fact chips")
            tallest = chrome.js("Math.max(...[...document.querySelectorAll('.grid .card .chip')].map(c => c.offsetHeight))")
            check(tallest <= 30, f"a chip on the card is {tallest}px high — a style leaked onto it")
            shoot(chrome, "jobs-facts")
            chrome.click('[data-f="max20"]')
            chrome.click('[data-f="hideDone"]')

            # Posting from the browser: what the bookmarklet opens, for a job in the lists and for an unknown page
            token = server.get("/api/postings/inbox/bookmarklet")["token"]
            for url in ("https://www.linkedin.com/jobs/search/?currentJobId=4000000021", "https://careers.unknown.example/jobs/77"):
                payload = urllib.parse.quote(json.dumps({"token": token, "url": url, "text":
                    "Working Student (f/m/d) AI agent development. 16-20 hours per week, 15 € pro Stunde, ab sofort."}), safe="")
                chrome.js(f"location.hash = '#/inbox/{payload}'")
                if "linkedin" in url:
                    chrome.wait_for("location.hash.endsWith('/posting') && !!document.querySelector('#posting-facts')", "the handed-over posting")
                    check("Blue Yonder Labs" in chrome.js("document.querySelector('#drawer .dh').innerText"), "the text landed on another lead")
                    check("AI agent development" in chrome.js("document.querySelector('#posting-text').value"), "the posting text is missing")
                    shoot(chrome, "inbox-posting")
                else:
                    chrome.wait_for_selector("#nj-company")
                    check(chrome.js("document.querySelector('#nj-url').value") == url, "Add job is not pre-filled with the page")
                    check("inbox" not in chrome.js("location.href"), "the bookmarklet payload stayed in the address bar")
                    shoot(chrome, "inbox-add-job", overlay=True)
                    chrome.click('.modal [data-m="cancel"]')

            # Cover letter: written by the fake, the invented sentence removed, then saved next to the CV
            chrome.js(f"location.hash = '{lead_hash}/letter'")
            chrome.wait_for_selector("#letter-write")
            chrome.fill("#letter-comment", "mention that I can start in January [fake:invent]")
            tick(chrome, "letter-comment-ticks")
            chrome.click("#letter-write")
            chrome.wait_for("document.querySelector('#letter-text').value.length > 100", "the cover letter", timeout=60)
            letter = chrome.js("document.querySelector('#letter-text').value")
            check("Globex" not in letter and "Kind regards" in letter, "the letter kept the invented claim or has no closing")
            check(chrome.js("document.querySelectorAll('.findings li').length") >= 1, "the removed sentence is not reported")
            # T73: "Put back" on the removed sentence — it returns to its paragraph and stays marked
            check(chrome.js("document.querySelectorAll('[data-put-back]').length") >= 1, "a removed sentence has no “Put back” button")
            chrome.js("document.querySelector('[data-put-back]').scrollIntoView({block: 'center'})")
            shoot(chrome, "letter-removed")
            chrome.click("[data-put-back]")
            chrome.wait_for("document.querySelector('#letter-text').value.includes('Globex')", "the sentence put back")
            check(chrome.js("document.querySelectorAll('[data-put-back]').length") == 0
                  and "You put this sentence back" in chrome.js("document.querySelector('.findings').innerText"),
                  "the finding of a sentence that was put back does not say so")
            shoot(chrome, "letter-put-back")
            # the letter that goes out must not keep the invented claim: write it again, without the directive
            chrome.fill("#letter-comment", "mention that I can start in January")
            tick(chrome, "letter-comment-ticks")
            chrome.click("#letter-write")
            chrome.click('.modal [data-m="ok"]')                             # T170: "Replace the letter?" is asked in the page
            chrome.wait_for("!document.querySelector('#letter-text').value.includes('Globex') && document.querySelector('#letter-write').textContent === 'Write again'",
                            "the letter written again", timeout=60)
            # T69: the PDF for the upload — recipient, Make PDF, one page, read back, the recruiter's file names
            check(chrome.js("document.querySelector('#letter-recipient').value") == "Northwind AG", "the recipient box is not the company")
            chrome.fill("#letter-recipient", "Northwind AG\nPeople & Culture\nHauptstraße 12\n10115 Berlin")
            chrome.click("#letter-pdf")
            chrome.wait_for_selector("iframe.letterpdf", timeout=60)
            marks = chrome.js("[...document.querySelectorAll('#letter-pdf-panel .ok1')].map(m => m.innerText)")
            check(marks == ["1 page ✓", "text readable ✓"], f"the marks of the letter PDF: {marks}")
            files = chrome.js("document.querySelector('#letter-pdf-panel .upfiles').innerText")
            check("Example_Alex_Cover_Letter_Northwind.pdf" in files and "Example_Alex_CV_Northwind.pdf" in files, f"the upload names: {files!r}")
            check(not chrome.js("document.querySelector('#letter-both').disabled"), "“Download both” is disabled although the job has a CV")
            chrome.click("#letter-save")
            chrome.wait_for("document.querySelector('.letter .acts .note').textContent.includes('Saved:')", "the saved letter")
            saved_note = chrome.js("document.querySelector('.letter .acts .note').innerText")
            check("Example_Alex_Cover_Letter_Northwind.pdf" in saved_note, f"the letter tab does not name the saved PDF: {saved_note!r}")
            chrome.js("document.querySelector('#drawer').scrollTop = 0")
            shoot(chrome, "letter")
            chrome.js("document.querySelector('#letter-pdf-panel').scrollIntoView({block: 'start'})")
            time.sleep(1.5)                                             # the PDF viewer paints the page
            shoot(chrome, "letter-pdf")
            status, headers, raw = server.request("GET", f"/api/leads/{lead_hash.rsplit('/', 1)[1]}/cover-letter/pdf?download=1")
            check(status == 200 and "Example_Alex_Cover_Letter_Northwind.pdf" in headers.get("content-disposition", ""), "the letter download")
            page_png(raw, "letter-page")

            # T76: a link no line can hold runs out of the margin — the panel says so (real tectonic)
            usual = chrome.js("document.querySelector('#letter-text').value")
            chrome.fill("#letter-text", usual.replace("Kind regards,", "My portfolio: https://example.com/" + "a1b2c3d4e5" * 12 + "\n\nKind regards,"))
            chrome.click("#letter-keep")
            chrome.wait_for("document.querySelector('#letter-keep').disabled", "the edit with the long link")
            chrome.click("#letter-pdf")
            chrome.wait_for_selector("#letter-margin li", timeout=60)
            marks = chrome.js("[...document.querySelectorAll('#letter-pdf-panel .ok1')].map(m => m.innerText)")
            check(marks[0] == "1 page ✓" and marks[-1] == "a line runs out of the margin — see below", f"the margin mark: {marks}")
            check("https://example.com/a1b2" in chrome.js("document.querySelector('#letter-margin').innerText"), "the margin finding does not name the link")
            chrome.js("document.querySelector('#letter-pdf-panel').scrollIntoView({block: 'start'})")
            time.sleep(1.5)
            shoot(chrome, "letter-margin")
            chrome.fill("#letter-text", usual)
            chrome.click("#letter-keep")
            chrome.wait_for("document.querySelector('#letter-keep').disabled", "the usual letter again")
            chrome.click("#letter-pdf")
            chrome.wait_for("!document.querySelector('#letter-margin') && !!document.querySelector('iframe.letterpdf')", "the PDF without a margin finding", timeout=60)
            chrome.click("#letter-save")
            chrome.wait_for("document.querySelector('.letter .acts .note').textContent.includes('Saved:')", "the letter saved again")

            chrome.js(f"location.hash = '{lead_hash}/prep'")
            chrome.wait_for_selector("#prep-run")
            chrome.click("#prep-run")
            chrome.wait_for_selector(".prepq", timeout=60)
            check(chrome.js("document.querySelectorAll('.prepq ul.yes li').length") >= 3, "prep questions show no bank bullets")
            shoot(chrome, "prep")

            # German CV with the language toggle
            chrome.js(f"location.hash = '{lead_hash}/cv'")
            chrome.wait_for_selector('[data-lang="de"]')
            chrome.click('[data-lang="de"]')
            chrome.click("#cv-generate")
            chrome.wait_for("!!document.querySelector('.vbar .chip') && document.querySelector('.vbar .chip').textContent === 'DE'",
                            "the German version", timeout=180)
            time.sleep(2.5)                                          # the PDF viewer paints
            shoot(chrome, "cv-german")

            chrome.js("location.hash = '#/pipeline'")
            chrome.wait_for_selector(".kanban .kcard")
            check(chrome.js("document.querySelectorAll('.kcol').length") == 6, "the board does not have six columns")
            moved = chrome.js("document.querySelector('.kcol[data-status=\"applied\"] .kcard select').dataset.move")
            chrome.js("(() => { const s = document.querySelector('.kcol[data-status=\"applied\"] .kcard select'); "
                      "s.value = 'interview'; s.dispatchEvent(new Event('change', {bubbles: true})); })()")
            chrome.wait_for(f"!!document.querySelector('.kcol[data-status=\"interview\"] [data-app=\"{moved}\"]')", "the moved card")
            check(chrome.js("document.querySelector('h2 a[href=\"/api/calendar.ics\"]').getAttribute('download')") == "jobhunt.ics",
                  "the Pipeline has no calendar download")
            shoot(chrome, "pipeline")

            chrome.click("#sync-open")
            chrome.wait_for_selector(".modal table.mini")
            chrome.click('.modal [data-sync="pull"]')
            chrome.wait_for("!!document.querySelector('.modal .gitout')", "the pull result")
            shoot(chrome, "sync", overlay=True)
            chrome.click('.modal [data-m="ok"]')

            chrome.js("location.hash = '#/jobs/all'")
            chrome.wait_for_selector("[data-add-job]")
            chrome.click("[data-add-job]")
            chrome.wait_for_selector("#nj-company")
            chrome.fill("#nj-url", "https://alpineskihouse.example/jobs/42")
            chrome.fill("#nj-company", "Alpine Ski House")
            chrome.fill("#nj-title", "Working Student Data Platform")
            chrome.fill("#nj-location", "Berlin, hybrid; 20 h")
            shoot(chrome, "add-job", overlay=True)
            chrome.click('.modal [data-m="ok"]')
            chrome.wait_for("location.hash.endsWith('/posting') && !!document.querySelector('#posting-text')", "the new job's posting tab")
            check("Alpine Ski House" in chrome.js("document.querySelector('#drawer .dh').innerText"), "the added job did not open")

            # Iteration 2 (T31–T33) on a second job: deadline chip, automatic fit analysis, apply pack, answers
            blue = next(l for l in server.get("/api/leads")["leads"] if l["company"] == "Blue Yonder Labs")["id"]
            closes = date.today() + timedelta(days=3)
            server.call("PUT", f"/api/leads/{blue}/posting", {"text": (
                "Working Student (f/m/d) AI agent development. You build internal tools with Python and Claude Code. "
                f"16-20 hours per week, 15 € pro Stunde, ab sofort. Bewerbungsfrist: {closes:%d.%m.%Y}")})
            chrome.js("location.hash = '#/jobs/all'")
            chrome.wait_for_selector(f'[data-save="{blue}"]')
            chrome.click(f'[data-save="{blue}"]')                     # bookmarking a job with a posting analyses its fit
            chrome.wait_for(f"!!document.querySelector('.card[data-lead=\"{blue}\"] .chip.fitscore')", "the automatic fit score", timeout=60)
            chrome.js("location.hash = '#/saved'")
            chrome.wait_for_selector(".grid .card .chip.fitscore")
            check(chrome.js("document.querySelector('#sort').value") == "score", "Saved is not sorted by the analysed fit score")
            due = chrome.js("[...document.querySelectorAll('.grid .card .chip.due')].map(c => c.textContent)")
            check(due == ["⏳ closes in 3 days"], f"deadline chip on the saved card: {due}")
            shoot(chrome, "saved")

            # Iteration 3 — T34: the application facts are typed once in Settings
            chrome.js("location.hash = '#/settings'")
            chrome.wait_for_selector('#facts-card [data-fact="earliest_start"]')
            chrome.fill('[data-fact="earliest_start"]', "1 February 2027")
            chrome.fill('[data-fact="hours_per_week"]', "16")
            chrome.fill('[data-fact="pay"]', "15 €/h")
            chrome.click("#set-facts-save")
            chrome.wait_for("document.querySelector('#facts-card .ctlrow .note').textContent.startsWith('3 of 5')", "the saved facts")
            check(server.get("/api/settings")["application_facts"] == {"earliest_start": "1 February 2027", "hours_per_week": "16",
                                                                      "pay": "15 €/h", "notice": "", "remote": ""}, "the facts were not stored")
            chrome.js("document.querySelector('#facts-card').scrollIntoView({block: 'center'})")
            shoot(chrome, "settings-facts")

            chrome.js(f"location.hash = '#/lead/{blue}/answers'")
            chrome.wait_for_selector("#answers-questions")
            shoot(chrome, "answers-empty")
            chrome.fill("#answers-questions", "When can you start?\nHow many hours per week can you work?")
            chrome.js(f"location.hash = '#/lead/{blue}/cv'")
            chrome.wait_for_selector("#cv-pack")
            chrome.click("#cv-pack")
            chrome.wait_for_selector("#pack-result", timeout=180)
            chrome.wait_for_selector("iframe.pdf")
            lines = chrome.js("[...document.querySelectorAll('#pack-result li')].map(li => li.innerText)")
            check(len(lines) == 3 and "written" in lines[1] and "written" in lines[2], f"apply pack result: {lines}")
            time.sleep(2.0)                                          # the PDF viewer paints
            shoot(chrome, "apply-pack")
            chrome.js(f"location.hash = '#/lead/{blue}/answers'")
            chrome.wait_for_selector(".qa")
            asked = chrome.js("[...document.querySelectorAll('.qa .q b')].map(b => b.textContent)")
            check(len(asked) == 5 and asked[3] == "When can you start?", f"form answers: {asked}")
            check(chrome.js("document.querySelectorAll('.qa .a').length") == 5, "an answer is missing")
            given = chrome.js("[...document.querySelectorAll('.qa .a')].map(p => p.textContent)")
            check(given[3:] == ["I can start on 1 February 2027.", "I can work 16 hours per week."], f"answers from the facts: {given[3:]}")
            check("from your settings" in chrome.js("document.querySelector('.facts-note').innerText"), "the answers do not say which facts they used")
            shoot(chrome, "answers")
            chrome.fill("#answers-comment", "[fake:skill]")            # T35: a skill word presented as project experience
            chrome.click("#answers-write")
            chrome.wait_for_selector(".findings .st.flagged", timeout=60)
            kept = chrome.js("document.querySelector('.qas').innerText")
            check("in several projects" in kept, "the flagged sentence was removed instead of kept")
            check("kept but may say more than your bullet bank" in chrome.js("document.querySelector('#drawer .okbox.warn').innerText"), "no warning about the experience claim")
            check("course or skill" in chrome.js("document.querySelector('.findings').innerText") or "skills list" in chrome.js("document.querySelector('.findings').innerText"),
                  "the finding does not say what the claim is")
            chrome.js("document.querySelector('.findings').scrollIntoView({block: 'center'})")
            shoot(chrome, "answers-flagged")
            chrome.js(f"location.hash = '#/lead/{blue}/letter'")
            chrome.wait_for("document.querySelector('#letter-text') && document.querySelector('#letter-text').value.includes('Blue Yonder Labs')",
                            "the pack's cover letter")

            # T38: packs for the shortlist — two more saved jobs with a posting, prepared one after another
            for company in ("Contoso Energy", "Fabrikam"):
                other = next(l for l in server.get("/api/leads")["leads"] if l["company"] == company)["id"]
                server.call("PUT", f"/api/leads/{other}/posting", {"text": "Werkstudent Softwareentwicklung, 20 h/Woche. Python, Docker, REST APIs."})
                server.call("PATCH", f"/api/leads/{other}", {"saved": True})
                server.wait_for(f"the fit analysis of {company}", lambda: not server.get(f"/api/leads/{other}")["auto_analysis"]["pending"])
            chrome.goto(server.base + "/?fresh=0#/saved")            # a new page load: the two jobs were saved behind the page's back
            chrome.wait_for("document.querySelectorAll('.grid .card').length === 3", "the three saved jobs")
            chrome.wait_for_selector("#shortlist-start:not([disabled])")
            shoot(chrome, "shortlist")
            chrome.click("#shortlist-start")
            chrome.wait_for_selector(".modal .qpick li")
            picked = chrome.js("[...document.querySelectorAll('.qpick li b')].map(b => b.textContent)")
            check(sorted(picked) == ["Contoso Energy", "Fabrikam"], f"shortlist candidates: {picked}")     # the packed job is complete
            shoot(chrome, "shortlist-confirm", overlay=True)
            chrome.click('.modal [data-m="ok"]')
            chrome.wait_for("document.querySelectorAll('.qrow.done').length === 2 && !document.querySelector('#shortlist-cancel')",
                            "the two packs of the shortlist", timeout=240)
            check(server.get("/api/pack-queue")["queue"]["status"] == "done", "the shortlist queue did not finish")
            chrome.wait_for("document.querySelectorAll('.grid .card .chip.cv').length >= 3", "the CV chips of the prepared jobs")
            shoot(chrome, "shortlist-done")

            # T36 / T39: Today — a new lead at a company already applied to, a deadline, packs ready to send
            added = server.call("POST", "/api/leads", {"company": "Wingtip Consulting GmbH", "title": "Werkstudent Data Engineering",
                                                       "category": "technical", "fit": "high", "location": "Berlin"}, expect=201)["lead"]
            check(added["also_applied"] and added["also_applied"]["status"] in ("applied", "interview"), f"also applied: {added['also_applied']}")
            chrome.goto(server.base + "/?fresh=1#/home")             # a new page load: the lead was added behind the page's back
            chrome.wait_for_selector(".hero")
            chrome.wait_for_selector('.today [data-today="new"] .trow')
            sections = chrome.js("[...document.querySelectorAll('.today .tsec')].map(s => s.dataset.today + ':' + s.querySelectorAll('.trow').length)")
            # new: this job and the one added by hand; best5 (T133): this week's pick of the leads not applied to
            # iteration 18: the application that is in an interview without a date asks for it (T156); the week's five keep
            # their places — one of the two prepared jobs is among them and shows as "ready" there, the job that closes this
            # week is listed under its deadline only (T164); "Next up" lists five more
            rows = dict(pair.split(":") for pair in sections)
            ready_in_five = chrome.js("document.querySelectorAll('.today [data-today=\"best5\"] .trow[data-state=\"ready\"]').length")
            check(list(rows)[:4] == ["interviews", "deadlines", "ready", "new"] and (rows["interviews"], rows["deadlines"], rows["new"]) == ("1", "1", "2")
                  and int(rows["ready"]) + ready_in_five == 2 and int(rows["best5"]) >= 4 and "next5" in rows, f"Today's sections: {sections}")
            actions = chrome.js("[...document.querySelectorAll('.today .tsec:not([data-today=\"best5\"]):not([data-today=\"next5\"]) .trow .btn')].map(b => b.textContent)")
            check(actions[:2] == ["Set the date", "Apply"] and actions[-2:] == ["Review", "Review"] and actions.count("Review & send") + ready_in_five == 2,
                  f"Today's actions: {actions}")
            five = chrome.js("[...document.querySelectorAll('.today [data-today=\"best5\"] .trow .btn, .today [data-today=\"next5\"] .trow .btn')].map(b => b.textContent)")
            check(all(a.startswith(("Make CV", "Open CV", "Review & send", "Open")) for a in five), f"the best five's actions: {five}")
            best = chrome.js("document.querySelector('.today [data-today=\"best5\"]').innerText")
            check("best 5 to apply to" in best.lower() and "Seen — until next Monday" in best and "fit: " in best, f"the best five: {best!r}")
            check(not chrome.js("!!document.querySelector('#setup')"), "the first-run card is still on Home after the first CV")
            note = chrome.js("(document.querySelector('.today .tnote') || {}).innerText || ''")
            check(note.startswith("⚡ Your shortlist finished: 2 packs are ready to review."), f"Today does not say what the shortlist made: {note!r}")   # T41
            shoot(chrome, "home-after")
            status, headers, raw = server.request("GET", "/api/calendar.ics")
            check(status == 200 and raw.startswith(b"BEGIN:VCALENDAR\r\n") and f"UID:jobhunt-deadline-{blue}@jobhunt.local".encode() in raw
                  and b"UID:jobhunt-followup-" in raw, "the calendar file lacks the deadline or the follow-up")
            chrome.js("location.hash = '#/jobs/all'")
            chrome.wait_for_selector(".grid .card .chip.repost")
            chrome.js("document.querySelector('.grid .card .chip.repost').scrollIntoView({block: 'center'})")
            check(chrome.js("[...document.querySelectorAll('.card .chip.warn')].some(c => c.textContent.includes('applied here'))"),
                  "no 'applied here' chip on the second job of a company")
            shoot(chrome, "jobs-repost")

            # T43: "Mark applied" on the second job of a company asks first, naming the other application
            chrome.click(f'.card [data-applied="{added["id"]}"]')
            chrome.wait_for_selector(".modal #twice")
            asked = chrome.js("document.querySelector('#twice').innerText")
            check(asked.startswith("You already applied at Wingtip Consulting: Working Student Solutions Engineering"), f"the question: {asked!r}")
            shoot(chrome, "apply-twice", overlay=True)
            chrome.click('.modal [data-m="cancel"]')
            chrome.wait_for("!document.querySelector('.modal-back')", "the closed dialog")
            check(next(l for l in server.get("/api/leads")["leads"] if l["id"] == added["id"])["application_status"] is None,
                  "the second application was recorded without the confirmation")

            # T45: a saved job whose deadline has passed is 'Closed or gone'; one click removes it from Saved
            fabrikam = next(l for l in server.get("/api/leads")["leads"] if l["company"] == "Fabrikam")["id"]
            yesterday = date.today() - timedelta(days=1)
            server.call("PUT", f"/api/leads/{fabrikam}/posting",
                        {"text": f"Werkstudent Softwareentwicklung, 20 h/Woche. Python, Docker. Bewerbungsfrist: {yesterday:%d.%m.%Y}"})
            chrome.js("location.hash = '#/home'")
            chrome.wait_for_selector("#today-seen")
            chrome.click("#today-seen")
            chrome.wait_for("!document.querySelector('.today [data-today=\"new\"]')", "the cleared list of new leads")
            chrome.wait_for_selector('.today [data-today="closed"] .trow')
            closed = chrome.js("document.querySelector('.today [data-today=\"closed\"] .trow').innerText")
            check("Fabrikam" in closed and f"applications closed on {yesterday.isoformat()}" in closed, f"Today, closed or gone: {closed!r}")
            chrome.js("document.querySelector('.today').scrollIntoView()")
            shoot(chrome, "today-closed")
            chrome.click("#today-bulk")
            chrome.wait_for("!document.querySelector('.today [data-today=\"closed\"]')", "the cleared list of closed jobs")
            check(not next(l for l in server.get("/api/leads")["leads"] if l["id"] == fabrikam)["saved"], "'Remove from Saved' did not unsave the job")
            chrome.js("document.querySelector('#toast').classList.remove('show')")
            chrome.wait_for_selector('.today [data-today="deadlines"] .trow')
            chrome.js("document.querySelector('.row .card').scrollIntoView({block: 'center'})")
            time.sleep(0.3)
            scrolled, side_top = chrome.js("window.scrollY"), chrome.js("document.querySelector('.side').getBoundingClientRect().top")
            check(abs(side_top) < 1, f"the sidebar scrolled away with the page (top {side_top} at scroll {scrolled})")
            shoot(chrome, "home-closing")

            # ---- iteration 5 -------------------------------------------------------------------------------
            # T51: the app was closed while a shortlist was being prepared and is opened the next day —
            # nothing is sent to the AI; Today and the Saved panel ask.
            free = [l for l in server.get("/api/leads")["leads"] if not l["saved"] and not l["hidden"] and l["application_status"] is None
                    and l["cv_versions"] == 0 and l["scopes"] and not l["gone"]][:2]
            check(len(free) == 2, f"two untouched leads are needed for the paused queue: {len(free)}")
            texts = ("Werkstudent Data, 20 h/Woche. Python, SQL.",
                     "Werkstudent KI, 20 h/Woche. Python.\nStichworte: Agenten, Supportworkflows, Kubernetes, Automatisierung, Lagerverwaltung, Sprints")
            for l, text in zip(free, texts):
                server.call("PUT", f"/api/leads/{l['id']}/posting", {"text": text})
                server.call("PATCH", f"/api/leads/{l['id']}", {"saved": True})
                server.wait_for("its fit analysis", lambda l=l: (lambda d: d["analysis"] and not d["auto_analysis"]["pending"])(server.get(f"/api/leads/{l['id']}")))
            picked = server.get("/api/pack-queue?n=5")["candidates"]
            server.call("POST", "/api/pack-queue", {"n": len(picked)}, expect=202)
            server.restart(hard=True, while_down=lambda: server.age_pack_queue(hours=20))
            waiting = sum(i["status"] == "queued" for i in server.get("/api/pack-queue")["queue"]["items"])
            check(server.get("/api/pack-queue")["queue"]["status"] == "paused" and waiting >= 1, "the old queue was not paused")
            chrome.js("location.hash = '#/home'")
            chrome.js("location.reload()")
            chrome.wait_for_selector(".today .tnote.ask")
            ask = chrome.js("document.querySelector('.today .tnote.ask').innerText")
            check(f"Resume preparing {waiting} pack" in ask and "Nothing is sent to the AI until you say so" in ask, f"Today does not ask: {ask!r}")
            buttons = chrome.js("[...document.querySelectorAll('.today .tnote.ask [data-note-act]')].map(b => b.textContent)")
            check(buttons == ["Resume", "Don't"], f"the two answers of the paused queue: {buttons}")
            chrome.js("document.querySelector('.today').scrollIntoView()")
            shoot(chrome, "home-paused")
            chrome.js("location.hash = '#/saved'")
            chrome.wait_for_selector("#shortlist-resume")
            title = chrome.js("document.querySelector('.shortlist .tag').innerText")
            check(title.lower().startswith("paused — resume preparing"), f"the Saved panel does not say paused: {title!r}")
            chrome.js("window.scrollTo(0, 0)")
            shoot(chrome, "shortlist-paused")
            time.sleep(2.0)
            check(server.get("/api/pack-queue")["queue"]["status"] == "paused", "the paused queue moved without a click")
            chrome.click("#shortlist-resume")
            chrome.wait_for("!document.querySelector('#shortlist-resume') && !document.querySelector('#shortlist-cancel') && document.querySelectorAll('.qrow.done').length >= 1",
                            "the packs made after Resume", timeout=240)
            check(server.get("/api/pack-queue")["queue"]["status"] == "done", "the resumed queue did not finish")

            # T52: a line that sticks out of the right margin is said so, with its bullet
            wide = server.make_cv(free[0]["id"], comment="[fake:wide]")
            check(any(f["rule"] == "margin" and f["action"] == "flagged" for f in wide["guard"]["findings"]), "no margin warning for a 130-letter word")
            chrome.js(f"location.hash = '#/lead/{free[0]['id']}/cv'")
            chrome.js("location.reload()")
            chrome.wait_for_selector('.atsmark.bad[data-sub="guard"]', timeout=60)
            mark = chrome.js("document.querySelector('.atsmark.bad[data-sub=\"guard\"]').textContent")
            check(mark == "⚠ 1 line too wide", f"the mark beside '1 page': {mark!r}")
            time.sleep(2.0)                                          # the PDF viewer paints
            shoot(chrome, "cv-margin")
            chrome.click('.atsmark.bad[data-sub="guard"]')
            chrome.wait_for_selector(".findings li")
            said = chrome.js("document.querySelector('.findings').innerText")
            check("margin" in said and "pt out of the right margin" in said, f"Fact check does not name the wide line: {said[:200]!r}")
            check(chrome.js("(() => { const li = [...document.querySelectorAll('.findings li')].pop(); return li.scrollWidth <= li.clientWidth + 1; })()"),
                  "the long word runs out of its finding box")                 # found by reading the PNG
            chrome.js("document.querySelector('.subtabs').scrollIntoView()")
            shoot(chrome, "cv-margin-factcheck")

            # T53: a keyword that is in the CV in another German word form is shown as such
            server.make_cv(free[1]["id"], comment="", language="en")   # English on purpose (the legend is about an English CV); Auto: German title
            chrome.js(f"location.hash = '#/lead/{free[1]['id']}/cv'")
            chrome.js("location.reload()")
            chrome.wait_for_selector('[data-sub="keywords"]', timeout=60)
            chrome.js("document.querySelector('#cv-review').open = true"); chrome.click('[data-sub="keywords"]')
            chrome.wait_for_selector(".review .chip.kw.wform")
            forms = chrome.js("[...document.querySelectorAll('.review .chip.kw.wform')].map(c => c.textContent)")
            check(forms == ["Agenten ≈", "Supportworkflows ≈", "Automatisierung ≈ automation"], f"keywords matched by word form or translation: {forms}")   # T58
            legend = chrome.js("[...document.querySelectorAll('.review .legend')].map(p => p.innerText).join(' ')")
            check("another word form" in legend and "in the other language" in legend, f"the legend does not explain ≈: {legend!r}")
            check("Lagerverwaltung" in chrome.js("[...document.querySelectorAll('.review .chip.kw.not_in_bank')].map(c => c.textContent).join('|')"),
                  "a keyword the table does not know is not shown as missing")
            widths = chrome.js("[...document.querySelectorAll('.review .chip.kw')].map(c => Math.round(c.getBoundingClientRect().width))")
            check(max(widths) < 220, f"a keyword chip is stretched: {widths}")       # found by reading the PNG: the class name hit the form grid
            chrome.js("document.querySelector('.subtabs').scrollIntoView()")
            shoot(chrome, "cv-keywords-form")
            # T67: a keyword the Bank has and this CV does not use — one click writes it into the feedback box, nothing is sent
            requests = server.get("/api/meta")["ai_budget"]["used"]
            use = chrome.js("[...document.querySelectorAll('.review button.chip.kw.use')].map(c => c.dataset.useKeyword)")
            check(use == ["Sprints"], f"the keywords that can be asked for with a click: {use}")
            chrome.click(".review button.chip.kw.use")
            chrome.wait_for("document.querySelector('#cv-feedback').value === 'work in: Sprints'", "the feedback line")
            chrome.click(".review button.chip.kw.use")              # a second click does not write it twice
            feedback = chrome.js("document.querySelector('#cv-feedback').value")
            check(feedback == "work in: Sprints", f"the feedback after two clicks: {feedback!r}")
            check(server.get("/api/meta")["ai_budget"]["used"] == requests, "a click on a keyword spent an AI request")
            time.sleep(1.0)                                         # the box stops flashing
            shoot(chrome, "cv-use-keyword")

            chrome.js("location.hash = '#/cvs'")
            chrome.wait_for("document.querySelectorAll('.cv iframe').length >= 6", "the CV preview cards")
            titles = chrome.js("[...document.querySelectorAll('.cv .b b')].map(b => b.textContent)")
            check(titles[:5] == ["General CV", "Bullet bank", "Technical base", "Hybrid base", "Business base"], f"CV cards: {titles}")
            for name in ("general", "bank", "base-technical", "base-hybrid", "base-business"):   # compiled on demand
                status, headers, _ = server.request("GET", f"/api/cvs/{name}/pdf")
                check(status == 200 and headers.get("content-type") == "application/pdf", f"/api/cvs/{name}/pdf answered {status}")
            chrome.wait_for("document.querySelectorAll('.cv .chip.ats').length >= 6", "the ATS chips of the documents", timeout=120)     # T40
            chips = chrome.js("[...document.querySelectorAll('.cv .chip.ats')].map(c => c.className + '|' + c.textContent)")
            check(all("ok" in c.split("|")[0] and c.split("|")[1].startswith("ATS-readable ✓") for c in chips), f"ATS chips of the CVs view: {chips}")
            chrome.js("document.querySelectorAll('.cv iframe').forEach(f => { f.loading = 'eager'; f.src = f.src; })")
            time.sleep(4.0)                                          # five PDF viewers paint
            shoot(chrome, "cvs")

            chrome.js("location.hash = '#/research'")
            chrome.wait_for_selector(".report h1")
            check(chrome.js("document.querySelectorAll('.report table tr').length") == 4, "the report's table is not rendered")
            check(chrome.js("document.querySelectorAll('.report li').length") >= 8, "the report's lists are not rendered")
            check(chrome.js("typeof window.__pwned") == "undefined", "a <script> inside a report was executed")
            check(chrome.js("document.querySelectorAll('.report script, .report a:not([href^=\"http\"])').length") == 0,
                  "a report produced a script element or a link that is not http(s)")
            check("<script>window.__pwned = 1</script>" in chrome.js("document.querySelector('.report').innerText"),
                  "the report's raw HTML is not shown as text")
            shoot(chrome, "research")

            chrome.js("location.hash = '#/settings'")
            chrome.wait_for_selector(".settings .rcard")
            chrome.wait_for_selector(".health .hp")
            shoot(chrome, "settings")
            # T59 / T60: the daily budget with today's counter, and the owner's switch for new names
            used = chrome.js("document.querySelector('#budget b').textContent")
            check(used.isdigit() and int(used) > 0, f"Settings does not show today's AI requests: {used!r}")
            check(chrome.js("document.querySelector('#set-budget').value") == "0", "the budget field does not show the limit of this run (0)")
            check(chrome.js("document.querySelector('#set-strict').checked") is False, "strict names is not off by default")
            chrome.click("#set-strict")
            chrome.wait_for("document.querySelector('#factcheck .note b').textContent === 'On.'", "the strict switch")
            check(server.get("/api/settings")["strict_names"] is True, "the strict switch was not saved")
            chrome.click("#set-strict")
            chrome.wait_for("document.querySelector('#factcheck .note b').textContent.startsWith('Off')", "the strict switch off again")
            chrome.fill("#set-budget", "40")
            chrome.click("#save-budget")
            chrome.wait_for("document.querySelector('#n-ai').textContent.includes('/ 40 today')", "the sidebar counter")
            check(server.get("/api/settings")["ai_daily_budget"] == 40, "the budget was not saved")
            chrome.js("document.querySelector('#budget').scrollIntoView({block: 'start'})")
            shoot(chrome, "settings-budget")
            # at the limit: Today says so, the sidebar counter turns amber, the CV tab says where to raise it
            spent = server.get("/api/meta")["ai_budget"]["used"]
            server.call("PUT", "/api/settings", {"ai_daily_budget": min(500, spent)})
            chrome.js("location.hash = '#/home'")
            chrome.js("location.reload()")
            chrome.wait_for("[...document.querySelectorAll('.today .tnote')].some(n => n.innerText.includes('AI budget is used up'))",
                            "Today's line about the used-up budget")              # the page before the reload has other notes
            check(chrome.js("document.querySelector('#n-ai').classList.contains('full')"), "the sidebar counter is not marked full")
            chrome.js("document.querySelector('.today').scrollIntoView()")
            shoot(chrome, "home-budget")
            chrome.js(f"location.hash = '#/lead/{free[1]['id']}/prep'")
            chrome.wait_for_selector("#prep-run")
            chrome.click("#prep-run")
            chrome.wait_for_selector(".errbox")
            refused = chrome.js("document.querySelector('.errbox').innerText")
            check("AI requests today" in refused and "Nothing was sent" in refused, f"the refusal at the limit: {refused!r}")
            shoot(chrome, "budget-reached")
            server.call("PUT", "/api/settings", {"ai_daily_budget": 0})

            # ---- iteration 7 -------------------------------------------------------------------------------
            # T66 (a): the prep sheet says what its talking points state beyond the Bank
            claimed = free[1]["id"]
            server.call("PUT", f"/api/leads/{claimed}/posting",
                        {"text": "Working Student Support Automation, 20 h per week. We build AI agents with Python. [fake:claim]"})
            server.wait_for("the analysis of the new posting", lambda: not server.get(f"/api/leads/{claimed}")["auto_analysis"]["pending"])
            chrome.js(f"location.hash = '#/lead/{claimed}/prep'")
            chrome.js("location.reload()")
            chrome.wait_for_selector("#prep-run")
            chrome.click("#prep-run")
            chrome.wait_for_selector(".prepq .note.amber b", timeout=60)
            unverified = chrome.js("[...document.querySelectorAll('.prepq')].map(q => [...q.querySelectorAll('.note.amber b')].map(b => b.textContent))")
            check(unverified[0] == ["73%", "4000"] and not any(unverified[1:]), f"the prep sheet's “Not in your bullet bank” line: {unverified}")
            shoot(chrome, "prep-unverified")

            # T66 (b): a shortlist queue that paused because today's AI budget ran out — Today and Saved say so
            server.call("PUT", "/api/settings", {"auto_analyse": False})
            fresh = [l for l in server.get("/api/leads")["leads"] if not l["saved"] and not l["hidden"] and l["application_status"] is None
                     and l["cv_versions"] == 0 and l["scopes"] and not l["gone"]][:2]
            check(len(fresh) >= 1, "an untouched lead is needed for the queue that pauses at the budget")
            for l in fresh:
                server.call("PATCH", f"/api/leads/{l['id']}", {"saved": True})
            picked = server.get("/api/pack-queue?n=5")["candidates"]
            check(len(picked) >= 1, "no saved job is waiting for its documents")
            used = server.get("/api/meta")["ai_budget"]["used"]
            server.call("PUT", "/api/settings", {"ai_daily_budget": min(500, used + (3 if len(picked) > 1 else 1))})   # one pack, or one CV
            server.call("POST", "/api/pack-queue", {"n": len(picked)}, expect=202)
            paused = server.wait_for("the queue to pause at the budget", lambda: (
                lambda q: q if q["status"] == "paused" else None)(server.get("/api/pack-queue")["queue"]), timeout=180)
            states = [i["status"] for i in paused["items"]]
            check(paused["paused_for"] == "budget" and "failed" not in states and "queued" in states, f"not paused for the budget: {paused['paused_for']} {states}")
            chrome.js("location.hash = '#/home'")
            chrome.js("location.reload()")
            chrome.wait_for("[...document.querySelectorAll('.today .tnote')].some(n => n.innerText.includes('waiting — today'))",
                            "Today's line about the queue that waits for the budget")
            chrome.js("document.querySelector('.today').scrollIntoView()")
            shoot(chrome, "home-budget-paused")
            chrome.js("location.hash = '#/saved'")
            chrome.wait_for_selector("#shortlist-resume")
            title = chrome.js("document.querySelector('.shortlist .tag').innerText")
            check("ai budget is used up" in title.lower() and "waiting" in title.lower(), f"the Saved panel does not say why it paused: {title!r}")
            chrome.js("window.scrollTo(0, 0)")
            shoot(chrome, "shortlist-budget-paused")
            server.call("PUT", "/api/settings", {"ai_daily_budget": 0})
            server.call("POST", "/api/pack-queue/resume", {}, expect=202)
            server.wait_for("the queue to finish once the limit is raised", lambda: (
                lambda q: q if q["status"] == "done" else None)(server.get("/api/pack-queue")["queue"]), timeout=240)
            server.call("PUT", "/api/settings", {"auto_analyse": True})

            # T63: the language is said before anything is generated — the posting's, a comment's, the Settings default
            german = fresh[0]["id"]
            server.call("PUT", f"/api/leads/{german}/posting", {"text": (
                "Werkstudent Datenqualität (w/m/d)\nDu unterstützt unser Team bei der Sicherstellung der Datenqualität und "
                "arbeitest eng mit den Fachbereichen zusammen. Wir bieten flexible Arbeitszeiten und die Möglichkeit, mobil zu "
                "arbeiten. Sehr gute Deutschkenntnisse sind für diese Stelle erforderlich. Wir freuen uns auf deine Bewerbung.\n"
                "20 Stunden pro Woche. Python, SQL.")})
            server.wait_for("the analysis of the German posting", lambda: not server.get(f"/api/leads/{german}")["auto_analysis"]["pending"])
            chrome.js(f"location.hash = '#/lead/{german}/cv'")
            chrome.js("location.reload()")
            chrome.wait_for_selector("#cv-lang-line")
            line = chrome.js("document.querySelector('#cv-lang-line').innerText")
            check(line.endswith(": German — the posting is German") and line.startswith(("Language", "A new CV")), f"the language line of the CV tab: {line!r}")
            chrome.click('[data-lang="en"]')
            chrome.wait_for("document.querySelector('#cv-lang-line').innerText.endsWith(': English — you chose it')", "the line after the EN button")
            chrome.click('[data-lang="auto"]')
            chrome.fill("#cv-comment", "English CV please, the team works in English")
            chrome.wait_for("document.querySelector('#cv-lang-line').innerText.endsWith(': English — your comment asks for it')",
                            "the line after a comment that asks for English")
            chrome.fill("#cv-comment", "")
            chrome.wait_for("document.querySelector('#cv-lang-line').innerText.endsWith(': German — the posting is German')", "the line without the comment")
            chrome.js("document.querySelector('#cv-comment').scrollIntoView({block: 'center'})")
            shoot(chrome, "cv-language")
            chrome.js(f"location.hash = '#/lead/{german}/letter'")
            chrome.wait_for_selector("#letter-lang-line")
            cv_language = server.get(f"/api/leads/{german}")["versions"][-1]["language"]
            check(cv_language == "de", f"the CV the queue made from the German job title is {cv_language!r}")     # no posting then: the title decided
            notes = chrome.js("[...document.querySelectorAll('#letter-lang-line, #letter-lang-line + .note.amber')].map(p => p.innerText)")
            check(notes == ["Language: German — like your CV for this job"], f"the letter tab's language line (T70: the letter follows the CV): {notes}")
            chrome.click('[data-letter-lang="en"]')                    # the other language than the CV: the tab says so before a request is spent
            chrome.wait_for_selector("#letter-lang-line + .note.amber")
            notes = chrome.js("[...document.querySelectorAll('#letter-lang-line, #letter-lang-line + .note.amber')].map(p => p.innerText)")
            check(notes[0] == "Language: English — you chose it" and "for this job is German" in notes[1], f"the warning about two languages: {notes}")
            shoot(chrome, "letter-language")
            # T69: a German letter as the page that is uploaded — umlauts, ß, the German date and subject line
            server.call("PUT", f"/api/leads/{german}/cover-letter", {"text": (
                "Sehr geehrte Damen und Herren,\n\n"
                "mit großem Interesse bewerbe ich mich als Werkstudent im Bereich Datenqualität. Die Verbindung aus sauberen Daten und "
                "Automatisierung beschäftigt mich seit meiner Bachelorarbeit, in der ich Werkzeuge zur Datenvalidierung verglichen habe.\n\n"
                "Bei Acme Motors habe ich KI-Agenten mit Claude Code gebaut, die wiederkehrende Abläufe im Support übernehmen und den "
                "manuellen Aufwand um 50 % gesenkt haben. Bei der Initech GmbH habe ich ein Odoo-Modul von der Idee bis zum Einsatz "
                "entwickelt – „Qualität“ hieß dort: 90 % weniger Dateneingabe von Hand, geprüft im täglichen Betrieb.\n\n"
                "Ich studiere Informatik im Master, spreche fließend Deutsch und kann 20 Stunden pro Woche arbeiten. Über ein Gespräch "
                "freue ich mich; gern erläutere ich Ihnen dort, wie ich an neue Aufgaben herangehe.\n\n"
                "Mit freundlichen Grüßen\nAlex Example")})
            server.call("PUT", f"/api/leads/{german}/cover-letter/recipient", {"text": "Adatum SE\nPersonalabteilung\nKönigstraße 5\n70173 Stuttgart"})
            made = server.call("POST", f"/api/leads/{german}/cover-letter/pdf", {})["cover_letter"]["pdf"]
            check(made["one_page"] and made["ats"]["ok"] and "_Anschreiben_" in made["filename"], f"the German letter PDF: {made}")
            status, _, raw = server.request("GET", f"/api/leads/{german}/cover-letter/pdf")
            check(status == 200, f"the German letter PDF answered {status}")
            page_png(raw, "letter-page-de")
            step(f"German letter: {made['filename']}, {made['layout']}, {made['ats']['lines_found']}/{made['ats']['lines_total']} lines read back")
            chrome.js("location.hash = '#/settings'")
            chrome.wait_for_selector("#set-language")
            check(chrome.js("document.querySelector('#set-language').value") == "auto", "the default language is not 'same as the posting'")
            chrome.js("document.querySelector('#language').scrollIntoView({block: 'center'})")
            shoot(chrome, "settings-language")

            chrome.js("location.hash = '#/settings'")
            chrome.js("location.reload()")
            chrome.wait_for_selector(".settings .rcard")
            chrome.wait_for_selector(".health .hp")
            check(chrome.js("document.querySelector('#bookmarklet').getAttribute('href')").startswith("javascript:"), "no bookmarklet in Settings")
            check(chrome.js("document.querySelector('#set-auto').checked") is True, "the automatic-analysis toggle is missing or off")
            chrome.js("(() => { const d = document.querySelector('.variants'); d.open = true; d.scrollIntoView(); })()")
            check(chrome.js("document.querySelectorAll('.health .hp:first-child .vg').length") == 3, "Settings does not list three variant groups")
            shoot(chrome, "settings-variants")
            chrome.js("document.querySelector('#bookmarklet').scrollIntoView({block: 'center'})")
            shoot(chrome, "settings-bookmarklet")

            # T79: the LinkedIn kit — a new view; EN, a focus line, counts against LinkedIn's limits, Copy, the fact check
            chrome.js("location.hash = '#/linkedin'")
            chrome.wait_for_selector("#li-write")
            check(chrome.js("document.querySelector('.nav.on').dataset.v") == "linkedin", "the sidebar does not mark LinkedIn")
            check("No English kit yet" in chrome.js("document.querySelector('.linkedin').innerText"), "the empty LinkedIn view")
            chrome.fill("#li-focus", "business / consulting roles")
            chrome.click('[data-li-cat="business"]')
            chrome.click("#li-write")
            chrome.wait_for_selector("#li-about", timeout=60)
            counts = chrome.js("[...document.querySelectorAll('.li-block .count')].map(c => c.innerText)")
            check(counts[0].endswith("/ 220") and counts[1].endswith("/ 2600") and len(counts) >= 4, f"the counts of the kit: {counts}")
            check("Every number, tool, title and language" in chrome.js("document.querySelector('.linkedin .okbox').innerText"),
                  "a kit made of the Bank's own sentences has findings")
            chrome.click('[data-li-copy="about"]')
            chrome.wait_for("document.querySelector('[data-li-copy=\"about\"]').dataset.copied === '1'", "the copy of the About text")
            chrome.js("getSelection().removeAllRanges(); window.scrollTo(0, 0)")     # headless Chrome has no clipboard: the text was selected instead
            shoot(chrome, "linkedin")
            chrome.fill("#li-focus", "[fake:invent] consulting")
            chrome.click("#li-write")
            chrome.wait_for("document.querySelectorAll('.linkedin .findings li').length >= 3", "the findings of an invented kit", timeout=60)
            invented = chrome.js("document.querySelector('.linkedin').innerText")
            check("300%" not in invented.split("FACT CHECK")[0] and "attribution" in invented and "not an entry of your bullet bank" in invented,
                  "the LinkedIn view shows an invention or lacks its findings")
            chrome.js("document.querySelector('.linkedin .findings').scrollIntoView({block: 'center'})")
            shoot(chrome, "linkedin-findings")
            chrome.click('[data-li-lang="de"]')
            chrome.wait_for("document.querySelector('.linkedin').innerText.includes('No German kit yet')", "the German side of the kit")
            chrome.click('[data-li-lang="en"]')

            chrome.resize(430, 900)                                  # the phone layout must not fall apart
            chrome.js("location.hash = '#/jobs/all'")
            chrome.wait_for_selector(".grid .card")
            chrome.js("window.scrollTo(0, 0)")
            chrome.js("document.querySelector('#toast').classList.remove('show')")
            time.sleep(0.5)
            png = chrome.screenshot(SCREENS / "jobs-narrow.png")
            check(all(abs(a - b) <= TOLERANCE for a, b in zip(png_pixel(png, 3, 3), BACKGROUND)),
                  "jobs-narrow.png: the sidebar did not collapse or the theme is broken")
            check(chrome.js("document.documentElement.scrollWidth <= window.innerWidth + 1"), "the narrow layout scrolls sideways")
            step("jobs-narrow.png  (430 px wide)")
            for name, hash_, selector in (("home-narrow", "#/home", ".today .trow"), ("saved-narrow", "#/saved", ".qrow"),
                                          ("research-narrow", "#/research", ".report h1"),
                                          ("linkedin-narrow", "#/linkedin", "#li-about"),
                                          ("letter-narrow", f"{lead_hash}/letter", "#letter-text"),
                                          ("answers-narrow", f"#/lead/{blue}/answers", ".qa"),
                                          ("cv-narrow", f"#/lead/{blue}/cv", "#cv-pack")):
                chrome.js(f"location.hash = '{hash_}'")
                chrome.wait_for_selector(selector)
                chrome.js("document.querySelector('#toast').classList.remove('show')")
                time.sleep(0.5)
                chrome.screenshot(SCREENS / f"{name}.png")
                check(chrome.js("document.documentElement.scrollWidth <= window.innerWidth + 1"), f"{name}: the page scrolls sideways")
                check(not chrome.console, f"{name}: page errors: {chrome.console[:3]}")
                step(f"{name}.png  (430 px wide)")
        except ChromeError as exc:
            raise Failure(str(exc)) from None

    # T49: a first start — no AI connected, nothing made. Its own server: no provider, an empty home.
    with Server(provider=None) as fresh, Chrome(WIDTH, HEIGHT) as chrome:
        try:
            chrome.goto(fresh.base + "/#/home")
            chrome.wait_for_selector("#setup .setup-steps li")
            steps = chrome.js("[...document.querySelectorAll('#setup .setup-steps li')].map(li => li.dataset.step + ':' + li.className)")
            check(steps == ["ai:next", "cv_repo:done", "first_cv:todo"], f"first-run card without an AI: {steps}")
            buttons = chrome.js("[...document.querySelectorAll('#setup .btn')].map(b => b.textContent + '|' + b.getAttribute('href') + '|' + b.className)")
            check(buttons[0] == "Connect AI|#/settings|btn pri" and buttons[1].startswith("Make your first CV|#/") and len(buttons) == 2,
                  f"first-run buttons: {buttons}")
            check("23 bullets in your bank" in chrome.js("document.querySelector('#setup [data-step=\"cv_repo\"]').innerText"),
                  "step 2 does not say what was found in the CV repo")
            check(not chrome.console, f"first-run: page errors: {chrome.console[:3]}")
            shoot(chrome, "first-run")
            chrome.click("#setup .btn.pri")
            chrome.wait_for_selector(".settings .rcard")
            # W-10 (T86): Settings does not send the user to Settings, and "connected" is not claimed before a test
            detail = chrome.js("document.querySelector('#ai-detail').innerText")
            check("choose one of the two below" in detail and "open Settings" not in detail, f"Settings without an AI: {detail!r}")
            chrome.click('.rcard input[value="claude_cli"]')
            chrome.wait_for("document.querySelector('.rcard.on input[value=\"claude_cli\"]')", "the subscription chosen")
            badge = chrome.js("document.querySelector('#ai-badge').textContent")
            check(badge in ("chosen — not tested yet", "not connected"), f"the badge right after choosing the subscription (no test yet): {badge!r}")
            chrome.js("document.querySelector('#toast').classList.remove('show')")
            shoot(chrome, "settings-not-tested")
            chrome.resize(430, 900)
            chrome.js("location.hash = '#/home'")
            chrome.wait_for_selector("#setup .setup-steps li")
            time.sleep(0.5)
            chrome.screenshot(SCREENS / "first-run-narrow.png")
            check(chrome.js("document.documentElement.scrollWidth <= window.innerWidth + 1"), "first-run-narrow: the page scrolls sideways")
            step("first-run-narrow.png  (430 px wide)")
        except ChromeError as exc:
            raise Failure(str(exc)) from None
    first_session()
    print(f"SCREENSHOTS OK → {SCREENS}")


GERMAN_POSTING = ("Werkstudent (m/w/d) Softwareentwicklung\n\nIhre Aufgaben: Sie unterstützen unser Team bei der Entwicklung "
                  "von internen Werkzeugen mit Python und SQL und arbeiten mit den Fachbereichen zusammen. Wir bieten eine "
                  "Arbeitszeit von bis zu 20 Stunden pro Woche und eine Vergütung von 16 EUR pro Stunde.\n"
                  "Ihr Profil: Sie sind eingeschrieben und haben erste Erfahrung mit Docker. Sehr gute Deutschkenntnisse.")


def first_session() -> None:
    """Iteration 10: the user guide's path as a first-time user walks it (docs/UX_WALKTHROUGH.md) — its own server,
    so nothing an earlier step made is in the way. Each check is a finding of the walkthrough that must stay fixed."""
    with Server(git=True, budget=None) as server, Chrome(WIDTH, HEIGHT) as chrome:      # the app's default budget of 40
        try:
            leads = server.get("/api/leads")["leads"]
            job = next(l for l in leads if l["company"] == "Contoso Energy")          # a German title, only a LinkedIn link
            # W-04 (T84): the first day — Today has something to triage, and "Seen" is on the page
            chrome.goto(server.base + "/#/home")
            chrome.wait_for_selector('[data-today="start"] .trow')
            rows = chrome.js("document.querySelectorAll('[data-today=\"start\"] .trow').length")
            head = chrome.js("document.querySelector('#today .today-head h2').innerText")
            # (T123: an application of the demo data that waits a week for a reply is "1 thing to do" — the start list stays)
            check(1 <= rows <= 8 and ("your first day" in head or "to do" in head), f"Today on the first day: {rows} rows, head {head!r}")
            check(chrome.js("!!document.querySelector('[data-today=\"start\"] #today-seen')"), "no 'Seen — clear the list' on the first day's list")
            chrome.js("document.querySelector('#today').scrollIntoView()")
            shoot(chrome, "session-today-start")

            # W-03 (T83): "Make CV" starts where the work starts — the posting
            chrome.js("location.hash = '#/jobs/all'")
            chrome.wait_for_selector(f'.card[data-lead="{job["id"]}"] a.btn.pri')
            chrome.click(f'.card[data-lead="{job["id"]}"] a.btn.pri')
            chrome.wait_for("location.hash.endsWith('/posting') && !!document.querySelector('#posting-text')", "Make CV → the Posting tab")
            check(not chrome.js("!!document.querySelector('#posting-next')"), "'Next: make the CV' is offered before a posting is stored")
            chrome.click('.tabs a[href$="/cv"]')
            chrome.wait_for_selector("#cv-lang-line")
            line = chrome.js("document.querySelector('#cv-lang-line').innerText")
            check("job title is German" in line, f"before a posting the language line should speak of the title: {line!r}")

            # W-02 (T82): no posting and only a LinkedIn link — the note says so, and Apply pack asks before it spends anything
            note = chrome.js("document.querySelector('#cv-no-posting').innerText")
            check("LinkedIn is never read by the app" in note and "tries to read" not in note, f"the no-posting note for a LinkedIn job: {note!r}")
            chrome.click("#cv-pack")
            chrome.wait_for_selector(".modal [data-m='extra']")
            asked = chrome.js("document.querySelector('.modal').innerText")
            check("only the title" in asked and "up to three AI requests" in asked, f"the question before a title-only pack: {asked!r}")
            shoot(chrome, "no-posting-ask", overlay=True)
            check(server.get("/api/meta")["ai_budget"]["used"] == 0, "a request was spent before the question was answered")
            chrome.click('.modal [data-m="ok"]')                      # "Paste the posting"
            chrome.wait_for("location.hash.endsWith('/posting') && !!document.querySelector('#posting-text')", "the Posting tab after 'Paste the posting'")
            check(server.get("/api/meta")["ai_budget"]["used"] == 0, "'Paste the posting' spent a request")

            # W-01 (T81): a posting saved on one tab is known on the next — no reload
            chrome.fill("#posting-text", GERMAN_POSTING)
            chrome.click("#posting-save")
            chrome.wait_for_selector("#ws-banner")
            chrome.wait_for("document.querySelector('#posting-next')?.textContent === 'Next: make the CV →'", "the next step after Save posting")
            check("pri" not in chrome.js("document.querySelector('#posting-save').className"), "Save posting is still the primary button after saving")
            shoot(chrome, "session-posting-next")
            chrome.click("#posting-next")
            chrome.wait_for("document.querySelector('#cv-lang-line')?.innerText.includes('the posting is German')",
                            "the CV tab's language line after the posting was saved (it said 'no posting text')")
            chrome.click("#cv-generate")
            chrome.wait_for_selector("iframe.pdf", timeout=180)
            used = server.get("/api/meta")["ai_budget"]
            chrome.wait_for(f"document.querySelector('#cv-ai-line').innerText.includes('{used['used']} of {used['limit']} AI requests')",
                            "the AI counter of the Make CV box after a run (it lagged behind the sidebar)")
            chrome.click(".vacts [data-save]")
            chrome.wait_for_selector("#cv-applied")
            # W-09 (T83): saved — what comes next is said above the Make CV box, not only at the end of the column
            strip = chrome.js("document.querySelector('#cv-next').innerText")
            check("is saved" in strip and "Next: cover letter →" in strip and "Commit & push…" in strip, f"the strip after Save to applications: {strip!r}")
            chrome.js("document.querySelector('#drawer').scrollTop = 0")
            time.sleep(1.5)
            shoot(chrome, "session-saved-next")
            chrome.click('#cv-next a[href$="/letter"]')
            chrome.wait_for_selector("#letter-write")
            later = chrome.js("document.querySelector('#letter-pdf-later')?.innerText || ''")                     # W-08
            check("Make PDF" in later and "after the text" in later, f"the empty letter tab does not say when the PDF comes: {later!r}")
            chrome.click("#letter-write")
            chrome.wait_for("document.querySelector('#letter-text')?.value.length > 80", "the letter", timeout=60)
            chrome.click('.tabs a[href$="/activity"]')
            chrome.wait_for("[...document.querySelectorAll('#checklist li.done .what')].some(e => e.textContent.includes('Cover letter written'))",
                            "the checklist's 'Cover letter written' after the letter was written on the other tab")
            shoot(chrome, "session-checklist")
            # W-07 (T83): the checklist's Commit & push shows the files itself
            chrome.click("#act-publish")
            chrome.wait_for_selector(".modal .files li")
            check(chrome.js("location.hash").endswith("/activity"), "Commit & push on the checklist left the Activity tab")
            where = chrome.js("document.querySelector('#pub-remote')?.textContent")                # W-06 (T85)
            check(where == str(server.remote), f"the Commit & push dialog does not name the repository it pushes to: {where!r}")
            shoot(chrome, "session-publish-remote", overlay=True)
            chrome.click('.modal [data-m="ok"]')
            chrome.wait_for("[...document.querySelectorAll('#checklist li.done .what')].some(e => e.textContent.includes('Published'))",
                            "the checklist's 'Published' after the push")

            # W-05, W-06 (T85): "Sync" is in the sidebar under that name, and says which repository
            label = chrome.js("document.querySelector('#sync-status').textContent")
            check(label.startswith("Sync · ") and label.endswith(" new"), f"the sidebar's sync button: {label!r}")
            check(chrome.js("document.querySelector('#sync-status').getClientRects().length") == 1, f"the sync label wraps: {label!r}")
            chrome.click("#sync-open")
            chrome.wait_for_selector("#sync-remote")
            check(str(server.remote) in chrome.js("document.querySelector('#sync-remote').innerText"), "the Sync dialog does not name the repository")
            shoot(chrome, "session-sync-remote", overlay=True)
            chrome.click('.modal [data-m="ok"]')
            # W-11 (T86): the one request the app makes by itself is announced where it is caused
            other = next(l for l in leads if l["company"] == "Litware")
            server.call("PATCH", f"/api/leads/{other['id']}", {"saved": True})
            chrome.goto(server.base + f"/?fresh=2#/lead/{other['id']}/posting")
            chrome.wait_for_selector("#posting-auto")
            check("one AI request" in chrome.js("document.querySelector('#posting-auto').innerText"), "the Posting tab of a saved job does not announce the fit analysis")
            shoot(chrome, "session-posting-auto")

            chrome.js("location.hash = '#/settings'")
            chrome.wait_for_selector("#set-remote")
            check(chrome.js("document.querySelector('#ai-badge').textContent") == "connected", "the fake provider of this run is not shown as connected")
            note = chrome.js("document.querySelector('#set-remote').innerText")
            check(str(server.remote) in note and "git remote set-url origin" in note and "Overleaf" in note, f"Settings → CV repo on the remote: {note!r}")
        except ChromeError as exc:
            raise Failure(str(exc)) from None


TOKEN = "olp_ScreensTokenScreensTokenScreens1234"


def upload(chrome: Chrome, selector: str, path: Path) -> None:
    """Choose a file in an <input type=file> the way a user does (the browser fires `change`)."""
    root = chrome.call("DOM.getDocument")["root"]["nodeId"]
    node = chrome.call("DOM.querySelector", nodeId=root, selector=selector)["nodeId"]
    chrome.call("DOM.setFileInputFiles", nodeId=node, files=[str(path)])


def connect_wizard() -> None:
    """Iteration 11: a new install — the wizard as a first-time user walks it. Overleaf is a bare repository in the
    temp dir holding a moderncv CV; then a Word document through the (fake) AI, with an invented item to review."""
    import zipfile
    with Server(fresh=True) as server, Chrome(WIDTH, HEIGHT) as chrome:
        try:
            chrome.goto(server.base + "/")
            chrome.wait_for("location.hash === '#/connect' && !!document.querySelector('.wsource')", "a new install opens the wizard")
            check(chrome.js("document.querySelector('.wsource.on b').textContent") == "Overleaf", "Overleaf is not the default source")
            shoot(chrome, "connect-1-choose")

            chrome.click("#w-next")
            chrome.wait_for_selector("#w-token")
            check(chrome.js("document.querySelector('#w-token').type") == "password", "the token field shows the token")
            chrome.fill("#w-address", "https://git.overleaf.com/64f0c2a9b1d3e45f67a8b9c0")
            chrome.click("#w-connect")                                # no token: the server says what is missing, nothing is saved
            chrome.wait_for_selector("#w-failure")
            check("Git authentication token" in chrome.js("document.querySelector('#w-failure').innerText"), "connecting without a token is not explained")
            chrome.fill("#w-address", f"git clone {server.overleaf}")
            chrome.fill("#w-token", TOKEN)
            chrome.click("#w-check")
            chrome.wait_for_selector("#w-checked")
            said = chrome.js("document.querySelector('#w-checked').innerText")
            check("Reachable" in said and "master" in said, f"Test the connection: {said!r}")
            check(server.get("/api/workspace")["configured"] is False, "a test of the connection saved something")
            chrome.fill("#w-token", TOKEN)                            # the page was drawn again: the field is empty, as it should be
            shoot(chrome, "connect-2-connect")

            chrome.click("#w-connect")
            chrome.wait_for_selector("#w-import")
            page = chrome.js("document.querySelector('.wbody').innerText")
            check("olp_…1234" in page and TOKEN not in chrome.js("document.documentElement.outerHTML"), "the token is on the page, or its hint is not")
            check("main.tex" in page and "no bullet bank yet" in page, f"the check step: {page[:300]!r}")
            shoot(chrome, "connect-3-check")

            chrome.click("#w-import")
            chrome.click("#w-read")
            chrome.wait_for_selector("#w-propose")
            read = chrome.js("document.querySelector('.wbody').innerText")
            check("LaTeX · moderncv" in read and "no AI request is needed" in read, f"what was read: {read[:300]!r}")
            chrome.js("document.querySelector('.wsource-text').open = true")
            shoot(chrome, "connect-4-read")

            chrome.click("#w-propose")
            chrome.wait_for_selector("#w-edit")
            check("nothing added" in chrome.js("document.querySelector('#w-findings').innerText"), "the outline of the fixture has findings")
            shoot(chrome, "connect-5-review")
            bullets = '[data-p="sections.0.entries.0.bullets"]'
            before = chrome.js(f"document.querySelector('{bullets}').value")
            chrome.fill(bullets, before + "\nLed a team of 40 engineers in Rust.")
            chrome.click("#w-write")                                  # the server refuses; the finding is shown
            chrome.wait_for("document.querySelector('#w-findings mark')", "the added words are marked")
            marks = chrome.js("[...document.querySelectorAll('#w-findings mark')].map(m => m.textContent).join(' ')")
            check(marks == "Led team 40 Rust", f"marked words: {marks!r}")
            check(chrome.js(f"document.querySelector('{bullets}').classList.contains('flag')"), "the field with the added words is not marked")
            check(not any((server.tmp / "data" / "workspace").glob("*/master_cv.tex")), "a bank with an added fact was written")
            chrome.js("window.scrollTo(0, 0)")
            shoot(chrome, "connect-5-review-added")
            chrome.fill(bullets, before)
            chrome.click("#w-recheck")
            chrome.wait_for("!document.querySelector('#w-findings mark') && !document.querySelector('#w-recheck[disabled]')", "the finding is gone after the edit")
            chrome.click("#w-write")
            chrome.wait_for_selector("#w-publish")
            chrome.click("#w-publish")
            chrome.wait_for_selector("#w-pushed")
            names = server.run_git(server.overleaf, "ls-tree", "-r", "--name-only", "master").split()
            check("master_cv.tex" in names and "application_cvs/hybrid/base_cv.tex" in names, f"the Overleaf project after the push: {names}")
            shoot(chrome, "connect-6-written")

            chrome.click("#w-done")
            chrome.wait_for_selector("#setup")
            setup = chrome.js("document.querySelector('#setup').innerText")
            check("Check your CV repo" in setup and "6 bullets in your bank" in setup, f"Home after the import: {setup[:300]!r}")
            shoot(chrome, "connect-7-home")
            chrome.js("location.hash = '#/settings'")
            chrome.wait_for_selector("#set-source")
            source = chrome.js("document.querySelector('#set-source').innerText")
            check("Overleaf" in source and "olp_…1234" in source and "Change source" in source, f"Settings → CV workspace: {source!r}")
            chrome.js("document.querySelector('#set-source').scrollIntoView({block: 'center'})")
            shoot(chrome, "connect-8-settings")
        except ChromeError as exc:
            raise Failure(str(exc)) from None

    # a second new install: a folder on this Mac and a Word document — the AI (fake) sorts it and adds something
    with Server(fresh=True) as server, Chrome(WIDTH, HEIGHT) as chrome:
        try:
            folder = server.tmp / "my-cv"
            folder.mkdir()
            docx = server.tmp / "Lebenslauf.docx"
            paragraphs = ["Lena Fischer", "lena@fischer.example", "## Profile", "Marketing manager with six years in B2B software.",
                          "## Experience", "Marketing Manager\t2020 – 2024\tProseware GmbH\tBerlin",
                          "- Grew newsletter subscribers from 4,000 to 19,000.", "- Ran 12 webinars a year with HubSpot.",
                          "## Skills", "Tools: SEO, Google Analytics, HubSpot", "[fake:invent]"]
            w = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
            body = "".join("<w:p><w:r>" + "<w:tab/>".join(f"<w:t>{part}</w:t>" for part in p.split("\t")) + "</w:r></w:p>" for p in paragraphs)
            with zipfile.ZipFile(docx, "w") as z:
                z.writestr("word/document.xml", f'<?xml version="1.0"?><w:document {w}><w:body>{body}</w:body></w:document>')
            chrome.goto(server.base + "/#/connect")
            chrome.click('.wsource[data-kind="local"]')
            chrome.click("#w-next")
            chrome.fill("#w-address", str(folder))
            chrome.click("#w-connect")
            chrome.click("#w-import")
            chrome.wait_for_selector("#w-upload")
            upload(chrome, "#w-upload", docx)
            chrome.wait_for_selector("#w-propose")
            read = chrome.js("document.querySelector('.wbody').innerText")
            check("Word document" in read and "one request" in read, f"an uploaded .docx: {read[:300]!r}")
            chrome.click("#w-propose")
            chrome.wait_for_selector("#w-findings mark")
            found = chrome.js("document.querySelector('#w-findings').innerText")
            check("Rust" in found and "300" in found and "say something your CV does not" in found, f"what the AI added: {found[:400]!r}")
            check(server.get("/api/meta")["ai_budget"]["used"] == 1, "the import of a .docx is not one AI request")
            shoot(chrome, "connect-9-docx-added")
        except ChromeError as exc:
            raise Failure(str(exc)) from None


THESIS = "Emphasize my bachelor's thesis work on data quality assessment tools."
ASK_LINKS = ("Change the link of LinkedIn to linkedin only and apply the same for GitHub and leave the href, when the user "
             "hovers over them he still can click the link. feel free to search and put the best suitable project for the position.")
ASK_RENAME = ("in this case, you could remove ai projects and leave them only as projects and you can add that i have exteneded "
              "the rein bechmark of the data cleaning tool and built and end to end pipeline of data quality and manegement tool "
              "to test the data cleaning on machine learning algorithms downstream")


def comment_requests() -> None:
    """Iteration 12 (T99–T106): the owner's Siemens session in the browser — the yellow "not done" box with its
    buttons, what the app changed itself, the fact of the comment with "Add to bank" (edit → diff → written), the
    layout panel (no AI), why a CV is German, and the default layout in Settings. Pictures: `requests-*.png`."""
    SCREENS.mkdir(parents=True, exist_ok=True)
    with Server(git=True) as server, Chrome(WIDTH, HEIGHT) as chrome:
        try:
            lead = next(l for l in server.get("/api/leads")["leads"] if l["company"] == "Northwind AG")
            server.call("PUT", f"/api/leads/{lead['id']}/posting", {"text": "Working Student Data Quality Management. You support our team in data quality, "
                        "data management and reporting with Python and SQL. You are enrolled at a university and work up to 20 hours per week."})
            v1 = server.make_cv(lead["id"], comment=THESIS, language="en")
            chrome.goto(server.base + f"/#/lead/{lead['id']}/cv")
            chrome.wait_for_selector("iframe.pdf")
            check("Language of this CV: English" in chrome.js("document.querySelector('#cv-why-language').innerText"), "an English CV does not say why it is English")
            check(not chrome.js("!!document.querySelector('#cv-not-done')"), "a CV whose comment was done has a 'not done' box")

            # run 3: link texts (done by the app) and a search (not possible) — said on top, with a button
            chrome.fill("#cv-feedback", ASK_LINKS)
            chrome.click("#cv-regenerate")
            chrome.wait_for("document.querySelector('.vbar .f.on')?.textContent === 'v2' && !!document.querySelector('#cv-not-done')", "v2 with its 'not done' box", timeout=180)
            box = chrome.js("document.querySelector('#cv-not-done').innerText")
            check("1 thing you asked for was not done" in box and "search" in box and "Why:" in box and "What you can do:" in box and "Projects for this job…" in box,
                  f"the 'not done' box: {box!r}")
            done = chrome.js("document.querySelector('#cv-applied-layout').innerText")
            check("LinkedIn link reads “LinkedIn”" in done and "still opens https://www.linkedin.com/in/alex-example" in done and "GitHub" in done,
                  f"what the app changed: {done!r}")
            colour = chrome.js("getComputedStyle(document.querySelector('#cv-not-done')).borderTopColor")
            check(colour.startswith("rgba(255, 210, 74"), f"the 'not done' box is not yellow: {colour}")
            check(chrome.js("document.querySelector('#cv-not-done').getBoundingClientRect().top < document.querySelector('.rationale').getBoundingClientRect().top"),
                  "the 'not done' box is not above the rationale")
            chrome.js("document.querySelector('#cv-result').scrollIntoView({block: 'start'})")
            time.sleep(1.5)
            shoot(chrome, "requests-not-done")

            # run 4: rename + a new fact — nothing left undone; the fact is in the CV and offered for the bank
            chrome.fill("#cv-feedback", ASK_RENAME)
            tick(chrome, "cv-feedback-ticks", "exteneded")           # T135: the fact of this feedback, ticked "I did this"
            chrome.js("document.querySelector('#cv-feedback').scrollIntoView({block: 'center'})")
            shoot(chrome, "i16-feedback-ticked")
            chrome.click("#cv-regenerate")
            chrome.wait_for("document.querySelector('.vbar .f.on')?.textContent === 'v3' && !!document.querySelector('#cv-proposed')", "v3 with the fact of the comment", timeout=180)
            check(not chrome.js("!!document.querySelector('#cv-not-done')"), "run 4 was doable, yet something is 'not done'")
            fact = chrome.js("document.querySelector('#cv-proposed').innerText")
            check("New from your comment" in fact and "end to end pipeline" in fact and "used in this CV" in fact and "Add to bank…" in fact, f"the proposed bullet: {fact!r}")
            done = chrome.js("document.querySelector('#cv-applied-layout').innerText")
            check("“AI Projects” is titled “Projects”; its entries are unchanged" in done, f"the rename: {done!r}")
            marks = chrome.js("[...document.querySelectorAll('.review .fromc')].map(e => e.textContent)")
            check(marks == ["from your comment"], f"'from your comment' in What changed: {marks}")
            chrome.js("document.querySelector('#cv-result').scrollIntoView({block: 'start'})")
            time.sleep(1.5)
            shoot(chrome, "requests-proposed")
            v3 = server.get(f"/api/leads/{lead['id']}")["versions"][-1]
            page_png(server.request("GET", f"/api/cv-versions/{v3['id']}/pdf")[2], "requests-cv-page")

            # Add to bank: read and edit → the diff → only then written
            bank_file = server.cv_repo / "master_cv.tex"
            before = bank_file.read_bytes()
            chrome.click('[data-bank-proposed="0"]')
            chrome.wait_for_selector(".modal #bank-text")
            check("end to end pipeline" in chrome.js("document.querySelector('#bank-text').value"), "the dialog does not start with the proposed bullet")
            check("B.Sc. Computer Science" in chrome.js("document.querySelector('#bank-entry').selectedOptions[0].textContent"), "the entry is not preselected")
            chrome.fill("#bank-text", "Extended the **REIN** benchmark and built an end-to-end data quality pipeline to test data cleaning on downstream ML algorithms.")
            shoot(chrome, "requests-bank-edit", overlay=True)
            chrome.click('.modal [data-m="ok"]')
            chrome.wait_for_selector(".modal #bank-diff .dadd")
            diff = chrome.js("document.querySelector('#bank-diff .dadd').innerText")
            check(diff.startswith("+\\item Extended the \\textbf{REIN} benchmark"), f"the diff: {diff!r}")
            check(bank_file.read_bytes() == before, "the bank was written before the user confirmed")
            shoot(chrome, "requests-bank-diff", overlay=True)
            chrome.click('.modal [data-m="ok"]')
            chrome.wait_for("document.querySelector('#toast').textContent.startsWith('Added to your bullet bank')", "the bank was written")
            check(bank_file.read_text().count("\\item Extended the \\textbf{REIN} benchmark") == 1, "the bullet is not in master_cv.tex")
            check(server.get("/api/git/status")["files"] == ["master_cv.tex"], "Commit & push does not offer the changed bank")

            # the layout of one CV, by hand: no AI request
            used = server.get("/api/meta")["ai_budget"]["used"]
            chrome.click("#cv-layout summary")
            chrome.wait_for_selector('#cv-layout [data-layout="section"][data-key="Technical Skills"]')
            fields = chrome.js("[...document.querySelectorAll('#cv-layout [data-layout]')].map(e => e.dataset.key + '=' + e.value)")
            check("linkedin=LinkedIn" in fields and "AI Projects=Projects" in fields and "Education=Education" in fields, f"the layout fields: {fields}")
            chrome.fill('#cv-layout [data-layout="section"][data-key="Technical Skills"]', "Skills")
            chrome.js("document.querySelector('#cv-layout').scrollIntoView({block: 'start'})")
            shoot(chrome, "requests-layout-panel")
            chrome.click("#cv-layout-apply")
            chrome.wait_for("document.querySelector('.vbar .f.on')?.textContent === 'v4'", "v4 after the layout change", timeout=120)
            check(server.get("/api/meta")["ai_budget"]["used"] == used, "the layout change cost an AI request")
            v4 = server.get(f"/api/leads/{lead['id']}")["versions"][-1]
            tex = server.request("GET", f"/api/cv-versions/{v4['id']}/tex")[2].decode()
            check("\\begin{rSection}{Skills}" in tex and "\\begin{rSection}{Projects}" in tex and "{LinkedIn}" in tex, "v4 does not have the layout")
            chrome.wait_for("document.querySelector('#cv-result').innerText.includes('Layout changed by you')", "the note of a layout version")

            # why German — and the way out
            other = next(l for l in server.get("/api/leads")["leads"] if l["company"] == "Contoso Energy")
            server.call("PUT", f"/api/leads/{other['id']}/posting", {"text": GERMAN_POSTING})
            server.make_cv(other["id"])
            chrome.goto(server.base + f"/?fresh=3#/lead/{other['id']}/cv")
            chrome.wait_for_selector("#cv-why-language")
            why = chrome.js("document.querySelector('#cv-why-language').innerText")
            check("Language of this CV: German — the posting is German" in why and "Switch to English" in why, f"why German: {why!r}")
            chrome.js("document.querySelector('#cv-result').scrollIntoView({block: 'start'})")
            time.sleep(1.5)
            shoot(chrome, "requests-language-why")
            chrome.click("#cv-why-language [data-switch-lang]")
            chrome.wait_for("document.querySelector('.vbar .f.on')?.textContent === 'v2' && document.querySelector('#cv-why-language')?.innerText.includes('English — you chose it')",
                            "the English version after 'Switch to English'", timeout=180)

            # the default for every CV
            chrome.js("location.hash = '#/settings'")
            chrome.wait_for_selector("#cv-layout-card")
            chrome.fill('#cv-layout-card [data-default-layout="link"][data-key="linkedin"]', "LinkedIn")
            chrome.fill('#cv-layout-card [data-default-layout="link"][data-key="github"]', "GitHub")
            chrome.fill('#cv-layout-card [data-default-layout="section"][data-key="AI Projects"]', "Projects")
            chrome.click("#set-layout-save")
            chrome.wait_for("document.querySelector('#cv-layout-card').innerText.includes('3 changed')", "the saved default layout")
            check(server.get("/api/settings")["cv_layout"] == {"link_labels": {"linkedin": "LinkedIn", "github": "GitHub"}, "section_titles": {"AI Projects": "Projects"}},
                  "the default layout was not saved")
            chrome.js("document.querySelector('#cv-layout-card').scrollIntoView({block: 'start'})")
            shoot(chrome, "requests-settings-layout")
            chrome.fill('#cv-layout-card [data-default-layout="link"][data-key="github"]', "Best coder in Berlin")
            chrome.click("#set-layout-save")
            chrome.wait_for("document.querySelector('#toast').textContent.includes('may only name the link')", "a link text that says something else is refused")
        except ChromeError as exc:
            raise Failure(str(exc)) from None
    step("comment requests: not-done box, app-made layout, fact → bank (edit, diff, write), layout panel, language reason, Settings default")


V7 = ("change the section name from AI-projects to projects, and add an end to end pipeline to test the data cleaning on "
      "machine learning models. and search for some data quality projects that could fit here and add them.")
PIPELINE = ("built an end-to-end pipeline that tests data cleaning impact on ML models downstream, extending REIN, "
            "Python, scikit-learn")
DQ_POSTING = ("Working Student Data Quality Management (m/f/d). You profile and validate data with Great Expectations and dbt, "
              "schedule checks with Airflow and write SQL. You are enrolled at a university and work up to 20 hours per week.")


def job_projects() -> None:
    """Iteration 13 (T114): run v7 in the browser — from the yellow box into "Projects for this job": ideas (labelled
    as ideas), the user's own project beside its professional version with the added words marked, the diff, the
    write on the click, "Use in this CV" without an AI request, a bullet of a comment moved into a project, and an
    entry from a suggestion that can not be saved. Pictures: `projects-*.png`."""
    SCREENS.mkdir(parents=True, exist_ok=True)
    with Server(git=True) as server, Chrome(WIDTH, HEIGHT) as chrome:
        try:
            lead = next(l for l in server.get("/api/leads")["leads"] if l["company"] == "Northwind AG")
            server.call("PUT", f"/api/leads/{lead['id']}/posting", {"text": DQ_POSTING})
            server.make_cv(lead["id"], comment=V7, stated=["add an end to end pipeline to test the data cleaning on machine learning models."], language="en")
            bank_file = server.cv_repo / "master_cv.tex"
            before = bank_file.read_bytes()

            # T122: the Prep tab — this CV line by line; the bullet of the comment is marked "be ready to explain"
            chrome.goto(server.base + f"/#/lead/{lead['id']}/prep")
            chrome.wait_for_selector("#cvprep-run")
            spent = server.get("/api/meta")["ai_budget"]["used"]
            chrome.click("#cvprep-run")
            chrome.wait_for_selector("#cvprep .prepq.explain", timeout=120)
            sheet = chrome.js("document.querySelector('#cvprep').innerText")
            check(server.get("/api/meta")["ai_budget"]["used"] == spent + 1, "the CV prep did not cost exactly one request")
            check("your cv v1, line by line" in sheet.lower() and "be ready to explain" in sheet and "1 bullet is from a comment" in sheet
                  and sheet.count("Have ready") >= 3, f"the CV prep sheet: {sheet[:600]!r}")
            lines = chrome.js("document.querySelectorAll('#cvprep .prepq').length")
            printed = sum(len(e["bullets"]) for e in server.get(f"/api/cv-versions/{server.get(f'/api/leads/{lead_id}')['versions'][-1]['id']}")["draft"]["entries"]) if (lead_id := lead["id"]) else 0
            check(lines == printed and chrome.js("document.querySelectorAll('#cvprep .prepq.explain').length") == 1, f"{lines} stories for {printed} bullets")
            chrome.js("document.querySelector('#cvprep .prepq.explain').scrollIntoView({block: 'center'})")
            shoot(chrome, "prep-cv-lines")

            chrome.goto(server.base + f"/#/lead/{lead['id']}/cv")
            chrome.wait_for_selector("#cv-not-done [data-projects-open]")
            box = chrome.js("document.querySelector('#cv-not-done').innerText")
            check("search" in box and "Projects for this job" in box, f"the 'not done' box of run v7: {box!r}")
            check(not chrome.js("document.querySelector('#cv-projects').open"), "the panel is open before it was asked for")
            chrome.js("document.querySelector('#cv-result').scrollIntoView({block: 'start'})")
            time.sleep(1.0)
            shoot(chrome, "projects-not-done")

            # 1 · ideas — one request, labelled as ideas
            chrome.click("#cv-not-done [data-projects-open]")
            chrome.wait_for("document.querySelector('#cv-projects').open", "the panel opened from the yellow box")
            used = server.get("/api/meta")["ai_budget"]["used"]
            chrome.click('[data-proj="ideas"]')
            chrome.wait_for("document.querySelectorAll('#proj-ideas .idea').length === 2", "two ideas", timeout=120)
            ideas = chrome.js("document.querySelector('#proj-ideas').innerText")
            check(ideas.count("idea — not on your CV") == 2 and "Why it fits:" in ideas and "Shows:" in ideas and " h" in ideas, f"the ideas: {ideas!r}")
            check(server.get("/api/meta")["ai_budget"]["used"] == used + 1, "ideas did not cost exactly one request")
            check("More ideas — 1 AI request" in chrome.js("document.querySelector('[data-proj=\"ideas\"]').innerText"), "no 'More ideas'")
            check(bank_file.read_bytes() == before, "ideas changed the bank")
            chrome.js("document.querySelector('#cv-projects').scrollIntoView({block: 'start'})")
            shoot(chrome, "projects-ideas")

            # 2 · the user's own project: you said / professional version, the added words marked
            chrome.click('#proj-ideas .idea [data-proj="pick"]')
            chrome.wait_for_selector("#cv-projects .pickline")
            chrome.fill("#proj-said", PIPELINE + " [fake:embellish]")
            tick(chrome, "proj-said-ticks")
            chrome.click('[data-proj="draft"]')
            chrome.wait_for_selector("#proj-drafts .pdraft .notdone", timeout=120)
            card = chrome.js("document.querySelector('#proj-drafts .pdraft').innerText")
            check("you said" in card.lower() and "professional version" in card.lower() and "5 words are not from your text" in card, f"the draft: {card!r}")
            marks = chrome.js("[...document.querySelectorAll('#proj-drafts .pdraft mark')].map(m => m.textContent)")
            check(marks == ["Kubernetes", "40", "datasets", "senior", "researcher"], f"the marked words: {marks}")
            chrome.js("document.querySelector('#proj-drafts').scrollIntoView({block: 'start'})")
            shoot(chrome, "projects-added-words")
            chrome.click('#proj-drafts [data-proj="preview"]')
            chrome.wait_for("document.querySelector('#toast').textContent.includes('says more than you wrote')", "the refusal of the added words")
            check(not chrome.js("!!document.querySelector('.modal')") and bank_file.read_bytes() == before, "added words reached the diff or the bank")

            # the user removes them (and gives the entry a title of their own): every word is theirs
            chrome.fill('#proj-drafts .pdraft [data-pf="title"]', "End-to-End Data Cleaning Pipeline")
            chrome.fill('#proj-drafts .pdraft [data-pf="subtitle"]', "Data Cleaning / ML")
            chrome.fill('#proj-drafts .pdraft [data-pf="bullet"]', "Built an **end-to-end pipeline** that tests the impact of data cleaning on ML models downstream, extending REIN with Python and scikit-learn.")
            chrome.click('#proj-drafts [data-proj="check"]')
            chrome.wait_for("document.querySelector('#proj-drafts .pdraft .okbox')?.innerText.includes('Every word')", "the clean entry")
            chrome.js("document.querySelector('#proj-drafts').scrollIntoView({block: 'start'})")
            shoot(chrome, "projects-own-words")

            # 3 · the diff, then the click
            options = chrome.js("[...document.querySelectorAll('#proj-drafts .pdraft select option')].map(o => o.textContent)")
            check(options[0] == "New entry in “Projects” (“AI Projects” in your bank)" and any(o.startswith("As bullets under Education") for o in options),
                  f"where it can go: {options}")
            chrome.click('#proj-drafts [data-proj="preview"]')
            chrome.wait_for_selector(".modal #proj-diff .dadd")
            diff = chrome.js("[...document.querySelectorAll('#proj-diff .dadd')].map(e => e.innerText)")
            check(any(d.startswith("+\\begin{rSubsection}{End-to-End Data Cleaning Pipeline}{Data Cleaning / ML}") for d in diff)
                  and any("\\textbf{end-to-end pipeline}" in d for d in diff), f"the diff: {diff}")
            check(bank_file.read_bytes() == before, "the bank was written before the user confirmed")
            shoot(chrome, "projects-diff", overlay=True)
            chrome.click('.modal [data-m="ok"]')
            chrome.wait_for("document.querySelector('#proj-drafts .pdraft.done')", "the written project")
            check(bank_file.read_text().count("\\begin{rSubsection}{End-to-End Data Cleaning Pipeline}") == 1, "the entry is not in master_cv.tex")
            check(server.get("/api/git/status")["files"] == ["master_cv.tex"], "Commit & push does not offer the changed bank")

            # use in this CV — no AI request
            used = server.get("/api/meta")["ai_budget"]["used"]
            chrome.click('#proj-drafts [data-proj="use"]')
            chrome.wait_for("document.querySelector('.vbar .f.on')?.textContent === 'v2'", "v2 with the project", timeout=120)
            check(server.get("/api/meta")["ai_budget"]["used"] == used, "'Use in this CV' cost an AI request")
            v2 = server.get(f"/api/leads/{lead['id']}")["versions"][-1]
            tex = server.request("GET", f"/api/cv-versions/{v2['id']}/tex")[2].decode()
            check("\\begin{rSubsection}{End-to-End Data Cleaning Pipeline}" in tex and "\\begin{rSection}{Projects}" in tex, "v2 lacks the project")
            result = chrome.js("document.querySelector('#cv-result').innerText")
            check("put in by the app" in result and "Added “End-to-End Data Cleaning Pipeline”" in result, f"the note of the version: {result!r}")
            check(not chrome.js("!!document.querySelector('#cv-not-done')"), "the search is still 'not done' although the user added their project")
            # T121: the comment's bullet under the degree says the same as the project — the app says so
            twice = chrome.js("document.querySelector('#cv-duplicates')?.innerText || ''")
            check("says one thing twice" in twice and "Keep only the project" in twice and "End-to-End Data Cleaning Pipeline" in twice,
                  f"the duplicate is not shown: {twice!r}")
            chrome.js("document.querySelector('#cv-result').scrollIntoView({block: 'start'})")
            time.sleep(1.5)
            shoot(chrome, "projects-in-cv")
            page_png(server.request("GET", f"/api/cv-versions/{v2['id']}/pdf")[2], "projects-cv-page")

            # 4 · the pipeline bullet under the degree → a project of its own
            chrome.click('#cv-proposed [data-project-move="0"]')
            chrome.wait_for("document.querySelectorAll('#proj-drafts .pdraft').length === 2 && !document.querySelector('[data-proj=\"draft\"]').disabled", "the moved bullet as a draft", timeout=120)
            moved = chrome.js("document.querySelector('#proj-drafts .pdraft').innerText")
            check("Moved from a bullet you stated in a comment" in moved and "Every word of the professional version is from your text" in moved, f"the moved bullet: {moved!r}")
            chrome.js("document.querySelector('#proj-drafts').scrollIntoView({block: 'start'})")
            shoot(chrome, "projects-moved-bullet")

            # a suggestion alone: marked, and never written — an idea is not a fact (D-40)
            chrome.click('#proj-ideas .idea:nth-child(2) [data-proj="pick"]')
            chrome.click('[data-proj="from-idea"]')
            chrome.wait_for("document.querySelectorAll('#proj-drafts .pdraft').length === 3", "the entry from the idea", timeout=120)
            text = chrome.js("document.querySelector('#proj-drafts .pdraft').innerText")
            check("This entry comes from a suggestion" in text and "can not be added to your bank while a word is marked" in text
                  and "true for me" not in text, f"an entry from a suggestion: {text!r}")
            check(not chrome.js("!!document.querySelector('[data-proj-accept]')"), "there is a tick that confirms added words")
            check("Start from this idea" in chrome.js("document.querySelector('#proj-ideas').innerText")
                  and "I built this" not in chrome.js("document.querySelector('#cv-projects').innerText"), "the idea button's name")
            after = bank_file.read_bytes()
            chrome.click('#proj-drafts .pdraft [data-proj="preview"]')
            chrome.wait_for("document.querySelector('#toast').textContent.includes('comes from a suggestion')", "the refusal of a suggestion")
            check(bank_file.read_bytes() == after and not chrome.js("!!document.querySelector('.modal')"), "a suggestion reached the bank")
            chrome.js("document.querySelector('#proj-drafts').scrollIntoView({block: 'start'})")
            shoot(chrome, "projects-from-idea")

            # T121: one click keeps only the project — a new version, no AI request
            used = server.get("/api/meta")["ai_budget"]["used"]
            chrome.click('#cv-duplicates [data-drop-duplicate="0"]')
            chrome.wait_for("document.querySelector('.vbar .f.on')?.textContent === 'v3' && !document.querySelector('#cv-duplicates')", "v3 without the duplicate", timeout=120)
            check(server.get("/api/meta")["ai_budget"]["used"] == used, "'Keep only the project' cost an AI request")
            result = chrome.js("document.querySelector('#cv-result').innerText")
            check("Kept only the project" in result, f"the note of the version: {result!r}")
            v3 = server.get(f"/api/leads/{lead['id']}")["versions"][-1]
            tex = server.request("GET", f"/api/cv-versions/{v3['id']}/tex")[2].decode()
            check(tex.count("ipeline") == 2 and "\\begin{rSubsection}{End-to-End Data Cleaning Pipeline}" in tex, "v3: the fact is not printed exactly once (title and bullet)")
            chrome.js("document.querySelector('#cv-result').scrollIntoView({block: 'start'})")
            time.sleep(1.5)
            shoot(chrome, "projects-duplicate-dropped")
        except ChromeError as exc:
            raise Failure(str(exc)) from None
    step("projects: from 'not done' to the panel, ideas, own project with marked words, diff → write, in the CV without AI, moved bullet, a suggestion is never saved")


def iteration_15() -> None:
    """Iteration 15 (T125–T133): a plan in "You said" is refused before a request; "Build by <date>" on an idea, the
    to-do in Today with "Done? Write what you built" (an empty "You said") and "Not yet · +7"; "Done · +7" on a
    follow-up line; this week's best five; one fact from two comments twice in a CV, with "keep one"; the prep sheet
    for the CV that was saved. Pictures: `i15-*.png`."""
    SCREENS.mkdir(parents=True, exist_ok=True)
    with Server(git=True) as server, Chrome(WIDTH, HEIGHT) as chrome:
        try:
            leads = {l["company"]: l for l in server.get("/api/leads")["leads"]}
            lead = leads["Northwind AG"]
            server.call("PUT", f"/api/leads/{lead['id']}/posting", {"text": DQ_POSTING})
            bank_file = server.cv_repo / "master_cv.tex"
            before = bank_file.read_bytes()
            budget = lambda: server.get("/api/meta")["ai_budget"]["used"]

            # one fact, two comments: the CV says it twice — and says so, with one click for either
            first = server.make_cv(lead["id"], comment="I have painted zebra crossings for 30 llamas", stated=["I have painted zebra crossings for 30 llamas"], language="en")
            server.call("POST", f"/api/cv-versions/{first['id']}/save", {})
            second = server.make_cv(lead["id"], comment="I painted zebra crossings for 30 llamas in Python", stated=["I painted zebra crossings for 30 llamas in Python"], language="en", parent_version_id=first["id"])
            check(len(second["duplicates"]) == 1 and second["duplicates"][0]["kind"] == "comment", f"the duplicate of two comments: {second['duplicates']}")
            chrome.goto(server.base + f"/#/lead/{lead['id']}/cv")
            chrome.wait_for_selector("#cv-duplicates [data-keep-second]")
            twice = chrome.js("document.querySelector('#cv-duplicates').innerText")
            check("says one thing twice" in twice and twice.count("Keep only this one") == 2 and "From another comment" in twice, f"the box: {twice!r}")
            offered = chrome.js("document.querySelectorAll('#cv-proposed li').length")
            check(offered == 2, f"'New from your comment' lists {offered} facts")
            chrome.js("document.querySelector('#cv-duplicates').scrollIntoView({block: 'center'})")
            time.sleep(1.0)
            shoot(chrome, "i15-twice-two-comments")
            spent = budget()
            chrome.click("#cv-duplicates [data-keep-second]")
            chrome.wait_for("document.querySelector('.vbar .f.on')?.textContent === 'v3' && !document.querySelector('#cv-duplicates')", "v3 with one of the two", timeout=120)
            check(budget() == spent and chrome.js("document.querySelectorAll('#cv-proposed li').length") == 1, "'keep one' cost a request or left two facts")
            v3 = server.get(f"/api/cv-versions/{server.get(f'/api/leads/{lead['id']}')['versions'][-1]['id']}")
            printed = [b["text"] for e in v3["draft"]["entries"] for b in e["bullets"]]
            check(sum("llamas" in t for t in printed) == 1 and any("in Python" in t for t in printed), f"v3 prints: {[t for t in printed if 'llamas' in t]}")

            # the prep sheet is for the CV that was saved (v1), and another version can be chosen
            chrome.goto(server.base + f"/#/lead/{lead['id']}/prep")
            chrome.wait_for_selector("#cvprep-versions")
            chrome.wait_for_selector("#cvprep-run")
            pick = chrome.js("document.querySelector('#cvprep-versions').innerText")
            chosen = chrome.js("document.querySelector('#cvprep-versions .btn.pri').textContent")
            check(chosen == "v1 · saved" and "the CV you saved for this application" in pick, f"the version of the prep sheet: {chosen!r} / {pick!r}")
            check("Prepare my CV v1" in chrome.js("document.querySelector('#cvprep-run').textContent"), "the button names another version")
            chrome.click('#cvprep-versions [data-cvprep-version]:last-of-type')
            chrome.wait_for("document.querySelector('#cvprep-run')?.textContent.includes('CV v3')", "the prep for v3")
            check("not the one you saved (v1)" in chrome.js("document.querySelector('#cvprep-versions').innerText"), "no hint that another CV was saved")
            shoot(chrome, "i15-prep-version")

            # an idea → "Build by": a date, nothing else
            chrome.goto(server.base + f"/#/lead/{lead['id']}/projects")
            chrome.wait_for("document.querySelector('#cv-projects')?.open", "the panel opened by its address")
            chrome.click('[data-proj="ideas"]')
            chrome.wait_for("document.querySelectorAll('#proj-ideas .idea').length === 2", "two ideas", timeout=120)
            idea = server.get(f"/api/leads/{lead['id']}/projects")["ideas"][0]
            spent = budget()
            chrome.js(f"document.querySelector('[data-plan-date=\"{idea['id']}\"]').value = '{date.today().isoformat()}'")
            chrome.click(f'#proj-ideas [data-proj="plan"][data-id="{idea["id"]}"]')
            chrome.wait_for_selector("#proj-ideas .plan-tag")
            planned = chrome.js("document.querySelector('#proj-ideas .idea').innerText")
            check(f"you plan to build this by {date.today().isoformat()}" in planned and "Done? Write what you built" in planned
                  and "idea — not on your CV" in planned, f"the planned idea: {planned!r}")
            check(budget() == spent and bank_file.read_bytes() == before, "a plan cost a request or changed the bank")
            chrome.js("document.querySelector('#proj-ideas').scrollIntoView({block: 'center'})")
            shoot(chrome, "i15-idea-planned")

            # a follow-up that is due (sent ten days ago: due a week after THAT day), and Today
            mueller = leads["Müller & Söhne GmbH"]
            sent = date.today() - timedelta(days=10)
            application = server.call("PUT", f"/api/leads/{mueller['id']}/application", {"status": "applied", "applied_on": sent.isoformat()})["application"]
            check(application["follow_up_on"] == (sent + timedelta(days=7)).isoformat(), f"the follow-up date: {application['follow_up_on']}")
            server.call("POST", "/api/today/seen", {})
            chrome.goto(server.base + "/?fresh=2#/home")
            chrome.wait_for_selector('.today [data-today="builds"] [data-today-second]')
            today_text = chrome.js("document.querySelector('.today').innerText")
            check("Done? Write what you built" in today_text and "Not yet · +7" in today_text and "Done · +7" in today_text
                  and "best 5 to apply to" in today_text.lower(), f"Today: {today_text!r}")
            shoot(chrome, "i15-today")
            chrome.resize(430, 900)                                  # a phone: the two buttons of a line stay on the page
            time.sleep(0.6)
            wide = chrome.js("document.documentElement.scrollWidth > window.innerWidth + 1")
            narrow = chrome.screenshot(SCREENS / "i15-today-narrow.png")
            check(not wide and len(narrow) > 10_000, "Today scrolls sideways at 430 px")
            step(f"i15-today-narrow.png  ({len(narrow) // 1024} kB, 430 px wide, no sideways scroll)")
            chrome.resize(WIDTH, HEIGHT)
            chrome.click('.today [data-today="follow_ups"] [data-today-second]')
            chrome.wait_for("![...document.querySelectorAll('.today [data-today=\"follow_ups\"] .trow')].some(r => r.innerText.includes('Müller'))", "the follow-up line gone after 'Done · +7'")
            moved = server.get(f"/api/leads/{mueller['id']}")["application"]["follow_up_on"]
            check(moved == (date.today() + timedelta(days=7)).isoformat(), f"'Done · +7' set {moved}")

            # "Done? Write what you built": the panel, the idea as the starting point, "You said" empty — and a plan is no fact
            chrome.click('.today [data-today="builds"] .tacts a.btn')
            chrome.wait_for("document.querySelector('#cv-projects')?.open && document.querySelector('#cv-projects .pickline')", "the panel from Today")
            check(chrome.js("document.querySelector('#proj-said').value") == "" and chrome.js("document.activeElement?.id") == "proj-said",
                  "'You said' is not empty and focused")
            check(chrome.js("location.hash") == f"#/lead/{lead['id']}/cv", "the address does not name the real tab")
            spent, drafts = budget(), len(server.get(f"/api/leads/{lead['id']}/projects")["drafts"])
            chrome.fill("#proj-said", "TODO: dbt pipeline with Great Expectations checks (not started yet)")
            chrome.click('[data-proj="draft"]')
            chrome.wait_for("document.querySelector('#toast').textContent.includes('Tick what you did first')", "a text without a tick is not sent")
            chrome.wait_for("document.querySelector('#proj-said-ticks .chip.warn')", "the hint beside the plan")
            check(budget() == spent and len(server.get(f"/api/leads/{lead['id']}/projects")["drafts"]) == drafts and bank_file.read_bytes() == before,
                  "a plan cost a request, made a draft or reached the bank")
            chrome.js("document.querySelector('#proj-said').scrollIntoView({block: 'center'})")
            shoot(chrome, "i15-built-empty")
            # what was built, in the user's words: a draft of theirs, and the to-do is done
            chrome.fill("#proj-said", "I built a dbt pipeline with Great Expectations checks on public data")
            chrome.wait_for("document.querySelector('#proj-said-ticks .ttext')?.textContent.startsWith('I built a dbt')", "the tick list of the new text")
            tick(chrome, "proj-said-ticks")
            chrome.click('[data-proj="draft"]')
            chrome.wait_for("document.querySelector('#proj-drafts .pdraft') && !document.querySelector('[data-proj=\"draft\"]').disabled", "the draft of what was built", timeout=120)
            chrome.wait_for("document.querySelector('#proj-ideas .idea .plan')?.innerText.includes('built ✓')", "the to-do done")
            check(next(s for s in server.get("/api/today")["sections"] if s["key"] == "builds")["items"] == [], "the to-do is still in Today")
            chrome.js("document.querySelector('#proj-ideas').scrollIntoView({block: 'start'})")
            shoot(chrome, "i15-built-done")
        except ChromeError as exc:
            raise Failure(str(exc)) from None
    step("iteration 15: two comments / one fact → keep one; prep for the saved CV; an idea planned, Today asks, a plan is refused, "
         "what was built ends the to-do; 'Done · +7'")


def iteration_16() -> None:
    """Iteration 16 (T135–T141): the tick "I did this" — under a CV comment (a plan hinted, nothing ticked for the
    user), afterwards on a result, in "You said"; the language of a version said once; Today with the week's goal and
    "Prepare all". Pictures: `i16-*.png`, the comment and Today also 390 px wide."""
    SCREENS.mkdir(parents=True, exist_ok=True)
    with Server(git=True) as server, Chrome(WIDTH, HEIGHT) as chrome:
        try:
            leads = {l["company"]: l for l in server.get("/api/leads")["leads"]}
            lead = leads["Northwind AG"]
            server.call("PUT", f"/api/leads/{lead['id']}/posting", {"text": DQ_POSTING})
            budget = lambda: server.get("/api/meta")["ai_budget"]["used"]
            comment = "Shorter summary please. I have painted zebra crossings for 30 llamas, the signs were made by my colleague. Next step is to paint 90 more."

            chrome.goto(server.base + f"/#/lead/{lead['id']}/cv")
            chrome.fill("#cv-comment", comment)
            chrome.wait_for("document.querySelectorAll('#cv-comment-ticks [data-tick]').length === 4", "four sentences to tick")
            box = chrome.js("document.querySelector('#cv-comment-ticks').innerText")
            check(chrome.js("document.querySelectorAll('#cv-comment-ticks [data-tick]:checked').length") == 0, "something is ticked for the user")
            check("looks like a plan" in box and "someone else" in box and "Nothing is ticked for you" in box, f"the tick list: {box!r}")
            tick(chrome, "cv-comment-ticks", "30 llamas")
            chrome.js("document.querySelector('#cv-comment').scrollIntoView({block: 'start'})")
            shoot(chrome, "i16-comment-ticks")
            chrome.resize(390, 844)                                  # a phone
            time.sleep(0.6)
            wide = chrome.js("[...document.querySelectorAll('#drawer .panel *')].filter(e => e.getBoundingClientRect().right > window.innerWidth + 1 && e.getBoundingClientRect().width > 0).slice(0, 6).map(e => e.tagName + '.' + e.className + '#' + e.id)")
            drawer = chrome.js("(d => d.scrollWidth > d.clientWidth + 1)(document.querySelector('#drawer'))")
            check(not wide and not drawer, f"the CV tab with the tick list scrolls sideways at 390 px: {wide}")
            chrome.js("document.querySelector('#cv-comment').scrollIntoView({block: 'start'})")
            narrow = chrome.screenshot(SCREENS / "i16-comment-ticks-narrow.png")
            step(f"i16-comment-ticks-narrow.png  ({len(narrow) // 1024} kB, 390 px wide, no sideways scroll)")
            chrome.resize(WIDTH, HEIGHT)
            # reword a sentence before ticking it: the comment follows
            chrome.click("#cv-comment-ticks .tick:nth-child(3) [data-tick-edit]")
            chrome.fill("#cv-comment-ticks [data-tick-text]", "I designed the signs with my colleague")
            chrome.click("#cv-comment-ticks [data-tick-save]")
            chrome.wait_for("document.querySelector('#cv-comment').value.includes('I designed the signs with my colleague. Next step')", "the reworded sentence in the comment")
            chrome.wait_for("[...document.querySelectorAll('#cv-comment-ticks .ttext')].some(e => e.textContent === 'I designed the signs with my colleague.')", "the reworded piece in the list")
            check(chrome.js("document.querySelectorAll('#cv-comment-ticks [data-tick]:checked').length") == 1, "rewording changed the ticks")
            chrome.click("#cv-generate")
            chrome.wait_for("document.querySelector('.vbar .f.on')?.textContent === 'v1' && !!document.querySelector('#cv-proposed')", "v1 with the ticked fact", timeout=180)
            fact = chrome.js("document.querySelector('#cv-proposed').innerText")
            check("30 llamas" in fact and "90 more" not in fact and "signs" not in fact, f"the fact of the ticked sentence only: {fact!r}")
            tag = chrome.js("document.querySelector('#cv-result .tag').innerText")
            lines = chrome.js("[document.querySelector('#cv-lang-line')?.innerText, document.querySelector('#cv-regen-lang')?.innerText]")
            check("ENGLISH" in tag.upper() and lines[0].startswith("A new CV") and "stays English like v1" in lines[1], f"one language per version: {tag!r} / {lines}")
            # afterwards: the sentences of the comment that are not ticked
            chrome.wait_for_selector("#cv-earlier-ticks")
            chrome.js("document.querySelector('#cv-earlier-ticks').open = true; document.querySelector('#cv-earlier-ticks').scrollIntoView({block: 'center'})")
            earlier = chrome.js("document.querySelector('#cv-earlier-ticks').innerText")
            check("3 sentences are not ticked" in earlier and "30 llamas" not in earlier, f"tick afterwards: {earlier!r}")
            time.sleep(0.8)
            shoot(chrome, "i16-tick-afterwards")
            spent = budget()
            chrome.js("[...document.querySelectorAll('#cv-earlier-ticks .tick')].find(r => r.innerText.includes('designed the signs')).querySelector('input').click()")
            chrome.click("#cv-regenerate")
            chrome.wait_for("document.querySelector('.vbar .f.on')?.textContent === 'v2' && document.querySelectorAll('#cv-proposed li').length === 2", "v2 with the second fact", timeout=180)
            check(budget() > spent, "the regenerate spent no request")

            # "You said": all of this is done, minus the plan
            chrome.goto(server.base + f"/#/lead/{lead['id']}/projects")
            chrome.wait_for("document.querySelector('#cv-projects')?.open", "the panel")
            chrome.fill("#proj-said", "I built a REST API with FastAPI. Next step is to deploy it on AWS.")
            chrome.wait_for("document.querySelectorAll('#proj-said-ticks [data-tick]').length === 2", "two sentences in 'You said'")
            spent = budget()
            chrome.click('[data-proj="draft"]')
            chrome.wait_for("document.querySelector('#toast').textContent.includes('Tick what you did first')", "no tick, no request")
            check(budget() == spent, "a text without a tick cost a request")
            chrome.click("#proj-said-ticks [data-tick-all]")                  # T148: never a row with a hint — the plan stays unticked
            chrome.wait_for("document.querySelectorAll('#proj-said-ticks [data-tick]:checked').length === 1 && document.querySelector('#proj-said-ticks .tleft')?.innerText.includes('1 row left out')",
                            "all ticked but the plan")
            check(not chrome.js("[...document.querySelectorAll('#proj-said-ticks .tick')].find(r => r.innerText.includes('Next step')).querySelector('[data-tick]').checked"),
                  "'All of this is done' ticked the plan")
            chrome.js("document.querySelector('#proj-said').scrollIntoView({block: 'center'})")
            time.sleep(0.5)
            shoot(chrome, "i16-you-said-ticks")
            chrome.click('[data-proj="draft"]')
            chrome.wait_for("document.querySelector('#proj-drafts .pdraft .okbox')", "the draft of the ticked sentence", timeout=120)
            card = chrome.js("document.querySelector('#proj-drafts .pdraft').innerText")
            check("AWS" not in chrome.js("[...document.querySelectorAll('#proj-drafts .pdraft [data-pf=\"bullet\"]')].map(e => e.value).join(' ')")
                  and "Every word of the professional version is from your text" in card, f"the entry: {card!r}")
            chrome.js("document.querySelector('#proj-drafts').scrollIntoView({block: 'start'})")
            shoot(chrome, "i16-draft-ticked")
            chrome.js("document.querySelector('#proj-drafts .pdraft [data-tick]:checked').click()")
            chrome.click('#proj-drafts [data-proj="check"]')
            chrome.wait_for("document.querySelector('#proj-drafts .pdraft .notdone')?.innerText.includes('Nothing of your text is ticked')", "an unticked draft is blocked")

            # Today: the week's goal, the best five with the reasons, "Prepare all"
            server.call("PUT", f"/api/leads/{leads['Müller & Söhne GmbH']['id']}/application", {"status": "applied"})
            chrome.goto(server.base + "/?fresh=16#/home")
            chrome.wait_for_selector('.today [data-today="best5"] #today-best-prepare')
            today_text = chrome.js("document.querySelector('.today').innerText")
            check("1 sent this week / goal 5" in today_text and ("Prepare all" in today_text or "Prepare the" in today_text) and "AI requests" in today_text and "start here" in today_text.lower(),
                  f"Today: {today_text!r}")
            chrome.js("document.querySelector('.today [data-today=\"best5\"]').scrollIntoView({block: 'center'})")
            time.sleep(0.6)
            shoot(chrome, "i16-today")
            chrome.resize(390, 844)
            time.sleep(0.6)
            check(not chrome.js("document.documentElement.scrollWidth > window.innerWidth + 1"), "Today scrolls sideways at 390 px")
            narrow = chrome.screenshot(SCREENS / "i16-today-narrow.png")
            step(f"i16-today-narrow.png  ({len(narrow) // 1024} kB, 390 px wide, no sideways scroll)")
            chrome.resize(WIDTH, HEIGHT)
            chrome.goto(server.base + "/?fresh=17#/settings")
            chrome.wait_for_selector("#set-goal")
            chrome.js("document.querySelector('#goal').scrollIntoView({block: 'center'})")
            shoot(chrome, "i16-settings-goal")
        except ChromeError as exc:
            raise Failure(str(exc)) from None
    step("iteration 16: ticks under a comment (hints, reword, nothing pre-ticked), tick afterwards, 'You said' with 'All of this is done', "
         "an unticked draft blocked, one language per version, Today with the week's goal and 'Prepare all'")


def iteration_17() -> None:
    """Iteration 17 (T143–T154): the tick list as it looks now (a grey "I did this?" until ticked; the user's part and
    Tom's as two rows; a piece cut off at "and" that can not be ticked), Generate right after typing, "All of this is
    done" without the hinted rows, the LinkedIn kit's focus with its ticks, "Prepare all" asking about the jobs without
    a posting. Pictures: `i17-*.png`, the comment and the question also 390 px wide."""
    SCREENS.mkdir(parents=True, exist_ok=True)
    with Server(git=True) as server, Chrome(WIDTH, HEIGHT) as chrome:
        try:
            leads = {l["company"]: l for l in server.get("/api/leads")["leads"]}
            lead = leads["Northwind AG"]
            budget = lambda: server.get("/api/meta")["ai_budget"]["used"]
            narrow_ok = lambda what: check(not chrome.js("document.documentElement.scrollWidth > window.innerWidth + 1"), f"{what} scrolls sideways at 390 px")

            # Today on the first day: "Start here" and the best five; the button says how many have no posting
            chrome.goto(server.base + "/?fresh=1#/home")
            chrome.wait_for_selector('.today [data-today="best5"] #today-best-prepare')
            button = chrome.js("document.querySelector('#today-best-prepare').innerText")
            check("no posting" in button and "AI requests" in button, f"the 'Prepare all' button: {button!r}")
            chrome.js("document.querySelector('.today [data-today=\"best5\"]').scrollIntoView({block: 'center'})")
            time.sleep(0.6)
            shoot(chrome, "i17-today")
            spent = budget()
            chrome.click("#today-best-prepare")
            chrome.wait_for("document.querySelector('.modal h3')?.textContent.startsWith('Prepare')", "the question before the requests")
            chrome.click('.modal [data-m="ok"]')                             # T170: asked in the page, no native confirm()
            chrome.wait_for_selector(".modal .pmissing li", timeout=60)
            modal = chrome.js("document.querySelector('.modal').innerText")
            check("no posting" in modal and "Paste its posting" in modal and "title only" in modal and budget() == spent
                  and server.get("/api/pack-queue")["queue"]["status"] == "idle", f"the question about the postings: {modal!r}")
            shoot(chrome, "i17-prepare-ask", overlay=True)
            chrome.resize(390, 844)
            time.sleep(0.6)
            narrow_ok("the question about the postings")
            narrow = chrome.screenshot(SCREENS / "i17-prepare-ask-narrow.png")
            step(f"i17-prepare-ask-narrow.png  ({len(narrow) // 1024} kB, 390 px wide, no sideways scroll)")
            chrome.resize(WIDTH, HEIGHT)
            chrome.click('.modal [data-m="ok"]')                             # "I paste the postings first": the green button spends nothing
            chrome.wait_for("document.querySelector('#toast').textContent.includes('Nothing was prepared')", "pasting first prepares nothing")
            check(budget() == spent and server.get("/api/pack-queue")["queue"]["status"] == "idle", "cancelling spent a request or started the queue")

            # the tick list under a CV comment
            server.call("PUT", f"/api/leads/{lead['id']}/posting", {"text": DQ_POSTING})
            comment = ("I built the API with FastAPI and Tom built the React frontend. I could have built the dashboard, too. "
                       "in this case, add what I did in my thesis. I shipped the export and")
            chrome.goto(server.base + f"/?fresh=2#/lead/{lead['id']}/cv")
            chrome.fill("#cv-comment", comment)
            chrome.wait_for("document.querySelectorAll('#cv-comment-ticks [data-tick]').length === 5", "five pieces")
            rows = chrome.js("[...document.querySelectorAll('#cv-comment-ticks .tick')].map(r => [r.querySelector('.ttext').textContent, r.querySelector('.chip.warn')?.textContent || '', r.querySelector('[data-tick]').disabled])")
            check([r[0] for r in rows] == ["I built the API with FastAPI", "and Tom built the React frontend.", "I could have built the dashboard, too.",
                                           "add what I did in my thesis.", "I shipped the export and"]
                  and "someone else" in rows[1][1] and "plan" in rows[2][1] and "cut off" in rows[4][1] and [r[2] for r in rows] == [False, False, False, False, True],
                  f"the tick list: {rows}")
            check(chrome.js("document.querySelectorAll('#cv-comment-ticks [data-tick]:checked').length") == 0, "something is ticked for the user")
            grey = chrome.js("getComputedStyle(document.querySelector('#cv-comment-ticks .tlabel')).color")
            tick(chrome, "cv-comment-ticks", "FastAPI")
            green = chrome.js("getComputedStyle(document.querySelector('#cv-comment-ticks .tick:has(input:checked) .tlabel')).color")
            check(grey != green, f"the label 'I did this' looks the same ticked and unticked ({grey})")
            chrome.js("document.querySelector('#cv-comment').scrollIntoView({block: 'start'})")
            shoot(chrome, "i17-comment-ticks")
            chrome.resize(390, 844)
            time.sleep(0.6)
            narrow_ok("the CV tab with the tick list")
            chrome.js("document.querySelector('#cv-comment-ticks').scrollIntoView({block: 'center'})")
            narrow = chrome.screenshot(SCREENS / "i17-comment-ticks-narrow.png")
            step(f"i17-comment-ticks-narrow.png  ({len(narrow) // 1024} kB, 390 px wide, no sideways scroll)")
            chrome.resize(WIDTH, HEIGHT)

            # Generate in the moment after typing: the tick of a piece that is gone is not sent, nothing is spent
            spent = budget()
            chrome.js("""(() => { const box = document.querySelector('#cv-comment'); box.value = 'Tom built the API with FastAPI alone.';
                box.dispatchEvent(new Event('input', {bubbles: true})); document.querySelector('#cv-generate').click(); })()""")
            chrome.wait_for("document.querySelector('#toast').textContent.includes('Your text changed after you ticked')", "a stale tick stops the request")
            time.sleep(1.0)
            check(budget() == spent and server.get(f"/api/leads/{lead['id']}")["versions"] == []
                  and chrome.js("document.querySelectorAll('#cv-comment-ticks [data-tick]:checked').length") == 0, "a stale tick was sent")

            # "You said": all of this is done — without the plan and without Tom's part
            chrome.goto(server.base + f"/?fresh=3#/lead/{lead['id']}/projects")
            chrome.wait_for("document.querySelector('#cv-projects')?.open", "the panel")
            chrome.fill("#proj-said", "I built a REST API with FastAPI. Next step is to deploy it on AWS. Tom built the frontend. I wrote the tests with pytest.")
            chrome.wait_for("document.querySelectorAll('#proj-said-ticks [data-tick]').length === 4", "four sentences in 'You said'")
            chrome.click("#proj-said-ticks [data-tick-all]")
            chrome.wait_for("document.querySelectorAll('#proj-said-ticks [data-tick]:checked').length === 2", "the two plain rows ticked")
            note = chrome.js("document.querySelector('#proj-said-ticks .tleft')?.innerText || ''")
            check("2 rows left out" in note and "tick them yourself if true" in note, f"the note of 'All of this is done': {note!r}")
            chrome.js("document.querySelector('#proj-said').scrollIntoView({block: 'center'})")
            time.sleep(0.5)
            shoot(chrome, "i17-you-said-left-out")

            # LinkedIn: the focus line is an instruction — a sentence of it is a fact only with its tick
            chrome.goto(server.base + "/?fresh=4#/linkedin")
            chrome.wait_for_selector("#li-focus")
            chrome.fill("#li-focus", "ML roles. I want to learn Kubernetes and Kafka. I am available from March 2027")
            chrome.wait_for("document.querySelectorAll('#li-focus-ticks [data-tick]').length === 3", "the focus line's sentences")
            box = chrome.js("document.querySelector('#li-focus-ticks').innerText")
            check("plan" in box and "This is a fact" in box and chrome.js("document.querySelectorAll('#li-focus-ticks [data-tick]:checked').length") == 0, f"the focus ticks: {box!r}")
            tick(chrome, "li-focus-ticks", "March 2027")
            shoot(chrome, "i17-linkedin-focus")
            chrome.click("#li-write")
            chrome.wait_for("document.querySelector('.linkedin')?.innerText.includes('1 sentence of it ticked as a fact')", "the kit with the ticked sentence", timeout=120)
            kit = server.get("/api/linkedin")["kits"]["en"]
            check(kit["stated"] == ["I am available from March 2027"] and "Kubernetes" not in kit["about"], f"the kit: {kit['stated']}")
        except ChromeError as exc:
            raise Failure(str(exc)) from None
    step("iteration 17: Today's 'Prepare all' asks about the jobs without a posting (nothing spent); the tick list (grey label, Tom's part its own row, "
         "a cut-off piece not tickable); a stale tick at Generate is not sent; 'All of this is done' leaves hinted rows out; the LinkedIn focus with its tick")


DU_POSTING = """Werkstudent (m/w/d) Data & AI — 16 bis 20 Stunden pro Woche, Berlin oder remote.

Wir suchen dich zum 1. Februar 2027 für unser Data-Team. Du baust mit uns KI-Agenten und Datenpipelines mit Python und SQL.
Deine Aufgaben: du automatisierst Reports und bringst deine Ideen ein.

Bitte sende uns deine vollständigen Bewerbungsunterlagen: Lebenslauf, Zeugnisse, einen aktuellen Notenspiegel
und deine Immatrikulationsbescheinigung. Ein Anschreiben ist nicht nötig.

Deine Ansprechpartnerin: Frau Jana Weber (Recruiting), jana.weber@northwind.example
"""


def iteration_18() -> None:
    """Iteration 18 (T156–T171), the clock standing at Friday 2026-12-04: Today with the facts card and the week's
    review; the question before "Prepare" asked in the page (no native confirm); Settings → Application facts; the
    Activity tab with the posting's documents, its people, the interview's date; Today's "Upcoming interviews"; the
    pipeline (on a phone: one column, Interview first, no sideways scroll); the thank-you after the interview; the
    bank's report. Pictures: `i18-*.png`, Today, Activity and the pipeline also 390 px wide."""
    SCREENS.mkdir(parents=True, exist_ok=True)
    with Server(git=True, now="2026-12-04T10:00:00+00:00") as server, Chrome(WIDTH, HEIGHT) as chrome:
        try:
            leads = {l["company"]: l for l in server.get("/api/leads")["leads"]}
            lead = leads["Northwind AG"]
            narrow_ok = lambda what: check(not chrome.js("document.documentElement.scrollWidth > window.innerWidth + 1"), f"{what} scrolls sideways at 390 px")

            def narrow(name: str, what: str, into: str = "") -> None:
                chrome.resize(390, 844)
                time.sleep(0.6)
                if into:
                    chrome.js(f"document.querySelector({json.dumps(into)})?.scrollIntoView({{block: 'start'}})")
                    time.sleep(0.3)
                narrow_ok(what)
                png = chrome.screenshot(SCREENS / f"{name}.png")
                step(f"{name}.png  ({len(png) // 1024} kB, 390 px wide, no sideways scroll)")
                chrome.resize(WIDTH, HEIGHT)
                time.sleep(0.3)

            # Today: the facts card first, Friday's review
            server.call("POST", "/api/today/seen", {})
            chrome.goto(server.base + "/?fresh=1#/home")
            chrome.wait_for_selector("#today-facts")
            chrome.wait_for_selector("#today-review")
            card = chrome.js("document.querySelector('#today-facts').innerText")
            check("3 are missing" in card and "never guesses" in card, f"the facts card: {card!r}")
            chrome.js("document.querySelector('#today').scrollIntoView({block: 'start'})")
            time.sleep(0.5)
            shoot(chrome, "i18-today-facts")
            narrow("i18-today-facts-narrow", "Today with the facts card", "#today")

            # "Prepare": the question is asked in the page
            chrome.js("document.querySelector('#today-best-prepare').scrollIntoView({block: 'center'})")
            chrome.click("#today-best-prepare")
            chrome.wait_for("document.querySelector('.modal h3')?.textContent.startsWith('Prepare')", "the question in the page")
            check(chrome.dialogs == [], f"a native dialog opened: {chrome.dialogs}")
            shoot(chrome, "i18-prepare-confirm", overlay=True)
            chrome.click('.modal [data-m="cancel"]')
            check(server.get("/api/pack-queue")["queue"]["status"] == "idle", "'Not now' started the queue")

            # Settings → Application facts
            chrome.goto(server.base + "/?fresh=2#/settings/facts")
            chrome.wait_for_selector("#facts-missing")
            time.sleep(0.5)
            shoot(chrome, "i18-settings-facts")
            for key, value in (("earliest_start", "1 February 2027"), ("hours_per_week", "16–20"), ("remote", "hybrid in Berlin, or remote")):
                chrome.fill(f'[data-fact="{key}"]', value)
            chrome.click("#set-facts-save")
            chrome.wait_for("!document.querySelector('#facts-missing')", "the facts saved")
            check(server.get("/api/today")["setup_facts"] is None, "Today still asks for the facts")

            # the Activity tab: the posting's documents, its people, the interview
            server.call("PUT", f"/api/leads/{lead['id']}/posting", {"text": DU_POSTING})
            server.call("PUT", f"/api/leads/{lead['id']}/application", {"status": "applied", "applied_on": "2026-11-27", "confirm_duplicate": True})
            chrome.goto(server.base + f"/?fresh=3#/lead/{lead['id']}/activity")
            chrome.wait_for_selector("#docs-asked [data-doc='transcript']")
            chrome.click("#docs-asked [data-doc='transcript']")
            chrome.wait_for("document.querySelector(\"#docs-asked [data-doc='transcript']\")?.checked", "the transcript ticked")
            people = chrome.js("document.querySelector('#people').innerText")
            check("Frau Jana Weber" in people and "jana.weber@northwind.example" in people and "Find recruiters at Northwind AG" in people, f"the people panel: {people!r}")
            check(chrome.js("document.querySelector('#people-search').href").startswith("https://www.linkedin.com/search/results/people/?keywords=Northwind"),
                  "the people search is no LinkedIn search link")
            shoot(chrome, "i18-activity-documents")
            chrome.fill("#act-int-day", "2026-12-07")
            chrome.fill("#act-int-time", "14:00")
            chrome.fill("#act-int-place", "Video call — https://meet.example/northwind")
            chrome.fill("#act-int-who", "Tom Berg")
            chrome.click("#act-save")
            chrome.wait_for_selector("#act-interview-note")
            check(server.get(f"/api/leads/{lead['id']}")["application"]["status"] == "interview", "a date did not move the application to interview")
            chrome.js("document.querySelector('#followup').scrollIntoView({block: 'start'})")
            time.sleep(0.4)
            shoot(chrome, "i18-activity-interview")
            narrow("i18-activity-interview-narrow", "the Activity tab", "#act-interview-note")
            chrome.click("#people-edit")
            chrome.wait_for_selector(".modal .prow")
            shoot(chrome, "i18-people-edit", overlay=True)
            chrome.click('.modal [data-m="cancel"]')

            # Today: the interview ahead
            chrome.goto(server.base + "/?fresh=4#/home")
            chrome.wait_for_selector('.today [data-today="interviews"] .trow')
            row = chrome.js("document.querySelector('.today [data-today=\"interviews\"] .trow').innerText")
            check("Interview in 3 days" in row and "Prep" in row, f"the interview line: {row!r}")
            check(chrome.js("document.querySelector('.today [data-today=\"interviews\"] .trow').getAttribute('href')") == f"#/lead/{lead['id']}/prep",
                  "the interview line does not open Prep")
            chrome.js("document.querySelector('#today').scrollIntoView({block: 'start'})")
            time.sleep(0.5)
            shoot(chrome, "i18-today-interview")
            narrow("i18-today-interview-narrow", "Today with an interview", "#today")

            # the pipeline: six columns on a desktop — one at a time on a phone, Interview first
            chrome.goto(server.base + "/?fresh=5#/pipeline")
            chrome.wait_for_selector(".kanban .kcard")
            shoot(chrome, "i18-pipeline")
            chrome.resize(390, 844)
            time.sleep(0.6)
            narrow_ok("the pipeline")
            shown = chrome.js("[...document.querySelectorAll('.kcol')].filter(c => getComputedStyle(c).display !== 'none').map(c => c.dataset.status)")
            check(shown == ["interview"] and chrome.js("document.querySelector('.ktab.on').dataset.kcol") == "interview", f"the column a phone shows first: {shown}")
            png = chrome.screenshot(SCREENS / "i18-pipeline-narrow.png")
            step(f"i18-pipeline-narrow.png  ({len(png) // 1024} kB, 390 px wide, no sideways scroll, the Interview column first)")
            chrome.click('.ktab[data-kcol="applied"]')
            shown = chrome.js("[...document.querySelectorAll('.kcol')].filter(c => getComputedStyle(c).display !== 'none').map(c => c.dataset.status)")
            check(shown == ["applied"], f"the tab 'Applied' shows: {shown}")
            narrow_ok("the pipeline's Applied column")
            chrome.resize(WIDTH, HEIGHT)

            # the day after the interview: the thank-you, addressed to the interviewer
            server.call("PUT", f"/api/leads/{lead['id']}/application", {"interview": {"at": "2026-12-03T14:00"}})
            chrome.goto(server.base + f"/?fresh=6#/lead/{lead['id']}/activity")
            chrome.wait_for_selector('#followup[data-kind="thank_you"] #followup-write')
            chrome.click("#followup-write")
            chrome.wait_for("document.querySelector('#followup-text')?.value.includes('Tom Berg')", "the thank-you", timeout=60)
            mail = chrome.js("document.querySelector('#followup-text').value")
            check(mail.startswith(("Dear Tom Berg,", "Guten Tag Tom Berg,")) and chrome.js("!!document.querySelector('#followup-thanked')"), f"the thank-you: {mail[:80]!r}")
            shoot(chrome, "i18-thank-you")
            chrome.click("#followup-thanked")
            chrome.wait_for("!document.querySelector('#followup-thanked')", "'Sent' ends the reminder")

            # CVs: the bank's report
            chrome.goto(server.base + "/?fresh=7#/cvs")
            chrome.wait_for_selector("#bank-hygiene", timeout=60)
            chrome.js("document.querySelector('#bank-hygiene details')?.setAttribute('open', '')")
            chrome.js("document.querySelector('#bank-hygiene').scrollIntoView({block: 'start'})")
            time.sleep(0.6)
            report = chrome.js("document.querySelector('#bank-hygiene').innerText")
            check("read-only" in report and "never edits your bank" in report, f"the bank's report: {report[:120]!r}")
            shoot(chrome, "i18-bank-hygiene")
            check(chrome.dialogs == [], f"a native dialog opened: {chrome.dialogs}")
        except ChromeError as exc:
            raise Failure(str(exc)) from None
    step("iteration 18: the facts card and Friday's review in Today; 'Prepare' asks in the page; Settings → Application facts; the Activity tab with the "
         "posting's documents, its people and the interview; 'Upcoming interviews'; the pipeline on a phone (one column, Interview first); the thank-you; the bank's report")


def iteration_19() -> None:
    """Iteration 19 (T173–T183), the clock standing at Friday 2026-12-04: Today's five with two jobs of one company and
    the search for the LinkedIn-only ones; the question before "Prepare" that says so; the companies' own postings found
    (a recorded listing in the day cache — the scripted process never uses the network); the Posting tab's panel with
    its candidates and "This is the job"; the Apply checklist with optional / later documents and the line where the
    posting and the facts disagree. Pictures: `i19-*.png`, each also 390 px wide."""
    from smoke import I19_POSTING, LINKEDIN_JOB
    SCREENS.mkdir(parents=True, exist_ok=True)
    with Server(git=True, now="2026-12-04T10:00:00+00:00") as server, Chrome(WIDTH, HEIGHT) as chrome:
        try:
            narrow_ok = lambda what: check(not chrome.js("document.documentElement.scrollWidth > window.innerWidth + 1"), f"{what} scrolls sideways at 390 px")

            def narrow(name: str, what: str, into: str = "", overlay: bool = False) -> None:
                chrome.resize(390, 844)
                time.sleep(0.6)
                if into:
                    chrome.js(f"document.querySelector({json.dumps(into)})?.scrollIntoView({{block: 'start'}})")
                    time.sleep(0.3)
                narrow_ok(what)
                png = chrome.screenshot(SCREENS / f"{name}.png")
                step(f"{name}.png  ({len(png) // 1024} kB, 390 px wide, no sideways scroll)")
                chrome.resize(WIDTH, HEIGHT)
                time.sleep(0.3)

            add = lambda company, title, **more: server.call("POST", "/api/leads", {"company": company, "title": title, "category": "technical", "fit": "high",
                                                                                 "location": "Berlin", **more}, expect=201)["lead"]
            server.call("PUT", "/api/settings", {"application_facts": {"earliest_start": "1 February 2027", "hours_per_week": "10", "remote": "hybrid in Berlin"}})
            add("Twice Energy GmbH", "Werkstudent KI-Agenten und Automatisierung")
            add("Twice Energy", "Werkstudent Machine Learning und Daten")
            bird = add("contentbird GmbH", "Werkstudent*in Forward Deployment Content Agents (m/w/d)", url=LINKEDIN_JOB)
            server.call("POST", "/api/today/seen", {})
            five = [i["company"] for s_ in server.get("/api/today")["sections"] if s_["key"] == "best5" for i in s_["items"]]
            check({"Twice Energy GmbH", "Twice Energy", "contentbird GmbH"} <= set(five), f"the five: {five}")
            add("Nowhere Labs GmbH", "Werkstudent KI und Data Science (m/w/d)", url=LINKEDIN_JOB.replace("4493005303", "4493005304"))     # after the pick: "Next up"
            server.call("POST", "/api/today/seen", {})
            server.remember_board("personio", "contentbird", "personio_contentbird.xml")

            # Today: the five with two jobs of one company, and the search for the LinkedIn-only ones
            chrome.goto(server.base + "/?fresh=1#/home")
            chrome.wait_for_selector("#today-best-company")
            chrome.js("document.querySelector('[data-today=\"best5\"]').scrollIntoView({block: 'start'})")
            time.sleep(0.5)
            label = chrome.js("document.querySelector('#today-best-company').innerText")
            check("Find the company's posting for 4 jobs" in label, f"the search button: {label!r}")
            shoot(chrome, "i19-today-five")
            narrow("i19-today-five-narrow", "Today's five", '[data-today="best5"]')

            chrome.js("document.querySelector('#today-best-prepare').scrollIntoView({block: 'center'})")
            chrome.click("#today-best-prepare")
            chrome.wait_for("document.querySelector('.modal h3')?.textContent.startsWith('Prepare')", "the question in the page")
            said = chrome.js("document.querySelector('.modal .mbody').innerText")
            check("2 of them are at Twice Energy GmbH" in said, f"the question does not say that two jobs are at one company: {said!r}")
            shoot(chrome, "i19-prepare-same-company", overlay=True)
            chrome.click('.modal [data-m="cancel"]')

            # one click for the five: one confirmation, then the candidates
            chrome.click("#today-best-company")
            chrome.wait_for("document.querySelector('.modal h3')?.textContent.startsWith('Look for')", "the confirmation")
            shoot(chrome, "i19-company-confirm", overlay=True)
            chrome.click('.modal [data-m="ok"]')
            chrome.wait_for("document.querySelector('.modal h3')?.textContent.includes('own postings')", "the results", timeout=60)
            chrome.wait_for_selector(".modal [data-cp-choose]")
            results = chrome.js("document.querySelector('.modal .mbody').innerText")
            check("contentbird GmbH" in results and "This is the job" in results and "no AI request" in results, f"the results: {results[:200]!r}")
            shoot(chrome, "i19-company-results", overlay=True)
            narrow("i19-company-results-narrow", "the results of the search", overlay=True)
            check(server.get(f"/api/leads/{bird['id']}")["posting"] is None, "the search stored a posting")
            chrome.click('.modal [data-m="ok"]')

            # the Posting tab of a LinkedIn-only job: the candidates, then "This is the job"
            chrome.goto(server.base + f"/?fresh=2#/lead/{bird['id']}/posting")
            chrome.wait_for_selector("#company-posting #cp-candidates [data-cp-choose]")
            panel = chrome.js("document.querySelector('#company-posting').innerText")
            check("LinkedIn, which the app never reads" in panel and "no AI request" in panel and "Personio" in panel, f"the panel: {panel[:200]!r}")
            shoot(chrome, "i19-posting-candidates")
            narrow("i19-posting-candidates-narrow", "the Posting tab", "#company-posting")
            chrome.click("#company-posting [data-cp-choose]")
            chrome.wait_for("!document.querySelector('#company-posting') && document.querySelector('#posting-text')?.value.length > 300", "the posting stored", timeout=30)
            detail = server.get(f"/api/leads/{bird['id']}")
            check(detail["posting"]["url"].startswith("https://contentbird.jobs.personio.de/job/") and detail["lead"]["platforms"][0]["name"] == "Company site",
                  f"'This is the job': {detail['posting']['url']} {detail['lead']['platforms'][:1]}")
            time.sleep(0.4)
            shoot(chrome, "i19-posting-stored")

            # a company nobody lists: the message and the box for its careers page
            nowhere = {l["company"]: l for l in server.get("/api/leads")["leads"]}["Nowhere Labs GmbH"]
            chrome.goto(server.base + f"/?fresh=3#/lead/{nowhere['id']}/posting")
            chrome.wait_for_selector("#company-posting #cp-url")
            chrome.fill("#cp-url", "https://nowhere-labs.example/karriere")
            chrome.click("#cp-remember")
            chrome.wait_for_selector("#cp-source-line")
            line = chrome.js("document.querySelector('#cp-source-line').innerText")
            check("nowhere-labs.example" in line and "you pasted it" in line, f"the remembered careers page: {line!r}")
            shoot(chrome, "i19-posting-careers-page")

            # the Apply checklist: optional and later documents, the conflict with the facts
            lead = {l["company"]: l for l in server.get("/api/leads")["leads"]}["Northwind AG"]
            server.call("PUT", f"/api/leads/{lead['id']}/posting", {"text": I19_POSTING})
            chrome.goto(server.base + f"/?fresh=4#/lead/{lead['id']}/activity")
            chrome.wait_for_selector("#checklist .conflict")
            box = chrome.js("document.querySelector('#checklist').innerText")
            check("The posting starts on 1 January 2027" in box and "— optional" in box and "can be handed in later" in box, f"the checklist: {box!r}")
            shoot(chrome, "i19-checklist-conflict")
            narrow("i19-checklist-conflict-narrow", "the Apply checklist", "#checklist")
            check(chrome.dialogs == [], f"a native dialog opened: {chrome.dialogs}")
        except ChromeError as exc:
            raise Failure(str(exc)) from None
    step("iteration 19: the five with two jobs of one company; 'Prepare' says so; the LinkedIn-only jobs searched at the companies' own boards with one "
         "confirmation; the Posting tab's candidates and 'This is the job'; a pasted careers page; the checklist's conflict line and optional / later documents")


def run_all() -> None:
    run()
    connect_wizard()
    comment_requests()
    job_projects()
    iteration_15()
    iteration_16()
    iteration_17()
    iteration_18()
    iteration_19()


if __name__ == "__main__":
    main(connect_wizard if "--connect" in sys.argv else comment_requests if "--requests" in sys.argv
         else job_projects if "--projects" in sys.argv else iteration_15 if "--i15" in sys.argv
         else iteration_16 if "--i16" in sys.argv else iteration_17 if "--i17" in sys.argv
         else iteration_18 if "--i18" in sys.argv else iteration_19 if "--i19" in sys.argv else run_all)
