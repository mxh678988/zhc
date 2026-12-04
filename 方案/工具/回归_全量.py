# -*- coding: utf-8 -*-
"""全量回归编排 · 取证归一（ZHC 第 4 级 + 4.4-E + 架构自检）

定位：把此前「手敲一串 python 脚本、报告散落在 门禁证据/ 与 方案/门禁数据/ 各处」的
反复跑法收敛成一个可复现入口，并为每一轮回归产出**单一取证包**。

设计纪律（与冻结层的关系）：
  1. 本脚本不是冻结件，不进 推理/冻结/清单.json，改它无需重签、不触发 C08；
     它只**调用**冻结件（门禁_4.4_桌面壳.py 等），不修改任何冻结件的字节。
  2. 因此「4.4-E GUI 并入常规回归」通过本编排层实现，冻结的 4.4 断言链零改动。
  3. 只读原则：本脚本不删除任何文件。滚动回收只在 index.json 里出**建议清单**，
     实际删除由人决定（门禁数据是取证材料，删错不可复原）。

产物：
  方案/门禁数据/取证/<YYYYmmdd_HHMMSS>/
      index.json          本轮总账（组序、退出码、耗时、判定、产物指纹、回收建议）
      件/                 各组报告副本（带 SHA256，便于离线复核）
      标准输出/*.txt       各组 stdout（架构自检无 json 产物，靠此留档）
  方案/门禁数据/最新.json  指向最新一轮取证包的指针

用法：
  python 回归_全量.py                    # 全序列：4.1 4.2 4.3 4.4 4.4E 4.5 ARCH
  python 回归_全量.py --不含GUI           # 跳过 4.4-E（桌面被占用时）
  python 回归_全量.py --强制GUI           # 忽略桌面会话预检，强行跑 4.4-E
  python 回归_全量.py --只跑 4.4,ARCH     # 试点/复验单组
  python 回归_全量.py --列表              # 打印组定义

SKIP 纪律（2026-11-28 起，替代「无脑照跑」）：
  4.4-E 是唯一依赖真实交互桌面的组——锁屏、UAC 安全桌面、非交互会话下
  它必然假红。故开跑前先做**只读**桌面会话预检（桌面会话可用()），
  不可用即记 SKIP 并在 index.json 写明原因，**不计 FAIL、不写入门禁报告**；
  需要强制复现假红现场时才用 --强制GUI。SKIP 不等于通过，汇总里单列。
"""

import io
import json
import os
import subprocess
import sys
import time
import hashlib

工具目录 = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(工具目录))  # 方案/工具 -> 方案 -> ROOT(D:\DevEnv\zhc)

证据根 = os.path.join(ROOT, "门禁证据")
数据根 = os.path.join(ROOT, "方案", "门禁数据")
取证根 = os.path.join(数据根, "取证")
最新指针 = os.path.join(数据根, "最新.json")

# 组定义：脚本按真实路径登记，不靠猜
组表 = [
    {
        "名": "4.1",
        "全名": "4.1 门禁（BRIDGE 契约面）",
        "脚本": os.path.join(ROOT, "验证", "第4级", "门禁_4.1.py"),
        "参数": [],
        "超时": 1800,
    },
    {
        "名": "4.2",
        "全名": "4.2 门禁（LSP/协议面）",
        "脚本": os.path.join(ROOT, "验证", "第4级", "门禁_4.2.py"),
        "参数": [],
        "超时": 1800,
    },
    {
        "名": "4.3",
        "全名": "4.3 门禁（三目标编译与运行）",
        "脚本": os.path.join(ROOT, "验证", "第4级", "门禁_4.3.py"),
        "参数": [],
        # 4.3 不给 --报告路径 就写死默认的 门禁证据/第4级/门禁_4.3_报告.json，
        # 跑一次全量回归就把定档报告覆盖成当轮读数，历次留档随即失去可比性。
        "报告路径参数": "--报告路径",
        "超时": 2400,
    },
    {
        "名": "4.4",
        "全名": "4.4 门禁（桌面壳主门禁）",
        "脚本": os.path.join(工具目录, "门禁_4.4_桌面壳.py"),
        "参数": [],
        "超时": 1200,
    },
    {
        "名": "4.4E",
        "全名": "4.4-E 门禁（桌面壳 GUI 自动化）",
        "脚本": os.path.join(工具目录, "门禁_4.4_桌面壳_GUI.py"),
        "参数": ["--等待秒", "45"],
        "超时": 900,
    },
    {
        "名": "4.5",
        "全名": "4.5 门禁（文件 IO 跨目标字节级等价）",
        "脚本": os.path.join(ROOT, "验证", "第4级", "门禁_4.5.py"),
        "参数": [],
        "报告路径参数": "--报告路径",
        "超时": 2400,
    },
    {
        "名": "ARCH",
        "全名": "架构自检 C01–C14",
        "脚本": os.path.join(工具目录, "架构自检.py"),
        "参数": [],
        "超时": 900,
    },
]

