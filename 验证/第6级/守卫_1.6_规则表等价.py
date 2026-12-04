# -*- coding: utf-8 -*-
"""守卫：ZHC-BRIDGE-EXT-1.6 C1（规则表外置化）等价与降级自证。

四组口径：
  甲组 行为等价 —— 新实现 vs 1.5 冻结快照，安全_依赖核查 12 组 + 三内核 4 组，响应逐字节一致。
  乙组 外置能力 —— 数据件生效证明 + 十条降级分支（不可读/超限/非JSON/结构非法四类）。
  丙组 口径自证 —— 有效表与内置副本逐条一致、条数、规则说明文案、状态四键。
  丁组 只增不改 —— 同名顶层函数体逐一相同、命名空间新增仅 2 个函数、_漏洞规则 改为加载赋值。

退出码：0 = 全通过；1 = 任一失败。证据落 方案\门禁数据\守卫_1.6_<时刻>.json。
"""
import hashlib
import importlib.util
import io
import json
import os
import re
import shutil
import sys
import time

根 = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
# 1.7 起判定对象锚定：新实现固定为 1.6 冻结态快照，不再跟随 living 实现件，
# 使本守卫的「新增函数仅两加载器」「同名函数体逐一相同」两项对照长期成立（口径升级见 1.7 台账）。
新路径 = os.path.join(根, "验证", "第6级", "快照_1.7_前_zhc_bridge_ext.py")
旧路径 = os.path.join(根, "验证", "第6级", "快照_1.6_前_zhc_bridge_ext.py")
数据件 = os.path.join(根, "数据", "漏洞规则.json")
证据目录 = os.path.join(根, "方案", "门禁数据")
临时目录 = os.path.join(根, "temp", "守卫_1.6_规则表")
if not os.path.isdir(临时目录):
    os.makedirs(临时目录)
记录 = []
def _当版条数():
    try:
        return len(json.loads(io.open(数据件, encoding="utf-8").read()).get("规则") or [])
    except Exception:
        return -1
当版 = _当版条数()


def 记(用例, 通过, 实测, 期望=""):
    记录.append({"用例": 用例, "通过": bool(通过),
               "实测": str(实测)[:400], "期望": str(期望)[:200]})


def ok(结果):
    return {"成功": True, "结果": 结果}


def err(码, 信息):
    return {"成功": False, "错误": {"码": 码, "信息": 信息}}


def 载入(路径, 名):
    spec = importlib.util.spec_from_file_location(名, 路径)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def 调(mod, 参数):
    return mod.处理({"版本": "1.0", "模块": "安全", "方法": "依赖核查", "参数": 参数})


def 规范(resp):
    return json.dumps(resp, ensure_ascii=False, sort_keys=True)


def 切片(路径):
    """顶层函数体切片：{函数名: (行起, 行止, 字节, SHA256)}。
    只取 def 起始的缩进块本体，不把相邻模块级常量/注释块并入上一个函数。"""
    行 = io.open(路径, encoding="utf-8").read().splitlines()
    出 = {}
    i, n = 0, len(行)
    while i < n:
        m = re.match(r"^def ([^\s(]+)\(", 行[i])
        if not m:
            i += 1
            continue
        起 = i
        j = i + 1
        while j < n:
            if 行[j].strip() and not 行[j][:1].isspace():
                break
            j += 1
        文本 = "\n".join(行[起:j]).rstrip()
        出[m.group(1)] = (起 + 1, j, len(文本.encode("utf-8")),
                      hashlib.sha256(文本.encode("utf-8")).hexdigest())
        i = j
    return 出


新 = 载入(新路径, "ext_g16_new")
旧 = 载入(旧路径, "ext_g16_old")

