param([switch]$Once)

$python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
$overview = Join-Path $PSScriptRoot 'overview.py'
$base = 'http://127.0.0.1:8765'
$nextUsage = [DateTime]::MinValue
# 2026-11-29 (Andrew: "add a cache liveliness ping to be tested every minute underneath the watcher"):
# cache_helper.py ping runs in a hidden process once a minute; the line under the watcher shows the result.
$cacheTools = Join-Path (Split-Path -Parent (Split-Path -Parent $PSScriptRoot)) 'custom_Database\tools'
$cachePython = Join-Path $cacheTools '.venv-nitric\Scripts\python.exe'
$cacheHelper = Join-Path $cacheTools 'cache_helper.py'
$script:cacheLine = 'Research cache | not checked yet'
$nextCache = [DateTime]::MinValue
$cacheProc = $null
$cacheStarted = [DateTime]::MinValue
# 2026-11-30 (Andrew: "establish below the watcher a one minute check for the vm as well"): the gan-lab
# WSL isolation check (linux_vm_mcp.py --check) once a minute, under the cache line. The first check
# after gan-lab starts proves interop is off (~13 s); later checks reuse that proof (~1 s).
$vmScript = Join-Path $PSScriptRoot 'linux_vm_mcp.py'
$script:vmLine = 'Linux VM gan-lab | not checked yet'
$nextVm = [DateTime]::MinValue
$vmProc = $null
$vmStarted = [DateTime]::MinValue
$refresh = $null

function Get-When($v) {
    # Invoke-RestMethod (PowerShell 7) may already turn ISO times into DateTime.
    if ($v -is [DateTime]) { return $v.ToLocalTime() }
    return ([DateTimeOffset]::Parse([string]$v)).LocalDateTime
}

function Get-OverviewLines {
    'GAN_ecc Overview'
    try {
        $s = Invoke-RestMethod "$base/status" -TimeoutSec 3
        $d = Invoke-RestMethod "$base/overview-data" -TimeoutSec 3
        $plan = (Invoke-RestMethod "$base/schedule" -TimeoutSec 3).result
        foreach ($name in @('ChatGPT / Codex', 'Claude Code')) {
            $provider = $d.quotas | Where-Object label -eq $name | Select-Object -First 1
            $windows = @($provider.windows | Where-Object { $null -ne $_.used_percent } | ForEach-Object {
                $label = if ($_.label -match 'week') { 'week' } elseif ($_.label -match 'session') { 'session' } else { $_.label }
                "$($_.used_percent)% $label"
            })
            $line = if ($windows) { $windows -join ' / ' } else { 'usage unavailable' }
            if ($provider.stale -and $windows) { $line += ' (last known)' }
            "$name | $line"
        }
        ''
        $active = @($s.lanes.PSObject.Properties | Where-Object { $_.Value.busy })
        if ($active.Count) {
            foreach ($lane in $active) {
                $job = if ($lane.Value.current_job) { $lane.Value.current_job } else { 'starting or finishing' }
                "$($lane.Name) | $job"
            }
        } else {
            'Watcher idle'
        }
        $script:cacheLine
        $script:vmLine
        ''
        # No journal lines (Active project / Next journal action). Andrew 2026-11-30 10:49 AM: "drop the next
        # journal action and active project since it just finished both fantasy blackjack and the supposed backend for goblin-flip".
        foreach ($provider in $d.quotas) {
            foreach ($window in $provider.windows) {
                if ($window.resets_at) {
                    "$($provider.label) $($window.label) resets $(([DateTimeOffset]::Parse($window.resets_at)).ToLocalTime().ToString('MMM d h:mm tt'))"
                }
            }
        }
        ''
        # Queue: an entry pops off as soon as the watcher releases it or its job folder
        # shows READY, .running, DONE or STOPPED; the next one moves to the top.
        $queue = @()
        foreach ($lane in $s.lanes.PSObject.Properties) {
            if ($lane.Value.waiting_until) {
                $queue += "$($lane.Name) holds until $((Get-When $lane.Value.waiting_until).ToString('MMM d h:mm tt'))"
            }
            foreach ($p in @($s.pending.($lane.Name))) {
                if ($p -and ($active.Name -notcontains $lane.Name -or $lane.Value.current_job -ne $p)) { $queue += "$p | $($lane.Name) | ready" }
            }
        }
        $handoffs = Join-Path $PSScriptRoot '..\research\handoffs'
        $waiting = @($plan | Where-Object {
            if ($_.released_at) { return $false }
            $dir = Join-Path $handoffs $_.job
            -not (@('READY', '.running', 'DONE', 'STOPPED') | Where-Object { Test-Path (Join-Path $dir $_) })
        } | Sort-Object { Get-When $_.run_at })
        foreach ($job in $waiting) {
            $when = (Get-When $job.run_at).ToString('MMM d h:mm tt')
            $tag = if ($job.paused) { ' (paused)' } elseif ($job.blocked) { " ($($job.blocked))" } else { '' }
            $queue += "$($job.job) | $($job.lane) | $when$tag"
        }
        if ($queue.Count) {
            'Queue'
            $i = 1
            foreach ($q in $queue) { if ($i -eq 1) { "> $q" } else { "  $q" }; $i++ }
        } else {
            'Queue empty'
        }
    } catch {
        'Waiting for the local watcher.'
    }
}

