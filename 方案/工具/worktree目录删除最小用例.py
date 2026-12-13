#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""E9 回归用例：worktree 场景下「目标目录文件集减少 → 整目录被删不重建」是否复现。

与 E8（`方案/工具/最小检出用例.py`）分工：E8 判主工作区的 `git switch`，
本用例判 `git worktree` 另一条检出路径——39.44.30 起的 6 次成批消失都发生在主工作区，
worktree 是否有同一缺陷此前从未验过；根因未到源码级之前，两条路径都必须能独立复测。

构造：
  main  : mod/ 6 件
  exp   : mod/ 9 件（由 main 追加 3 件）
  主仓先切回 main（否则 exp 已被主仓自己占用，`worktree add` 报
  「'exp' is already used by worktree」——首次实跑就卡在这一步）
  worktree 检出 exp（9 件）
  在 worktree 内 switch --detach main（件数 9 → 6，触发「减少」路径）
判据：只认工作区实物件数，不读 git status。

已知结论（2026-12-13 实跑）：① 默认独立建仓多轮（`--rounds 6` 与 `--rounds 2` 各跑一次）
均为 0 命中、EXIT=0，worktree 路径未撞上该缺陷；② 全轮未命中只能写「本次若干轮没撞上」，
不得外推为「缺陷已修」；③ 缺陷本身是概率性的，单轮判定不可信，故默认多轮。

用法：python -X utf8 方案/工具/worktree目录删除最小用例.py --rounds 5
退出：0 未复现 / 2 复现（REPRO）/ 3 前置失败（ERROR，全部轮次都没跑起来）
"""

import argparse
import os
import shutil
import subprocess
import sys
import tempfile

BASE_N = 6
EXP_N = 9


def run(cmd, cwd, check=False):
    p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    if check and p.returncode != 0:
        raise RuntimeError("%s rc=%d %s" % (" ".join(cmd), p.returncode,
                                            (p.stderr or "").strip()[:200]))
    return p.returncode, (p.stdout or "").strip(), (p.stderr or "").strip()


def write_dir(root, n, prefix):
    d = os.path.join(root, "mod")
    os.makedirs(d, exist_ok=True)
    for i in range(n):
        with open(os.path.join(d, "%s%02d.txt" % (prefix, i)), "w",
                  encoding="utf-8", newline="\n") as f:
            f.write("%s%02d\n" % (prefix, i))


def count_files(p):
    if not os.path.isdir(p):
        return -1
    return len([x for x in os.listdir(p) if os.path.isfile(os.path.join(p, x))])


def one_round(base):
    repo = os.path.join(base, "repo")
    wt = os.path.join(base, "wt")
    os.makedirs(repo)
    run(["git", "init", "-q", "--initial-branch=main"], repo, check=True)
    for k, v in (("user.name", "h8-probe"), ("user.email", "probe@local"),
                 ("commit.gpgsign", "false")):
        run(["git", "config", k, v], repo, check=True)

    write_dir(repo, BASE_N, "base")
    with open(os.path.join(repo, "README.md"), "w", encoding="utf-8", newline="\n") as f:
        f.write("h8\n")
    run(["git", "add", "-A"], repo, check=True)
    run(["git", "commit", "-q", "-m", "base: mod 6 件"], repo, check=True)

    run(["git", "switch", "-q", "-c", "exp"], repo, check=True)
    write_dir(repo, EXP_N, "exp")
    run(["git", "add", "-A"], repo, check=True)
    run(["git", "commit", "-q", "-m", "exp: mod 9 件"], repo, check=True)

    # 主仓先切回 main，腾出 exp 给 worktree
    run(["git", "switch", "-q", "main"], repo, check=True)
    run(["git", "worktree", "add", "-q", wt, "exp"], repo, check=True)
    before = count_files(os.path.join(wt, "mod"))

    # 在 worktree 内 detach 到 main：件数 9 -> 6
    rc, out, err = run(["git", "switch", "-q", "--detach", "main"], wt)
    after = count_files(os.path.join(wt, "mod"))

    st = run(["git", "status", "--porcelain"], wt)[1].splitlines()
    st_del = len([x for x in st if x.endswith(" D") or x.startswith(" D")])
    hit = (after != BASE_N)
    print("  worktree: before=%d after=%d expect=%d switch_rc=%d status_D=%d %s"
          % (before, after, BASE_N, rc, len(st), "命中" if hit else "正常"))
    if hit and err:
        print("    stderr: " + err[:160])
    return hit


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rounds", type=int, default=5)
    ap.add_argument("--keep", action="store_true")
    a = ap.parse_args()

    if run(["git", "--version"], os.getcwd())[0] != 0:
        print("ERROR git 不可用")
        return 3

    hits = 0
    errs = 0
    for i in range(1, a.rounds + 1):
        base = tempfile.mkdtemp(prefix="zhc-h8-")
        print("[第 %d 轮] %s" % (i, base))
        try:
            if one_round(base):
                hits += 1
        except Exception as e:
            errs += 1
            print("  ERROR " + str(e)[:200])
        finally:
            if not a.keep:
                try:
                    shutil.rmtree(base, ignore_errors=True)
                except Exception:
                    pass

    print("=" * 56)
    print("轮次 %d：复现 %d / 前置失败 %d" % (a.rounds, hits, errs))
    if hits:
        print("判定 REPRO：worktree 场景同样复现，缺陷不限于主工作区")
        return 2
    if errs == a.rounds:
        print("判定 ERROR：全部轮次前置失败")
        return 3
    print("判定 PASS：本 %d 轮未命中（不代表缺陷已修，仅说明没撞上）" % a.rounds)
    return 0


if __name__ == "__main__":
    sys.exit(main())
