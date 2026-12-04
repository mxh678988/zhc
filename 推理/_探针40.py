# -*- coding: utf-8 -*-
"""TYR-1.40 真机探针：每次调用 = 一个真实新进程，只做一件事后打印 JSON。

半开 M/N 与硬同步代价都是「跨进程才看得出真假」的东西——同一进程里内存变量怎么都对，
一换进程就没接上，等于白记。所以这里把每个动作拆成一个独立进程，
由父脚本（真机验证_半开代价.py）串起来看盘上到底留了什么。

用法：
    python _探针40.py <台账路径> <动作> [半开需成] [冷却秒] [硬同步:1/0]
动作：
    砸   连续落盘 3 次（路径若被目录占着，必失）
    成   落盘 1 次
    看   不写盘，只报状态
"""
from __future__ import annotations

import json
import os
import sys
from typing import Any, Dict, List

本目录 = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, 本目录)
import 太易推理 as 太易  # noqa: E402


def main(argv: List[str]) -> int:
    if len(argv) < 2:
        print(json.dumps({"错": "参数不足"}, ensure_ascii=False))
        return 2
    路径, 动作 = argv[0], argv[1]
    需成 = int(argv[2]) if len(argv) > 2 else None
    冷却 = float(argv[3]) if len(argv) > 3 else 0.5
    硬同步 = (argv[4] == "1") if len(argv) > 4 else False

    台 = 太易.体质台账(路径, 半开需成=需成, 断路冷却秒=冷却, 硬同步=硬同步,
                       验签=False)
    落: Any = None
    if 动作 == "砸":
        落 = [台._落盘() for _ in range(3)]
    elif 动作 in ("成", "败"):
        落 = 台._落盘()
    elif 动作 != "看":
        print(json.dumps({"错": f"未知动作 {动作}"}, ensure_ascii=False))
        return 2

    状: Dict[str, Any] = 台.状态说明()
    出 = {
        "动作": 动作, "落盘": 落,
        "半开需成": 状.get("半开需成"), "半开已成": 状.get("半开已成"),
        "断路半开进度": 状.get("断路半开进度"), "断路闭": 状.get("断路闭"),
        "断路试": 状.get("断路试"), "断路跳": 状.get("断路跳"),
        "台账断路": 状.get("台账断路"), "断路倍": 台.断路倍,
        "断路至": 台.断路至, "落盘连败": 台.落盘连败,
        "硬同步计次": 状.get("硬同步计次"),
        "硬同步均毫秒": 状.get("硬同步均毫秒"),
        "硬同步代价": 状.get("硬同步代价"),
        "落盘次数": 台.落盘次数, "落盘健康": 状.get("落盘健康"),
    }
    print(json.dumps(出, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
