# -*- coding: utf-8 -*-
"""P3j 零亏损验收：sft_v10 vs sft_v9（口径 P3-ACCEPT-1.0）

判据（三条同时成立才算 P3j 零亏损，缺一条即 ROLLBACK 待归因）：
1. 病灶归零：「多余结束」类 E301/E206 与「漏括号」类 E204/E201 在 v10 明细中计数为 0；
2. 正向增益：一次通过率 v10 > v9；
3. 退化受控：v9 通过而 v10 不通过的条目 ≤ 3。

输入: 方案\\基线数据\\基线_L1_sft_v9.json / 基线_L1_sft_v10.json
输出: 方案\\训练产物\\验收_P3j_vs_v9.json / 验收_P3j_vs_v9.md
"""
import io
import json
import os
import collections

ZHC = r"D:\DevEnv\zhc"
BASE = os.path.join(ZHC, "方案", "基线数据")
OUTD = os.path.join(ZHC, "方案", "训练产物")
格零码 = ["E301", "E206", "E204", "E201"]


def 读(tag):
    p = os.path.join(BASE, "基线_L1_%s.json" % tag)
    if not os.path.isfile(p):
        raise SystemExit("缺少基线 %s" % p)
    return json.load(io.open(p, encoding="utf-8"))


def 明细图(d):
    return {r["i"]: r for r in d.get("明细", [])}


def 主():
    v9 = 读("sft_v9")
    v10 = 读("sft_v10")
    m9, m10 = 明细图(v9), 明细图(v10)

    修复 = sorted(i for i in m9 if not m9[i]["ok"] and m10.get(i, {}).get("ok"))
    退化 = sorted(i for i in m9 if m9[i]["ok"] and not m10.get(i, {}).get("ok"))
    持续失败 = sorted(i for i in m9 if not m9[i]["ok"] and not m10.get(i, {}).get("ok"))
    新增失败 = sorted(i for i in m10 if not m10[i]["ok"] and i not in m9)

    率9, 率10 = v9["一次通过率"], v10["一次通过率"]
    净增益 = round(率10 - 率9, 1)

    残留 = {k: v10.get("失败码", {}).get(k, 0) for k in 格零码}
    病灶归零 = all(v == 0 for v in 残留.values())
    有增益 = 率10 > 率9
    退化受控 = len(退化) <= 3
    结论 = "PASS" if (病灶归零 and 有增益 and 退化受控) else "ROLLBACK"

    报 = {
        "口径": "P3-ACCEPT-1.0",
        "v9": {"一次通过率": 率9, "通过": v9["通过"], "总数": v9["总数"]},
        "v10": {"一次通过率": 率10, "通过": v10["通过"], "总数": v10["总数"]},
        "净增益": 净增益,
        "修复": 修复, "退化": 退化, "持续失败": 持续失败, "新增失败": 新增失败,
        "失败码_v9": v9.get("失败码", {}), "失败码_v10": v10.get("失败码", {}),
        "病灶残留": 残留,
        "分层_v9": v9.get("分层", {}), "分层_v10": v10.get("分层", {}),
        "分组_v9": v9.get("分组", {}), "分组_v10": v10.get("分组", {}),
        "判据": {"病灶归零": 病灶归零, "正向增益": 有增益, "退化受控": 退化受控},
        "结论": 结论,
    }
    os.makedirs(OUTD, exist_ok=True)
    jp = os.path.join(OUTD, "验收_P3j_vs_v9.json")
    json.dump(报, io.open(jp, "w", encoding="utf-8", newline="\n"), ensure_ascii=False, indent=2)

    L = []
    L.append("# P3j 零亏损验收：sft_v10 vs sft_v9")
    L.append("")
    L.append("| 项 | v9 | v10 | 变化 |")
    L.append("|---|---|---|---|")
    L.append("| 一次通过率 | %.1f%% (%d/%d) | %.1f%% (%d/%d) | %+.1f |" % (
        率9, v9["通过"], v9["总数"], 率10, v10["通过"], v10["总数"], 净增益))
    for k in ["L1", "L2", "L3"]:
        L.append("| 分层 %s | %s | %s | - |" % (k, v9.get("分层", {}).get(k), v10.get("分层", {}).get(k)))
    L.append("")
    L.append("## 失败码对比")
    L.append("")
    L.append("| 失败码 | v9 | v10 |")
    L.append("|---|---|---|")
    for k in sorted(set(v9.get("失败码", {})) | set(v10.get("失败码", {}))):
        L.append("| %s | %d | %d |" % (k, v9["失败码"].get(k, 0), v10["失败码"].get(k, 0)))
    L.append("")
    L.append("## 判据")
    L.append("")
    L.append("- 病灶归零（E301/E206/E204/E201）：%s，残留 %s" % ("成立" if 病灶归零 else "不成立", 残留))
    L.append("- 正向增益：%s，净增益 %+.1f" % ("成立" if 有增益 else "不成立", 净增益))
    L.append("- 退化受控（≤3）：%s，实际 %d" % ("成立" if 退化受控 else "不成立", len(退化)))
    L.append("")
    L.append("**结论：%s**" % 结论)
    L.append("")
    L.append("- 修复条目 %s" % 修复)
    L.append("- 退化条目 %s" % 退化)
    L.append("- 持续失败 %s" % 持续失败)
    L.append("- 新增失败 %s" % 新增失败)
    mp = os.path.join(OUTD, "验收_P3j_vs_v9.md")
    io.open(mp, "w", encoding="utf-8", newline="\n").write("\n".join(L) + "\n")

    print("v9 %.1f%% -> v10 %.1f%%（净增益 %+.1f）" % (率9, 率10, 净增益))
    print("病灶残留", 残留)
    print("修复 %d / 退化 %d / 持续失败 %d / 新增失败 %d" % (len(修复), len(退化), len(持续失败), len(新增失败)))
    print("结论", 结论)
    print("报告", jp)
    print("报告", mp)
    return 0


if __name__ == "__main__":
    raise SystemExit(主())
