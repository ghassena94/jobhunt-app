#!/bin/sh
# For development and tests only — users start JobHunt with `docker compose up` (see README.md).
# Starts the app from this checkout on http://127.0.0.1:8765 (JOBHUNT_PORT changes the port), with the same data/
# folder Docker uses. Needs uv and tectonic. `./run.sh migrate` copies an older install into data/.
cd "$(dirname "$0")" || exit 1
exec uv run python -m jobhunt "$@"
