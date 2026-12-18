@echo off
rem Makes The Athlete Blueprint start when you log in to Windows, starts it now and opens it.
set "GR_DIR=%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -Command "$d=$env:GR_DIR; $s=(New-Object -ComObject WScript.Shell).CreateShortcut([Environment]::GetFolderPath('Startup') + '\George Runs.lnk'); $s.TargetPath='wscript.exe'; $s.Arguments=[char]34 + $d + 'start-hidden.vbs' + [char]34; $s.WorkingDirectory=$d; $s.Save()"
if errorlevel 1 (
  echo Could not create the Startup shortcut.
  pause
  exit /b 1
)
echo Startup shortcut created: The Athlete Blueprint will start when you log in.
echo Starting it now (can take up to a minute)...
wscript "%GR_DIR%start-hidden.vbs"
powershell -NoProfile -Command "for ($i = 0; $i -lt 60; $i++) { try { Invoke-WebRequest -UseBasicParsing -TimeoutSec 2 'http://127.0.0.1:5000/' | Out-Null; exit 0 } catch { Start-Sleep 1 } }; exit 1"
if errorlevel 1 (
  echo.
  echo The Athlete Blueprint didn't start. Last lines of george-runs.log:
  echo ------------------------------------------------------------
  powershell -NoProfile -Command "Get-Content -Tail 25 '%GR_DIR%..\george-runs.log'"
  echo ------------------------------------------------------------
  pause
  exit /b 1
)
echo Running at http://localhost:5000
start "" http://localhost:5000
timeout /t 3 >nul
