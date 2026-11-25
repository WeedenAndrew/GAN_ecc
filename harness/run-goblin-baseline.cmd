@echo off
rem Goblin-Flip baseline runs through GAN_ecc (real models; you answer the sign-offs). Claude, 2026-11-25.
rem The scanners baseline: each run records rounds, tokens (ledger.txt) and your sign-offs.
cd /d "%~dp0.."
echo === goblin-stage-ladder ===
"C:\Program Files\Git\bin\bash.exe" harness/rounds.sh harness/specs/goblin-stage-ladder
echo.
echo === goblin-dwarf-dice ===
"C:\Program Files\Git\bin\bash.exe" harness/rounds.sh harness/specs/goblin-dwarf-dice
echo.
echo Done. Tell Claude "goblin runs done".
pause
