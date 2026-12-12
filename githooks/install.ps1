# ZHC 门禁钩子安装脚本（新克隆 / 换机后一键重建）
# 作用：把 git 的钩子目录指向库内正本 githooks/，使两道门禁随仓库版本管理。
# 用法：powershell -ExecutionPolicy Bypass -File githooks/install.ps1
#       powershell -ExecutionPolicy Bypass -File githooks/install.ps1 -InstallRefGuards
#            仅当回退到 git 2.56.0 时才加该开关，安装 refguard / refsync 应急别名。
# 说明：历史缺陷——钩子原只存在于 .git/hooks/（不入库），新克隆或换机后
#       pre-commit / pre-push 静默消失，而 CI 只覆盖 11 项可验证子集，
#       本地两道全量门禁形同虚设。改用 core.hooksPath 指向库内目录后，
#       钩子与仓库同源、同版本、可回溯。

param(
    [switch]$InstallRefGuards
)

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

# 1) 钩子安装（core.hooksPath）挪到第 6 步：镜像必须在 CRLF 归一之后复制，
#    否则镜像拿到的是归一前字节，C30 的「镜像 ≡ 正本」判据当场就不成立。


# 共用脚本不是钩子，而是被两个钩子 source 的，同受 LF 约束：
# CRLF 会让 sh 报 $'\r': command not found，闸门静默失效。
#   check-git-version.sh         git 版本闸门（2026-12-09 加固）
#   check-worktree-integrity.sh  工作区受控文件完整性（2026-12-09 加固）
# commit-msg（39.44.26 新增）：提交信息字节门禁，与 pre-commit / pre-push 同为 sh 执行件，
#   同样要求 LF，故一并纳入本循环的「在位 + CRLF 归一」处理，不另写一段。
# post-checkout / post-merge（39.44.35 新增）：工作区在场快照钩子，每次检出 / 合并之后落一条快照，
#   用来把「文件无声成批消失」的时间点钉到秒级。同属 sh 执行件、同受 LF 约束，一并纳入本循环。
#   特别注意：这两件是 fail-open 的（任何失败都 exit 0，绝不阻断检出），所以 CRLF 检出既不会报错
#   也不会拦人，只会让快照永远不落 —— 比 fail-closed 钩子更难发现，更该在安装期就归一。
foreach ($h in @('pre-commit', 'pre-push', 'commit-msg', 'post-checkout', 'post-merge', 'check-git-version.sh', 'check-worktree-integrity.sh')) {
    $f = Join-Path $hooksDir $h
    if (-not (Test-Path $f)) {
        Write-Host "[FAIL] 缺少门禁文件: $h" -ForegroundColor Red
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

# 4) 引用守卫别名：2026-12-08 起默认不再安装
#    背景：原「多级 ref 写入静默失败」的根因已改判为 git 2.56.0 UCRT64 构建缺陷，
#    换 D:\DevEnv\Git-2.47.1（PortableGit 2.47.1.windows.1）后已根治，多级 ref 正常。
#    两个守卫工具（git_ref_guard.py / sync-origin-ref.ps1）手写引用文件本身会制造
#    packed-refs 与 loose 双写不一致，是 fetch 报 cannot lock ref 与 reset 静默回退
#    的成因，故降级为「仅在回退到 2.56.0 时才可能需要」的应急件。
#    详见 分发/说明.md 39.27~39.33 与 .github/ci/README.md「现行结论」。
#    需要应急启用时显式加 -InstallRefGuards 开关。
if ($InstallRefGuards) {
    git -C $root config alias.refguard "!python -X utf8 '方案/工具/git_ref_guard.py'"
    if ($LASTEXITCODE -eq 0) {
        Write-Host '[WARN] 已配置 git refguard（应急件，仅回退到 git 2.56.0 时才需要）'
    } else {
        Write-Host '[WARN] 配置 alias.refguard 失败，可直接用 python 方案/工具/git_ref_guard.py'
    }

    $syncScript = Join-Path $hooksDir 'sync-origin-ref.ps1'
    if (Test-Path $syncScript) {
        git -C $root config alias.refsync "!powershell -ExecutionPolicy Bypass -File 'githooks/sync-origin-ref.ps1'"
        if ($LASTEXITCODE -eq 0) {
            Write-Host '[WARN] 已配置 git refsync（应急件，仅回退到 git 2.56.0 时才需要）'
        } else {
            Write-Host '[WARN] 配置 alias.refsync 失败，可直接用 powershell -File githooks/sync-origin-ref.ps1'
        }
    } else {
        Write-Host '[WARN] 缺少 githooks/sync-origin-ref.ps1，跳过 refsync 别名'
    }
} else {
    Write-Host '[SKIP] 未安装 refguard / refsync 别名（已降级为应急件；如需安装加 -InstallRefGuards）'
    # 清掉历史遗留别名，避免旧别名把已降级的工具当日常命令用
    foreach ($a in @('refguard', 'refsync')) {
        git -C $root config --get "alias.$a" | Out-Null
        if ($LASTEXITCODE -eq 0) {
            git -C $root config --unset "alias.$a"
            Write-Host "[FIX] 已移除历史别名 git $a"
        }
    }
}

# 5) 清理 .git/hooks 下的同名旧副本，避免两处漂移
$legacy = Join-Path $root '.git/hooks'
foreach ($h in @('pre-commit', 'pre-push', 'commit-msg', 'post-checkout', 'post-merge')) {
    $old = Join-Path $legacy $h
    if (Test-Path $old) {
        $stamp = Get-Date -Format 'yyyyMMdd_HHmmss'
        Rename-Item -Path $old -NewName "$h.superseded.$stamp" -Force
        Write-Host "[FIX] 已隔离旧副本 .git/hooks/$h -> $h.superseded.$stamp"
    }
}

# 6) 安装钩子镜像并指向镜像目录（39.44.36 新增）
#    由来：E1~E8 受控实验确认本机 Git 2.47.1.windows 在「目标目录内文件集减少时」
#    会整目录删除且不重建（第 5 次 2009 件、第 6 次 6 件均为此形，status 只剩 ' D'）。
#    钩子若只存在于工作区 githooks/，同一缺陷可让全部门禁一并哑火。.git/ 不参与检出，
#    镜像不受该缺陷影响；正本仍入库、仍逐件可回溯，镜像只是执行副本。
$mirrorDir = Join-Path $root '.git/zhc-hooks'
New-Item -ItemType Directory -Path $mirrorDir -Force | Out-Null
$mirrorFiles = @('pre-commit', 'pre-push', 'commit-msg', 'post-checkout', 'post-merge',
                 'check-git-version.sh', 'check-worktree-integrity.sh', 'sync-origin-ref.ps1', 'install.ps1')
foreach ($mf in $mirrorFiles) {
    $src = Join-Path $hooksDir $mf
    if (-not (Test-Path $src)) {
        Write-Host "[FAIL] 缺少钩子正本: $src" -ForegroundColor Red
        exit 1
    }
    Copy-Item -LiteralPath $src -Destination (Join-Path $mirrorDir $mf) -Force
}
Write-Host "[ OK ] 钩子镜像已安装: .git/zhc-hooks（$($mirrorFiles.Count) 件）" -ForegroundColor Green

git -C $root config core.hooksPath '.git/zhc-hooks'
if ($LASTEXITCODE -ne 0) {
    Write-Host '[FAIL] 写入 core.hooksPath 失败' -ForegroundColor Red
    exit 1
}
$resolved = (git -C $root config --get core.hooksPath).Trim()
Write-Host "core.hooksPath = $resolved"
if ($resolved -ne '.git/zhc-hooks') {
    Write-Host "[FAIL] core.hooksPath = $resolved（应为 .git/zhc-hooks）" -ForegroundColor Red
    exit 1
}
$drift = @()
foreach ($mf in $mirrorFiles) {
    $h1 = (Get-FileHash -LiteralPath (Join-Path $hooksDir $mf) -Algorithm SHA256).Hash
    $h2 = (Get-FileHash -LiteralPath (Join-Path $mirrorDir $mf) -Algorithm SHA256).Hash
    if ($h1 -ne $h2) { $drift += $mf }
}
if ($drift.Count -gt 0) {
    Write-Host ("[FAIL] 镜像与正本不一致：" + ($drift -join '、')) -ForegroundColor Red
    exit 1
}
Write-Host "[ OK ] 镜像与正本逐件一致（$($mirrorFiles.Count) 件 SHA256 相符）" -ForegroundColor Green

Write-Host '[PASS] 门禁钩子安装完成：core.hooksPath = .git/zhc-hooks（镜像为执行副本，正本 githooks/ 随仓库版本管理）'
exit 0
