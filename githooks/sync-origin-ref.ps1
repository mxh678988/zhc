# ZHC remote-tracking ref sync (LEGACY / EMERGENCY ONLY)
#
# ⚠ 2026-12-08 降级：本脚本仅供「回退到 git 2.56.0 时」应急使用，日常流程不要跑。
#   根治方案是换 git 二进制：已部署 D:\DevEnv\Git-2.47.1（PortableGit 2.47.1.windows.1）
#   并把 <该目录>\cmd 放到机器级 PATH 首位，多级 ref 写入恢复正常，
#   fetch / push 能自己更新 remote-tracking ref。
#   依据：分发/说明.md 39.27 / 39.28 / 39.29 / 39.30，.github/ci/README.md「现行结论」。
#
# ⚠ 本脚本的原根因定性（「沙箱文件系统虚拟化层 wcifs / bindflt / luafv 丢弃目录写入」）
#   已于 2026-12-08 被同机 A/B 实证证伪：同一沙箱进程、同一组过滤驱动下，
#   2.47.1 的六项多级 ref 用例全部落地，2.56.0 全部失败。真正的根因是
#   git for Windows UCRT64 构建写多级 loose ref 时不建中间目录且静默吞掉失败。
#
# ⚠ 固有危害（回退使用时必须遵守）：手写 loose ref 必须在**所有** fetch / push /
#   push --delete 之后执行，否则会被远端动作覆盖或删除；fetch --prune 会直接删掉该文件。
#   另外手写 loose ref 与 packed-refs 并存会造成「双写不一致」，下一轮 fetch 会报
#   cannot lock ref ... is at X but expected Y，若脚本随后串联 reset --hard origin/main，
#   HEAD 会静默退回陈旧提交而 status 仍显示 clean —— 详见 分发/说明.md 39.30。
#
# 原说明（保留追溯）：
#   Inside the AI Agent sandbox the filesystem goes through a virtualization
#   overlay (wcifs / bindflt / luafv). When git has to CREATE a new subdirectory
#   under .git/refs (e.g. refs/remotes/origin/main), the write is silently
#   dropped: `git fetch` reports success and updates origin/main in its output,
#   but nothing lands on disk and `git status` keeps showing [gone] / stale
#   ahead-behind. Single-level refs (refs/heads/main) and plain files
#   (FETCH_HEAD) are unaffected.
#   ↑ 该定性已作废，见上方 2026-12-08 说明。
#
# What it does (avoids letting git write the ref):
#   1) ls-remote -> authoritative remote value (the only trusted source)
#   2) fetch <branch> -> primes FETCH_HEAD (a flat file, sandbox-safe)
#   3) .NET File.WriteAllText -> writes the loose ref file directly
#   4) git rev-parse -> read-back verification
#
# Usage (emergency only, after rolling back to git 2.56.0):
#   powershell -ExecutionPolicy Bypass -File githooks/sync-origin-ref.ps1
#   powershell -ExecutionPolicy Bypass -File githooks/sync-origin-ref.ps1 -Repo D:\DevEnv\zhc -Remote backup -Branches main
#   git refsync   # 该别名自 2026-12-08 起默认不再安装；应急时先跑
#                 #   githooks/install.ps1 -InstallRefGuards
#
# Notes:
#   - Never touch a ref whose remote value cannot be read; nothing is written on failure.
#   - Safe to re-run: idempotent, rewrites the same single file.
#   - Must run AFTER all fetch / push / push --delete; fetch --prune deletes the loose ref.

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
# 优先项目认证的 2.47.1：PATH 里的 2.56.0.windows.2 有静默 ref 写入缺陷（39.55 取证）
$gitCmd = ''
$c = 'D:\DevEnv\Git-2.47.1\cmd\git.exe'
if (Test-Path $c) { $gitCmd = $c }
if (-not $gitCmd) {
    $g = Get-Command git.exe -ErrorAction SilentlyContinue
    if ($g) { $gitCmd = $g.Source }
}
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
