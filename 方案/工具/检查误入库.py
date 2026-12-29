# -*- coding: utf-8 -*-
"""检查「被 .gitignore 排除却仍被 git 跟踪」的件（误入库巡检）。

背景
----
.gitignore 规则对**已跟踪**文件不生效：文件一旦进了索引，之后再加规则也拦不住它，
`git status` 也不会提示。于是评测产物、会话记录、备份件会永久留在仓库里，
每轮批量评测都要靠人眼盯 diff 才不出事。

2026-12-29 实测：全库 4427 件跟踪件里 128 条命中 ignore 规则，其中 1 条是
`!/推理/冻结/**/*.vsix` 反忽略规则（设计允许），其余 127 件是真误入库
（智能/会话记录 122 件、冻结台账备份 2 件、探针源码 1 件、门禁日志 2 件），
再加 示例/智能生成_* 99 件，共 226 件。已按「只取消跟踪、磁盘保留」处置。

判据
----
`git check-ignore` 默认跳过已跟踪文件，必须加 `--no-index` 才能看到真实规则命中；
输出里规则以 `!` 开头的是反忽略（显式允许入库），属正常，不计入违规。

用法（在工程根执行）
----
    python 方案\\工具\\检查误入库.py            # 巡检，违规即 rc=1
    python 方案\\工具\\检查误入库.py --清单 文件 # 另存违规清单（每行一个路径）

退出码：0 无违规 / 1 有违规 / 2 无法执行（非 git 仓库或 git 不可用）
"""

import os
import subprocess
import sys

根 = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# git 可执行文件：工程纪律要求用 2.47.1（2.56.0 对 refs/remotes/* 静默失写，被
# githooks/check-git-version.sh 拒绝）。这里按绝对路径优先、PATH 回退，不写死单一路径，
# 以便换机或 CI 环境（无 D:\DevEnv 布局）也能跑。
GIT候选 = [
    r"D:\DevEnv\Git-2.47.1\cmd\git.exe",
    "git",
]


def _选git():
    for g in GIT候选:
        try:
            r = subprocess.run([g, "rev-parse", "--git-dir"], cwd=根, capture_output=True)
        except (OSError, ValueError):
            continue
        if r.returncode == 0:
            return g
    return None


def _git(g, *参数):
    r = subprocess.run([g] + list(参数), cwd=根, capture_output=True)
    if r.returncode != 0 and not r.stdout:
        return None
    return r.stdout.decode("utf-8", "replace")


def 主():
    g = _选git()
    if g is None:
        print("[误入库] 无法执行 git：非 git 仓库或 git 不可用", file=sys.stderr)
        return 2
    跟踪 = _git(g, "ls-files")
    if 跟踪 is None:
        print("[误入库] 无法读取 git 索引：非 git 仓库或 git 不可用", file=sys.stderr)
        return 2
    文件 = [行 for 行 in 跟踪.splitlines() if 行.strip()]
    if not 文件:
        print("[误入库] 索引为空，跳过")
        return 0

    r = subprocess.run([g, "check-ignore", "-v", "--no-index", "--stdin"],
                       cwd=根, input="\n".join(文件).encode("utf-8"), capture_output=True)
    命中 = [行 for 行 in r.stdout.decode("utf-8", "replace").splitlines() if 行.strip()]

    违规 = []
    允许 = []
    for 行 in 命中:
        段 = 行.split("\t")
        if len(段) != 2:
            continue
        规则 = 段[0].split(":", 3)[-1].strip()
        路径 = 段[1].strip()
        if 规则.startswith("!"):
            允许.append((规则, 路径))
        else:
            违规.append((规则, 路径))

    清单p = None
    if "--清单" in sys.argv:
        i = sys.argv.index("--清单")
        if i + 1 < len(sys.argv):
            清单p = sys.argv[i + 1]

    print("[误入库] 跟踪 %d 件 / 命中 ignore %d 条（允许 %d / 违规 %d）"
          % (len(文件), len(命中), len(允许), len(违规)))
    for 规则, 路径 in 允许:
        print("  允许  %-34s %s" % (规则, 路径))
    for 规则, 路径 in 违规:
        print("  违规  %-34s %s" % (规则, 路径))
    if 清单p:
        with open(清单p, "w", encoding="utf-8", newline="\n") as f:
            f.write("\n".join(p for _, p in 违规) + ("\n" if 违规 else ""))
        print("[误入库] 违规清单已写入 %s" % 清单p)

    if 违规:
        print("[误入库] 结论：不通过。处置用 `git rm --cached -- <路径...>`：只取消跟踪、"
              "磁盘文件保留，取消后由既有 ignore 规则接管。")
        return 1
    print("[误入库] 结论：通过")
    return 0


if __name__ == "__main__":
    sys.exit(主())
