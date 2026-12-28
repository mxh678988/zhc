---
AIGC:
    Label: "1"
    ContentProducer: 001191440300708461136T1XGW3
    ProduceID: 350ab7144af9618434cdce7bfa6d84e8_197d1e0aef8311f1a20652540072b1e8
    ReservedCode1: EzolWsW6eGjtg8madXSzOoJkDGU+OqLgX4xvj6eP4Qzsi7ywpa9zdnUVKLinvlJvNoVHnhghT0+UaX3gfLCjgyFReywa+JlaLpRET8FFB82k+FWtPPRn5MzkWGOwVAb5d+/Gu01v2/axmvxA3AKJ9sOJ28T7XwKEhxm5K+FsbVPzYq6pUqSdY3vThI4=
    ContentPropagator: 001191440300708461136T1XGW3
    PropagateID: 350ab7144af9618434cdce7bfa6d84e8_197d1e0aef8311f1a20652540072b1e8
    ReservedCode2: EzolWsW6eGjtg8madXSzOoJkDGU+OqLgX4xvj6eP4Qzsi7ywpa9zdnUVKLinvlJvNoVHnhghT0+UaX3gfLCjgyFReywa+JlaLpRET8FFB82k+FWtPPRn5MzkWGOwVAb5d+/Gu01v2/axmvxA3AKJ9sOJ28T7XwKEhxm5K+FsbVPzYq6pUqSdY3vThI4=
---

# CI 门禁口径（架构自检）

本目录承载 GitHub Actions 侧的架构自检入口，与本地两道钩子构成同一套护栏。

## 三道门禁

| 层 | 位置 | 触发 | 覆盖 |
| --- | --- | --- | --- |
| 第一道 | `githooks/pre-commit`（经 `core.hooksPath` 生效） | 每次 `git commit` | 全量 15 项架构自检 |
| 第二道 | `githooks/pre-push`（经 `core.hooksPath` 生效） | 每次 `git push` | 全量 15 项 + 单 blob >50MB 拦截 + 待推送提交敏感数据三层扫描 |
| 第三道 | `.github/workflows/arch-selfcheck.yml` | push/PR 到 `main`、手动 | CI 可验证子集 11 项 |

前两道属本地、可被 `--no-verify` 绕过；第三道在 GitHub 侧独立执行，用于兜住绕过本地钩子的推送。

## 管理员不可绕过（enforce_admins）

`main` 的 `enforce_admins` 已于 2026-12-06 置为 `true`。此前为 `false` 时，仓库管理员
推送即便未满足必需检查也照常放行，远端仅回显 `Bypassed rule violations`——第三道门禁
实为「事后审计」，拦不住任何人。

置为 `true` 后的效果（已实测）：对 `main` 的直接推送在必需检查 `架构自检（CI 可验证
子集 11 项）` 缺位时被远端拒绝：

```
remote: error: GH006: Protected branch update failed for refs/heads/main.
remote: - Required status check "架构自检（CI 可验证子集 11 项）" is expected.
! [remote rejected] main -> main (protected branch hook declined)
```

因此**单人仓库也必须走分支 + PR**：推特性分支 → CI 在分支上跑出该检查 → 合并到 `main`。
本地两道钩子仍然生效，但不再是唯一屏障。

修改设置时注意一个 API 坑：`PUT /repos/{owner}/{repo}/branches/{main}/protection/enforce_admins`
子端点在本仓库返回 404（即使 token 具备 `admin` 权限、读端点正常）。可用路径是整体
`PUT /repos/{owner}/{repo}/branches/main/protection`，回填读到的既有配置并把
`enforce_admins` 置 `true`；`required_status_checks`、`checks`、`strict` 等字段须原样
回填，否则会被一并覆盖。

## 本地门禁正本入库（修复：钩子原不入库导致门禁静默消失）

原先两道钩子只存在于 `.git/hooks/` 下（该目录不入版本库），新克隆或换机后
`pre-commit` / `pre-push` 静默消失，而 CI 仅覆盖 11 项——本地全量门禁等于凭空失效，
且没有任何提示。

现改为：正本入库于 `githooks/`，由 `core.hooksPath = githooks` 直接生效，钩子与仓库
同源、同版本、可回溯。安装/重建：

```powershell
powershell -ExecutionPolicy Bypass -File githooks/install.ps1
```

脚本做四件事：设 `core.hooksPath`、校验两份钩子存在、把 CRLF 归一为 LF（CRLF 会让
sh 报 `$'\r': command not found`）、把 `.git/hooks/` 下的同名旧副本重命名为
`*.superseded.<时间戳>` 以免两处漂移。

