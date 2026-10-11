#!/bin/zsh
set -euo pipefail
umask 077

repo_dir="$(cd -- "$(dirname -- "$0")/.." && pwd)"
uv_bin="${UV_BIN:-$HOME/.local/bin/uv}"
if [[ ! -x "$uv_bin" ]]; then
  print -u2 "Missing uv executable: $uv_bin"
  exit 1
fi

cd "$repo_dir"
if [[ ! -f backend/.env ]]; then
  cp .env.example backend/.env
  chmod 600 backend/.env
else
  for setting in \
    'ANTHROPIC_API_KEY=' \
    'ANTHROPIC_EFFORT_INGEST=low' \
    'ANTHROPIC_EFFORT_CHAT=medium' \
    'ANTHROPIC_EFFORT_DEEP=high' \
    'ANTHROPIC_EFFORT_ROUTER=high' \
    'BOOK_CONTEXT_MAX_TOKENS=800000' \
    'BOOK_BRANCH_MODE=select' \
    'OPENAI_REASONING_EFFORT_INGEST=high' \
    'OPENAI_REASONING_EFFORT_CHAT=low' \
    'OPENAI_REASONING_EFFORT_DEEP=high' \
    'OPENAI_REASONING_EFFORT_ROUTER=none' \
    'OPENAI_SERVICE_TIER_CHAT=default' \
    'ROUTER_TIMEOUT_S=3' \
    'CHAT_MAX_OUTPUT_TOKENS=1200'; do
    name="${setting%%=*}"
    if ! grep -q "^${name}=" backend/.env; then
      print -- "$setting" >> backend/.env
      print "Added setting: $name"
    fi
  done
  chmod 600 backend/.env
fi
mkdir -p data
chmod 700 data
if ! git check-ignore -q backend/.env || ! git check-ignore -q data/; then
  print -u2 'backend/.env and data/ must be ignored by Git.'
  exit 1
fi

"$uv_bin" sync --python 3.12 --extra test
if [[ -f frontend/package.json ]]; then
  if [[ -f frontend/package-lock.json ]]; then
    npm --prefix frontend ci
  else
    npm --prefix frontend install
  fi
fi
print 'Setup complete. Add API keys to backend/.env only when you choose a real provider.'
