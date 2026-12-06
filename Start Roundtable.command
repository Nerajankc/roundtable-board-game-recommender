#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"

# Prefer a project environment, then an available Python 3.11+ interpreter.
if [[ ! -x .venv/bin/python ]]; then
  roundtable_python=""
  for candidate in python3.13 python3.12 python3.11 python3 "$HOME/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3"; do
    if command -v "$candidate" >/dev/null 2>&1 && "$candidate" -c 'import sys; raise SystemExit(sys.version_info < (3, 11))' >/dev/null 2>&1; then
      roundtable_python="$candidate"
      break
    fi
  done
  if [[ -z "$roundtable_python" ]]; then
    echo "Python 3.11 or newer is required. Install Python, then run this launcher again."
    exit 1
  fi
  "$roundtable_python" -m venv .venv
fi

if ! .venv/bin/python -c 'import fastapi, uvicorn' >/dev/null 2>&1; then
  .venv/bin/python -m pip install -r requirements.txt
fi
echo "Roundtable: http://127.0.0.1:8765"
echo "Keep this terminal open. Press Ctrl+C to stop."
exec .venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8765
