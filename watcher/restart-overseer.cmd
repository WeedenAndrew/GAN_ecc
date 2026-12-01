@echo off
rem The established Overseer-only restart (watcher\restart_overseer.py). A signed Claude-lane job may run it.
rem Restarts only the Overseer chat pane, on the same provider. Refuses (exit 2) unless that chat is idle
rem at an empty prompt. --dry-run prints what it would do. It never touches the watcher, the notifier,
rem the cache, the Overview or Watcher panes, or restart_gan.py.
setlocal
set W=%~dp0
"%W%.venv\Scripts\python.exe" "%W%restart_overseer.py" %*
exit /b %ERRORLEVEL%
