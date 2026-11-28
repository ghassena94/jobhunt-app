"""S12 — the UI in headless Chrome against a throwaway server (see scripts/smoke.py).

Clicks through Make CV like a user, then writes Home, Jobs, CV studio and Settings screenshots to
data/screens/ (gitignored) and checks: job cards rendered, brand present, no page errors, the PNGs
are real and the page background is the dashboard's #191919.     uv run python scripts/screenshot.py
"""
from __future__ import annotations

import shutil
import sys
import time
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
            chrome.wait_for_selector("#cv-generate")
            chrome.fill("#cv-comment", "emphasize my Odoo work [fake:invent] [fake:long]")
            chrome.click("#cv-generate")
            chrome.wait_for_selector(".stages, iframe.pdf")
            chrome.wait_for_selector("iframe.pdf", timeout=180)
            chrome.wait_for("document.querySelectorAll('.review .chg').length > 5", "the What changed list")
            check(chrome.js("document.querySelector('.ok1').textContent").startswith("1 page"), "no '1 page' badge")
            check(chrome.js("document.querySelectorAll('.chg.dropped_for_fit').length") >= 1, "no dropped-to-fit bullet shown")
            time.sleep(2.0)                                          # the PDF viewer paints
            shoot(chrome, "cv")

            chrome.click('[data-sub="guard"]')
            chrome.wait_for_selector(".findings li")
            check("reverted" in chrome.js("document.querySelector('.findings').innerText").lower(), "no reverted finding shown")
            chrome.js("document.querySelector('.subtabs').scrollIntoView()")
            shoot(chrome, "cv-factcheck")

            chrome.click("#cv-save")
            chrome.wait_for_selector("#cv-applied")
            chrome.js("document.querySelector('#cv-applied').scrollIntoView({block: 'center'})")
            shoot(chrome, "cv-saved")

            # Commit & push — against the local bare remote of the temp repo, never a real one
            chrome.click("#cv-publish")
            chrome.wait_for_selector(".modal .files li")
            listed = chrome.js("[...document.querySelectorAll('.modal .files li')].map(li => li.textContent)")
            check(len(listed) == 4 and all(f.startswith("application_cvs/") for f in listed), f"unexpected files to publish: {listed}")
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
                                         "Odoo experience and Claude Code are a plus.")
            chrome.click("#posting-save")
            chrome.wait_for_selector("#ws-banner")
            shoot(chrome, "posting")

            chrome.js(f"location.hash = '{lead_hash}/fit'")
            chrome.wait_for_selector("#fit-run")
            chrome.click("#fit-run")
            chrome.wait_for_selector(".score", timeout=60)
            check(chrome.js("document.querySelectorAll('.chip.kw.not_in_bank').length") >= 1, "no keyword marked as not in the bank")
            shoot(chrome, "fit")

            chrome.js(f"location.hash = '{lead_hash}/cv'")
            chrome.wait_for_selector('[data-sub="keywords"]')
            chrome.click('[data-sub="keywords"]')
            chrome.wait_for_selector(".review .chip.kw")
            chrome.js("document.querySelector('.subtabs').scrollIntoView()")
            shoot(chrome, "cv-keywords")

            chrome.click("#cv-applied")
            chrome.wait_for("!document.querySelector('#cv-applied')", "the applied state")
            chrome.js(f"location.hash = '{lead_hash}/activity'")
            chrome.wait_for_selector(".timeline li")
            shoot(chrome, "activity")

            chrome.js("location.hash = '#/pipeline'")
            chrome.wait_for_selector(".kanban .kcard")
            check(chrome.js("document.querySelectorAll('.kcol').length") == 6, "the board does not have six columns")
            moved = chrome.js("document.querySelector('.kcol[data-status=\"applied\"] .kcard select').dataset.move")
            chrome.js("(() => { const s = document.querySelector('.kcol[data-status=\"applied\"] .kcard select'); "
                      "s.value = 'interview'; s.dispatchEvent(new Event('change', {bubbles: true})); })()")
            chrome.wait_for(f"!!document.querySelector('.kcol[data-status=\"interview\"] [data-app=\"{moved}\"]')", "the moved card")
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

            chrome.js("location.hash = '#/home'")
            chrome.wait_for_selector(".hero")
            shoot(chrome, "home-after")

            chrome.js("location.hash = '#/settings'")
            chrome.wait_for_selector(".settings .rcard")
            chrome.wait_for_selector(".health .hp")
            shoot(chrome, "settings")

            chrome.resize(430, 900)                                  # the phone layout must not fall apart
            chrome.js("location.hash = '#/jobs/all'")
            chrome.wait_for_selector(".grid .card")
            chrome.js("document.querySelector('#toast').classList.remove('show')")
            time.sleep(0.5)
            png = chrome.screenshot(SCREENS / "jobs-narrow.png")
            check(all(abs(a - b) <= TOLERANCE for a, b in zip(png_pixel(png, 3, 3), BACKGROUND)),
                  "jobs-narrow.png: the sidebar did not collapse or the theme is broken")
            check(chrome.js("document.documentElement.scrollWidth <= window.innerWidth + 1"), "the narrow layout scrolls sideways")
            step("jobs-narrow.png  (430 px wide)")
        except ChromeError as exc:
            raise Failure(str(exc)) from None
    print(f"SCREENSHOTS OK → {SCREENS}")


if __name__ == "__main__":
    main(run)
