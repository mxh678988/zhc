# -*- coding: utf-8 -*-
"""手册按需检索离线覆盖回放（L2-GAIN-1.5 前置件）。

目的：上真机之前先确认「按需检索不会把模型真正要用的条目漏掉」。
做法：拿 A 组（单次生成、不自愈）里已经编译通过并实跑通过的落盘样本，
      看这些代码实际调用了哪些内置函数，逐条检查是否落在按需检索的选中集里；
      同时统计提示里手册段的字符数变化。

口径 REPLAY-MAN-1.0：
  样本       方案/基线数据/样本_base/{i}_42.zc（BASELINE-L1-1.0 落盘产物）
  判定器     编译 rc==0 且 实跑 rc==0（与门禁工具同一判定器）
  选中集     手册按需开关打开后 检索手册(需求) 里的条目名集合
  漏检       代码里用到、但选中集里没有的内置函数名

用法：python 方案/工具/回放_手册按需_覆盖.py
输出：方案/门禁数据/回放_手册按需_覆盖.json
"""
import io
import json
import os
import re
import sys

ZHC = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ZHC, "智能"))
import zhc智能体 as AG  # noqa: E402

集 = {str(s["i"]): s for s in json.load(open(os.path.join(ZHC, "方案", "评测集_100条_1.0.json"),
                                           encoding="utf-8"))["样本"]}
样本目录 = os.path.join(ZHC, "方案", "基线数据", "样本_base")
数据目录 = os.path.join(ZHC, "方案", "门禁数据")
出 = os.path.join(数据目录, "回放_手册按需_覆盖.json")

GOOD = os.path.join(ZHC, "方案", "门禁数据", "门禁_L2_A.json")
A结果 = json.load(open(GOOD, encoding="utf-8"))["结果"] if os.path.exists(GOOD) else {}

AG.手册按需开关 = True
AG.手册按需开关 = True
全部名 = {n for n, _ in AG._手册分段()[1]}
全文长 = len(AG.ZHC.api_manual())

明细 = []
漏检总 = 0
覆盖样本 = 0
通过样本 = 0
长度和 = 0
漏检名计 = {}
for i, s in 集.items():
    需求 = s["需求"]
    片段 = AG.检索手册(需求)
    选中 = {n for n, _ in AG._手册分段()[1] if re.search(r"^  " + re.escape(n) + r"\s*\(", 片段, re.M)}
    长度和 += len(片段)
    f = os.path.join(样本目录, "%s_42.zc" % i)
    if not os.path.exists(f):
        continue
    代码 = io.open(f, encoding="utf-8", errors="replace").read()
    用了 = sorted({n for n in 全部名 if n + "(" in 代码 or n + "（" in 代码})
    漏 = [n for n in 用了 if n not in 选中]
    通过 = bool(A结果.get(i, {}).get("ok"))
    if 通过:
        通过样本 += 1
        if not 漏:
            覆盖样本 += 1
        漏检总 += len(漏)
        for n in 漏:
            漏检名计[n] = 漏检名计.get(n, 0) + 1
    明细.append({"序": i, "A通过": 通过, "选中数": len(选中), "手册长度": len(片段),
                 "用到": 用了, "漏检": 漏})

结论 = {
    "口径版本": "REPLAY-MAN-1.0",
    "样本数": len(明细),
    "A通过样本数": 通过样本,
    "A通过且零漏检": 覆盖样本,
    "漏检条目累计": 漏检总,
    "漏检名分布": dict(sorted(漏检名计.items(), key=lambda kv: -kv[1])),
    "手册长度_全文": 全文长,
    "手册长度_按需均值": round(长度和 / max(1, len(明细)), 1),
    "说明": "只看 A 组已通过样本，因为改坏面归零的前提是这些代码本来是写对的；"
            "漏检不为零说明按需检索会砍掉模型真正用到的条目，需要放宽上限或改打分。",
}
json.dump({"结论": 结论, "明细": 明细}, open(出, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(json.dumps(结论, ensure_ascii=False, indent=1))
print("已写:", 出)
