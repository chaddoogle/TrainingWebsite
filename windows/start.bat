@echo off
rem Starts The Athlete Blueprint (http://localhost:5000). Output goes to george-runs.log in the project folder.
cd /d "%~dp0.."
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8

rem Use the first Python that actually has Flask installed (venv first; skips the Microsoft Store stub)
set "PY="
for %%P in ("venv\Scripts\python.exe" ".venv\Scripts\python.exe" "python" "py") do (
  if not defined PY (
    %%~P -c "import flask" >nul 2>&1 && set "PY=%%~P"
  )
)
echo.>> george-runs.log
echo ===== %date% %time%  starting in %cd% with: %PY%>> george-runs.log
if not defined PY (
  echo ERROR: no Python with Flask found. In this folder run:  python -m pip install -r requirements.txt>> george-runs.log
  exit /b 1
)
%PY% app.py >> george-runs.log 2>&1
echo ===== stopped, exit code %errorlevel%>> george-runs.log
