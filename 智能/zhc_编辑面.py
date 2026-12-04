# -*- coding: utf-8 -*-
"""ZHC-EDIT-1.0 —— 编辑面纯函数（跳转定义 / 格式化）。

设计口径：
- 纯函数、零 IO、零外部依赖：只吃文本、只吐结果，不 import 语言内核、不读环境变量；
- 算法与 IDE 侧 zhc_lsp.py（0.2.8）内联实现逐字符等价，由
  验证/第4级/门禁_编辑面同源.py 做行为比对守门，防止两边漂移；
- 位置口径：对外包装函数一律 1-based（行、列），内核索引 0-based，调用方无需换算；
- 格式化只改行首空白，非空白字符零改动，天然幂等。

本模块不违背服务端铁律：它不属于 ZHC 语言源码模块，不承载编译/运行语义，
仅做文本层重排与索引，任何语言语义判断仍只经 CLI 子进程完成。
"""

import json
import re
import sys

# 与 zhc_lsp.py 保持完全一致的词边界与模式
不是词 = set(" \t\r\n（）()，,。=＝<>＜＞+-*/%\"'「」【】[]{}:：；;")
定义名模式 = re.compile(r"^\s*(?:定义|设)\s+([^\s，,。]+)")
定义优先模式 = re.compile(r"^\s*定义\s+([^\s，,。]+)")
函数名模式 = re.compile(r"^\s*函数\s+([^\s（(]+)")

# 块头：自身独占一层并让后续行进入内层
层头词 = ("函数", "如果", "当", "循环")
# 复句块头：与配对块头同层，其后续行进入内层
续块词 = ("否则如果", "否则")

版本 = "1.0"


def 取词(文本, 行, 字符):
    """取 (行, 字符) 处所在的完整词；越界返回空串。"""
    行s = 文本.splitlines()
    if 行 >= len(行s) or 行 < 0:
        return ""
    t = 行s[行]
    起 = 字符
    while 起 > 0 and 起 <= len(t) and t[起 - 1] not in 不是词:
        起 -= 1
    止 = 字符
    while 止 < len(t) and t[止] not in 不是词:
        止 += 1
    return t[起:止]


def 定义表(文本):
    """名 -> (行, 起始列, 长度, 类别, 级别)。三类优先级：函数 > 定义 > 设。"""
    表 = {}
    行s = 文本.splitlines()
    for 级别, 模式, 类别 in ((0, 函数名模式, "函数"), (1, 定义优先模式, "变量"), (2, 定义名模式, "变量")):
        for i, 行 in enumerate(行s):
            m = 模式.match(行)
            if not m:
                continue
            名 = m.group(1)
            旧 = 表.get(名)
            if 旧 is not None and 旧[4] <= 级别:
                continue
            c = 行.find(名)
            表[名] = (i, c if c >= 0 else 0, len(名), 类别, 级别)
    return 表


def 定位定义(文本, 行, 字符):
    """返回 (词, (行, 起始列, 长度, 类别, 级别))；未命中返回 None。"""
    词 = 取词(文本, 行, 字符)
    if not 词:
        return None
    项 = 定义表(文本).get(词)
    if not 项:
        return None
    return (词, 项)


def 定义清单(文本):
    """按出现顺序给出所有定义点，供大纲/自省使用。"""
    项们 = sorted(定义表(文本).items(), key=lambda kv: (kv[1][0], kv[1][1]))
    return [{"名": 名, "行": i + 1, "列": c + 1, "长度": n, "类别": 类别}
            for 名, (i, c, n, 类别, _级别) in 项们]


def 规整行(文本, 选项):
    """逐行重排前导缩进，返回新行列表；行内容（除行首空白）一律不动。"""
    选项 = 选项 or {}
    if 选项.get("insertSpaces") is False:
        单位 = "\t"
    else:
        单位 = " " * max(1, int(选项.get("tabSize") or 4))
    行s = 文本.splitlines()
    得 = []
    层 = 0
    for 原行 in 行s:
        素 = 原行.strip()
        if not 素:
            得.append("")
            continue
        m = re.match(r"^(\S+)", 素)
        首词 = m.group(1) if m else 素
        if 首词.startswith("结束"):
            层 = max(0, 层 - 1)
            得.append(单位 * 层 + 素)
            continue
        if 首词 in 续块词:
            层 = max(0, 层 - 1)
            得.append(单位 * 层 + 素)
            层 += 1
            continue
        得.append(单位 * 层 + 素)
        if 首词 in 层头词:
            层 += 1
    return 得


