@echo off
rem Runs the research test gate once on this PC (no model calls). Claude, 2026-11-22.
cd /d "%~dp0"
"C:\Program Files\Git\bin\bash.exe" test/gate.sh baseline gate-check
echo.
echo Done. Tell Claude the table above, or just say "gate ok".
pause