# 采集范围：回归产物只可能落在这几处
采集根 = [证据根, 数据根]
采集排除目录 = {os.path.join(数据根, "取证")}  # 自身取证包不采集，防自吞


# ------------------------------------------------------------------ 基础件
def 时间戳():
    return time.strftime("%Y%m%d_%H%M%S")


def 读秒(t):
    return round(time.time() - t, 1)


def sha256(路径):
    h = hashlib.sha256()
    with open(路径, "rb") as f:
        for 块 in iter(lambda: f.read(1 << 20), b""):
            h.update(块)
    return h.hexdigest()


def 扫指纹():
    """采集根下文件的 (size, mtime_ns) 快照，用于跑后 diff 出本轮产物。"""
    表 = {}
    for 根 in 采集根:
        if not os.path.isdir(根):
            continue
        for 当前, 目录们, 文件们 in os.walk(根):
            if any(os.path.abspath(当前).startswith(排除) for 排除 in 采集排除目录):
                目录们[:] = []
                continue
            for 名 in 文件们:
                全 = os.path.join(当前, 名)
                try:
                    节 = os.stat(全)
                except OSError:
                    continue
                表[os.path.relpath(全, ROOT)] = (节.st_size, 节.st_mtime_ns)
    return 表


def 差分(前, 后):
    """返回本轮新增或改动的文件（相对 ROOT 路径），只认 mtime/size 变化。"""
    return sorted(键 for 键, 值 in 后.items() if 前.get(键) != 值)


def 统计_json(路径):
    """通用统计：从任意结构的门禁报告里抽 PASS/FAIL/SKIP 计数。

    各家报告结构不统一（断言列表 / 合计字典 / 结论字符串并存），
    所以先走「合计类字典直取」，再走「按值枚举兜底」，两者都拿不到就留空，
    绝不臆造数字。
    """
    出 = {}
    try:
        d = json.load(io.open(路径, encoding="utf-8"))
    except Exception:
        return 出
    合计键 = ("合计", "统计", "汇总", "summary", "总计")

    # 第一遍：只找「合计类字典」。找到就以它为唯一口径退出——
    # 否则同一批断言会被「合计字典」和「按值枚举」各数一遍（4.4 曾因此把 21 项报成 42）。
    命中 = {}

    def 找合计(x):
        if isinstance(x, dict):
            for k, v in x.items():
                if any(t in str(k) for t in 合计键) and isinstance(v, dict):
                    for kk, vv in v.items():
                        if not isinstance(vv, int):
                            continue
                        u = str(kk).upper()
                        if u in ("PASS", "通过"):
                            命中["PASS"] = vv
                        elif u in ("FAIL", "失败"):
                            命中["FAIL"] = vv
                        elif u in ("SKIP", "跳过"):
                            命中["SKIP"] = vv
                    if 命中:
                        return True
                if 找合计(v):
                    return True
        elif isinstance(x, list):
            for i in x:
                if 找合计(i):
                    return True
        return False

    if 找合计(d):
        出.update(命中)
        出["来源"] = "合计字典"
    else:
        # 第二遍：无合计字典时按值枚举（各断言项的"结论":"PASS"）
        PASS, FAIL, SKIP = 0, 0, 0

        def 枚举(x):
            nonlocal PASS, FAIL, SKIP
            if isinstance(x, dict):
                for v in x.values():
                    枚举(v)
            elif isinstance(x, list):
                for i in x:
                    枚举(i)
            elif isinstance(x, str):
                s = x.strip().upper()
                if s == "PASS":
                    PASS += 1
                elif s == "FAIL":
                    FAIL += 1
                elif s == "SKIP":
                    SKIP += 1

        枚举(d)
        if PASS or FAIL or SKIP:
            出["PASS"], 出["FAIL"], 出["SKIP"] = PASS, FAIL, SKIP
            出["来源"] = "按值枚举"
    结论 = d.get("结论") if isinstance(d, dict) else None
    if isinstance(结论, str):
        出["结论"] = 结论
    return 出


