#!/bin/sh
# Development only — try a pull request in its own app, side by side with yours: http://pr<N>.localhost
#
#   scripts/dev/try-pr.sh <N>        check PR <N> out (or update it to its newest commit) and start it
#   scripts/dev/try-pr.sh <N> down   stop it and remove its worktree, containers, images and data
#   scripts/dev/try-pr.sh list       the PRs running now, with their addresses
#
# Each PR gets a git worktree beside this folder (../jh-pr<N>), its own compose project (pr<N>), its own image and its
# own empty data/ — never yours. A small Traefik proxy (compose.dev.yml, on 127.0.0.1:80) sends pr<N>.localhost to it;
# browsers send every *.localhost name to this computer, so there is nothing to set up. 127.0.0.1:<8000+N> works too.
# Your own app (this folder, port 8765) is not touched. JOBHUNT_PROXY_PORT=8080 puts the proxy on another port.
# The PR's own docker-compose.yml and Dockerfile run on this computer: try only PRs whose changes you trust.
# Needs git 2.31+, docker (with compose) and a GitHub remote called origin.
set -eu

USAGE="usage: scripts/dev/try-pr.sh <N> | <N> down | list"
say() { printf '%s\n' "$*"; }
die() { say "$*" >&2; exit "${CODE:-1}"; }

DEV="$(cd "$(dirname "$0")" && pwd -P)"
COMMON="$(git -C "$DEV" rev-parse --path-format=absolute --git-common-dir)" || die "not inside the JobHunt git checkout"
ROOT="$(dirname "$COMMON")"                                    # the main checkout
NETWORK=jobhunt-preview

proxy() { docker compose -f "$DEV/compose.dev.yml" "$@"; }

running_proxy_port() {   # the port the proxy listens on now, "" when it is not running
  docker port jobhunt-proxy-proxy-1 80/tcp 2>/dev/null | sed -n '1s/.*://p'
}
PROXY_PORT="$(running_proxy_port)"
if [ -n "$PROXY_PORT" ] && [ -n "${JOBHUNT_PROXY_PORT:-}" ] && [ "$JOBHUNT_PROXY_PORT" != "$PROXY_PORT" ]; then
  die "The proxy already runs on port $PROXY_PORT; stop every PR first to move it to $JOBHUNT_PROXY_PORT."
fi
PROXY_PORT="${PROXY_PORT:-${JOBHUNT_PROXY_PORT:-80}}"

host_of() {     # pr54 → pr54.localhost, with the proxy's port when it is not 80
  if [ "$PROXY_PORT" = 80 ]; then say "$1.localhost"; else say "$1.localhost:$PROXY_PORT"; fi
}

list() {
  running="$(docker ps -a --filter label=jobhunt.preview --format '{{.Label "jobhunt.preview"}}	{{.Status}}')"
  if [ -z "$running" ]; then say "No PR is running."; return; fi
  printf '%s\n' "$running" | while IFS='	' read -r name status; do
    say "http://$(host_of "$name")  or  http://127.0.0.1:$((8000 + ${name#pr}))   $status   (worktree ../jh-$name)"
  done
}

[ $# -ge 1 ] || CODE=2 die "$USAGE"
if [ "$1" = list ]; then list; exit 0; fi
case "$1" in ''|*[!0-9]*) CODE=2 die "$USAGE" ;; esac
N="$(say "$1" | sed 's/^0*//')"
case "$N" in ''|??????*) CODE=2 die "not a PR number: $1" ;; esac
ACTION="${2:-up}"
NAME="pr$N"
WT="$(dirname "$ROOT")/jh-$NAME"
BRANCH="try/$NAME"
PORT=$((8000 + N)); [ "$PORT" -ne 8765 ] || PORT=18765        # never the owner's own port
[ "$PORT" -le 65535 ] || CODE=2 die "PR number too large for a port: $N"
HOST="$(host_of "$NAME")"

