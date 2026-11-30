@echo off
setlocal
rem Andrew's approval for any staged handoff job: approve-job.cmd JOB (or double-click and type the name).
rem Shows the job's files, asks Y/N, then signs its exact hash in research\handoffs\approved-jobs.txt.
set "JOB=%~1"
if "%JOB%"=="" set /p "JOB=Job folder name under research\handoffs: "
set "J=%~dp0..\research\handoffs\%JOB%"
if not exist "%J%\" (echo No job folder %J% & pause & exit /b 1)
for %%F in (model sandbox claude-model common.md part-01.md part-02.md part-03.md CLAUDE-PROMPT.md) do if exist "%J%\%%F" (echo ===== %%F & type "%J%\%%F" & echo.)
choice /c YN /m "Approve job %JOB%"
if errorlevel 2 (echo Not approved. Nothing changed. & pause & exit /b 1)
set "NOW="
choice /c YN /m "Run it now instead of waiting for a schedule"
if not errorlevel 2 set "NOW=--now"
echo %DATE% %TIME% approve %JOB% %NOW%>> "%~dp0state\approve-job.log"
"%~dp0.venv\Scripts\python.exe" "%~dp0approve_job.py" "%JOB%" %NOW% >> "%~dp0state\approve-job.log" 2>&1
set "RC=%ERRORLEVEL%"
type "%~dp0state\approve-job.log" | more +0
if not "%RC%"=="0" (echo Approval failed with exit %RC%; see watcher\state\approve-job.log. & pause & exit /b 1)
pause