def 环境():
    env = dict(os.environ)
    env.setdefault("ZHC_HOME", ROOT)
    env.setdefault("CARGO_TARGET_DIR", os.path.join(os.path.dirname(ROOT), "target"))
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    return env


# ------------------------------------------------------------ 交互桌面预检
def 桌面会话可用():
    """只读判定：GUI 自动化能否落到真实可见桌面。返回 (可用, 原因)。

    三道判定，任一不满足即不可用：
      1. WTSGetActiveConsoleSessionId 不为 0xFFFFFFFF（存在活动控制台会话）；
      2. 当前进程会话 == 活动控制台会话（排除服务/远程非交互会话）；
      3. OpenInputDesktop 成功（锁屏、UAC 安全桌面时失败 = 拿不到输入桌面）。
    本函数不改任何系统状态，只做查询；拿不到即返回原因，由调用方记 SKIP。
    """
    try:
        import ctypes
        from ctypes import wintypes
        核 = ctypes.WinDLL("kernel32", use_last_error=True)
        用 = ctypes.WinDLL("user32", use_last_error=True)
        核.WTSGetActiveConsoleSessionId.restype = wintypes.DWORD
        活动 = 核.WTSGetActiveConsoleSessionId()
        if 活动 == 0xFFFFFFFF:
            return False, "无活动控制台会话（0xFFFFFFFF）"
        会话 = wintypes.DWORD()
        if not 核.ProcessIdToSessionId(核.GetCurrentProcessId(), ctypes.byref(会话)):
            return False, "取当前进程会话失败"
        if 会话.value != 活动:
            return False, "进程会话 %d ≠ 活动控制台会话 %d（非交互会话）" % (会话.value, 活动)
        # DESKTOP_READOBJECTS(0x0001) | DESKTOP_SWITCHDESKTOP(0x0100)
        桌 = 用.OpenInputDesktop(0, False, 0x0001 | 0x0100)
        if not 桌:
            return False, "取输入桌面失败（锁屏或安全桌面，错误码 %d）" % ctypes.get_last_error()
        用.CloseDesktop(桌)
        return True, "会话 %d · 输入桌面可访问" % 活动
    except Exception as e:
        return False, "预检异常：%s" % e


