@echo off
rem Option A of the cache-fix plan (Claude, 2026-11-23; Andrew 13:10: "lets establish both A and B").
rem Before Nitric starts, move its dashboard history (rewritten on every request; at 90 MB it cost ~3 s per call)
rem into projects\_to_delete\nitric-history\ with a timestamp. Moves, never deletes. Does nothing if the file is absent
rem or locked (Nitric still running). Undo: remove the call lines from start-cache-service.cmd and start-watcher.cmd.
set "RH_ROOT=%~dp0..\.."
powershell -NoProfile -Command "$r=$env:RH_ROOT; $h=Join-Path $r 'custom_Database\tools\cache-service\.nitric\history-apis.json'; if (Test-Path -LiteralPath $h) { $d=Join-Path $r '_to_delete\nitric-history'; New-Item -ItemType Directory -Force -Path $d | Out-Null; try { Move-Item -LiteralPath $h -Destination (Join-Path $d ('history-apis-' + (Get-Date -Format 'yyyyMMdd-HHmmss') + '.json')) -ErrorAction Stop; Write-Host 'Nitric history moved aside.' } catch { Write-Host ('Nitric history not moved: ' + $_.Exception.Message) } }"
set "RH_ROOT="