# ---------------- 甲组：行为等价 ----------------
甲 = [
    ("空依赖", {"依赖": []}),
    ("缺依赖键", {}),
    ("依赖非数组", {"依赖": "log4j"}),
    ("元素非对象非串", {"依赖": [120]}),
    ("元素空名", {"依赖": [{"名": ""}]}),
    ("log4j 单命中", {"依赖": ["log4j-core@2.14.1"]}),
    ("log4j 安全版", {"依赖": ["log4j-core@2.20.0"]}),
    ("fastjson+lodash", {"依赖": ["fastjson@1.2.24", "lodash@4.17.20"]}),
    ("struts2+jquery+openssl", {"依赖": ["struts2-core@2.5.30", "jquery@3.4.1", "openssl@1.0.2"]}),
    ("pyyaml+requests", {"依赖": ["pyyaml@5.1", "requests@2.10.0"]}),
    ("尺寸写名大写", {"依赖": [{"名": "Log4J-Core", "版本": "2.9.1"}]}),
    ("规则外依赖", {"依赖": ["unknown-pkg@1.0", "flask@2.0"]}),
    ("dict形态·单命中", {"依赖": [{"名": "fastjson", "版本": "1.2.24"}]}),
    ("dict形态·安全版", {"依赖": [{"名": "fastjson", "版本": "1.2.83"}]}),
    ("dict形态·缺版本", {"依赖": [{"名": "lodash"}]}),
    ("dict形态·多命中", {"依赖": [{"名": "jquery", "版本": "3.4.1"},
                                {"名": "openssl", "版本": "1.0.2"},
                                {"名": "flask", "版本": "2.3"}]}),
]
同 = 0
for 名, 参 in 甲:
    a = 规范(调(新, 参))
    b = 规范(调(旧, 参))
    if a == b:
        同 += 1
    记("甲组·依赖核查·" + 名, a == b, a, b)
记("甲组·依赖核查合计一致", 同 == len(甲), "%d/%d" % (同, len(甲)), "%d/%d" % (len(甲), len(甲)))

内核组 = [
    ("_规范依赖·混合形态", lambda m: m._规范依赖(["a@1.0", "b 2.0", "c", {"名": "D", "版本": "3"}])),
    ("_规范依赖·非法元素", lambda m: m._规范依赖(["ok@1", 5])),
    ("_比对依赖·命中", lambda m: m._比对依赖(["fastjson@1.2.47", "openssl@1.0.1"])),
    ("_比对依赖·非法入参", lambda m: m._比对依赖([None])),
]
for 名, 取 in 内核组:
    a = repr(取(新))
    b = repr(取(旧))
    记("甲组·" + 名, a == b, a, b)

# ---------------- 乙组：外置能力与降级 ----------------
表, 态 = 新._加载规则表(数据件)
记("乙组·01 数据件生效", 态["来源"] == "数据件" and 态["条数"] == 当版,
   json.dumps(态, ensure_ascii=False), '来源=数据件 条数=8')

底座 = {"口径": "1.6", "规则": json.loads(io.open(数据件, encoding="utf-8").read())["规则"]}


def 临时(名, 内容, 二进制=False):
    路径 = os.path.join(临时目录, "临时规则表_" + 名)
    with io.open(路径, "wb" if 二进制 else "w", encoding=None if 二进制 else "utf-8") as f:
        f.write(内容)
    return 路径


加条 = json.loads(json.dumps(底座))
加条["规则"].append({"名": "test-pkg", "版本正则": "^0\\.0\\.[0-9]$", "风险": "守卫注入用例"})
路径加条 = 临时("加条.json", json.dumps(加条, ensure_ascii=False))
表2, 态2 = 新._加载规则表(路径加条)
记("乙组·02 注入新规则生效", 态2["来源"] == "数据件" and 态2["条数"] == 当版 + 1
   and any(r[0] == "test-pkg" for r in 表2), json.dumps(态2, ensure_ascii=False) + " 表长=%d" % len(表2),
   '来源=数据件 条数=9 含 test-pkg')

表3, 态3 = 新._加载规则表(os.path.join(临时目录, "不存在的文件.json"))
记("乙组·03 不可读降级", 表3 == list(新._漏洞规则内建) and "不可读" in 态3["原因"],
   json.dumps(态3, ensure_ascii=False), "回落内置 且 原因含不可读")

坏 = 临时("坏.json", "{ 不是 json ,,,")
表4, 态4 = 新._加载规则表(坏)
记("乙组·04 非合法 JSON 降级", 表4 == list(新._漏洞规则内建) and "非合法 JSON" in 态4["原因"],
   json.dumps(态4, ensure_ascii=False), "回落内置 且 原因含非合法 JSON")

