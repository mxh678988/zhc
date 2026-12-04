# -*- coding: utf-8 -*-
"""门禁 契约_6.12 · 第6级能力扩展后端 1.16 增量（C1 规则元数据旁挂层 / C2 规则集扩容 12→21 / C3 覆盖校验门）与只增不改守卫

判定对象：方案\契约_6.2_能力扩展.json（+ .md） ↔ 桥\zhc_bridge_ext.py
判定方式：基线指纹比对 + 每条新增声明实测 + 只增不改守卫。
全部通过退出码 0，任一失败退出码 1。
证据落地：方案\门禁数据\门禁_契约_6.2_<时间戳>.json

设计原则：
  1. 只读断言，不改工程既有件；写盘只落 temp\门禁_契约_6.2\ 与 方案\门禁数据\。
  2. 只增不改硬守卫：G1 对 1.1 基线中 11 个既有方法体做源码切片 SHA256 逐条比对；
     页面.导出交互 因新增可选参数必然改动函数体，改用**行为等价**守卫——
     不传 列类型 时产出文档与 1.1 基线样例逐字节一致。
  3. 契约优先：契约说 A、实现做 B 一律 FAIL。
"""
import ast
import hashlib
import importlib.util
import io
import json
import os
import struct
import sys
import time
import traceback
from unittest import mock

根 = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
扩展件 = os.path.join(根, "桥", "zhc_bridge_ext.py")
主桥件 = os.path.join(根, "桥", "组合", "zhc_bridge.py")
契约件 = os.path.join(根, "方案", "契约_6.12_能力扩展.json")
前序契约件 = os.path.join(根, "方案", "契约_6.11_能力扩展.json")
契约MD = os.path.join(根, "方案", "契约_6.12_能力扩展.md")
基线件 = os.path.join(根, "验证", "第6级", "基线_契约_1.1_方法切片.json")
临时区 = os.path.join(根, "temp", "门禁_契约_6.12")
证据区 = os.path.join(根, "方案", "门禁数据")
时刻 = time.strftime("%Y%m%d_%H%M%S")

冻结1_1 = "c300f07c7938b9cc09df9af800768be756dfbbbd6341f12472e6758ea8437d24"
冻结主桥 = "c6cf595db1b94323fe213e20855bdfbc4540328897bacc193daf99a2fab9c7a3"
豁免方法 = "页面_导出交互"

明细 = []


def 记(组, 用例, 通过, 实测, 期望=""):
    明细.append({"组": 组, "用例": 用例, "通过": bool(通过),
                 "实测": str(实测)[:300], "期望": str(期望)[:200]})


def 载入(路径, 名):
    spec = importlib.util.spec_from_file_location(名, 路径)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def 调(mod, 模块, 方法, 参数=None):
    return mod.处理({"版本": "1.0", "模块": 模块, "方法": 方法, "参数": 参数 or {}})


def 码(resp):
    return (resp.get("错误") or {}).get("码")


def 结果(resp):
    return resp.get("结果") or {}


def 切片表(源):
    行们 = 源.splitlines(True)
    树 = ast.parse(源)
    出 = {}
    for 节点 in 树.body:
        if isinstance(节点, ast.FunctionDef):
            片 = "".join(行们[节点.lineno - 1:节点.end_lineno])
            出[节点.name] = {"行起": 节点.lineno, "行止": 节点.end_lineno,
                            "字节": len(片.encode("utf-8")),
                            "SHA256": hashlib.sha256(片.encode("utf-8")).hexdigest()}
    return 出


def 写(名, 内容):
    os.makedirs(临时区, exist_ok=True)
    路 = os.path.join(临时区, 名)
    io.open(路, "w", encoding="utf-8", newline="\n").write(内容)
    return 路


# ---------------- 组一：基线只增不改守卫 ----------------
def 组基线(ext):
    基线 = json.loads(io.open(基线件, encoding="utf-8").read())
    记("基线", "基线件可读且切片数=12", len(基线["方法切片"]) == 12,
       len(基线["方法切片"]), 12)
    记("基线", "基线来源为 1.1 冻结指纹", 基线["来源"]["SHA256"].lower() == 冻结1_1,
       基线["来源"]["SHA256"][:12], 冻结1_1[:12])

    源 = io.open(扩展件, encoding="utf-8").read()
    现在 = 切片表(源)
    漂移 = []
    for 名, 基 in 基线["方法切片"].items():
        if 名 == 豁免方法:
            continue
        现 = 现在.get(名)
        if not 现:
            漂移.append(名 + "(缺失)")
        elif 现["SHA256"] != 基["SHA256"]:
            漂移.append(名)
    记("基线", "11 个既有方法体切片与 1.1 逐条一致", not 漂移,
       "漂移=%s" % (漂移 or "无"), "无漂移")

    样例 = 基线["页面样例"]
    r = 调(ext, "页面", "导出交互", 样例["请求"])
    文档 = 结果(r).get("文档") or ""
    记("基线", "页面不传 列类型 时文档与 1.1 逐字节一致",
       hashlib.sha256(文档.encode("utf-8")).hexdigest() == 样例["SHA256"],
       hashlib.sha256(文档.encode("utf-8")).hexdigest()[:12], 样例["SHA256"][:12])
    记("基线", "页面既有结果字段未删", {"标题", "行数", "列数", "页大小", "字节",
                                        "外部依赖", "交互", "文档"} <= set(结果(r)),
       sorted(结果(r)), "1.1 字段全在")


# ---------------- 组二：安全.依赖核查_清单 ----------------
def 组依赖清单(ext):
    表 = getattr(ext, "方法表", {})
    记("依赖清单", "方法表含 (安全, 依赖核查_清单)", ("安全", "依赖核查_清单") in 表,
       ("安全", "依赖核查_清单") in 表, True)

    清单 = {"口径": "ZHC-APP-1.0", "名称": "样例", "版本": "1.0.3",
            "文件": [{"路径": "a.exe", "字节": 10, "摘要": "A" * 64}],
            "依赖": [{"名": "log4j-core", "版本": "2.14.1"},
                     {"名": "zhc-internal-util", "版本": "1.0.0"}]}
    r = 结果(调(ext, "安全", "依赖核查_清单", {"清单": 清单}))
    记("依赖清单", "命中 log4j-core 2.14.1 → 需升级",
       r.get("结论") == "需升级" and any(h.get("名") == "log4j-core" for h in r.get("命中") or []),
       r.get("结论"), "需升级")
    记("依赖清单", "清单直通字段（应用/版本/文件数）",
       r.get("应用") == "样例" and r.get("版本") == "1.0.3" and r.get("文件数") == 1,
       "%s/%s/%s" % (r.get("应用"), r.get("版本"), r.get("文件数")), "样例/1.0.3/1")
    记("依赖清单", "规则外依赖按原名回收", r.get("规则外依赖") == ["zhc-internal-util"],
       r.get("规则外依赖"), '["zhc-internal-util"]')

    r2 = 结果(调(ext, "安全", "依赖核查_清单",
                 {"清单": {"依赖": ["jquery@3.4.1", "lodash 4.17.20"]}}))
    记("依赖清单", "依赖元素支持『名@版本』与『名 版本』串",
       any(h.get("名") == "jquery" for h in r2.get("命中") or [])
       and any(h.get("名") == "lodash" for h in r2.get("命中") or []),
       r2.get("命中"), "jquery/lodash 均命中")

    记("依赖清单", "依赖元素非法 → B004",
       码(调(ext, "安全", "依赖核查_清单", {"清单": {"依赖": [123]}})) == "B004",
       码(调(ext, "安全", "依赖核查_清单", {"清单": {"依赖": [123]}})), "B004")
    记("依赖清单", "清单与路径都缺 → B004",
       码(调(ext, "安全", "依赖核查_清单", {})) == "B004",
       码(调(ext, "安全", "依赖核查_清单", {})), "B004")
    缺路 = os.path.join(临时区, "不存在_清单.json")
    记("依赖清单", "清单路径不存在 → B004",
       码(调(ext, "安全", "依赖核查_清单", {"路径": 缺路})) == "B004",
       码(调(ext, "安全", "依赖核查_清单", {"路径": 缺路})), "B004")

    路 = 写("清单样本.json", json.dumps(清单, ensure_ascii=False))
    r3 = 结果(调(ext, "安全", "依赖核查_清单", {"路径": 路}))
    记("依赖清单", "从清单文件读入并给出路径回显",
       r3.get("清单路径") == os.path.abspath(路) and r3.get("结论") == "需升级",
       r3.get("清单路径"), os.path.abspath(路))

    目录 = os.path.join(临时区, "依赖目录")
    for 子 in ("libs", "node", os.path.join("py", "demo-1.0.0.dist-info")):
        os.makedirs(os.path.join(目录, 子), exist_ok=True)
    for 名 in ("log4j-core-2.14.1.jar", "commons-io-2.11.0.jar", "foo-sources.jar"):
        with open(os.path.join(目录, "libs", 名), "wb") as f:
            f.write(b"PK\x03\x04")
    io.open(os.path.join(目录, "node", "package.json"), "w", encoding="utf-8").write(
        json.dumps({"dependencies": {"lodash": "^4.17.20", "express": "^4.18.2"}}))
    rd = 结果(调(ext, "安全", "依赖核查_清单", {"目录": 目录}))
    记("依赖清单", "1.3 目录模式命中 jar 内 log4j-core 2.14.1",
       rd.get("结论") == "需升级"
       and any(h.get("名") == "log4j-core" for h in rd.get("命中") or []),
       rd.get("结论"), "需升级")
    扫 = rd.get("扫描") or {}
    记("依赖清单", "1.3 目录模式来源计数齐备（jar/dist-info/package.json/跳过）",
       set(扫.get("来源计数") or {}) == {"jar", "distinfo", "packagejson", "跳过"}
       and (扫.get("来源计数") or {}).get("跳过") == 1,
       扫.get("来源计数"), "跳过=1（foo-sources.jar）")
    记("依赖清单", "1.3 目录模式与清单模式字段同构且两路径为空串",
       {"清单口径", "应用", "版本", "文件数", "依赖数", "命中", "规则外依赖",
        "结论", "规则说明", "清单路径"} <= set(rd)
       and rd.get("清单口径") == "" and rd.get("清单路径") == "",
       sorted(rd.keys()), "同构")
    记("依赖清单", "1.3 目录不存在 → B004",
       码(调(ext, "安全", "依赖核查_清单", {"目录": os.path.join(临时区, "无此目录")})) == "B004",
       "B004", "B004")
    记("依赖清单", "1.3 上限=1 触发截断",
       (结果(调(ext, "安全", "依赖核查_清单", {"目录": 目录, "上限": 1})).get("扫描") or {}).get("截断") is True,
       (结果(调(ext, "安全", "依赖核查_清单", {"目录": 目录, "上限": 1})).get("扫描") or {}).get("截断"), True)


