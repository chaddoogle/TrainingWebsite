@echo off
rem Makes George Runs start when you log in to Windows, and starts it now.
set "GR_DIR=%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -Command "$d=$env:GR_DIR; $s=(New-Object -ComObject WScript.Shell).CreateShortcut([Environment]::GetFolderPath('Startup') + '\George Runs.lnk'); $s.TargetPath='wscript.exe'; $s.Arguments=[char]34 + $d + 'start-hidden.vbs' + [char]34; $s.WorkingDirectory=$d; $s.Save()"
if errorlevel 1 (
  echo Could not create the Startup shortcut.
  pause
  exit /b 1
)
echo George Runs will now start when you log in.
wscript "%GR_DIR%start-hidden.vbs"
timeout /t 5 >nul
start "" http://localhost:5000
