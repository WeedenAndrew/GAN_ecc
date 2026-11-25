@echo off
rem Starts the research watcher in Git Bash (not WSL), from GAN_ecc. Double-click to run;
rem close this window to stop the watcher. Written by Claude, 2026-11-17.
rem RESEARCH_CACHE_SERVICE=0 disables automatic cache startup.
if not "%RESEARCH_CACHE_SERVICE%"=="0" (
  "%~dp0..\..\custom_Database\tools\.venv-nitric\Scripts\python.exe" "%~dp0..\..\custom_Database\tools\cache_helper.py" ping >nul 2>&1
  if errorlevel 1 (
    call "%~dp0rotate-nitric-history.cmd"
    start "Andrew research cache" /min /D "%~dp0..\..\custom_Database\tools\cache-service" cmd /k nitric start --no-browser
  )
)
cd /d "%~dp0.."
if not exist "C:\Program Files\Git\bin\bash.exe" (
  echo Git Bash was not found at C:\Program Files\Git\bin\bash.exe
  pause
  exit /b 1
)
"C:\Program Files\Git\bin\bash.exe" research/watch.sh
echo.
echo The watcher stopped. Press a key to close this window.
pause >nul
