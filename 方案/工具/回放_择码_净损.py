#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""回放_择码_净损：用 100 条基线样本离线量化「语法预处理越界改写」造成的净损上限。

做法：把 方案\\基线数据\\样本_base\\{i}_42.zc 当作「原样版」（与单次不自愈基线同尺），
逐条比对：
    原样 rc == 0 且 预处理后 rc != 0  → 判为「预处理改坏」，双路择码可救回
    原样 rc == 0 且 预处理后 rc == 0  → 无差异（两版都对）
    原样 rc != 0 且 预处理后 rc == 0  → 预处理救活（撤回优先后仍保留）
    两边都 != 0                      → 无救
不调用模型，纯编译判定，可重复执行。
用法：python 方案\\工具\\回放_择码_净损.py [--限时 20]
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

样本目录 = os.path.join(ROOT, "方案", "基线数据", "样本_base")
数据目录 = os.path.join(ROOT, "方案", "门禁数据")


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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--限时", type=int, default=0, help="仅记录用，编译超时由编译源码内部处理")
    args = ap.parse_args()

    文件 = sorted(
        [f for f in os.listdir(样本目录) if f.endswith(".zc")],
        key=lambda s: int(s.split("_")[0]) if s.split("_")[0].isdigit() else 10 ** 9)
    明细 = []
    工作 = tempfile.mkdtemp(prefix="回放择码_")
    t0 = time.time()
    for 名 in 文件:
        序 = int(名.split("_")[0]) if 名.split("_")[0].isdigit() else -1
        原始 = open(os.path.join(样本目录, 名), "r", encoding="utf-8").read()
        原样 = Z.清洗代码(原始)
        修剪 = Z.语法预处理(原样)
        rc原, log原 = 编译文本(原样, 工作)
        rc修, log修 = 编译文本(修剪, 工作) if 修剪 != 原样 else (rc原, log原)
        同类 = ("改坏" if (rc原 == 0 and rc修 != 0) else
                "同对" if (rc原 == 0 and rc修 == 0) else
                "救活" if (rc原 != 0 and rc修 == 0) else "同败")
        明细.append({
            "序": 序, "文件": 名,
            "原样rc": rc原, "修剪rc": rc修,
            "原样行数": len(原样.splitlines()), "修剪行数": len(修剪.splitlines()),
            "有差异": 修剪 != 原样, "类别": 同类,
            "原样首错": "" if rc原 == 0 else 原样 and log原.strip().splitlines()[0][:120],
            "修剪首错": "" if rc修 == 0 else log修.strip().splitlines()[0][:120],
        })
        print("[%3d] 原样rc=%d 修剪rc=%d %s%s" % (
            序, rc原, rc修, 同类, "" if 修剪 == 原样 else "（预处理有改写）"))

    计数 = {}
    for d in 明细:
        计数[d["类别"]] = 计数.get(d["类别"], 0) + 1
    改坏 = [d for d in 明细 if d["类别"] == "改坏"]
    救活 = [d for d in 明细 if d["类别"] == "救活"]
    结论 = {
        "口径": "REPLAY-ZM-1.0",
        "样本数": len(明细),
        "原样通过": 计数.get("改坏", 0) + 计数.get("同对", 0),
        "预处理通过": 计数.get("同对", 0) + 计数.get("救活", 0),
        "预处理改坏条数": 计数.get("改坏", 0),
        "预处理救活条数": 计数.get("救活", 0),
        "两边都败": 计数.get("同败", 0),
        "择码后通过（原样∪修剪）": 计数.get("改坏", 0) + 计数.get("同对", 0) + 计数.get("救活", 0),
        "改坏明细": [{k: d[k] for k in ("序", "原样行数", "修剪行数", "修剪首错")} for d in 改坏],
        "救活明细": [{k: d[k] for k in ("序", "原样首错", "修剪行数")} for d in 救活],
        "耗时秒": round(time.time() - t0, 1),
    }
    os.makedirs(数据目录, exist_ok=True)
    出 = os.path.join(数据目录, "回放_择码_净损.json")
    with open(出, "w", encoding="utf-8") as f:
        json.dump({"结论": 结论, "明细": 明细}, f, ensure_ascii=False, indent=2)
    print("\n" + json.dumps(结论, ensure_ascii=False, indent=2))
    print("已写入 " + 出)
    return 0


if __name__ == "__main__":
    sys.exit(main())
