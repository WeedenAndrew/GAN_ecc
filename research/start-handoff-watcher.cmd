@echo off
rem Starts the handoff watcher in Git Bash (written by Claude, 2026-11-18). It runs APPROVED chunked Codex
rem handoff jobs (a folder in research\handoffs with common.md, part-NN.md and a READY file, whose sha256 is in
rem research\handoffs\approved-jobs.txt), one fresh session per part, and waits out usage limits. Close the
rem window to stop it. Log: research\handoffs\_handoff-watch.log
cd /d "%~dp0.."
if not exist "C:\Program Files\Git\bin\bash.exe" (
  echo Git Bash was not found at C:\Program Files\Git\bin\bash.exe
  pause
  exit /b 1
)
"C:\Program Files\Git\bin\bash.exe" research/handoff-watch.sh
echo.
echo The handoff watcher stopped. Press a key to close this window.
pause >nul
