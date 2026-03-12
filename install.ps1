[CmdletBinding()]
param(
    [string]$DestRoot = (Join-Path $HOME ".codex\\skills"),
    [string[]]$Skills = @("myskill", "session-memory"),
    [switch]$Overwrite,
    [string]$InitProjectRoot = "",
    [string]$ProjectName = "",
    [string]$Overview = "",
    [string[]]$Preference = @(),
    [string]$CodexCmd = "",
    [switch]$EnableProfileWrapper
)

$ErrorActionPreference = "Stop"

function Get-BundleRoot {
    return $PSScriptRoot
}

function Resolve-PythonCommand {
    $python = Get-Command python -ErrorAction SilentlyContinue
    if ($python) {
        return [string[]]@($python.Source)
    }

    $py = Get-Command py -ErrorAction SilentlyContinue
    if ($py) {
        return [string[]]@($py.Source, "-3")
    }

    throw "Python was not found on PATH."
}

function Invoke-PythonScript {
    param(
        [string]$ScriptPath,
        [string[]]$ScriptArgs
    )

    $pythonCommand = @(Resolve-PythonCommand)
    $pythonExe = $pythonCommand[0]
    $pythonArgs = @()
    if ($pythonCommand.Count -gt 1) {
        $pythonArgs = $pythonCommand[1..($pythonCommand.Count - 1)]
    }
    & $pythonExe @pythonArgs $ScriptPath @ScriptArgs
    if ($LASTEXITCODE -ne 0) {
        throw "Python script failed: $ScriptPath"
    }
}

function Install-SkillDirectory {
    param(
        [string]$BundleRoot,
        [string]$SkillName
    )

    $source = Join-Path $BundleRoot $SkillName
    $marker = Join-Path $source "SKILL.md"
    if (-not (Test-Path $marker)) {
        throw "Skill directory is incomplete: $source"
    }

    $destination = Join-Path $DestRoot $SkillName
    if (Test-Path $destination) {
        if (-not $Overwrite) {
            throw "Destination already exists: $destination. Re-run with -Overwrite to replace it."
        }
        Remove-Item -Recurse -Force $destination
    }

    New-Item -ItemType Directory -Path $DestRoot -Force | Out-Null
    Copy-Item -Path $source -Destination $DestRoot -Recurse
    return $destination
}

function Set-CodexCommand {
    param([string]$CommandPath)

    if (-not $CommandPath) {
        return
    }

    [Environment]::SetEnvironmentVariable("MYSKILL_CODEX_CMD", $CommandPath, "User")
    $env:MYSKILL_CODEX_CMD = $CommandPath
}

function Set-ProfileWrapper {
    param([string]$CommandPath)

    if (-not $CommandPath) {
        throw "EnableProfileWrapper requires -CodexCmd."
    }

    $profilePath = $PROFILE.CurrentUserCurrentHost
    $profileDir = Split-Path -Parent $profilePath
    if (-not (Test-Path $profileDir)) {
        New-Item -ItemType Directory -Path $profileDir -Force | Out-Null
    }

    $escapedCommandPath = $CommandPath.Replace("'", "''")
    $startMarker = "# >>> myskill bundle >>>"
    $endMarker = "# <<< myskill bundle <<<"
    $block = @"
$startMarker
`$env:MYSKILL_CODEX_CMD = '$escapedCommandPath'
function Invoke-MySkillPython {
    param([Parameter(ValueFromRemainingArguments = `$true)][string[]]`$Args)
    `$python = Get-Command python -ErrorAction SilentlyContinue
    if (`$python) {
        & `$python.Source @Args
        return
    }
    `$py = Get-Command py -ErrorAction SilentlyContinue
    if (`$py) {
        & `$py.Source -3 @Args
        return
    }
    throw 'Python was not found on PATH.'
}
function codex-raw {
    param([Parameter(ValueFromRemainingArguments = `$true)][string[]]`$Args)
    & `$env:MYSKILL_CODEX_CMD @Args
}
function codex {
    param([Parameter(ValueFromRemainingArguments = `$true)][string[]]`$Args)
    Invoke-MySkillPython (Join-Path `$HOME '.codex\\skills\\myskill\\scripts\\codex_auto_archive.py') @Args
}
$endMarker
"@

    $content = ""
    if (Test-Path $profilePath) {
        $content = Get-Content -Path $profilePath -Raw -Encoding UTF8
    }

    if ($content.Contains($startMarker) -and $content.Contains($endMarker)) {
        $pattern = [regex]::Escape($startMarker) + ".*?" + [regex]::Escape($endMarker)
        $updated = [regex]::Replace($content, $pattern, $block, [System.Text.RegularExpressions.RegexOptions]::Singleline)
    }
    else {
        $separator = ""
        if ($content -and -not $content.EndsWith("`n")) {
            $separator = "`r`n"
        }
        $updated = $content + $separator + $block + "`r`n"
    }

    Set-Content -Path $profilePath -Value $updated -Encoding UTF8
}

function Initialize-ProjectMemory {
    param([string]$ProjectRoot)

    if (-not $ProjectRoot) {
        return
    }

    $sessionScript = Join-Path (Join-Path $DestRoot "session-memory") "scripts\\session_memory.py"
    if (-not (Test-Path $sessionScript)) {
        throw "session-memory is not installed at $sessionScript"
    }

    $args = @("init", "--root", $ProjectRoot)
    if ($ProjectName) {
        $args += @("--project-name", $ProjectName)
    }
    if ($Overview) {
        $args += @("--overview", $Overview)
    }
    foreach ($item in $Preference) {
        $args += @("--preference", $item)
    }

    Invoke-PythonScript -ScriptPath $sessionScript -ScriptArgs $args
}

$bundleRoot = Get-BundleRoot
$installed = @()
foreach ($skillName in $Skills) {
    $installed += Install-SkillDirectory -BundleRoot $bundleRoot -SkillName $skillName
}

Set-CodexCommand -CommandPath $CodexCmd

if ($EnableProfileWrapper) {
    Set-ProfileWrapper -CommandPath $CodexCmd
}

if ($InitProjectRoot) {
    Initialize-ProjectMemory -ProjectRoot $InitProjectRoot
}

Write-Host "Installed skills:"
foreach ($item in $installed) {
    Write-Host " - $item"
}

if ($CodexCmd) {
    Write-Host "Configured MYSKILL_CODEX_CMD for the current user."
}

if ($EnableProfileWrapper) {
    Write-Host "Updated PowerShell profile with codex/codex-raw wrapper functions."
}

if ($InitProjectRoot) {
    Write-Host "Initialized session-memory files under: $InitProjectRoot"
}

Write-Host "Restart Codex."
