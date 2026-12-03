@echo off
setlocal
rem Restarts GAN watchers and Overseer/MCP chat, syncs the harness, then restores the panes.
rem Andrew: "yes and establish in the forefront of the gan_ecc repo a Gan_Herd restart cmd".
rem Andrew 2026-12-03: "implement B2 and B3 as a dry run and gurantee A4 as a finalized check"
rem The Python restart reads GAN_WATCHER_PANE and handles --dry-run.
if /i "%~1"=="--dry-run" (
  "%~dp0watcher\.venv\Scripts\python.exe" -B "%~dp0watcher\restart_gan.py" %* --from-restart-cmd
  goto :result
)
"%~dp0watcher\.venv\Scripts\python.exe" "%~dp0watcher\restart_gan.py" %*
:result
set "RESULT=%ERRORLEVEL%"
if "%~1"=="" pause
exit /b %RESULT%
