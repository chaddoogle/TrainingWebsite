#!/usr/bin/env bash
# Runs The Athlete Blueprint inside WSL (http://localhost:5000). Started at Windows login by the
# "George Runs (WSL).vbs" file that install-startup-wsl.sh puts in the Startup folder.
# Runs in the foreground on purpose: the hidden wsl.exe that started it keeps WSL alive.
cd "$(dirname "$0")/.." || exit 1
LOG=george-runs.log
if pgrep -f "python[0-9.]* app.py" >/dev/null; then
  echo "===== $(date '+%F %T')  already running, not starting another" >> "$LOG"; exit 0
fi
# Which Python: GEORGE_RUNS_PYTHON if set, else any virtual environment in this folder
# (venv, .venv, env, ...), else python3/python on your normal PATH — the first one with Flask.
PY=""
CANDIDATES="${GEORGE_RUNS_PYTHON:-} venv/bin/python .venv/bin/python env/bin/python .env/bin/python \
  $(find . -maxdepth 3 -path '*/bin/python' -not -path './node_modules/*' 2>/dev/null) python3 python"
for p in $CANDIDATES; do
  if command -v "$p" >/dev/null 2>&1 && "$p" -c "import flask" >/dev/null 2>&1; then PY="$p"; break; fi
done
echo "" >> "$LOG"
echo "===== $(date '+%F %T')  starting in $PWD with: ${PY:-none}" >> "$LOG"
if [ -z "$PY" ]; then
  {
    echo "ERROR: no Python with Flask found. Tried: $CANDIDATES"
    echo "python3 here is: $(command -v python3 || echo missing)"
    echo "Fix: run  python3 -m pip install -r requirements.txt  (inside your venv if you use one),"
    echo "or put  export GEORGE_RUNS_PYTHON=/full/path/to/python  in ~/.profile"
  } >> "$LOG"
  exit 1
fi
export PYTHONUNBUFFERED=1
"$PY" app.py >> "$LOG" 2>&1
echo "===== stopped, exit code $?" >> "$LOG"
