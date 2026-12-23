#!/bin/sh
# Development only — try a pull request in its own app, side by side with yours: http://pr<N>.localhost
#
#   scripts/dev/try-pr.sh <N>        check PR <N> out (or update it to its newest commit) and start it
#   scripts/dev/try-pr.sh <N> down   stop it and remove its worktree, containers, image and data
#   scripts/dev/try-pr.sh list       the PRs running now, with their addresses
#
# Each PR gets a git worktree beside this folder (../jh-pr<N>), its own compose project (pr<N>), its own image and its
# own empty data/ — never yours. A small Traefik proxy (compose.dev.yml, on 127.0.0.1:80) sends pr<N>.localhost to it;
# browsers send every *.localhost name to this computer, so there is nothing to set up. 127.0.0.1:<8000+N> works too.
# Your own app (this folder, port 8765) is not touched. JOBHUNT_PROXY_PORT=8080 puts the proxy on another port.
# Needs git, docker (with compose) and a GitHub remote called origin.
set -eu

DEV="$(cd "$(dirname "$0")" && pwd -P)"
ROOT="$(dirname "$(git -C "$DEV" rev-parse --path-format=absolute --git-common-dir)")"   # the main checkout
PROXY_PORT="${JOBHUNT_PROXY_PORT:-80}"
NETWORK=jobhunt-preview

usage() { sed -n '4,6p' "$0" | sed 's/^# *//' >&2; exit 2; }
say() { printf '%s\n' "$*"; }

address() {   # pr54 → http://pr54.localhost (with the proxy's port when it is not 80)
  if [ "$PROXY_PORT" = 80 ]; then say "http://$1.localhost"; else say "http://$1.localhost:$PROXY_PORT"; fi
}

list() {
  running="$(docker ps --filter label=jobhunt.preview --format '{{.Label "jobhunt.preview"}}	{{.Status}}')"
  if [ -z "$running" ]; then say "No PR is running."; return; fi
  printf '%s\n' "$running" | while IFS='	' read -r name status; do
    say "$(address "$name")   $status   (worktree ../jh-$name)"
  done
}

[ $# -ge 1 ] || usage
if [ "$1" = list ]; then list; exit 0; fi
case "$1" in ''|*[!0-9]*) usage ;; esac
N="$1"; ACTION="${2:-up}"
NAME="pr$N"
WT="$(dirname "$ROOT")/jh-$NAME"
BRANCH="try/$NAME"
PORT=$((8000 + N)); [ "$PORT" -ne 8765 ] || PORT=18765        # never the owner's own port
[ "$PORT" -le 65535 ] || { say "PR number too large for a port: $N" >&2; exit 2; }
if [ "$PROXY_PORT" = 80 ]; then HOST="$NAME.localhost"; else HOST="$NAME.localhost:$PROXY_PORT"; fi

compose() {   # docker compose for this PR, from its worktree, with the preview overlay
  (cd "$WT" && PREVIEW_NAME="$NAME" PREVIEW_HOST="$HOST" JOBHUNT_PORT="$PORT" \
     docker compose -p "$NAME" -f docker-compose.yml -f "$DEV/compose.preview.yml" "$@")
}

case "$ACTION" in
  up)
    git -C "$ROOT" fetch -q origin "pull/$N/head"
    SHA="$(git -C "$ROOT" rev-parse FETCH_HEAD)"
    if [ -d "$WT" ]; then
      if [ -n "$(git -C "$WT" status --porcelain --untracked-files=no)" ]; then
        say "$WT has changes of yours — commit or discard them, then run this again." >&2; exit 1
      fi
      git -C "$WT" reset -q --hard "$SHA"             # also after a force-push to the PR
    else
      git -C "$ROOT" worktree add -q -B "$BRANCH" "$WT" "$SHA"
    fi
    [ -f "$WT/docker-compose.yml" ] || { say "PR $N has no docker-compose.yml (older than the Docker setup)." >&2; exit 1; }
    docker network inspect "$NETWORK" >/dev/null 2>&1 || docker network create "$NETWORK" >/dev/null
    docker compose -f "$DEV/compose.dev.yml" up -d
    compose up -d --build
    say ""
    say "PR $N ($(git -C "$WT" log -1 --format='%h %s' | cut -c1-70))"
    say "  $(address "$NAME")      (or http://127.0.0.1:$PORT)"
    say "  data: $WT/data — its own, empty at first"
    say "  update after new commits: scripts/dev/try-pr.sh $N      stop and remove: scripts/dev/try-pr.sh $N down"
    if ! grep -q JOBHUNT_PUBLIC_HOST "$WT/jobhunt/config.py" 2>/dev/null; then
      say "  note: this PR is older than the preview names — use http://127.0.0.1:$PORT"
    fi
    ;;
  down)
    if [ -d "$WT" ]; then
      compose down -v --rmi local --remove-orphans
      git -C "$ROOT" worktree remove "$WT" || { say "Kept $WT: it has changes of yours. Remove it with: git worktree remove --force $WT" >&2; }
    fi
    git -C "$ROOT" branch -q -D "$BRANCH" 2>/dev/null || true
    if [ -z "$(docker ps -q --filter label=jobhunt.preview)" ]; then    # the last preview: the proxy goes too
      docker compose -f "$DEV/compose.dev.yml" down
      docker network rm "$NETWORK" >/dev/null 2>&1 || true
    fi
    say "PR $N stopped and removed."
    ;;
  *) usage ;;
esac
