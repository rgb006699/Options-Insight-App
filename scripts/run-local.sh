#!/bin/zsh
# Runs one local server in the foreground. Used by the login agents in
# ~/Library/LaunchAgents/com.optionsinsight.{backend,web}.plist.
#   scripts/run-local.sh backend   -> http://localhost:8000
#   scripts/run-local.sh web       -> http://localhost:3000
set -e
ROOT="${0:A:h:h}"
export PATH="$HOME/.nvm/versions/node/v22.23.3/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin"
case "$1" in
  backend) cd "$ROOT/backend" && exec .venv/bin/uvicorn app.main:app --port 8000 ;;
  web)     cd "$ROOT/web" && exec npm run dev -- --port 3000 ;;
  *) echo "usage: $0 backend|web" >&2; exit 2 ;;
esac
