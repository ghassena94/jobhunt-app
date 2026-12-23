# JobHunt

Local web app for a working-student job hunt: jobs kept in the app's database, one-click
tailored CVs, and an application pipeline. Design: `docs/DESIGN.md`, stories and
test seams: `docs/SPEC.md`, build order: `docs/TICKETS.md`.
Branches (`master` stable, `develop` for new work) and a map of the history by iteration:
`docs/BRANCHES.md`.

## Getting started

**First real session? Read [`docs/USER_GUIDE.md`](docs/USER_GUIDE.md)** — from the first start to a sent
application in short steps, and the two checks only you can do. The guide was walked literally as a
first-time user before the first real session; what that found and what was changed is in
[`docs/UX_WALKTHROUGH.md`](docs/UX_WALKTHROUGH.md).

> **The CV repo was renamed** (29 November 2026): on GitHub `ghassena94/jobHunt`, on this Mac the folder
> `../jobHunt` — the app's default, nothing to set. **Settings → CV repo** shows where Pull gets updates from
> (`github.com/ghassena94/jobHunt`). If it shows the old name:
> `git -C ../jobHunt remote set-url origin https://github.com/ghassena94/jobHunt.git`.

**A new setup?** The app opens **Connect your CV** by itself: give the full path of the folder on this Mac that
holds your CV (a GitHub clone or plain files), **Check** it, then **Import your CV** → read the proposed bullet
bank → **Write the bullet bank**. The files are written into that folder only; commit them there yourself when
you want them on GitHub. Details: [Connect your CV](#connect-your-cv) below.

On a first start **Home shows a three-step card — "Set up JobHunt"** — and the steps below are its steps.
It disappears after your first CV.

1. **Start it.** `./docker.sh` in this folder (Docker Desktop open), then open <http://127.0.0.1:8765> —
   see [Start with Docker](#start-with-docker). Without Docker: `./run.sh`, which needs
   [`uv`](https://docs.astral.sh/uv/) and `tectonic` (`brew install tectonic`).
2. **Connect an AI** (card step 1). Press **Connect AI** — it opens **Settings** — and either choose
   **Use my Claude subscription** (uses the Claude Code CLI you are logged in to — no key) or paste an
   Anthropic API key. The badge reads **chosen — not tested yet** until you press **Test connection** (one small
   request) and it answers. Without an AI the app still shows leads, the pipeline
   and your CVs. While you are there, fill in **Application facts** (earliest start, hours per week, pay
   expectation, notice period): cover letters and form answers may then state them — and only them.
   **Check your CV repo** (card step 2) needs no click when it is green: it says where the repo was
   found, how many bullets your bank has and that `tectonic` is installed. When it is not green it says
   what is wrong (folder not found, a line of `master_cv.tex` the app cannot read, `tectonic` missing)
   and **Open Settings** shows the details under *CV repo*.
3. **Make a CV** (card step 3: **Make your first CV** opens the best fresh job). Click **Make CV** on a job card — a job
   without a posting opens on its **Posting** tab: paste the posting (or **Fetch from job link** /
   **Paste from clipboard**), **Save posting**, **Next: make the CV →** — optionally type a comment ("German CV",
   "emphasize Odoo"), **Generate**. Without a posting, Generate first reads it from the job's link (no AI request); when
   that fails or only a LinkedIn link exists, the app asks before it spends a request on a title-only CV.
   Review *What changed* (every change the AI or the app made) and *Keywords*, look for **ATS-readable ✓** above the PDF (the *ATS* tab shows
   the text a company's applicant-tracking system reads from it), then **Use for the application** — the
   application is kept in the app's database, nothing is written into your CV repo. **Download PDF** gives you the
   CV. A strip above the Make CV box then says what is next (cover letter, checklist).
   Or press **Apply pack**: one run makes the CV (if the job has none), a cover letter (if it has none)
   and short answers to the usual form questions; paste the form's own questions into the **Answers**
   tab first. Start date, hours and pay are written only as your Application facts (or the comment) state them.
4. **Start the day on Home.** **Today** lists what needs you, most urgent first — follow-ups due, saved
   jobs closing this week, applications ready to send, leads that are new since you last pressed
   **Seen** — each with one button. On the first day, when nothing is new yet, it offers **Start here — the best
   of your leads** instead.
5. **Upload two PDFs.** On the **Cover letter** tab, **Make PDF** sets the letter as one page in your CV's
   design (your header, the date, a subject line), and **Download both** gives you
   `Aicha_Ghassen_CV_<Company>.pdf` and `Aicha_Ghassen_Anschreiben_<Company>.pdf` (`…_Cover_Letter_…` in
   English) — your name as the CV's header has it. The files go to your Downloads; nothing is saved into the CV repo.
6. **Apply and follow up.** The **Activity** tab of a job has the apply checklist (CV chosen → cover letter →
   job page → applied → follow-up date) and, once applied, a follow-up e-mail draft. Status, dates and notes
   live in the app's database only.

Good to know:

- **The app pulls your CV repo when it starts** (`git pull --ff-only` in the CV repo — `../jobHunt` by default — in the
  background, fast-forward only — it never merges, commits or pushes on its own, and a failed pull
  changes nothing). Turn it off in **Settings → Automatic steps → "Pull the CV repo from GitHub when JobHunt
  starts"**; **Pull now** there pulls on demand.
- **One AI request is made without a click on an AI button:** storing the posting of a job you have saved starts
  its fit analysis. The Posting tab says so beforehand; **Settings → Automatic steps** switches it off.
- **LinkedIn postings** are never fetched by the app. Copy the text and use *Paste from clipboard*,
  or drag the **→ JobHunt** bookmark from **Settings → Posting from the browser** into your bookmarks
  bar: select the posting text on the job page, click the bookmark, and the text lands on that job.
- **Same point, two wordings.** A CV shows only one of two bank bullets that say the same thing.
  Settings lists the groups; overrule them in `master_cv.tex` with a comment line under a bullet:
  `% variant-of: <first words of the other bullet>` or `% not-a-variant`.
- **Saved jobs** get their fit analysis by themselves once they have a posting (one AI call per posting;
  switch it off in **Settings → Automatic steps**), and the Saved view is sorted by that score. A deadline named in
  the posting ("Bewerbungsfrist: …", "apply by …") shows as a chip and, within a week, under
  **Closing soon** on Home.
- **You decide what your documents say.** A request is carried out, also when your bullet bank has nothing on
  it, and every change is listed in *What changed*: read the CV, the letter and the answers before you send them.
- **Chips worth a look:** *🔁 reposted* (an alert announced the job again a week or more later — usually still
  open) and *✉ applied here* (you already have an application at that company).
- **Where jobs come from:** **📬 Fetch new jobs** reads your job-alert e-mails and puts their jobs straight into
  the app's database; **＋ Add job** adds one you found yourself. **Settings → Which alert jobs to keep** sets the
  places (and whether remote jobs in Germany count). No job list is kept in the CV repo.
- **ATS-readable ✓** above a CV's PDF means: the app extracted the PDF's text the way a company's
  applicant-tracking system does and found every line, in order, with umlauts, ß and quotes intact, and
  your e-mail address as plain text. A red **⚠ ATS** says what a machine would misread — fix that before
  sending. The **CVs** view shows the same per document; your own Base CVs carry a note "ligature signs"
  (their PDF text says "workﬂow"): harmless for most systems, and the CVs the app makes do not have it.
- **⚠ 1 line too wide** beside *1 page ✓* means a line of the PDF sticks out of the right margin (usually
  one very long word). The app first tries looser word spacing by itself; what is left is named in
  *What changed* with its bullet — ask for a shorter wording in the feedback box and regenerate.
- **≈ on a keyword** means it is in your CV in another German word form ("automatisiert" for
  "Automatisierung") or as the parts of a compound: fine for a reader, not found by a strict keyword search.
  **Automatisierung ≈ automation**: there in the other language (a German posting, your English CV) — a
  small fixed table, used for the keyword chips and the ATS check only, never to allow a claim.
- **Put back.** A letter stored when the app still took sentences out lists each such sentence under *Notes*;
  **Put back** returns it where it stood, marked. No AI request.
- **One language per application.** Under the Auto / EN / DE buttons the app says what you will get before
  anything is generated — *Language: German — the posting is German*. The CV, the cover letter, the form
  answers, the prep sheet and the follow-up follow one rule: the button, else a comment that asks for a
  language, else **Settings → Language**, else the language of the posting. Once a job has a CV, its letter,
  answers, prep sheet and follow-up are on Auto in **that CV's** language.
- **A German CV is read as printed.** Keyword coverage sees "KI / Automatisierung" and "Deutsch (C1)" as the
  page shows them — the Keywords tab and the ATS tab agree.
- **+ on a keyword** (Keywords tab of a CV): your bank has it, this CV does not use it — one click writes
  "work in: …" into the feedback box.
- **AI budget.** The app counts its AI requests and stops at a daily limit (40 by default; Settings → AI
  budget, 0 = no limit). The sidebar shows "12 / 40 today". At the limit nothing more is sent — the button
  says so; it goes on the next day or after you raise the limit.
- **A letter greets a person only if the posting names them**; otherwise the plain greeting is used and the
  Notes under the letter say so.
- **Applying twice at one company** asks first, naming your other application. **Closed or gone** at the
  bottom of Today lists saved jobs whose deadline has passed or that left the lists; **Remove from Saved**
  clears them — nothing is deleted.
- **A comment is carried out, or said to be not.** "Show only LinkedIn and GitHub" and "call the section
  Projects" are done by the app itself (the link still opens the same address, the section keeps its entries;
  also without any AI: CV studio → *Header & section titles*, or Settings → *CV layout*). "Add that I built …"
  is in that CV, marked *from your comment*, and offered for your bullet bank — **Add to bank…** shows the
  one line as a diff and writes `master_cv.tex` only on your click. What could not be done stands in a yellow
  box on top of the result with the reason and a button. See `docs/USER_GUIDE.md` → *How comments work*.
- **Projects for this job** (CV studio): project *ideas* for the gaps of a posting (things to build — never on
  a CV by themselves), and *your own project* written as a new entry of your bullet bank: you write what you
  built, the app marks every word the AI added, you see the diff, and only your click writes `master_cv.tex`.
  **Use in this CV** then makes a new version without an AI request. See the guide → *Projects for this job*.
- **"a line runs out of the margin"** beside a letter's *1 page ✓*: a link or id too long to break.
- What was checked against real postings and a real AI is in `docs/VERIFICATION.md`; the last code
  review, with what was fixed and what is still open, is in `docs/REVIEW.md`.

## Start with Docker

The usual way: everything (Python, git, tectonic) is in the container and the logs are in one place.
You need only [Docker Desktop](https://www.docker.com/products/docker-desktop/).

1. **Open Docker Desktop** and wait until it says it is running.
2. **Stop a JobHunt started with `./run.sh`**, if one is running (Ctrl-C in its terminal): both use port 8765.
3. **Start it** from this folder:

   ```sh
   ./docker.sh
   ```

   The first time it builds the image (a minute or two). It then starts JobHunt in the background and
   follows its logs. **Ctrl-C stops following the logs, not the app.**
4. **Open <http://127.0.0.1:8765>.**

| Command | What it does |
| --- | --- |
| `./docker.sh` | build if needed, start, follow the logs |
| `./docker.sh logs` | follow the logs again (every request is logged; `./docker.sh logs --since 1h`) |
| `./docker.sh status` | is it running? |
| `./docker.sh restart` | pick up a code change (the source is mounted, not copied: no rebuild) |
| `./docker.sh build` | rebuild the image — only after `pyproject.toml` or `uv.lock` changed |
| `./docker.sh stop` | stop and remove the container |
| `./docker.sh shell` | a shell inside the container |

It starts again by itself whenever Docker Desktop runs, until `./docker.sh stop`. Another port:
`JOBHUNT_PORT=9000 ./docker.sh` (the app answers only when the port is the same inside and outside).

**What the container sees.** The whole JobHunting folder is mounted at its own path, so `data/`, the CV repo
(`../jobHunt`) are the same files `./run.sh` uses; `~/.jobhunt` (settings, API key) and
`~/.gitconfig` are mounted too. The port is open to this Mac only.

**What differs from `./run.sh`:**

- **No macOS Keychain.** A secret kept there (the Gmail app password) is not read: enter it
  once more in **Settings**; it is then kept in `~/.jobhunt/config.json` (0600).
- **Pull** of a private CV repo needs a git login the container has — the Mac's saved one is not in it.
- **Use my Claude subscription** is not available (no Claude Code CLI in the image): use an API key.

## Start without Docker

```sh
./run.sh                      # http://127.0.0.1:8765
JOBHUNT_PORT=9000 ./run.sh    # another port
```

The server binds `127.0.0.1` only. It reads the CV repo next to this folder (`../jobHunt`,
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
`tests/fixtures/real_bank` is the same persona with the *facts* of the owner's bank (dates, tools, numbers,
languages; the two companies renamed). No test reads
the real CV repo. Pull runs against a local bare repository — nothing leaves the machine — and the Keychain is a
stand-in binary (`tests/fake_bin/security`).
This repository contains no personal data beyond those facts.

## Verify

Two scripts prove the app end to end without touching your files or an AI account. Each boots the
real server (`./run.sh`) on a free port with the fake provider, a temp data dir, a temp home and a
temp copy of the fixture CV repo, and removes all of it afterwards. Both need `tectonic`.

```sh
uv run python scripts/smoke.py        # jobs in the database → Make CV → 1-page PDF → use it for the application (the CV repo stays byte for byte as it was) → download → applied → fit → pipeline → add job → v2 → German → letter (PDF, upload names) → follow-up → inbox → auto-analysis → deadline → apply pack → facts → Today → repost history → ATS read-back of every PDF → first-run steps → apply twice asked → urgent job first → a line past the margin flagged → German word forms → closed saved job removed → German posting: CV, letter, answers and prep all German on Auto → an edited letter kept as written → import of a CV from a local folder → add to bank written locally, nothing committed or pushed → a claim the bank does not support kept and shown in What changed → SMOKE OK (56 steps)
```

`screenshot.py` clicks through the app like a user — Make CV, Posting, Fit, Keywords, apply checklist and follow-up draft,
the bookmarklet hand-over, cover letter, prep, a German CV, Pipeline, Add job, CVs,
the Saved view with a fit score that arrived by itself and a deadline chip, Apply pack, Answers,
application facts, a flagged experience claim, Today, the repost chips,
the ATS tab, the "apply twice" question, "Closed or gone" on Today,
a CV with a line past the margin, keywords matched by word form, "+ keyword" into the feedback box, the prep
sheet's "Not in your bullet bank" line, the language line of the CV and
letter tabs for a German posting, "Put back" on a removed sentence, the letter's PDF panel, a letter with a
link past its margin, Settings — and a
first start without an AI (its own server) for the setup card, and — on a third server — **the first session as
the user guide walks it** (`first_session`: Today's "Start here", Make CV → Posting → "Next: make the CV", the
question before a title-only pack, the strip after choosing the CV, the letter, the checklist that knows about it, Sync, the announced fit analysis; each check is a finding of
`docs/UX_WALKTHROUGH.md`) — and writes 93 PNGs from `home.png` to `connect-9-docx-added.png` (the last ten are the **Connect your CV** wizard on a fresh install — `scripts/screenshot.py --connect` runs only those); two of them (`letter-page.png`, `letter-page-de.png`) are the letter PDFs themselves,
rendered with `pdftoppm` (poppler), so the page can be looked at. It fails when the cards do
not render, the page logs an error, the sidebar scrolls away, or the background is not the dashboard's `#191919`.
Chrome is expected at `/Applications/Google Chrome.app`; set `CHROME_BIN` for another location.
Both scripts exit non-zero with a one-line reason.

## Connect your CV

The **CV repo** is a folder on this Mac that holds your CV — by default `../jobHunt`, a clone of your GitHub
repository. Choose another in **Settings → CV repo** or with **Connect your CV** (`#/connect`: Folder → Check →
Import). `JOBHUNT_CV_REPO` overrides both. JobHunt reads the folder, pulls it (fast-forward only), and writes
into it only when you click **Add to bank** or import your CV. It never commits or pushes: commit in the
folder yourself when you want the change on GitHub.

**Import any CV.** A folder without `master_cv.tex` is one import away: the wizard reads the user's `.tex`
(resume.cls in the app's format — exactly; moderncv and Awesome-CV — by their macros, with the files they
`\input`; any other class — as text), a PDF or a `.docx`, and proposes a bullet bank. Formats the app reads
itself cost no AI request; the others cost one. The file that was read is the truth: every word and number
of the proposal must stand in it (`cvimport/check.py`) — added words block the write until the user states
them as their own; words put together anew are listed; lines that were dropped are listed. The bank is written
in the app's format beside the user's file (never over it, never over an existing bank). Tailored CVs are
typeset with the folder's `resume.cls`, else with the app's bundled one (`jobhunt/assets/resume.cls`).

## Connect an AI

Open **Settings** in the app: paste an Anthropic API key (stored only in `~/.jobhunt/config.json`,
mode 0600) or choose **Use my Claude subscription**, which runs your local Claude Code CLI
(`claude -p`) — no key, and the app never sees your credentials.

## Sync

- **Pull now** (Settings → Automatic steps) pulls the CV repo (`git pull --ff-only`) — the only git the app runs. With "pull on start"
  the CV repo is pulled in the background each time JobHunt starts. Jobs are not in the CV repo: they live in the
  app's database.
- **Fetch from job link** reads a posting from the company's site when it allows it; LinkedIn is never
  requested — paste the text. `JOBHUNT_NO_FETCH=1` switches fetching off.