## 为什么 CI 只跑 11 项

`arch_check_ci.py` 只调用 `方案/工具/架构自检.py` 中已实现的检查函数，不改写任何源码，也不改变检查项总数（C09 要求 §5.3 声明 15 项 ≡ 实现 15 项）。

以下 4 项依赖体积较大的发布产物，按既定 `.gitignore` 口径不入库，CI 检出后无实物可核，故跳过：

| 编号 | 内容 | 跳过原因 |
| --- | --- | --- |
| C02 | 冻结档案 SHA256 逐件核验 | 冻结产物含不入库二进制 |
| C08 | 冻结台账与配套件指纹逐件相符 | 配套件含不入库产物 |
| C10 | 发布产物体核验（.vsix 内容与版本同号） | `.vsix` 按口径不入库 |
| C12 | 对外交付清单与 `分发/` 实物一一对应 | `分发/` 二进制按口径不入库 |

这 4 项的保障仍由本地前两道钩子在完整工作区承担；若要提升到服务端保障，须先决策是否把相关产物纳入版本库（与现行入库口径冲突），当前不做。

## 运行环境

- `runs-on: windows-latest`（与开发环境同构，避免路径分隔符与中文编码差异）
- Python 3.11（`setup-python`），`PYTHONUTF8=1`、`python -X utf8`
- 单次耗时约 1~2 分钟；`concurrency` 按 ref 串行，新推送取消旧运行

## 已实测结论

- 正向：`main` 上 push 与手动触发均为 success，11 项 PASS（2026-12-04）。
- 负向：在临时分支上以 `--no-verify` 提交并推送「基线数值偏离正式报告」（30/100 → 29/100），绕过本地两道钩子后，CI 判定 `failure`，C07 FAIL，输出「总体：不通过 —— 架构漂移，禁止合并/冻结新层」。验证用 PR 与分支已关闭删除，`main` 未受影响。

## 已知限额

GitHub Free 私有仓不支持分支保护规则（API 返回 403 `Upgrade to GitHub Pro`），因此无法在服务端强制「CI 通过才可合并」。当前护栏为：本地双钩子拦截 + CI 事后判定可见。

## 巡检

```powershell
gh run list --workflow arch-selfcheck.yml --limit 5
gh run view <run-id> --log | Select-String "合计|总体"
```

预期：`main` 最新一次 run 为 success；出现 failure 时按日志中 `[FAIL]` 的编号定位漂移点，修复后重新提交。

## 远端跟踪引用守卫（2026-12-08 改判：根因是 git 构建缺陷，已换二进制根治）

> **本节已整体改判，原定性作废。** 依据见 `分发/说明.md` 39.27 / 39.28 / 39.29 / 39.30。
> 原结论「根因是 AI Agent 沙箱的文件系统虚拟化层（`wcifs` / `bindflt` / `luafv`），
> **不是 git 版本缺陷**」已被同机 A/B 实证证伪。两个配套修复工具随之降级为
> 「仅在回退到 2.56.0 时才可能需要」的应急件，不再是日常流程的一部分。
> 下方「历史记录」保留原文仅供追溯，**不得作为现行判据**。

### 现行结论（2026-12-08）

**根因**：git for Windows 的 UCRT64 构建（`2.56.0.windows.2`，GitHub Desktop 内置的
`2.56.1.windows.1` 同理）在本机写**多级 loose ref**（`refs/heads/a/b`、`refs/remotes/origin/main`、
`refs/tags/v1/x`）时不创建中间目录，`lockfile` 打开失败后被清理，**错误未上报**——退出码 0、
`GIT_TRACE_REFS` 显示 `transaction_prepare: 0` / `finish: 0`，事务自认全部成功，但 ref 文件从未落地。
reflog 侧的同名多级目录却能正常创建，故这是 ref 写入路径专有的构建缺陷，不是通用 mkdir 失效。

**同机 A/B 对照（决定性证据）**：同一台机器、同一块 NVMe、同一用户权限、同一 PATH 段位。

