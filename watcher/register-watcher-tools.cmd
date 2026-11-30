@echo off
rem Registers the universal watchers MCP tools (gan-watcher) with Claude Code and Codex. Run once.
cd /d "%~dp0.."
set PY=%CD%\watcher\.venv\Scripts\python.exe
set SRV=%CD%\watcher\mcp_server.py
call claude mcp add --scope user gan-watcher -- "%PY%" "%SRV%"
call codex mcp add gan-watcher -- "%PY%" "%SRV%"
call claude mcp add --scope user gan-memory -- "%PY%" "%CD%\watcher\gan_memory_mcp.py"
call codex mcp add gan-memory -- "%PY%" "%CD%\watcher\gan_memory_mcp.py"
pause
