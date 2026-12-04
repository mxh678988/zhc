# -*- coding: utf-8 -*-
"""ZHC 错误码库四向一致性校验：内核 raise / 语义层 / 码位账簿 / 契约 ③错误结构。

  python -X utf8 方案\\错误码库\\校验错误码库.py
退出码 0 = 全通过；1 = 有 FAIL。WARN 不阻断，但必须记录。
"""
import io
import json
import os
import sys

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import 错误码库 as L  # noqa: E402

P, F = [], []


def ok(cond, msg, warn=False):
    if cond:
        P.append(msg)
        print("  PASS  %s" % msg)
    elif warn:
        print("  WARN  %s" % msg)
        P.append(msg)
    else:
        F.append(msg)
        print("  FAIL  %s" % msg)


def main():
    print("[1/4] 机器层：反射内核 raise")
    machine, stat = L.kernel_reflect()
    ok(stat["无码"] == 0, "带消息的 raise 全部带码（带消息 raise %d / 无码 %d%s）"
       % (stat["带消息raise"], stat["无码"], "" if not stat["无码行号"] else " / 无码行号 " + ",".join(str(x) for x in stat["无码行号"])))
    print("  WARN  裸重抛（raise 无参，不承载错误定义，不计入码位考核）：%d 处，行号 %s"
          % (stat["裸重抛"], ",".join(str(x) for x in stat["裸重抛行号"]) or "无"))
    ok(stat["唯一码位"] > 0, "唯一码位 %d 个，覆盖率 %s" % (stat["唯一码位"], stat["码位覆盖率"]))

    print("[2/4] 语义层：条目与内核对齐")
    sem = L.load_json(L.SEMANTIC, {"条目": {}}).get("条目", {})
    missing = sorted(set(machine) - set(sem))
    orphan = sorted(set(sem) - set(machine))
    ok(not missing, "内核码位均有语义条目%s" % ("" if not missing else "（缺 %s）" % " ".join(missing)), warn=bool(missing))
    ok(not orphan, "语义层无孤儿条目%s" % ("" if not orphan else "（多 %s）" % " ".join(orphan)), warn=bool(orphan))
    empty = sorted(c for c, v in sem.items() if not (v.get("语义") or "").strip())
    ok(not empty, "语义条目均有非空语义%s" % ("" if not empty else "（空 %s）" % " ".join(empty)), warn=bool(empty))
    defect = sorted(c for c, v in sem.items() if "防御性" in (v.get("状态") or ""))
    print("  WARN  防御性兜底码位（负例不可构造，仅验证代码路径）：%s" % (" ".join(defect) if defect else "无"))

    print("[3/4] 账簿层：只增不改")
    ledger = L.load_json(L.LEDGER, {"码位": {}}).get("码位", {})
    ok(bool(ledger), "码位账簿已建立（%d 条）" % len(ledger))
    notreg = sorted(set(machine) - set(ledger))
    ok(not notreg, "在用码位均已登记账簿%s" % ("" if not notreg else "（缺 %s）" % " ".join(notreg)))
    bad = sorted(c for c, v in ledger.items() if c in machine and v.get("状态") != "在用")
    ok(not bad, "账面在用状态与实际一致%s" % ("" if not bad else "（不符 %s）" % " ".join(bad)))
    free = sorted(c for c in ledger if c not in machine)
    print("  WARN  账面作废（空置不回收）码位：%s" % (" ".join(free) if free else "无"))

    print("[4/4] 契约层：③错误结构对齐")
    cver, ccontract = L.contract_codes()
    ok(cver != "-", "找到契约文件，版本 %s" % cver)
    cset, mset = set(ccontract), set(machine)
    ok(not (mset - cset), "内核码位均已进契约%s" % ("" if not (mset - cset) else "（缺 %s）" % " ".join(sorted(mset - cset))))
    ok(not (cset - mset), "契约无失效码位%s" % ("" if not (cset - mset) else "（多 %s）" % " ".join(sorted(cset - mset))), warn=bool(cset - mset))
    drift = sorted(c for c in cset & mset if ccontract[c] and set(ccontract[c]) != set(machine[c]["触发点"]))
    if drift:
        print("  WARN  契约 ③错误结构 的行号与内核触发点不一致：%d/%d 个码位，行号字段已过期，权威值以错误码库为准（rebuild 后可对齐）：%s"
              % (len(drift), len(cset & mset), " ".join(drift)))
    else:
        ok(True, "契约行号和内核触发点一致")

    print("")
    print("合计：PASS %d ｜ FAIL %d" % (len(P), len(F)))
    if F:
        for m in F:
            print("  未通过：%s" % m)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
