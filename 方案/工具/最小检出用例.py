#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""ZHC 最小检出用例（E8）：复现/回归「目标版本使某目录内文件集减少时整目录被删且不重建」

背景
----
39.44.35a / 39.44.36 已把根因范围锁到「本机 git（2.47.1.windows）在 checkout/switch/merge/pull
使目标目录内文件集减少时，把整个目录删掉却不重建」——rc=0、无告警、事后任何 git 命令不自愈。
隔离实验（E2~E8）显示与仓库配置、钩子、历史残留、磁盘故障、core.fscache、checkout.workers、
core.hooksPath 全部无关，换全新 clone / 全新 init 同样复现。

本脚本把 E8 抽成可重复执行的回归用例：git 升级后跑一次就知道缺陷是否被修掉，
不必等下一次真实收口事故。

复现概率性（39.44.36 实测）
--------------------------
该缺陷不是每次必现：同机构造下曾出现 5/5 全部命中，也出现 10 仓 0 命中、
单仓连切 8 轮 0 命中；命中的那一轮总是「建仓后第一次 exp -> main」。
故单轮判定不可信，本用例默认独立建仓跑 5 轮，任一轮命中即判 REPRO；
全轮未命中只说明「本次若干轮未撞上」，不能据此断言缺陷已修。
另：实验显示与盘符、路径深度、文件名、行尾（LF/CRLF）无稳定相关性。

用法
----
    python -X utf8 方案/工具/最小检出用例.py                 # 默认 5 轮，自动清理
    python -X utf8 方案/工具/最小检出用例.py --rounds 10     # 指定轮数
    python -X utf8 方案/工具/最小检出用例.py --keep          # 保留临时仓库便于人工核查

退出码
------
    0  PASS  全部轮次未复现（不代表缺陷已修，只代表本次未命中）
    2  REPRO 至少一轮复现：整目录消失（或件数减少），即本机 git 仍带该缺陷
    3  ERROR 全部轮次前置失败（git 不可用、init 失败等），不作为判定

