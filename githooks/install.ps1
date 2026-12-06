# ZHC 门禁钩子安装脚本（新克隆 / 换机后一键重建）
# 作用：把 git 的钩子目录指向库内正本 githooks/，使两道门禁随仓库版本管理。
# 用法：powershell -ExecutionPolicy Bypass -File githooks/install.ps1
# 说明：历史缺陷——钩子原只存在于 .git/hooks/（不入库），新克隆或换机后
#       pre-commit / pre-push 静默消失，而 CI 只覆盖 11 项可验证子集，
#       本地两道全量门禁形同虚设。改用 core.hooksPath 指向库内目录后，
#       钩子与仓库同源、同版本、可回溯。

$ErrorActionPreference = 'Continue'

$root = (git -C $PSScriptRoot rev-parse --show-toplevel) 2>$null
if ($LASTEXITCODE -ne 0 -or -not $root) {
    Write-Host '[FAIL] 无法定位仓库根目录' -ForegroundColor Red
    exit 1
}
$root = $root.Trim()

$hooksDir = Join-Path $root 'githooks'
if (-not (Test-Path $hooksDir)) {
    Write-Host "[FAIL] 缺少钩子正本目录: $hooksDir" -ForegroundColor Red
    exit 1
}

# 1) 指向库内正本（相对仓库根，随克隆迁移）
git -C $root config core.hooksPath 'githooks'
if ($LASTEXITCODE -ne 0) {
    Write-Host '[FAIL] 写入 core.hooksPath 失败' -ForegroundColor Red
    exit 1
}

# 2) 校验：git 是否真的从库内目录解析钩子
$resolved = (git -C $root config --get core.hooksPath).Trim()
Write-Host "core.hooksPath = $resolved"

foreach ($h in @('pre-commit', 'pre-push')) {
    $f = Join-Path $hooksDir $h
    if (-not (Test-Path $f)) {
        Write-Host "[FAIL] 缺少钩子: $h" -ForegroundColor Red
        exit 1
    }
    # 3) 换行符必须是 LF，CRLF 会让 sh 报 $'\r': command not found
    $bytes = [IO.File]::ReadAllBytes($f)
    $crlf = $false
    for ($i = 0; $i -lt $bytes.Length - 1; $i++) {
        if ($bytes[$i] -eq 13 -and $bytes[$i + 1] -eq 10) { $crlf = $true; break }
    }
    if ($crlf) {
        $text = [IO.File]::ReadAllText($f).Replace("`r`n", "`n")
        [IO.File]::WriteAllText($f, $text, (New-Object System.Text.UTF8Encoding($false)))
        Write-Host "[FIX] $h 已由 CRLF 归一为 LF"
    }
    Write-Host "[OK] $h 就位 ($((Get-Item $f).Length) 字节)"
}

# 4) 名字简短化：把引用守卫挂成 git 子命令，避免每次敲长路径
#    注意本机 PowerShell 给原生 git 传参时会吞双引号，故单引号包裹脚本路径
git -C $root config alias.refguard "!python -X utf8 '方案/工具/git_ref_guard.py'"
if ($LASTEXITCODE -eq 0) {
    Write-Host '[OK] 已配置 git refguard（等价 git fetch 后修引用）'
} else {
    Write-Host '[WARN] 配置 alias.refguard 失败，可直接用 python 方案/工具/git_ref_guard.py'
}

# 4b) 沙箱内同步远端跟踪引用：git fetch 写 refs 子目录会静默失败，改走正本脚本
$syncScript = Join-Path $hooksDir 'sync-origin-ref.ps1'
if (Test-Path $syncScript) {
    git -C $root config alias.refsync "!powershell -ExecutionPolicy Bypass -File 'githooks/sync-origin-ref.ps1'"
    if ($LASTEXITCODE -eq 0) {
        Write-Host '[OK] 已配置 git refsync（沙箱内等价的 origin/main 修正）'
    } else {
        Write-Host '[WARN] 配置 alias.refsync 失败，可直接用 powershell -File githooks/sync-origin-ref.ps1'
    }
} else {
    Write-Host '[WARN] 缺少 githooks/sync-origin-ref.ps1，跳过 refsync 别名'
}

# 5) 清理 .git/hooks 下的同名旧副本，避免两处漂移
$legacy = Join-Path $root '.git/hooks'
foreach ($h in @('pre-commit', 'pre-push')) {
    $old = Join-Path $legacy $h
    if (Test-Path $old) {
        $stamp = Get-Date -Format 'yyyyMMdd_HHmmss'
        Rename-Item -Path $old -NewName "$h.superseded.$stamp" -Force
        Write-Host "[FIX] 已隔离旧副本 .git/hooks/$h -> $h.superseded.$stamp"
    }
}

Write-Host '[PASS] 门禁钩子安装完成：core.hooksPath = githooks（正本随仓库版本管理）'
exit 0