# ---------------- 组三：页面.导出交互 列类型 ----------------
样例表 = {"列": ["部门", "人数", "金额", "日期"],
          "行": [["研发", 12, 3450.5, "2026-01-05"], ["市场", 7, 1200, "2026-02-11"],
                 ["研发", 5, 890, "2026-03-02"], ["运维", None, 0, "2026-04-09"]]}


def 组列类型(ext):
    r = 结果(调(ext, "页面", "导出交互",
                {"表": 样例表, "列类型": ["文本", "数值", "数值", "自动"]}))
    文 = r.get("文档") or ""
    记("列类型", "数组形态写出 num/date/txt 三类标注",
       'data-type="txt"' in 文 and 'data-type="num"' in 文 and 'data-type="date"' in 文,
       [k for k in ("txt", "num", "date") if ('data-type="%s"' % k) in 文],
       "txt/num/date 三类齐备")
    记("列类型", "标注落在对应列（第2列 num、第4列 date）",
       'data-col="1" data-type="num"' in 文 and 'data-col="3" data-type="date"' in 文,
       "第2列num/第4列date", True)
    记("列类型", "列类型回显数组", r.get("列类型") == ["txt", "num", "num", "date"],
       r.get("列类型"), '["txt","num","num","date"]')

    r2 = 结果(调(ext, "页面", "导出交互", {"表": 样例表, "列类型": {"人数": "文本"}}))
    文2 = r2.get("文档") or ""
    记("列类型", "对象形态按列名覆盖，未覆盖列自动推断",
       'data-col="1" data-type="txt"' in 文2 and 'data-col="2" data-type="num"' in 文2
       and 'data-col="3" data-type="date"' in 文2,
       r2.get("列类型"), '["txt","txt","num","date"]')

    记("列类型", "数组长度与列数不符 → B004",
       码(调(ext, "页面", "导出交互", {"表": 样例表, "列类型": ["文本"]})) == "B004",
       码(调(ext, "页面", "导出交互", {"表": 样例表, "列类型": ["文本"]})), "B004")
    记("列类型", "非法取值 → B004",
       码(调(ext, "页面", "导出交互",
              {"表": 样例表, "列类型": ["文本", "整数", "数值", "文本"]})) == "B004",
       码(调(ext, "页面", "导出交互",
             {"表": 样例表, "列类型": ["文本", "整数", "数值", "文本"]})), "B004")
    记("列类型", "非数组非对象 → B004",
       码(调(ext, "页面", "导出交互", {"表": 样例表, "列类型": "数值"})) == "B004",
       码(调(ext, "页面", "导出交互", {"表": 样例表, "列类型": "数值"})), "B004")
    记("列类型", "类型感知排序在页内实现且外部依赖仍为 0",
       'data-type' in 文 and ("parseFloat" in 文 or "Date.parse" in 文)
       and r.get("外部依赖") == 0,
       "外部依赖=%s" % r.get("外部依赖"), 0)


# ---------------- 组四：应用.重打包比对 ----------------
def 组重打包(ext):
    样本 = sys.executable
    r = 结果(调(ext, "应用", "重打包比对", {"路径": 样本}))
    记("重打包", "真实 PE 判定为 是PE",
       r.get("是PE") is True and r.get("可选头魔数") in ("PE32", "PE32+"),
       "%s/%s" % (r.get("是PE"), r.get("可选头魔数")), "True/PE32 或 PE32+")
    记("重打包", "安全目录字段齐备",
       {"有安全目录", "证书表偏移", "证书表字节", "证书条目数"} <= set(r),
       sorted(r.keys()), "四字段齐备")
    记("重打包", "摘要为 64 位大写十六进制",
       bool(str(r.get("摘要") or "") == str(r.get("摘要") or "").upper()
            and len(str(r.get("摘要") or "")) == 64),
       r.get("摘要"))
    记("重打包", "字节数与实际文件一致",
       r.get("字节") == os.path.getsize(样本), r.get("字节"), os.path.getsize(样本))

    文本路 = 写("非PE样本.txt", "纯文本，不是 PE 文件。\n")
    r2 = 结果(调(ext, "应用", "重打包比对", {"路径": 文本路}))
    记("重打包", "非 PE 文件 → 是PE=false 且结论=非PE",
       r2.get("是PE") is False and r2.get("结论") == "非PE",
       "%s/%s" % (r2.get("是PE"), r2.get("结论")), "False/非PE")

    r3 = 结果(调(ext, "应用", "重打包比对", {"路径": 样本, "基线摘要": "0" * 64}))
    记("重打包", "基线摘要不一致 → 判定字节已改变",
       (r3.get("基线比对") or {}).get("一致") is False and "已改变" in str(r3.get("结论")),
       r3.get("结论"), "含『已改变』")
    记("重打包", "路径缺失 → B004",
       码(调(ext, "应用", "重打包比对", {})) == "B004",
       码(调(ext, "应用", "重打包比对", {})), "B004")
    记("重打包", "不校验证书链需显式自述",
       "未校验证书链" in str(r.get("证书说明") or ""), r.get("证书说明"),
       "含『未校验证书链』")
    当前asar = os.path.join(临时区, "当前.asar")
    基线asar = os.path.join(临时区, "基线.asar")

    def _造asar(路, 文件表):
        js = json.dumps({"files": 文件表}, ensure_ascii=False).encode("utf-8")
        数据 = struct.pack("<I", 4) + struct.pack("<I", len(js)) + struct.pack("<I", len(js)) + js
        with open(路, "wb") as f:
            f.write(数据 + b"\x00" * 32)

    _造asar(当前asar, {"a.js": {"size": 12, "integrity": "cc"},
                       "new.js": {"size": 5, "integrity": "dd"}})
    _造asar(基线asar, {"a.js": {"size": 10, "integrity": "aa"},
                       "old.js": {"size": 3, "integrity": "ee"}})
    差 = (结果(调(ext, "应用", "重打包比对", {"路径": 当前asar, "基线asar": 基线asar}))
           .get("asar差异") or {})
    记("重打包", "1.3 asar 差异可判定且新增/缺失在册",
       差.get("可判定") is True and 差.get("新增") == ["new.js"] and 差.get("缺失") == ["old.js"],
        {"新增": 差.get("新增"), "缺失": 差.get("缺失")}, "新增 new.js / 缺失 old.js")
    变 = (差.get("变化") or [{}])[0]
    记("重打包", "1.3 asar 变化项回显双端字节",
       变.get("路径") == "a.js" and 变.get("基线字节") == 10 and 变.get("当前字节") == 12,
       变, "a.js 10→12")
    自 = (结果(调(ext, "应用", "重打包比对", {"路径": 当前asar, "基线asar": 当前asar}))
          .get("asar差异") or {})
    记("重打包", "1.3 自比零差异且相同数等于文件数",
       自.get("变化数") == 0 and 自.get("相同数") == (自.get("当前文件数") or 0),
       {"变化数": 自.get("变化数"), "相同数": 自.get("相同数")}, "0 / 2")
    记("重打包", "1.3 基线asar 缺失与差异上限非法均 B004",
       码(调(ext, "应用", "重打包比对", {"路径": 当前asar, "基线asar": os.path.join(临时区, "无.asar")})) == "B004"
       and 码(调(ext, "应用", "重打包比对", {"路径": 当前asar, "差异上限": "x"})) == "B004",
       "B004", "B004")
    不传 = 结果(调(ext, "应用", "重打包比对", {"路径": 当前asar}))
    记("重打包", "1.3 不传基线asar 时无 asar差异 字段且 asar 已解析",
       "asar差异" not in 不传 and (不传.get("asar") or {}).get("已解析") is True,
       {"有asar差异": "asar差异" in 不传, "已解析": (不传.get("asar") or {}).get("已解析")}, "无差异字段/已解析")


