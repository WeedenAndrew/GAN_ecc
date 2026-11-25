@echo off
rem Starts (or restarts) only the research cache service, without the research watcher (written by Claude,
rem 2026-11-19). Close the old "Andrew research cache" window first. Needs Docker Desktop running.
call "%~dp0rotate-nitric-history.cmd"
start "Andrew research cache" /min /D "%~dp0..\..\custom_Database\tools\cache-service" cmd /k nitric start --no-browser
echo Cache service starting in a minimized window. Waiting 45 seconds, then checking it answers ...
timeout /t 45 /nobreak >nul
"%~dp0..\..\custom_Database\tools\.venv-nitric\Scripts\python.exe" "%~dp0..\..\custom_Database\tools\cache_helper.py" ping
if errorlevel 1 (echo NOT answering yet. Wait a minute and run the backfill anyway, or tell Claude.) else (echo The cache service answers. Now run backfill-cache.cmd.)
pause
