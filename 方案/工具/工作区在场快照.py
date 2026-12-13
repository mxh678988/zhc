#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""工作区在场快照：把「受控文件无声消失」钉到具体动作上。

── 为什么需要它 ────────────────────────────────────────────────────
本仓已四次出现「已入库文件在工作区整批消失」（39.32 / 39.40.4 / 39.42.4 / 39.44.33），
每次都不是人工删除，每次都能 `git checkout -- .` 一次复原，说明 `HEAD` 与对象库完好，
坏的只是工作区这几个字节。四次里有两次的触发动作至今未定位——原因是同一个：

    **消失发生时没有人看见，被人看见时早已过了若干个 git 动作。**

C27 与 `githooks/check-worktree-integrity.sh` 都只能在「被调用那一刻」说「现在缺不缺」，
它们回答不了「是哪一步动作让它缺的」。两个检查点之间的空白，只能靠时序快照补：
在收口链路的每一步动作前后各记一条，缺件就会精确落在相邻两条之间那一个动作上。

── 本工具做什么 ────────────────────────────────────────────────────
  record  记一条在场快照（HEAD 全 sha + 受控总件数 + 各顶层目录件数 + 缺失件数与分布）
  diff    取最近两条快照比对；HEAD 未变而件数减少 → 直接点出「少了几件、少在哪棵子树」
  list    列出最近若干条，看历史时序

── 判据口径（与 C27 / 钩子同源，不得各写一套）──────────────────────
  ① `git status --porcelain` 中 ` D`（第 1 列空格、第 2 列 D：索引未改、工作区缺失）
  ② `git ls-tree -r HEAD` 逐件 `os.path.lexists` 核在场（兜住 --assume-unchanged 把 ① 判哑）
与 C27 的差别只在用途：C27 判「现在能不能过」，本工具记「什么时候开始不行的」。

── 存放位置 ────────────────────────────────────────────────────────
`<仓库>/temp/工作区在场快照/`（`/temp/` 已在 .gitignore 内，不入库、不污染 status、
不会被 C24 / C25 的字节判据误伤）。缺件时另存 `<时间戳>_缺失清单.txt` 供事后取证。
**持久证据不靠这里**：重要事件的结论应当落进 方案/说明.md，本目录只是操作现场。

── 退出码 ──────────────────────────────────────────────────────────
  record：0 记录成功（无论缺不缺件；缺件时打印告警并附清单路径）
  diff  ：0 无损害 / 2 检测到「HEAD 未变而受控件减少」（可被收口脚本当阻断信号）
  list  ：0 正常 / 1 无快照
  git 不可用：3

── 典型用法（收口链路）──────────────────────────────────────────────
  python -X utf8 方案/工具/工作区在场快照.py record --note "开工基线"
  git fetch origin +refs/heads/main:refs/remotes/origin/main && python -X utf8 方案/工具/工作区在场快照.py record --note "fetch 后"
  git switch main        && python -X utf8 方案/工具/工作区在场快照.py record --note "switch 后"
  git pull --ff-only     && python -X utf8 方案/工具/工作区在场快照.py record --note "pull 后"
  python -X utf8 方案/工具/工作区在场快照.py diff