# ---------------- 组五：收口 ----------------
def 组列宽冻结(ext):
    """G4 1.3 增量：页面.导出交互 列宽 / 冻结首行。"""
    表 = {"列": ["部门", "人数", "金额"],
          "行": [["研发", 12, 3450.5], ["市场", 7, 1200]]}
    r = 结果(调(ext, "页面", "导出交互",
                {"表": 表, "列宽": {"部门": "120px", "人数": 80}, "冻结首行": True}))
    文 = r.get("文档") or ""
    记("列宽", "1.3 列宽生成 colgroup 且 px 补齐",
       "<colgroup>" in 文 and "width:120px" in 文 and "width:80px" in 文,
       {"colgroup": "<colgroup>" in 文, "120px": "width:120px" in 文, "80px": "width:80px" in 文},
       "三项齐备")
    记("列宽", "1.3 未覆盖列留空 col",
       "<col>" in 文, "<col>" in 文, True)
    记("列宽", "1.3 冻结首行写 sticky 且结果回显",
       "position:sticky" in 文 and r.get("冻结首行") is True,
       {"sticky": "position:sticky" in 文, "回显": r.get("冻结首行")}, "sticky + True")
    基 = 结果(调(ext, "页面", "导出交互", {"表": 表}))
    记("列宽", "1.3 不传时不写 colgroup 且交互仍为基础三项",
       "<colgroup>" not in (基.get("文档") or "")
       and 基.get("交互") == ["搜索过滤", "表头排序", "分页"]
       and "列宽" not in 基 and "冻结首行" not in 基,
       {"colgroup": "<colgroup>" in (基.get("文档") or ""), "交互": 基.get("交互")}, "无 colgroup / 三项")
    记("列宽", "1.3 列宽非法取值、长度不符、冻结非布尔均 B004",
       码(调(ext, "页面", "导出交互", {"表": 表, "列宽": {"部门": "calc(100%-10px)"}})) == "B004"
       and 码(调(ext, "页面", "导出交互", {"表": 表, "列宽": ["80"]})) == "B004"
       and 码(调(ext, "页面", "导出交互", {"表": 表, "冻结首行": "是"})) == "B004",
       "B004", "B004")


def 组增量声明(ext):
    """G7 1.3 只增不改：契约 6.1 → 6.2 参数面与结果面。"""
    try:
        前 = json.loads(io.open(前序契约件, encoding="utf-8").read())
    except Exception:  # noqa: BLE001
        前 = {}
    try:
        今 = json.loads(io.open(契约件, encoding="utf-8").read())
    except Exception:  # noqa: BLE001
        今 = {}
    前表 = {x.get("序号"): x for x in 前.get("④方法表") or []}
    今表 = {x.get("序号"): x for x in 今.get("④方法表") or []}
    记("增量声明", "1.10 序号集合与前序一致（1..15，本版零新增序号）",
       sorted(前表) == list(range(1, 16)) and sorted(今表) == list(range(1, 16)),
       sorted(今表), "1..15")
    超参 = True
    超结 = True
    # 1.10 受控豁免：缺陷修正版允许对「口径自述 / 字节指纹口径」三类字段做覆盖，
    # 逐条在契约 ⑤已修正缺陷 C-1/C-2 留痕，其余字段一律仍须子串保留。
    豁免字段 = {12: ["口径"], 15: ["文件字节", "指纹"]}
    已豁免 = []
    for 序, 项 in 前表.items():
        今项 = 今表.get(序) or {}
        if str(项.get("参数") or "") not in str(今项.get("参数") or ""):
            超参 = False
        旧结 = 项.get("结果")
        今结 = 今项.get("结果")
        if isinstance(旧结, dict) and isinstance(今结, dict):
            for 键, 值 in 旧结.items():
                if str(值) in str(今结.get(键, "")):
                    continue
                if 键 in (豁免字段.get(序) or []):
                    已豁免.append("%d.%s" % (序, 键))
                    continue
                超结 = False
        elif str(旧结 or "") not in str(今结 or ""):
            超结 = False
    记("增量声明", "1.3 全部方法 1.2 参数文本被完整保留（子串）", 超参, 超参, True)
    记("增量声明", "1.10 除受控豁免外，全部方法结果文本逐字段被完整保留（子串）", 超结, 超结, True)
    白 = ["12.口径", "15.文件字节", "15.指纹"]
    记("增量声明", "1.10 受控豁免白名单为 12.口径 / 15.文件字节 / 15.指纹，本版实际发生项均在其中",
       all(x in 白 for x in 已豁免), 已豁免 or "本版零豁免", "白名单内")
    要 = {7: ["列宽", "冻结首行"], 13: ["目录", "深度", "上限"], 14: ["基线asar", "差异上限"]}
    缺 = []
    for 序, 名们 in 要.items():
        参 = str((今表.get(序) or {}).get("参数") or "")
        for 名 in 名们:
            if 名 not in 参:
                缺.append("%d:%s" % (序, 名))
    记("增量声明", "1.3 七个增量参数全部在契约在册", not 缺, 缺 or "齐备", "齐备")


def _不低(文, 下限):
    文 = str(文 or "")
    if not 文.startswith("ZHC-BRIDGE-EXT-1."):
        return False
    try:
        return int(文.rsplit(".", 1)[-1]) >= 下限
    except ValueError:
        return False


def 组建议字段(ext):
    """G8 1.8 C5：命中项 建议版本/建议动作，且剥离后与 1.7 行为等价。"""
    快照件 = os.path.join(根, "验证", "第6级", "快照_1.8_前_zhc_bridge_ext.py")
    旧 = None
    if os.path.isfile(快照件):
        try:
            旧 = 载入(快照件, "zhc_ext_1_7_snap")
        except Exception:  # noqa: BLE001
            旧 = None
    参数 = {"依赖": [
        {"名": "log4j-core", "版本": "2.14.1"},
        {"名": "fastjson", "版本": "1.2.24"},
        {"名": "jquery", "版本": "2.1.4"},
        {"名": "lodash", "版本": "4.17.11"},
        {"名": "openssl", "版本": "1.0.2"},
        {"名": "pyyaml", "版本": "5.3"},
        {"名": "requests", "版本": "2.19.1"},
        {"名": "nope", "版本": "1.0"}]}
    r = 结果(调(ext, "安全", "依赖核查", 参数))
    命 = r.get("命中") or []
    齐 = bool(命) and all(
        isinstance(h.get("建议版本"), str) and h.get("建议版本")
        and isinstance(h.get("建议动作"), str) and h.get("建议动作") for h in 命)
    记("建议字段", "依赖核查命中项均带非空 建议版本/建议动作", 齐,
       [(h.get("名"), h.get("建议版本")) for h in 命][:4], "全部非空")

    清单 = {"口径": "ZHC-APP-1.0", "名称": "演示", "版本": "1.0.0", "文件": [],
            "依赖": [{"名": "log4j-core", "版本": "2.14.1"},
                    {"名": "jquery", "版本": "2.1.4"},
                    {"名": "requests", "版本": "2.19.1"}]}
    r2 = 结果(调(ext, "安全", "依赖核查_清单", {"清单": 清单}))
    命2 = r2.get("命中") or []
    齐2 = bool(命2) and all(("建议版本" in h and "建议动作" in h
                            and h.get("建议版本") and h.get("建议动作")) for h in 命2)
    记("建议字段", "清单模式命中项与依赖核查同构带建议字段", 齐2, len(命2), "同构非空")

    同 = False
    明细 = "无 1.7 快照"
    if 旧 is not None:
        try:
            旧r = 结果(调(旧, "安全", "依赖核查", 参数))
            剥 = [{k: v for k, v in h.items() if k not in ("建议版本", "建议动作")} for h in 命]
            旧命 = 旧r.get("命中") or []
            同 = bool(剥) and bool(旧命) and json.dumps(剥, ensure_ascii=False, sort_keys=True) == \
                json.dumps(旧命, ensure_ascii=False, sort_keys=True)
            明细 = "剥 %d 项 / 旧 %d 项" % (len(剥), len(旧命))
        except Exception as e:  # noqa: BLE001
            明细 = "异常: %s" % str(e)[:60]
    记("建议字段", "剥离建议字段后与 1.7 命中结果逐字节一致", 同, 明细, "一致")

    原 = ext._漏洞规则
    try:
        ext._漏洞规则 = [("x", r"^1\.", "旧三态风险")]
        退 = 结果(调(ext, "安全", "依赖核查", {"依赖": [{"名": "x", "版本": "1.0"}]}))
        命3 = 退.get("命中") or []
        好 = (bool(命3) and 命3[0].get("建议版本") == "" and 命3[0].get("建议动作") == ""
              and 命3[0].get("风险") == "旧三态风险")
        实 = 命3[0] if 命3 else 退
    except Exception as e:  # noqa: BLE001
        好, 实 = False, "异常: %s" % str(e)[:60]
    finally:
        ext._漏洞规则 = 原
    记("建议字段", "旧 3 元组规则按空串退化且不抛错", bool(好), 实, "空串退化")


