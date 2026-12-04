# -*- coding: utf-8 -*-
"""刷新契约 ③错误结构 的行号与消息模板字段（最小改动版 1.0）。

背景：契约 1.8 冻结于基线 2.2，之后内核进入实现修订（无返回值函数表达式用法
被拦为 E307 等），raise 触发点行号整体漂移、E012/E205 文案精修。契约 ③错误结构
的「已落地码位」「实际消息清单」两字段属快照，需按内核当前状态重新对账。

严格边界（本脚本只做这三件事）：
  1) 重算 ③错误结构.已落地码位（按错误码排序，行号/全部行号取自内核 raise 触发点）
  2) 重算 ③错误结构.实际消息清单（按行号升序，模板取源码 raise 首参原文）
  3) 其余字段逐字节保持不动（不做整体重排、不动 md 人读版）
  4) 确有实质变化时，契约内部修订号 +0.1、生成时刻刷新（无变化则幂等不动）

用法：python -X utf8 方案\工具\刷新契约错误结构行号_1.0.py [--dry] [--推进版本]
"""
import io
import json
import time
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
KERNEL = os.path.join(ROOT, "zhc.py")
CONTRACT = os.path.join(ROOT, "方案", "契约_1.8.json")

STR_RE = re.compile(
    r'(?:[frbFRB]{0,2})("""[\s\S]*?"""|\'\'\'[\s\S]*?\'\'\'|"(?:[^"\\]|\\.)*"|\'(?:[^\'\\]|\\.)*\')'
)
RAISE_RE = re.compile(r'\braise\s+[A-Za-z_][\w.]*\s*\(')


def _skip_string(text, i):
    """i 指向引号起始，返回字符串结束后的下标（不处理 f-string 内嵌表达式，够用）。"""
    q = text[i]
    triple = text.startswith(q * 3, i)
    delim = q * 3 if triple else q
    i += len(delim)
    while i < len(text):
        if text[i] == "\\":
            i += 2
            continue
        if text.startswith(delim, i):
            return i + len(delim)
        i += 1
    return len(text)


def _skip_comment(text, i):
    while i < len(text) and text[i] != "\n":
        i += 1
    return i


def raise_blocks(text, line_of):
    """扫描所有 raise 调用，返回 [(起始行号, 块文本)]。"""
    out = []
    for m in RAISE_RE.finditer(text):
        start = text.rfind("(", m.start(), m.end())
        i = start + 1
        depth = 1
        while i < len(text) and depth:
            c = text[i]
            if c in "\"'":
                i = _skip_string(text, i)
                continue
            if c == "#":
                i = _skip_comment(text, i)
                continue
            if c == "(":
                depth += 1
            elif c == ")":
                depth -= 1
                if depth == 0:
                    break
            i += 1
        out.append((line_of(start), text[m.start():i + 1]))
    return out


def next_rev(cur):
    """契约内部修订号 +0.1（形如 2.5 → 2.6）；非数字则原样返回。"""
    try:
        return "%.1f" % (float(str(cur)) + 0.1)
    except (TypeError, ValueError):
        return cur


def first_arg(blk):
    """取 raise 调用首参原文；相邻字符串字面量（隐式拼接）一并取上，与源码逐字对齐。"""
    pos = blk.find("(") + 1
    parts = []
    while pos < len(blk):
        m = STR_RE.match(blk, pos)
        if not m:
            blank = re.match(r"\s*", blk[pos:])
            nxt = pos + blank.end()
            m2 = STR_RE.match(blk, nxt)
            if not m2:
                break
            m = m2
        parts.append(m.group(0))
        pos = m.end()
    return " ".join(parts)


