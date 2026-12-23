#!/bin/sh
# Every command in the container (the app, `docker compose exec jobhunt claude`, `… codex login`) starts here: the
# home folder inside data/ is made first, private, so the CLI logins have a place to live that survives a restart.
set -e
mkdir -p "$HOME"
chmod 700 "$HOME" 2>/dev/null || true
if ! [ -w /app/data ]; then
  echo "JobHunt cannot write to ./data (it belongs to another user). On Linux, start it as you:" >&2
  echo "  echo \"JOBHUNT_UID=\$(id -u)\" >> .env && echo \"JOBHUNT_GID=\$(id -g)\" >> .env && docker compose up" >&2
  exit 1
fi
exec "$@"
