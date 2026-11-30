@echo off
rem Andrew 2026-11-29 10:13 PM: "implement caveman". Installs the Caveman skill (JuliusBrussee/caveman,
rem Apache-2.0) into the Overseer's own folder only, not globally, so GAN builder/tester runs and
rem Monday's comparison are unchanged. The global installer (proxy + hooks) waits until after Monday.
setlocal
cd /d "%~dp0herdr-overseer" || exit /b 1
echo Installing the Caveman skill into %CD% (project scope) ...
call npx --yes skills add JuliusBrussee/caveman
echo.
echo Exit code %ERRORLEVEL%. Restart both Overseer panes so they load it.
pause
