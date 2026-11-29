# JobHunt — your first real session

About 30 minutes, one real application at the end. Nothing in this guide sends anything anywhere
without a click from you: the app only talks to the AI when you press a button, and only pushes to
GitHub when you confirm.

## 1. Start the app (1 minute)

```sh
cd ~/Desktop/JobHunting/jobhunt-app
./run.sh
```

Open <http://127.0.0.1:8765>. Leave the terminal open; `Ctrl-C` stops the app. If the page says a tool
is missing: `brew install tectonic`.

On the first start Home shows a card **Set up JobHunt** with three steps. The next three sections are
those steps.

## 2. Connect your Claude Code subscription (2 minutes)

1. Press **Connect AI** on the card (or **Settings** in the sidebar).
2. Choose **Use my Claude subscription**. This uses the `claude` command you are already logged in to —
   no key, and the app never sees your login.
3. Press **Test connection**. It should say *Claude Code CLI … connected*.
4. While you are in Settings, fill in **Application facts**: earliest start, hours per week, pay
   expectation, notice period. Cover letters and form answers may state these — and only these.

Each "Generate", "Apply pack", "Analyse fit" or letter is one or a few requests against your Claude
plan. The app never makes a request you did not ask for: if you close it while it is preparing several
jobs and come back later, Home asks **"Resume preparing 3 packs?"** and waits for **Resume** or
**Don't**.

## 3. Check your CV repo (1 minute)

Step 2 of the card should be green: *Found at …/cv_auto_edit · N bullets in your bank · 3 base CVs
read · tectonic ready*. If it is not, it says what is wrong (folder not found, a line of
`master_cv.tex` it cannot read); **Open Settings** shows the details under *CV repo*.

The app reads `master_cv.tex` (your bullet bank) and the three base CVs. It only ever writes inside
`application_cvs/` and to `tracker.md` / `job_leads_app.md`.

## 4. Triage Today (5 minutes)

Home → **Today** lists what needs you, most urgent first:

- **Follow-ups due** — applications without an answer.
- **Closing this week** — saved jobs with a deadline.
- **Ready to send** — jobs that already have CV, letter and answers.
- **New since your last visit** — fresh leads, best fit first.
- **Closed or gone** — saved jobs you can no longer apply to; **Remove from Saved** clears them.

For each new lead: open it, read the posting, then **bookmark** it (worth applying), **hide** it (not
for you) or leave it. When you are through, press **Seen — clear the list**; only later leads are new
from then on.

Chips worth reading: **≤ 20 h**, a pay chip, **⏳ closes in N days**, **🔁 reposted**, **✉ applied here**
(you already applied at that company — the app asks before you apply twice).

## 5. Make a CV for one job (5 minutes)

Pick one bookmarked job and press **Make CV**.

1. **Posting tab:** get the posting text in. **Fetch from job link** works for many company sites.
   LinkedIn is never fetched — copy the text and press **Paste from clipboard** (or use the
   **→ JobHunt** bookmark from Settings).
   The chip under it says whether it really is a working-student job (≤ 20 h/week).
2. **Fit tab** (optional, one request): **Analyse fit** gives a score, the must-haves you match, the
   gaps and the posting's keywords. For bookmarked jobs this happens by itself once the posting is there.
3. **CV tab:** type a comment if you want ("German CV", "emphasize Odoo") and press **Generate**.
   About a minute. You get a one-page PDF on the left.

Want everything at once? **Apply pack** makes the CV, a cover letter and answers to the usual form
questions in one run (up to three requests).

## 6. Review the fact check and the ATS check (5 minutes — do not skip)

Under the PDF there are four tabs:

- **What changed** — every bullet compared with your base CV: kept, reworded, added, dropped.
- **Fact check** — everything in the CV must trace to your bullet bank. What the AI invented was
  reverted or removed before you saw it; the list says what and where. Read the entries marked
  *flagged*: only you know whether they are true.
  If a line of the PDF sticks out of the right margin you see **⚠ 1 line too wide** beside *1 page ✓*
  and a `margin` entry naming the bullet. Type "shorten the bullet about …" in the feedback box and
  **Regenerate**.
