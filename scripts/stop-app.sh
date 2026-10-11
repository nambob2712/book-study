#!/bin/zsh
# Finder stop button: stop the server started from this repo. Other processes on the port are left alone.
set -euo pipefail

export PATH="$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin"

repo_dir="$(cd -- "$(dirname -- "$0")/.." && pwd)"
port="$(sed -n 's/^APP_PORT=//p' "$repo_dir/backend/.env" 2>/dev/null | tail -1)"
port="${port:-8765}"

pid="$(/usr/sbin/lsof -nP -tiTCP:"$port" -sTCP:LISTEN | /usr/bin/head -1 || true)"
if [[ -z "$pid" ]]; then
  /usr/bin/osascript -e 'display notification "Server is not running." with title "Book Keeper"' >/dev/null 2>&1 || true
  exit 0
fi

owner="$(/bin/ps -p "$pid" -o command= || true)"
if [[ "$owner" != *"$repo_dir/backend"* ]]; then
  /usr/bin/osascript -e "display alert \"Book Keeper\" message \"Port $port is used by another process. Not stopped.\" as critical" >/dev/null 2>&1 || true
  exit 1
fi

kill -TERM "$pid"
for _ in {1..20}; do
  if ! kill -0 "$pid" 2>/dev/null; then
    /usr/bin/osascript -e 'display notification "Server stopped." with title "Book Keeper"' >/dev/null 2>&1 || true
    exit 0
  fi
  sleep 0.5
done
/usr/bin/osascript -e "display alert \"Book Keeper\" message \"Server did not stop after 10 seconds (PID $pid).\" as critical" >/dev/null 2>&1 || true
exit 1