if ($Once) {
    Get-OverviewLines
    exit
}

function Format-Frame([string[]]$lines, [int]$width, [int]$height) {
    $rows = @(foreach ($line in $lines) {
        $clean = $line -replace '[\x00-\x1f\x7f-\x9f]', ' '
        while ($clean.Length -gt $width) {
            $split = $clean.LastIndexOf(' ', $width)
            if ($split -lt 1) { $split = $width }
            $clean.Substring(0, $split)
            $clean = $clean.Substring($split).TrimStart()
        }
        $clean
    })
    ($rows | Select-Object -First $height) -join "`r`n"
}

$esc = [char]27
$previous = $null
[Console]::Write("$esc[?1049h$esc[?25l")
try {
    while ($true) {
        if ([DateTime]::UtcNow -ge $nextUsage -and (!$refresh -or $refresh.HasExited)) {
            try {
                $refresh = Start-Process -FilePath $python -ArgumentList ('"' + $overview + '"') -WindowStyle Hidden -PassThru -ErrorAction Stop
            } catch {
                $refresh = $null
            }
            $nextUsage = [DateTime]::UtcNow.AddMinutes(5)
        }
        $now = [DateTime]::UtcNow
        if ($cacheProc -and $cacheProc.HasExited) {
            $state = if ($cacheProc.ExitCode -eq 0) { 'up' } else { 'DOWN' }
            $script:cacheLine = "Research cache | $state | checked $((Get-Date).ToString('h:mm tt'))"
            try { Set-Content -LiteralPath (Join-Path $PSScriptRoot 'state\cache-last-check.txt') -Value "$((Get-Date).ToString('yyyy-MM-dd HH:mm:ss')) $script:cacheLine" -Encoding utf8 } catch { }
            $cacheProc = $null
        } elseif ($cacheProc -and ($now - $cacheStarted).TotalSeconds -gt 20) {
            try { $cacheProc.Kill() } catch {}
            $script:cacheLine = "Research cache | DOWN (no answer in 20 s) | checked $((Get-Date).ToString('h:mm tt'))"
            try { Set-Content -LiteralPath (Join-Path $PSScriptRoot 'state\cache-last-check.txt') -Value "$((Get-Date).ToString('yyyy-MM-dd HH:mm:ss')) $script:cacheLine" -Encoding utf8 } catch { }
            $cacheProc = $null
        }
        if ($vmProc -and $vmProc.HasExited) {
            $last = Join-Path $PSScriptRoot 'state\gan-lab-last-check.txt'
            $why = if (Test-Path -LiteralPath $last) { ((Get-Content -LiteralPath $last -Raw) -replace '^\S+ \S+ \S+ ', '').Trim() } else { 'no result file' }
            $state = if ($vmProc.ExitCode -eq 0) { 'ready' } else { $why.Substring(0, [Math]::Min(90, $why.Length)) }
            $script:vmLine = "Linux VM gan-lab | $state | checked $((Get-Date).ToString('h:mm tt'))"
            $vmProc = $null
        } elseif ($vmProc -and ($now - $vmStarted).TotalSeconds -gt 120) {
            try { $vmProc.Kill() } catch {}
            $script:vmLine = "Linux VM gan-lab | NOT READY (no answer in 120 s) | checked $((Get-Date).ToString('h:mm tt'))"
            $vmProc = $null
        }
        if (!$vmProc -and $now -ge $nextVm) {
            try {
                $vmProc = Start-Process -FilePath $python -ArgumentList ('"' + $vmScript + '" --check') -WindowStyle Hidden -PassThru -ErrorAction Stop
                $null = $vmProc.Handle
                $vmStarted = $now
            } catch {
                $script:vmLine = 'Linux VM gan-lab | NOT READY (check could not start)'
            }
            $nextVm = $now.AddMinutes(1)
        }
        if (!$cacheProc -and $now -ge $nextCache) {
            try {
                $cacheProc = Start-Process -FilePath $cachePython -ArgumentList ('"' + $cacheHelper + '" ping') -WindowStyle Hidden -PassThru -ErrorAction Stop
                $null = $cacheProc.Handle   # keeps ExitCode readable after the process exits
                $cacheStarted = $now
            } catch {
                $script:cacheLine = 'Research cache | DOWN (ping could not start)'
                try { Set-Content -LiteralPath (Join-Path $PSScriptRoot 'state\cache-last-check.txt') -Value "$((Get-Date).ToString('yyyy-MM-dd HH:mm:ss')) $script:cacheLine" -Encoding utf8 } catch { }
            }
            $nextCache = $now.AddMinutes(1)
        }
        $width = [Math]::Max(1, [Console]::WindowWidth - 1)
        $height = [Math]::Max(1, [Console]::WindowHeight - 1)
        $lines = @(Get-OverviewLines)
        $frame = Format-Frame $lines $width $height
        if ($frame -cne $previous) {
            $paint = $frame -replace "`r`n", "$esc[K`r`n"
            [Console]::Write("$esc[H$paint$esc[K$esc[J")
            $previous = $frame
        }
        Start-Sleep -Seconds 10
    }
} finally {
    [Console]::Write("$esc[?25h$esc[?1049l")
}