# ------------------------------------------------------------------ 单组执行
def 跑组(组, 包目录):
    脚本 = 组["脚本"]
    记 = {"名": 组["名"], "全名": 组["全名"],
          "脚本": os.path.relpath(脚本, ROOT) if os.path.exists(脚本) else 脚本,
          "参数": list(组["参数"]) + ([组["报告路径参数"], "<复跑目录>/门禁_%s_复跑_<时间戳>.json" % 组["名"]]
                                     if 组.get("报告路径参数") else [])}
    if not os.path.exists(脚本):
        记.update({"退出码": None, "判定": "FAIL", "备注": "脚本缺失", "产物": []})
        return 记

    参数 = list(组["参数"])
    if 组.get("报告路径参数"):
        复跑目录 = os.path.join(数据根, "复跑")
        os.makedirs(复跑目录, exist_ok=True)
        参数 += [组["报告路径参数"],
                 os.path.join(复跑目录, f"门禁_{组['名']}_复跑_{时间戳()}.json")]

    前 = 扫指纹()
    t0 = time.time()
    try:
        进 = subprocess.run(
            [sys.executable, 脚本] + 参数,
            cwd=ROOT, env=环境(),
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            timeout=组["超时"],
        )
        码 = 进.returncode
        out = 进.stdout.decode("utf-8", "replace")
        超时 = False
    except subprocess.TimeoutExpired as e:
        码 = None
        out = (e.stdout or b"").decode("utf-8", "replace")
        超时 = True
    耗时 = 读秒(t0)
    后 = 扫指纹()
    改动 = 差分(前, 后)

    # 留档：报告副本 + 标准输出
    件目录 = os.path.join(包目录, "件")
    出目录 = os.path.join(包目录, "标准输出")
    os.makedirs(件目录, exist_ok=True)
    os.makedirs(出目录, exist_ok=True)
    io.open(os.path.join(出目录, 组["名"] + "_stdout.txt"), "w",
            encoding="utf-8", newline="\n").write(out)

    # 标准输出同样登记为产物：架构自检这类只打印不落盘的组，靠它才能验收
    出全 = os.path.join(出目录, 组["名"] + "_stdout.txt")
    末行 = [l for l in out.strip().split("\n") if l.strip()]
    产物 = [{
        "路径": os.path.relpath(出全, ROOT).replace("\\", "/"),
        "大小": os.path.getsize(出全),
        "SHA256": sha256(出全),
        "类型": "标准输出",
        "副本": os.path.relpath(出全, 包目录).replace("\\", "/"),
        "末行": 末行[-1][:200] if 末行 else "",
    }]
    for 相对 in 改动:
        全 = os.path.join(ROOT, 相对)
        try:
            节 = os.stat(全)
        except OSError:
            continue
        条 = {"路径": 相对.replace("\\", "/"), "大小": 节.st_size}
        try:
            条["SHA256"] = sha256(全)
        except OSError:
            条["SHA256"] = None
        if 相对.lower().endswith(".json"):
            条.update(统计_json(全))
        # 复制进取证包（同名冲突加序号）
        副本 = os.path.join(件目录, os.path.basename(全))
        序号 = 1
        while os.path.exists(副本):
            base, ext = os.path.splitext(os.path.basename(全))
            副本 = os.path.join(件目录, "%s_%d%s" % (base, 序号, ext))
            序号 += 1
        try:
            with open(全, "rb") as src, open(副本, "wb") as dst:
                dst.write(src.read())
            条["副本"] = os.path.relpath(副本, 包目录).replace("\\", "/")
        except OSError as e:
            条["副本"] = None
            条["复制失败"] = str(e)
        产物.append(条)

    判定 = "PASS" if (码 == 0 and not 超时) else "FAIL"
    记.update({
        "退出码": 码,
        "耗时秒": 耗时,
        "判定": 判定,
        "产物": 产物,
        "产出文件数": len(产物),
        "超时": 超时,
        "stdout尾部": "\n".join([l for l in out.strip().split("\n") if l.strip()][-6:]),
    })
    if 超时:
        记["备注"] = "超过 %d 秒未结束，已终止" % 组["超时"]
    return 记


# ------------------------------------------------------------------ 留档策略
def 回收建议(保留轮数=20):
    """只建议不删除：列出 复跑/ 目录中超出最近 N 份 4.5 报告的历史件。"""
    复跑 = os.path.join(数据根, "复跑")
    if not os.path.isdir(复跑):
        return {"策略": "复跑目录不存在", "建议": []}
    件 = []
    for 名 in os.listdir(复跑):
        全 = os.path.join(复跑, 名)
        if os.path.isfile(全) and ("4.5" in 名) and 名.lower().endswith(".json"):
            件.append((os.stat(全).st_mtime, 全))
    件.sort(reverse=True)
    超出 = [{"路径": os.path.relpath(p, ROOT).replace("\\", "/"),
             "大小": os.stat(p).st_size,
             "时间": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(m))}
            for m, p in 件[保留轮数:]]
    return {
        "采集根": "门禁证据/、方案/门禁数据/",
        "取证包": "方案/门禁数据/取证/<时间戳>/（永久保留，不自动清理）",
        "滚动口径": "复跑/ 下 4.5 报告保留最近 %d 份，超出者仅列建议" % 保留轮数,
        "建议": 超出,
        "说明": "本脚本不删除任何文件；如需清理请人工确认后单独执行删除。",
    }


