@echo off
rem Restart only the Watcher pane's universal watcher (watcher\refresh_watcher.py). Refuses (exit 2) while a
rem lane is busy or a READY job is open. --dry-run prints the plan; --after JOB waits up to 30 min for JOB's
rem DONE/STOPPED and an idle Claude lane first. Never touches the cache, notifier, Overview or Overseer.
rem Output is appended to watcher\state\refresh-watcher.log.
setlocal
set W=%~dp0
"%W%.venv\Scripts\python.exe" "%W%refresh_watcher.py" %*
exit /b %ERRORLEVEL%
