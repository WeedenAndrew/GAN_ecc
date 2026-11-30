@echo off
rem Restart the job notifier once so it loads the new code (later edits reload by themselves).
rem Writes what it sees to watcher\state\job-notifier-probe.txt and its decisions to job-notifier.log.
setlocal
set W=%~dp0
set PY=%W%.venv\Scripts\python.exe
set PYW=%W%.venv\Scripts\pythonw.exe
if not exist "%PYW%" set PYW=%PY%
echo Stopping the running job notifier...
powershell -NoProfile -Command "Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like '*job_notifier.py*' -and $_.CommandLine -notlike '*--probe*' } | ForEach-Object { Write-Host ('  stopped pid ' + $_.ProcessId); Stop-Process -Id $_.ProcessId -Force }"
powershell -NoProfile -Command "(Get-Item '%W%state\job-notifier-alive.txt').LastWriteTime = [DateTime]'2000-01-01'" 2>nul
echo Probing the Overseer pane...
"%PY%" "%W%job_notifier.py" --probe
type "%W%state\job-notifier-probe.txt"
echo.
echo Starting the new notifier...
start "" /b "%PYW%" "%W%job_notifier.py"
timeout /t 12 /nobreak >nul
echo.
echo Last log lines:
powershell -NoProfile -Command "Get-Content '%W%state\job-notifier.log' -Tail 6"
echo.
pause
