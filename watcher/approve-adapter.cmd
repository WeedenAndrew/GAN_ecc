@echo off
setlocal
rem Andrew's approval for a language adapter: approve-adapter.cmd LANG (or double-click and type it).
rem Shows the adapter's hashed files and hash, asks Y/N, then signs that exact hash in
rem harness\adapters\approved-adapters.txt. A changed adapter is refused until signed again.
set "LANG_NAME=%~1"
if "%LANG_NAME%"=="" set /p "LANG_NAME=Adapter language under harness\adapters: "
set "A=%~dp0..\harness\adapters\%LANG_NAME%"
if not exist "%A%\adapter.toml" (echo No adapter %A% & pause & exit /b 1)
set "PY=%~dp0.venv\Scripts\python.exe"
echo ===== adapter.toml & type "%A%\adapter.toml" & echo.
"%PY%" "%~dp0approve_adapter.py" "%LANG_NAME%" > "%TEMP%\approve-adapter-%LANG_NAME%.txt" 2>&1
if errorlevel 1 (type "%TEMP%\approve-adapter-%LANG_NAME%.txt" & echo Could not read the adapter. & pause & exit /b 1)
type "%TEMP%\approve-adapter-%LANG_NAME%.txt"
set "SHA="
for /f "tokens=2" %%H in ('findstr /b /c:"sha256: " "%TEMP%\approve-adapter-%LANG_NAME%.txt"') do set "SHA=%%H"
if "%SHA%"=="" (echo No hash was computed. Nothing changed. & pause & exit /b 1)
choice /c YN /m "Admit adapter %LANG_NAME% at hash %SHA% for real runs"
if errorlevel 2 (echo Not approved. Nothing changed. & pause & exit /b 1)
echo %DATE% %TIME% approve-adapter %LANG_NAME% %SHA%>> "%~dp0state\approve-adapter.log"
"%PY%" "%~dp0approve_adapter.py" "%LANG_NAME%" --sign %SHA% >> "%~dp0state\approve-adapter.log" 2>&1
set "RC=%ERRORLEVEL%"
type "%~dp0state\approve-adapter.log" | more +0
if not "%RC%"=="0" (echo Approval failed with exit %RC%; see watcher\state\approve-adapter.log. & pause & exit /b 1)
pause
