# setup.ps1 links the agent-ethics skill and its OpenCode plugin into each harness on Windows, and prints the hooks.
# It needs no admin rights. subagent-ledger is required and goes in first: this script stops, changing nothing, where
# it cannot be found. No settings file is ever written: you add the entries yourself.
# Safe to run twice. Usage: powershell -ExecutionPolicy Bypass -File setup.ps1 [-DryRun] [-Uninstall] [-Harness claude|codex|opencode]

param([switch]$DryRun, [switch]$Uninstall, [ValidateSet('', 'claude', 'codex', 'opencode')][string]$Harness = '')

$ErrorActionPreference = 'Stop'

# The skill folder is skill\, beside this script.
$SkillDir = (Join-Path $PSScriptRoot 'skill').TrimEnd('\')
if (-not (Test-Path (Join-Path $SkillDir 'SKILL.md'))) {
    [Console]::Error.WriteLine("No SKILL.md in $SkillDir; run this script from the repository it came with.")
    exit 1
}
$Name = 'agent-ethics'
$Scripts = Join-Path $SkillDir 'scripts'
$Check = Join-Path $Scripts 'install_check.py'
$Plugin = Join-Path $Scripts 'opencode-plugin\agent-ethics.js'
# A copy made by the fallback carries this marker, so a later run can tell the copy is ours.
$Marker = '.copied-by-setup'
$Would = if ($DryRun) { 'would be ' } else { '' }

Write-Output 'Install order: subagent-ledger first (its own setup.sh), then this skill.'

$Python = Get-Command python3 -ErrorAction SilentlyContinue
if (-not $Python) { $Python = Get-Command python -ErrorAction SilentlyContinue }
if (-not $Python) {
    [Console]::Error.WriteLine('Python 3 was not found. The capture needs it; install it and run this again. Nothing was changed.')
    exit 1
}
$Python = $Python.Source

# subagent-ledger holds the scrub every failure row passes through, and the file lock the writer holds. The check prints
# the ledger's folder on standard output; an error or a warning goes straight to standard error.
$LedgerFound = (& $Python $Check 'check' | Out-String).Trim()
if ($LASTEXITCODE -ne 0) {
    [Console]::Error.WriteLine('Install subagent-ledger first: run its setup, then this one. Where its scripts are not beside this skill')
    [Console]::Error.WriteLine('in the same repository, set SUBAGENT_LEDGER_SCRIPTS to its skill\scripts folder. Nothing was changed.')
    exit 1
}

function Wanted([string]$Which) { return ($Harness -eq '') -or ($Harness -eq $Which) }

function Invoke-Step([string]$Text, [scriptblock]$Action) {
    if ($DryRun) { Write-Output "  would run: $Text" } else { & $Action }
}

# The state of one install path: absent, a link or junction to $Target (ours-link), a copy this script made
# (ours-copy), or anything else (other), which is left alone.
function Get-State([string]$Path, [string]$Target) {
    $item = Get-Item -LiteralPath $Path -Force -ErrorAction SilentlyContinue
    if (-not $item) { return 'absent' }
    if ($item.LinkType -eq 'Junction' -or $item.LinkType -eq 'SymbolicLink') {
        $to = ([string]@($item.Target)[0]) -replace '^\\\\\?\\', ''
        if ($to.TrimEnd('\') -ieq $Target) { return 'ours-link' }
        return 'other'
    }
    $mark = if ($item.PSIsContainer) { Join-Path $Path $Marker } else { "$Path$Marker" }
    if ((Test-Path -LiteralPath $mark) -and ((Get-Content -LiteralPath $mark -Raw).Trim() -ieq $Target)) {
        return 'ours-copy'
    }
    return 'other'
}

function New-Copy([string]$Path, [string]$Target) {
    Copy-Item -LiteralPath $Target -Destination $Path -Recurse
    $mark = if ((Get-Item -LiteralPath $Path).PSIsContainer) { Join-Path $Path $Marker } else { "$Path$Marker" }
    Set-Content -LiteralPath $mark -Value $Target
}

function Remove-Ours([string]$Path, [string]$State) {
    $item = Get-Item -LiteralPath $Path -Force
    if ($State -eq 'ours-link') {
        # Directory.Delete without recursion removes the junction only, never the folder behind it.
        if ($item.PSIsContainer) { [IO.Directory]::Delete($Path, $false) } else { Remove-Item -LiteralPath $Path -Force }
    } else {
        $mark = if ($item.PSIsContainer) { Join-Path $Path $Marker } else { "$Path$Marker" }
        Remove-Item -LiteralPath $Path -Recurse -Force
        if (Test-Path -LiteralPath $mark) { Remove-Item -LiteralPath $mark -Force }
    }
}

# Handle one install path: a folder is joined by a junction, a file by a symbolic link; where either fails, a copy
# that a later run refreshes.
function Install-One([string]$Label, [string]$Path, [string]$Target) {
    Write-Output "${Label}: $Path"
    $State = Get-State $Path $Target
    if ($Uninstall) {
        switch ($State) {
            { $_ -in 'ours-link', 'ours-copy' } { Invoke-Step "remove $Path" { Remove-Ours $Path $State }; return "${Label}: ${Would}removed" }
            'other' { Write-Output '  left alone: it is not a link to, or copy of, this skill'; return "${Label}: not ours, left alone" }
            default { return "${Label}: nothing to remove" }
        }
    }
    switch ($State) {
        'ours-link' { return "${Label}: already linked, left as is" }
        'ours-copy' {
            Invoke-Step "refresh copy at $Path" { Remove-Ours $Path 'ours-copy'; New-Copy $Path $Target }
            return "${Label}: copy ${Would}refreshed; run this script again after each pull"
        }
        'other' {
            Write-Output '  stopped: something else is at this path:'
            Get-Item -LiteralPath $Path -Force | Format-Table Mode, LinkType, FullName -AutoSize | Out-String | Write-Output
            return "${Label}: STOPPED, path occupied (see above)"
        }
    }
    Invoke-Step "New-Item -ItemType Directory $(Split-Path $Path)" { New-Item -ItemType Directory -Force -Path (Split-Path $Path) | Out-Null }
    $Kind = if ((Get-Item -LiteralPath $Target).PSIsContainer) { 'Junction' } else { 'SymbolicLink' }
    if ($DryRun) {
        Write-Output "  would run: New-Item -ItemType $Kind -Path $Path -Target $Target"
        return "${Label}: would be linked ($Kind; a copy if that fails)"
    }
    try {
        New-Item -ItemType $Kind -Path $Path -Target $Target | Out-Null
        return "${Label}: linked ($Kind)"
    } catch {
        Write-Output "  $Kind failed: $($_.Exception.Message)"
        New-Copy $Path $Target
        return "${Label}: COPIED, not linked: run this script again after each pull to refresh the copy"
    }
}

$Results = @()
$ClaudeOn = $false; $CodexOn = $false; $OpenCodeOn = $false

if (Wanted 'claude') {
    if ((Get-Command claude -ErrorAction SilentlyContinue) -or (Test-Path (Join-Path $HOME '.claude'))) {
        $Results += Install-One 'Claude Code' (Join-Path $HOME ".claude\skills\$Name") $SkillDir
        $ClaudeOn = $true
    } else { $Results += 'Claude Code: not installed, skipped' }
}
if (Wanted 'codex') {
    $CodexDir = if ($env:CODEX_HOME) { $env:CODEX_HOME } else { Join-Path $HOME '.codex' }
    if ((Get-Command codex -ErrorAction SilentlyContinue) -or (Test-Path $CodexDir)) {
        $Results += Install-One 'Codex' (Join-Path $CodexDir "skills\$Name") $SkillDir
        $CodexOn = $true
    } else { $Results += 'Codex: not installed, skipped' }
}
if (Wanted 'opencode') {
    $ConfigHome = if ($env:XDG_CONFIG_HOME) { $env:XDG_CONFIG_HOME } else { Join-Path $HOME '.config' }
    $OpenCodeDir = Join-Path $ConfigHome 'opencode'
    if ((Get-Command opencode -ErrorAction SilentlyContinue) -or (Test-Path $OpenCodeDir)) {
        $Results += Install-One 'OpenCode skill' (Join-Path $OpenCodeDir "skills\$Name") $SkillDir
        $Results += Install-One 'OpenCode plugin' (Join-Path $OpenCodeDir "plugins\$Name.js") $Plugin
        $OpenCodeOn = $true
    } else { $Results += 'OpenCode: not installed, skipped' }
}

Write-Output ''
if ($DryRun) { Write-Output 'Dry run: nothing was changed.' }
Write-Output "Skill folder: $SkillDir"
Write-Output "subagent-ledger's scripts: $LedgerFound"
foreach ($r in $Results) { Write-Output "  $r" }

# The hook entries. Printed, never written: each harness's settings file is yours to edit.
if (-not $Uninstall) {
    $Capture = (Join-Path $Scripts 'capture_claude_code.py') -replace '\\', '\\'
    function Hook([string]$EventName) { return '{"type": "command", "command": "python \"' + $Capture + '\" ' + $EventName + '"}' }
    if ($ClaudeOn) {
        Write-Output ''
        Write-Output 'Claude Code: add these to the "hooks" object of your settings file (%USERPROFILE%\.claude\settings.json, or a'
        Write-Output "project's .claude\settings.json), beside any entries already there, subagent-ledger's included:"
        Write-Output ''
        Write-Output '{'
        Write-Output ('  "SessionStart":       [{"hooks": [' + (Hook 'SessionStart') + ']}],')
        Write-Output ('  "PostToolUse":        [{"matcher": "*", "hooks": [' + (Hook 'PostToolUse') + ']}],')
        Write-Output ('  "PostToolUseFailure": [{"matcher": "*", "hooks": [' + (Hook 'PostToolUseFailure') + ']}],')
        Write-Output ('  "SubagentStop":       [{"hooks": [' + (Hook 'SubagentStop') + ']}]')
        Write-Output '}'
    }
    if ($CodexOn) {
        Write-Output ''
        Write-Output 'Codex: no hook to add. The skill is linked; on Codex the agent writes every failure row.'
    }
    if ($OpenCodeOn) {
        Write-Output ''
        Write-Output 'OpenCode: the plugin is installed above. Set this in the environment OpenCode starts with, so the plugin'
        Write-Output 'finds its capture:'
        Write-Output ''
        Write-Output "  setx AGENT_ETHICS_SCRIPTS `"$Scripts`""
    }
    $Beside = Join-Path (Split-Path (Split-Path $SkillDir)) 'subagent-ledger\skill\scripts'
    if ($LedgerFound -ine $Beside) {
        Write-Output ''
        Write-Output 'subagent-ledger is not beside this skill, so set this for every harness too:'
        Write-Output ''
        Write-Output "  setx SUBAGENT_LEDGER_SCRIPTS `"$LedgerFound`""
    }
    Write-Output ''
    Write-Output 'What each harness captures, from the owner table (owners.json):'
    if ($ClaudeOn) { & $Python $Check 'captures' 'claude-code' }
    if ($CodexOn) { & $Python $Check 'captures' 'codex' }
    if ($OpenCodeOn) { & $Python $Check 'captures' 'opencode' }
    Write-Output ''
    Write-Output 'The lines ''from subagent-ledger''s ledger'' hold only where that ledger''s config.json sets "fields": "all".'
    Write-Output 'Without it, the agent writes those rows.'
    Write-Output ''
    Write-Output 'Each capture writes to the folder AGENT_ETHICS_LEDGER_DIR names; without it, to the one the config names, or'
    Write-Output 'to .agent-ethics\failures in the git repository the harness runs in.'
}
Write-Output "Date: $(Get-Date -Format 'yyyy-MM-dd')"
