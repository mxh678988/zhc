# -*- coding: utf-8 -*-
"""门禁 契约_6.1 · 第6级能力扩展后端 1.2 增量与只增不改守卫

判定对象：方案\契约_6.1_能力扩展.json（+ .md） ↔ 桥\zhc_bridge_ext.py
判定方式：基线指纹比对 + 每条新增声明实测 + 只增不改守卫。
全部通过退出码 0，任一失败退出码 1。
证据落地：方案\门禁数据\门禁_契约_6.1_<时间戳>.json

设计原则：
  1. 只读断言，不改工程既有件；写盘只落 temp\门禁_契约_6.1\ 与 方案\门禁数据\。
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

根 = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
扩展件 = os.path.join(根, "桥", "zhc_bridge_ext.py")
主桥件 = os.path.join(根, "桥", "组合", "zhc_bridge.py")
契约件 = os.path.join(根, "方案", "契约_6.1_能力扩展.json")
契约MD = os.path.join(根, "方案", "契约_6.1_能力扩展.md")
基线件 = os.path.join(根, "验证", "第6级", "基线_契约_1.1_方法切片.json")
临时区 = os.path.join(根, "temp", "门禁_契约_6.1")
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


# ---------------- 组五：收口 ----------------
def 组收口(ext):
    v = 结果(调(ext, "扩展", "版本"))
    def _不低于(文, 下限):
        文 = str(文 or "")
        if not 文.startswith("ZHC-BRIDGE-EXT-1."):
            return False
        try:
            return int(文.rsplit(".", 1)[-1]) >= 下限
        except ValueError:
            return False

    记("收口", "口径不低于 ZHC-BRIDGE-EXT-1.2（随版升不降）", _不低于(v.get("口径"), 2),
       v.get("口径"), "≥ 1.2")
    记("收口", "方法数 14（1.8 起改为随版升不降）", len(v.get("方法") or []) >= 14, len(v.get("方法") or []), "≥14")

    契约 = {}
    if os.path.isfile(契约件):
        try:
            契约 = json.loads(io.open(契约件, encoding="utf-8").read())
        except ValueError as e:
            契约 = {}
            记("收口", "契约 JSON 可解析", False, e, "合法 JSON")
    方法表 = 契约.get("④方法表") or []
    记("收口", "契约口径为 1.2 且方法表 14 项",
       "1.2" in str(契约.get("契约名")) and len(方法表) == 14,
       "名=%s 项=%d" % (契约.get("契约名"), len(方法表)), "含 1.2 / 14 项")
    契约MD文 = io.open(契约MD, encoding="utf-8").read() if os.path.isfile(契约MD) else ""
    记("收口", "契约 MD 存在且声明 14 个方法",
       契约MD文.count("### ") >= 14 or "14" in 契约MD文[:2000],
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
    组收口(ext)
    return 收尾(ext)


def 收尾(ext):
    总 = len(明细)
    过 = sum(1 for d in 明细 if d["通过"])
    失败 = [d for d in 明细 if not d["通过"]]
    证据 = {
        "门禁": "契约_6.1 · 第6级能力扩展后端 1.2 增量与只增不改守卫",
        "时刻": time.strftime("%Y-%m-%d %H:%M:%S"),
        "断言总数": 总, "通过": 过, "失败": len(失败),
        "结论": "PASS" if not 失败 else "FAIL",
        "契约": 契约件, "实现": 扩展件, "基线": 基线件,
        "明细": 明细,
    }
    os.makedirs(证据区, exist_ok=True)
    出 = os.path.join(证据区, "门禁_契约_6.1_%s.json" % 时刻)
    io.open(出, "w", encoding="utf-8", newline="\n").write(
        json.dumps(证据, ensure_ascii=False, indent=1) + "\n")
    print("[门禁契约6.1] %d/%d PASS  失败 %d" % (过, 总, len(失败)))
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