| 用例 | 2.56.0.windows.2（UCRT64，原安装） | 2.47.1.windows.1（PortableGit） |
| --- | --- | --- |
| `branch feat/slash` | EXIT=0，ref **不落地** | EXIT=0，ref 落地 |
| `update-ref refs/heads/deep/a/b` | EXIT=0，不落地 | EXIT=0，落地 |
| `update-ref refs/remotes/origin/feat/x` | EXIT=0，不落地 | EXIT=0，落地 |
| `tag v1/sub/x` | EXIT=0，不落地 | EXIT=0，落地 |
| `update-ref refs/heads/plain`（单级对照） | EXIT=0，落地 | EXIT=0，落地 |
| `*.lock` 残留 | 0 把 | 0 把 |

失败侧同样 `LOCKS=0`，即与锁残留无关。**最关键的推论**：这组实验是在同一个 Agent 沙箱进程、
同一组过滤驱动下做的，`2.47.1` 全部通过 —— 因此「沙箱虚拟化层丢弃目录写入」这一原定性
**不成立**，写入丢失由 git 二进制自身造成。

**现行处置**：已部署 `D:\DevEnv\Git-2.47.1`（PortableGit 2.47.1.windows.1，非系统盘）并把
`D:\DevEnv\Git-2.47.1\cmd` 插到机器级 `PATH` 首位；原 `D:\Program Files\Git`（2.56.0）**完好未动**，
仍在 `PATH` 中，随时可回退。换版后：

- `fetch` / `push` 能正常更新 remote-tracking ref，**不再需要任何 ref 守卫脚本**；
- 多级分支名 / 多级 tag 可正常使用（不再需要用无斜杠分支名规避）；
- `core.hooksPath=githooks` 不受影响，`pre-commit` / `pre-push` 在 `sh.exe` 下照常执行。

**核远端真值的唯一依据仍然是 `git ls-remote origin refs/heads/main`**。这是纪律问题，不因换版放松：
`git rev-parse` 对不存在的 ref 会原样回显字面名，把「ref 已丢」伪装成「ref 正常」；必须用
`git rev-parse --verify refs/remotes/origin/main`，返回 40 位十六进制才算存在。

**回退到 2.56.0 时**才需要重新启用 `githooks/sync-origin-ref.ps1` 或
`方案/工具/git_ref_guard.py`，且必须遵守下方「两个遗留工具的降级说明」。

### 两个遗留工具的降级说明（2026-12-08）

`githooks/sync-origin-ref.ps1` 与 `方案/工具/git_ref_guard.py` 建立在已被证伪的根因前提上，
**默认不再安装 `git refsync` / `git refguard` 别名，也不再是日常流程的一部分**。

| 工具 | 原手法 | 现行状态 | 若回退到 2.56.0 时使用须知 |
| --- | --- | --- | --- |
| `githooks/sync-origin-ref.ps1` | 以 .NET 直写 loose ref 单文件 | 降级为应急件 | 写 loose ref 必须放在**所有** `fetch` / `push` / `push --delete` **之后**，否则会被远端动作覆盖或删除；`fetch --prune` 更会直接删掉该文件 |
| `方案/工具/git_ref_guard.py` | 增量改写 `.git/packed-refs` | 降级为应急件 | 直写 `packed-refs` 会产生 **packed 与 loose 双写不一致**，正是 `fetch` 报 `cannot lock ref ... is at X but expected Y` 的成因；使用后必须确认同名 loose 文件已清除 |

**这两个工具的固有危害必须在 2.47.1 下明确记录**：它们都在绕开 git 的 ref 事务去手写引用文件，
而「`packed-refs` 与 loose 文件双写不一致」本身会引发比原缺陷更隐蔽的故障 —— `fetch` EXIT=1 之后
若脚本继续串联 `reset --hard origin/main`，`origin/main` 会回落到 `packed-refs` 里的陈旧值，
`reset` **静默把 HEAD 退回到很久以前的提交**，工作区整体变旧，而 `git status` 仍显示 clean、
`fsck` 仍为 0 错误，没有任何信号提示。详见 `分发/说明.md` 39.30 / 39.31 / 39.32 / 39.33。

### 历史记录（2026-12-04 ~ 2026-12-06，原定性，已作废）

> 以下为改判前的原文，保留用于追溯当时的观测与推论路径。其中「根因是沙箱虚拟化层、
> 已排除 git 版本缺陷」「禁止 `git gc` / `repack` / `prune`，会清空 `.git` 结构」两条
> **均已被 2026-12-08 实测推翻**：换 git 二进制即根治；`git gc` / `git fsck --full`
> 在 2.56.0 下也是 EXIT=0、0 错误（ref 写不进去不会在对象层留痕，故 fsck 从不是此问题的判据）。