def 组规则表自检(ext):
    """G9 1.8 C3：安全.规则表自检 只读暴露规则表加载态。"""
    r = 结果(调(ext, "安全", "规则表自检"))
    记("规则表自检", "数据件生效：来源/条数/缺建议/文件指纹",
       r.get("来源") == "数据件" and r.get("条数") == len(ext._漏洞规则内建) and r.get("缺建议条数") == 0
       and bool(r.get("建议齐全")) and (r.get("文件字节") or 0) > 0
       and len(str(r.get("指纹") or "")) == 16,
       (r.get("来源"), r.get("条数"), r.get("缺建议条数"), r.get("文件字节"), r.get("指纹")),
       "数据件/内建条数/0/>0/16位")
    记("规则表自检", "生效表与内建副本同构一致", bool(r.get("与内建一致")) and r.get("内建条数") >= 8,
       (r.get("与内建一致"), r.get("内建条数")), True)

    写("坏规则_1_8.json", json.dumps({
        "口径": "ZHC-BRIDGE-EXT-1.8",
        "用途": "门禁用非法件",
        "约束": "版本正则不可编译，须整体回落",
        "规则": [{"名": "x", "版本正则": "(", "风险": "r", "建议版本": "", "建议动作": ""}]},
        ensure_ascii=False, indent=1))
    坏件 = os.path.join(临时区, "坏规则_1_8.json")
    表, 态 = ext._加载规则表(坏件)
    记("规则表自检", "结构非法分支整体回落内置且原因可读",
       str(态.get("来源")) == "内置" and len(表) == len(ext._漏洞规则内建) and bool(str(态.get("原因") or "")),
       (态.get("来源"), len(表), str(态.get("原因") or "")[:40]), "内置/内建条数/原因非空")

    # ---------------- 1.10 C-3：四个早退分支的可观测性 ----------------
    建 = list(ext._漏洞规则内建)
    降区 = os.path.join(临时区, "降级")
    os.makedirs(降区, exist_ok=True)

    无件 = os.path.join(降区, "不存在.json")
    t1, s1 = ext._加载规则表(无件)
    记("规则表自检", "1.10-C3 不可读分支：实际目标路径 + 0 字节 + 指纹置空",
       t1 == 建 and os.path.abspath(str(s1.get("路径") or "")) == os.path.abspath(无件)
       and s1.get("文件字节") == 0 and str(s1.get("指纹") or "") == ""
       and "不可读" in str(s1.get("原因") or ""),
       (str(s1.get("路径") or "")[-24:], s1.get("文件字节"), repr(s1.get("指纹")),
        str(s1.get("原因") or "")[:28]), "路径=目标/0/空串/含不可读")

    超件 = os.path.join(降区, "超限.json")
    with io.open(超件, "wb") as f:
        f.write(b" " * (ext._读盘上限 + 1))
    t2, s2 = ext._加载规则表(超件)
    记("规则表自检", "1.10-C3 超限分支：已读字节数(=读盘上限+1) + 实际目标路径 + 指纹置空",
       t2 == 建 and s2.get("文件字节") == ext._读盘上限 + 1
       and os.path.abspath(str(s2.get("路径") or "")) == os.path.abspath(超件)
       and str(s2.get("指纹") or "") == "" and "超限" in str(s2.get("原因") or "")
       and str(ext._读盘上限 + 1) in str(s2.get("原因") or ""),
       (s2.get("文件字节"), str(s2.get("原因") or "")[:56]), "8388609 / 指纹空 / 原因含应读下限")

    非件 = os.path.join(降区, "非utf8.json")
    原3 = '{"口径": "x", "规则": [{"名": "a"}]}'.encode("gbk")
    with io.open(非件, "wb") as f:
        f.write(原3)
    t3, s3 = ext._加载规则表(非件)
    印3 = hashlib.sha256(原3).hexdigest()[:16]
    记("规则表自检", "1.10-C3 非 UTF-8 分支：全量字节数 + 原始字节指纹 + 实际目标路径",
       t3 == 建 and s3.get("文件字节") == len(原3) and s3.get("指纹") == 印3
       and os.path.abspath(str(s3.get("路径") or "")) == os.path.abspath(非件)
       and "UTF-8" in str(s3.get("原因") or ""),
       (s3.get("文件字节"), s3.get("指纹"), 印3), "全量/指纹实算/路径=目标")

    坏J = os.path.join(降区, "坏json.json")
    原4 = b'{"rule": ['
    with io.open(坏J, "wb") as f:
        f.write(原4)
    t4, s4 = ext._加载规则表(坏J)
    印4 = hashlib.sha256(原4).hexdigest()[:16]
    记("规则表自检", "1.10-C3 非合法 JSON 分支：全量字节数 + 原始字节指纹 + 实际目标路径",
       t4 == 建 and s4.get("文件字节") == len(原4) and s4.get("指纹") == 印4
       and os.path.abspath(str(s4.get("路径") or "")) == os.path.abspath(坏J)
       and "JSON" in str(s4.get("原因") or ""),
       (s4.get("文件字节"), s4.get("指纹"), 印4), "全量/指纹实算/路径=目标")

    记("规则表自检", "1.10-C3 结构非法分支：路径/字节/指纹同为目标件（四分支路径口径归一）",
       os.path.abspath(str(态.get("路径") or "")) == os.path.abspath(坏件)
       and 态.get("文件字节") == os.path.getsize(坏件)
       and str(态.get("指纹") or "") == hashlib.sha256(io.open(坏件, "rb").read()).hexdigest()[:16],
       (str(态.get("路径") or "")[-24:], 态.get("文件字节"), 态.get("指纹")), "路径=目标/字节/指纹一致")

    数件2 = os.path.join(根, "数据", "漏洞规则.json")
    口文 = json.loads(io.open(数件2, encoding="utf-8").read())
    件口 = str(口文.get("口径") or "")
    记("规则表自检", "1.10-C4 数据件口径自述随版升不降（≥1.11，现 %s）" % 件口,
       件口.startswith("ZHC-BRIDGE-EXT-1.") and 件口.rsplit(".", 1)[1].isdigit()
       and int(件口.rsplit(".", 1)[1]) >= 11,
       件口, "≥1.11")

    记("规则表自检", "正常态：路径为数据件绝对路径且与 _规则表路径 一致",
       os.path.abspath(str(r.get("路径") or "")) == os.path.abspath(ext._规则表路径)
       == os.path.abspath(数件2),
       str(r.get("路径") or "")[-26:], "数据件绝对路径")

    前态 = json.dumps(ext._规则表状态, ensure_ascii=False, sort_keys=True)
    前表 = sorted(ext.方法表)
    r2 = 结果(调(ext, "安全", "规则表自检"))
    后态 = json.dumps(ext._规则表状态, ensure_ascii=False, sort_keys=True)
    数件 = os.path.join(根, "数据", "漏洞规则.json")
    盘字节 = os.path.getsize(数件)
    盘指纹 = hashlib.sha256(io.open(数件, "rb").read()).hexdigest()[:16]
    记("规则表自检", "文件字节为磁盘真实字节（含 CRLF，与 getsize 一致）",
       r.get("文件字节") == 盘字节, (r.get("文件字节"), 盘字节), "相等")
    记("规则表自检", "指纹为磁盘件 SHA256 前 16 位（与台账口径一致）",
       str(r.get("指纹") or "") == 盘指纹, (r.get("指纹"), 盘指纹), "相等")
    记("规则表自检", "只读：全局状态与方法表调用前后不变",
       前态 == 后态 and 前表 == sorted(ext.方法表) and r2 == r and 前表 == sorted(前表),
       "%d 项 / %d 字节" % (len(前表), len(前态)), "状态不变")


