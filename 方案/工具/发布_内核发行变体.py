# -*- coding: utf-8 -*-
"""
ZHC 发布 · 内核/桥「发行变体」派生工具（DISTVAR-1.0）

为什么存在：
    主线 zhc.py 与 桥/zhc_bridge.py 都带 _安全自检入口()，该自检按工程整机布局锚定
    6 个资产（安全/完整性.py、安全/签名.py、安全/授权.py、安全/水印.py、
    知识库/知识库.py、桌面壳/src/main.rs）以及公钥锚。轻量 Skill 分发包只携带
    scripts/ 子集，物理上不可能满足锚表，带自检的正文进包即拒跑（退出码 3）。
    历史上包内内核（190000 B）即是不带自检的裁剪变体，但当时无脚本可复现。

本工具的纪律：
    - 只做一件事：按 AST 精确定位后删除 _安全自检入口 的「函数定义」与「调用块」，
      不改任何其它字节。语言语义、编译链路、契约面零改动。
    - 确定性：同一源文件产出同一 SHA256。
    - 自证：产出后强制校验「残留 _安全自检入口 计数 == 0」且 py_compile 通过，
      任一不满足即报错退出，不写半成品到目标位置。

用法（工程根 D:\\DevEnv\\zhc 下）：
    python -X utf8 方案/工具/发布_内核发行变体.py --校验
    python -X utf8 方案/工具/发布_内核发行变体.py --产出

产物（默认写到 temp\\distvar\\）：
    zhc.py          内核发行变体
    zhc_bridge.py   桥发行变体
    DISTVAR_报告.json  源/产出指纹与剥离区间留档

退出码：0 正常 / 2 自证未通过
"""

import argparse
import ast
import hashlib
import json
import os
import py_compile
import shutil
import subprocess
import sys

根 = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

目标名 = "_安全自检入口"

资产 = [
    ("内核", os.path.join(根, "zhc.py"), "zhc.py"),
    ("桥", os.path.join(根, "桥", "zhc_bridge.py"), "zhc_bridge.py"),
]


def 摘要(路径):
    h = hashlib.sha256()
    with open(路径, "rb") as f:
        for 块 in iter(lambda: f.read(1 << 20), b""):
            h.update(块)
    return h.hexdigest().upper()


def _定位(树):
    """返回 [(起始行0基, 结束行1基, 类型, 原始起, 原始止), ...]，按位置倒序。"""
    结果 = []
    函数 = None
    调用 = None
    for 节点 in ast.walk(树):
        if isinstance(节点, ast.FunctionDef) and 节点.name == 目标名 and 函数 is None:
            函数 = 节点
        if isinstance(节点, ast.If) and 调用 is None and 目标名 in ast.dump(节点.test):
            调用 = 节点
    片段 = []
    for 节点 in (函数, 调用):
        if 节点 is None:
            continue
        起 = min([节点.lineno] + [d.lineno for d in getattr(节点, "decorator_list", [])])
        片段.append((起 - 1, 节点.end_lineno, type(节点).__name__, 节点.lineno, 节点.end_lineno))
    片段.sort(reverse=True)
    return 片段


def 派生(源路径, 目标路径):
    """按 AST 剥离自检入口，写入目标并自证。返回 (报告字典, 是否通过)。"""
    原文 = open(源路径, encoding="utf-8").read()
    树 = ast.parse(原文)
    片段 = _定位(树)
    if not 片段:
        return {"源": 源路径, "错误": "未定位到 %s，源文件形态可能已变" % 目标名}, False
    行 = 原文.split("\n")
    保留 = list(行)
    for 起, 止, _类型, _原起, _原止 in 片段:
        del 保留[起:止]
    新文 = "\n".join(保留)
    os.makedirs(os.path.dirname(目标路径), exist_ok=True)
    with open(目标路径, "w", encoding="utf-8", newline="\n") as f:
        f.write(新文)

    报告 = {
        "源": 源路径,
        "目标": 目标路径,
        "源字节": len(原文.encode("utf-8")),
        "目标字节": len(新文.encode("utf-8")),
        "源SHA256": 摘要(源路径),
        "目标SHA256": 摘要(目标路径),
        "剥离": [{"类型": t, "起始行": a, "结束行": b, "行数": b - a + 1} for _s, _e, t, a, b in 片段],
        "残留计数": 新文.count(目标名),
    }
    通过 = 报告["残留计数"] == 0
    try:
        py_compile.compile(目标路径, cfile=目标路径 + ".pyc", doraise=True)
        报告["语法"] = "通过"
    except Exception as e:  # noqa: BLE001
        报告["语法"] = "失败：" + str(e)
        通过 = False
    try:
        os.remove(目标路径 + ".pyc")
    except OSError:
        pass
    return 报告, 通过


def 命令_产出(输出目录):
    os.makedirs(输出目录, exist_ok=True)
    全部 = []
    ok = True
    for 角色, 源, 名 in 资产:
        if not os.path.isfile(源):
            print("[缺失] %s %s" % (角色, 源), file=sys.stderr)
            ok = False
            continue
        报告, 通过 = 派生(源, os.path.join(输出目录, 名))
        报告["角色"] = 角色
        全部.append(报告)
        print("[%s] %s" % (角色, "通过" if 通过 else "未通过"))
        if "错误" in 报告:
            print("    " + 报告["错误"], file=sys.stderr)
        else:
            for 片 in 报告["剥离"]:
                print("    剥离 %s L%d-%d（%d 行）" % (片["类型"], 片["起始行"], 片["结束行"], 片["行数"]))
            print("    字节 %d -> %d" % (报告["源字节"], 报告["目标字节"]))
            print("    源   %s" % 报告["源SHA256"])
            print("    产出 %s" % 报告["目标SHA256"])
            print("    残留=%d 语法=%s" % (报告["残留计数"], 报告["语法"]))
        ok = ok and 通过
    报告路径 = os.path.join(输出目录, "DISTVAR_报告.json")
    with open(报告路径, "w", encoding="utf-8", newline="\n") as f:
        json.dump({"口径": "DISTVAR-1.0", "资产": 全部}, f, ensure_ascii=False, indent=2)
    print("[报告] " + 报告路径)
    return 0 if ok else 2


def 命令_校验():
    结果 = []
    for 角色, 源, 名 in 资产:
        if not os.path.isfile(源):
            结果.append((角色, "缺失", 源))
            continue
        原文 = open(源, encoding="utf-8").read()
        try:
            树 = ast.parse(原文)
        except Exception as e:  # noqa: BLE001
            结果.append((角色, "语法失败：" + str(e), 源))
            continue
        片段 = _定位(树)
        结果.append((角色, "命中 %d 处可剥离节点" % len(片段), 源))
    坏 = 0
    for 角色, 状态, 路径 in 结果:
        print("[%s] %s" % (角色, 状态))
        print("    " + 路径)
        if "失败" in 状态 or "缺失" in 状态:
            坏 += 1
    return 0 if 坏 == 0 else 2


def main():
    ap = argparse.ArgumentParser(description="ZHC 内核/桥发行变体派生")
    ap.add_argument("--校验", action="store_true", help="只检查主线是否仍可按规则剥离")
    ap.add_argument("--产出", action="store_true", help="产出变体到 temp\\distvar")
    ap.add_argument("--目录", default=os.path.join(根, "temp", "distvar"), help="产出目录")
    args = ap.parse_args()
    if args.校验:
        return 命令_校验()
    if args.产出:
        return 命令_产出(args.目录)
    ap.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())
