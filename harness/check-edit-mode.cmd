@echo off
rem Edit mode: every edit test and drill (no model calls). Claude, 2026-11-25.
cd /d "%~dp0"
set LOG=%~dp0edit-mode-check.log
"C:\Program Files\Git\bin\bash.exe" drill-edit-dart.sh -q > "%LOG%" 2>&1
type "%LOG%"
echo.
echo Done. Tell Claude "edit mode done".
pause