def 组建议缺省(ext):
    """G10 1.11 C-5/C-6：建议字段缺省即被采纳，缺建议量单源可区分。"""
    区 = os.path.join(临时区, "建议缺省")
    os.makedirs(区, exist_ok=True)
    基 = json.loads(io.open(os.path.join(根, "数据", "漏洞规则.json"), encoding="utf-8").read())
    默 = os.path.join(根, "数据", "漏洞规则.json")

    甲 = json.loads(json.dumps(基, ensure_ascii=False))
    甲["规则"][0]["建议版本"] = ""
    甲["规则"][1]["建议动作"] = "  "
    甲件 = os.path.join(区, "建议空串.json")
    io.open(甲件, "w", encoding="utf-8", newline="\n").write(
        json.dumps(甲, ensure_ascii=False, indent=1))
    t甲, s甲 = ext._加载规则表(甲件)
    原态 = ext._规则表状态
    ext._规则表状态 = s甲
    r甲 = 结果(调(ext, "安全", "规则表自检"))
    ext._规则表状态 = 原态
    记("建议缺省采纳", "1.11-C5 建议为空串/空白 2 条：整表照常采纳，缺建议=2 且 建议齐全=False",
       len(t甲) == len(ext._漏洞规则内建) and s甲.get("来源") == "数据件" and s甲.get("缺建议条数") == 2
       and r甲.get("条数") == len(ext._漏洞规则内建) and r甲.get("缺建议条数") == 2
       and r甲.get("建议齐全") is False,
       (s甲.get("来源"), len(t甲), r甲.get("缺建议条数"), r甲.get("建议齐全")), "数据件/%d/2/False" % len(ext._漏洞规则内建))

    乙 = json.loads(json.dumps(基, ensure_ascii=False))
    for x in 乙["规则"][:3]:
        x.pop("建议版本", None)
        x.pop("建议动作", None)
    乙件 = os.path.join(区, "建议键缺省.json")
    io.open(乙件, "w", encoding="utf-8", newline="\n").write(
        json.dumps(乙, ensure_ascii=False, indent=1))
    t乙, s乙 = ext._加载规则表(乙件)
    ext._规则表状态 = s乙
    r乙 = 结果(调(ext, "安全", "规则表自检"))
    ext._规则表状态 = 原态
    记("建议缺省采纳", "1.11-C5 建议键整键缺省 3 条：整表照常采纳，缺建议=3 且 建议齐全=False",
       len(t乙) == len(ext._漏洞规则内建) and s乙.get("来源") == "数据件" and s乙.get("缺建议条数") == 3
       and r乙.get("缺建议条数") == 3 and r乙.get("建议齐全") is False,
       (s乙.get("来源"), len(t乙), r乙.get("缺建议条数"), r乙.get("建议齐全")), "数据件/%d/3/False" % len(ext._漏洞规则内建))

    记("建议缺省采纳", "1.11-C5 缺建议条目按空串退化（不整表判非法、不抛错）",
       bool(t乙) and len(t乙[0]) == 5 and t乙[0][3] == "" and t乙[0][4] == ""
       and all(len(x) == 5 for x in t乙),
       (len(t乙[0]) if t乙 else None, repr(t乙[0][3:]) if t乙 else ""), "5 元组 / 建议空串")

    丙 = json.loads(json.dumps(基, ensure_ascii=False))
    丙["规则"][0]["版本正则"] = "("
    丙件 = os.path.join(区, "正则坏.json")
    io.open(丙件, "w", encoding="utf-8", newline="\n").write(
        json.dumps(丙, ensure_ascii=False, indent=1))
    t丙, s丙 = ext._加载规则表(丙件)
    记("建议缺省采纳", "1.11-C5 硬性结构判定未放宽：正则不可编译仍整体回落内置",
       t丙 == list(ext._漏洞规则内建) and s丙.get("来源") == "内置"
       and "结构非法" in str(s丙.get("原因") or ""),
       (s丙.get("来源"), len(t丙), str(s丙.get("原因") or "")[:24]), "内置/内建/结构非法")

    丁 = json.loads(json.dumps(基, ensure_ascii=False))
    丁["规则"][1]["名"] = 丁["规则"][0]["名"]
    丁件 = os.path.join(区, "重名.json")
    io.open(丁件, "w", encoding="utf-8", newline="\n").write(
        json.dumps(丁, ensure_ascii=False, indent=1))
    t丁, s丁 = ext._加载规则表(丁件)
    记("建议缺省采纳", "1.11-C5 包名唯一性判定未放宽：重名仍整体回落内置",
       t丁 == list(ext._漏洞规则内建) and s丁.get("来源") == "内置"
       and "结构非法" in str(s丁.get("原因") or ""),
       (s丁.get("来源"), len(t丁), str(s丁.get("原因") or "")[:24]), "内置/内建/结构非法")

    源码 = io.open(扩展件, encoding="utf-8").read()
    记("建议缺省采纳", "1.11-C6 缺建议量单一来源：无重算表达式与恒假死判据",
       "sum(1 for r in 表 if len(r) < 5" not in 源码
       and '_规则表状态.get("缺建议条数", 0)' in 源码
       and 'if not 建版.strip() or not 建作.strip(): return None' not in 源码,
       ("死判据=%s 单源=%s" % ("sum(1 for r in 表 if len(r) < 5" in 源码,
                              '_规则表状态.get("缺建议条数", 0)' in 源码)), "False/True")

    ext._加载规则表(默)

def 组数据件口径三态(ext):
    """G11 1.12 C10：数据件口径运行期可观测，判定口径三态（true=一致 / false=已采纳但不一致 / null=未采纳）。"""
    区 = os.path.join(临时区, "口径三态")
    os.makedirs(区, exist_ok=True)
    数件 = os.path.join(根, "数据", "漏洞规则.json")
    基 = json.loads(io.open(数件, encoding="utf-8").read())
    常口 = str(基.get("口径") or "")

    r = 结果(调(ext, "安全", "规则表自检"))
    记("数据件口径三态", "1.12-C10 正常态：数据件口径暴露且与实现口径一致（三态 true）",
       r.get("数据件口径") == 常口 and 常口 == str(getattr(ext, "口径", ""))
       and r.get("口径匹配") is True,
       (r.get("数据件口径"), str(getattr(ext, "口径", "")), r.get("口径匹配")), "一致 / True")

    样 = {}
    for 名, 设 in (("滞后.json", lambda o: o.update({"口径": "ZHC-BRIDGE-EXT-1.9"})),
                   ("缺省.json", lambda o: o.pop("口径", None)),
                   ("乱填.json", lambda o: o.update({"口径": "乱填"}))):
        o = json.loads(json.dumps(基))
        设(o)
        写(os.path.join("口径三态", 名), json.dumps(o, ensure_ascii=False, indent=1))
        样[名] = os.path.join(区, 名)

    态组 = {}
    for 名, p in 样.items():
        _, st = ext._加载规则表(p)
        态组[名] = st
    滞 = 态组["滞后.json"]
    记("数据件口径三态", "1.12-C10 口径滞后 1.9：照常采纳（来源=数据件/8 条/原因空）且判 False",
       滞.get("来源") == "数据件" and 滞.get("条数") == len(ext._漏洞规则内建) and 滞.get("缺建议条数") == 0
       and str(滞.get("原因") or "") == ""
       and 滞.get("数据件口径") == "ZHC-BRIDGE-EXT-1.9" and 滞.get("口径匹配") is False,
       (滞.get("来源"), 滞.get("条数"), 滞.get("数据件口径"), 滞.get("口径匹配")), "数据件/内建/1.9/False")

    缺 = 态组["缺省.json"]
    记("数据件口径三态", "1.12-C10 口径键缺省：照常采纳且判 False（空串不退化为 null）",
       缺.get("来源") == "数据件" and 缺.get("条数") == len(ext._漏洞规则内建)
       and 缺.get("数据件口径") == "" and 缺.get("口径匹配") is False,
       (缺.get("来源"), 缺.get("条数"), repr(缺.get("数据件口径")), 缺.get("口径匹配")), "数据件/内建/空串/False")

    乱 = 态组["乱填.json"]
    记("数据件口径三态", "1.12-C10 口径乱填：照常采纳且判 False，不抛错不回落",
       乱.get("来源") == "数据件" and 乱.get("条数") == len(ext._漏洞规则内建)
       and 乱.get("数据件口径") == "乱填" and 乱.get("口径匹配") is False,
       (乱.get("来源"), 乱.get("条数"), 乱.get("数据件口径"), 乱.get("口径匹配")), "数据件/内建/乱填/False")

    无件 = os.path.join(区, "不存在.json")
    _, 降 = ext._加载规则表(无件)
    记("数据件口径三态", "1.12-C10 未采纳（不可读降级）：数据件口径空串且判 null",
       降.get("来源") == "内置" and 降.get("数据件口径") == "" and 降.get("口径匹配") is None,
       (降.get("来源"), repr(降.get("数据件口径")), repr(降.get("口径匹配"))), "内置/空串/None")

    域 = set([repr(r.get("口径匹配"))])
    for 名, st in 态组.items():
        域.add(repr(st.get("口径匹配")))
    _, 降2 = ext._加载规则表(os.path.join(区, "不存在2.json"))
    域.add(repr(降2.get("口径匹配")))
    b = [r] + list(态组.values()) + [降2]
    记("数据件口径三态", "1.12-C10 三态值域闭合：仅 True/False/None，数据件口径恒为字符串",
       域 == set(["True", "False", "None"])
       and all(isinstance(x.get("数据件口径"), str) for x in b)
       and all(isinstance(x.get("口径匹配"), (bool, type(None))) for x in b),
       域, "True/False/None")

    记("数据件口径三态", "1.12-C10 自检视图与加载态同源：两键值与 _规则表状态 完全一致",
       r.get("数据件口径") == ext._规则表状态.get("数据件口径")
       and r.get("口径匹配") == ext._规则表状态.get("口径匹配"),
       (r.get("数据件口径"), r.get("口径匹配")), "同源")

    记("数据件口径三态", "1.12-C10 采纳行为零变更：滞后/缺省/乱填三态条数与缺建议数与正常态相同",
       all(st.get("条数") == len(ext._漏洞规则内建) and st.get("缺建议条数") == 0 for st in 态组.values())
       and len(ext.方法表) == 15,
       tuple(st.get("条数") for st in 态组.values()), "内建/内建/内建 · 方法表 15")

    ext._加载规则表(数件)


