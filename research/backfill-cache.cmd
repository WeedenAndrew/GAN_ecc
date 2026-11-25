@echo off
rem Backfills earlier runs' findings into the research cache, as Andrew (written by Claude, 2026-11-18). No model calls.
rem Needs Docker Desktop and the cache service (started by start-watcher.cmd). Log: handoffs\backfill.log
cd /d "%~dp0"
echo backfill run at %DATE% %TIME% > handoffs\backfill.log
set CACHE_TIMEOUT=60
echo (write timeout raised to 60 s for this backfill) >> handoffs\backfill.log
"C:\Users\andre\AppData\Local\Python\pythoncore-3.15-64\python.exe" research_cache_mcp.py backfill runs >> handoffs\backfill.log 2>&1
echo Exit %ERRORLEVEL% >> handoffs\backfill.log
type handoffs\backfill.log
echo.
echo Done. Tell Claude.
pause
