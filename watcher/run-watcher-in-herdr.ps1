$ErrorActionPreference = 'Stop'
$repo = Split-Path -Parent $PSScriptRoot
$python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
$heartbeat = Join-Path $PSScriptRoot 'state\_alive.json'
$base = 'http://127.0.0.1:8765'

if (!$env:HERDR_PANE_ID) { throw 'Start this launcher from the dedicated Herdr watcher pane.' }
if (!(Test-Path -LiteralPath $python)) { throw 'The existing watcher Python environment is missing.' }

$status = $null
try { $status = Invoke-RestMethod "$base/status" -TimeoutSec 3 } catch {}
if ($status) {
    $schedules = (Invoke-RestMethod "$base/schedule" -TimeoutSec 3).result
    $due = $schedules | Where-Object { !$_.paused -and !$_.released_at -and
        ([DateTimeOffset]::Parse($_.run_at) -le [DateTimeOffset]::UtcNow.AddMinutes(2)) }
    if ($status.lanes.PSObject.Properties.Value | Where-Object { $_.busy -or $_.held }) {
        throw 'A lane is busy. The existing watcher is still running.'
    }
    if ($due -or ($status.pending.PSObject.Properties.Value | Where-Object { $_.Count -gt 0 })) {
        throw 'A queue has work. The existing watcher is still running.'
    }
}

if (Test-Path -LiteralPath $heartbeat) {
    $old = Get-Content -LiteralPath $heartbeat -Raw | ConvertFrom-Json
    $process = Get-CimInstance Win32_Process -Filter "ProcessId=$($old.pid)"
    if ($process -and (!$status -or $process.Name -ne 'python.exe' -or
            $process.CommandLine -notmatch 'watcher[\\/]universal\.py"?\s*$')) {
        throw 'The heartbeat owner could not be verified. No process was stopped.'
    }
    $stamp = [DateTime]::UtcNow.ToString('yyyyMMddHHmmss')
    $archive = Join-Path $repo "_to_delete\watcher-heartbeat-herdr-$($old.pid)-$stamp.json"
    if (Test-Path -LiteralPath $archive) { throw 'The heartbeat backup already exists.' }
    if ($process) {
        $confirm = Invoke-RestMethod "$base/status" -TimeoutSec 3
        if (($confirm.lanes.PSObject.Properties.Value | Where-Object { $_.busy -or $_.held }) -or
                ($confirm.pending.PSObject.Properties.Value | Where-Object { $_.Count -gt 0 })) {
            throw 'The existing watcher received work during the handover.'
        }
        Stop-Process -Id $old.pid
        Wait-Process -Id $old.pid -Timeout 5 -ErrorAction SilentlyContinue
    }
    Move-Item -LiteralPath $heartbeat -Destination $archive
} elseif ($status) {
    throw 'The existing watcher did not have a verifiable heartbeat.'
}

Set-Location -LiteralPath $repo
$env:GAN_WATCHER_PANE = '1'
Write-Host 'Starting the GAN_ecc watcher in this Herdr pane.'
& $python 'watcher/universal.py'
exit $LASTEXITCODE