原现象描述：需要为 ref 新建子目录层级时（如 `refs/remotes/origin/main`），`git fetch` /
`git update-ref` 一律返回 0 却不落盘；`git fetch origin -v` 打印 `* [new branch] main -> origin/main`，
随后 `.git/refs/remotes/origin/` 为空、`packed-refs` 也无记录，`git status -sb` 长期显示
`## main...origin/main [gone]`、`git rev-parse origin/main` 报 ambiguous argument，而 `git ls-remote`
一切正常。当时已排除 ACL、reftable、refspec、仓库损坏、8.3 短名、`core.fscache`、`core.symlinks`、
杀软拦截（手工复刻 `建目录 → 写 .lock → Move-Item 改名` 三步全成功，随后 `git rev-parse` 立刻可读）。

原「决定性证据」（`refs/heads/guardx/.keep` 看守文件在 `git update-ref refs/heads/guardx/y` 后
连同目录一起消失）可被历史证伪：在 2.47.1 下同一命令会正常建目录并保留 `.keep`，故该现象是
git 内存中的 ref 事务路径未触发 `safe_create_leading_directories` 所致，不是外部 overlay 删除。


### 合并 / 检出后必检（门禁文件会被静默删除）

2026-12-06 实测：`gh pr merge --delete-branch` 期间的工作区更新会把 `githooks/pre-commit`、
`githooks/pre-push` 从工作区删掉（`git status --porcelain` 报两处 `D`），而 `core.hooksPath`
仍指向 `githooks`。此时两道本地门禁**静默失效**，status 看上去只是"多了两个删除"，极易漏过。

> 口径 v4（2026-12-10）：`--delete-branch` 已恢复允许（便携包 gh 路径下 5/5 未复现撞锁），但本条风险不随之消失——合并后仍须复查 `git status --porcelain` 无 `D` 行。

合并 PR、切换分支、检出后一律按序核查：

```powershell
git status --porcelain                                   # 不应出现 githooks/ 下的 D
git checkout -- githooks/pre-commit githooks/pre-push    # 出现即恢复
git config --get core.hooksPath                          # 应为 .git/zhc-hooks（口径 v5，见下）
git ls-remote origin refs/heads/main                     # 远端真值（唯一可信来源）
git rev-parse --verify refs/remotes/origin/main          # 本地跟踪 ref，须与上一行一致
```

> 口径 v5（2026-12-28）：安装目录已迁到 **`.git/zhc-hooks`**（由 `githooks/install.ps1` 从 `githooks/`
> 复制），不再直接指向工作区 `githooks`——工作区件在合并/检出时会被静默删掉，装进 `.git` 才不受影响。
> 因此「`core.hooksPath` 读到 `githooks`」本身就是**过期安装**，须重跑 `install.ps1`；同时**装进去的
> 副本要跟 `githooks/` 逐字节同源**，否则改完钩子没重装，门禁仍按旧版执行且毫无提示。
> 这两项连同 git 版本、`.git` 锁残留、提交消息字节口径，已固化为只读核对脚本：

```powershell
python -X utf8 方案\工具\核对门禁钩子.py          # 0=通过 1=有 FAIL
python -X utf8 方案\工具\核对门禁钩子.py --json   # 供其它脚本引用
```

`git refsync` / `git refguard` 自 2026-12-08 起**默认不再安装**（换 git 2.47.1 后已无必要，
且两者手写引用文件会制造 `packed-refs` 与 loose 双写不一致），详见本章「两个遗留工具的降级说明」。

确认恢复是否忠实，比对工作区与 `HEAD` 的 blob（两边应逐件同值）：

```powershell
git hash-object githooks/pre-commit githooks/pre-push
git rev-parse HEAD:githooks/pre-commit HEAD:githooks/pre-push
```

想快速确认门禁是否真在跑：`git commit --allow-empty -m "tmp"`，有 `[pre-commit] ...` 输出即在位，
随后 `git reset --hard <原 HEAD>` 回退（勿推送该空提交）。

### 提交消息字节口径与 squash 合并后对齐（2026-12-28）

2026-12-28 的 1.0.29 收口一次性撞了四道闸，全部记为纪律：

