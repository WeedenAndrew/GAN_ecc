@echo off
rem Runs the cache helpers 7 service tests as Andrew (outside Codexs sandbox), written by Claude 2026-11-18.
rem Needs Docker Desktop running. Uses no model and no tokens. Output: research\handoffs\helper-tests.log
set LOG=%~dp0handoffs\helper-tests.log
cd /d "C:\Users\andre\Desktop\projects\custom_Database"
echo helper tests run at %DATE% %TIME% > "%LOG%"
tools\.venv-nitric\Scripts\python.exe tools\test_cache_helper.py >> "%LOG%" 2>&1
echo Exit code %ERRORLEVEL% >> "%LOG%"
echo.
type "%LOG%" | more
echo.
echo Done. Tell Claude the helper tests finished.
pause
