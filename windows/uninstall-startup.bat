@echo off
rem Stops George Runs starting when you log in (doesn't stop it if it's running now).
del "%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\George Runs.lnk" 2>nul
echo George Runs will no longer start when you log in.
pause