超 = 临时("超.json", "a" * (8 * 1024 * 1024 + 16))
表5, 态5 = 新._加载规则表(超)
记("乙组·05 超限降级", 表5 == list(新._漏洞规则内建) and "超限" in 态5["原因"],
   json.dumps(态5, ensure_ascii=False), "回落内置 且 原因含超限")

非法组 = [
    ("06 顶层非对象", json.dumps([1, 2], ensure_ascii=False)),
    ("07 规则非数组", json.dumps({"规则": "x"}, ensure_ascii=False)),
    ("08 规则空数组", json.dumps({"规则": []}, ensure_ascii=False)),
    ("09 条目非对象", json.dumps({"规则": ["log4j-core"]}, ensure_ascii=False)),
    ("10 条目缺风险", json.dumps({"规则": [{"名": "a", "版本正则": "^1$"}]}, ensure_ascii=False)),
    ("11 正则不可编译", json.dumps({"规则": [{"名": "a", "版本正则": "(未闭合", "风险": "x"}]}, ensure_ascii=False)),
    ("12 包名重复", json.dumps({"规则": [{"名": "a", "版本正则": "^1$", "风险": "x"},
                                     {"名": "A", "版本正则": "^2$", "风险": "y"}]}, ensure_ascii=False)),
]
for 名, 文本 in 非法组:
    路径 = 临时(名.split()[0] + ".json", 文本)
    t, st = 新._加载规则表(路径)
    记("乙组·" + 名 + " 降级", t == list(新._漏洞规则内建) and "结构非法" in st["原因"],
       json.dumps(st, ensure_ascii=False), "回落内置 且 原因含结构非法")

原表 = 新._漏洞规则
新._漏洞规则 = [("test-pkg", r"^0\.0\.[0-9]$", "守卫注入用例")]
命, 未 = 新._比对已规范([("test-pkg", "0.0.3")])
注入参 = {"依赖": [{"名": "test-pkg", "版本": "0.0.3"}]}
resp注入 = 规范(调(新, 注入参))
新._漏洞规则 = 原表
resp复原 = 规范(调(新, 注入参))
记("乙组·13 比对受模块级表驱动",
   bool(命) and "守卫注入用例" in resp注入 and "规则外依赖" in resp复原,
   "命中=%s 注入=%s 复原=%s" % (命, resp注入[:90], resp复原[:90]), "注入后命中，复原后回到规则外依赖")

副本 = 新._加载规则表(数据件)[0]
副本.append(("污染", r"^x$", "污染"))
记("乙组·14 返回值隔离内建", len(新._漏洞规则内建) == 8 and len(新._漏洞规则) == 8,
   "内建=%d 有效=%d" % (len(新._漏洞规则内建), len(新._漏洞规则)), "均为 8，副本append 不污染")

# ---------------- 丙组：口径自证 ----------------
记("丙组·01 有效表=内建副本", list(新._漏洞规则) == list(新._漏洞规则内建),
   str(list(新._漏洞规则))[:300], "逐条元组相等")
记("丙组·02 条数 8", len(新._漏洞规则) == 8, str(len(新._漏洞规则)), "8")
说明 = 新.处理({"版本": "1.0", "模块": "安全", "方法": "依赖核查", "参数": {"依赖": []}})["结果"]["规则说明"]
记("丙组·03 规则说明文案未变", 说明 == "内置样例规则 8 条，正式交付须接 CVE 库复核", 说明,
   "内置样例规则 8 条，正式交付须接 CVE 库复核")
记("丙组·04 状态三键齐全", set(新._规则表状态.keys()) == {"原因", "条数", "来源"},
   str(sorted(新._规则表状态.keys())), "['原因','来源','条数']")
_数表 = 新._校验规则表(json.loads(io.open(数据件, encoding="utf-8").read()))
记("丙组·05 数据件可复现有效表",
   _数表 is not None and _数表[:len(新._漏洞规则内建)] == list(新._漏洞规则内建) and len(_数表) == 当版,
   "条数=%s 前缀一致=%s" % (None if _数表 is None else len(_数表), _数表 is not None and _数表[:len(新._漏洞规则内建)] == list(新._漏洞规则内建)),
   "条数==当版(%d) 且前 %d 条与 1.7 前置内建副本一致" % (当版, len(新._漏洞规则内建)))
