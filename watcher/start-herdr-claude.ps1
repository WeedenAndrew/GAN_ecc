param([switch]$CheckOnly, [switch]$LaunchSpec)

$ErrorActionPreference = 'Stop'
$repo = Split-Path -Parent $PSScriptRoot
$context = Join-Path $PSScriptRoot 'herdr-overseer'
$rules = Join-Path $context 'AGENTS.md'
$python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
$bridge = Join-Path $PSScriptRoot 'mcp_server.py'
$journal = Join-Path (Split-Path -Parent $repo) '~~vaults~~\engineering_Journal\Projects'
$config = Join-Path $PSScriptRoot 'state\herdr-claude-overseer-mcp.json'
$claude = (Get-Command claude.exe -CommandType Application).Source
$auth = & $claude auth status --json | ConvertFrom-Json
if ($LASTEXITCODE -or !$auth.loggedIn -or $auth.authMethod -ne 'claude.ai') {
    throw 'The Overseer pane needs your Claude subscription sign-in.'
}

# linux-vm (2026-11-29): the isolated gan-lab WSL distro; no Windows drives, no interop.
$servers = @{ mcpServers = @{ 'gan-watcher' = @{
    command = $python
    args = @($bridge, '--planner')
}; 'linux-vm' = @{
    command = $python
    args = @((Join-Path $PSScriptRoot 'linux_vm_mcp.py'), '--status-only')
}; 'gan-memory' = @{
    command = $python
    args = @((Join-Path $PSScriptRoot 'gan_memory_mcp.py'))
}; 'gan-approvals' = @{
    # Andrew signs jobs from this chat: manual permission mode asks him before every sign_job call.
    # sign_fix (fix-1/fix-2 of a job he signed) is pre-allowed: Andrew 2026-11-30 10:26 AM.
    command = $python
    args = @((Join-Path $PSScriptRoot 'approvals_mcp.py'))
}; 'gan-staging' = @{
    command = $python
    args = @((Join-Path $PSScriptRoot 'staging_mcp.py'))
} } }
$servers | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath $config -Encoding utf8
if ($CheckOnly) {
    & $claude --version
    exit $LASTEXITCODE
}

Set-Location -LiteralPath $context
$instructions = [IO.File]::ReadAllText($rules)
# 2026-11-30 9:10 PM, Andrew: "curate a cleanup skill to ensure the implemented code fits": Skill added
# for fit-check. --restricted still hides .claude/skills from it, so the pane Reads the SKILL.md instead
# (see AGENTS.md). No --plugin-dir: plugin hooks run even under --restricted. Never add Write, Edit or Bash.
# --allowedTools, 2026-12-01: skills, skill, lookup_stats from job overseer-skills-kv-cache (Andrew 12:17 AM: "open only the overseer access to the skills map and list"); cold_index, cold_get, find_solution from job overseer-cold-save-restart-2 and the run it finished (Andrew 12:45 AM to 1:02 AM: "ensure that it establishes a cold save of important context upon offload of the week", "establish as well that if it finds a good solution it chunks it and feeds it through the kv cache for quick retrieval"); journal_index, journal from job journal-cache-persistence (Andrew 2026-12-01 10:40 PM: "enable it automatically upon pointing it at the journal").
$arguments = @('--model', 'opus', '--effort', 'high', '--restricted',
    '--permission-mode', 'manual', '--tools', 'Read,Grep,Glob,Skill',
    '--allowedTools', 'mcp__gan-memory__harness', 'mcp__gan-memory__harness_section', 'mcp__gan-memory__pins', 'mcp__gan-memory__symbols', 'mcp__gan-memory__skills', 'mcp__gan-memory__skill', 'mcp__gan-memory__lookup_stats', 'mcp__gan-memory__cold_index', 'mcp__gan-memory__cold_get', 'mcp__gan-memory__find_solution', 'mcp__gan-memory__journal_index', 'mcp__gan-memory__journal','mcp__gan-approvals__sign_fix',
    '--mcp-config', $config, '--strict-mcp-config', '--add-dir', $repo, $journal,
    '--append-system-prompt', $instructions)
if ($LaunchSpec) {
    [Console]::OutputEncoding = [Text.Encoding]::UTF8
    @{ executable = $claude; arguments = $arguments } | ConvertTo-Json -Depth 4 -Compress
    exit
}
& $claude @arguments
