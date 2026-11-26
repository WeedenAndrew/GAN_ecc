@echo off
rem Stops the old handoff, research and checks watcher processes that outlived their windows. Claude, 2026-11-25.
cd /d "%~dp0"
"C:\Program Files\Git\bin\bash.exe" stop-old-watchers.sh
pause
