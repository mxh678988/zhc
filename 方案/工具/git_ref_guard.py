#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ZHC 远程跟踪引用守卫（本仓库正本）

背景（现象与根因定性）
----------------------
在 AI Agent 沙箱会话内操作本仓库时，需要为 ref 新建子目录层级（如
refs/remotes/origin/main）会静默返回 0 但不落盘。实证表现：
`git fetch origin -v` 打印 `* [new branch] main -> origin/main`、rc=0，
但 `.git/refs/remotes/origin/` 目录随后为空、`.git/packed-refs` 也无记录，
于是 `git status -sb` 长期显示 `## main...origin/main [gone]`，
`git rev-parse origin/main` 报 ambiguous argument；而 `git ls-remote` 一切正常。

根因（2026-12-06 定性）：不在 git、不在仓库、不在权限，而在 AI Agent 沙箱的
文件系统虚拟化层（过滤驱动 wcifs / bindflt / luafv），其 overlay 把新建目录
的写入整体丢弃，退出码仍为 0。决定性证据：`refs/heads/guardx/.keep` 看守文件
在 `git update-ref refs/heads/guardx/y` 后连同目录一起消失。已排除 git 版本缺陷、
ACL、reftable 后端、fetch refspec、仓库损坏、8.3 短名等因素；单层 ref
（refs/heads/main）写入正常，仅“需新建子目录”的 ref 失败。
完整判定依据见 .github/ci/README.md「根因定性（2026-12-06）」。
用户本人直接在 cmd / PowerShell / GitHub Desktop 操作不在该沙箱内，不受影响。

因此本脚本不走 `git update-ref`（同样会被静默吞掉），而是直接维护
`.git/packed-refs` 文本：packed-refs 是 git 官方支持的引用存储文件，
读取优先级与松散 ref 等价；直接改写它不建目录、不改配置、不碰远端。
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

推荐固化为仓库本地命令：
    git refguard   ->  python <repo>/方案/工具/git_ref_guard.py
    git pull-ref   ->  git fetch --prune origin && python <repo>/方案/工具/git_ref_guard.py

退出码：0 = 全部目标跟踪引用有效；1 = 需要人工介入。

禁止事项（Agent 沙箱会话内）
----------------------------
不要用 `git gc` / `git repack` / `git prune` 去“修”此现象：在 Agent 沙箱会话内
实测会清空 .git 结构，属不可逆破坏。修复只走 packed-refs 增量改写，或改用
`githooks/sync-origin-ref.ps1`（先 ls-remote 取真值，再落 loose ref 单文件）。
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
