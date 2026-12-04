# -*- coding: utf-8 -*-
"""4.6 门禁：编辑面同源（IDE 扩展 0.2.8 内联实现 vs 智能体侧 zhc_编辑面.py）。

跑法：python 门禁_编辑面同源.py
退出码：0 全绿；1 存在红项。
产物：门禁证据/第4级/门禁_编辑面同源_报告.json

铁律：门禁只认「真实输出等价」。不接受「两处代码长得像」当通过——
必须把同一批真实 .zc 源码分别灌进 IDE 侧函数与智能体侧函数，逐字符比对结果；
任何一处不等价即红，防止两侧算法悄悄漂移。
"""
import glob
import importlib.util
import io
import json
import os
import sys
import time

根 = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
本目录 = os.path.dirname(os.path.abspath(__file__))
LSP脚本 = os.path.join(根, "编辑器", "zhc-vscode", "zhc-lsp", "zhc_lsp.py")
编辑面脚本 = os.path.join(根, "智能", "zhc_编辑面.py")
证据目录 = os.path.join(根, "门禁证据", "第4级")
os.makedirs(证据目录, exist_ok=True)

结果 = []


def 记(名, 通过, 说明=""):
    结果.append({"项": 名, "通过": bool(通过), "说明": 说明})
    print(("[绿] " if 通过 else "[红] ") + 名 + ("  " + 说明 if 说明 else ""))


def 载(路径, 名):
    spec = importlib.util.spec_from_file_location(名, 路径)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def 读(p):
    return io.open(p, encoding="utf-8", newline="").read()


# ---------------------------------------------------------------- 样本
构造样本 = [
    "函数 加(甲:整数, 乙:整数) 返回 整数\n"
    "输出 甲\n"
    "如果 甲 > 0 则\n"
    "输出 甲\n"
    "否则如果 甲 == 0 则\n"
    "输出 0\n"
    "否则\n"
    "输出 乙\n"
    "结束\n"
    "结束\n",

    "定义 t 为 表\n"
    "当 t 的长度 < 3 则\n"
    "追加(t, 1)\n"
    "循环 5 次\n"
    "输出 t\n"
    "结束\n"
    "结束\n",

    "  定义 甲 为 整数 1\n"
    "    定义 甲 为 整数 2\n"
    "输出 甲\n",

    "设 x 为 整数 5\n"
    "函数 f(x:整数) 返回 整数\n"
    "输出 x\n"
    "结束\n"
    "输出 f(x)\n",

    "输出 一\n\n输出 二\n   \n输出 三\n",
]

样本 = []
已见 = set()


def 收(名, 文本):
    if 文本 and 文本 not in 已见:
        已见.add(文本)
        样本.append((名, 文本))


for p in sorted(glob.glob(os.path.join(本目录, "*.zc"))):
    try:
        收(os.path.basename(p), 读(p))
    except Exception:
        pass
for i, t in enumerate(构造样本):
    收("构造样本%d" % (i + 1), t)

选项组 = [
    ("空格4", {"insertSpaces": True, "tabSize": 4}),
    ("空格2", {"insertSpaces": True, "tabSize": 2}),
    ("制表符", {"insertSpaces": False, "tabSize": 4}),
    ("无选项", None),
]


