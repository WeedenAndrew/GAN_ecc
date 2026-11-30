@echo off
setlocal
rem Restarts GAN watchers and Overseer/MCP chat, syncs the harness, then restores the panes.
rem Andrew: "yes and establish in the forefront of the gan_ecc repo a Gan_Herd restart cmd".
"%~dp0watcher\.venv\Scripts\python.exe" "%~dp0watcher\restart_gan.py" %*
set "RESULT=%ERRORLEVEL%"
if "%~1"=="" pause
exit /b %RESULT%