def main():
    dry = "--dry" in sys.argv
    src = io.open(KERNEL, encoding="utf-8").read()
    starts = [0]
    for ln in src.splitlines(keepends=True):
        starts.append(starts[-1] + len(ln))

    def line_of(idx):
        lo, hi = 0, len(starts) - 1
        while lo < hi:
            mid = (lo + hi + 1) // 2
            if starts[mid] <= idx:
                lo = mid
            else:
                hi = mid - 1
        return lo + 1

    blocks = raise_blocks(src, line_of)
    news = {}          # 码 -> [ {行号, 模板, 含行号, 含列号, 含期望实际} ]
    for ln, blk in blocks:
        m = re.search(r'码\s*=\s*"([^"]+)"', blk)
        if not m:
            continue
        code = m.group(1)
        tpl = first_arg(blk)
        news.setdefault(code, []).append({
            "行号": ln,
            "模板": tpl,
            "含行号": bool(re.search(r'(?<![\w])行\s*=', blk)),
            "含列号": bool(re.search(r'(?<![\w])列\s*=', blk)),
            "含期望实际": ("期望=" in blk and "实际=" in blk),
        })

    raw_c = io.open(CONTRACT, encoding="utf-8", newline="").read()
    doc = json.loads(raw_c)
    es = doc["③错误结构"]
    old_codes = es.get("已落地码位", {})
    old_list = es.get("实际消息清单", [])

    new_codes = {}
    for code in sorted(news):
        rows = sorted(r["行号"] for r in news[code])
        new_codes[code] = {"行号": rows[0], "全部行号": rows}

    def _norm(s):
        return re.sub(r"\s+", " ", (s or "").replace("\\\n", "")).strip()

    old_pool = {}
    for it in old_list:
        old_pool.setdefault(it["码"], []).append(dict(it))

    new_list = []
    for code in sorted(news):
        for r in sorted(news[code], key=lambda x: x["行号"]):
            item = {
                "行号": r["行号"],
                "码": code,
                "模板": r["模板"],
                "含行号": r["含行号"],
                "含列号": r["含列号"],
                "含期望实际": r["含期望实际"],
                "类别": "源码",
            }
            # 归一化后模板一致 → 沿用旧快照原文与字段布尔值，避免制造无意义差异
            for o in old_pool.get(code, []):
                if o.get("_used"):
                    continue
                if _norm(o.get("模板")) == _norm(r["模板"]):
                    o["_used"] = True
                    item["模板"] = o.get("模板")
                    for k in ("含行号", "含列号", "含期望实际", "类别"):
                        if k in o:
                            item[k] = o[k]
                    break
            new_list.append(item)
    new_list.sort(key=lambda x: x["行号"])

    # ---- 差异统计 ----
    moved = []
    for code, v in new_codes.items():
        o = old_codes.get(code)
        if o and o.get("全部行号") != v["全部行号"]:
            moved.append((code, o.get("全部行号"), v["全部行号"]))
    added = [c for c in new_codes if c not in old_codes]
    gone = [c for c in old_codes if c not in new_codes]
    tpl_changed = []
    old_by_code = {}
    for it in old_list:
        old_by_code.setdefault(it["码"], []).append(it)
    for code, v in new_codes.items():
        olds = sorted(old_by_code.get(code, []), key=lambda x: x["行号"])
        news_rows = sorted(news[code], key=lambda x: x["行号"])
        if len(olds) == len(news_rows):
            for a, b in zip(olds, news_rows):
                if _norm(a.get("模板")) != _norm(b["模板"]):
                    tpl_changed.append(code)
                    break

    print("内核 raise 块：%d 处｜带码码位：%d 个" % (len(blocks), len(new_codes)))
    print("行号变动码位：%d 个｜新增码位：%s｜消失码位：%s"
          % (len(moved), ",".join(added) or "无", ",".join(gone) or "无"))
    print("模板变动码位：%s" % (",".join(sorted(set(tpl_changed))) or "无"))
    print("清单条数：旧 %d → 新 %d" % (len(old_list), len(new_list)))

    # ---- 幂等闸门：内容无实质变化则不推进修订号、不写盘 ----
    changed = bool(moved or added or gone or tpl_changed or new_list != old_list)
    if "--推进版本" in sys.argv:
        changed = True
    if not changed:
        print("无实质变化：未推进修订号、未写盘（幂等）")
        return 0
    doc["契约版本"] = next_rev(doc.get("契约版本"))
    doc["生成时刻"] = time.strftime("%Y-%m-%d %H:%M:%S")
    print("契约内部修订：→ %s（生成时刻 %s）" % (doc["契约版本"], doc["生成时刻"]))

    es["已落地码位"] = new_codes
    es["实际消息清单"] = new_list
    out = json.dumps(doc, indent=1, ensure_ascii=False)
    if dry:
        print("[dry] 未写盘")
        return 0
    io.open(CONTRACT, "w", encoding="utf-8", newline="").write(out)
    print("已写回：%s（%d B）" % (CONTRACT, os.path.getsize(CONTRACT)))

    # ---- 自证：除这两个字段外全文一致 ----
    chk = json.loads(io.open(CONTRACT, encoding="utf-8").read())
    a = json.loads(raw_c)
    a["③错误结构"].pop("已落地码位", None)
    a["③错误结构"].pop("实际消息清单", None)
    a.pop("契约版本", None)
    a.pop("生成时刻", None)
    b = chk
    b["③错误结构"].pop("已落地码位", None)
    b["③错误结构"].pop("实际消息清单", None)
    b.pop("契约版本", None)
    b.pop("生成时刻", None)
    print("[自证] 除 ③错误结构 两字段与修订元信息外，全文零差异：%s" % (a == b))
    return 0


if __name__ == "__main__":
    sys.exit(main())