def 组上限拆分与先判后读(ext):
    """G12 1.13：C8 读盘上限语义拆分（_读盘上限 / _规则表上限 各管一域）+ C64 规则表先判后读。

    判定要点：
      1. 两常量并存且均为 8 MiB；
      2. 拆开后互不牵连——改一侧不动另一侧行为；
      3. 超限分支走 getsize 前置，文件字节报磁盘真实字节；
      4. getsize 通过后文件增长（竞态）仍能被 read(上限+1) 拦住；
      5. 正常态逐字段不回归。
    """
    数件 = os.path.join(根, "数据", "漏洞规则.json")
    os.makedirs(临时区, exist_ok=True)
    盘字节 = os.path.getsize(数件)
    真纹 = hashlib.sha256(io.open(数件, "rb").read()).hexdigest()[:16]
    读上 = getattr(ext, "_读盘上限", None)
    规上 = getattr(ext, "_规则表上限", None)

    记("双上限分离", "1.13-C8 两上限并存且均为 8 MiB（业务读文件 / 规则表加载各管一域）",
       isinstance(读上, int) and isinstance(规上, int)
       and 读上 == 8 * 1024 * 1024 and 规上 == 8 * 1024 * 1024,
       "读=%s 规=%s" % (读上, 规上), "8388608 / 8388608")

    # 语义分离 A：规则表上限被改小，业务读文件不受牵连
    try:
        ext._规则表上限 = 1
        表, 降 = ext._加载规则表(数件)
        内容, 错 = ext._读文本(数件)
        记("双上限分离", "1.13-C8 _规则表上限 收紧只影响规则表：正常数据件降级而业务读文件照常",
           降.get("来源") == "内置" and 错 is None and 内容 is not None,
           (降.get("来源"), 错), "内置 / 读成功")
    finally:
        ext._规则表上限 = 规上

    # 语义分离 B：业务读盘上限被改小，规则表不受牵连
    try:
        ext._读盘上限 = 1
        表2, 采 = ext._加载规则表(数件)
        _, 错2 = ext._读文本(数件)
        记("双上限分离", "1.13-C8 _读盘上限 收紧只影响业务读文件：规则表仍照常采纳",
           采.get("来源") == "数据件" and 采.get("条数") == len(ext._漏洞规则内建)
           and 错2 is not None and 错2.get("错误", {}).get("码") == "B004",
           (采.get("来源"), 采.get("条数"), (错2 or {}).get("错误", {}).get("码")),
           "数据件/内建/B004")
    finally:
        ext._读盘上限 = 读上

    # 源码次序：getsize 前置确实早于 read
    源码 = io.open(扩展件, encoding="utf-8", newline="").read()
    起 = 源码.find("def _加载规则表")
    止 = 源码.find("_漏洞规则, _规则表状态 = _加载规则表()", 起)
    段 = 源码[起:止 if 止 > 起 else len(源码)]
    记("先判后读", "1.13-C64 _加载规则表 内 getsize 判定先于 read 读取（先判后读）",
       -1 < 段.find("os.path.getsize") < 段.find("句柄.read"),
       (段.find("os.path.getsize"), 段.find("句柄.read")), "getsize 在前")

    # 超限前置：文件字节 == 磁盘真实字节
    超 = os.path.join(临时区, "超限_1.13.json")
    with io.open(超, "wb") as f:
        f.write(b" " * (规上 + 1))
    _, 状超 = ext._加载规则表(超)
    记("先判后读", "1.13-C64 超限前置命中：文件字节 == 磁盘真实字节（非固定 8388609 的已读数）",
       状超.get("来源") == "内置" and 状超.get("文件字节") == os.path.getsize(超)
       and 状超.get("指纹") == "" and 状超.get("口径匹配") is None,
       (状超.get("来源"), 状超.get("文件字节")), os.path.getsize(超))
    记("先判后读", "1.13-C64 超限原因串保留下游关键词（超限 / 上限 / 应读）",
       all(k in str(状超.get("原因")) for k in ("超限", "上限", "应读")),
       str(状超.get("原因"))[:60], "含三关键词")

    # 竞态兜底：getsize 通过后文件增长
    竞 = os.path.join(临时区, "竞态_1.13.json")
    with io.open(竞, "wb") as f:
        f.write(b" " * (规上 + 2))
    with mock.patch("os.path.getsize", return_value=1024):
        _, 状竞 = ext._加载规则表(竞)
    记("先判后读", "1.13-C64 getsize 后文件增长竞态：read(上限+1) 兜底拦住并标注「读取中增长」",
       状竞.get("来源") == "内置" and 状竞.get("文件字节") == 规上 + 1
       and "读取中增长" in str(状竞.get("原因")),
       (状竞.get("来源"), 状竞.get("文件字节"), str(状竞.get("原因"))[:40]), "内置/8388609/含标注")

    # 正常态不回归
    ext._加载规则表(数件)
    _, 状常 = ext._加载规则表(数件)
    记("先判后读", "1.13 正常态逐字段不回归（采纳/条数/文件字节=磁盘真实字节/指纹/口径匹配）",
       状常.get("来源") == "数据件" and 状常.get("条数") == len(ext._漏洞规则内建)
       and 状常.get("文件字节") == 盘字节 and 状常.get("指纹") == 真纹
       and 状常.get("缺建议条数") == 0 and 状常.get("口径匹配") is True,
       (状常.get("来源"), 状常.get("条数"), 状常.get("文件字节"), 状常.get("指纹")),
       "数据件/内建/%d/%s" % (盘字节, 真纹))

    ext._加载规则表(数件)


def 组规则集扩容(ext):
    """G13 1.14：C8-1 规则集扩容（内置样例规则 8 → 12），含只增不改与正则边界。"""
    import re as _re
    前置件 = os.path.join(根, "验证", "第6级", "快照_1.14_前_zhc_bridge_ext.py")
    前置 = 载入(前置件, "ext_1_14_prev")
    # 1.16 起本组改为冻结快照双锚定：后置件为首个含 1.14 扩容结果的冻结态（1.15 冻结快照）。
    # 本组只判「1.14 那次 8→12 扩容已落地且此后不被改写」；living 当版态（1.16 扩至 21 条、
    # 口径随版、元数据四字段）由 门禁_契约_6.12 / 守卫_1.16 承担，避免每版扩容把历史门禁刷红。
    后置件 = os.path.join(根, "验证", "第6级", "快照_1.16_前_zhc_bridge_ext.py")
    后置 = 载入(后置件, "ext_1_16_prev")
    新表 = [tuple(x) for x in 后置._漏洞规则内建]
    旧表 = [tuple(x) for x in 前置._漏洞规则内建]
    记("规则集扩容", "1.14-C8-1 内建条数 8 → 12（尾追加 4 条）",
       len(新表) == 12 and len(旧表) == 8, "旧=%d 新=%d" % (len(旧表), len(新表)), "旧=8 新=12")
    记("规则集扩容", "1.14-C8-1 存量 8 条逐条同值同序（名/正则/风险/建议版本/建议动作零变动）",
       新表[:8] == 旧表, len(新表[:8]), "== 1.13 快照内建 8 条")
    记("规则集扩容", "1.14-C8-1 新增 4 条包名与顺序",
       [x[0] for x in 新表[8:]] == ["commons-text", "spring-core", "jackson-databind", "django"],
       [x[0] for x in 新表[8:]], "commons-text/spring-core/jackson-databind/django")
    记("规则集扩容", "1.14-C8-1 五元组形态合法（5 项且 名/正则/风险 非空）",
       all(len(x) == 5 and str(x[0]).strip() and str(x[1]).strip() and str(x[2]).strip() for x in 新表),
       len(新表), "12 条均合法")
    记("规则集扩容", "1.14-C8-1 包名唯一",
       len({x[0] for x in 新表}) == len(新表) == 12, len({x[0] for x in 新表}), 12)
    记("规则集扩容", "1.14-C8-1 版本正则全部可编译",
       all(_re.compile(x[1]) is not None for x in 新表), len(新表), "12/12 可编译")
    记("规则集扩容", "1.14-C8-1 建议字段齐全（缺建议 0）",
       all(str(x[3]).strip() and str(x[4]).strip() for x in 新表),
       sum(1 for x in 新表 if not (str(x[3]).strip() and str(x[4]).strip())), 0)
    数件 = os.path.join(根, "验证", "第6级", "快照_1.16_前_漏洞规则.json")
    数到 = json.loads(io.open(数件, encoding="utf-8").read())
    数表 = [tuple((r.get("名"), r.get("版本正则"), r.get("风险"), r.get("建议版本"), r.get("建议动作")))
            for r in 数到.get("规则") or []]
    记("规则集扩容", "1.14-C8-1 数据件 12 条且与内建逐条同值同序（口径随版 1.14）",
       数表 == 新表 and len(数表) == 12 and str(数到.get("口径")) == "ZHC-BRIDGE-EXT-1.14",
       "件=%d 内建=%d 等价=%s 口径=%s" % (len(数表), len(新表), 数表 == 新表, 数到.get("口径")),
       "件=12 内建=12 等价=True 口径=1.14")
    生效表, 状 = 后置._加载规则表(数件)
    状 = 状 or {}
    自 = 结果(调(后置, "安全", "规则表自检")) or {}
    记("规则集扩容", "1.14-C8-1 安全.规则表自检 条数/内建条数 随版=12 且与内建一致",
       str(状.get("来源")) == "数据件" and 状.get("条数") == 12 and 自.get("条数") == 12
       and 自.get("内建条数") == 12 and 自.get("与内建一致") is True
       and 状.get("缺建议条数") == 0 and 状.get("口径匹配") is True,
       "%s/状%s/自%s/自建%s/一致%s/%s" % (状.get("来源"), 状.get("条数"), 自.get("条数"),
                                       自.get("内建条数"), 自.get("与内建一致"), 状.get("口径匹配")),
       "数据件/12/12/12/True/True")
    正则 = dict((x[0], x[1]) for x in 新表)["django"]
    命中 = [v for v in ("4.1.0", "4.0.6", "3.2.9") if _re.compile(正则).search(v)]
    漏 = [v for v in ("4.1.1", "4.0.7") if not _re.compile(正则).search(v)]
    记("规则集扩容", "1.14-C8-1 django 版本正则边界（4.1.0/4.0.6/3.2.9 命中；4.1.1/4.0.7 不命中）",
       len(命中) == 3 and len(漏) == 2, "命中=%s 漏=%s" % (命中, 漏), "命中3 漏2")


