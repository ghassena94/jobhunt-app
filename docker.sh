#!/bin/sh
# JobHunt in Docker. ./docker.sh [up|logs|restart|stop|build|shell|status]   (default: up, then follow the logs)
#   up       build if needed, start in the background, follow the logs (Ctrl-C stops following, not the app)
#   logs     follow the logs (all of them: ./docker.sh logs --since 1h)
#   restart  pick up a code change    build  rebuild after pyproject.toml / uv.lock changed
set -e
cd "$(dirname "$0")"
JOBHUNT_APP_DIR="$(pwd -P)"
JOBHUNT_PARENT_DIR="$(dirname "$JOBHUNT_APP_DIR")"
export JOBHUNT_APP_DIR JOBHUNT_PARENT_DIR
mkdir -p "$HOME/.jobhunt"
[ -f "$HOME/.gitconfig" ] || touch "$HOME/.gitconfig"

cmd="${1:-up}"; [ $# -gt 0 ] && shift
case "$cmd" in
  up)      docker compose up -d --build "$@"
           echo "JobHunt → http://127.0.0.1:${JOBHUNT_PORT:-8765}/   (logs below; Ctrl-C leaves it running)"
           exec docker compose logs -f --tail 50 ;;
  logs)    exec docker compose logs -f --tail 200 "$@" ;;
  restart) docker compose restart; exec docker compose logs -f --tail 50 ;;
  stop)    exec docker compose down "$@" ;;
  build)   exec docker compose build "$@" ;;
  shell)   exec docker compose exec jobhunt bash ;;
  status)  exec docker compose ps ;;
  *)       echo "usage: ./docker.sh [up|logs|restart|stop|build|shell|status]" >&2; exit 2 ;;
esac
