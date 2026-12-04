# -*- coding: utf-8 -*-
"""TYR-1.41/1.42 探针：起一个真进程只做一件事，把结果压成一行 JSON 打给父进程。

用法：python _探针41.py <账路径> <动作> <验签0|1> [域 后端 次数]

动作：
  记    —— 往指定域—后端记 N 次（真落盘），报落盘次数与样本总数
  记多  —— 卦/甲、卦/乙、坎/甲 三对各记 3 次（造一份「多对样本」的账，供截断测试）
  态    —— 只读：把载入说明、样本数、回捞档与回捞说明打出来

为什么用子进程：回捞是「载入时」发生的事，同进程里构造台账拿到的是内存态；
只有真起一个进程读同一份文件，才能证明跨进程也救得回来（这才是断电后的真实场景）。
"""
from __future__ import annotations

import json
import os
import sys

本目录 = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, 本目录)
import 太易推理 as 太易  # noqa: E402

# TYR-1.42：加「回捞次数」与「运行载入」——回捞次数是这一版才随账走的量，
# 探针不带上它，真机就只能验到「样本救回来」，验不到「计数接上」。
# TYR-1.43：再加「回捞样本」与「回捞白名单衡」——救回的量、白名单还灵不灵，都得看得见。
# 这份清单本身也是个手抄件：状态说明加键时它不跟着加，真机就验不到新键（1.43 头一次跑就
# 撞上了：状态说明有、探针不带，真机白等一场）。故新键一律同步到这里。
要看的键 = ("载入", "运行载入", "累计样本", "坏档回捞", "回捞说明", "回捞次数",
            "回捞样本", "回捞白名单衡",
            "载损备份", "冻结落盘", "落盘连败", "落盘次数", "台账文件")


def main() -> int:
    if len(sys.argv) < 4:
        print(json.dumps({"错": "参数不足"}, ensure_ascii=False))
        return 2
    路径, 动作 = sys.argv[1], sys.argv[2]
    验签 = sys.argv[3] == "1"
    出 = {"动作": 动作, "验签": 验签}

    try:
        台 = 太易.体质台账(路径, 验签=验签)
        if 动作 == "记":
            域, 后, 次 = sys.argv[4], sys.argv[5], int(sys.argv[6])
            for i in range(次):
                台.记(域, 后, i % 2 == 0, 0.01 * (i + 1))
        elif 动作 == "记多":
            for 域, 后 in (("卦", "甲"), ("卦", "乙"), ("坎", "甲")):
                for _ in range(3):
                    台.记(域, 后, True, 0.02)
        状 = 台.状态说明()
        出["状态"] = {k: 状.get(k) for k in 要看的键}
        出["好"] = True
    except Exception as 错:  # noqa: BLE001
        出["好"] = False
        出["错"] = f"{type(错).__name__}: {错}"

    print(json.dumps(出, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