def 主():
    try:
        L = 载(LSP脚本, "zhc_lsp_gate")
        记("P0.1 IDE 侧 zhc_lsp.py 可独立载入（无副作用）", True, LSP脚本)
    except Exception as ex:
        记("P0.1 IDE 侧 zhc_lsp.py 可独立载入（无副作用）", False, "载入失败：%s" % ex)
        return 1
    try:
        M = 载(编辑面脚本, "zhc_edit_gate")
        记("P0.2 智能体侧 zhc_编辑面.py 可独立载入（无副作用）", True,
           "版本 %s" % getattr(M, "版本", "?"))
    except Exception as ex:
        记("P0.2 智能体侧 zhc_编辑面.py 可独立载入（无副作用）", False, "载入失败：%s" % ex)
        return 1

    记("P0.3 样本来自真实 .zc 文件（非纯虚构）",
      any(n.endswith(".zc") for n, _ in 样本), "样本数 %d" % len(样本))

    # P1 定义表等价
    差 = []
    for 名, 文 in 样本:
        a = {k: v[:4] for k, v in L.定义表(文).items()}
        b = {k: v[:4] for k, v in M.定义表(文).items()}
        if a != b:
            差.append(名)
    记("P1.1 定义表（名→行/列/长/类别）逐样本一致", not 差,
      "不一致样本：%s" % (",".join(差[:5]) if 差 else "无"))

    # P2 取词等价（全网格）
    差 = []
    总 = 0
    for 名, 文 in 样本:
        行s = 文.splitlines()
        for i, 行 in enumerate(行s):
            for c in range(0, max(1, len(行)) + 1):
                总 += 1
                if L.取词(文, i, c) != M.取词(文, i, c):
                    差.append("%s@%d:%d" % (名, i, c))
                    break
    记("P2.1 取词在全部行列网格上一致", not 差,
      "比对点 %d，不一致：%s" % (总, ",".join(差[:5]) if 差 else "无"))

    # P3 定位定义等价
    差 = []
    总 = 0
    for 名, 文 in 样本:
        行s = 文.splitlines()
        for i, 行 in enumerate(行s):
            for c in range(0, max(1, len(行)) + 1):
                总 += 1
                a = L.定位定义(文, i, c, "file:///t.zc")
                b = M.定位定义(文, i, c)
                if (a is None) != (b is None):
                    差.append("%s@%d:%d(命中不同)" % (名, i, c))
                    continue
                if a is None:
                    continue
                ra = (a["range"]["start"]["line"], a["range"]["start"]["character"],
                      a["range"]["end"]["character"])
                i2, c2, n2 = b[1][0], b[1][1], b[1][2]
                if ra != (i2, c2, c2 + n2):
                    差.append("%s@%d:%d(位置不同)" % (名, i, c))
    记("P3.1 定位定义（命中/位置）在全部行列网格上一致", not 差,
      "比对点 %d，不一致：%s" % (总, ",".join(差[:5]) if 差 else "无"))

    # P4 规整行 / 格式化编辑 等价
    差 = []
    for 标, 选 in 选项组:
        for 名, 文 in 样本:
            if L.规整行(文, 选) != M.规整行(文, 选):
                差.append("%s/%s(规整行)" % (标, 名))
            if L.格式化编辑(文, 选) != M.格式化编辑(文, 选):
                差.append("%s/%s(编辑)" % (标, 名))
    记("P4.1 规整行与格式化编辑在 4 种缩进选项下逐样本一致", not 差,
      "不一致：%s" % (",".join(差[:5]) if 差 else "无"))

    # P5 幂等
    差 = []
    for 标, 选 in 选项组:
        for 名, 文 in 样本:
            一 = M.格式化(文, 选)
            二 = M.格式化(一, 选)
            if 一 != 二:
                差.append("%s/%s" % (标, 名))
    记("P5.1 智能体侧格式化幂等（f(f(x)) == f(x)）", not 差,
      "不幂等：%s" % (",".join(差[:5]) if 差 else "无"))

    # P6 非空白字符零改动
    差 = []
    for 标, 选 in 选项组:
        for 名, 文 in 样本:
            原行 = [x.strip() for x in 文.splitlines()]
            新行 = [x.strip() for x in M.格式化(文, 选).splitlines()]
            if 原行 != 新行:
                差.append("%s/%s" % (标, 名))
    记("P6.1 格式化只动行首空白（非空白字符零改动）", not 差,
      "被改动：%s" % (",".join(差[:5]) if 差 else "无"))

    # P7 CLI 通道等价（服务端真实调用方式）
    import subprocess
    差 = []
    for 名, 文 in 样本[:3]:
        临时 = os.path.join(根, "temp", "p46_gate")
        os.makedirs(临时, exist_ok=True)
        p = os.path.join(临时, "s.zc")
        io.open(p, "w", encoding="utf-8", newline="\n").write(文)
        r = subprocess.run([sys.executable, 编辑面脚本, "格式化", p],
                           capture_output=True, cwd=根)
        得 = r.stdout.decode("utf-8", "replace")
        if 得 != M.格式化(文, {"insertSpaces": True, "tabSize": 4}):
            差.append(名 + "(格式化)")
        r2 = subprocess.run([sys.executable, 编辑面脚本, "定义", p, "1", "1"],
                            capture_output=True, cwd=根)
        try:
            json.loads(r2.stdout.decode("utf-8", "replace"))
        except Exception:
            差.append(名 + "(定义非JSON)")
    记("P7.1 CLI 子进程通道输出与库函数一致（服务端真实调用路径）", not 差,
      "不一致：%s" % (",".join(差[:5]) if 差 else "无"))

    通过 = sum(1 for x in 结果 if x["通过"])
    失败 = len(结果) - 通过
    报告 = {
        "时间": time.strftime("%Y-%m-%d %H:%M:%S"),
        "LSP脚本": LSP脚本,
        "编辑面脚本": 编辑面脚本,
        "样本数": len(样本),
        "总计": len(结果),
        "通过": 通过,
        "失败": 失败,
        "项": 结果,
    }
    出 = os.path.join(证据目录, "门禁_编辑面同源_报告.json")
    io.open(出, "w", encoding="utf-8", newline="\n").write(
        json.dumps(报告, ensure_ascii=False, indent=2))
    print("\n总计 %d，通过 %d，失败 %d → %s" % (len(结果), 通过, 失败, "全绿" if 失败 == 0 else "有红项"))
    print("证据：%s" % 出)
    return 0 if 失败 == 0 else 1


if __name__ == "__main__":
    sys.exit(主())
