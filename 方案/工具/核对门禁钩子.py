#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""核对本地门禁钩子的安装态是否与仓库源件同源（只读，不改任何文件）。

背景：本仓库两道本地门禁（pre-commit / pre-push）靠 core.hooksPath 生效，实际安装目录是
`.git/zhc-hooks`（由 `githooks/install.ps1` 从 `githooks/` 复制而来）。该路径只存在于本机
`.git/config`，不受版本控制，因此一旦出现「改了 githooks/ 但没重装」「install.ps1 未跑」
「合并/检出把安装件删掉」三种情况，门禁就会静默失效，而 git status 看上去一切正常。
同理，`git.exe` 版本若回落到 2.56.x，会被 check-git-version.sh 拒绝，属于提交前的已知阻塞。

用法：
    python -X utf8 方案\\工具\\核对门禁钩子.py
    python -X utf8 方案\\工具\\核对门禁钩子.py --json

退出码：0 全部通过或仅有提示（WARN）；1 存在 FAIL。
"""

import argparse
import hashlib
import json
import os
import subprocess
import sys

根 = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
源目录 = os.path.join(根, "githooks")
期望钩子路径 = ".git/zhc-hooks"
辅助件 = ("install.ps1", "sync-origin-ref.ps1", "check-git-version.sh", "check-worktree-integrity.sh")

结果 = []


def 记(级别, 项, 说明, 修法=""):
    结果.append({"级别": 级别, "项": 项, "说明": 说明, "修法": 修法})


def 跑(命令):
    try:
        p = subprocess.run(命令, cwd=根, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=60)
        return p.returncode, (p.stdout or "") + (p.stderr or "")
    except Exception as 异常:
        return -1, "%s: %s" % (type(异常).__name__, 异常)


def 找_git():
    """优先用 2.47.1 便携包；否则退回 PATH。"""
    候选 = [
        os.path.join("D:\\", "DevEnv", "Git-2.47.1", "cmd", "git.exe"),
        os.path.join("D:\\", "DevEnv", "Git-2.47.1", "bin", "git.exe"),
    ]
    for 件 in 候选:
        if os.path.isfile(件):
            return 件, True
    return "git", False


def 摘要(路径):
    h = hashlib.sha256()
    with open(路径, "rb") as f:
        for 块 in iter(lambda: f.read(65536), b""):
            h.update(块)
    return h.hexdigest().upper()


def 核版本(git, 已定位):
    rc, out = 跑([git, "--version"])
    if rc != 0:
        记("FAIL", "git 可用性", "git 调用失败：%s" % out.strip()[:200],
           "把 D:\\DevEnv\\Git-2.47.1\\cmd 加入 PATH 首位")
        return None
    行 = out.strip().splitlines()[0] if out.strip() else ""
    版本 = 行.replace("git version", "").strip()
    if 版本.startswith("2.56"):
        记("FAIL", "git 版本", "当前 %s，该版本已知存在静默 ref 写入缺陷，提交/推送会被门禁拒绝" % 版本,
           "改用 D:\\DevEnv\\Git-2.47.1\\cmd\\git.exe")
    elif 版本.startswith("2.47.1"):
        记("PASS", "git 版本", "%s（门禁认可版本）%s" % (版本, "，便携包已定位" if 已定位 else ""))
    else:
        记("WARN", "git 版本", "%s 不在已知清单（认可 2.47.1.x，拒绝 2.56.x）" % 版本, "核 check-git-version.sh")
    return 版本


def 核钩子路径(git):
    rc, out = 跑([git, "config", "--get", "core.hooksPath"])
    值 = out.strip()
    if rc != 0 or not 值:
        记("FAIL", "core.hooksPath", "未配置：两道本地门禁不会执行",
           "powershell -File githooks\\install.ps1")
        return None
    if 值 != 期望钩子路径:
        if 值 == "githooks":
            记("FAIL", "core.hooksPath", "指向工作区 %s：合并/检出时会被静默删除，且与旧文档口径一致属过期安装" % 值,
               "powershell -File githooks\\install.ps1 重装到 .git/zhc-hooks")
        else:
            记("WARN", "core.hooksPath", "非标准路径 %s（期望 %s）" % (值, 期望钩子路径),
               "确认该目录内钩子与 githooks/ 同源")
        return 值
    记("PASS", "core.hooksPath", 值)
    return 值


def 核同源(钩子路径):
    if not 钩子路径:
        return
    安装目录 = os.path.join(根, 钩子路径.replace("/", os.sep))
    if not os.path.isdir(安装目录):
        记("FAIL", "钩子安装目录", "%s 不存在" % 钩子路径, "powershell -File githooks\\install.ps1")
        return
    if not os.path.isdir(源目录):
        记("FAIL", "钩子源目录", "githooks/ 不存在，无法核对同源", "git checkout -- githooks")
        return
    差异 = []
    缺失 = []
    共 = 0
    for 名 in sorted(os.listdir(源目录)):
        源件 = os.path.join(源目录, 名)
        if not os.path.isfile(源件):
            continue
        if 名 in 辅助件 or 名 in ("pre-commit", "pre-push", "commit-msg", "post-checkout", "post-merge"):
            共 += 1
            装件 = os.path.join(安装目录, 名)
            if not os.path.isfile(装件):
                缺失.append(名)
                continue
            if 摘要(源件) != 摘要(装件):
                差异.append(名)
    for 名 in ("pre-commit", "pre-push", "commit-msg"):
        if 名 not in os.listdir(源目录):
            缺失.append(名 + "(源件缺)")
    if 缺失:
        记("FAIL", "钩子安装态", "安装件缺失：%s" % "、".join(缺失), "powershell -File githooks\\install.ps1")
    if 差异:
        记("FAIL", "钩子安装态", "与 githooks/ 内容不一致：%s（改动未重装，门禁按旧版执行）" % "、".join(差异),
           "powershell -File githooks\\install.ps1")
    if not 缺失 and not 差异:
        记("PASS", "钩子安装态", "%d 件与 githooks/ 逐字节同源" % 共)


def 核工作区(git):
    """跟踪文件被成批删除时（如整个目录被移入回收站），工作区已不是仓库状态，任何门禁结论都不可信。"""
    rc, out = 跑([git, "status", "--porcelain", "--untracked-files=no"])
    if rc != 0:
        记("WARN", "工作区完整性", "git status 读取失败：%s" % out.strip()[:160])
        return
    删 = []
    改 = 0
    for 行 in out.splitlines():
        if not 行.strip():
            continue
        状态 = 行[:2]
        if "D" in 状态:
            删.append(行[3:].strip())
        elif "M" in 状态 or "A" in 状态 or "R" in 状态:
            改 += 1
    if 删:
        样例 = "、".join(删[:3]) + ("…" if len(删) > 3 else "")
        记("FAIL", "工作区完整性", "跟踪文件缺失 %d 件（如 %s）：疑为目录被移入回收站或检出被中断" % (len(删), 样例),
           "git checkout -- . 从索引整件恢复；随后复跑本脚本")
    else:
        记("PASS", "工作区完整性", "跟踪文件零缺失%s" % ("，另有 %d 件未提交改动" % 改 if 改 else ""))


def 核锁残留():
    锁们 = []
    for 目录, _, 文件们 in os.walk(os.path.join(根, ".git")):
        if os.path.basename(目录) in ("objects", "lfs"):
            continue
        for 名 in 文件们:
            if 名.endswith(".lock"):
                锁们.append(os.path.relpath(os.path.join(目录, 名), 根).replace(os.sep, "/"))
    if 锁们:
        记("WARN", ".git 锁残留", "%d 把：%s" % (len(锁们), "、".join(锁们[:5]) + ("…" if len(锁们) > 5 else "")),
           "确认无 git 进程在跑后删除；勿在进程存活时删")
    else:
        记("PASS", ".git 锁残留", "0 把")


def 核提交消息口径():
    """提交消息文件若带 BOM/CR，commit-msg 会直接拒绝，这是 2026-12-28 实际踩过的坑。"""
    temp = os.path.join(根, "temp")
    if not os.path.isdir(temp):
        记("PASS", "提交消息口径", "temp/ 无消息文件，跳过")
        return
    命中 = []
    for 名 in sorted(os.listdir(temp)):
        if not 名.lower().endswith((".txt", ".md")):
            continue
        if not 名.lower().startswith(("commitmsg", "commit_msg")):
            continue
        路径 = os.path.join(temp, 名)
        try:
            with open(路径, "rb") as f:
                头 = f.read(3)
                体 = f.read()
            有BOM = 头 == b"\xef\xbb\xbf"
            有CR = (头 + 体).find(b"\r") >= 0
        except OSError:
            continue
        if 有BOM or 有CR:
            标记 = "、".join([x for x in (("BOM" if 有BOM else ""), ("CR" if 有CR else "")) if x])
            命中.append("%s(%s)" % (名, 标记))
    if 命中:
        记("WARN", "提交消息口径", "待用消息文件不合规：%s" % "、".join(命中),
           "改以 UTF-8 无 BOM 无 CR 写入：勿用 PowerShell Out-File -Encoding utf8")
    else:
        记("PASS", "提交消息口径", "未发现带 BOM/CR 的提交消息文件")


def 主():
    ap = argparse.ArgumentParser(description="核对门禁钩子安装态与提交前置条件（只读）")
    ap.add_argument("--json", action="store_true", help="以 JSON 输出")
    args = ap.parse_args()

    git, 已定位 = 找_git()
    核版本(git, 已定位)
    钩子路径 = 核钩子路径(git)
    核同源(钩子路径)
    核工作区(git)
    核锁残留()
    核提交消息口径()

    计数 = {"PASS": 0, "WARN": 0, "FAIL": 0}
    for 条 in 结果:
        计数[条["级别"]] = 计数.get(条["级别"], 0) + 1

    if args.json:
        print(json.dumps({"根": 根, "结果": 结果, "计数": 计数,
                          "总体": "通过" if 计数["FAIL"] == 0 else "不通过"},
                         ensure_ascii=False, indent=2))
    else:
        for 条 in 结果:
            行 = "[%s] %s  %s" % (条["级别"], 条["项"], 条["说明"])
            print(行)
            if 条["修法"]:
                print("        修法：%s" % 条["修法"])
        print("合计 %d 项：PASS %d / WARN %d / FAIL %d" %
              (len(结果), 计数["PASS"], 计数["WARN"], 计数["FAIL"]))
        print("总体：%s" % ("通过" if 计数["FAIL"] == 0 else "不通过"))

    return 0 if 计数["FAIL"] == 0 else 1


if __name__ == "__main__":
    sys.exit(主())
