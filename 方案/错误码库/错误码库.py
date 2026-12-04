# -*- coding: utf-8 -*-
"""ZHC 编译错误码积累库：机器层自动反射 + 语义层人工维护 + 账簿只增不改。

开发期集中调用：
  python -X utf8 方案\\错误码库\\错误码库.py 重建
  python -X utf8 方案\\错误码库\\错误码库.py 查 E303
  python -X utf8 方案\\错误码库\\错误码库.py 查消息 "<报错原文>"
  python -X utf8 方案\\错误码库\\错误码库.py 申请 E3
  python -X utf8 方案\\错误码库\\错误码库.py 统计
"""
import ast
import datetime
import hashlib
import io
import json
import os
import re
import sys

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
KERNEL = os.path.join(ROOT, "zhc.py")
SEMANTIC = os.path.join(HERE, "语义层.json")
LEDGER = os.path.join(HERE, "码位账簿.json")
LIB_JSON = os.path.join(HERE, "错误码全库.json")
LIB_MD = os.path.join(HERE, "错误码库.md")
LIB_VERSION = "1.0"
SEG = {"E0": "词法", "E1": "词法", "E2": "语法", "E3": "语义与类型", "E4": "构建与运行", "E9": "构建与运行"}


def seg_of(code):
    return SEG.get(code[:2], "未分配")


def cat(code):
    return code[1] if len(code) > 1 else ""


def kernel_reflect(path=None):
    path = path or KERNEL
    tree = ast.parse(io.open(path, encoding="utf-8").read())
    out, raises, coded, bare, nocode = {}, 0, 0, 0, 0
    bare_lines, nocode_lines = [], []
    for n in ast.walk(tree):
        if not isinstance(n, ast.Raise):
            continue
        if n.exc is None:          # 裸 raise：原样重抛，不承载错误定义，不计入码位考核
            bare += 1
            bare_lines.append(n.lineno)
            continue
        raises += 1
        msg = None
        if isinstance(n.exc, ast.Call) and n.exc.args:
            a = n.exc.args[0]
            if isinstance(a, ast.Constant) and isinstance(a.value, str):
                msg = a.value
            elif isinstance(a, ast.JoinedStr):
                msg = "".join(v.value if isinstance(v, ast.Constant) else "{}" for v in a.values)
        m = re.search(r"\[(E\d{3})\]", msg) if msg else None
        if not m:
            nocode += 1
            nocode_lines.append(n.lineno)
            continue
        coded += 1
        code = m.group(1)
        it = out.setdefault(code, {"触发点": [], "消息模板": []})
        it["触发点"].append(n.lineno)
        body = re.sub(r"\s+", " ", msg.replace(m.group(0), "")).strip()
        if body not in it["消息模板"]:
            it["消息模板"].append(body)
    for v in out.values():
        v["触发点"] = sorted(set(v["触发点"]))
    stat = {
        "raise总数": raises + bare,
        "带消息raise": raises,
        "裸重抛": bare,
        "裸重抛行号": sorted(bare_lines),
        "带码": coded,
        "无码": nocode,
        "无码行号": sorted(nocode_lines),
        "唯一码位": len(out),
        "码位覆盖率": ("%.1f%%" % (100.0 * coded / raises)) if raises else "-",
    }
    return out, stat


def kernel_fp(path=None):
    path = path or KERNEL
    raw = io.open(path, "rb").read()
    return {"文件": os.path.basename(path), "字节": len(raw), "SHA256": hashlib.sha256(raw).hexdigest()}


def load_json(p, default):
    if not os.path.exists(p):
        return default
    return json.load(io.open(p, encoding="utf-8"))


def contract_codes():
    d = os.path.join(ROOT, "方案")
    cands = [f for f in os.listdir(d) if re.fullmatch(r"契约_[\d.]+\.json", f)]
    if not cands:
        return "-", {}
    cands.sort(key=lambda f: [int(x) for x in re.findall(r"\d+", f)])
    ver = re.findall(r"[\d.]+", cands[-1])[0].strip(".")
    es = json.load(io.open(os.path.join(d, cands[-1]), encoding="utf-8")).get("③错误结构", {})
    got = {}
    for code, v in (es.get("已落地码位") or {}).items():
        got[code] = sorted(set(v.get("全部行号") or ([v["行号"]] if v.get("行号") else [])))
    return ver, got


