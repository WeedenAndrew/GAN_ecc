@echo off
rem Proves the Dart grader on this PC (no model calls). Claude, 2026-11-25.
cd /d "%~dp0"
set LOG=%~dp0dart-grader-check.log
set BASH="C:\Program Files\Git\bin\bash.exe"
echo === 1. unit tests: dart grader, ratchet, ifc, spec_check === > "%LOG%"
.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider test_dart_grade.py test_ratchet.py test_ifc_check.py test_spec_check.py >> "%LOG%" 2>&1
echo === 2. python stub, must print 4 / 1 / 2 === >> "%LOG%"
%BASH% run.sh specs/wordcount --stub >> "%LOG%" 2>&1
echo === 3. dart stub, must print 4 / 0 / 1 === >> "%LOG%"
%BASH% run.sh specs/wordcount-dart --stub >> "%LOG%" 2>&1
echo === 4. dart blame cases === >> "%LOG%"
%BASH% test-dart-grade.sh >> "%LOG%" 2>&1
echo === done === >> "%LOG%"
type "%LOG%"
echo.
echo Done. Tell Claude "dart check done".
pause
