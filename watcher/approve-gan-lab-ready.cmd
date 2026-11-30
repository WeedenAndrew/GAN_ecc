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
"%~dp0.venv\Scripts\python.exe" -c "import sys,datetime; sys.path.insert(0, r'%~dp0'); import universal as u; from pathlib import Path; d=Path(r'%J%'); sha=u.claude_sha(d); line=f'{sha}  gan-lab-ready  {datetime.datetime.now():%%Y-%%m-%%d %%H:%%M} route:claude (Andrew approved with approve-gan-lab-ready.cmd)'; open(u.APPROVED,'a',encoding='utf-8').write(line+'\n'); (d/'READY').touch(); print('Approved:', line)"
echo The watcher's Claude lane picks it up within a minute. Its report lands in research\handoffs\gan-lab-ready\report.md.
pause
