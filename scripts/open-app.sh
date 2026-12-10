#!/bin/zsh
# Finder launcher: start the local server if it is not answering, then open it in the browser.
# Logs go to ~/Library/Logs/BookStudy/app.log so no Terminal window is needed.
set -euo pipefail
umask 077

# --no-browser: only make sure the server is running (the desktop app shows it in its own window).
no_browser=0
[[ "${1:-}" == "--no-browser" ]] && no_browser=1

# Finder starts apps with a minimal PATH, so add where uv and Node are usually installed.
export PATH="$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin"

repo_dir="$(cd -- "$(dirname -- "$0")/.." && pwd)"
log_dir="$HOME/Library/Logs/BookStudy"
if [[ ! -d "$log_dir" && -d "$HOME/Library/Logs/BookStudyAssistant" ]]; then
  log_dir="$HOME/Library/Logs/BookStudyAssistant"
fi
log_file="$log_dir/app.log"
mkdir -p "$log_dir"

port="$(sed -n 's/^APP_PORT=//p' "$repo_dir/backend/.env" 2>/dev/null | tail -1)"
port="${port:-8765}"
url="http://127.0.0.1:$port"

# Show a dialog and stop; used because Finder hides stdout.
fail() {
  /usr/bin/osascript -e "display alert \"Book Study\" message \"$1\" as critical" >/dev/null 2>&1 || true
  exit 1
}

is_up() {
  /usr/bin/curl -fsS -m 2 "$url/api/health" >/dev/null 2>&1
}

if ! is_up; then
  print "$(date '+%F %T') starting server on port $port" >>"$log_file"
  "$repo_dir/scripts/start.sh" >>"$log_file" 2>&1 </dev/null &
  server_pid=$!
  # First run may install dependencies and build the frontend, so allow several minutes.
  for _ in {1..300}; do
    is_up && break
    if ! kill -0 "$server_pid" 2>/dev/null; then
      fail "Server stopped during startup. See $log_file (port $port may be used by another app)."
    fi
    sleep 1
  done
  is_up || fail "Server did not answer within 5 minutes. See $log_file"
fi

(( no_browser )) || /usr/bin/open "$url"