def sync_ledger(codes):
    b = load_json(LEDGER, {"说明": "码位一经分配永不复用，作废不回收，只增不改", "库版本": LIB_VERSION, "码位": {}})
    new = [c for c in sorted(codes) if c not in b["码位"]]
    for c in new:
        b["码位"][c] = {"段位": seg_of(c), "首次登记": LIB_VERSION, "状态": "在用"}
    for c, v in b["码位"].items():
        if c in codes and v.get("状态") != "在用":
            v["状态"] = "在用"
        elif c not in codes and v.get("状态") == "在用":
            v["状态"] = "作废"
            v["作废原因"] = "内核已无该码位触发点"
    json.dump(b, io.open(LEDGER, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return b, new


def build():
    machine, stat = kernel_reflect()
    sem = load_json(SEMANTIC, {"条目": {}}).get("条目", {})
    cver, ccontract = contract_codes()
    ledger, new = sync_ledger(set(machine))
    entries = []
    for code in sorted(set(machine) | set(ccontract) | set(sem)):
        m, s = machine.get(code, {}), sem.get(code, {})
        ct = ccontract.get(code, [])
        trig = m.get("触发点", [])
        entries.append({
            "码位": code,
            "段位": seg_of(code),
            "状态": s.get("状态") or ("未登记语义" if code in machine else "仅契约登记"),
            "语义": s.get("语义", ""),
            "修复建议": s.get("修复建议", ""),
            "触发点行号": trig,
            "触发点数": len(trig),
            "消息模板": m.get("消息模板", []),
            "契约已登记": code in ccontract,
            "契约行号": ct,
            "行号漂移": bool(ct and trig and set(ct) != set(trig)),
            "负例": s.get("负例", ""),
            "账簿状态": ledger["码位"].get(code, {}).get("状态", "未登记"),
        })
    drift = [e["码位"] for e in entries if e["行号漂移"]]
    lib = {
        "库名": "ZHC 编译错误码积累库",
        "库版本": LIB_VERSION,
        "契约版本": cver,
        "生成时刻": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "内核": kernel_fp(),
        "口径": stat,
        "码段分配": {"E0xx / E1xxx": "词法", "E2xxx": "语法", "E3xxx": "语义与类型", "E4xxx": "构建与运行", "E9xx": "构建与运行（工具链兜底）"},
        "集中调用约定": {
            "重建": "python -X utf8 方案/错误码库/错误码库.py 重建",
            "按码查": "python -X utf8 方案/错误码库/错误码库.py 查 E303",
            "报错反查": "python -X utf8 方案/错误码库/错误码库.py 查消息 \"<报错原文>\"",
            "申请码位": "python -X utf8 方案/错误码库/错误码库.py 申请 E3",
            "校验": "python -X utf8 方案/错误码库/校验错误码库.py",
            "规则": [
                "码位一经分配永不复用，空置位不回收",
                "同语义的多个触发点共用同一码位",
                "新增码位一律落在既有码段内，不新开段",
                "改错误路径文案后必须重建并校验通过，否则不得发版",
            ],
        },
        "分组统计": {},
        "契约行号对账": {
            "权威来源": "错误码库（内核反射结果），契约 ③错误结构 的行号字段视为历史快照",
            "漂移码位数": len(drift),
            "一致率": ("%.1f%%" % (100.0 * (len(entries) - len(drift)) / len(entries))) if entries else "-",
            "漂移码位": drift,
        },
        "条目": entries,
    }
    for e in entries:
        g = lib["分组统计"].setdefault(e["段位"], {"码位数": 0, "触发点": 0})
        g["码位数"] += 1
        g["触发点"] += e["触发点数"]
    json.dump(lib, io.open(LIB_JSON, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    render_md(lib)
    print("库已重建：%s（%d 条，新增账簿登记 %d 条）" % (LIB_JSON, len(entries), len(new)))
    print("口径：raise %d（带消息 %d / 裸重抛 %d）/ 带码 %d / 无码 %d / 唯一码位 %d / 覆盖率 %s"
          % (stat["raise总数"], stat["带消息raise"], stat["裸重抛"], stat["带码"], stat["无码"], stat["唯一码位"], stat["码位覆盖率"]))


def render_md(lib):
    L = ["# ZHC 编译错误码积累库 %s" % lib["库版本"], ""]
    L.append("> 自动生成，勿手改。数据源：`zhc.py` 的 raise（机器层）+ `语义层.json`（人工层）+ `码位账簿.json`（只增不改）。")
    L.append("> 契约版本 %s ｜ 内核 %s %d B ｜ %s" % (lib["契约版本"], lib["内核"]["文件"], lib["内核"]["字节"], lib["生成时刻"]))
    L.append("")
    st = lib["口径"]
    L.append("## 一、口径")
    L.append("")
    L.append("| raise 总数 | 带消息 raise | 裸重抛 | 带码 | 无码 | 唯一码位 | 码位覆盖率 |")
    L.append("|---|---|---|---|---|---|---|")
    L.append("| %d | %d | %d | %d | %d | %d | %s |" % (
        st["raise总数"], st["带消息raise"], st["裸重抛"], st["带码"], st["无码"], st["唯一码位"], st["码位覆盖率"]))
    L.append("")
    L.append("> 裸重抛（`raise` 无参）原样上抛、不承载新错误定义，不计入码位考核；行号 %s。"
             % (",".join(str(x) for x in st["裸重抛行号"]) or "无"))
    L.append("")
    L.append("## 二、码段分布")
    L.append("")
    L.append("| 段位 | 码位数 | 触发点数 |")
    L.append("|---|---|---|")
    for k in sorted(lib["分组统计"]):
        g = lib["分组统计"][k]
        L.append("| %s | %d | %d |" % (k, g["码位数"], g["触发点"]))
    L.append("")
    L.append("## 三、契约行号对账")
    L.append("")
    dz = lib.get("契约行号对账", {})
    L.append("- 权威来源：%s" % dz.get("权威来源", "—"))
    L.append("- 与契约 %s 行号一致的码位：%s（漂移 %d 个%s）" % (
        lib["契约版本"], dz.get("一致率", "—"), dz.get("漂移码位数", 0),
        "）：" + " ".join(dz.get("漂移码位", [])) if dz.get("漂移码位数") else "）"))
    L.append("")
    L.append("## 四、条目")
    L.append("")
    L.append("| 码位 | 段位 | 语义 | 触发点 | 修复建议 | 状态 |")
    L.append("|---|---|---|---|---|---|")
    for e in lib["条目"]:
        L.append("| `%s` | %s | %s | %s | %s | %s |" % (
            e["码位"], e["段位"], e["语义"] or "—",
            ",".join(str(x) for x in e["触发点行号"]) or "—",
            (e["修复建议"] or "—").replace("|", "/"),
            e["状态"]))
    L.append("")
    io.open(LIB_MD, "w", encoding="utf-8").write("\n".join(L))


def lib_or_build():
    if not os.path.exists(LIB_JSON):
        build()
    return load_json(LIB_JSON, {})


def cmd_find(code):
    lib = lib_or_build()
    hit = [e for e in lib["条目"] if e["码位"] == code.upper()]
    if not hit:
        print("未登记码位：%s" % code)
        return 1
    e = hit[0]
    print("码位 %s ｜ 段位 %s ｜ 状态 %s ｜ 账簿 %s" % (e["码位"], e["段位"], e["状态"], e["账簿状态"]))
    print("语义：%s" % (e["语义"] or "—"))
    print("修复建议：%s" % (e["修复建议"] or "—"))
    print("触发点行号：%s" % (",".join(str(x) for x in e["触发点行号"]) or "—"))
    for t in e["消息模板"]:
        print("  消息：%s" % t)
    print("契约：%s（行号 %s）｜ 行号漂移：%s" % (
        "已登记" if e["契约已登记"] else "未登记",
        ",".join(str(x) for x in e["契约行号"]) or "—",
        "是" if e["行号漂移"] else "否"))
    if e["负例"]:
        print("负例：%s" % e["负例"])
    return 0


def cmd_find_msg(text):
    """报错原文反查：关键词命中 + 字符相似度双通道，兼顾文案改过、只记得大意的情况。"""
    import difflib
    lib = lib_or_build()
    norm = re.sub(r"\[E\d{3}\]", "", re.sub(r"\s+", " ", text)).strip()
    if not norm:
        print("请提供报错原文片段。")
        return 2
    keys = [k for k in re.split(r"[^\u4e00-\u9fa5A-Za-z0-9_]+", norm) if len(k) >= 2]
    scored = []
    for e in lib["条目"]:
        for t in (e["消息模板"] or [""]):
            base = re.sub(r"\s+", " ", re.sub(r"\{[^}]*\}", "", t)).strip()
            hit = sum(1 for k in keys if k in base)
            ratio = difflib.SequenceMatcher(None, norm, base).ratio() if base else 0.0
            score = hit * 2 + ratio
            if score >= 0.9:
                scored.append((score, e, t, hit, ratio))
        sem = (e["语义"] or "") + " " + (e["修复建议"] or "")
        hit = sum(1 for k in keys if k in sem)
        if hit:
            scored.append((hit * 1.2, e, "（语义匹配）" + (e["语义"] or ""), hit, 0.0))
    if not scored:
        print("未匹配到任何码位。可尝试更短的片段，或直接用 查 <码位>。")
        return 1
    seen, out = set(), []
    scored.sort(key=lambda x: -x[0])
    for s, e, t, hit, ratio in scored:
        if e["码位"] in seen:
            continue
        seen.add(e["码位"])
        out.append((s, e, t, hit, ratio))
        if len(out) >= 5:
            break
    for s, e, t, hit, ratio in out:
        print("命中 %.2f（关键词 %d / 相似度 %.2f）→ %s [%s] %s" % (s, hit, ratio, e["码位"], e["段位"], t))
        if e["修复建议"]:
            print("    修复建议：%s" % e["修复建议"])
    return 0


def cmd_apply(prefix):
    """码位格式固定为 E<段位数字><两位序号>（共 4 字符），段位数字 ∈ 0/1/2/3/4/9。"""
    prefix = prefix.upper()
    seg = prefix[1] if len(prefix) >= 2 and prefix[0] == "E" else ""
    if seg not in "012349":
        print("段位前缀须形如 E0 / E1 / E2 / E3 / E4 / E9（段位数字取 0/1/2/3/4/9）。")
        return 1
    lib = lib_or_build()
    used = set(e["码位"] for e in lib["条目"])
    ledger = load_json(LEDGER, {"码位": {}})
    used |= set(ledger.get("码位", {}).keys())
    label = {"0": "词法", "1": "词法", "2": "语法", "3": "语义与类型", "4": "构建与运行", "9": "构建与运行"}[seg]
    if len(prefix) == 4:                       # 已给出完整码位，只做占用判断
        if prefix in used:
            print("%s 已被占用（账簿只增不改，不得复用），请改用 申请 E%s 取下一个空闲位。" % (prefix, seg))
            return 1
        print("%s 空闲可用。" % prefix)
        return 0
    cand = ["E%s%02d" % (seg, i) for i in range(1, 100) if "E%s%02d" % (seg, i) not in used]
    if not cand:
        print("段位 E%s（%s）两位序号已用尽，禁止新开段位，请复核语义复用。" % (seg, label))
        return 1
    print("段位 E%s（%s）可用码位（前 8 个）：%s" % (seg, label, " ".join(cand[:8])))
    print("分配后必须：① 在 zhc.py 的 raise 文案加 [%s]；② 在 语义层.json 补语义与修复建议；③ 重建 + 校验通过后再发版。" % cand[0])
    return 0


def cmd_stat():
    lib = lib_or_build()
    st = lib["口径"]
    print("库版本 %s ｜ 契约 %s ｜ 生成于 %s" % (lib["库版本"], lib["契约版本"], lib["生成时刻"]))
    print("raise %d（带消息 %d / 裸重抛 %d）｜ 带码 %d ｜ 无码 %d ｜ 唯一码位 %d ｜ 覆盖率 %s"
          % (st["raise总数"], st["带消息raise"], st["裸重抛"], st["带码"], st["无码"], st["唯一码位"], st["码位覆盖率"]))
    if st.get("裸重抛行号"):
        print("  裸重抛行号：%s" % ",".join(str(x) for x in st["裸重抛行号"]))
    if st.get("无码行号"):
        print("  无码行号（须修）：%s" % ",".join(str(x) for x in st["无码行号"]))
    for k in sorted(lib["分组统计"]):
        g = lib["分组统计"][k]
        print("  %s：码位 %d ｜ 触发点 %d" % (k, g["码位数"], g["触发点"]))
    for tag, key in (("未登记语义", "状态"), ("仅契约登记", "状态"), ("防御性兜底", "状态")):
        codes = [e["码位"] for e in lib["条目"] if e[key] == tag]
        if codes:
            print("  %s：%s" % (tag, " ".join(codes)))
    drift = [e["码位"] for e in lib["条目"] if e["行号漂移"]]
    print("  行号漂移：%s" % (" ".join(drift) if drift else "无"))
    return 0


USAGE = __doc__


def main(argv):
    if len(argv) < 2:
        print(USAGE)
        return 2
    c = argv[1]
    if c in ("重建", "build"):
        build()
        return 0
    if c in ("查", "find"):
        return cmd_find(argv[2]) if len(argv) > 2 else (print(USAGE) or 2)
    if c in ("查消息", "findmsg"):
        return cmd_find_msg(argv[2]) if len(argv) > 2 else (print(USAGE) or 2)
    if c in ("申请", "apply"):
        return cmd_apply(argv[2]) if len(argv) > 2 else (print(USAGE) or 2)
    if c in ("统计", "stat"):
        return cmd_stat()
    print(USAGE)
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
