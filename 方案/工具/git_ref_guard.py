#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ZHC 远程跟踪引用守卫（LEGACY / EMERGENCY ONLY，2026-12-08 降级）

⚠ 2026-12-08 降级：本脚本仅供「回退到 git 2.56.0 时」应急使用，日常流程不要跑。
  日常不需要任何 ref 守卫——根治方案是换 git 二进制：已部署
  D:\DevEnv\Git-2.47.1（PortableGit 2.47.1.windows.1）并把 <该目录>\cmd 放到
  机器级 PATH 首位，多级 ref 写入恢复正常，fetch / push 能自己更新 remote-tracking ref。
  依据：分发/说明.md 39.27 / 39.28 / 39.29 / 39.30，.github/ci/README.md「现行结论」。

背景（现象）
------------
在需要为 ref 新建子目录层级时（如 refs/remotes/origin/main），
`git fetch origin -v` 打印 `* [new branch] main -> origin/main`、rc=0，
但 `.git/refs/remotes/origin/` 目录随后为空、`.git/packed-refs` 也无记录，
于是 `git status -sb` 长期显示 `## main...origin/main [gone]`，
`git rev-parse origin/main` 报 ambiguous argument；而 `git ls-remote` 一切正常。

根因改判（2026-12-08，原定性作废）
----------------------------------
原定性（2026-12-06）为「AI Agent 沙箱的文件系统虚拟化层（过滤驱动
wcifs / bindflt / luafv）把新建目录写入整体丢弃，已排除 git 版本缺陷」。
该定性已被同机 A/B 实证证伪：**同一沙箱进程、同一组过滤驱动**下，
2.47.1.windows.1 的六项多级 ref 用例（branch a/b、update-ref heads deep/a/b、
update-ref remotes feat/x、tag v1/sub/x 等）全部落地，2.56.0.windows.2 全部静默失败；
单级 ref 两版都正常，两版 lock 残留均为 0。

真正的根因：git for Windows 的 UCRT64 构建写多级 loose ref 时**不创建中间目录**，
lockfile 打开失败后被清理，错误未上报——退出码 0、GIT_TRACE_REFS 显示
transaction_prepare: 0 / finish: 0，事务自认成功，ref 文件从未落地。
reflog 侧的同名多级目录却能正常创建，故这是 ref 写入路径专有的构建缺陷。
GitHub Desktop 内置的 2.56.1.windows.1 同样受影响。

原「决定性证据」（refs/heads/guardx/.keep 看守文件消失）可被历史证伪：
在 2.47.1 下同一命令正常建目录并保留 .keep。
另：`git fsck --full` 从不是此问题的判据——ref 写不进去不会在对象层留痕，
2.56.0 下 fsck 也是 EXIT=0 / 0 错误。

本脚本的手法与固有危害
----------------------
本脚本不走 `git update-ref`，而是直接增量改写 `.git/packed-refs` 文本。
**这在 2.47.1 下已无必要，且本身有危害**：直写 packed-refs 会与同名 loose ref
形成「双写不一致」，下一轮 fetch 会报
`cannot lock ref 'refs/remotes/origin/main': is at X but expected Y`；
若随后串联 `git reset --hard origin/main`，origin/main 会回落到 packed 里的陈旧值，
reset 静默把 HEAD 退回旧提交，而 status 仍显示 clean、fsck 仍 0 错误。
详见 分发/说明.md 39.30 / 39.31 / 39.32 / 39.33。
回退到 2.56.0 不得已使用时：写完必须确认同名 loose 文件已清除，且绝不在其后串联 reset。

本脚本已从 OpsCompass 项目迁移，改为通用实现（自动探测仓库与远端列表）。

安全设计
--------
1. 只读判定：先 `git ls-remote` 取远端真实值（唯一可信来源），再读 packed-refs；
   一致即退出，一个字节都不写（幂等）。
2. 写前备份：packed-refs 复制为 packed-refs.bak.<时间戳>，永不覆盖已有备份。
3. 原子替换：写同目录临时文件后 os.replace，避免半写。
4. 只增改目标行：其余 ref / peeled 行 / 注释头原样保留，并按 refname 排序插入。
5. 写后自校验：只判定“跟踪引用是否有效”（ref 可解析且等于远端、status 不含
   [gone]），不要求本地与远端同进度；ahead/behind 仅作信息提示。
6. 备份自收敛：默认保留最近 20 个备份，`--keep-backups 0` 表示不清理。
7. upstream 自愈：branch.<b>.remote / merge 被清空时补设（值正确则一个字节都不写）。

用法
----
    python 方案/工具/git_ref_guard.py                     # 当前仓库、全部远端、main
    python 方案/工具/git_ref_guard.py --repo D:\\DevEnv\\zhc
    python 方案/工具/git_ref_guard.py --remote origin --remote backup
    python 方案/工具/git_ref_guard.py --dry-run
    python 方案/工具/git_ref_guard.py --keep-backups 5

注意：`git refguard` 别名自 2026-12-08 起**默认不再安装**（见 githooks/install.ps1）。
需要应急调用时直接用 python 全路径，避免把已降级的工具当成日常命令。