- **Keywords** — which of the posting's keywords are in this CV, in your bank but not used, or not in
  your bank (never claimed). A chip with **≈** is there in another word form ("automatisiert" for
  "Automatisierung"): fine for a human reader, but a strict keyword search would not find it — if the
  posting's own word is true for you, ask for it in the feedback box.
- **ATS** — the text a company's applicant-tracking system reads from the PDF. You want
  **ATS-readable ✓** above the PDF. A red **⚠ ATS** says what a machine would misread.

Not happy? Write what to change in the feedback box → **Regenerate** makes v2; v1 stays.

Read the PDF itself once, top to bottom. The checks catch invented facts and broken text; they do not
judge whether the CV is the one you want to send.

## 7. Save (1 minute)

**Save to applications** writes `application_cvs/<category>/<company>-<role>/` with `cv.tex`, `cv.pdf`
and `job.md`, and adds the job to `tracker.md` as *to-apply*. Nothing leaves your computer yet.
If you made a cover letter or answers, their tabs have **Save next to the CV**.

## 8. Apply, then mark applied (the application itself)

Open the job's **Activity** tab — it is the checklist: CV → published → cover letter → job page →
applied → follow-up date.

1. **Open job page** and apply there with the saved `cv.pdf` (the letter and the answers can be copied
   from their tabs).
2. Back in the app press **Mark applied**. This sets today's date and a follow-up date one week ahead.

## 9. Follow-ups

When the follow-up date arrives the job appears under **Follow-ups due** on Home. **Draft e-mail**
writes a short, polite follow-up (one request) that you copy into your mail program. Change the status
on the **Pipeline** board as answers come in (interview, offer, rejected, ghosted).
**📅 Calendar file** on Home downloads deadlines and follow-up dates for your calendar app.

## 10. Commit & push to Overleaf

In the saved CV's box press **Commit & push**. The app shows exactly which files it will publish
(the application folder and `tracker.md`) and the commit message; nothing happens until you confirm.
Then: `git pull --ff-only`, add exactly those files, commit, push.

In Overleaf: **Menu → GitHub → Pull GitHub changes**. Your tailored `cv.tex` is then in
the project.

---

## Two checks only you can do

They were not possible while the app was built, so the first time is the test. Both are safe to try.

### A. An Anthropic API key (only if you want one — the subscription is enough)

1. Settings → paste the key → **Test connection** → expect *connected*.
2. Make one CV with it.
3. If the test or the CV fails, the message says why; switch back to **Use my Claude subscription**
   and note the message in `docs/VERIFICATION.md` §3.

The key is stored only in `~/.jobhunt/config.json` (readable by you alone) and is never shown again in
full.

### B. The first real push

1. Before you press **Commit & push**, read the file list in the dialog: it must contain only your new
   application folder and `tracker.md` / `job_leads_app.md`.
2. Confirm. Expect *pushed* and the reminder to pull in Overleaf.
3. On GitHub: one new commit with exactly those files. In Overleaf: pull, open the new `cv.tex`,
   compile.
4. If git refuses (for example because the remote has changes): nothing was pushed and nothing is lost —
   the message shows git's own words. **Sync** in the sidebar pulls; then try again.

Note: Overleaf compiles with pdfLaTeX, the app with tectonic. The page can differ by a line. If the
Overleaf PDF is the one you send, look at it once before sending.

---

## If something looks wrong

- **"JobHunt is not running"** — the terminal with `./run.sh` was closed. Start it again; nothing is lost.
- **A CV run fails** — the message names the cause (AI limit reached, posting missing, bank unreadable).
  Nothing half-made is stored. Try again.
- **The app was closed while it prepared several jobs** — Home asks whether to resume. **Don't** costs
  nothing.
- **A lead is missing** — **Sync** in the sidebar re-reads the lists from the CV repo.
- Everything the app keeps is in `jobhunt-app/data/` (its database and PDFs) and in your CV repo.
  Deleting `data/` resets the app; your CV repo is untouched.
