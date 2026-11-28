#!/bin/sh
# Start JobHunt on http://127.0.0.1:8765 (JOBHUNT_PORT changes the port).
cd "$(dirname "$0")" || exit 1
exec uv run python -m jobhunt "$@"
