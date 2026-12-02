#!/usr/bin/env bash
# Starts the app's MCP server (mcp_server.py) over stdio for Claude Code / the Claude desktop app.
# Same Python choice as windows/start-wsl.sh: GEORGE_RUNS_PYTHON, else a venv in this folder, else python3.
cd "$(dirname "$0")/.." || exit 1
for p in ${GEORGE_RUNS_PYTHON:-} venv/bin/python .venv/bin/python .venv-wsl/bin/python env/bin/python \
         $(find . -maxdepth 3 -path '*/bin/python' -not -path './node_modules/*' 2>/dev/null) python3 python; do
  if command -v "$p" >/dev/null 2>&1 && "$p" -c "import requests" >/dev/null 2>&1; then
    exec "$p" -u mcp_server.py
  fi
done
echo "No Python with the app's requirements found (pip install -r requirements.txt)" >&2
exit 1
