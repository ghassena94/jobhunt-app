# JobHunt

Local web app for a working-student job hunt: leads from the CV repo's markdown lists, one-click
tailored and fact-checked CVs, and an application pipeline. Design: `docs/DESIGN.md`, stories and
test seams: `docs/SPEC.md`, build order: `docs/TICKETS.md`.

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
uv run python scripts/smoke.py        # import → Make CV → 1-page PDF → save → applied → fit → pipeline → add job → v2
uv run python scripts/screenshot.py   # the same in headless Chrome; PNGs land in data/screens/ (gitignored)
```

`screenshot.py` clicks through the app like a user — Make CV, Commit & push (to a bare repository
inside its temp dir, never a real remote), Posting, Fit, Keywords, Pipeline, Sync, Add job — and writes
16 PNGs from `home.png` to `jobs-narrow.png`. It fails when the cards do
not render, the page logs an error, or the background is not the dashboard's `#191919`.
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