compose() {   # docker compose for this PR, from its worktree, with the preview overlay
  (cd "$WT" && PREVIEW_NAME="$NAME" PREVIEW_HOST="$HOST" JOBHUNT_PORT="$PORT" \
     JOBHUNT_UID="${JOBHUNT_UID:-$(id -u)}" JOBHUNT_GID="${JOBHUNT_GID:-$(id -g)}" \
     docker compose -p "$NAME" -f docker-compose.yml -f "$DEV/compose.preview.yml" "$@")
}

pr_head() {   # the PR's newest commit on GitHub
  git -C "$ROOT" fetch -q origin "pull/$N/head" && git -C "$ROOT" rev-parse FETCH_HEAD
}

own_work() {  # what would be lost: uncommitted changes, or commits that are not on the PR (empty: nothing)
  [ -d "$WT" ] || return 0
  git -C "$WT" status --porcelain --untracked-files=no
  git -C "$WT" rev-list --oneline "$1..HEAD"
}

case "$ACTION" in
  up)
    SHA="$(pr_head)" || die "PR $N not found on origin."
    git -C "$ROOT" cat-file -e "$SHA:docker-compose.yml" 2>/dev/null \
      || die "PR $N has no docker-compose.yml (older than the Docker setup)."
    if [ -d "$WT" ]; then
      [ -z "$(own_work "$SHA")" ] || die "$WT has changes or commits of yours that are not on the PR — push or discard them, then run this again."
      git -C "$WT" reset -q --hard "$SHA"             # also after a force-push to the PR
    else
      git -C "$ROOT" worktree add -q -B "$BRANCH" "$WT" "$SHA"
    fi
    docker network inspect "$NETWORK" >/dev/null 2>&1 || docker network create "$NETWORK" >/dev/null
    JOBHUNT_PROXY_PORT="$PROXY_PORT" proxy up -d
    compose up -d --build
    docker image prune -f --filter "label=com.docker.compose.project=$NAME" >/dev/null   # the image of an older commit
    say ""
    say "PR $N ($(git -C "$WT" log -1 --format='%h %s' | cut -c1-70))"
    say "  http://$HOST      (or http://127.0.0.1:$PORT)"
    say "  data: $WT/data — its own, empty at first"
    say "  update after new commits: scripts/dev/try-pr.sh $N      stop and remove: scripts/dev/try-pr.sh $N down"
    grep -q JOBHUNT_PUBLIC_HOST "$WT/jobhunt/config.py" 2>/dev/null \
      || say "  note: this PR is older than the preview names — use http://127.0.0.1:$PORT"
    ;;
  down)
    left=""
    # by project name, so it works without the worktree too; then every image the project ever built
    docker compose -p "$NAME" down -v --remove-orphans || left="$left containers;"
    images="$(docker images -q --filter "label=com.docker.compose.project=$NAME")"
    [ -z "$images" ] || docker rmi -f $images >/dev/null || left="$left images;"
    if [ -d "$WT" ]; then
      SHA="$(pr_head 2>/dev/null || git -C "$WT" rev-parse HEAD)"
      if [ -n "$(own_work "$SHA")" ]; then
        left="$left the worktree $WT and branch $BRANCH (they hold changes or commits of yours);"
      elif git -C "$ROOT" worktree remove "$WT"; then
        git -C "$ROOT" branch -q -D "$BRANCH" 2>/dev/null || true
      else
        left="$left the worktree $WT (git could not remove it: files of yours in it, or its data/ belongs to another user);"
      fi
    else
      git -C "$ROOT" worktree prune
      git -C "$ROOT" branch -q -D "$BRANCH" 2>/dev/null || true
    fi
    # the last preview: the proxy goes too, unless your own app uses it (compose.localhost.yml)
    if [ -z "$(docker ps -aq --filter label=jobhunt.preview)$(docker ps -aq --filter label=jobhunt.own)" ]; then
      proxy down || left="$left the proxy;"
      docker network rm "$NETWORK" >/dev/null 2>&1 || true
    fi
    [ -z "$left" ] || die "PR $N stopped, but these are left:$left"
    say "PR $N stopped and removed."
    ;;
  *) CODE=2 die "$USAGE" ;;
esac
