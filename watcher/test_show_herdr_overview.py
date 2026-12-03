"""Exercise the Overview cache result formatter and writer in isolation."""
import json
import os
from pathlib import Path
import shutil
import subprocess

import pytest


SCRIPT = Path(__file__).with_name("show-herdr-overview.ps1").resolve()
PWSH = shutil.which("pwsh")


@pytest.mark.skipif(PWSH is None, reason="pwsh is required to parse and run Set-CacheCheckResult")
def test_cache_result_reports_consecutive_misses_and_writes_each_outcome(tmp_path):
    probe = r"""
    $ErrorActionPreference = 'Stop'
    [System.Threading.Thread]::CurrentThread.CurrentCulture = [cultureinfo]::InvariantCulture
    $source = [System.Management.Automation.Language.Parser]::ParseFile(
        $env:OVERVIEW_TEST_SCRIPT, [ref]$null, [ref]$null
    )
    $definition = $source.Find({
        param($node)
        $node -is [System.Management.Automation.Language.FunctionDefinitionAst] -and
            $node.Name -eq 'Set-CacheCheckResult'
    }, $false)
    . ([scriptblock]::Create($definition.Extent.Text))

    $cacheResultPath = $env:OVERVIEW_TEST_RESULT
    $script:cacheMisses = 0
    $script:cacheLastAnswer = $null
    $checked = [datetime]::new(2026, 12, 2, 16, 40, 0)
    $outcomes = foreach ($failure in @('ping exit 3', '', 'ping exit 3', 'ping exit 3', '', 'ping exit 3')) {
        Set-CacheCheckResult $checked 1.25 $failure
        [pscustomobject]@{
            line = $script:cacheLine
            misses = $script:cacheMisses
            written = [IO.File]::ReadAllText($cacheResultPath)
        }
        $checked = $checked.AddMinutes(1)
    }
    ConvertTo-Json -InputObject $outcomes -Compress
    """
    result = subprocess.run(
        [PWSH, "-NoProfile", "-NonInteractive", "-Command", probe],
        env={
            **os.environ,
            "OVERVIEW_TEST_SCRIPT": str(SCRIPT),
            "OVERVIEW_TEST_RESULT": str(tmp_path / "cache-last-check.txt"),
        },
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 0, result.stderr

    outcomes = json.loads(result.stdout)
    expected = [
        ("slow 1.25 s (ping exit 3)", 1, ""),
        ("up 1.25 s", 0, ""),
        ("slow 1.25 s (ping exit 3)", 1, " | last up Dec 2 4:41 PM"),
        ("DOWN 1.25 s (ping exit 3)", 2, " | last up Dec 2 4:41 PM"),
        ("up 1.25 s", 0, ""),
        ("slow 1.25 s (ping exit 3)", 1, " | last up Dec 2 4:44 PM"),
    ]
    for minute, (outcome, (detail, misses, last_up)) in enumerate(
        zip(outcomes, expected, strict=True), start=40
    ):
        line = f"Research cache | {detail} | checked 4:{minute} PM{last_up}"
        assert outcome["line"] == line
        assert outcome["misses"] == misses
        assert outcome["written"].splitlines() == [f"2026-12-02 16:{minute}:00 {line}"]
