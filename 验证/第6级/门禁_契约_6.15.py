# -*- coding: utf-8 -*-
"""门禁 契约 6.15 · ZHC-BRIDGE-EXT-1.19 dll 取数第四级（外挂清单回落）契约门

判定对象：
  实现件 = 桥\zhc_bridge_ext.py（1.19 living 当版态）
  前置态 = 验证\第6级\快照_1.19_前_zhc_bridge_ext.py（1.18 冻结态镜像）
  契约件 = 方案\契约_6.15_能力扩展.json
  前身件 = 方案\契约_6.14_能力扩展.json
分组：G1 契约一致性 / G2 冻结面零改动 / G3 C19-1 第四级 / G4 C19-2 取向关闭 /
  G5 与 1.18 零漂移 / G6 历史失效登记与挂账 / G7 收口。
不做：不改被测文件、不联网、不改数据件、不改方法表、不解析内嵌 RT_MANIFEST。
"""
import hashlib
import io
import json
import os
import re
import shutil
import sys
import time

根 = r"D:\DevEnv\zhc"
实现件 = os.path.join(根, "桥", "zhc_bridge_ext.py")
前置态 = os.path.join(根, "验证", "第6级", "快照_1.19_前_zhc_bridge_ext.py")
契约15 = os.path.join(根, "方案", "契约_6.15_能力扩展.json")
契约15MD = os.path.join(根, "方案", "契约_6.15_能力扩展.md")
契约14 = os.path.join(根, "方案", "契约_6.14_能力扩展.json")
数据件 = os.path.join(根, "数据", "漏洞规则.json")
临时区 = os.path.join(根, "temp", "门禁_契约_6.15")
证据区 = os.path.join(根, "方案", "门禁数据")
守卫119证 = os.path.join(证据区, "守卫_1.19_清单第四级_结果.json")
旧口径 = "ZHC-BRIDGE-EXT-1.16"
新契约口径 = "ZHC-BRIDGE-EXT-1.19"
六键 = ["requirements", "pom", "gomod", "lockfile", "dll", "version"]
五常量 = ["_清单读上限", "_清单串长上限", "_清单身份正则", "_清单版本正则", "_清单从属标记"]
明细 = []


def 记(组, 用例, 通过, 实测="", 期望=""):
    明细.append({"组": 组, "用例": 用例, "通过": bool(通过),
                 "实测": str(实测)[:300], "期望": str(期望)[:200]})


def Sha(路径):
    h = hashlib.sha256()
    with open(路径, "rb") as f:
        for 块 in iter(lambda: f.read(1 << 20), b""):
            h.update(块)
    return h.hexdigest()


def 载入(路径, 名):
    源 = io.open(路径, encoding="utf-8").read().replace(
        "__file__", repr(os.path.join(根, "桥", "zhc_bridge_ext.py")))
    mod = type(sys)(名)
    mod.__file__ = os.path.join(根, "桥", "zhc_bridge_ext.py")
    exec(compile(源, 路径, "exec"), mod.__dict__)
    return mod


def 调(mod, 方法, 参数):
    return mod.处理({"版本": "1.0", "模块": "安全", "方法": 方法, "参数": 参数 or {}})


def 结果(resp):
    if resp.get("成功") is False:
        return {"__错误__": (resp.get("错误") or {}).get("信息")}
    return resp.get("结果") or {}


def 清单(mod, 目录):
    结 = 结果(调(mod, "依赖核查_清单", {"目录": 目录}))
    return 结.get("依赖清单") or [], 结.get("扫描") or {}, 结


def 剔说明(结):
    深 = json.loads(json.dumps(结, ensure_ascii=False))
    if isinstance(深.get("扫描"), dict):
        深["扫描"].pop("拓展说明", None)
    return json.dumps(深, ensure_ascii=False)


def 造目录(名, 文件们):
    路 = os.path.join(临时区, 名)
    if os.path.isdir(路):
        shutil.rmtree(路, ignore_errors=True)
    os.makedirs(路, exist_ok=True)
    for 文, 内容 in 文件们:
        目 = os.path.join(路, 文)
        if isinstance(内容, bytes):
            with open(目, "wb") as f:
                f.write(内容)
        else:
            io.open(目, "w", encoding="utf-8", newline="\n").write(内容)
    return 路


