#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""第 3 级门禁：LSP 诊断与命令行编译诊断逐条一致（同源不容许二次实现）。

判定口径（门禁原文：「LSP 诊断与命令行编译诊断逐条一致（同源不容许二次实现）」）：
    对每个样本，取两条独立通道的诊断结果逐条比对：
        A 通道（命令行）  python zhc.py --诊断 <file>   → 结构化 JSON（码/行/列/消息）
        B 通道（LSP）     zhc_lsp.py 经 stdio 的 textDocument/didOpen → publishDiagnostics
    比对维度（六项，全部必须相等，才记该样本「一致」）：
        1 有无诊断     A.ok == (B 诊断为空)
        2 诊断条数     均为 0 或 1
        3 错误码       A.码 == B.code
        4 行           A.行 == B.range.start.line + 1（A 侧未提供行列时记为「行列不可比」）
        5 列           A.列 == B.range.start.character + 1
        6 消息原文     A.消息 == B.message

另附接口面指纹（第 3 级冻结对象：LSP 协议面）：
    Diagnostic 必填字段集、补全项总数与 kind 分布、悬停返回结构、文档符号结构。
    L3-LSP-1.2 起另核「版本同步」：initialize 应答 serverInfo.version 必须等于扩展
    package.json 的 version（存在 .vsix 时还与根目录最大版本 vsix 版本相等），不符即 FAIL。

用法：
    python 门禁_L3_LSP一致.py                 # 全量样本 + 接口指纹，账本落门禁数据/门禁_L3_LSP一致_1.0.json
    python 门禁_L3_LSP一致.py --limit 20      # 每个样本目录最多取 20 条
    python 门禁_L3_LSP一致.py --仅接口         # 只采接口指纹
    python 门禁_L3_LSP一致.py --并行 8 --安静
