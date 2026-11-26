@echo off
rem Rerun after the 2026-11-25 fixes: chunker + scanners + the scanners round drill, then the Python round drill (stall included), timed. Claude.
cd /d "%~dp0"
set LOG=%~dp0scanners-check.log
"C:\Program Files\Git\bin\bash.exe" drill-scanners.sh harness/test_rounds.py -q --durations=8 > "%LOG%" 2>&1
type "%LOG%"
echo.
echo Done. Tell Claude "scanners check done".
pause
