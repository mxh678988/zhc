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

## 远端跟踪引用守卫（修复：`origin/main` 静默丢失导致 status 长期显示 `[gone]`）

需要为 ref 新建子目录层级时（如 `refs/remotes/origin/main`），`git fetch` /
`git update-ref` 一律返回 0 却不落盘。**根因已于 2026-12-06 定性为 AI Agent 沙箱的
文件系统虚拟化层（过滤驱动 `wcifs` / `bindflt` / `luafv`），不是 git 版本缺陷、不是
仓库损坏、也不是 ACL 问题**——详见本章末「根因定性」。
实证：`git fetch origin -v` 打印 `* [new branch] main -> origin/main`，随后
`.git/refs/remotes/origin/` 为空、`packed-refs` 也无记录，于是 `git status -sb` 长期
显示 `## main...origin/main [gone]`、`git rev-parse origin/main` 报 ambiguous argument，
而 `git ls-remote` 一切正常。已排除 ACL、reftable、refspec、仓库损坏、8.3 短名等因素；
单层 ref（`refs/heads/main`）写入正常，仅"需新建子目录"的 ref 失败。

修复有两条路，**正本是 `githooks/sync-origin-ref.ps1`**（见本章末「Agent 沙箱内的安全
同步方式」）：以 .NET 直写 loose ref 单文件，走 git 自身读引用的路径，链路最短、无解释
层歧义。

`方案/工具/git_ref_guard.py` 是兜底（跨平台、可批量多远端）：绕开 `update-ref`，直接增量
维护`.git/packed-refs`（git 官方引用存储，读取优先级低于松散 ref，两者并存时以松散 ref
为准），不建目录、不改配置、不碰远端。安全设计：先以 `ls-remote` 取远端真值（唯一可信
来源）→ 一致即一个字节都不写 → 写前备份 `packed-refs.bak.<时间戳>` → 原子替换 → 写后自
校验 → 备份自收敛。

```powershell
python 方案\工具\git_ref_guard.py            # 全远端 + main
python 方案\工具\git_ref_guard.py --dry-run  # 只查不写
git refguard --dry-run                       # 等价封装（alias 由 githooks/install.ps1 配置）
```

`git fetch` 不会更新 packed-refs 里的跟踪引用（写松散 ref 失败），因此**每次 fetch 后
需跑一次守卫**，否则 `status` 的 ahead/behind 会滞后于远端真值。

实测（2026-12-04）：`origin/main`、`backup/main` 均恢复为 `b9c3da0`，`git status -sb`
不再报 `[gone]`，`git fetch --prune origin` 后引用保持，复跑幂等（PASS）。

**禁止**用 `git gc` / `git repack` / `git prune` 去"修"此问题：在 Agent 沙箱会话内实测
（2026-12-04，D 盘仓库）会被清空 `.git` 结构，属不可逆破坏。修复只走上面两条路（直写
松散 ref / packed-refs 增量改写）。

### 根因定性（2026-12-06）

写入丢失发生在 **AI Agent 进程所在的沙箱**里，与 git、仓库、权限三者均无关。判定依据：

| 证据 | 结论 |
| --- | --- |
| 进程祖先链 `powershell ← MarvisAgent.exe ← sandbox_launcher.exe ← Marvis.exe ← explorer.exe`；在册过滤驱动 `wcifs=1`、`bindflt=1`、`luafv=1` | 操作落在文件系统虚拟化 overlay 内，新建目录被整体丢弃，退出码仍为 0 |
| `refs/heads/guardx/.keep` 看守文件在 `git update-ref refs/heads/guardx/y` 后连同目录一起消失 | git 不会删除非空目录，丢失由 overlay 造成（决定性证据） |
| 单层 ref（`refs/heads/main`、`refs/custom/aa`）写入正常；同序列 `mkdir → 写 lock → os.replace` 的 Python 复现中目录与文件均保留 | 仅"git 需新建子目录层级"的路径失败，非卷/非权限 |
| `.git/refs`、`.git/refs/heads` 的 ACL 为 Administrators/SYSTEM(F)、Authenticated Users(M)、Users(RX)；无 reftable（`core.repositoryformatversion=0`） | ACL、reftable 因素排除 |
| `core.fscache=false`、`core.ignorecase=false`、`windows.appendatomically=true`、`GIT_CONFIG_NOSYSTEM=1`、重定向 HOME 全部无效 | 与 git 配置项无关 |

因此：**用户本人直接在 cmd / PowerShell / GitHub Desktop 里操作不在该沙箱内，不受此缺陷
影响**；受影响的是 Agent 会话内的 git 写 ref 行为，本仓库的门禁与守卫脚本须按此前提设计。

### Agent 沙箱内的安全同步方式

`git fetch` 本身仍可用（写 `FETCH_HEAD` 平面文件成功），失败点只在"新建 refs 子目录"。
正本工具：`githooks/sync-origin-ref.ps1`（已入库，随仓库版本管理）。

```powershell
powershell -ExecutionPolicy Bypass -File githooks/sync-origin-ref.ps1
git refsync     # 等价封装（alias 由 githooks/install.ps1 配置）
```

`-Repo` 省略时自动取脚本所在仓库，因此克隆到任意路径均可直接用；需要覆盖其他远端/分支时
传 `-Remote backup -Branches main`。内部四步：`ls-remote` 取远端权威值 → `git fetch --quiet
<remote> <branch>` 预热 `FETCH_HEAD` → 以 .NET 直写 loose ref 单文件（不建目录、不经 git 的
ref 创建路径）→ `git rev-parse` 读回校验。读不到权威值即不写，复跑幂等。

实测（2026-12-06）：PR #6 合并后 `git fetch` 回显 `8f31b17..3f4ec39 main -> origin/main`，
但 `git rev-parse origin/main` 仍为 `8f31b17`、松散 ref 文件不存在、`packed-refs` 陈旧——
缺陷在 PR 合并路径上照样复现；跑本脚本后 `origin/main` = `3f4ec39`，`main...origin/main`
差异 0/0。

### 合并 / 检出后必检（门禁文件会被静默删除）

2026-12-06 实测：`gh pr merge --delete-branch` 期间的工作区更新会把 `githooks/pre-commit`、
`githooks/pre-push` 从工作区删掉（`git status --porcelain` 报两处 `D`），而 `core.hooksPath`
仍指向 `githooks`。此时两道本地门禁**静默失效**，status 看上去只是"多了两个删除"，极易漏过。

合并 PR、切换分支、检出后一律按序核查：

```powershell
git status --porcelain                                   # 不应出现 githooks/ 下的 D
git checkout -- githooks/pre-commit githooks/pre-push    # 出现即恢复
powershell -ExecutionPolicy Bypass -File githooks/install.ps1   # 重建 hooksPath 与别名
git refsync                                              # 校正 origin/main
```

确认恢复是否忠实，比对工作区与 `HEAD` 的 blob（两边应逐件同值）：

```powershell
git hash-object githooks/pre-commit githooks/pre-push
git rev-parse HEAD:githooks/pre-commit HEAD:githooks/pre-push
```

想快速确认门禁是否真在跑：`git commit --allow-empty -m "tmp"`，有 `[pre-commit] ...` 输出即在位，
随后 `git reset --hard <原 HEAD>` 回退（勿推送该空提交）。

*（内容由AI生成，仅供参考）*
