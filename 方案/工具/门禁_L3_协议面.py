#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""第 3 级门禁：LSP 协议面结构校验（冻结对象 = Diagnostic 字段集 / 补全项结构 / 悬停返回结构）。

与「门禁_L3_LSP一致.py」分工：
    那个验「诊断内容与命令行逐条一致」（语义面）；
    本脚本验「协议返回结构是否锁定」（结构面）——冻结后任何字段增删改都必须走受控演进。

四个面各按固定判据逐条核验，任一违规即 FAIL：
    A Diagnostic   必填键 range/severity/source/message/data；可选 code；data 七键固定；
                   severity 恒 1；source 恒 "zhc"；range 同行且 start<=end；code 存在 ⇔ data.码 非空
    B Completion   顶层 {isIncomplete, items}；item 必含 label/kind，键集不得出白名单；kind 值域固定
    C Hover        null 或 {contents:{kind,value}}；kind ∈ {markdown, plaintext}
    D DocumentSymbol item 必含 name/kind，键集不得出白名单；kind 值域固定

用法：
    python 门禁_L3_协议面.py                  # 全量样本，账本落门禁数据/门禁_L3_协议面_1.0.json
    python 门禁_L3_协议面.py --limit 3        # 每目录最多 3 条（冒烟）
    python 门禁_L3_协议面.py --悬停上限 5      # 每条样本最多探测 5 个悬停位置
