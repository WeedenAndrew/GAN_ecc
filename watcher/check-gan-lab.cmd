@echo off
rem Runs the same gan-lab checks as linux_status and saves everything to watcher\state\gan-lab-check.txt for Claude.
set "OUT=%~dp0state\gan-lab-check.txt"
(
echo === %DATE% %TIME%
echo === wsl --version
wsl --version
echo === wsl -l -v
wsl -l -v
echo === start gan-lab as root
wsl -d gan-lab -u root -- echo started
echo exit=%ERRORLEVEL%
echo === user, wsl.conf
wsl -d gan-lab --exec sh -c "whoami; cat /etc/wsl.conf"
echo === drive mounts ^(drive-letter sources or /mnt/letter^)
wsl -d gan-lab --exec sh -c "awk '$1 ~ /^[A-Za-z]:/ || $2 ~ /^\/mnt\/[a-z]$/' /proc/mounts; echo end-of-mounts"
echo === interop
wsl -d gan-lab --exec sh -c "command -v cmd.exe || echo no-cmd.exe; ls /proc/sys/fs/binfmt_misc/; cat /proc/sys/fs/binfmt_misc/WSLInterop 2>&1 | head -3"
echo === linux_status through the Overseer's own server
echo {"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"linux_status","arguments":{}}} | "%~dp0.venv\Scripts\python.exe" "%~dp0linux_vm_mcp.py" --status-only
) > "%OUT%" 2>&1
echo Saved to %OUT%. Tell Claude it is there.
pause