| # | 闸 | 现象 | 纪律 |
| --- | --- | --- | --- |
| 1 | `check-git-version.sh` | 用 `D:\Program Files\Git\cmd\git.exe`（2.56.0.windows.2）提交被拒：该版本已知静默写 ref 缺陷 | 提交/推送一律显式用 `D:\DevEnv\Git-2.47.1\cmd\git.exe`，不依赖 PATH 解析顺序 |
| 2 | `pre-commit` 架构自检 C23 | `PASS 35 / FAIL 1`，越界 2 处：`推理/冻结/ZHC-AGENT-1.2`、`推理/冻结/ZHC-AGENT-1.3` 下的 `zhc智能体.py` 带 BOM | 冻结快照是源件逐字节拷贝，**不能为过 C23 去改快照字节**；按「冻结件」口径登记进 `方案/基线数据/py编码_存量豁免.json`（本轮 45→47）并写明成因 |
| 3 | `commit-msg` | 提交被拒：消息文件以 UTF-8 BOM 开头（`EF BB BF`），`git log` 首字符带 U+FEFF 会让按 subject 前缀匹配的发布脚本断链 | 消息文件必须**无 BOM、无 CR**：勿用 PowerShell `Out-File -Encoding utf8` / `Encoding::UTF8`（二者默认带 BOM），改用 `[System.IO.File]::WriteAllText(路径, 文本, [System.Text.UTF8Encoding]::new($false))` 或直接写 `\n` 文本；本次以 `write_file` 落盘一次通过 |
| 4 | 远端分支保护 `GH006` | `main` 受保护，要求状态检查「架构自检（CI 可验证子集）」，`git push origin main` 被 remote 拒绝 | 单人仓库也走「推特性分支 → `gh pr create` → CI 在分支上跑绿 → `gh pr merge --squash --delete-branch`」 |

`squash` 合并后本地与远端必然分叉（远端是一个 squash 提交，本地仍是 N 个原提交）。对齐前**先证树等**，
再快进，不允许盲 `reset`：

```powershell
git fetch origin main
git diff --stat <本地HEAD> origin/main     # 必须为空（零差异）
git merge --ff-only origin/main             # 分叉时会失败，属预期
git reset --hard origin/main                # 仅在零差异前提下使用
git status --porcelain                      # tracked 应为空
python -X utf8 方案\工具\核对门禁钩子.py     # 合并后复核钩子仍在位
```

`gh` 便携包路径为 `D:\DevEnv\gh-2.106.1\bin\gh.exe`，它启动子进程需要 PATH 里有 git，否则报
`unable to find git executable in PATH`——调用时把 `D:\DevEnv\Git-2.47.1\cmd` 一并放进该子进程 PATH。

### 工作区被成批移入回收站（2026-12-28 实测，处置手册）

`gh pr merge --delete-branch` 之后紧接着一次 `git fetch` / 快进，本机出现过「整个 `方案/` 目录被移入
回收站」的情况：`git status --porcelain` 瞬时报 **3091 条 `D`**，而 `git log` 一切正常、`git fsck` 也不报错。
判别与恢复按序执行，**不要 rebase、不要重新 clone**：

```powershell
git status --porcelain --untracked-files=no   # 大批 D：跟踪文件已不在工作区
git checkout -- .                             # 从索引整件恢复被删的跟踪文件（内容以 HEAD 为准）
```

未跟踪件（评测样本、日志、工具草稿）不在 git 里，只能从回收站取回。回收站条目用 Shell COM 定位原始路径：

```powershell
$shell = New-Object -ComObject Shell.Application
$shell.Namespace(10).Items() | ForEach-Object {
  $from = $_.ExtendedProperty('System.Recycle.DeletedFrom')
  if ($from -like 'D:\DevEnv\zhc*') { $from + ' || ' + $_.Name + ' || ' + $_.Path }
}
```

两类条目要分开处理：**单文件条目**（`$Rxxxxxx.md` 等）从容器路径逐件拷回；**目录条目**
（`$Rxxxxxx` 无扩展名，实为一棵子树的快照）先 `robocopy` 或 `os.walk` 到暂存区，再按「目标不存在才拷、
存在则哈希比对」回填，**绝不用整目录覆盖**——覆盖会把 `git checkout` 刚恢复的跟踪件换回旧字节。
大体积目录（如 `方案/训练产物` 17.9 GB）不要先拷再删，直接 `Move-Item` 回原位。
最后核对：`git status --porcelain`（tracked 应为空）、架构自检、`python -X utf8 方案\工具\核对门禁钩子.py`。

> 该脚本已内置本条判据（「工作区完整性」项）：跟踪文件缺失即 FAIL 并给出 `git checkout -- .` 修法。
> 纪律：任何 merge / 快进 / 检出之后，先看 `git status --porcelain` 有无成批 `D`，再谈其它结论。

*（内容由AI生成，仅供参考）*
