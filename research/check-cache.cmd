@echo off
rem Pings the research cache two ways (Claude, 2026-11-23): default (IPv4, 127.0.0.1) and localhost.
rem Read-only: starts nothing.
set PY="%~dp0..\..\custom_Database\tools\.venv-nitric\Scripts\python.exe"
set CH="%~dp0..\..\custom_Database\tools\cache_helper.py"
echo --- IPv4 (default) ---
%PY% %CH% ping
echo --- localhost (RESEARCH_CACHE_IPV4=0) ---
set RESEARCH_CACHE_IPV4=0
%PY% %CH% ping
set RESEARCH_CACHE_IPV4=
echo.
echo Tell Claude the two results (up/down).
pause