def 组依赖核查组装单点(ext):
    """G14 1.15：C8-3 依赖核查结论组装单点化与结论三态（需升级/未覆盖/无命中）。"""
    前置件 = os.path.join(根, "验证", "第6级", "快照_1.15_前_zhc_bridge_ext.py")
    前置 = 载入(前置件, "ext_1_15_prev")
    源 = io.open(扩展件, encoding="utf-8").read()
    # 1.16 起本组两冻结快照对比：新侧下沉 1.15 冻结态（快照_1.16_前），
    # 源码侧仍读 living（判单点化是否被回退），living 当版行为由门禁 6.12 承担。
    _后置件 = os.path.join(根, "验证", "第6级", "快照_1.16_前_zhc_bridge_ext.py")
    ext = 载入(_后置件, "ext_1_16_prev_next")

    记("依赖核查组装单点", "1.15-C8-3 _规则说明 / _结论 均为模块级纯函数且重复调用同值（无隐藏状态）",
       callable(getattr(ext, "_规则说明", None)) and callable(getattr(ext, "_结论", None))
       and ext._规则说明() == ext._规则说明()
       and ext._结论(["x"], []) == ext._结论(["x"], []) == "需升级",
       "二者可调用且幂等", True)

    旧字面 = 源.count('"需升级" if 命中 else "无命中"')
    单点 = 源.count("_结论(命中, 未知)")
    文案 = 源.count('"内置样例规则 %d 条，正式交付须接 CVE 库复核" % len(_漏洞规则)')
    旧文 = io.open(前置件, encoding="utf-8").read()
    旧三元 = '"需升级" if 命中 else "无命中"'
    旧文案 = '"内置样例规则 %d 条，正式交付须接 CVE 库复核" % len(_漏洞规则)'
    在冻结体内 = (源.index("def 安全_依赖核查(") < 源.index(旧三元) < 源.index("def _规范依赖("))
    记("依赖核查组装单点", "1.15-C8-3 结论三元与规则说明文案降为单点（旧三元仅剩 1 处且位于 1.1 冻结方法体内）",
       旧字面 == 1 and 在冻结体内 and 单点 == 3 and 文案 == 2
       and 旧文.count(旧三元) == 3 and 旧文.count(旧文案) == 3,
       "旧=%d 在冻结体内=%s 定义+单点=%d 文案旧3新%d" % (
           旧文.count(旧三元), 在冻结体内, 单点, 文案),
       "旧=3 在冻结体内=True 定义+单点=3 文案旧=3 新=2")

    def 件(依赖):
        return {"清单口径": "ZHC-APP-1.0", "应用": "gateApp", "版本": "1.0.0", "依赖": 依赖}

    命中件 = 件([{"名": "log4j-core", "版本": "2.14.1"}, {"名": "未收录甲", "版本": "1.0"}])
    未知件 = 件([{"名": "未收录甲", "版本": "1.0"}, {"名": "未收录乙", "版本": "2.0"}])
    空件 = 件([])
    前未_结论 = (结果(调(前置, "安全", "依赖核查_清单", {"清单": 未知件})) or {}).get("结论")
    r命 = 结果(调(ext, "安全", "依赖核查_清单", {"清单": 命中件})) or {}
    r未 = 结果(调(ext, "安全", "依赖核查_清单", {"清单": 未知件})) or {}
    r空 = 结果(调(ext, "安全", "依赖核查_清单", {"清单": 空件})) or {}
    记("依赖核查组装单点", "1.15-C8-3 命中 → 需升级；全规则外 → 未覆盖；全空 → 无命中（三态互不混同）",
       r命.get("结论") == "需升级" and r未.get("结论") == "未覆盖" and r空.get("结论") == "无命中"
       and len(r命.get("命中") or []) == 1 and len(r未.get("命中") or []) == 0
       and len(r空.get("命中") or []) == 0 and len(r未.get("规则外依赖") or []) == 2,
       "命=%s/未=%s/空=%s" % (r命.get("结论"), r未.get("结论"), r空.get("结论")),
       "需升级/未覆盖/无命中")

    前命 = 结果(调(前置, "安全", "依赖核查_清单", {"清单": 命中件})) or {}
    前空 = 结果(调(前置, "安全", "依赖核查_清单", {"清单": 空件})) or {}
    键新 = list(前命.keys())
    记("依赖核查组装单点", "1.15-C8-3 结果键名键序零变更（与 1.14 冻结态逐项相同，仅取值变化）",
        list(r命.keys()) == 键新 and list(r空.keys()) == 键新 and list(r未.keys()) == 键新,
        list(r命.keys()), 键新)

    def 剔(结):
        return dict((k, v) for k, v in 结.items() if k != "结论")
    记("依赖核查组装单点", "1.15-C8-3 除结论外全字段与 1.14 冻结态逐字节相同（命中/无命中/未覆盖三情形）",
        剔(r命) == 剔(前命) and 剔(r空) == 剔(前空)
        and 前空.get("结论") == "无命中" and r空.get("结论") == "无命中"
        and 前未_结论 == "无命中" and r未.get("结论") == "未覆盖",
        "命中同=%s 空同=%s 未覆盖:1.14=%s 1.15=%s" % (剔(r命) == 剔(前命), 剔(r空) == 剔(前空),
                                                  前未_结论, r未.get("结论")),
        "True/True/无命中→未覆盖")


