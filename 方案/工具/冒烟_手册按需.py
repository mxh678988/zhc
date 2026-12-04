# -*- coding: utf-8 -*-
"""手册按需检索冒烟（第 2 级增益门禁 L2-GAIN-1.5 前置件）。

10 项：默认关闭时逐位等于全文（回退可达）、开关开启后类型段保留、条目数受限、
需求点名的条目必进、无关条目被剔除、兜底补齐、空需求回退全文、提示词里真的用上了
按需结果、提示长度确实变短、选择结果稳定（同输入同输出）。

用法：python 方案/工具/冒烟_手册按需.py      （全 PASS 退出码 0）
"""
import os
import sys

ZHC = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ZHC, "智能"))
import zhc智能体 as AG  # noqa: E402

结果 = []


def 查(name, cond, 备注=""):
    结果.append((name, bool(cond), 备注))


全文 = AG.ZHC.api_manual()
AG.手册按需开关 = False
查("1 默认关闭时 检索手册 逐位等于全文", AG.检索手册("把内容追加到日志文件") == 全文)
查("2 默认关闭时 手册块 仍带全文表头", AG.手册块("任意需求").startswith("下面是本机编译器的完整内置函数手册"))

AG.手册按需开关 = True
需求 = "读一个文件，统计字符数，再把结果追加到 out.txt，最后输出"
片段 = AG.检索手册(需求)
头条 = [l for l in 片段.splitlines() if l.strip()]
条目数 = len([l for l in 头条 if AG._手册条目.match(l)])
查("3 类型段保留（7 类都还在）", all(t in 片段 for t in ("整数", "浮点", "文本", "逻辑", "字节", "无符号", "指针")))
查("4 条目数受限（<= 上限）", 0 < 条目数 <= AG.手册条目上限, "条目数=%d" % 条目数)
查("5 需求点名的 追加文件 必进", "追加文件(" in 片段)
查("6 需求点名的 读文件/文件大小 命中", ("读文件(" in 片段 or "文件大小(" in 片段))
查("7 无关条目被剔除（内存族不应入内）", "申请内存(" not in 片段)
查("8 兜底补齐（转文本/释放文本 在列）", "转文本(" in 片段 and "释放文本(" in 片段)
查("9 空需求回退全文", AG.检索手册("") == 全文)
查("10 选择稳定（同输入同输出）", AG.检索手册(需求) == 片段)

# 提示词接线检查：生成提示里出现按需说明，且比全文提示更短
老 = AG.智能体.__new__(AG.智能体) if hasattr(AG, "智能体") else None
try:
    ag = AG.智能体(model="qwen2.5:3b", rounds=3, run_after=False, 自愈=True)
    p按需 = ag.生成提示(需求)
    AG.手册按需开关 = False
    p全文 = ag.生成提示(需求)
    AG.手册按需开关 = True
    查("11 生成提示已接线（含按需说明且更短）",
       ("下表只列与本需求相关的条目" in p按需) and len(p按需) < len(p全文),
       "按需 %d 字符 / 全文 %d 字符" % (len(p按需), len(p全文)))
except Exception as e:  # noqa: BLE001
    查("11 生成提示已接线（含按需说明且更短）", False, repr(e)[:80])

坏 = [x for x in 结果 if not x[1]]
for name, ok, 备注 in 结果:
    print(("PASS " if ok else "FAIL ") + name + (("  " + 备注) if 备注 else ""))
print("\n共 %d 项，通过 %d，失败 %d" % (len(结果), len(结果) - len(坏), len(坏)))
sys.exit(1 if 坏 else 0)
