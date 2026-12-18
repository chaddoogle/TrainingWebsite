#!/usr/bin/env bash
# Run from WSL:  bash windows/install-startup-wsl.sh
# Makes The Athlete Blueprint start (hidden) when you log in to Windows, and starts it now.
# Undo:          bash windows/install-startup-wsl.sh --remove
set -e
REPO="$(cd "$(dirname "$0")/.." && pwd)"
DISTRO="${WSL_DISTRO_NAME:?Run this from inside WSL}"
APPDATA_WIN="$(cmd.exe /c 'echo %APPDATA%' 2>/dev/null | tr -d '\r')"
STARTUP="$(wslpath "$APPDATA_WIN")/Microsoft/Windows/Start Menu/Programs/Startup"
VBS="$STARTUP/George Runs (WSL).vbs"

if [ "$1" = "--remove" ]; then
  rm -f "$VBS"; echo "Removed: The Athlete Blueprint will no longer start when you log in."; exit 0
fi

chmod +x "$REPO/windows/start-wsl.sh"
printf '%s\r\n' \
  "' Starts The Athlete Blueprint inside WSL ($DISTRO) with no window. Made by windows/install-startup-wsl.sh" \
  "CreateObject(\"WScript.Shell\").Run \"wsl.exe -d $DISTRO --cd $REPO -- bash -l ./windows/start-wsl.sh\", 0, False" \
  > "$VBS"
echo "Startup file created: $VBS"
echo "The Athlete Blueprint will start when you log in to Windows."

if pgrep -f "python[0-9.]* app.py" >/dev/null; then
  echo "It's already running here; restart it to pick up new code (pkill -f 'python.*app.py')."
else
  echo "Starting it now..."
  wscript.exe "$(wslpath -w "$VBS")" || true
  for i in $(seq 1 60); do
    if curl -s -o /dev/null http://127.0.0.1:5000/; then echo "Running at http://localhost:5000"; exit 0; fi
    sleep 1
  done
  echo "It didn't start. Last lines of george-runs.log:"; tail -n 8 "$REPO/george-runs.log" 2>/dev/null
  exit 1
fi