def 格式化编辑(文本, 选项):
    """只替换行首空白，逐行一条 TextEdit；行内容一字不改。"""
    行s = 文本.splitlines()
    得 = 规整行(文本, 选项)
    编辑 = []
    for i, 原行 in enumerate(行s):
        if i >= len(得):
            break
        新 = 得[i]
        if 新 == 原行:
            continue
        前导 = len(原行) - len(原行.lstrip())
        编辑.append({
            "range": {"start": {"line": i, "character": 0},
                      "end": {"line": i, "character": 前导}},
            "newText": 新[:len(新) - len(新.lstrip())],
        })
    return 编辑


def 格式化(文本, 选项=None):
    """返回格式化后的整段文本：保留原换行风格与末尾换行状态。"""
    原 = 文本 or ""
    换行 = "\r\n" if "\r\n" in 原 else "\n"
    得 = 规整行(原, 选项)
    出 = 换行.join(得)
    if 原.endswith(("\n", "\r")) and 得:
        出 += 换行
    return 出


def 定义(文本, 行, 列):
    """1-based (行, 列) 入口，返回 dict；未命中返回 None。"""
    try:
        行 = int(行)
        列 = int(列)
    except Exception:
        return None
    if 行 < 1 or 列 < 1:
        return None
    中 = 定位定义(文本 or "", 行 - 1, 列 - 1)
    if not 中:
        return None
    词, (i, c, n, 类别, _级别) = 中
    return {"命中": True, "名": 词, "行": i + 1, "列": c + 1, "长度": n, "类别": 类别}


# ---------------------------------------------------------------- CLI 入口
# 服务端按「层间只走 CLI / 文件契约」铁律，一律以子进程方式调用本模块：

#   python zhc_编辑面.py 格式化 <源码文件> [--制表] [--宽 N]   -> stdout 为格式化后全文
#   python zhc_编辑面.py 定义   <源码文件> <行> <列>           -> stdout 为 JSON

def 主(argv=None):
    import argparse

    # 子进程 stdout 强制 UTF-8 且不做换行转换：调用方（MCP 服务端）按 UTF-8 解码，
    # 避免 Windows 代码页乱码与 LF→CRLF 隐式改写
    try:
        sys.stdout.reconfigure(encoding="utf-8", newline="\n")
    except Exception:
        pass

    解析 = argparse.ArgumentParser(
        prog="zhc_编辑面.py",
        description="ZHC 编辑面纯函数（跳转定义 / 格式化）：只做文本层重排与索引，不做语义判定。")
    子 = 解析.add_subparsers(dest="命令")
    格 = 子.add_parser("格式化", help="按块结构重排前导缩进")
    格.add_argument("文件", help="ZHC 源码文件路径（UTF-8）")
    格.add_argument("--制表", action="store_true", help="用制表符缩进（默认空格）")
    格.add_argument("--宽", type=int, default=4, help="空格缩进时每层宽度，1~8，默认 4")
    定 = 子.add_parser("定义", help="按 1-based 行/列定位定义点")
    定.add_argument("文件", help="ZHC 源码文件路径（UTF-8）")
    定.add_argument("行", type=int)
    定.add_argument("列", type=int)
    参 = 解析.parse_args(argv)
    if not 参.命令:
        解析.print_help(sys.stderr)
        return 2
    try:
        with open(参.文件, "r", encoding="utf-8") as f:
            文本 = f.read()
    except OSError as ex:
        sys.stderr.write("无法读取源码文件：%s\n" % ex)
        return 3
    if 参.命令 == "格式化":
        宽 = min(8, max(1, int(参.宽 or 4)))
        sys.stdout.write(格式化(文本, {"insertSpaces": not 参.制表, "tabSize": 宽}))
        return 0
    中 = 定义(文本, 参.行, 参.列)
    sys.stdout.write(json.dumps(中 or {"命中": False}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(主())

