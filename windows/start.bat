@echo off
rem Starts George Runs (http://localhost:5000). Output goes to george-runs.log in the project folder.
cd /d "%~dp0.."
set "PY=python"
if exist "venv\Scripts\python.exe" set "PY=venv\Scripts\python.exe"
if exist ".venv\Scripts\python.exe" set "PY=.venv\Scripts\python.exe"
"%PY%" app.py >> george-runs.log 2>&1
