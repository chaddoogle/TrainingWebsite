#!/usr/bin/env bash
# Runs George Runs inside WSL (http://localhost:5000). Started at Windows login by the
# "George Runs (WSL).vbs" file that install-startup-wsl.sh puts in the Startup folder.
# Runs in the foreground on purpose: the hidden wsl.exe that started it keeps WSL alive.
cd "$(dirname "$0")/.." || exit 1
LOG=george-runs.log
if pgrep -f "python[0-9.]* app.py" >/dev/null; then
  echo "===== $(date '+%F %T')  already running, not starting another" >> "$LOG"; exit 0
fi
PY=""
for p in venv/bin/python .venv/bin/python python3 python; do
  if command -v "$p" >/dev/null 2>&1 && "$p" -c "import flask" >/dev/null 2>&1; then PY="$p"; break; fi
done
echo "" >> "$LOG"
echo "===== $(date '+%F %T')  starting in $PWD with: ${PY:-none}" >> "$LOG"
if [ -z "$PY" ]; then
  echo "ERROR: no Python with Flask found. Run: pip install -r requirements.txt" >> "$LOG"; exit 1
fi
export PYTHONUNBUFFERED=1
"$PY" app.py >> "$LOG" 2>&1
echo "===== stopped, exit code $?" >> "$LOG"
