#!/bin/sh
# Every command in the container (the app, `docker compose exec jobhunt claude`, `… codex login`) starts here: the
# home folder inside data/ is made first, private, so the CLI logins have a place to live that survives a restart.
# The write check comes first: under `set -e` a failing `mkdir` would end the script before the message is printed.
set -e
cannot_write() {
  echo "JobHunt cannot write to $1 (it belongs to another user than the one the container runs as, $(id -u):$(id -g))." >&2
  echo "On Linux, start it as you: put your ids into .env, in this folder:" >&2
  echo "  echo \"JOBHUNT_UID=\$(id -u)\" >> .env && echo \"JOBHUNT_GID=\$(id -g)\" >> .env && docker compose up -d" >&2
  echo "(or give the folder to user 1000: sudo chown -R 1000:1000 data)" >&2
  exit 1
}
[ -w /app/data ] || cannot_write ./data
mkdir -p "$HOME" 2>/dev/null || cannot_write ./data/home
[ -w "$HOME" ] || cannot_write ./data/home
chmod 700 "$HOME" 2>/dev/null || true
exec "$@"
