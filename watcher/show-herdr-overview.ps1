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
$cacheResultPath = Join-Path $PSScriptRoot 'state\cache-last-check.txt'
$script:cacheLine = 'Research cache | not checked yet'
$script:nextCache = [DateTime]::MinValue
$script:cacheProc = $null
$script:cacheTimer = $null
$script:cacheMisses = 0
$script:cacheLastAnswer = $null
# Part 1's longest helper run was 3.79 s including HTTP. The 20 s outer
# limit leaves startup and scheduling headroom beyond urllib's 5 s default.
$cacheTimeoutSeconds = 20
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

# 2026-12-02 (Andrew: "check the overview as well as it keep sstating the research cache as down"): show slow on one miss and DOWN on two in a row, show ping time and the last answer when available, and write the result file on every outcome.
function Set-CacheCheckResult([datetime]$checked, [double]$seconds, [string]$failure) {
    $elapsed = '{0:F2} s' -f $seconds
    if ($failure) {
        $script:cacheMisses++
        $state = if ($script:cacheMisses -ge 2) { 'DOWN' } else { 'slow' }
        $detail = "$state $elapsed ($failure)"
    } else {
        $script:cacheMisses = 0
        $script:cacheLastAnswer = $checked
        $detail = "up $elapsed"
    }
    $script:cacheLine = "Research cache | $detail | checked $($checked.ToString('h:mm tt'))"
    if ($failure -and $script:cacheLastAnswer) {
        $script:cacheLine += " | last up $($script:cacheLastAnswer.ToString('MMM d h:mm tt'))"
    }
    try {
        $null = [IO.Directory]::CreateDirectory((Split-Path -Parent $cacheResultPath))
        Set-Content -LiteralPath $cacheResultPath -Value "$($checked.ToString('yyyy-MM-dd HH:mm:ss')) $script:cacheLine" -Encoding utf8 -ErrorAction Stop
    } catch {
        Write-Warning "Could not write cache check result to ${cacheResultPath}: $_"
    }
}

function Update-CacheCheck {
    if ($script:cacheProc -and $script:cacheProc.HasExited) {
        $checked = $script:cacheProc.ExitTime
        $seconds = ($checked - $script:cacheProc.StartTime).TotalSeconds
        $failure = if ($script:cacheProc.ExitCode -ne 0) { "ping exit $($script:cacheProc.ExitCode)" }
        Set-CacheCheckResult $checked $seconds $failure
        $script:cacheProc.Dispose()
        $script:cacheProc = $null
    } elseif ($script:cacheProc -and $script:cacheTimer.Elapsed.TotalSeconds -ge $cacheTimeoutSeconds) {
        $seconds = $script:cacheTimer.Elapsed.TotalSeconds
        try { $script:cacheProc.Kill() } catch { }
        Set-CacheCheckResult (Get-Date) $seconds "no answer in $cacheTimeoutSeconds s"
        $script:cacheProc.Dispose()
        $script:cacheProc = $null
    }

    $now = [DateTime]::UtcNow
    if (!$script:cacheProc -and $now -ge $script:nextCache) {
        $script:nextCache = $now.AddMinutes(1)
        $script:cacheTimer = [Diagnostics.Stopwatch]::StartNew()
        try {
            $script:cacheProc = Start-Process -FilePath $cachePython -ArgumentList ('"' + $cacheHelper + '" ping') -WindowStyle Hidden -PassThru -ErrorAction Stop
            $null = $script:cacheProc.Handle   # keeps ExitCode readable after the process exits
        } catch {
            if ($script:cacheProc) { $script:cacheProc.Dispose() }
            $script:cacheProc = $null
            Set-CacheCheckResult (Get-Date) $script:cacheTimer.Elapsed.TotalSeconds 'ping could not start'
        }
    }
}

# 2026-12-01 (Andrew: "verify the cache and check it runs for savings"): a Memory line under the cache line,
# read once a minute from state\lookup-stats.json (gan-memory writes it) or the snapshot's index.json,
# whichever is newer: today's (UTC day) L1/L2/L3 lookups, KB avoided by if_sha, and the cache backend.
$script:memoryLine = 'Memory | not read yet'
$nextMemory = [DateTime]::MinValue

function Get-MemoryLine {
    $today = [DateTime]::UtcNow.ToString('yyyy-MM-dd')
    $best = $null
    try {
        $s = Get-Content -LiteralPath (Join-Path $PSScriptRoot 'state\lookup-stats.json') -Raw -ErrorAction Stop | ConvertFrom-Json
        $best = [pscustomobject]@{ at = (Get-When $s.written_at); day = $s.day; l1 = $s.l1_hits; l2 = $s.l2_hits; l3 = $s.l3_builds; avoided = $s.bytes_avoided; backend = $s.backend }
    } catch { }
    try {
        $i = Get-Content -LiteralPath (Join-Path $PSScriptRoot 'state\cache-snapshot\index.json') -Raw -ErrorAction Stop | ConvertFrom-Json
        $t = $i.lookup_today
        if ($t -and -not $t.error) {
            $at = Get-When $i.snapshot_time
            if (-not $best -or $at -gt $best.at) {
                $best = [pscustomobject]@{ at = $at; day = $t.day; l1 = $t.l1_hits; l2 = $t.l2_hits; l3 = $t.l3_builds; avoided = $t.bytes_avoided; backend = $i.backend }
            }
        }
    } catch { }
    if (-not $best) { return 'Memory | no stats yet' }
    $backend = if ($best.backend) { $best.backend } else { 'unknown' }
    if ($best.day -ne $today) { return "Memory | no lookups today | $backend" }
    $kb = [Math]::Round([double]$best.avoided / 1024, 1)
    "Memory | today L1 $($best.l1) / L2 $($best.l2) / L3 $($best.l3) | $kb KB avoided | $backend"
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
        $script:memoryLine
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
    $script:memoryLine = Get-MemoryLine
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
        Update-CacheCheck
        if ($now -ge $nextMemory) {
            try { $script:memoryLine = Get-MemoryLine } catch { $script:memoryLine = 'Memory | unreadable' }
            $nextMemory = $now.AddMinutes(1)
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