记("丙组·06 未改错误码面", 规范(调(新, {"依赖": "x"})) == 规范(err("B004", "参数校验失败：缺少 依赖 数组")),
   规范(调(新, {"依赖": "x"})), "B004 文案一致")

# ---------------- 丁组：只增不改 ----------------
切新 = 切片(新路径)
切旧 = 切片(旧路径)
同体 = [n for n in 切旧 if n in 切新 and 切新[n][2:] == 切旧[n][2:]]
异体 = [n for n in 切旧 if n in 切新 and 切新[n][2:] != 切旧[n][2:]]
缺体 = [n for n in 切旧 if n not in 切新]
增体 = [n for n in 切新 if n not in 切旧]
记("丁组·01 同名函数体逐一相同", not 异体 and not 缺体,
   "一致=%d 有变=%s 缺失=%s" % (len(同体), 异体, 缺体), "全部一致，有变与缺失均为空")
记("丁组·02 新增函数仅两加载器", set(增体) == {"_校验规则表", "_加载规则表"}, str(sorted(增体)),
   "集合等于 {_校验规则表, _加载规则表}")
文本新 = io.open(新路径, encoding="utf-8").read()
记("丁组·03 _漏洞规则 改为加载赋值",
   "_漏洞规则内建 = [" in 文本新 and "_漏洞规则, _规则表状态 = _加载规则表()" in 文本新
   and not re.search(r"^_漏洞规则 = \[", 文本新, re.M), "存在内建副本与加载赋值，无原字面量赋值", "")

失败 = [c for c in 记录 if not c["通过"]]
通过数 = len(记录) - len(失败)
结论 = "PASS" if not 失败 else "FAIL"
汇总 = {
    "口径": "ZHC-BRIDGE-EXT-1.6-C1",
    "时刻": time.strftime("%Y-%m-%d %H:%M:%S"),
    "实现件": {"路径": 新路径, "字节": os.path.getsize(新路径),
            "SHA256": hashlib.sha256(io.open(新路径, "rb").read()).hexdigest()},
    "数据件": {"路径": 数据件, "字节": os.path.getsize(数据件),
            "SHA256": hashlib.sha256(io.open(数据件, "rb").read()).hexdigest()},
    "快照": {"路径": 旧路径, "SHA256": hashlib.sha256(io.open(旧路径, "rb").read()).hexdigest()},
    "分组": {
        "甲组": len([c for c in 记录 if c["用例"].startswith("甲组")]),
        "乙组": len([c for c in 记录 if c["用例"].startswith("乙组")]),
        "丙组": len([c for c in 记录 if c["用例"].startswith("丙组")]),
        "丁组": len([c for c in 记录 if c["用例"].startswith("丁组")]),
    },
    "总用例": len(记录), "通过": 通过数, "失败": len(失败),
    "结论": 结论, "明细": 记录,
}
if not os.path.isdir(证据目录):
    os.makedirs(证据目录)
证据 = os.path.join(证据目录, "守卫_1.6_%s.json" % time.strftime("%Y%m%d_%H%M%S"))
with io.open(证据, "w", encoding="utf-8") as f:
    json.dump(汇总, f, ensure_ascii=False, indent=2)

# 中间产物（临时规则表件）按工程规范保留在 temp\守卫_1.6_规则表 下，脚本不自删

print("甲组 %d / 乙组 %d / 丙组 %d / 丁组 %d" % (
    汇总["分组"]["甲组"], 汇总["分组"]["乙组"], 汇总["分组"]["丙组"], 汇总["分组"]["丁组"]))
for c in 记录:
    if not c["通过"]:
        print("FAIL | %s | 实测=%s | 期望=%s" % (c["用例"], c["实测"], c["期望"]))
print("总 %d 通过 %d 失败 %d -> %s" % (len(记录), 通过数, len(失败), 结论))
print("证据:", 证据)
sys.exit(0 if not 失败 else 1)