"""

import argparse
import hashlib
import importlib.util
import json
import os
import re
import sys
import time
import collections

本处 = os.path.dirname(os.path.abspath(__file__))
根目录 = os.path.abspath(os.path.join(本处, "..", ".."))
门禁数据 = os.path.join(根目录, "方案", "门禁数据")
LSP脚本 = os.path.join(根目录, "编辑器", "zhc-lsp", "zhc_lsp.py")
账本默认 = os.path.join(门禁数据, "门禁_L3_协议面_1.0.json")
口径版本 = "L3-PROTO-1.0"

# ---------------------------------------------------------------- 结构判据（冻结基线）

诊断必填 = {"range", "severity", "source", "message", "data"}
诊断可选 = {"code", "tags", "relatedInformation", "codeDescription"}
诊断数据键 = {"码", "行", "列", "期望", "实际", "类别", "裁切"}

补全顶层必填 = {"isIncomplete", "items"}
补全项必填 = {"label", "kind"}
补全项白名单 = 补全项必填 | {"detail", "documentation", "insertText", "insertTextFormat",
                          "sortText", "filterText", "textEdit", "data", "deprecated", "preselect"}
补全kind值域 = {3, 6, 12, 14, 25}

悬停kind值域 = {"markdown", "plaintext"}

符号必填 = {"name", "kind"}
符号白名单 = 符号必填 | {"range", "selectionRange", "location", "detail", "children", "containerName", "tags"}
符号kind值域 = {12, 13}

词模式 = re.compile(r"[\u4e00-\u9fa5A-Za-z_][\u4e00-\u9fa5A-Za-z0-9_]*")


def 载入一致模块():
    p = os.path.join(本处, "门禁_L3_LSP一致.py")
    规 = importlib.util.spec_from_file_location("门禁L3一致", p)
    m = importlib.util.module_from_spec(规)
    规.loader.exec_module(m)
    return m


def 采集样本(每目录上限=None):
    组 = []
    for 子 in sorted(os.listdir(门禁数据)):
        d = os.path.join(门禁数据, 子)
        if not os.path.isdir(d) or not 子.startswith("样本_"):
            continue
        文件 = sorted(f for f in os.listdir(d) if f.endswith(".zc"))
        if 每目录上限:
            文件 = 文件[:每目录上限]
        for f in 文件:
            组.append((子, f, os.path.join(d, f)))
    return 组


def 键签名(d, 必填, 白名单):
    """返回 (缺键集, 越界键集)；d 非 dict 时返回 ('非对象', ...) 哨兵。"""
    if not isinstance(d, dict):
        return {"非对象"}, set()
    return 必填 - set(d), set(d) - 白名单


def 位置表(文本, 上限):
    """取文档内可悬停的词位置（去重，按出现顺序）。"""
    出, 见 = [], set()
    for 号, 行 in enumerate(文本.splitlines()):
        for m in 词模式.finditer(行):
            词 = m.group(0)
            if 词 in 见:
                continue
            见.add(词)
            出.append((号, m.start(), 词))
            if len(出) >= 上限:
                return 出
    return 出


def 校验一条(客户, 子, 名, 路径, 悬停上限):
    文本 = open(路径, encoding="utf-8-sig", errors="replace").read()
    uri = "file:///" + os.path.abspath(路径).replace("\\", "/")
    违 = []
    面 = {"诊断": [], "补全": None, "悬停": [], "符号": None}

    诊断 = 客户.打开并取诊断(uri, 文本) or []
    面["诊断"] = 诊断

    for 序, d in enumerate(诊断):
        缺, 越 = 键签名(d, 诊断必填, 诊断必填 | 诊断可选)
        if 缺 or 越:
            违.append(f"{子}/{名} 诊断#{序} 键异常 缺={sorted(缺)} 越界={sorted(越)}")
            continue
        if d.get("severity") != 1:
            违.append(f"{子}/{名} 诊断#{序} severity={d.get('severity')} 非 1")
        if d.get("source") != "zhc":
            违.append(f"{子}/{名} 诊断#{序} source={d.get('source')!r} 非 'zhc'")
        if not isinstance(d.get("message"), str) or not d["message"]:
            违.append(f"{子}/{名} 诊断#{序} message 非非空字符串")
        数 = d.get("data")
        缺, 越 = 键签名(数, 诊断数据键, 诊断数据键)
        if 缺 or 越:
            违.append(f"{子}/{名} 诊断#{序} data 键异常 缺={sorted(缺)} 越界={sorted(越)}")
        else:
            码 = 数.get("码")
            if ("code" in d) != bool(码):
                违.append(f"{子}/{名} 诊断#{序} code 与 data.码 不一致（code={d.get('code')!r} data.码={码!r}）")
            if not isinstance(数.get("裁切"), bool):
                违.append(f"{子}/{名} 诊断#{序} data.裁切 非布尔")
        r = d.get("range") or {}
        s, e = r.get("start") or {}, r.get("end") or {}
        for 端, 对 in (("start", s), ("end", e)):
            if not isinstance(对.get("line"), int) or not isinstance(对.get("character"), int):
                违.append(f"{子}/{名} 诊断#{序} range.{端} 非整数坐标")
        if isinstance(s.get("line"), int) and isinstance(e.get("line"), int):
            if s["line"] != e["line"]:
                违.append(f"{子}/{名} 诊断#{序} range 跨行 {s['line']}..{e['line']}")
            elif isinstance(s.get("character"), int) and isinstance(e.get("character"), int):
                if s["character"] > e["character"]:
                    违.append(f"{子}/{名} 诊断#{序} range start>end")

    补 = 客户.请求("textDocument/completion", {"textDocument": {"uri": uri}, "position": {"line": 0, "character": 0}})
    结果 = (补 or {}).get("result")
    面["补全"] = 结果
    缺, 越 = 键签名(结果, 补全顶层必填, 补全顶层必填)
    if 缺 or 越:
        违.append(f"{子}/{名} 补全顶层键异常 缺={sorted(缺)} 越界={sorted(越)}")
    elif 结果.get("isIncomplete") is not False:
        违.append(f"{子}/{名} 补全 isIncomplete={结果.get('isIncomplete')!r} 非 False")
    for 序, 项 in enumerate((结果 or {}).get("items") or []):
        缺, 越 = 键签名(项, 补全项必填, 补全项白名单)
        if 缺 or 越:
            违.append(f"{子}/{名} 补全项#{序} 键异常 缺={sorted(缺)} 越界={sorted(越)}")
            continue
        if 项.get("kind") not in 补全kind值域:
            违.append(f"{子}/{名} 补全项#{序} kind={项.get('kind')!r} 出值域")
        if not isinstance(项.get("label"), str) or not 项["label"]:
            违.append(f"{子}/{名} 补全项#{序} label 非非空字符串")
        if "detail" in 项 and not isinstance(项["detail"], str):
            违.append(f"{子}/{名} 补全项#{序} detail 非字符串")

    for 号, 列, 词 in 位置表(文本, 悬停上限):
        悬 = 客户.请求("textDocument/hover", {"textDocument": {"uri": uri},
                                              "position": {"line": 号, "character": 列}})
        r = (悬 or {}).get("result")
        面["悬停"].append({"词": 词, "有结果": r is not None,
                          "kind": ((r or {}).get("contents") or {}).get("kind") if isinstance(r, dict) else None})
        if r is None:
            continue
        缺, 越 = 键签名(r, {"contents"}, {"contents", "range"})
        if 缺 or 越:
            违.append(f"{子}/{名} 悬停[{词}] 键异常 缺={sorted(缺)} 越界={sorted(越)}")
            continue
        内 = r.get("contents")
        缺, 越 = 键签名(内, {"kind", "value"}, {"kind", "value"})
        if 缺 or 越:
            违.append(f"{子}/{名} 悬停[{词}] contents 键异常 缺={sorted(缺)} 越界={sorted(越)}")
            continue
        if 内.get("kind") not in 悬停kind值域:
            违.append(f"{子}/{名} 悬停[{词}] kind={内.get('kind')!r} 出值域")
        if not isinstance(内.get("value"), str) or not 内["value"]:
            违.append(f"{子}/{名} 悬停[{词}] value 非非空字符串")

    符 = 客户.请求("textDocument/documentSymbol", {"textDocument": {"uri": uri}})
    面["符号"] = (符 or {}).get("result")
    if not isinstance(面["符号"], list):
        违.append(f"{子}/{名} 文档符号返回非数组")
    else:
        for 序, 项 in enumerate(面["符号"]):
            缺, 越 = 键签名(项, 符号必填, 符号白名单)
            if 缺 or 越:
                违.append(f"{子}/{名} 符号#{序} 键异常 缺={sorted(缺)} 越界={sorted(越)}")
                continue
            if 项.get("kind") not in 符号kind值域:
                违.append(f"{子}/{名} 符号#{序} kind={项.get('kind')!r} 出值域")

    客户.发通知("textDocument/didClose", {"textDocument": {"uri": uri}})
    return 违, 面


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--悬停上限", type=int, default=3)
    ap.add_argument("--出", default=账本默认)
    ap.add_argument("--安静", action="store_true")
    参 = ap.parse_args()

    一致 = 载入一致模块()
    一致.LSP客户端.发通知 = lambda self, 方法, params: 一致.写包(
        self.进程.stdin, {"jsonrpc": "2.0", "method": 方法, "params": params})

    客户 = 一致.LSP客户端(根目录)
    if not 客户.初始化:
        print("LSP 初始化失败", file=sys.stderr)
        return 2

    样本 = 采集样本(参.limit)
    起 = time.time()
    全部违, 统计 = [], {
        "样本数": len(样本),
        "诊断条数": 0,
        "补全项总数": 0,
        "补全kind分布": collections.Counter(),
        "补全label集": set(),
        "悬停探测": 0,
        "悬停命中": 0,
        "悬停kind分布": collections.Counter(),
        "符号总数": 0,
        "符号kind分布": collections.Counter(),
        "诊断键签名": collections.Counter(),
        "data键签名": collections.Counter(),
    }

    for 号, (子, 名, 路径) in enumerate(样本, 1):
        违, 面 = 校验一条(客户, 子, 名, 路径, 参.悬停上限)
        全部违 += 违
        for d in 面["诊断"]:
            统计["诊断条数"] += 1
            统计["诊断键签名"][tuple(sorted(d.keys()))] += 1
            统计["data键签名"][tuple(sorted((d.get("data") or {}).keys()))] += 1
        for 项 in ((面["补全"] or {}).get("items") or []):
            统计["补全项总数"] += 1
            统计["补全kind分布"][项.get("kind")] += 1
            统计["补全label集"].add(项.get("label"))
        for h in 面["悬停"]:
            统计["悬停探测"] += 1
            if h["有结果"]:
                统计["悬停命中"] += 1
                if h["kind"]:
                    统计["悬停kind分布"][h["kind"]] += 1
        for 项 in (面["符号"] or []):
            统计["符号总数"] += 1
            统计["符号kind分布"][项.get("kind")] += 1
        if not 参.安静 and 号 % 200 == 0:
            print(f"  …{号}/{len(样本)}  违规累计 {len(全部违)}  用时 {time.time()-起:.0f}s", flush=True)

    客户.进程.terminate()
    耗 = round(time.time() - 起, 1)

    for k in ("补全kind分布", "悬停kind分布", "符号kind分布"):
        统计[k] = {str(a): b for a, b in sorted(统计[k].items(), key=lambda x: str(x[0]))}
    for k in ("诊断键签名", "data键签名"):
        统计[k] = {"|".join(a): b for a, b in 统计[k].items()}
    标签全集 = sorted(x for x in 统计.pop("补全label集") if x)
    统计["补全label集大小"] = len(标签全集)
    统计["补全label集SHA256"] = hashlib.sha256("\n".join(标签全集).encode("utf-8")).hexdigest()
    统计["诊断键签名种类"] = len(统计["诊断键签名"])
    统计["data键签名种类"] = len(统计["data键签名"])
    统计["悬停命中率"] = round(统计["悬停命中"] / 统计["悬停探测"], 4) if 统计["悬停探测"] else None

    判 = "PASS" if not 全部违 else "FAIL"
    账 = {
        "口径版本": 口径版本,
        "时刻": time.strftime("%Y-%m-%d %H:%M:%S"),
        "判定": 判,
        "耗时秒": 耗,
        "样本数": len(样本),
        "悬停上限": 参.悬停上限,
        "结构判据": {
            "诊断必填": sorted(诊断必填), "诊断可选": sorted(诊断可选),
            "诊断data键": sorted(诊断数据键),
            "补全顶层必填": sorted(补全顶层必填), "补全项必填": sorted(补全项必填),
            "补全项白名单": sorted(补全项白名单), "补全kind值域": sorted(补全kind值域),
            "悬停kind值域": sorted(悬停kind值域),
            "符号必填": sorted(符号必填), "符号白名单": sorted(符号白名单), "符号kind值域": sorted(符号kind值域),
        },
        "观测": 统计,
        "违规数": len(全部违),
        "违规": 全部违[:200],
        "LSP脚本": LSP脚本,
        "LSP脚本SHA256": hashlib.sha256(open(LSP脚本, "rb").read()).hexdigest(),
    }
    with open(参.出, "w", encoding="utf-8") as f:
        json.dump(账, f, ensure_ascii=False, indent=1)

    print(f"\n协议面校验 · {口径版本}")
    print("=" * 92)
    print(f"样本 {len(样本)}｜诊断 {统计['诊断条数']} 条（键签名 {统计['诊断键签名种类']} 种、data 键签名 {统计['data键签名种类']} 种）")
    print(f"补全 {统计['补全项总数']} 项｜label 去重 {统计['补全label集大小']}｜kind {统计['补全kind分布']}")
    print(f"悬停探测 {统计['悬停探测']}｜命中 {统计['悬停命中']}（{统计['悬停命中率']}）｜kind {统计['悬停kind分布']}")
    print(f"文档符号 {统计['符号总数']}｜kind {统计['符号kind分布']}")
    print(f"耗时 {耗}s")
    print("=" * 92)
    print(f"违规 {len(全部违)} → 判定 **{判}**")
    for v in 全部违[:10]:
        print("  ·", v)
    print(f"账本：{参.出}")
    return 0 if 判 == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
