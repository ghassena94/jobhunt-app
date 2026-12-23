#!/bin/sh
# A shortcut for `docker compose` (not needed: `docker compose up` alone works everywhere).
#   ./docker.sh [up|logs|restart|stop|build|shell|status]   (default: up, then follow the logs)
#   up       build if needed, start in the background, follow the logs (Ctrl-C stops following, not the app)
#   restart  rebuild and restart after a code change      shell  a shell inside the container
set -e
cd "$(dirname "$0")"
mkdir -p data

cmd="${1:-up}"; [ $# -gt 0 ] && shift
case "$cmd" in
  up)      docker compose up -d --build "$@"
           echo "JobHunt → http://127.0.0.1:${JOBHUNT_PORT:-8765}/   (logs below; Ctrl-C leaves it running)"
           exec docker compose logs -f --tail 50 ;;
  logs)    exec docker compose logs -f --tail 200 "$@" ;;
  restart) docker compose up -d --build; exec docker compose logs -f --tail 50 ;;
  stop)    exec docker compose down "$@" ;;
  build)   exec docker compose build "$@" ;;
  shell)   exec docker compose exec jobhunt bash ;;
  status)  exec docker compose ps ;;
  *)       echo "usage: ./docker.sh [up|logs|restart|stop|build|shell|status]" >&2; exit 2 ;;
esac
