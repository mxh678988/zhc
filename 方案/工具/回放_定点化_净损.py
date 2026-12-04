#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""回放_定点化_净损：离线量化「语法预处理定点化」对改坏面/救活面的影响。

口径 REPLAY-DWH-1.0
  对每个样本取三份代码，分别编译：
      原样 = 清洗代码(raw)
      旧   = 语法预处理(原样) 且 定点化开关 = False   （= 1.0 行为）
      新   = 语法预处理(原样) 且 定点化开关 = True    （= 定点化）
  按「原样 rc 是否为 0」分两类统计改坏/救活：
      改坏 = 原样 rc==0 且 变体 rc!=0      （预处理把本来能编译的改坏）
      救活 = 原样 rc!=0 且 变体 rc==0      （预处理修好了本来不过的）
  同一份文本只编译一次（旧/新 相同则复用），避免重复开销。

不调用模型，纯编译判定，可重复执行。

用法：
  python 方案/工具/回放_定点化_净损.py              默认跑 L1 成品样本（改坏面主战场）
  python 方案/工具/回放_定点化_净损.py --源 base    跑基线原始输出样本
  python 方案/工具/回放_定点化_净损.py --源 L1 --limit 20
"""
import os
import sys
import json
import time
import argparse
import tempfile

BASE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(BASE))
sys.path.insert(0, os.path.join(ROOT, "智能"))

import zhc智能体 as Z  # noqa: E402

数据目录 = os.path.join(ROOT, "方案", "门禁数据")
源目录 = {
    "L1": os.path.join(数据目录, "样本_消融_L1"),
    "base": os.path.join(ROOT, "方案", "基线数据", "样本_base"),
}


def 编译文本(code, 工作目录):
    路径 = os.path.join(工作目录, "回放_%d.zc" % (time.time_ns() % 10 ** 9))
    with open(路径, "w", encoding="utf-8") as f:
        f.write(code if code.endswith("\n") else code + "\n")
    try:
        rc, log = Z.编译源码(路径)
    finally:
        try:
            os.unlink(路径)
        except OSError:
            pass
    return rc, log


def 预处理(原样, 开):
    旧 = Z.定点化开关
    Z.定点化开关 = 开
    try:
        return Z.语法预处理(原样)
    finally:
        Z.定点化开关 = 旧


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--源", choices=sorted(源目录), default="L1")
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()

    目录 = 源目录[args.源]
    if not os.path.isdir(目录):
        print("缺样本目录：%s" % 目录)
        return 1
    文件 = sorted([f for f in os.listdir(目录) if f.endswith(".zc")],
                  key=lambda s: int(s.split("_")[0]) if s.split("_")[0].isdigit() else 10 ** 9)
    if args.limit:
        文件 = 文件[:args.limit]

    工作 = tempfile.mkdtemp(prefix="回放定点化_")
    缓存 = {}

    def rc_of(code):
        if code not in 缓存:
            缓存[code] = 编译文本(code, 工作)[0]
        return 缓存[code]

    明细 = []
    t0 = time.time()
    for 名 in 文件:
        序 = int(名.split("_")[0]) if 名.split("_")[0].isdigit() else -1
        raw = open(os.path.join(目录, 名), encoding="utf-8").read()
        原样 = Z.清洗代码(raw)
        旧 = 预处理(原样, False)
        新 = 预处理(原样, True)
        rc原, rc旧, rc新 = rc_of(原样), rc_of(旧), rc_of(新)
        类旧 = ("改坏" if (rc原 == 0 and rc旧 != 0) else
                "同对" if (rc原 == 0 and rc旧 == 0) else
                "救活" if (rc原 != 0 and rc旧 == 0) else "同败")
        类新 = ("改坏" if (rc原 == 0 and rc新 != 0) else
                "同对" if (rc原 == 0 and rc新 == 0) else
                "救活" if (rc原 != 0 and rc新 == 0) else "同败")
        明细.append({"序": 序, "文件": 名, "原样rc": rc原, "旧rc": rc旧, "新rc": rc新,
                     "旧": 类旧, "新": 类新, "新旧代码不同": 旧 != 新})
        print("[%3d] 原样=%d 旧=%d(%s) 新=%d(%s)%s" % (
            序, rc原, rc旧, 类旧, rc新, 类新, "" if 旧 == 新 else "  ※定点化生效"))

    def 计(键):
        d = {}
        for x in 明细:
            d[x[键]] = d.get(x[键], 0) + 1
        return d

    旧计, 新计 = 计("旧"), 计("新")
    结论 = {
        "口径": "REPLAY-DWH-1.0",
        "源": args.源,
        "样本数": len(明细),
        "原样通过": sum(1 for x in 明细 if x["原样rc"] == 0),
        "旧_改坏": 旧计.get("改坏", 0),
        "新_改坏": 新计.get("改坏", 0),
        "旧_救活": 旧计.get("救活", 0),
        "新_救活": 新计.get("救活", 0),
        "旧_净通过": sum(1 for x in 明细 if x["旧rc"] == 0),
        "新_净通过": sum(1 for x in 明细 if x["新rc"] == 0),
        "定点化生效条数": sum(1 for x in 明细 if x["新旧代码不同"]),
        "新改坏明细": [x["序"] for x in 明细 if x["新"] == "改坏"],
        "旧改坏明细": [x["序"] for x in 明细 if x["旧"] == "改坏"],
        "新救活明细": [x["序"] for x in 明细 if x["新"] == "救活"],
        "旧救活明细": [x["序"] for x in 明细 if x["旧"] == "救活"],
        "耗时秒": round(time.time() - t0, 1),
    }
    os.makedirs(数据目录, exist_ok=True)
    出 = os.path.join(数据目录, "回放_定点化_净损_%s.json" % args.源)
    with open(出, "w", encoding="utf-8") as f:
        json.dump({"结论": 结论, "明细": 明细}, f, ensure_ascii=False, indent=2)
    print("\n" + json.dumps(结论, ensure_ascii=False, indent=2))
    print("已写入 " + 出)
    return 0


if __name__ == "__main__":
    sys.exit(main())
