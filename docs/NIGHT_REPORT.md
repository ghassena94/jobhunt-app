# Overnight report — 28 → 29 Nov 2026

What was built while you slept, how it was checked, and what needs you.

## In one paragraph

`JobHunting/jobhunt-app` is a local web app (`./run.sh` → http://127.0.0.1:8765) that holds all your job leads (Berlin, remote, LinkedIn alerts), lets you click **Make CV** on a job, add a comment, and get a tailored **one-page CV + cover letter PDF** in English or German — built only from facts in your `master_cv.tex`, fact-checked, ATS-checked, named `Aicha_Ghassen_CV_<Company>.pdf`, and saved into `cv_auto_edit/application_cvs/…` when you click Save. It runs on your Claude Code subscription (or an Anthropic API key). Fable 5.2 designed and built it; I verified every round myself.

**Numbers:** 144 commits · 74 tickets + 3 independent reviews · **1327 automated tests** green · end-to-end smoke test + 70 UI screenshots pass · ~11.6k lines of Python + a vanilla-JS UI (no build step).

**Your files:** `cv_auto_edit`, `dashboard`, `reports` were never modified. Nothing was pushed to GitHub. Real AI calls used your Claude Code login sparingly, always on a temporary copy of your CV repo.

## Timeline

| Round | What was added |
|---|---|
| Design | Architecture, spec, 23-ticket plan (Fable 5.2) |
| 1 (T01–T14) | Job list from your lead files · CV pipeline (AI picks/rewords bank bullets → LaTeX → tectonic → 1 page) · fact check · CV studio · Settings (Claude Code login / API key) · Save + tracker |
| 2 (T15–T19) | Commit & push to GitHub/Overleaf (button, confirm dialog) · fetch job ad from a link · fit score + keyword match · pipeline board with follow-ups · lead sync |
| 3 (T20–T23) | German CVs · cover letters · interview prep · CVs + Research pages |
| 4 (T24–T28) | Real-world checks · apply checklist + follow-up email draft · bookmarklet to send a LinkedIn ad from your browser · bullet groups · hours/pay/start chips |
| Review 1 | 31 findings; fixed e.g. `"` garbling German PDFs, duplicate applications on import |
| 5 (T29–T33) | Length planned per language · deadlines · auto fit analysis · **Apply pack** (CV + letter + form answers) |
| 6 (T34–T39) | **Today** view · your application facts (start date, hours, pay) · stricter guard · deadlines as calendar file · shortlist packs · repost detection |
| 7 (T40–T49) | **ATS readability check** (found fi/fl ligatures breaking keyword search — fixed) · queue survives restarts · "applied twice?" warning · first-run setup card |
| 8 (T50–T56) | No AI calls after a restart without your click · margin-overflow check · German keyword stemming · **USER_GUIDE.md** |
| Review 2 | 15 findings, e.g. "ninety percent" written as words passed the guard; clickjacking; DNS-rebinding in the fetcher — all fixed |
| 9 (T57–T62) | Letters/answers/prep fact-checked like CVs · DE↔EN keyword table · **daily AI budget** (default 40 calls) · "strict company names" switch |
| 10 (T63–T68) | One language rule for CV/letter/answers ("German — the posting is German") · true time spans allowed in letters · "Use this keyword" |
| 11 (T69–T74) | **Cover letter as PDF** in your CV design · recruiter file names · "Put back" a removed sentence |
| Review 3 | 12 findings, e.g. "over a decade", "with distinction", hidden zero-width characters, invented interviews — fixed |
| 12 (running) | False-positive audit (true facts must never be removed) · real consulting-job run · Reveal in Finder · LinkedIn profile kit |

## Real runs with your Claude Code login (temp copy of your repo)

- casavi *AI Enablement* — EN CV, 1 page, guard clean, led with your Claude Code agents + Odoo; letter fully grounded.
- casavi — German CV, languages line in German, strong TU Berlin bullet.
- Siemens *Data Quality Management* — CV leads with your thesis + Python/SQL; German letter, no SAP/Power BI claim; files `Aicha_Ghassen_CV_Siemens.pdf`, `Aicha_Ghassen_Anschreiben_Siemens.pdf`.
- Fetching job ads: 11/12 real job sites worked (LinkedIn is never fetched — use paste or the bookmarklet).

## What needs you

1. **Start it:** `cd JobHunting/jobhunt-app && ./run.sh`, then follow `docs/USER_GUIDE.md`.
2. **Two checks only you can do:** an Anthropic API key test (optional — Claude Code works), and the first real *Commit & push* + Overleaf pull.
3. **Decide:** keep "strict company names" off (default) or turn it on.
4. **Your own CV files** still use fi/fl ligatures (ATS keyword search can miss "workflow"); app-made CVs don't. Say the word and I'll fix `resume.cls`.
5. **GitHub app access** for `cv_auto_edit` (Settings → Installations → Claude) — still needed for the daily cloud alert import.
6. The app pulls `cv_auto_edit` on start (fast-forward only); turn off in Settings if you prefer.

## Where everything is

`docs/USER_GUIDE.md` (start here) · `TICKETS.md` (all work + status) · `IDEAS.md` (95 ideas, status) · `REVIEW.md` (3 reviews) · `VERIFICATION.md` (real-run evidence) · `DESIGN.md`, `SPEC.md`.

## After you woke up — iteration 10, "first real session" (29 Nov)

Before your first session the user guide was followed literally as a first-time user, in the real UI on a copy of
your real CV repo (fake AI, nothing of yours touched, nothing pushed). 18 findings (`docs/UX_WALKTHROUGH.md`), 13
fixed in T81–T87, 5 small ones kept as ideas. The ones you would have hit:

- The job panel showed old state after you did something on another tab (e.g. "☐ Cover letter written" right after
  writing it). Fixed.
- **Apply pack** on a job without a posting spent three AI requests on the job title without asking. Now the app
  reads the posting itself when it can, and asks when it cannot.
- On day one **Today** was empty. It now offers "Start here — the best of your leads".
- **Make CV** opens the Posting tab first; after each step a button names the next one.
- The app now says **which GitHub repository** it pulls from and pushes to (Settings → CV repo, Sync, Commit &
  push). Your repo was renamed to `ghassena94/jobHunt`; your local folder already points there. **Overleaf may need
  its GitHub link made again** — USER_GUIDE §10.

1701 tests, smoke and 83 screenshots green. Still only you can do: Test connection with your real login, the first
real push, the Overleaf pull (VERIFICATION §3, §4, §13).

