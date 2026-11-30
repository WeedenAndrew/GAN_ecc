@echo off
setlocal
set "HERDR=%LOCALAPPDATA%\herdr\bin\v0.9.5\herdr.exe"
if not exist "%HERDR%" (
  where herdr.exe >nul 2>nul || exit /b 1
  set "HERDR=herdr.exe"
)
"%HERDR%" session attach gan-ecc