"""

import argparse
import concurrent.futures
import hashlib
import json
import os
import re
import subprocess
import sys
import time

本处 = os.path.dirname(os.path.abspath(__file__))
根目录 = os.path.abspath(os.path.join(本处, "..", ".."))
门禁数据 = os.path.join(根目录, "方案", "门禁数据")
ZHCPY = os.path.join(根目录, "zhc.py")
LSP脚本 = os.path.join(根目录, "编辑器", "zhc-lsp", "zhc_lsp.py")
账本默认 = os.path.join(门禁数据, "门禁_L3_LSP一致_1.0.json")
扩展目录 = os.path.join(根目录, "编辑器", "zhc-vscode")
扩展清单 = os.path.join(扩展目录, "package.json")


# ---------------------------------------------------------------- LSP 传输

def 写包(流, 对象):
    体 = json.dumps(对象, ensure_ascii=False).encode("utf-8")
    流.write(b"Content-Length: %d\r\n\r\n" % len(体))
    流.write(体)
    流.flush()


def 读包(流):
    长度 = 0
    while True:
        行 = 流.readline()
        if not 行:
            return None
        if 行 in (b"\r\n", b"\n"):
            break
        if 行.lower().startswith(b"content-length:"):
            长度 = int(行.split(b":")[1].strip())
    体 = 流.read(长度)
    if not 体:
        return None
    try:
        return json.loads(体.decode("utf-8"))
    except Exception:
        return {}


class LSP客户端:
    def __init__(self, 编译器目录):
        self.进程 = subprocess.Popen(
            [sys.executable, "-X", "utf8", LSP脚本],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            cwd=编译器目录,
        )
        self.序号 = 0
        写包(self.进程.stdin, {"jsonrpc": "2.0", "id": self.取号(), "method": "initialize",
                             "params": {"processId": os.getpid(), "rootUri": None,
                                        "initializationOptions": {"zhcPath": 编译器目录},
                                        "capabilities": {}}})
        self.初始化 = self.等回复()

    def 取号(self):
        self.序号 += 1
        return self.序号

    def 等回复(self, 上限=200):
        for _ in range(上限):
            包 = 读包(self.进程.stdout)
            if 包 is None:
                return None
            if "id" in 包 and "method" not in 包:
                return 包
        return None

    def 请求(self, 方法, params, 上限=200):
        rid = self.取号()
        写包(self.进程.stdin, {"jsonrpc": "2.0", "id": rid, "method": 方法, "params": params})
        for _ in range(上限):
            包 = 读包(self.进程.stdout)
            if 包 is None:
                return None
            if 包.get("id") == rid and "method" not in 包:
                return 包
        return None

    def 打开并取诊断(self, uri, 文本, 上限=400):
        写包(self.进程.stdin, {"jsonrpc": "2.0", "method": "textDocument/didOpen",
                             "params": {"textDocument": {"uri": uri, "languageId": "zhc",
                                                         "version": 1, "text": 文本}}})
        诊断 = None
        for _ in range(上限):
            包 = 读包(self.进程.stdout)
            if 包 is None:
                return None
            if (包.get("method") == "textDocument/publishDiagnostics"
                    and (包.get("params") or {}).get("uri") == uri):
                诊断 = (包.get("params") or {}).get("diagnostics") or []
                # 诊断后可能紧跟 window/logMessage，继续读到本条即止
                return 诊断
        return None

    def 关闭(self):
        try:
            写包(self.进程.stdin, {"jsonrpc": "2.0", "id": self.取号(), "method": "shutdown", "params": {}})
            self.等回复(50)
            写包(self.进程.stdin, {"jsonrpc": "2.0", "method": "exit"})
        except Exception:
            pass
        try:
            self.进程.wait(timeout=5)
        except Exception:
            self.进程.kill()


# ---------------------------------------------------------------- 命令行通道

def 命令行诊断(路径):
    r = subprocess.run([sys.executable, "-X", "utf8", ZHCPY, "--诊断", 路径],
                       capture_output=True, text=True, encoding="utf-8", errors="replace",
                       cwd=根目录, timeout=120)
    尾 = [x for x in (r.stdout or "").strip().splitlines() if x.strip().startswith("{")]
    if not 尾:
        return {"ok": None, "异常": "命令行未输出 JSON 诊断", "rc": r.returncode,
                "stdout": (r.stdout or "")[-400:], "stderr": (r.stderr or "")[-400:]}
    try:
        return json.loads(尾[-1])
    except Exception as e:
        return {"ok": None, "异常": f"JSON 解析失败：{e}", "raw": 尾[-1][:400]}


# ---------------------------------------------------------------- 样本采集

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


# ---------------------------------------------------------------- 比对

def 比对(命令, 诊断):
    """六维度比对。行/列取 LSP 的 data 透传原值（LSP-1.1 起），range 只作展示位置单独校验。"""
    项 = {"有无诊断": None, "诊断条数": None, "错误码": None, "行": None, "列": None,
          "消息": None, "range合法": None}
    不可比 = []
    裁切 = False
    if 命令.get("ok") is None:
        项["有无诊断"] = False
        项.pop("range合法")
        return 项, ["命令行通道异常"], 裁切
    有诊断 = bool(诊断)
    项["有无诊断"] = (命令.get("ok") is False) == 有诊断
    项["诊断条数"] = len(诊断 or []) <= 1
    if not 有诊断:
        项.pop("range合法")
        return 项, 不可比, 裁切
    b = (诊断 or [{}])[0]
    数 = b.get("data") or {}
    裁切 = bool(数.get("裁切"))
    项["错误码"] = (命令.get("码") == b.get("code") == 数.get("码"))
    项["消息"] = (命令.get("消息") or "") == (b.get("message") or "")

    b行, b列 = 数.get("行"), 数.get("列")
    if not 数:  # 老版本 LSP 未带 data：退回 range 反推
        起点 = (b.get("range") or {}).get("start") or {}
        b行 = 起点.get("line", -99) + 1
        b列 = 起点.get("character", -99) + 1

    c行, c列 = 命令.get("行"), 命令.get("列")
    # 命令行用 0 / None 表示「行列不适用」，此时该项不参与比对，如实计入「不可比」
    if c行 in (None, 0):
        不可比.append("行")
    else:
        项["行"] = (b行 is not None) and int(c行) == int(b行)
    if c列 in (None, 0):
        不可比.append("列")
    else:
        项["列"] = (b列 is not None) and int(c列) == int(b列)

    起 = (b.get("range") or {}).get("start") or {}
    止 = (b.get("range") or {}).get("end") or {}
    项["range合法"] = (int(起.get("line", -1)) == int(止.get("line", -2))
                   and 0 <= int(起.get("character", -1)) <= int(止.get("character", -1)))
    return 项, 不可比, 裁切
    return 项, 不可比


# ---------------------------------------------------------------- 接口指纹

def 指纹(客户端, 样本文本, 样本uri):
    """采集第 3 级冻结对象（Diagnostic 字段集 / 补全项结构 / 悬停结构 / 符号结构）。"""
    客 = 客户端
    补 = 客.请求("textDocument/completion", {"textDocument": {"uri": 样本uri},
                                            "position": {"line": 0, "character": 0}})
    补项 = ((补 or {}).get("result") or {}).get("items") or []
    kinds = {}
    for x in 补项:
        kinds[str(x.get("kind"))] = kinds.get(str(x.get("kind")), 0) + 1
    标签 = sorted(str(x.get("label")) for x in 补项)

    悬停样本 = {}
    for 词 in ("输出", "整数", "如果"):
        行号 = None
        for i, 行 in enumerate(样本文本.splitlines()):
            c = 行.find(词)
            if c >= 0:
                行号 = (i, c + 1)
                break
        if 行号 is None:
            悬停样本[词] = {"结果": "样本内未出现"}
            continue
        回 = 客.请求("textDocument/hover", {"textDocument": {"uri": 样本uri},
                                          "position": {"line": 行号[0], "character": 行号[1]}})
        值 = ((回 or {}).get("result") or {})
        悬停样本[词] = {"有内容": bool(值), "contents键": sorted((值.get("contents") or {}).keys())}

    符 = 客.请求("textDocument/documentSymbol", {"textDocument": {"uri": 样本uri}})
    符项 = (符 or {}).get("result") or []

    回 = {"补全项总数": len(补项), "补全 kind 分布": kinds,
          "补全标签指纹": hashlib.sha256("\n".join(标签).encode("utf-8")).hexdigest()[:16],
          "悬停结构": 悬停样本,
          "符号条数": len(符项),
          "符号条目键": sorted(符项[0].keys()) if 符项 else [],
          "初始化能力": sorted(((客户端.初始化 or {}).get("result") or {}).get("capabilities", {}).keys())}
    return 回


# ---------------------------------------------------------------- 版本同步核验

def 版本同步(客户端):
    """核验 initialize 应答 serverInfo.version 与扩展 package.json 版本一致（方案 C 门禁兜底）。

    引入缘由：0.2.3 / 0.2.4 / 0.2.5 三版中 serverInfo.version 固化为 0.2.2 而无人发现，
    因旧门禁只核诊断面、不核协议面展示版本。此核验把「脱节」变成 FAIL，不再静默存活。
    规则：serverInfo.version 必须等于 编辑器/zhc-vscode/package.json 的 version；
          若扩展根目录存在 .vsix，则其中版本号最大者的版本也必须等于该值。
    """
    应答 = (客户端.初始化 or {}).get("result") or {}
    服务信息 = 应答.get("serverInfo") or {}
    服务版本 = 服务信息.get("version")

    清单版本 = None
    if os.path.isfile(扩展清单):
        try:
            with open(扩展清单, encoding="utf-8") as f:
                清单版本 = json.load(f).get("version")
        except Exception:
            清单版本 = None

    vsix版本 = None
    vsix件 = None
    if os.path.isdir(扩展目录):
        件们 = [n for n in os.listdir(扩展目录) if n.lower().endswith(".vsix")]

        def 取号(n):
            m = re.search(r"(\d+)\.(\d+)\.(\d+)", n)
            return tuple(int(x) for x in m.groups()) if m else (0, 0, 0)

        if 件们:
            vsix件 = max(件们, key=取号)
            m = re.search(r"(\d+\.\d+\.\d+)", vsix件)
            vsix版本 = m.group(1) if m else None

    一致 = bool(服务版本) and 服务版本 == 清单版本 and (vsix版本 is None or vsix版本 == 清单版本)
    return {
        "serverInfo.name": 服务信息.get("name"),
        "serverInfo.version": 服务版本,
        "package.json.version": 清单版本,
        "根目录最大版本vsix": vsix件,
        "vsix.version": vsix版本,
        "一致": 一致,
    }


# ---------------------------------------------------------------- 主流程

def 主():
    ap = argparse.ArgumentParser(description="第 3 级门禁：LSP 与命令行诊断逐条一致")
    ap.add_argument("--limit", type=int, default=None, help="每个样本目录最多取 N 条")
    ap.add_argument("--并行", type=int, default=8, help="命令行通道并发数（默认 8）")
    ap.add_argument("--仅接口", action="store_true", help="只采接口面指纹")
    ap.add_argument("--出", default=账本默认, help="账本输出路径")
    ap.add_argument("--安静", action="store_true")
    args = ap.parse_args()
    说 = (lambda *a: None) if args.安静 else print

    if not os.path.isfile(ZHCPY) or not os.path.isfile(LSP脚本):
        说("缺文件：zhc.py 或 zhc_lsp.py 不存在")
        return 2

    样本 = [] if args.仅接口 else 采集样本(args.limit)
    说(f"样本 {len(样本)} 条，编译器 {根目录}")

    t0 = time.time()
    命令账 = {}
    if 样本:
        def 做(项):
            return 项, 命令行诊断(项[2])
        with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, args.并行)) as ex:
            for 完成数, (键, 结果) in enumerate(ex.map(做, 样本), 1):
                命令账[键] = 结果
                if 完成数 % 200 == 0:
                    说(f"  命令行通道 {完成数}/{len(样本)}")
    说(f"命令行通道完成，用时 {time.time() - t0:.1f}s")

    客 = LSP客户端(根目录)
    明细 = []
    统计 = {"一致": 0, "不一致": 0}
    维度不符 = {"有无诊断": 0, "诊断条数": 0, "错误码": 0, "行": 0, "列": 0, "消息": 0, "range合法": 0}
    不可比 = {"行": 0, "列": 0}
    裁切数 = 0
    码分布 = {}
    for k, (子, 文件, 路径) in enumerate(样本):
        文本 = open(路径, encoding="utf-8-sig").read()
        uri = "file:///zhc-l3/%s/%s" % (子, 文件)
        诊断 = 客.打开并取诊断(uri, 文本)
        命令 = 命令账.get((子, 文件, 路径)) or {}
        项, 不, 裁 = 比对(命令, 诊断)
        if 裁:
            裁切数 += 1
        for x in 不:
            if x in 不可比:
                不可比[x] += 1
        坏 = [名 for 名, 值 in 项.items() if 值 is False]
        for 名 in 坏:
            维度不符[名] += 1
        键码 = 命令.get("码") or "OK"
        码分布[键码] = 码分布.get(键码, 0) + 1
        if 坏:
            统计["不一致"] += 1
            if len(明细) < 30:
                明细.append({"样本": f"{子}/{文件}", "不符维度": 坏,
                             "命令": 命令, "LSP": 诊断, "不可比": 不, "range裁切": 裁})
        else:
            统计["一致"] += 1

    # 接口面指纹：取一条语法通过的样本作载体
    载体 = None
    for 子, 文件, 路径 in 样本:
        if (命令账.get((子, 文件, 路径)) or {}).get("ok") is True:
            载体 = (子, 文件, 路径)
            break
    指纹账 = None
    if 载体:
        文本 = open(载体[2], encoding="utf-8-sig").read()
        uri = "file:///zhc-l3/fp/%s" % 载体[1]
        客.打开并取诊断(uri, 文本)
        指纹账 = 指纹(客, 文本, uri)
        指纹账["载体样本"] = f"{载体[0]}/{载体[1]}"
    版本账 = 版本同步(客)
    客.关闭()

    账本 = {
        "门禁": "第 3 级 · LSP 诊断与命令行编译诊断逐条一致",
        "口径版本": "L3-LSP-1.2",
        "口径": "A 通道 = zhc.py --诊断 子进程；B 通道 = zhc_lsp.py stdio publishDiagnostics；"
                "七维度（有无诊断/条数/码/行/列/消息/range合法）全等记一致；"
                "行/列取 LSP 诊断 data 的透传原值，命令行以 0/None 表示不适用时计入不可比",
        "样本目录数": len(set(x[0] for x in 样本)),
        "判定": 统计,
        "维度不符计数": 维度不符,
        "行列不可比计数": 不可比,
        "命令侧错误码分布": dict(sorted(码分布.items(), key=lambda kv: -kv[1])),
        "range裁切条数": 裁切数,
        "不一致明细": 明细,
        "接口面指纹": 指纹账,
        "版本同步": 版本账,
        "耗时秒": round(time.time() - t0, 1),
        "结论": "PASS" if (统计["不一致"] == 0 and 版本账["一致"]) else "FAIL",
    }
    os.makedirs(os.path.dirname(args.出), exist_ok=True)
    with open(args.出, "w", encoding="utf-8") as f:
        json.dump(账本, f, ensure_ascii=False, indent=1)

    说("")
    说(f"结论 {账本['结论']}｜一致 {统计['一致']}／不一致 {统计['不一致']}／共 {len(样本)}")
    说(f"维度不符：{维度不符}")
    说(f"行列不可比：{不可比}｜range 裁切条数：{裁切数}")
    _指 = 指纹账 or {}
    说(f"接口指纹：补全 {_指.get('补全项总数')} 项，kind {_指.get('补全 kind 分布')}")
    说(f"版本同步：serverInfo {版本账['serverInfo.version']} / package.json {版本账['package.json.version']} "
      f"/ vsix {版本账['vsix.version']} → {'一致' if 版本账['一致'] else '不一致 FAIL'}")
    说(f"账本 → {args.出}（{账本['耗时秒']}s）")
    for d in 明细[:10]:
        说(f"  不符 {d['样本']} {d['不符维度']}")
    return 0 if 账本["结论"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(主())