判据只认工作区实物，不读 git 自己的 status 结论——缺陷的特征正是 status 与实物同时失语。
"""

import argparse
import os
import shutil
import subprocess
import sys
import tempfile

HOOK_NAMES = [
    "pre-commit",
    "pre-push",
    "commit-msg",
    "post-checkout",
    "post-merge",
    "check-git-version.sh",
    "check-worktree-integrity.sh",
    "install.ps1",
]


def run(cmd, cwd, check=False):
    p = subprocess.run(
        cmd, cwd=cwd, capture_output=True, text=True,
        encoding="utf-8", errors="replace",
    )
    if check and p.returncode != 0:
        raise RuntimeError("%s 失败 rc=%d: %s" % (" ".join(cmd), p.returncode, (p.stderr or "").strip()[:300]))
    return p.returncode, (p.stdout or "").strip(), (p.stderr or "").strip()


def build_repo(base):
    """建一个最小仓库：main 上 githooks/ 八件，exp 分支上再加一件。"""
    repo = os.path.join(base, "repo")
    os.makedirs(repo)
    run(["git", "init", "-q", "--initial-branch=main"], repo, check=True)
    run(["git", "config", "user.name", "zhc-probe"], repo, check=True)
    run(["git", "config", "user.email", "probe@local"], repo, check=True)
    run(["git", "config", "commit.gpgsign", "false"], repo, check=True)

    hooks = os.path.join(repo, "githooks")
    os.makedirs(hooks)
    for name in HOOK_NAMES:
        with open(os.path.join(hooks, name), "w", encoding="utf-8", newline="\n") as f:
            f.write("#!/bin/sh\nexit 0\n")
    with open(os.path.join(repo, "README.md"), "w", encoding="utf-8", newline="\n") as f:
        f.write("probe\n")
    run(["git", "add", "-A"], repo, check=True)
    run(["git", "commit", "-q", "-m", "base: githooks 八件"], repo, check=True)

    run(["git", "switch", "-q", "-c", "exp"], repo, check=True)
    with open(os.path.join(hooks, "probe-exp.sh"), "w", encoding="utf-8", newline="\n") as f:
        f.write("#!/bin/sh\nexit 0\n")
    run(["git", "add", "-A"], repo, check=True)
    run(["git", "commit", "-q", "-m", "exp: githooks 内新增一件"], repo, check=True)
    return repo


def one_round(idx):
    """独立建仓跑一轮：返回 (repro, exists, before, after, rc, err, status_lines, base, error)"""
    base = tempfile.mkdtemp(prefix="zhc-e8-r%02d-" % idx)
    try:
        repo = build_repo(base)
        hooks = os.path.join(repo, "githooks")
        before = len([n for n in os.listdir(hooks) if os.path.isfile(os.path.join(hooks, n))])
        rc, _out, err = run(["git", "switch", "-q", "main"], repo)
        # 判据只看工作区实物
        exists = os.path.isdir(hooks)
        after = len([n for n in os.listdir(hooks) if os.path.isfile(os.path.join(hooks, n))]) if exists else 0
        repro = (not exists) or after != len(HOOK_NAMES)
        status_lines = 0
        if repro:
            _rc, status, _e = run(["git", "status", "--porcelain"], repo)
            status_lines = len([l for l in status.split("\n") if l.strip()])
        return repro, exists, before, after, rc, err, status_lines, base, None
    except Exception as exc:  # noqa: BLE001 - 前置失败一律归 3，不与判定混淆
        return False, False, 0, 0, -1, "", 0, base, exc


def main():
    ap = argparse.ArgumentParser(add_help=True)
    ap.add_argument("--keep", action="store_true", help="保留临时仓库")
    ap.add_argument("--rounds", type=int, default=5, help="独立建仓轮数（默认 5）")
    args = ap.parse_args()

    if shutil.which("git") is None:
        print("[ERROR] git 不在 PATH 中")
        return 3

    rounds = max(1, args.rounds)
    _rc, ver, _ = run(["git", "--version"], os.getcwd())
    print("[E8] %s" % ver)
    print("[E8] 轮数=%d（缺陷为概率性，单轮判定不可信）" % rounds)

    hit = 0
    ok_rounds = 0
    kept = []
    for idx in range(1, rounds + 1):
        repro, exists, before, after, rc, err, status_lines, base, error = one_round(idx)
        if error is None:
            ok_rounds += 1
        if repro:
            hit += 1
        line = "[E8] round %d/%d：目录存在=%s exp 件数 %d -> main 件数 %d switch rc=%d" % (
            idx, rounds, exists, before, after, rc)
        if error is not None:
            line += " 前置失败=%r" % (str(error)[:120],)
        elif repro:
            line += "  REPRO（status 行数=%d）" % status_lines
        else:
            line += "  未命中"
        print(line)
        if args.keep:
            kept.append(base)
        else:
            shutil.rmtree(base, ignore_errors=True)

    if ok_rounds == 0:
        print("[ERROR] 全部轮次前置失败，未取得有效判定")
        return 3

    print("[E8] 结果：%d/%d 轮命中缺陷" % (hit, ok_rounds))
    if hit:
        print("[E8] REPRO 复现：目标分支文件集减少时整目录被删且不重建——本机 git 仍带该缺陷")
        print("[E8] 处置：门禁镜像 .git/zhc-hooks（C30）、在场快照钩子（C27/C29）不得撤")
        return 2
    print("[E8] PASS 本轮全部未命中：不能据此断言缺陷已修，仅说明这 %d 轮没撞上" % ok_rounds)
    print("[E8] 处置：门禁镜像 .git/zhc-hooks（C30）、在场快照钩子（C27/C29）不得撤")
    if kept:
        print("[E8] 临时仓库保留：")
        for b in kept:
            print("      %s" % b)
    return 0



if __name__ == "__main__":
    sys.exit(main())
