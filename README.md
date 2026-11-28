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
