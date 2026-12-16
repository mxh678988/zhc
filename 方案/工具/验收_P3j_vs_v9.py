# -*- coding: utf-8 -*-
"""P3 零亏损验收（口径 P3-ACCEPT-1.1，判据数值与 1.0 完全相同）

判据（三条同时成立才算零亏损，缺一条即 ROLLBACK 待归因）：
1. 病灶归零：「多余结束」类 E301/E206 与「漏括号」类 E204/E201 在候选版本明细中计数为 0；
2. 正向增益：候选版本一次通过率 > 基线版本；
3. 退化受控：基线通过而候选不通过的条目 <= 3。

1.1 变更（相对 1.0）：
- 版本号参数化，不再硬编码 v10：--base / --cand 缺省为 sft_v9 / sft_v10（与 1.0 行为一致）；
- 输出命名跟随版本：验收_sft_<cand>_vs_sft_<base>.json / .md；
- 内部变量名「格零码」正名为「病灶码」（错字订正，判据数值不变）。

用法:
  python 验收_P3j_vs_v9.py
  python 验收_P3j_vs_v9.py --base sft_v9 --cand sft_v11
  python 验收_P3j_vs_v9.py --cand sft_v11 --out-dir D:\\DevEnv\\zhc\\方案\\训练产物
"""
import io
import json
import os
import argparse

ZHC = r"D:\DevEnv\zhc"
BASE = os.path.join(ZHC, "方案", "基线数据")
OUTD = os.path.join(ZHC, "方案", "训练产物")
口径 = "P3-ACCEPT-1.1"
病灶码 = ["E301", "E206", "E204", "E201"]


def 读(tag):
    p = os.path.join(BASE, "基线_L1_%s.json" % tag)
    if not os.path.isfile(p):
        raise SystemExit("缺少基线 %s" % p)
    return json.load(io.open(p, encoding="utf-8"))


def 明细图(d):
    return {r["i"]: r for r in d.get("明细", [])}


def 主(argv=None):
    ap = argparse.ArgumentParser(description="P3 零亏损验收（%s）" % 口径)
    ap.add_argument("--base", default="sft_v9", help="基线版本标签，如 sft_v9")
    ap.add_argument("--cand", default="sft_v10", help="候选版本标签，如 sft_v10 / sft_v11")
    ap.add_argument("--out-dir", default=OUTD, help="报告输出目录，缺省 方案\\训练产物")
    a = ap.parse_args(argv)

    基线 = 读(a.base)
    候选 = 读(a.cand)
    mb, mc = 明细图(基线), 明细图(候选)
    if not mb or not mc:
        raise SystemExit("基线或候选缺少「明细」字段，无法逐条比对")

    修复 = sorted(i for i in mb if not mb[i]["ok"] and mc.get(i, {}).get("ok"))
    退化 = sorted(i for i in mb if mb[i]["ok"] and not mc.get(i, {}).get("ok"))
    持续失败 = sorted(i for i in mb if not mb[i]["ok"] and not mc.get(i, {}).get("ok"))
    新增失败 = sorted(i for i in mc if not mc[i]["ok"] and i not in mb)

    率基, 率候 = 基线["一次通过率"], 候选["一次通过率"]
    净增益 = round(率候 - 率基, 1)

    残留 = {k: 候选.get("失败码", {}).get(k, 0) for k in 病灶码}
    病灶归零 = all(v == 0 for v in 残留.values())
    有增益 = 率候 > 率基
    退化受控 = len(退化) <= 3
    结论 = "PASS" if (病灶归零 and 有增益 and 退化受控) else "ROLLBACK"

    标基 = a.base.replace("sft_", "")
    标候 = a.cand.replace("sft_", "")
    报 = {
        "口径": 口径,
        标基: {"一次通过率": 率基, "通过": 基线["通过"], "总数": 基线["总数"]},
        标候: {"一次通过率": 率候, "通过": 候选["通过"], "总数": 候选["总数"]},
        "净增益": 净增益,
        "修复": 修复, "退化": 退化, "持续失败": 持续失败, "新增失败": 新增失败,
        "失败码_%s" % 标基: 基线.get("失败码", {}), "失败码_%s" % 标候: 候选.get("失败码", {}),
        "病灶残留": 残留,
        "分层_%s" % 标基: 基线.get("分层", {}), "分层_%s" % 标候: 候选.get("分层", {}),
        "分组_%s" % 标基: 基线.get("分组", {}), "分组_%s" % 标候: 候选.get("分组", {}),
        "判据": {"病灶归零": 病灶归零, "正向增益": 有增益, "退化受控": 退化受控},
        "结论": 结论,
    }
    os.makedirs(a.out_dir, exist_ok=True)
    名 = "验收_sft_%s_vs_sft_%s" % (标候, 标基)
    jp = os.path.join(a.out_dir, 名 + ".json")
    json.dump(报, io.open(jp, "w", encoding="utf-8", newline="\n"), ensure_ascii=False, indent=2)

    L = []
    L.append("# 零亏损验收：sft_%s vs sft_%s（%s）" % (标候, 标基, 口径))
    L.append("")
    L.append("| 项 | %s | %s | 变化 |" % (标基, 标候))
    L.append("|---|---|---|---|")
    L.append("| 一次通过率 | %.1f%% (%d/%d) | %.1f%% (%d/%d) | %+.1f |" % (
        率基, 基线["通过"], 基线["总数"], 率候, 候选["通过"], 候选["总数"], 净增益))
    for k in ["L1", "L2", "L3"]:
        L.append("| 分层 %s | %s | %s | - |" % (k, 基线.get("分层", {}).get(k), 候选.get("分层", {}).get(k)))
    L.append("")
    L.append("## 失败码对比")
    L.append("")
    L.append("| 失败码 | %s | %s |" % (标基, 标候))
    L.append("|---|---|---|")
    for k in sorted(set(基线.get("失败码", {})) | set(候选.get("失败码", {}))):
        L.append("| %s | %d | %d |" % (k, 基线["失败码"].get(k, 0), 候选["失败码"].get(k, 0)))
    L.append("")
    L.append("## 判据")
    L.append("")
    L.append("- 病灶归零（E301/E206/E204/E201）：%s，残留 %s" % ("成立" if 病灶归零 else "不成立", 残留))
    L.append("- 正向增益：%s，净增益 %+.1f" % ("成立" if 有增益 else "不成立", 净增益))
    L.append("- 退化受控（<=3）：%s，实际 %d" % ("成立" if 退化受控 else "不成立", len(退化)))
    L.append("")
    L.append("**结论：%s**" % 结论)
    L.append("")
    L.append("- 修复条目 %s" % 修复)
    L.append("- 退化条目 %s" % 退化)
    L.append("- 持续失败 %s" % 持续失败)
    L.append("- 新增失败 %s" % 新增失败)
    mp = os.path.join(a.out_dir, 名 + ".md")
    io.open(mp, "w", encoding="utf-8", newline="\n").write("\n".join(L) + "\n")

    print("%s %.1f%% -> %s %.1f%%（净增益 %+.1f）" % (标基, 率基, 标候, 率候, 净增益))
    print("病灶残留", 残留)
    print("修复 %d / 退化 %d / 持续失败 %d / 新增失败 %d" % (len(修复), len(退化), len(持续失败), len(新增失败)))
    print("结论", 结论)
    print("报告", jp)
    print("报告", mp)
    return 0


if __name__ == "__main__":
    raise SystemExit(主())