# ------------------------------------------------------------------ 主流程
def main(argv):
    只要 = None
    含GUI = True
    强制GUI = False
    for i, a in enumerate(argv):
        if a == "--列表":
            for g in 组表:
                print("%-6s %-34s %s" % (g["名"], g["全名"], os.path.relpath(g["脚本"], ROOT)))
            return 0
        if a == "--不含GUI":
            含GUI = False
        if a == "--强制GUI":
            强制GUI = True
        if a == "--只跑" and i + 1 < len(argv):
            只要 = [x.strip().upper() for x in argv[i + 1].split(",") if x.strip()]

    组们 = [g for g in 组表 if (只要 is None or g["名"].upper() in 只要)]
    if not 含GUI:
        组们 = [g for g in 组们 if g["名"] != "4.4E"]
    if not 组们:
        print("没有匹配的组，用 --列表 查看组名")
        return 2

    # 4.4-E 开跑前做只读桌面会话预检：不可用则整组记 SKIP（不计 FAIL）
    桌面预检 = None
    if 含GUI and any(g["名"] == "4.4E" for g in 组们) and not 强制GUI:
        桌面预检 = 桌面会话可用()
        if not 桌面预检[0]:
            print("4.4-E 桌面预检未通过：%s" % 桌面预检[1])
            print("  → 本轮该组记 SKIP（不计 FAIL、不落门禁报告）；强制复现假红请加 --强制GUI")

    开始 = time.time()
    包名 = 时间戳()
    包目录 = os.path.join(取证根, 包名)
    os.makedirs(os.path.join(包目录, "件"), exist_ok=True)
    os.makedirs(os.path.join(包目录, "标准输出"), exist_ok=True)

    print("全量回归 · %s · 组序 %s" % (包名, " ".join(g["名"] for g in 组们)))
    结果 = []
    for g in 组们:
        if g["名"] == "4.4E" and 桌面预检 is not None and not 桌面预检[0]:
            结果.append({
                "名": "4.4E",
                "全名": g["全名"],
                "脚本": os.path.relpath(g["脚本"], ROOT).replace("\\", "/"),
                "退出码": None,
                "耗时秒": 0.0,
                "判定": "SKIP",
                "产物": [],
                "产出文件数": 0,
                "超时": False,
                "备注": "桌面会话预检未通过：%s（未执行，未落门禁报告）" % 桌面预检[1],
            })
            print("    SKIP  桌面会话不可用 → %s" % 桌面预检[1])
            continue
        print("\n>>> [%s] %s" % (g["名"], g["全名"]))
        r = 跑组(g, 包目录)
        结果.append(r)
        print("    %s  退出码=%s  耗时=%ss  产物=%d 件"
              % (r["判定"], r.get("退出码"), r.get("耗时秒"), r.get("产出文件数", 0)))
        for 条 in r.get("产物") or []:
            统计 = ""
            if "PASS" in 条 or "FAIL" in 条:
                统计 = "  PASS %s / FAIL %s / SKIP %s" % (
                    条.get("PASS", "-"), 条.get("FAIL", "-"), 条.get("SKIP", "-"))
            print("      · %s (%d B)%s" % (条["路径"], 条["大小"], 统计))

    合计 = {
        "组数": len(结果),
        "PASS": sum(1 for r in 结果 if r["判定"] == "PASS"),
        "SKIP": sum(1 for r in 结果 if r["判定"] == "SKIP"),
        "FAIL": sum(1 for r in 结果 if r["判定"] not in ("PASS", "SKIP")),
        "耗时秒合计": round(sum(r.get("耗时秒") or 0 for r in 结果), 1),
    }
    绿 = 合计["FAIL"] == 0
    # SKIP 不计红，但也绝不并入「全绿」——单列，避免把跳过当成通过
    结论 = "全绿" if (绿 and 合计["SKIP"] == 0) else ("含跳过项" if 绿 else "有红项")
    index = {
        "编排": "方案/工具/回归_全量.py",
        "轮次": 包名,
        "开始": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(开始)),
        "结束": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime()),
        "总耗时秒": round(time.time() - 开始, 1),
        "工程根": ROOT,
        "组": 结果,
        "合计": 合计,
        "结论": 结论,
        "留档": 回收建议(),
    }
    io.open(os.path.join(包目录, "index.json"), "w", encoding="utf-8", newline="\n").write(
        json.dumps(index, ensure_ascii=False, indent=2) + "\n")
    io.open(最新指针, "w", encoding="utf-8", newline="\n").write(
        json.dumps({"轮次": 包名,
                    "取证包": os.path.relpath(包目录, ROOT).replace("\\", "/"),
                    "结论": index["结论"],
                    "合计": 合计,
                    "时间": index["结束"]}, ensure_ascii=False, indent=2) + "\n")

    print("\n" + "=" * 66)
    print("结论：%s   组 %d  PASS %d / SKIP %d / FAIL %d   总耗时 %.1f s"
          % (结论, 合计["组数"], 合计["PASS"], 合计["SKIP"], 合计["FAIL"], index["总耗时秒"]))
    print("取证包：%s" % os.path.join(包目录, "index.json"))
    建 = index["留档"].get("建议") or []
    if 建:
        print("留档建议：复跑目录有 %d 份历史 4.5 报告超出保留轮数（仅建议，未删除）" % len(建))
    return 0 if 绿 else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
