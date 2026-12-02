@echo off
rem The Overseer's restart command (watcher\restart_services.py): Andrew 2026-12-02 3:36 PM, "give the overseer a
rem command to restart the cache and vm from its service through a cmd". Usage: restart-services.cmd cache^|vm^|all [--dry-run]
rem The Overseer queues it as the checks restart-cache / restart-vm. Refuses (exit 2) while any job or lane is
rem running, or within 10 minutes of the last restart of the same target. The vm restart is only the gan-lab
rem distro (wsl --terminate gan-lab), never wsl --shutdown.
setlocal
set W=%~dp0
"%W%.venv\Scripts\python.exe" "%W%restart_services.py" %*
exit /b %ERRORLEVEL%
