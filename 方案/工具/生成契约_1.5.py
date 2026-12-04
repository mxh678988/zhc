# -*- coding: utf-8 -*-
"""生成契约 1.5（只增不改）：以 1.4 为底，本轮为「编译器对外文案补齐第二目标」的等义修订，
CLI 参数集合、关键字、内置函数、类型关键字、错误码、桥方法、智能体协议面、wasm32-wasip1 语义面
全部零变更，仅刷新来源指纹与版本号。

本轮实际改动（两处纯文案，均在 zhc.py 内）：
  1. 模块 docstring 首行：`（面向 x86-64 原生可执行文件）`
     → `（双目标：x86-64 原生可执行文件 / wasm32-wasip1 静态 .wasm）`
  2. argparse 描述：`zhc 纯中文编程语言编译器（x86-64）`
     → `zhc 纯中文编程语言编译器（x86-64 / wasm32-wasip1）`
历史落差：第二目标 wasm32-wasip1 自 1.3 起已落地（CLI `--target` 与门禁 4.3），但对外文案始终只写
x86-64，本版补齐文案，不动实现。

硬约束（脚本自带断言，违反即失败退出，不产出文件）：
  1. 1.4 中每一个既有键、既有语义条目的值在 1.5 中必须逐字节相等（不删、不改、不重排）；
  2. 1.5 不允许新增任何语义条目（本轮无新增能力，文案修订不得改变契约面）；
  3. 版本号 契约族 1.4 -> 1.5、内部修订号 2.0 -> 2.1，来源指纹按当前 zhc.py 重算；
  4. 线上编译器文案必须已含第二目标表述，避免「契约写了、产物没写」的反向失真。

跑法：python 生成契约_1.5.py
产物：方案/契约_1.5.json（仅供核对，入台账前需配冻结快照）
"""
import copy
import hashlib
import io
import json
import os
import re
import time

根 = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
底件 = os.path.join(根, "方案", "契约_1.4.json")
编译器件 = os.path.join(根, "zhc.py")
产出 = os.path.join(根, "方案", "契约_1.5.json")

源 = io.open(编译器件, encoding="utf-8").read()
_指纹 = hashlib.sha256(源.encode("utf-8")).hexdigest()
_字节数 = len(源.encode("utf-8"))
_行数 = len(源.splitlines())

旧 = json.loads(io.open(底件, encoding="utf-8").read())
新 = copy.deepcopy(旧)

# ── 反射：本轮文案修订已落地 ────────────────────────────────────
assert "wasm32-wasip1 静态 .wasm" in 源, "模块 docstring 未补第二目标表述"
assert re.search(r'description="zhc 纯中文编程语言编译器（x86-64 / wasm32-wasip1）"', 源), \
    "argparse 描述未补第二目标表述"
assert "--target" in 源 and "wasm32-wasi" in 源, "第二目标 CLI 面缺失，越界改动"
# 命名面维持 1.4 的 Mxh_ 去标识结果，不得回退
for _名 in ("Mxh_K0_Compiler", "Mxh_K1_Lexer", "Mxh_K4_编译错误"):
    assert ("class %s" % _名) in 源 or ("%s(" % _名) in 源, "线上 zhc.py 缺 %s" % _名
for _旧 in (r"^class Compiler\b", r"^class Lexer\b", r"\bCompiler\(", r"\bLexer\("):
    assert re.search(_旧, 源, re.M) is None, "残留旧名符号 %s" % _旧

# ── 版本与来源刷新（语义条目一律不动）────────────────────────────
新["契约族版本"] = "1.5"
新["契约名"] = "ZHC-LANG-1.5 · 编译器契约"
新["契约版本"] = "2.1"
新["生成时刻"] = time.strftime("%Y-%m-%d %H:%M:%S")
_旧来源 = copy.deepcopy(旧["来源"])
新["来源"]["1.4基线指纹"] = {"字节": _旧来源["字节"], "行数": _旧来源["行数"],
                            "SHA256": _旧来源["SHA256"]}
新["来源"]["字节"] = _字节数
新["来源"]["行数"] = _行数
新["来源"]["SHA256"] = _指纹
新["来源"]["zhc.py_sha256"] = _指纹
新["来源"]["zhc.py_字节"] = _字节数
新["来源"]["zhc.py_行数"] = _行数
新["来源"]["变更说明"] = ("1.4 -> 1.5：仅补齐编译器对外文案的第二目标表述（模块 docstring 首行与 "
                        "argparse 描述），关键字/内置函数/类型关键字/错误码/CLI 参数/桥方法/协议面/"
                        "wasm32-wasip1 语义面全部零变更，属文案修订")

# ── 只增不改断言：1.4 既有语义条目必须原样存在 ────────────────────
计数字段 = {"关键字总数", "总数", "条数", "方法表条数", "唯一码位", "raise 处数",
            "已落地码位数", "样本数", "通过", "失败"}


def 逐项核(旧值, 新值, 路径):
    末 = 路径.rsplit(".", 1)[-1]
    if 末 in 计数字段:
        return
    if isinstance(旧值, dict):
        for k, v in 旧值.items():
            assert k in 新值, "%s.%s 丢失" % (路径, k)
            逐项核(v, 新值[k], "%s.%s" % (路径, k))
    elif isinstance(旧值, list):
        新集 = [json.dumps(x, ensure_ascii=False, sort_keys=True) for x in 新值]
        for x in 旧值:
            s = json.dumps(x, ensure_ascii=False, sort_keys=True)
            assert s in 新集, "%s 条目丢失：%s" % (路径, s[:80])
    else:
        assert 旧值 == 新值, "%s 被改动：%r -> %r" % (路径, 旧值, 新值)


免检 = {"契约版本", "契约族版本", "契约名", "生成时刻", "门禁核对", "已知局限"}
for k, v in 旧.items():
    if k in 免检:
        continue
    assert k in 新, "顶层键丢失 %s" % k
    if k == "来源":
        for kk in ("编译器",):
            assert v[kk] == 新[k][kk], "来源.%s 被改动" % kk
        continue
    逐项核(v, 新[k], k)

assert set(新) - set(旧) == set(), "出现非预期新增顶层键：%s" % (set(新) - set(旧))
for 组 in ("①语法集", "②内置函数表", "③错误结构", "④CLI契约", "⑤第4级桥与产物能力",
           "⑥智能体协议面", "⑦第二目标_wasm32_wasip1"):
    a = json.dumps(旧[组], ensure_ascii=False, sort_keys=True)
    b = json.dumps(新[组], ensure_ascii=False, sort_keys=True)
    assert a == b, "%s 语义面发生变化，文案修订不得改契约" % 组

io.open(产出, "w", encoding="utf-8", newline="\n").write(
    json.dumps(新, ensure_ascii=False, indent=2))
print("已产出", os.path.relpath(产出, 根), os.path.getsize(产出), "字节")
print("契约族版本", 新["契约族版本"], "| 内部修订", 新["契约版本"],
      "| 关键字", 新["①语法集"]["关键字总数"], "| 内置", 新["②内置函数表"]["总数"],
      "| 码位", len(新["③错误结构"]["已落地码位"]),
      "| 桥方法", 新["⑤第4级桥与产物能力"]["方法表条数"],
      "| CLI参数", len(新["④CLI契约"]["参数"]), "| 顶层键", len(新))
print("来源指纹", _指纹[:16], "字节", _字节数, "行数", _行数)
print("只增不改断言：全部通过（语义零变更）")
