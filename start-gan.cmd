@echo off
setlocal
rem The single GAN_ecc startup (Andrew 2026-11-29 10:40 PM: "make the herdr startup a single .cmd").
rem In the background, watcher\start_gan_panes.py waits for the gan-ecc session, starts the research cache,
rem then any empty pane (Watcher, Overview, Overseer); this window attaches to the session.
rem Safe to run again: running panes are left alone, the cache is only started if it does not answer.
set "W=%~dp0watcher\"
set "HERDR=%LOCALAPPDATA%\herdr\bin\v0.9.5\herdr.exe"
if not exist "%HERDR%" (
  where herdr.exe >nul 2>nul || (echo herdr not found & pause & exit /b 1)
  set "HERDR=herdr.exe"
)
start "GAN_ecc pane starter" /min "%W%.venv\Scripts\python.exe" "%W%start_gan_panes.py"
"%HERDR%" session attach gan-ecc
