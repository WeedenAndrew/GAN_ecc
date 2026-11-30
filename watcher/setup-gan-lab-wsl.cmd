@echo off
setlocal
rem Andrew 2026-11-29 10:40 PM: "give both codex and the claude code cli access to the linux vm in our backend"
rem (WSL on this PC). Creates a separate WSL distro "gan-lab" for agents, isolated from Windows:
rem no drive automount (no /mnt/c), no Windows interop (cannot start .exe files), its own user "gan".
rem Your other WSL distros are not touched. Safe to run again: it only (re)writes gan-lab's settings.
rem "wsl -l" prints UTF-16, which findstr cannot match, so test by starting the distro instead.
wsl -d gan-lab -u root -- true >nul 2>nul
if errorlevel 1 (
  echo Installing Ubuntu 24.04 as "gan-lab" ^(downloads from Microsoft^) ...
  wsl --install Ubuntu-24.04 --name gan-lab --no-launch || (echo WSL could not install it. Update WSL with: wsl --update & pause & exit /b 1)
)
echo Writing gan-lab isolation settings ...
wsl -d gan-lab -u root -- sh -c "id gan >/dev/null 2>&1 || useradd -m -s /bin/bash gan; printf '[automount]\nenabled=false\nmountFsTab=false\n\n[interop]\nenabled=false\nappendWindowsPath=false\n\n[user]\ndefault=gan\n' > /etc/wsl.conf" || (echo Could not configure gan-lab. & pause & exit /b 1)
wsl --terminate gan-lab
echo Checking isolation ...
rem A Windows drive mount has a drive-letter source (C:\) or sits at /mnt/<letter>. WSL's own internal
rem 9p mounts (/usr/lib/wsl/drivers, /usr/lib/wsl/lib) are always there and are not Windows drives.
rem --exec, not --: with -- an outer shell expands $1, $2 and $d first, and the check passes anything.
wsl -d gan-lab --exec sh -c "d=$(awk '$1 ~ /^[A-Za-z]:/ || $2 ~ /^\/mnt\/[a-z]$/' /proc/mounts); if [ -n \"$d\" ]; then echo FAIL: Windows drives still mounted:; echo \"$d\"; else echo ok: no Windows drives; fi; whoami"
echo Done. Restart the Overseer pane (Ctrl+Alt+O twice, or Q then Enter) so it loads the linux-vm tools.
pause
