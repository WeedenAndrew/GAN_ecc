@echo off
setlocal
rem The single GAN_ecc startup (Andrew 2026-11-29 10:40 PM: "make the herdr startup a single .cmd").
rem In the background, watcher\start_gan_panes.py waits for the gan-ecc session, starts the research cache,
rem then any empty pane (Watcher, Overview, Overseer); this window attaches to the session.
rem Safe to run again: running panes are left alone, the cache is only started if it does not answer.
set "W=%~dp0watcher\"
set "HERDR=%LOCALAPPDATA%\herdr\bin\v0.9.5\herdr.exe"
if /i "%~1"=="--dry-run" (
  echo Would set the console title to Gan_Herd before attach.
  echo Would run watcher\update_clis.py synchronously: Claude Code, then Codex, if idle and detached.
  echo Would start GAN_ecc pane starter in the background: cache, harness sync, then empty panes.
  echo Would attach herdr to gan-ecc only if a window is not already attached.
  exit /b 0
)
if not exist "%HERDR%" (
  where herdr.exe >nul 2>nul || (echo herdr not found & pause & exit /b 1)
  set "HERDR=herdr.exe"
)
rem Andrew 2026-12-02: "...auto update of both claude code and codex upon startup of the Gan_Herd window..."
"%W%.venv\Scripts\python.exe" -B "%W%update_clis.py"
start "GAN_ecc pane starter" /min "%W%.venv\Scripts\python.exe" "%W%start_gan_panes.py"
rem 2026-11-30 (Andrew: "if there already exists a window it wont open a new one"): if a herdr client is
rem already attached to gan-ecc, only start the cache and empty panes (above) and open no second window.
powershell -NoProfile -Command "if (Get-CimInstance Win32_Process -Filter \"Name='herdr.exe'\" | Where-Object { ($_.CommandLine -replace [char]34) -match '\battach\s+gan-ecc(?:\s|$)|\s--session(?:=|\s+)gan-ecc\s*$' }) { exit 0 } else { exit 1 }"
if not errorlevel 1 (
  echo The gan-ecc window is already open: started the cache and any empty panes there, no new window.
  timeout /t 3 >nul
  exit /b 0
)
title Gan_Herd
"%HERDR%" session attach gan-ecc
