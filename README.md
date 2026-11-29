# JobHunt

Local web app for a working-student job hunt: leads from the CV repo's markdown lists, one-click
tailored and fact-checked CVs, and an application pipeline. Design: `docs/DESIGN.md`, stories and
test seams: `docs/SPEC.md`, build order: `docs/TICKETS.md`.

## Getting started

1. **Start it.** `./run.sh` in this folder, then open <http://127.0.0.1:8765>. You need
   [`uv`](https://docs.astral.sh/uv/) and `tectonic` (`brew install tectonic`); nothing else to install.
2. **Connect an AI.** Open **Settings** (bottom of the sidebar) and either choose **Use my Claude
   subscription** (uses the Claude Code CLI you are logged in to — no key) or paste an Anthropic API
   key. Press **Test connection**. Without an AI the app still shows leads, the pipeline and your CVs.
3. **Make a CV.** Click **Make CV** on a job card, paste the posting (or **Fetch from job link** /
   **Paste from clipboard**), optionally type a comment ("German CV", "emphasize Odoo"), **Generate**.
   Review *What changed* and *Fact check*, then **Save to applications**. **Commit & push** publishes it
   to GitHub/Overleaf — only when you click and confirm.
   Or press **Apply pack**: one run makes the CV (if the job has none), a cover letter (if it has none)
   and short answers to the usual form questions; paste the form's own questions into the **Answers**
   tab first. Start date, hours and pay are only written when you put them into the comment.
4. **Apply and follow up.** The **Activity** tab of a job has the apply checklist (CV → published →
   cover letter → job page → applied → follow-up date) and, once applied, a follow-up e-mail draft.

Good to know:

- **The app pulls your CV repo when it starts** (`git pull --ff-only` in `../cv_auto_edit`, in the
  background, fast-forward only — it never merges, commits or pushes on its own, and a failed pull
  changes nothing). Turn it off in **Settings → Sync → "Pull the CV repo from GitHub when JobHunt
  starts"**; **Sync** in the sidebar then pulls on demand.
- **LinkedIn postings** are never fetched by the app. Copy the text and use *Paste from clipboard*,
  or drag the **→ JobHunt** bookmark from **Settings → Posting from the browser** into your bookmarks
  bar: select the posting text on the job page, click the bookmark, and the text lands on that job.
- **Same point, two wordings.** A CV shows only one of two bank bullets that say the same thing.
  Settings lists the groups; overrule them in `master_cv.tex` with a comment line under a bullet:
  `% variant-of: <first words of the other bullet>` or `% not-a-variant`.
- **Saved jobs** get their fit analysis by themselves once they have a posting (one AI call per posting;
  switch it off in **Settings → Sync**), and the Saved view is sorted by that score. A deadline named in
  the posting ("Bewerbungsfrist: …", "apply by …") shows as a chip and, within a week, under
  **Closing soon** on Home.
- What was checked against real postings and a real AI is in `docs/VERIFICATION.md`; the last code
  review, with what was fixed and what is still open, is in `docs/REVIEW.md`.

## Start

```sh
./run.sh                      # http://127.0.0.1:8765
JOBHUNT_PORT=9000 ./run.sh    # another port
```

The server binds `127.0.0.1` only. It reads the CV repo next to this folder (`../cv_auto_edit`,
override with `JOBHUNT_CV_REPO`) and keeps its state in `data/` (gitignored, `JOBHUNT_DATA_DIR`).
Try it without touching real files or an AI account:

```sh
JOBHUNT_PROVIDER=fake JOBHUNT_CV_REPO=tests/fixtures/cv_repo JOBHUNT_DATA_DIR=/tmp/jobhunt-demo ./run.sh
```

Requirements: [`uv`](https://docs.astral.sh/uv/) (it fetches Python ≥ 3.12 and the dependencies) and
`tectonic` on the PATH for compiling CVs.

## Test

```sh
uv run pytest -q              # offline; tests marked `tectonic` run when the binary is installed
uv run pytest -q -m "not tectonic"
```

Tests use the synthetic persona in `tests/fixtures/cv_repo` ("Alex Example") copied to a temp dir.
This repository contains no personal data.

## Verify

Two scripts prove the app end to end without touching your files or an AI account. Each boots the
real server (`./run.sh`) on a free port with the fake provider, a temp data dir, a temp home and a
temp copy of the fixture CV repo, and removes all of it afterwards. Both need `tectonic`.

```sh
uv run python scripts/smoke.py        # import → Make CV → 1-page PDF → save → applied → fit → pipeline → add job → v2 → German → letter → follow-up → inbox → auto-analysis → deadline → apply pack
uv run python scripts/screenshot.py   # the same in headless Chrome; PNGs land in data/screens/ (gitignored)
```

`screenshot.py` clicks through the app like a user — Make CV, Commit & push (to a bare repository
inside its temp dir, never a real remote), Posting, Fit, Keywords, apply checklist and follow-up draft,
the bookmarklet hand-over, cover letter, prep, a German CV, Pipeline, Sync, Add job, CVs, Research,
the Saved view with a fit score that arrived by itself and a deadline chip, Apply pack, Answers,
Settings — and writes 37 PNGs from `home.png` to `cv-narrow.png`. It fails when the cards do
not render, the page logs an error, the sidebar scrolls away, or the background is not the dashboard's `#191919`.
Chrome is expected at `/Applications/Google Chrome.app`; set `CHROME_BIN` for another location.
Both scripts exit non-zero with a one-line reason.

## Connect an AI

Open **Settings** in the app: paste an Anthropic API key (stored only in `~/.jobhunt/config.json`,
mode 0600) or choose **Use my Claude subscription**, which runs your local Claude Code CLI
(`claude -p`) — no key, and the app never sees your credentials.

## Publish and sync

- **Commit & push** (in a saved CV's box) shows the files first and publishes only after you confirm:
  `git pull --ff-only`, `add` of exactly those files, `commit`, `push`. Nothing else in the CV repo is touched.
- **Sync** (bottom of the sidebar) re-imports the lead lists, optionally after a pull. With "pull on start"
  (Settings) the CV repo is pulled in the background each time JobHunt starts.
- **Fetch from job link** reads a posting from the company's site when it allows it; LinkedIn is never
  requested — paste the text. `JOBHUNT_NO_FETCH=1` switches fetching off.