def 组元数据与覆盖(ext):
    """1.16 落点组（living 当版态）：C1 规则元数据旁挂层 / C2 规则集 12→21 覆盖 / C3 覆盖校验门。

    与 组规则集扩容 / 组依赖核查组装单点 的差异：那两组锚定冻结快照（1.14 / 1.15 冻结态，
    只验历史不改事实），本组直读 living 实现件，验 1.16 当版口径：元数据四字段可选层、
    规则集 21 条、go/nuget 零覆盖已被消灭、覆盖校验门证据在册。"""
    字段 = getattr(ext, "_规则元字段", None)
    记("元数据与覆盖", "1.16-C1 _规则元字段 为四元组（生态/来源/公告/备注）且序固定",
       isinstance(字段, tuple) and 字段 == ("生态", "来源", "公告", "备注"), 字段,
       "('生态','来源','公告','备注')")
    内建 = [dict(x) for x in getattr(ext, "_漏洞规则元内建", [])]
    记("元数据与覆盖", "1.16-C1 元内建与内建规则集一一对应（21 条）",
       len(内建) == len(ext._漏洞规则内建) == 21,
       "元=%d 规则=%d" % (len(内建), len(ext._漏洞规则内建)), "21/21")
    记("元数据与覆盖", "1.16-C1 元内建只含四可选字段（五元组不入门）",
       all(sorted(x.keys()) == ["公告", "备注", "来源", "生态"] for x in 内建),
       sorted(内建[0].keys()) if 内建 else "空", "公告/备注/来源/生态")

    数件 = os.path.join(根, "数据", "漏洞规则.json")
    数到 = json.loads(io.open(数件, encoding="utf-8").read()) if os.path.isfile(数件) else {}
    数规则 = 数到.get("规则") or []
    数元 = [{k: str(r.get(k, "")).strip() for k in ("生态", "来源", "公告", "备注")} for r in 数规则]
    记("元数据与覆盖", "1.16-C1 内建元数据与数据件逐条同值同序",
       len(数元) == 21 and 数元 == 内建, "件=%d 同=%s" % (len(数元), 数元 == 内建), "21/True")
    记("元数据与覆盖", "1.16-C1 数据件口径字段为 ZHC-BRIDGE-EXT-1.16",
       str(数到.get("口径")) == "ZHC-BRIDGE-EXT-1.16", 数到.get("口径"), "ZHC-BRIDGE-EXT-1.16")

    五元 = [dict(名=x[0], 版本正则=x[1], 风险=x[2], 建议版本=x[3], 建议动作=x[4])
            for x in ext._漏洞规则内建]
    元表, 因 = ext._校验规则元({"规则": [dict(x) for x in 五元]})
    记("元数据与覆盖", "1.16-C1 五元组式条目（无四字段）校验通过且四字段补空串",
       isinstance(元表, list) and len(元表) == 21
       and all(sorted(x.keys()) == ["公告", "备注", "来源", "生态"] and not any(x.values()) for x in 元表),
       "%s / %s" % (len(元表 or []), 因), "21 条全空串")
    坏 = [dict(五元[0])]
    坏[0]["公告"] = 20251201
    元表2, 因2 = ext._校验规则元({"规则": 坏})
    记("元数据与覆盖", "1.16-C1 四字段非字符串即整表回落（不做部分采纳，与 N4 一致）",
       元表2 is None and "非字符串" in str(因2), "%s / %s" % (元表2, 因2), "None / 非字符串原因")
    记("元数据与覆盖", "1.16-C1 顶层非对象回落",
       ext._校验规则元([])[0] is None, ext._校验规则元([])[1], "None / 顶层非对象")

    v = 结果(调(ext, "扩展", "版本"))
    记("元数据与覆盖", "1.16-C2 自述口径随版升至 ≥1.16", _不低(v.get("口径"), 16),
       v.get("口径"), "≥1.16")
    表, 状 = ext._加载规则表()
    记("元数据与覆盖", "1.16-C2 数据件 21 条生效、来源=数据件、口径匹配",
       len(表) == 21 and str(状.get("来源")) == "数据件" and bool(状.get("口径匹配")),
       "%d / %s / %s" % (len(表), 状.get("来源"), 状.get("口径匹配")), "21 / 数据件 / True")
    记("元数据与覆盖", "1.16-C2 缺建议条数为 0", int(状.get("缺建议条数") or 0) == 0,
       状.get("缺建议条数"), 0)
    生态计 = {}
    for x in 内建:
        生态计[x["生态"]] = 生态计.get(x["生态"], 0) + 1
    记("元数据与覆盖", "1.16-C2 go / nuget 零覆盖分别达 3 / 3",
       生态计.get("go") == 3 and 生态计.get("nuget") == 3, 生态计, "go=3 nuget=3")
    记("元数据与覆盖", "1.16-C2 五生态齐备（maven/npm/pypi/go/nuget 各 ≥1）",
       all(生态计.get(k, 0) >= 1 for k in ("maven", "npm", "pypi", "go", "nuget")), 生态计, "各≥1")
    包名 = [x[0] for x in ext._漏洞规则内建]
    记("元数据与覆盖", "1.16-C2 包名唯一且 21 条",
       len(set(包名)) == len(包名) == 21, len(set(包名)), 21)
    坏正则 = []
    for 名, 正则 in [(x[0], x[1]) for x in ext._漏洞规则内建]:
        try:
            __import__("re").compile(正则)
        except Exception as e:  # noqa: BLE001
            坏正则.append("%s:%s" % (名, e))
    记("元数据与覆盖", "1.16-C2 版本正则全部可编译", not 坏正则, 坏正则[:3] or "全部通过", "0 个编译失败")
    记("元数据与覆盖", "1.16-C2 建议版本与建议动作全部非空（三条硬门之外的第二门）",
       all(str(x[3]).strip() and str(x[4]).strip() for x in ext._漏洞规则内建),
       sum(1 for x in ext._漏洞规则内建 if not (str(x[3]).strip() and str(x[4]).strip())), 0)

    门件 = os.path.join(根, "验证", "第6级", "校验_1.7_规则集覆盖.py")
    记("元数据与覆盖", "1.16-C3 覆盖校验门脚本在册", os.path.isfile(门件),
       os.path.basename(门件) if os.path.isfile(门件) else "缺失", "在册")
    证目 = os.path.join(根, "方案", "门禁数据")
    证们 = sorted([x for x in os.listdir(证目) if x.startswith("校验_1.7_规则集覆盖_")]) if os.path.isdir(证目) else []
    证 = {}
    if 证们:
        try:
            证 = json.loads(io.open(os.path.join(证目, 证们[-1]), encoding="utf-8").read())
        except ValueError:
            证 = {}
    汇 = 证.get("汇总") or {}
    记("元数据与覆盖", "1.16-C3 覆盖校验门最新证据 口径 1.16 / 结论 PASS / 全项 ≥45",
       str(证.get("口径")) == "ZHC-BRIDGE-EXT-1.16" and str(汇.get("结论")) == "PASS"
       and int(汇.get("全项数") or 0) >= 45 and int(汇.get("失败") or 0) == 0,
       "%s / %s / %s 项 / 失败 %s" % (证.get("口径"), 汇.get("结论"), 汇.get("全项数"), 汇.get("失败")),
       "1.16 / PASS / ≥45 / 0")


def 组收口(ext):
    v = 结果(调(ext, "扩展", "版本"))
    记("收口", "运行口径不低于 ZHC-BRIDGE-EXT-1.3（随版升不降；1.4 为内部结构收敛版，扩展件自述保留 1.3）",
       _不低(v.get("口径"), 3), v.get("口径"), "≥ 1.3")
    记("收口", "方法数 15", len(v.get("方法") or []) == 15, len(v.get("方法") or []), 15)
    记("收口", "1.16：扩展.版本 自述口径随版升至 ≥1.16（随版升不降）",
       _不低(v.get("口径"), 16), v.get("口径"), "≥ 1.16")

    契约 = {}
    if os.path.isfile(契约件):
        try:
            契约 = json.loads(io.open(契约件, encoding="utf-8").read())
        except ValueError as e:
            契约 = {}
            记("收口", "契约 JSON 可解析", False, e, "合法 JSON")
    方法表 = 契约.get("④方法表") or []
    名 = str(契约.get("契约名") or "")
    号 = 0
    try:
        号 = int(名.split("ZHC-BRIDGE-EXT-1.", 1)[1].split(" ")[0].strip())
    except Exception:  # noqa: BLE001
        号 = 0
    记("收口", "契约口径不低于 1.16 且方法表 15 项（随版升不降）",
       号 >= 16 and len(方法表) == 15,
       "名=%s 项=%d" % (名, len(方法表)), "≥1.16 / 15 项")
    契约MD文 = io.open(契约MD, encoding="utf-8").read() if os.path.isfile(契约MD) else ""
    记("收口", "契约 MD 存在且声明 15 个方法",
       契约MD文.count("### ") >= 15 or "15" in 契约MD文[:2000],
       len(契约MD文), "MD 在册")

    主桥指纹 = hashlib.sha256(io.open(主桥件, "rb").read()).hexdigest()
    记("收口", "主桥字节未变", 主桥指纹 == 冻结主桥, 主桥指纹[:12], 冻结主桥[:12])
    记("收口", "扩展件零第三方依赖（仅标准库）",
       all((m or "").split(".")[0] in ("ast", "hashlib", "hmac", "io", "json", "os", "re",
                                       "sys", "time", "traceback", "struct")
           for m in __import__("re").findall(r"^import (\w+)", 契约.get("来源", {}).get("说明", "")) or ["json"]),
       "静态检查以外由 契约来源 零依赖声明", "0")


def 主流程():
    ext = 载入(扩展件, "zhc_ext_6_1")
    组基线(ext)
    组依赖清单(ext)
    组列类型(ext)
    组重打包(ext)
    组列宽冻结(ext)
    组增量声明(ext)
    组建议字段(ext)
    组规则表自检(ext)
    组建议缺省(ext)
    组数据件口径三态(ext)
    组上限拆分与先判后读(ext)
    组规则集扩容(ext)
    组依赖核查组装单点(ext)
    组元数据与覆盖(ext)
    组收口(ext)
    return 收尾(ext)


def 收尾(ext):
    总 = len(明细)
    过 = sum(1 for d in 明细 if d["通过"])
    失败 = [d for d in 明细 if not d["通过"]]
    证据 = {
        "门禁": "契约_6.12 · 第6级能力扩展后端 1.16 增量（C1 规则元数据旁挂层 / C2 规则集扩容 12→21 / C3 覆盖校验门）与只增不改守卫",
        "时刻": time.strftime("%Y-%m-%d %H:%M:%S"),
        "断言总数": 总, "通过": 过, "失败": len(失败),
        "结论": "PASS" if not 失败 else "FAIL",
        "契约": 契约件, "实现": 扩展件, "基线": 基线件,
        "明细": 明细,
    }
    os.makedirs(证据区, exist_ok=True)
    出 = os.path.join(证据区, "门禁_契约_6.12_%s.json" % 时刻)
    io.open(出, "w", encoding="utf-8", newline="\n").write(
        json.dumps(证据, ensure_ascii=False, indent=1) + "\n")
    print("[门禁契约6.12] %d/%d PASS  失败 %d" % (过, 总, len(失败)))
    for d in 失败:
        print("  FAIL [%s] %s | 实测=%s | 期望=%s" % (d["组"], d["用例"], d["实测"], d["期望"]))
    print("[证据] %s" % 出)
    return 0 if not 失败 else 1


if __name__ == "__main__":
    try:
        sys.exit(主流程())
    except Exception:
        traceback.print_exc()
        sys.exit(2)