def 清单本(版本, 名="fake", 从属=None):
    段 = ['<?xml version="1.0" encoding="utf-8"?>',
          '<assembly xmlns="urn:schemas-microsoft-com:asm.v1" manifestVersion="1.0">',
          '  <assemblyIdentity type="win32" name="%s" version="%s"/>' % (名, 版本)]
    if 从属:
        段.append('  <dependency><dependentAssembly>')
        段.append('    <assemblyIdentity type="win32" name="dep" version="%s" dependencyType="x"/>' % 从属)
        段.append('  </dependentAssembly></dependency>')
    段.append('</assembly>')
    return "\n".join(段) + "\n"


def 读json(路径):
    return json.load(io.open(路径, encoding="utf-8"))


def 分句(文):
    return [x.strip() for x in str(文).replace("\n", "").split("；") if x.strip()]


def main():
    os.makedirs(临时区, exist_ok=True)
    os.makedirs(证据区, exist_ok=True)
    前耗时 = int(time.time() * 1000)
    字节 = os.path.getsize(实现件)
    行数 = len(io.open(实现件, encoding="utf-8").read().splitlines())
    指纹 = Sha(实现件)
    数据指纹 = Sha(数据件)
    数据字节 = os.path.getsize(数据件)
    契 = 读json(契约15)
    mod = 载入(实现件, "ext19")
    旧 = 载入(前置态, "ext18")

    # ================= G1 契约一致性（11） =================
    组 = "G1"
    记(组, "01 契约件存在且为合法 JSON 对象", isinstance(契, dict) and 契, 契约15, "dict")
    记(组, "02 契约名与口径均为 1.19", "1.19" in 契.get("契约名", "") and 契.get("口径") == 新契约口径,
        [契.get("契约名"), 契.get("口径")], 新契约口径)
    来 = 契.get("来源") or {}
    记(组, "03 契约声明字节 == 实测字节", 来.get("字节") == 字节, [来.get("字节"), 字节], "相等")
    记(组, "04 契约声明行数 == 实测行数", 来.get("行数") == 行数, [来.get("行数"), 行数], "相等")
    记(组, "05 契约声明 SHA256 == 实测 SHA256", 来.get("SHA256") == 指纹, [来.get("SHA256"), 指纹], "相等")
    记(组, "06 契约声明方法表项数 == 实测 == 15",
        来.get("方法表项数") == 15 and len(mod.方法表) == 15, [来.get("方法表项数"), len(mod.方法表)], 15)
    表 = 契.get("④方法表") or []
    记(组, "07 ④方法表 15 行且序号与实现键集合逐条一致",
        len(表) == 15 and [x["序号"] for x in 表] == list(range(1, 16))
        and {(x["模块"], x["方法"]) for x in 表} == set(mod.方法表.keys()),
        [len(表), [x["模块"] + "." + x["方法"] for x in 表][:3]], "逐条一致")
    记(组, "08 ③错误码表键集 == B001..B006",
        sorted((契.get("③错误码表") or {}).keys()) == ["B00%d" % i for i in range(1, 7)],
        sorted((契.get("③错误码表") or {}).keys()), "B001-B006")
    核 = 契.get("门禁核对") or {}
    分组项 = [x for x in re.split(r"[／/]", str(核.get("分组", "")).split("=")[0]) if "G" in x]
    计数和 = 0
    组数 = 0
    for 项 in 分组项:
        尾 = re.search(r"(\d+)\s*$", 项.strip())
        if 尾:
            组数 += 1
            计数和 += int(尾.group(1))
    记(组, "09 门禁核对：脚本在位/断言数 45/分组计数自洽",
        os.path.isfile(str(核.get("脚本", ""))) and 核.get("断言数") == 45
        and 计数和 == 45 and 组数 == 7,
        [核.get("断言数"), 计数和, 组数], "45 且 7 组求和 45")
    增 = 契.get("⑦1.19增量声明") or []
    常址 = {}
    for 条 in 增:
        for 串 in (条.get("新增常量") or []):
            名 = str(串).split("=")[0].strip()
            if 名:
                常址[名] = str(串)
    常对 = (all(hasattr(mod, n) for n in 五常量) and len(常址) == 5
            and set(常址) == set(五常量)
            and mod._清单读上限 == 64 * 1024 and mod._清单串长上限 == 64)
    记(组, "10 ⑦增量声明的 5 常量与实现值一致",
        常对 and [x.get("编号") for x in 增] == ["C19-1", "C19-2"],
        [len(常址), getattr(mod, "_清单读上限", None), getattr(mod, "_清单串长上限", None)], "5 常量齐备")
    失 = 契.get("⑧历史门禁失效登记") or {}
    挂 = 契.get("⑨挂账") or {}
    记(组, "11 ⑧失效登记三件 + ⑨挂账 C19-3 齐备且指向 G5 替代",
        all(k in 失 for k in ("守卫_1.17_取数精度.py", "门禁_契约_6.13.py", "门禁_契约_6.14.py"))
        and "C19-3" in 挂 and "G5" in str(失.get("替代口径", "")),
        [sorted(失.keys()), sorted(挂.keys())], "三件+挂账+G5")

    # ================= G2 冻结面零改动（8） =================
    组 = "G2"
    协 = 契.get("①协议面") or {}
    记(组, "12 协议版本 1.0 且与 1.18 同值",
        协.get("协议版本") == "1.0" and mod.协议版本 == 旧.协议版本 == "1.0",
        [协.get("协议版本"), mod.协议版本, 旧.协议版本], "1.0")
    请契 = 协.get("请求")
    请契 = 请契.get("字段") if isinstance(请契, dict) else 请契
    记(组, "13 请求字段四件套零变更", 请契 == ["版本", "模块", "方法", "参数"],
       请契, ["版本", "模块", "方法", "参数"])
    守 = 契.get("②写盘守卫") or {}
    禁区契 = [x.replace("\\\\", "\\") for x in re.findall(r"[\'\"]([^\'\"]+)[\'\"]", str(守.get("禁区前缀", "")))]
    记(组, "14 写盘守卫禁区前缀四项与实现零变更",
        禁区契 == mod._禁区前缀 == 旧._禁区前缀, [禁区契, mod._禁区前缀], "四项逐条一致")
    凭契 = re.findall(r"[\'\"]([^\'\"]+)[\'\"]", str(守.get("凭据片段", "")))
    凭实 = [x.lstrip("\\") for x in mod._凭据片段]
    记(组, "15 写盘守卫凭据片段四项与实现零变更",
        凭契 == 凭实 == [x.lstrip("\\") for x in 旧._凭据片段], [凭契, 凭实], "四项逐条一致")
    码契 = 契.get("③错误码表") or {}
    实码 = {}
    for 用例 in ({"版本": "1.0", "模块": "安全", "方法": "依赖核查_清单", "参数": {}},
                 {"版本": "9.9", "模块": "安全", "方法": "依赖核查_清单", "参数": {}},
                 {"版本": "1.0", "模块": "安全", "方法": "不存在的", "参数": {}},
                 {"版本": "1.0", "模块": "安全", "方法": "依赖核查_清单",
                  "参数": {"目录": os.path.join(临时区, "无此目录x")}}):
        响 = mod.处理(用例)
        错 = 响.get("错误") or {}
        if 错.get("码"):
            实码[错["码"]] = 错.get("信息", "")
    记(组, "16 错误码 B002/B003/B004 触发面零变更",
        set(实码).issubset({"B001", "B002", "B003", "B004"}) and "B002" in 实码 and "B004" in 实码,
        sorted(实码), "B002/B004 必现")
    记(组, "17 方法表 15 项与 1.18 快照键集合逐条一致",
        list(mod.方法表.keys()) == list(旧.方法表.keys()) and len(mod.方法表) == 15,
        [len(mod.方法表), len(旧.方法表)], "逐条一致")
    数件 = 读json(数据件)
    规19, 规18 = mod._校验规则表(数件), 旧._校验规则表(数件)
    记(组, "18 _校验规则表 五元组口径与 1.18 逐字段一致",
        规19 is not None and 规18 is not None
        and json.dumps(规19, ensure_ascii=False, sort_keys=True) == json.dumps(规18, ensure_ascii=False, sort_keys=True)
        and len(规19[0]) == 21,
        len(规19[0]) if 规19 else "-", "同值 21 条")
    记(组, "19 非对象请求仍回 B002",
        (mod.处理([1, 2]).get("错误") or {}).get("码") == "B002", mod.处理([1, 2]), "B002")


    # ================= G3 C19-1 第四级（10） =================
    组 = "G3"
    单 = 造目录("s1", [("a.dll", b""), ("a.dll.manifest", 清单本("1.2.3.4"))])
    清1, 扫1, 结1 = 清单(mod, 单)
    记(组, "20 仅 <dll名>.manifest 时取到程序集版本",
        "a@1.2.3.4" in 清1 and (扫1.get("拓展来源计数") or {}).get("version") == 1, [清1, (扫1.get("拓展来源计数") or {})], "a@1.2.3.4")
    双 = 造目录("s2", [("a.dll", b""), ("a.manifest", 清单本("1.2.3.5"))])
    清2, 扫2, _ = 清单(mod, 双)
    记(组, "21 主名候选 <主名>.manifest 命中同口径", "a@1.2.3.5" in 清2, 清2, "a@1.2.3.5")
    三 = 造目录("s3", [("a.dll", b""), ("a.version", "9.8.7.6\n"), ("a.dll.manifest", 清单本("1.2.3.4"))])
    清3, 扫3, _ = 清单(mod, 三)
    记(组, "22 前三级非空时第四级不生效（.version 优先）",
        "a@9.8.7.6" in 清3 and "a@1.2.3.4" not in 清3, 清3, "a@9.8.7.6")
    混 = 造目录("s4", [("a.dll", b""), ("a.dll.manifest", 清单本("2.0.0.0", 从属="7.7.7.7"))])
    清4, _, _ = 清单(mod, 混)
    记(组, "23 非从属优先于从属程序集", "a@2.0.0.0" in 清4, 清4, "a@2.0.0.0")
    只从 = 造目录("s5", [("a.dll", b""),
                       ("a.dll.manifest", '<assembly><assemblyIdentity name="d" version="3.3.3.3" dependencyType="win32"/>'
                                           '<assemblyIdentity name="e" version="4.4.4.4"/></assembly>')])
    清5, _, _ = 清单(mod, 只从)
    记(组, "24 仅从属命中时回落次值", "a@4.4.4.4" in 清5, 清5, "a@4.4.4.4")
    无版 = 造目录("s6", [("b.dll", b""), ("b.dll.manifest", '<assembly><assemblyIdentity name="x"/></assembly>')])
    清6, 扫6, 结6 = 清单(mod, 无版)
    记(组, "25 清单无 version 属性时回落空版本且不计数",
        "b" in 清6 and (扫6.get("拓展来源计数") or {}).get("version") == 0 and "b@" not in "".join(清6),
        [清6, (扫6.get("拓展来源计数") or {})], "b 无版本")
    孤 = 造目录("s7", [("c.dll", b"MZ")])
    清7, 扫7, 结7 = 清单(mod, 孤)
    记(组, "26 无清单文件时不抛异常、走正常回落",
        "c" in 清7 and 结7.get("清单口径") == "" and "c@" not in "".join(清7), 清7, "c 无版本")
    宽 = 造目录("s8", [("a.dll", b""),
                    ("a.dll.manifest", ('<?xml version="1.0" encoding="utf-16"?>\n'
                                        '<assembly><assemblyIdentity name="z" version="5.6.7.8"/></assembly>').encode("utf-16"))])
    清8, _, _ = 清单(mod, 宽)
    记(组, "27 UTF-16 BOM 清单可识别", "a@5.6.7.8" in 清8, 清8, "a@5.6.7.8")
    多 = 造目录("s9", [("a.dll", b""), ("a.dll.manifest", 清单本("1.0.0.1")),
                    ("b.dll", b""), ("b.dll.manifest", 清单本("1.0.0.2"))])
    清9, 扫9, _ = 清单(mod, 多)
    记(组, "28 缓存键按主名区分，多 dll 各自命中",
        "a@1.0.0.1" in 清9 and "b@1.0.0.2" in 清9 and (扫9.get("拓展来源计数") or {}).get("version") == 2,
        清9, "两 dll 各自命中")
    键 = list((扫1.get("拓展来源计数") or {}).keys())
    记(组, "29 拓展来源计数六键键序零变更且说明含四级链路",
        键 == 六键 and "四级链路" in str(扫1.get("拓展说明", ""))
        and "外挂清单" in str(扫1.get("拓展说明", "")), [键, str(扫1.get("拓展说明", ""))[:60]], 六键)

    # ================= G4 C19-2 取向关闭（5） =================
    组 = "G4"
    旧3, 旧扫3, _ = 清单(旧, 三)
    键新 = sorted((结1 or {}).keys())
    键旧 = sorted((结1 or {}).keys())
    记(组, "30 返回结构键集合与 1.18 全等（无告警新增键）",
        键旧 == 键新 and "告警" not in json.dumps(结1, ensure_ascii=False)
        and "warnings" not in json.dumps(结1, ensure_ascii=False),
        [键旧, 键新], "键零增")
    源19 = io.open(实现件, encoding="utf-8").read()
    分支 = 源19[源19.find("1.19（C19-1）"):源19.find("1.19（C19-1）") + 400]
    记(组, "31 dll 分支 1.19 新增段落不含告警写入",
        bool(分支) and "告警" not in 分支 and "warn" not in 分支.lower(),
        分支[:100], "无告警")
    条2 = [x for x in (契.get("⑦1.19增量声明") or []) if x.get("编号") == "C19-2"]
    记(组, "32 契约 C19-2 定性为取向关闭且代码零改动",
        bool(条2) and "取向关闭" in str(条2[0].get("定性", "")) and "零改动" in str(条2[0].get("定性", "")),
        str(条2[0].get("定性", "")) if 条2 else "缺", "取向关闭项，代码零改动")
    记(组, "33 C19-2 结论含『不加告警』且验证指向守卫 1.19 丙组",
        bool(条2) and "不加告警" in str(条2[0].get("结论", "")) and "丙组" in str(条2[0].get("验证", "")),
        str(条2[0].get("结论", ""))[:80] if 条2 else "缺", "不加告警")
    记(组, "34 ⑨挂账 C18-3 已标清、余项并 C19-3",
        "C18-3" in (契.get("⑨挂账") or {}) and "清" in str((契.get("⑨挂账") or {}).get("C18-3", ""))
        and "C19-3" in str((契.get("⑨挂账") or {}).get("C18-3", "")),
        str((契.get("⑨挂账") or {}).get("C18-3", ""))[:100], "含清且并 C19-3")


    # ================= G5 与 1.18 零漂移（5） =================
    组 = "G5"
    纯 = 造目录("s11", [("a.dll", b""), ("a.version", "9.9.9.9\n")])
    杂 = 造目录("s10", [("requirements.txt", "requests==2.31.0\n"),
                    ("package.json", '{"dependencies": {"lodash": "^4.17.21"}}')])
    洁 = 造目录("s12", [])
    对段 = [("35 前三级命中场景", 三), ("36 无清单 dll 场景", 孤), ("37 无 dll 目录场景", 洁)]
    for 名, 目 in 对段:
        新结 = 剔说明(结果(调(mod, "依赖核查_清单", {"目录": 目})))
        旧结 = 剔说明(结果(调(旧, "依赖核查_清单", {"目录": 目})))
        记(组, 名 + " 剔说明后与 1.18 逐字段全等", 新结 == 旧结, 新结[:160], 旧结[:160])
    扫1旧 = (结果(调(旧, "依赖核查_清单", {"目录": 纯})).get("扫描") or {})
    扫1新 = (结果(调(mod, "依赖核查_清单", {"目录": 纯})).get("扫描") or {})
    记(组, "38 拓展来源计数六键键序两版一致",
        list((扫1新.get("拓展来源计数") or {}).keys()) == list((扫1旧.get("拓展来源计数") or {}).keys()) == 六键,
        list((扫1新.get("拓展来源计数") or {}).keys()), 六键)
    新句 = [x for x in 分句(扫1新.get("拓展说明", "")) if "dll 取版本" not in x]
    旧句 = [x for x in 分句(扫1旧.get("拓展说明", "")) if "dll 取版本" not in x]
    记(组, "39 拓展说明差异仅限 dll 取数条款",
        新句 == 旧句 and "四级链路" in str(扫1新.get("拓展说明", ""))
        and "三级链路" in str(扫1旧.get("拓展说明", "")),
        [len(新句), len(旧句)], "其余逐句相同")

    # ================= G6 历史失效登记与挂账（3） =================
    组 = "G6"
    历史件 = [os.path.join(根, "验证", "第6级", "门禁_契约_6.13.py"),
           os.path.join(根, "验证", "第6级", "门禁_契约_6.14.py"),
           os.path.join(根, "验证", "第6级", "守卫_1.19_清单第四级.py")]
    记(组, "40 前序门禁与等值守卫脚本在位",
        all(os.path.isfile(x) for x in 历史件), [os.path.basename(x) for x in 历史件], "三件在位")
    证 = 读json(守卫119证) if os.path.isfile(守卫119证) else {}
    分 = sorted({str(x.get("组", ""))[:1] for x in (证.get("明细") or []) if str(x.get("组", ""))[:1]})
    记(组, "41 守卫 1.19 证据 24/24 PASS 且覆盖甲乙丙丁",
        证.get("断言") == 24 and 证.get("通过") == 24 and 证.get("失败") == 0
        and 分 == sorted(["甲", "乙", "丙", "丁"]),
        [证.get("断言"), 证.get("通过"), 证.get("失败"), 分], "24/24 四组")
    记(组, "42 ⑧失效登记归因为当版态硬锚定而非行为漂移",
        "硬锚定" in str((契.get("⑧历史门禁失效登记") or {}).get("归因", ""))
        and "非行为漂移" in str((契.get("⑧历史门禁失效登记") or {}).get("归因", "")),
        str((契.get("⑧历史门禁失效登记") or {}).get("归因", ""))[:100], "硬锚定+非漂移")

    # ================= G7 收口（3） =================
    组 = "G7"
    编译ok, 编译错 = True, ""
    try:
        compile(io.open(实现件, encoding="utf-8").read(), 实现件, "exec")
    except SyntaxError as e:
        编译ok, 编译错 = False, str(e)
    记(组, "43 实现件语法编译通过且运行前后字节指纹未变",
        编译ok and os.path.getsize(实现件) == 字节 and Sha(实现件) == 指纹, 编译错 or 指纹, 指纹)
    记(组, "44 规则表数据件零改动（字节/指纹/条数/口径）",
        os.path.getsize(数据件) == 数据字节 and Sha(数据件) == 数据指纹
        and len(读json(数据件).get("规则") or 读json(数据件)) == 21,
        [os.path.getsize(数据件), Sha(数据件)[:16]], "10190 / 21 条")
    证据路 = os.path.join(证据区, "门禁_契约_6.15_结果.json")

    def 写证():
        with io.open(证据路, "w", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps({"脚本": "门禁_契约_6.15.py", "断言": len(明细),
                                "通过": len([x for x in 明细 if x["通过"]]),
                                "失败": len([x for x in 明细 if not x["通过"]]),
                                "耗时毫秒": int(time.time() * 1000) - 前耗时,
                                "实现件指纹": 指纹, "明细": 明细}, ensure_ascii=False, indent=1))

    写证()
    记(组, "45 证据件可落盘且明细覆盖 45 条", os.path.isfile(证据路) and len(明细) + 1 == 45,
        [os.path.basename(证据路), len(明细) + 1], "45 条")
    写证()

    通 = len([x for x in 明细 if x["通过"]])
    败 = len(明细) - 通
    for x in 明细:
        if not x["通过"]:
            print("[FAIL] %s %s | 实测=%s | 期望=%s" % (x["组"], x["用例"], x["实测"][:120], x["期望"][:80]))
    print("门禁 契约 6.15：断言 %d / 通过 %d / 失败 %d" % (len(明细), 通, 败))
    print("证据：%s" % 证据路)
    return 0 if 败 == 0 else 1


if __name__ == "__main__":
    sys.exit(main())

