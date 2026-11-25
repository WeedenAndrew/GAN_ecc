@echo off
rem Gated Quest on Dart, plus the Python anchors/mutation tests (no model calls). Claude, 2026-11-25.
cd /d "%~dp0"
set LOG=%~dp0dart-quest-check.log
echo === 1. unit tests: quest dart, anchors, mutation, dart units/grade, ratchet === > "%LOG%"
.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider test_quest_dart.py test_anchors.py test_mutation.py test_dart_units.py test_dart_grade.py test_ratchet.py >> "%LOG%" 2>&1
echo === 2. quest on a dart spec, real dart test === >> "%LOG%"
"C:\Program Files\Git\bin\bash.exe" test-quest-dart.sh >> "%LOG%" 2>&1
echo === done === >> "%LOG%"
type "%LOG%"
pause
