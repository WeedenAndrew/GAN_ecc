@echo off
rem Dart round-loop drill plus the Python round-loop drill (no model calls). Claude, 2026-11-25.
cd /d "%~dp0"
set LOG=%~dp0dart-rounds-check.log
"C:\Program Files\Git\bin\bash.exe" drill-rounds-dart.sh harness/test_rounds.py -q > "%LOG%" 2>&1
type "%LOG%"
echo.
echo Done. Tell Claude "dart rounds done".
pause
