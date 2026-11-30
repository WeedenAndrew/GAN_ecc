@echo off
setlocal
rem Andrew's own approval for the Claude Code job gan-lab-ready (Claude prepared it but cannot approve it).
set "J=%~dp0..\research\handoffs\gan-lab-ready"
type "%J%\CLAUDE-PROMPT.md"
echo.
echo Model: & type "%J%\claude-model"
echo.
choice /c YN /m "Approve this job to run now on Claude Code (auto mode, through the watcher)"
if errorlevel 2 (echo Not approved. Nothing changed. & pause & exit /b 1)
"%~dp0.venv\Scripts\python.exe" "%~dp0approve_job.py" gan-lab-ready --now || (echo Approval failed; nothing changed. & pause & exit /b 1)
echo The watcher's Claude lane picks it up within a minute. Its report lands in research\handoffs\gan-lab-ready\report.md.
pause
