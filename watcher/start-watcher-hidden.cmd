@echo off
setlocal
rem Andrew 2026-12-03: "implement B2 and B3 as a dry run and gurantee A4 as a finalized check"
"%~dp0.venv\Scripts\python.exe" -B "%~dp0watcher_host.py" %*
exit /b %ERRORLEVEL%
