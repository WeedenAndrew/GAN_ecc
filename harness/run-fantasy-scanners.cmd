@echo off
rem The with-scanners arm of the scanner comparison (docs/plans/scanner-comparison.md), launched exactly like
rem the Goblin-Flip baseline (run-goblin-baseline.cmd): real models, you answer the sign-offs at this window.
rem Same loop and pins as the baseline, plus the scanners: GAN_SCANNERS=1, builder pinned to gpt-6.1-sol.
rem Double-clicking this is your go for the run. Claude, 2026-11-30.
cd /d "%~dp0.."
set "GAN_SCANNERS=1"
set "BUILDER_MODEL=gpt-6.1-sol"
echo Builder %BUILDER_MODEL%, GAN_SCANNERS=%GAN_SCANNERS%
echo === blackjack-double-down ===
"C:\Program Files\Git\bin\bash.exe" harness/rounds.sh harness/specs/blackjack-double-down
echo.
echo === blackjack-split ===
"C:\Program Files\Git\bin\bash.exe" harness/rounds.sh harness/specs/blackjack-split
echo.
echo Done. Tell the Overseer or Claude "fantasy runs done"; each run's rounds.json, ledger.txt and preflight.json hold the numbers.
pause
