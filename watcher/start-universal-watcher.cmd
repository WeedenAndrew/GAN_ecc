@echo off
rem Starts the GAN_ecc universal watcher: one window replaces the handoff, research and checks watchers.
rem Close the old watcher windows when you like; until then their locks keep each job from running twice.
cd /d "%~dp0.."
if not exist watcher\.venv\Scripts\python.exe (
  python -m venv watcher\.venv
  watcher\.venv\Scripts\python.exe -m pip install -q -r watcher\requirements.txt
)
echo The watcher writes to watcher\state\universal.log, not this window. Do not click inside it.
watcher\.venv\Scripts\python.exe watcher\universal.py
pause
