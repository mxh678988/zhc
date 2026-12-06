# ZHC remote-tracking ref sync (sandbox-safe)
#
# Why this exists:
#   Inside the AI Agent sandbox the filesystem goes through a virtualization
#   overlay (wcifs / bindflt / luafv). When git has to CREATE a new subdirectory
#   under .git/refs (e.g. refs/remotes/origin/main), the write is silently
#   dropped: `git fetch` reports success and updates origin/main in its output,
#   but nothing lands on disk and `git status` keeps showing [gone] / stale
#   ahead-behind. Single-level refs (refs/heads/main) and plain files
#   (FETCH_HEAD) are unaffected.
#   Ref: .github/ci/README.md -> "root cause" section (2026-12-06).
#
# What it does (avoids letting git write the ref):
#   1) ls-remote -> authoritative remote value (the only trusted source)
#   2) fetch <branch> -> primes FETCH_HEAD (a flat file, sandbox-safe)
#   3) .NET File.WriteAllText -> writes the loose ref file directly
#   4) git rev-parse -> read-back verification
#
# Usage:
#   powershell -ExecutionPolicy Bypass -File githooks/sync-origin-ref.ps1
#   powershell -ExecutionPolicy Bypass -File githooks/sync-origin-ref.ps1 -Repo D:\DevEnv\zhc -Remote backup -Branches main
#   git refsync                      # equivalent (alias set by githooks/install.ps1)
#
# Notes:
#   - Never touch a ref whose remote value cannot be read; nothing is written on failure.
#   - Safe to re-run: idempotent, rewrites the same single file.

param(
    [string]$Repo = '',
    [string]$Remote = 'origin',
    [string[]]$Branches = @('main'),
    [string]$LogPath = ''
)

$ErrorActionPreference = 'Continue'
$utf8 = New-Object System.Text.UTF8Encoding($false)

function Emit([string]$msg) {
    Write-Host $msg
    if ($LogPath) { [System.IO.File]::AppendAllText($LogPath, $msg + "`r`n", $utf8) }
}

# cmd.exe redirection is mandatory: in PowerShell the git error stream gets
# wrapped in CLIXML noise, which corrupts captured values.
function GitOut([string]$argsLine, [string]$tmpFile) {
    if (Test-Path $tmpFile) { Remove-Item $tmpFile -Force -ErrorAction SilentlyContinue }
    cmd.exe /c "`"$gitCmd`" $argsLine > `"$tmpFile`" 2>nul" | Out-Null
    $exit = $LASTEXITCODE
    $txt = ''
    if (Test-Path $tmpFile) { $txt = [System.IO.File]::ReadAllText($tmpFile) }
    return @{ Exit = $exit; Text = $txt }
}

if ($LogPath) { [System.IO.File]::WriteAllText($LogPath, '', $utf8) }

# --- locate git ---
$gitCmd = ''
$g = Get-Command git.exe -ErrorAction SilentlyContinue
if ($g) { $gitCmd = $g.Source }
if (-not $gitCmd) {
    foreach ($c in @('D:\Program Files\Git\cmd\git.exe', 'C:\Program Files\Git\cmd\git.exe')) {
        if (Test-Path $c) { $gitCmd = $c; break }
    }
}
if (-not $gitCmd) { Emit 'FATAL: git not found'; exit 2 }

# --- resolve repo root (default: the repo this script lives in) ---
if (-not $Repo) {
    $root = ''
    if ($PSScriptRoot) {
        $root = (& $gitCmd -C $PSScriptRoot rev-parse --show-toplevel 2>$null)
        if ($LASTEXITCODE -ne 0) { $root = '' }
    }
    if (-not $root) {
        $root = (& $gitCmd rev-parse --show-toplevel 2>$null)
        if ($LASTEXITCODE -ne 0) { $root = '' }
    }
    if (-not $root) { Emit 'FATAL: cannot resolve repo root, pass -Repo explicitly'; exit 2 }
    $Repo = $root.Trim()
}
if (-not (Test-Path $Repo)) { Emit "FATAL: repo not found: $Repo"; exit 2 }

$scratchDir = if ($LogPath) { Split-Path $LogPath -Parent } else { $env:TEMP }
$tmpFile = Join-Path $scratchDir 'gitout.tmp'

$fail = 0
foreach ($b in $Branches) {
    Emit "---- $Remote/$b ----"

    # 1) authoritative remote value
    $r1 = GitOut "-C `"$Repo`" ls-remote $Remote refs/heads/$b" $tmpFile
    $authority = ''
    foreach ($ln in ($r1.Text -split "`r?`n")) {
        if ($ln -match '^([0-9a-f]{40})\s+refs/heads/') { $authority = $Matches[1]; break }
    }
    if (-not $authority) { Emit "  [FAIL] cannot read authority (exit $($r1.Exit))"; $fail++; continue }
    Emit "  authority = $authority"

    # 2) prime FETCH_HEAD (flat file, does not need a refs subdirectory)
    $r2 = GitOut "-C `"$Repo`" fetch --quiet $Remote $b" $tmpFile
    Emit "  fetch     = exit $($r2.Exit) (FETCH_HEAD only)"

    # 3) write the loose ref directly, bypassing git's ref creation path
    $refPath = Join-Path (Join-Path $Repo '.git') ("refs\remotes\$Remote\$b")
    $refDir = Split-Path $refPath -Parent
    if (-not (Test-Path $refDir)) { [System.IO.Directory]::CreateDirectory($refDir) | Out-Null }
    [System.IO.File]::WriteAllText($refPath, $authority + "`n", $utf8)
    Emit "  loose ref = $refPath"

    # 4) read-back verification
    $r3 = GitOut "-C `"$Repo`" rev-parse $Remote/$b" $tmpFile
    $actual = $r3.Text.Trim()
    if ($actual -eq $authority) {
        Emit "  [OK]   $Remote/$b -> $authority"
    } else {
        Emit "  [FAIL] mismatch: got '$actual' (exit $($r3.Exit))"
        $fail++
    }
}

Emit '---- branch -vv ----'
$r4 = GitOut "-C `"$Repo`" branch -vv" $tmpFile
foreach ($ln in ($r4.Text -split "`r?`n")) { if ($ln.Trim()) { Emit "  $ln" } }

if (Test-Path $tmpFile) { Remove-Item $tmpFile -Force -ErrorAction SilentlyContinue }

if ($fail -gt 0) { Emit "RESULT: $fail failed"; exit 1 }
Emit 'RESULT: all refs in sync'
exit 0
