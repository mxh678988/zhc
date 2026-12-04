# CI 门禁口径（架构自检）

本目录承载 GitHub Actions 侧的架构自检入口，与本地两道钩子构成同一套护栏。

## 三道门禁

| 层 | 位置 | 触发 | 覆盖 |
| --- | --- | --- | --- |
| 第一道 | `.git/hooks/pre-commit` | 每次 `git commit` | 全量 15 项架构自检 |
| 第二道 | `.git/hooks/pre-push` | 每次 `git push` | 全量 15 项 + 单 blob >50MB 拦截 |
| 第三道 | `.github/workflows/arch-selfcheck.yml` | push/PR 到 `main`、手动 | CI 可验证子集 11 项 |

前两道属本地、可被 `--no-verify` 绕过；第三道在 GitHub 侧独立执行，用于兜住绕过本地钩子的推送。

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
