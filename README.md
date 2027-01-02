<img src="jobhunt/web/logo.svg" alt="" width="72">

# JobHunt

Local web app for a working-student job hunt in any field, from data to design to law: Jobs come from the job-alert e-mails of LinkedIn, Indeed,
Glassdoor and StepStone (or are added by hand), each gets a tailored CV and, when asked, a cover letter, and
every Application is tracked in the app's own database. The words used here (Job, Posting, Alert, Platform,
Archived, Application, CV repo, …) are defined in [`GLOSSARY.md`](GLOSSARY.md); decisions are in
[`docs/adr/`](docs/adr/).

<a href="docs/media/jobhunt-demo.mp4"><img src="docs/media/jobhunt-demo.webp" width="100%"
  alt="JobHunt demo: starting the app with Docker, the setup, a job added by hand, its tailored CV edited by hand and by the AI, the cover letter, the pipeline and the Universe page"></a>

*From `docker compose up -d` to a finished application, at 3× speed, with a made-up candidate and made-up jobs: setup,
a tailored CV and how to edit it, the cover letter, the Universe. [Watch it at normal speed](docs/media/jobhunt-demo.mp4) (MP4, 3 min).*

## Getting started

JobHunt runs in Docker — the same way on Windows, Linux and macOS. You need
[Docker Desktop](https://www.docker.com/products/docker-desktop/) (Windows, macOS) or Docker Engine with the compose
plugin (Linux), and git.

```sh
git clone https://github.com/ghassena94/jobhunt-app.git
cd jobhunt-app
docker compose up -d          # the first time builds the image: a few minutes
```

Open <http://127.0.0.1:8765> (what JobHunt does, as a flight through space: <http://127.0.0.1:8765/welcome/>). **New here? Start with the short [setup guide](docs/SETUP.md).** The full manual is
[`docs/USER_GUIDE.md`](docs/USER_GUIDE.md).

A first start opens **Set up JobHunt** — six steps, each can be skipped and done later (Settings → Setup steps):

1. **Connect an AI** (first: a PDF or Word CV is read with it), in a terminal in this folder:
   - Claude subscription: `docker compose exec jobhunt claude`, then `/login`;
   - ChatGPT subscription: `docker compose exec jobhunt codex login --device-auth`;
   - or an Anthropic API key in Settings.

   The logins are kept in `data/` and survive `docker compose down` / `up`. The step is done once **Test connection**
   went through — choosing a subscription alone does not log you in.
2. **Upload your CV** (PDF, .docx, .tex or text). The app proposes a bullet bank; you review it and save it.
3. **Your targets**: the kinds of work you look for, such as "Data analyst" or "Tax & audit". The AI suggests two or
   three from your CV, or you type them. They sort your jobs.
4. **Your profile**: the cities you look in (and remote in your country), the most hours a week, your languages, and
   whether you are a Bachelor or a Master student. JobHunt is for working-student jobs for now.
5. **Set up job alerts**: links to the LinkedIn and Indeed searches for *Werkstudent* and for each of your targets in your cities (StepStone and
   Glassdoor optional) to turn into alerts, the Gmail label *Job Alerts*, a Google app password, **Test mailbox**.
6. **Fetch new jobs** for the first time.

> **Everything the app keeps is in `data/`** — the database, your CV, settings, your API key and mailbox password
> (owner-only files) and the AI logins. It is gitignored. **Never share or commit `data/`.**

Then make a CV for a job: **Make CV** on a job card → paste the posting (or **Fetch from job link**) →
**Generate**. Review *What changed* (every change the AI or the app made) and *Keywords*, check **ATS-readable ✓**,
**Use for the application**, **Download PDF**. The **Cover letter** tab writes the letter; **Download both** gives
the CV and the letter as `<Name>_CV_<Company>.pdf` and `<Name>_Anschreiben_<Company>.pdf` (`…_Cover_Letter_…` in
English). The **Activity** tab has the apply checklist and, once applied, the follow-up. Statuses: to-apply, applied,
interview, offer, rejected (with its Rejection stage) and ghosted — Today suggests ghosted, only you confirm it.

Good to know:

- **Your CV is edited in the app.** It lives in `data/cv_repo`; the app runs no git and never pushes anything.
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
  **Closing this week** on Today.
- **You decide what your documents say.** A request is carried out, also when your bullet bank has nothing on
  it, and every change is listed in *What changed*: read the CV and the letter before you send them.
- **Chips worth a look:** *🔁 reposted* (an alert announced the job again a week or more later — usually still
  open) and *✉ applied here* (you already have an application at that company).
- **Where jobs come from:** **📬 Fetch new jobs** reads your Alerts (the Gmail label *Job Alerts*, read-only)
  and puts their jobs straight into the app's database; **＋ Add job** adds one you found yourself. Alerts are
  the only source of jobs — the app does not search job boards ([ADR 0001](docs/adr/0001-jobs-only-from-alerts.md)).
  **Settings → Your profile** sets the places (and whether remote jobs in your country count).
- **ATS-readable ✓** above a CV's PDF means: the app extracted the PDF's text the way a company's
  applicant-tracking system does and found every line, in order, with umlauts, ß and quotes intact, and
  your e-mail address as plain text. A red **⚠ ATS** says what a machine would misread — fix that before
  sending. The **CVs** view shows the same per document; your own starting CVs carry a note "ligature signs"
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
  anything is generated — *Language: German — the posting is German*. The CV, the cover letter,
  the prep sheet and the follow-up follow one rule: the button, else a comment that asks for a
  language, else **Settings → Language**, else the language of the posting. Once a job has a CV, its letter,
  prep sheet and follow-up are on Auto in **that CV's** language.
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
- **Projects for this job** (CV studio): the projects the AI chose for this CV, and why (it picks 3–4 from your
  bullet bank, and adds one new project, saved to the bank, built around the posting's tools your bank does not show:
  one you could have built in a job of yours, or on your own), your past projects to add by
  hand, and *your own project* written as a new entry of your bullet bank: you write what you
  built, the app marks every word the AI added, you see the diff, and only your click writes `master_cv.tex`.
  **Use in this CV** then makes a new version without an AI request. See the guide → *Projects for this job*.
- **"a line runs out of the margin"** beside a letter's *1 page ✓*: a link or id too long to break.
- **Archive** a job you will not apply to (no longer available, not for me, other): it leaves Today and the
  lists, nothing is deleted, and **🗄 Archived** in the sidebar brings it back with **Restore**.
- **The jobs list counts from the Last alert** (the newest alert for a job; a job added by hand: the day you added
  it): the last 7 days by default, *24 h* to *All* on the buttons. Every **Fetch new jobs** archives as **Stale** the
  alert jobs whose Last alert is more than 60 days old and that you never saved, made a CV for, applied to or noted —
  **Undo** in its message brings exactly those back, and a new alert for a Stale job brings it back by itself.

## Running it

| Command (in this folder) | What it does |
| --- | --- |
| `docker compose up -d` | start (builds the image the first time) |
| `docker compose up -d --build` | start after `git pull` — a new version |
| `docker compose logs -f` | follow the logs (every request is logged) |
| `docker compose down` | stop |
| `docker compose exec jobhunt bash` | a shell inside the container |

`./docker.sh` is a shortcut for the same (`./docker.sh`, `logs`, `restart`, `stop`, `shell`, `status`); it and
`./run.sh` need a POSIX shell (macOS, Linux, Git Bash or WSL on Windows) — the `docker compose` commands above work in
any terminal, PowerShell too. The app starts again by itself whenever Docker runs, until `docker compose down`.

**Another port** (the app answers only when the port is the same inside and outside; it is open to this computer
only). The simplest, the same everywhere: a line `JOBHUNT_PORT=9000` in a file `.env` in this folder, then
`docker compose up -d`. Or for one start:

| Shell | Command |
| --- | --- |
| macOS / Linux / Git Bash | `JOBHUNT_PORT=9000 docker compose up -d` |
| Windows PowerShell | `$env:JOBHUNT_PORT=9000; docker compose up -d` |
| Windows cmd | `set "JOBHUNT_PORT=9000" && docker compose up -d` |

The image is named after this folder (the compose project), so two checkouts do not overwrite each other's image.

**Linux:** the container runs as user 1000, the owner of `data/` on most systems. If the log says *JobHunt cannot
write to ./data*, put your own ids into `.env`: `echo "JOBHUNT_UID=$(id -u)" >> .env && echo "JOBHUNT_GID=$(id -g)" >> .env`,
then `docker compose up -d` again (or give the folder to user 1000: `sudo chown -R 1000:1000 data`).

**What is in the image:** Python and the app, `tectonic` (it typesets the CVs; its LaTeX bundle is cached in the
Docker volume `…_tectonic-bundle` — an older setup's `…_tectonic-cache` volume is no longer used and can be removed
with `docker volume ls` / `docker volume rm`), the Claude Code CLI and the OpenAI Codex CLI at pinned versions (`Dockerfile`). The container's home
folder is `data/home`, so the CLI logins are kept with the rest of your data.

### Moving an install from before the data/ folder

An older JobHunt kept its settings and secrets in `~/.jobhunt`, the mailbox password in the macOS Keychain and the CV
in `../jobHunt`. **Migrate before the first `docker compose up`**, with the old app stopped. Run once, on that
computer, in this folder:

```sh
./run.sh migrate        # = uv run python -m jobhunt migrate
```

It copies `~/.jobhunt/config.json` (without the settings that are gone or no longer valid — the API key and the mailbox
always come along), the bookmarklet's token, the alert state, the Keychain's mailbox password and `../jobHunt`
(without `.git`) into `data/`, and prints what it did (never a secret). The old places are only read: not a byte of
them changes, not even of the old database and its `-wal`/`-shm`. Every file is copied under a temporary name and
renamed when complete, so an interrupted run is finished by the next one; a second run of a finished migration changes
nothing. If the app was started before: what a first start made by itself (an empty database, default settings, a new
bookmarklet token) is replaced; what you already changed in `data/` is kept, and the run ends with **Not finished**
(exit code 1), naming each part it did not copy and what to do. Afterwards the app works only from `data/`;
`../jobHunt` stays on disk untouched. `--from-home`, `--from-cv-repo`, `--from-data` and `--no-keychain` change what it
reads (`./run.sh migrate --help`).

## Development

`./run.sh` starts the app from the checkout without Docker, for development and tests — it uses the same `data/`.
It needs [`uv`](https://docs.astral.sh/uv/) and `tectonic` on the PATH. Try it without touching real files or an AI
account:

```sh
JOBHUNT_PROVIDER=fake JOBHUNT_CV_REPO=tests/fixtures/cv_repo JOBHUNT_DATA_DIR=/tmp/jobhunt-demo ./run.sh
```

`JOBHUNT_DATA_DIR`, `JOBHUNT_CV_REPO` and `JOBHUNT_HOME` move the data folder, the CV repo and the settings.

### Your own app at http://jobhunt.localhost

```sh
cp scripts/dev/compose.localhost.yml docker-compose.override.yml
docker network create jobhunt-preview                  # "already exists" is fine
docker compose -f scripts/dev/compose.dev.yml up -d    # a small proxy on 127.0.0.1:80
docker compose up -d
```

The name works on this computer only, and `http://127.0.0.1:8765` keeps working. Delete `docker-compose.override.yml`
and run `docker compose up -d` to undo it. The proxy is the one of the next section.

### Try a pull request beside your own app

```sh
scripts/dev/try-pr.sh 54          # check PR 54 out and start it → http://pr54.localhost
scripts/dev/try-pr.sh 54          # again after new commits: updates and rebuilds it
scripts/dev/try-pr.sh list        # what runs now
scripts/dev/try-pr.sh 54 down     # stop it; removes its worktree, containers, image and data
```

Each PR runs from its own git worktree (`../jh-pr<N>`) as its own compose project with its own empty `data/`, so
your app on 8765 and your data are never touched; `http://127.0.0.1:<8000+N>` reaches it as well. A small Traefik
proxy (`scripts/dev/compose.dev.yml`, on 127.0.0.1:80; `JOBHUNT_PROXY_PORT=8080` moves it) routes the `pr<N>.localhost`
names: browsers send every `*.localhost` name to this computer. It starts with the first PR and stops with the last.
The app answers to that name only because the script sets `JOBHUNT_PUBLIC_HOST` (a `*.localhost` name and nothing
else); without it the app answers to `127.0.0.1:<port>` and `localhost:<port>` only, as before. A PR older than this
feature has no name: use its port. macOS, Linux or Git Bash; it needs git and Docker. The PR's own `docker-compose.yml`
and Dockerfile run on your computer, so try only PRs whose changes you trust (a fork's PR could mount any folder).

## Test

```sh
uv run pytest -q              # offline; tests marked `tectonic` run when the binary is installed
uv run pytest -q -m "not tectonic"
```

Tests use the synthetic persona in `tests/fixtures/cv_repo` ("Alex Example") copied to a temp dir.
No test reads a real CV or `data/`. The Claude CLI is a stand-in binary
(`tests/fake_bin/claude`); Gmail is a fake IMAP server.
Everything in them is made up: this repository holds no real CV and no candidate's data.

## Verify

`scripts/smoke.py` proves the app end to end without touching your files or an AI account. It boots the
real server (`./run.sh`) on a free port with the fake provider, a temp data dir, a temp home and a temp copy
of the fixture CV repo, drives it over HTTP and removes all of it afterwards. It needs `tectonic`.

```sh
uv run python scripts/smoke.py        # jobs in the database → Make CV → 1-page PDF → use it for the application (the CV repo stays byte for byte as it was) → download → applied → follow-up → German CV → cover letter (PDF, upload names) → interview prep → Today → ATS read-back of every PDF → a new install: setup steps, CV upload and import → add to bank written locally, nothing committed or pushed → … → SMOKE OK
```

It exits non-zero with a one-line reason.

## Your CV

The **CV repo** is the folder `data/cv_repo`: the CV you uploaded, and the bullet bank and starting CV made from it.
JobHunt writes into it only when you import your CV or click **Add to bank**, and runs no git.

**Import any CV.** The upload reads a `.tex` (resume.cls in the app's format — exactly; moderncv and Awesome-CV — by
their macros; any other class — as text), a PDF or a `.docx`, and proposes a bullet bank. Formats the app reads
itself cost no AI request; the others cost one. The file that was read is the truth: every word and number of the
proposal must stand in it (`cvimport/check.py`) — added words block the write until the user states them as their
own; words put together anew are listed; lines that were dropped are listed. The bank is written in the app's format
beside the uploaded file (never over it, never over an existing bank). Tailored CVs are typeset with the folder's
`resume.cls`, else with the app's bundled one (`jobhunt/assets/resume.cls`).

## Connect an AI

**Settings → AI connection**: an Anthropic API key (stored only in `data/settings/config.json`, mode 0600), or
**Use my Claude subscription**, which runs the Claude Code CLI in the container (`claude -p`) with the login of
`docker compose exec jobhunt claude` → `/login` — no key, and the app never sees your credentials. The Codex CLI
(ChatGPT subscription) is in the image too: `docker compose exec jobhunt codex login --device-auth`.

## Fetching

- **📬 Fetch new jobs** reads your Alerts from the Gmail label *Job Alerts* (read-only) into the app's database.
- **Fetch from job link** reads a posting from the company's site when it allows it; LinkedIn is never
  requested — paste the text. `JOBHUNT_NO_FETCH=1` switches fetching off.