**本仓库不单独执行带 `--prune` 的 fetch**（39.44.40 实测：它会把 `refs/remotes/origin/*`
整片清空，连 `origin/main` 一起；此后 `git status` 只淡淡说一句 upstream 没了，
`git log origin/main..HEAD` 一类比对静默变空）。核远端实物用 `git ls-remote --heads origin`；
引用真要重建时用上面那条显式 refspec，普通 `fetch` 在引用已被清空后不保证重建。
详见 `方案/收口速查_1.0.md` 第 6.8 条，该纪律由 C34 机检。
"""

import json
import os
import subprocess
import sys
import time

仓库 = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
存目 = os.path.join(仓库, "temp", "工作区在场快照")
存文 = os.path.join(存目, "快照.jsonl")

EXIT_OK = 0
EXIT_NOSNAP = 1
EXIT_SHRUNK = 2
EXIT_NOGIT = 3


def 走Git(*参数):
    # GIT_OPTIONAL_LOCKS=0：本工具跑在 post-checkout / post-merge 钩子内，此刻 git 主进程
    # 正在收尾索引。若 `git status` 顺手去刷新索引，就会与主进程争 .git/index.lock ——
    # 轻则 status 报 fatal，重则留下 0 字节残留锁，下一次 add / commit / switch 无声失败
    # （C32 判的就是这种锁）。本工具只读盘点，不需要刷新索引，故一律关掉可选锁。
    return subprocess.run(["git"] + list(参数), cwd=仓库,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=300,
                          env=dict(os.environ, GIT_OPTIONAL_LOCKS="0"))


def 顶层(相对路径):
    return 相对路径.split("/")[0] if "/" in 相对路径 else "(仓库根)"


def 现取():
    """按 C27 同源口径取当前在场读数；git 不可用抛 OSError。"""
    状 = 走Git("-c", "core.quotepath=false", "status", "--porcelain")
    if 状.returncode != 0:
        raise OSError("git status EXIT=%d：%s" % (
            状.returncode, 状.stderr.decode("utf-8", "ignore")[:160]))
    树 = 走Git("ls-tree", "-r", "-z", "--name-only", "HEAD")
    if 树.returncode != 0:
        raise OSError("git ls-tree EXIT=%d：%s" % (
            树.returncode, 树.stderr.decode("utf-8", "ignore")[:160]))
    头 = 走Git("rev-parse", "HEAD")
    头值 = 头.stdout.decode("utf-8", "ignore").strip() if 头.returncode == 0 else ""
    引 = 走Git("rev-parse", "--abbrev-ref", "HEAD")
    支 = 引.stdout.decode("utf-8", "ignore").strip() if 引.returncode == 0 else ""

    全 = [x for x in 树.stdout.decode("utf-8", "ignore").split("\0") if x]
    状缺 = [行[3:] for 行 in 状.stdout.decode("utf-8", "ignore").splitlines()
            if 行.startswith(" D ")]
    树缺 = [rel for rel in 全 if not os.path.lexists(os.path.join(仓库, *rel.split("/")))]
    缺 = sorted(set(状缺) | set(树缺))

    目录全 = {}
    for rel in 全:
        目录全[顶层(rel)] = 目录全.get(顶层(rel), 0) + 1
    目录缺 = {}
    for rel in 缺:
        目录缺[顶层(rel)] = 目录缺.get(顶层(rel), 0) + 1

    脏 = [行 for 行 in 状.stdout.decode("utf-8", "ignore").splitlines()
          if 行 and not 行.startswith(" D ")]

    # 三值同取：HEAD 树件数 / 索引件数 / 磁盘在场件数。
    # 单看「缺失件数」分不清是「磁盘少了」还是「索引压根没登记」：
    # 前者 git restore 能补回，后者 restore 补不回（索引里没有就不写），两者处置不同。
    索 = 走Git("ls-files", "-z")
    索全 = ([x for x in 索.stdout.decode("utf-8", "ignore").split("\0") if x]
            if 索.returncode == 0 else [])
    树件数 = len(全)
    索引件数 = len(索全)
    在场件数 = 树件数 - len(树缺)
    索集 = set(索全)
    树集 = set(全)

    return {
        "时间": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "HEAD": 头值,
        "分支": 支,
        "受控件数": len(全),
        "树件数": 树件数,
        "索引件数": 索引件数,
        "磁盘在场件数": 在场件数,
        "三值一致": (树件数 == 索引件数 == 在场件数),
        "索引多于树": len(索集 - 树集),
        "索引少于树": len(树集 - 索集),
        "缺失件数": len(缺),
        "缺失_来自status": len(状缺),
        "缺失_来自lstree": len(树缺),
        "目录受控": dict(sorted(目录全.items())),
        "目录缺失": dict(sorted(目录缺.items(), key=lambda kv: (-kv[1], kv[0]))),
        "其他状态行数": len(脏),
        "缺失清单": 缺,
    }


def 读全():
    条 = []
    if not os.path.isfile(存文):
        return 条
    with open(存文, "r", encoding="utf-8") as f:
        for 行 in f:
            行 = 行.strip()
            if not 行:
                continue
            try:
                条.append(json.loads(行))
            except ValueError:
                continue  # 半行/坏行（写入被打断）不参与比对，不静默改文件
    return 条


def 追加(条):
    if not os.path.isdir(存目):
        os.makedirs(存目)
    with open(存文, "a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(条, ensure_ascii=False) + "\n")


def 存缺失清单(快照):
    名 = 快照["时间"].replace(":", "").replace("-", "") + "_缺失清单.txt"
    路 = os.path.join(存目, 名)
    with open(路, "w", encoding="utf-8", newline="\n") as f:
        f.write("# 工作区缺失清单 · %s · HEAD %s · 分支 %s\n"
                % (快照["时间"], 快照["HEAD"] or "(未知)", 快照["分支"] or "(未知)"))
        f.write("# 共 %d 件；按顶层目录：%s\n"
                % (快照["缺失件数"], json.dumps(快照["目录缺失"], ensure_ascii=False)))
        if "树件数" in 快照:
            f.write("# 三值：HEAD 树 %d / 索引 %d / 磁盘在场 %d（%s）\n"
                    % (快照["树件数"], 快照["索引件数"], 快照["磁盘在场件数"],
                       "一致" if 快照.get("三值一致") else "不一致"))
        f.write("# 恢复：git restore --worktree -- .（禁止 git add / checkout -f / 重建索引）\n\n")
        for rel in 快照["缺失清单"]:
            f.write(rel + "\n")
    return 路


def 成批(快照):
    """与 C27 同判据：单目录 ≥20 件且占缺失总量 ≥80%。"""
    总 = 快照["缺失件数"]
    return [k for k, v in 快照["目录缺失"].items() if v >= 20 and v * 5 >= 总 * 4]


def 打印快照(快照, 备注=""):
    目 = "、".join("%s %d/%d" % (k, v, 快照["目录受控"].get(k, v))
                  for k, v in list(快照["目录缺失"].items())[:8])
    print("[快照] %s  分支 %s  HEAD %s%s"
          % (快照["时间"], 快照["分支"] or "?", (快照["HEAD"] or "?")[:12],
             ("  备注：" + 备注) if 备注 else ""))
    print("       受控 %d 件 / 缺失 %d 件（status %d、ls-tree %d）；其他状态行 %d"
          % (快照["受控件数"], 快照["缺失件数"], 快照["缺失_来自status"],
             快照["缺失_来自lstree"], 快照["其他状态行数"]))
    if "树件数" in 快照:
        if 快照.get("三值一致"):
            同 = "一致"
        else:
            同 = ("**不一致**：索引多于树 %d 件、少于树 %d 件"
                  % (快照.get("索引多于树", 0), 快照.get("索引少于树", 0)))
        print("       三值：HEAD 树 %d / 索引 %d / 磁盘在场 %d —— %s"
              % (快照["树件数"], 快照["索引件数"], 快照["磁盘在场件数"], 同))
    if 快照["缺失件数"]:
        print("       缺失分布：" + (目 or "(无)"))
        批 = 成批(快照)
        if 批:
            print("       ** 成批消失 **：" + "、".join(批)
                  + " —— 与 39.32 / 39.40.4 / 39.42.4 / 39.44.33 四次的共同形态一致")


def 命令_record(备注, 出JSON):
    快照 = 现取()
    快照["备注"] = 备注
    清单路 = 存缺失清单(快照) if 快照["缺失件数"] else ""
    追加(快照)
    if 出JSON:
        print(json.dumps({k: v for k, v in 快照.items() if k != "缺失清单"},
                         ensure_ascii=False, indent=1))
    else:
        打印快照(快照, 备注)
        if 清单路:
            print("       缺失清单已存：" + 清单路)
            print("       恢复：git restore --worktree -- .（禁止 git add / checkout -f / 重建索引）")
    return EXIT_OK


def 命令_diff(出JSON):
    条 = 读全()
    if len(条) < 2:
        print("[快照] 不足两条，无从比对（先 record 至少两次）。已存 %d 条。" % len(条))
        return EXIT_NOSNAP
    前, 后 = 条[-2], 条[-1]
    差 = 后["受控件数"] - 前["受控件数"]
    新缺 = 后["缺失件数"] - 前["缺失件数"]
    同源 = 前["HEAD"] == 后["HEAD"]
    结论 = []
    if not 同源:
        结论.append("HEAD 已变（%s → %s），受控件口径不可直接相减，只报缺失增量"
                    % ((前["HEAD"] or "?")[:12], (后["HEAD"] or "?")[:12]))
    if 新缺 > 0:
        结论.append("缺失 %+d 件（%d → %d）" % (新缺, 前["缺失件数"], 后["缺失件数"]))
    纹 = {k: 后["目录受控"].get(k, 0) - 前["目录受控"].get(k, 0) for k in 后["目录受控"]}
    纹.update({k: 0 - v for k, v in 前["目录受控"].items() if k not in 后["目录受控"]})
    少 = {k: v for k, v in 纹.items() if v < 0}
    多 = {k: v for k, v in 纹.items() if v > 0}
    if 同源 and (少 or 多):
        结论.append("受控件分布变化：" + "；".join(
            ["%s %+d" % (k, v) for k, v in sorted(少.items(), key=lambda kv: kv[1])]
            + ["%s %+d" % (k, v) for k, v in sorted(多.items(), key=lambda kv: -kv[1])]))
    阻断 = 同源 and 新缺 > 0

    if 出JSON:
        print(json.dumps({"前": {k: 前.get(k) for k in ("时间", "HEAD", "受控件数", "缺失件数", "备注")},
                          "后": {k: 后.get(k) for k in ("时间", "HEAD", "受控件数", "缺失件数", "备注")},
                          "同源": 同源, "受控差": 差, "缺失差": 新缺,
                          "减少目录": 少, "增加目录": 多, "阻断": 阻断},
                         ensure_ascii=False, indent=1))
    else:
        print("[比对] 「%s」%s  →  「%s」%s"
              % (前.get("备注") or "-", 前["时间"], 后.get("备注") or "-", 后["时间"]))
        print("       受控 %d → %d（%+d）；缺失 %d → %d（%+d）"
              % (前["受控件数"], 后["受控件数"], 差, 前["缺失件数"], 后["缺失件数"], 新缺))
        for 句 in 结论:
            print("       " + 句)
        if 阻断:
            print("       ** 这两条快照之间发生了坏损 **：后面那条之前的位置就是触发点，"
                  "先 git restore --worktree -- . 复原，再看该区间的动作（fetch / switch / pull / 钩子）")
        elif 新缺 == 0 and 同源 and not (少 or 多):
            print("       两点之间工作区受控件无变化")
    return EXIT_SHRUNK if 阻断 else EXIT_OK


def 命令_list(条数):
    条 = 读全()
    if not 条:
        print("[快照] 尚无记录（%s）" % 存文)
        return EXIT_NOSNAP
    for 快照 in 条[-条数:]:
        打印快照(快照, 快照.get("备注") or "")
    return EXIT_OK


def 主():
    参 = sys.argv[1:]
    出JSON = "--json" in 参
    参 = [x for x in 参 if x != "--json"]
    命令 = 参[0] if 参 else "list"
    try:
        if 命令 == "record":
            备注 = ""
            if "--note" in 参:
                i = 参.index("--note")
                备注 = 参[i + 1] if i + 1 < len(参) else ""
            return 命令_record(备注, 出JSON)
        if 命令 == "diff":
            return 命令_diff(出JSON)
        if 命令 == "list":
            条数 = 5
            if "-n" in 参:
                i = 参.index("-n")
                if i + 1 < len(参) and 参[i + 1].isdigit():
                    条数 = int(参[i + 1])
            return 命令_list(条数)
        print("用法：工作区在场快照.py record [--note 说明] [--json] | diff [--json] | list [-n N]",
              file=sys.stderr)
        return EXIT_NOSNAP
    except OSError as 异:
        print("[快照] git 不可用，无法取在场读数：%s" % 异, file=sys.stderr)
        return EXIT_NOGIT


if __name__ == "__main__":
    sys.exit(主())
