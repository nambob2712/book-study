#!/bin/zsh
set -euo pipefail
umask 077

repo_dir="$(cd -- "$(dirname -- "$0")/.." && pwd)"
cd "$repo_dir"
if [[ ! -x .venv/bin/python || ! -f backend/.env || ! -d frontend/node_modules ]]; then
  "$repo_dir/scripts/setup.sh"
fi

if [[ ! -f frontend/web-out/index.html ]] || find frontend/src frontend/scripts frontend/public frontend/index.html frontend/package.json frontend/package-lock.json -type f -newer frontend/web-out/index.html -print -quit | /usr/bin/grep -q .; then
  npm --prefix frontend run build
fi

port="$(PYTHONPATH="$repo_dir/backend" .venv/bin/python -c 'from app.config import Settings; print(Settings.from_env().app_port)')"
if [[ ! "$port" =~ ^[0-9]+$ ]]; then
  print -u2 'APP_PORT must be a valid integer.'
  exit 1
fi
pid="$(/usr/sbin/lsof -nP -tiTCP:"$port" -sTCP:LISTEN | /usr/bin/head -1 || true)"
if [[ -n "$pid" ]]; then
  owner="$(/bin/ps -p "$pid" -o command= || true)"
  if [[ "$owner" == *"$repo_dir/backend"* ]]; then
    print "Book Keeper is already running at http://127.0.0.1:$port (PID $pid)."
    exit 0
  fi
  print -u2 "Port $port is used by PID $pid: $owner"
  exit 1
fi

print "Book Keeper: http://127.0.0.1:$port"
print 'Keep this Terminal window open. Press Ctrl+C to stop the server.'
exec .venv/bin/python -m uvicorn app.api:app --host 127.0.0.1 --port "$port" --app-dir "$repo_dir/backend"