退出码：0 = 全部目标跟踪引用有效；1 = 需要人工介入。

禁止事项
--------
1. 不要在 2.47.1 环境下跑本脚本：无必要，且会制造 packed/loose 双写不一致。
2. 不要为了「让 status 好看」而手写引用文件，核远端真值一律用
   `git ls-remote origin refs/heads/main`；本地用
   `git rev-parse --verify refs/remotes/origin/main`（`git rev-parse` 对不存在的
   ref 会原样回显字面名，把「ref 已丢」伪装成「ref 正常」）。
3. 原「禁止 git gc / repack / prune，实测会清空 .git 结构」一条**作废**：
   该现象与换版后的实测均不支持此论断，gc / fsck 在 2.56.0 下也能正常通过。
   仍建议不在 repo 有未完成事务时手工 gc，但这不是本缺陷的成因。
"""

from __future__ import annotations

import argparse
import datetime as _dt
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

DEFAULT_BRANCH = "main"
DEFAULT_KEEP_BACKUPS = 20
BACKUP_RE = re.compile(r"^packed-refs\.bak\.\d{8}_\d{6}$")


def run_git(repo: Path, *args: str) -> tuple[int, str]:
    """执行 git 命令，返回 (returncode, 合并输出)。不抛异常。"""
    try:
        proc = subprocess.run(
            ["git", "-C", str(repo), *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=120,
        )
        out = (proc.stdout or "") + (proc.stderr or "")
        return proc.returncode, out.strip()
    except Exception as exc:  # noqa: BLE001
        return 1, f"<git 调用异常: {exc}>"


def read_packed_refs(path: Path) -> list[str]:
    if not path.is_file():
        return []
    return path.read_text(encoding="utf-8", errors="replace").splitlines()


def find_ref_oid(lines: list[str], ref: str) -> str | None:
    for line in lines:
        s = line.strip()
        if not s or s.startswith("#") or s.startswith("^"):
            continue
        parts = s.split(" ", 1)
        if len(parts) == 2 and parts[1].strip() == ref:
            return parts[0].strip()
    return None


def upsert_ref(lines: list[str], ref: str, oid: str) -> tuple[list[str], str]:
    """增改 ref 一行，其余行保持原位，按 refname 排序插入。返回 (新行集合, 动作)。"""
    out: list[str] = []
    action = "appended"
    replaced = False
    for line in lines:
        s = line.strip()
        if s and not s.startswith("#") and not s.startswith("^"):
            parts = s.split(" ", 1)
            if len(parts) == 2 and parts[1].strip() == ref:
                out.append(f"{oid} {ref}")
                replaced = True
                action = "updated"
                continue
        out.append(line)

    if not replaced:
        insert_at = len(out)
        for idx, line in enumerate(out):
            s = line.strip()
            if s and not s.startswith("#") and not s.startswith("^"):
                parts = s.split(" ", 1)
                if len(parts) == 2 and parts[1].strip() > ref:
                    insert_at = idx
                    break
        out.insert(insert_at, f"{oid} {ref}")

    while out and not out[-1].strip():
        out.pop()
    return out, action


def prune_backups(packed: Path, keep: int) -> list[str]:
    if keep <= 0:
        return []
    parent = packed.parent
    if not parent.is_dir():
        return []
    names = sorted(n for n in (p.name for p in parent.iterdir()) if BACKUP_RE.match(n))
    doomed = names[: max(0, len(names) - keep)]
    removed: list[str] = []
    for name in doomed:
        try:
            (parent / name).unlink()
            removed.append(name)
        except OSError as exc:  # noqa: BLE001
            print(f"[WARN] 清理旧备份失败 {name}: {exc}")
    return removed


def ensure_upstream(repo: Path, remote: str, branch: str) -> list[str]:
    """补设 branch.<b>.remote / branch.<b>.merge，返回实际修复项。"""
    fixed: list[str] = []
    want = {"remote": remote, "merge": f"refs/heads/{branch}"}
    for key, val in want.items():
        rc, cur = run_git(repo, "config", "--get", f"branch.{branch}.{key}")
        if rc == 0 and cur.strip() == val:
            continue
        rc2, _ = run_git(repo, "config", f"branch.{branch}.{key}", val)
        if rc2 == 0:
            fixed.append(f"branch.{branch}.{key}={val}")
        else:
            print(f"[WARN] 写入 branch.{branch}.{key} 失败")
    return fixed


def list_remotes(repo: Path) -> list[str]:
    rc, out = run_git(repo, "remote")
    if rc != 0:
        return []
    return [line.strip() for line in out.splitlines() if line.strip()]


def resolve_repo(arg: str) -> Path:
    """--repo 缺省时从当前目录向上找 .git。"""
    start = Path(arg).resolve() if arg else Path.cwd().resolve()
    for cand in [start, *start.parents]:
        if (cand / ".git").is_dir():
            return cand
    return start


def fix_one(repo: Path, remote: str, branch: str, dry_run: bool, keep: int) -> tuple[bool, str]:
    """修复单个远端跟踪引用，返回 (是否有效, 摘要)。"""
    ref = f"refs/remotes/{remote}/{branch}"
    packed = repo / ".git" / "packed-refs"

    rc, out = run_git(repo, "ls-remote", remote, f"refs/heads/{branch}")
    if rc != 0 or not out:
        return False, f"[FAIL] {remote}: ls-remote 失败: {out or '<空>'}"
    remote_oid = out.split()[0].strip()
    if len(remote_oid) != 40:
        return False, f"[FAIL] {remote}: 远端返回异常: {out}"

    lines = read_packed_refs(packed)
    local_oid = find_ref_oid(lines, ref)
    if local_oid == remote_oid:
        tally = "已一致"
    elif dry_run:
        tally = f"[DRY] 待修复 {local_oid or '<不存在>'} -> {remote_oid}"
    else:
        ts = _dt.datetime.now().strftime("%Y%m%d_%H%M%S")
        if packed.is_file():
            backup = packed.with_name(f"packed-refs.bak.{ts}")
            if not backup.exists():
                shutil.copy2(packed, backup)
                print(f"  备份     : {backup.name}")
        new_lines, action = upsert_ref(lines, ref, remote_oid)
        header = "# pack-refs with: peeled fully-peeled sorted"
        if not new_lines or not new_lines[0].startswith("#"):
            new_lines.insert(0, header)
        tmp = packed.with_name(f"packed-refs.tmp.{os.getpid()}")
        tmp.write_text("\n".join(new_lines) + "\n", encoding="utf-8", newline="\n")
        os.replace(tmp, packed)
        removed = prune_backups(packed, keep)
        if removed:
            print(f"  清理旧备份: {len(removed)} 个")
        tally = f"[FIX] {action} -> {remote_oid}"

    rc2, ref_oid = run_git(repo, "rev-parse", "--verify", ref)
    rc3, status = run_git(repo, "status", "-sb")
    head_line = status.splitlines()[0].strip() if status else "<空>"
    ok = rc2 == 0 and ref_oid.strip() == remote_oid and "[gone]" not in head_line
    rc4, counts = run_git(repo, "rev-list", "--left-right", "--count", f"{ref}...{branch}")
    tally_extra = f"；差异 {counts}" if rc4 == 0 and counts else ""
    verdict = "[PASS]" if ok else "[WARN]"
    return ok, f"{verdict} {remote}/{branch}: {tally}{tally_extra}；status: {head_line}"


def main() -> int:
    ap = argparse.ArgumentParser(description="维护远程跟踪引用（绕开沙箱多级 ref 写入静默丢失）")
    ap.add_argument("--repo", default="", help="仓库路径，缺省从当前目录向上查找")
    ap.add_argument("--remote", action="append", default=None,
                    help="远端名，可重复；缺省为全部远端")
    ap.add_argument("--branch", default=DEFAULT_BRANCH, help=f"分支名，默认 {DEFAULT_BRANCH}")
    ap.add_argument("--dry-run", action="store_true", help="只检查不写入")
    ap.add_argument("--keep-backups", type=int, default=DEFAULT_KEEP_BACKUPS,
                    help=f"保留最近 N 个 packed-refs 备份，默认 {DEFAULT_KEEP_BACKUPS}，0=不清理")
    args = ap.parse_args()

    repo = resolve_repo(args.repo)
    if not (repo / ".git").is_dir():
        print(f"[FAIL] 不是 git 仓库: {repo}")
        return 1

    print(f"仓库    : {repo}")
    print(f"分支    : {args.branch}")

    remotes = args.remote or list_remotes(repo)
    if not remotes:
        print("[FAIL] 未发现任何远端")
        return 1
    print(f"远端    : {', '.join(remotes)}")

    all_ok = True
    fixed_targets: list[tuple[str, str]] = []
    for remote in remotes:
        rc, url = run_git(repo, "remote", "get-url", remote)
        if rc != 0:
            print(f"[FAIL] {remote}: 无 url 配置")
            all_ok = False
            continue
        ok, summary = fix_one(repo, remote, args.branch, args.dry_run, args.keep_backups)
        print(summary)
        all_ok = all_ok and ok
        if ok:
            fixed_targets.append((remote, args.branch))

    # upstream 只能指向一个远端：优先沿用既有配置，其次 origin，最后第一个远端
    if not args.dry_run and fixed_targets:
        rc_cur, cur_remote = run_git(repo, "config", "--get", f"branch.{args.branch}.remote")
        cur_remote = cur_remote.strip() if rc_cur == 0 else ""
        names = [r for r, _ in fixed_targets]
        if cur_remote in names:
            primary = cur_remote
        elif "origin" in names:
            primary = "origin"
        else:
            primary = names[0]
        for item in ensure_upstream(repo, primary, args.branch):
            print(f"[FIX] upstream {item}")

    print("[PASS] 全部跟踪引用有效" if all_ok else "[WARN] 存在无效跟踪引用，请人工复核")
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())
