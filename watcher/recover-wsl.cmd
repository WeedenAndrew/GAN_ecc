@echo off
setlocal
rem 2026-11-29: Docker Desktop failed with Wsl/0x8007000e (not enough memory) while gan-lab was being set up.
rem All WSL distros share one VM: restart it cleanly, bring Docker back, then finish gan-lab and the panes.
echo Stopping all WSL distros (Docker Desktop's included) ...
wsl --shutdown
timeout /t 8 /nobreak >nul
echo Starting Docker Desktop ...
if exist "%ProgramFiles%\Docker\Docker\Docker Desktop.exe" start "" "%ProgramFiles%\Docker\Docker\Docker Desktop.exe"
echo Waiting for Docker to answer (up to 3 minutes) ...
set /a n=0
:wait
docker info --format "{{.ServerVersion}}" >nul 2>nul && goto docker_up
set /a n+=1
if %n% geq 36 (echo Docker did not come back. Close other heavy apps and run this again. & pause & exit /b 1)
timeout /t 5 /nobreak >nul
goto wait
:docker_up
echo Docker is up.
call "%~dp0setup-gan-lab-wsl.cmd"
echo Restarting the cache and any empty panes ...
call "%~dp0..\start-gan.cmd"
