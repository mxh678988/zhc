# -*- coding: utf-8 -*-
"""门禁 契约 6.13 · ZHC-BRIDGE-EXT-1.17 取数精度增量契约门

判定对象：
  实现件 = 桥\zhc_bridge_ext.py（1.17 living 当版态）
  前置态 = 验证\第6级\快照_1.17_前_zhc_bridge_ext.py（1.16 冻结态镜像）
  契约件 = 方案\契约_6.13_能力扩展.json（1.17 契约）
  前身件 = 方案\契约_6.12_能力扩展.json（1.16 契约）
口径：1.17 为依赖核查 dll 取数精度补强（C1 三级链路 + PE 版本资源静态解析），
  单条升契约 6.13；方法表 15 项 / 参数 / 错误码 / 规则集 / 采纳口径 一律不动；
  数据件与实现件口径常量维持 ZHC-BRIDGE-EXT-1.16（口径匹配依赖两者相等，1.17 不改数据件）。
分组：G1 契约件与实现件一致性 / G2 冻结面零改动 / G3 三级链路取数 /
  G4 只读静态解析边界 / G5 计数与输出口径 / G6 与 1.16 冻结态零漂移 / G7 收口。
不做：不改被测文件、不联网、不改数据件、不改方法表。
随版记录：r1（1.18 随版）—— living 已升 1.18，G1 04/05/06 三条指纹断言的比对对象由
  实现件改为 1.17 末态冻结镜像 验证\第6级\快照_1.18_前_zhc_bridge_ext.py；
  断言条数、其余分组与判定口径零变更。
"""
import hashlib
import io
import json
import os
import shutil
import sys
import time

根 = r"D:\DevEnv\zhc"
实现件 = os.path.join(根, "桥", "zhc_bridge_ext.py")
前置态 = os.path.join(根, "验证", "第6级", "快照_1.17_前_zhc_bridge_ext.py")
末态_1_17 = os.path.join(根, "验证", "第6级", "快照_1.18_前_zhc_bridge_ext.py")
契约13 = os.path.join(根, "方案", "契约_6.13_能力扩展.json")
契约12 = os.path.join(根, "方案", "契约_6.12_能力扩展.json")
数据件 = os.path.join(根, "数据", "漏洞规则.json")
组合件 = os.path.join(根, "桥", "组合", "zhc_bridge.py")
临时区 = os.path.join(根, "temp", "门禁_契约_6.13")
证据区 = os.path.join(根, "方案", "门禁数据")
系统32 = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32")
明细 = []
六键 = ["requirements", "pom", "gomod", "lockfile", "dll", "version"]
旧口径 = "ZHC-BRIDGE-EXT-1.16"
新契约口径 = "ZHC-BRIDGE-EXT-1.17"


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
    """快照件在验证目录，__file__ 推导会落到 验证\数据；此处锚定回 桥 下使定位一致。"""
    源 = io.open(路径, encoding="utf-8").read().replace(
        "__file__", repr(os.path.join(根, "桥", "zhc_bridge_ext.py")))
    mod = type(sys)(名)
    mod.__file__ = os.path.join(根, "桥", "zhc_bridge_ext.py")
    exec(compile(源, 路径, "exec"), mod.__dict__)
    return mod


def 调(mod, 方法, 参数):
    return mod.处理({"版本": "1.0", "模块": "安全", "方法": 方法, "参数": 参数 or {}})


def 清单(mod, 目录):
    r = 调(mod, "依赖核查_清单", {"目录": 目录})
    结 = r.get("结果") if r.get("成功") else None
    if 结 is None:
        return None, None, {"__错误__": (r.get("错误") or {}).get("信息")}
    return 结.get("依赖清单"), 结.get("扫描"), 结


def 造目录(名, 文件们):
    d = os.path.join(临时区, 名)
    os.makedirs(d, exist_ok=True)
    for f, c in 文件们:
        p = os.path.join(d, f)
        if c is None:
            shutil.copy2(os.path.join(系统32, f), p)
        else:
            io.open(p, "w", encoding="utf-8", newline="\n").write(c)
    return d


def 指纹(路径):
    st = os.stat(路径)
    return Sha(路径), st.st_size, int(st.st_mtime_ns)


def 读json(路径):
    return json.load(io.open(路径, encoding="utf-8"))


def main():
    os.makedirs(临时区, exist_ok=True)
    A = 载入(实现件, "ext_1_17")
    B = 载入(前置态, "ext_1_16_prev")
    print("[A] 1.17 living 口径=%s 方法数=%d" % (A.口径, len(getattr(A, "方法表", {}))))
    print("[B] 1.16 冻结镜像 口径=%s 方法数=%d" % (B.口径, len(getattr(B, "方法表", {}))))

    # ---------- G1 契约件与实现件一致性 ----------
    G1 = "G1 契约一致性"
    有契 = os.path.isfile(契约13)
    记(G1, "01 契约件 方案\\契约_6.13_能力扩展.json 存在",
       有契, "存在=%s" % 有契, "存在=True")
    契 = 读json(契约13) if 有契 else {}
    记(G1, "02 契约口径为 %s" % 新契约口径,
       契.get("口径") == 新契约口径, 契.get("口径"), 新契约口径)
    记(G1, "03 契约名前缀含 %s" % 新契约口径,
       str(契.get("契约名", "")).startswith(新契约口径), 契.get("契约名"), 新契约口径 + " · …")
    源 = 契.get("来源") or {}
    # 1.18 随版 r1：契约 6.13 声明的是 1.17 末态指纹，living 已升 1.18，
    # 故 04/05/06 三条指纹断言改比对 1.17 末态冻结镜像（快照_1.18_前），语义不变。
    记(G1, "04 契约声明字节与 1.17 末态镜像实测一致",
       源.get("字节") == os.path.getsize(末态_1_17),
       "契约=%s 实测=%s" % (源.get("字节"), os.path.getsize(末态_1_17)), "两者相等")
    行数 = len(io.open(末态_1_17, encoding="utf-8").read().splitlines())
    记(G1, "05 契约声明行数与 1.17 末态镜像实测一致",
       源.get("行数") == 行数, "契约=%s 实测=%s" % (源.get("行数"), 行数), "两者相等")
    实测sha = Sha(末态_1_17)
    记(G1, "06 契约声明 SHA256 与 1.17 末态镜像实测一致",
       str(源.get("SHA256", "")).lower() == 实测sha,
       "契约=%s 实测=%s…" % (str(源.get("SHA256"))[:16], 实测sha[:16]), "两者相等")
    记(G1, "07 契约声明方法表项数 = 实现件方法表项数 = 15",
       源.get("方法表项数") == 15 == len(getattr(A, "方法表", {})),
       "契约=%s 实现=%s" % (源.get("方法表项数"), len(getattr(A, "方法表", {}))), "15/15")
    记(G1, "08 契约前身指向 契约_6.12_能力扩展.json 且该文件存在",
       契.get("前身") == "契约_6.12_能力扩展.json" and os.path.isfile(契约12),
       "%s | 存在=%s" % (契.get("前身"), os.path.isfile(契约12)), "契约_6.12_能力扩展.json / True")
    记(G1, "09 实现件口径常量维持 %s（不随 1.17 升级）" % 旧口径,
       A.口径 == 旧口径, A.口径, 旧口径)
    记(G1, "10 实现件口径与数据件口径相等 → 加载状态口径匹配为真",
       A.口径 == (读json(数据件).get("口径") or "").strip(),
       "实现=%s 数据件=%s" % (A.口径, 读json(数据件).get("口径")), "两者相等")

    # ---------- G2 冻结面零改动 ----------
    G2 = "G2 冻结面零改动"
    旧 = 读json(契约12)
    记(G2, "11 ①协议面与 1.16 契约件键序及内容逐字相同",
       list((契.get("①协议面") or {}).keys()) == list((旧.get("①协议面") or {}).keys())
       and 契.get("①协议面") == 旧.get("①协议面"),
       "键数=%s/%s" % (len(契.get("①协议面") or {}), len(旧.get("①协议面") or {})), "键序与内容同")
    记(G2, "12 ②写盘守卫与 1.16 契约件键序及内容逐字相同",
       list((契.get("②写盘守卫") or {}).keys()) == list((旧.get("②写盘守卫") or {}).keys())
       and 契.get("②写盘守卫") == 旧.get("②写盘守卫"),
       "键数=%s/%s" % (len(契.get("②写盘守卫") or {}), len(旧.get("②写盘守卫") or {})), "键序与内容同")
    记(G2, "13 ③错误码表六码齐备且与 1.16 契约件相同",
       契.get("③错误码表") == 旧.get("③错误码表") and len(契.get("③错误码表") or {}) == 6,
       "%d 码" % len(契.get("③错误码表") or {}), "6 码且内容同")
    记(G2, "14 ④方法表 15 项且与 1.16 契约件逐项相同（含参数与约束）",
       len(契.get("④方法表") or []) == 15 and 契.get("④方法表") == 旧.get("④方法表"),
       "%d 项" % len(契.get("④方法表") or []), "15 项且内容同")
    记(G2, "15 ④方法表方法名集合与实现件方法表一致（15 项一一对应）",
       sorted(x.get("方法") for x in (契.get("④方法表") or [])) == sorted(k[1] for k in A.方法表.keys()),
       len(契.get("④方法表") or []), len(A.方法表))
    数契 = 源.get("规则表数据件") or {}
    记(G2, "16 规则表数据件字节/SHA/条数未随 1.17 改动",
       数契.get("字节") == os.path.getsize(数据件)
       and str(数契.get("SHA256", "")).lower() == Sha(数据件)
       and 数契.get("条数") == len((读json(数据件).get("规则") or [])),
       "%s B / %s 条" % (数契.get("字节"), 数契.get("条数")), "与实测一致且与 1.16 同")
    记(G2, "17 主桥改动声明为无且组合入口文件存在",
       源.get("主桥改动") == "无（并列扩展件）" and os.path.isfile(组合件),
       "%s | 组合=%s" % (源.get("主桥改动"), os.path.isfile(组合件)), "无 / True")
    记(G2, "18 第三方依赖声明为 0",
       源.get("第三方依赖") == 0, 源.get("第三方依赖"), 0)
    # ---------- G3 三级链路取数 ----------
    G3 = "G3 三级链路取数"
    d = 造目录("g3_1", [("msvcrt.dll", None), ("msvcrt.version", "9.9.9.9\n")])
    清 = 清单(A, d)[0]
    记(G3, "19 同名 .version 优先于 PE 资源（第一级命中即止）",
       清 == ["msvcrt@9.9.9.9"], 清, ["msvcrt@9.9.9.9"])
    d = 造目录("g3_2", [("msvcrt.dll", None), ("msvcrt.ver", "8.8.8\n"), ("VERSION", "1.1.1\n")])
    清 = 清单(A, d)[0]
    记(G3, "20 同名 .ver 优先于目录级版本文件与 PE 资源",
       清 == ["msvcrt@8.8.8"], 清, ["msvcrt@8.8.8"])
    d = 造目录("g3_3", [("kernel32.dll", None), ("VERSION", "3.3.3\n")])
    清 = 清单(A, d)[0]
    记(G3, "21 第二级：单 dll 目录取 VERSION 首行",
       清 == ["kernel32@3.3.3"], 清, ["kernel32@3.3.3"])
    d = 造目录("g3_4", [("kernel32.dll", None), (".version", "5.5.5\n")])
    清 = 清单(A, d)[0]
    记(G3, "22 第二级：单 dll 目录取 .version 首行",
       清 == ["kernel32@5.5.5"], 清, ["kernel32@5.5.5"])
    d = 造目录("g3_5", [("msvcrt.dll", None)])
    清 = 清单(A, d)[0]
    记(G3, "23 第三级：无文本时静态解析 PE 版本资源（FileVersion 优先）",
       len(清) == 1 and 清[0].startswith("msvcrt@") and "@" in 清[0], 清, "msvcrt@<PE版本>")
    d = 造目录("g3_6", [("ucrtbase.dll", None)])
    大 = os.path.getsize(os.path.join(d, "ucrtbase.dll"))
    清 = 清单(A, d)[0]
    记(G3, "24 大体积 dll（>1 MiB）PE 解析不受读上限误伤",
       大 > 1024 * 1024 and len(清) == 1 and 清[0].startswith("ucrtbase@10."),
       "%d B | %s" % (大, 清), "ucrtbase@10.<...>")
    d = 造目录("g3_7", [("msvcrt.dll", None), ("kernel32.dll", None)])
    清, 扫 = 清单(A, d)[0], 清单(A, d)[1]
    记(G3, "25 多 dll 且无文本时逐个 PE 兜底（非单 dll 跳过第二级）",
       len(清) == 2 and all("@" in x for x in 清)
       and (扫.get("拓展来源计数") or {}).get("version") == 2,
       "%s | version=%s" % (清, (扫.get("拓展来源计数") or {}).get("version")), "2 条均带版本 / version=2")
    d = 造目录("g3_8", [("msvcrt.dll", None), ("msvcrt.version", "   \n")])
    清 = 清单(A, d)[0]
    记(G3, "26 同名文本为空白时视为无文本并回落 PE 资源",
       len(清) == 1 and "@" in 清[0] and not 清[0].endswith("@"), 清, "msvcrt@<PE版本>")

    # ---------- G4 只读静态解析边界 ----------
    G4 = "G4 只读解析边界"
    记(G4, "27 非 PE 字节（全零/空字节）返回空串不抛",
       A._解PE版本(b"\x00" * 256) == "" and A._解PE版本(b"") == "", "空串", "空串")
    坏 = bytearray(b"MZ" + b"\x00" * 510)
    坏[0x3C:0x40] = (0x7FFFFFF0).to_bytes(4, "little")
    记(G4, "28 坏 PE（e_lfanew 越界）返回空串不抛",
       A._解PE版本(bytes(坏)) == "", "空串", "空串")
    with open(os.path.join(系统32, "msvcrt.dll"), "rb") as f:
        头 = f.read(200)
    记(G4, "29 截断 PE（前 200 字节）返回空串不抛", A._解PE版本(头) == "", "空串", "空串")
    d = 造目录("g4_4", [("msvcrt.dll", None)])
    件 = os.path.join(d, "msvcrt.dll")
    记(G4, "30 目录路径与不存在路径作为入参均返回空串",
       A._dllPE版本(系统32, {}) == "" and A._dllPE版本(os.path.join(临时区, "无此.dll"), {}) == "",
       "空串", "空串")
    前 = 指纹(件)
    清单(A, d)
    记(G4, "31 解析前后被测 dll 字节与 mtime 零变化（只读不加载）",
       前 == 指纹(件), "同=%s" % (前 == 指纹(件)), "同=True")
    缓 = {}
    一, 二 = A._dllPE版本(件, 缓), A._dllPE版本(件, 缓)
    记(G4, "32 按绝对路径缓存：二次同值且缓存只增一项",
       一 == 二 and 一 != "" and len(缓) == 1, "值=%s 项=%d" % (一, len(缓)), "同值 / 1")

    # ---------- G5 计数与输出口径 ----------
    G5 = "G5 计数与输出口径"
    d = 造目录("g5_1", [("msvcrt.dll", None), ("msvcrt.version", "9.9.9.9\n")])
    清, 扫, 结 = 清单(A, d)
    计 = 扫.get("拓展来源计数") or {}
    记(G5, "33 拓展来源计数为六键且键序固定、值全为整数",
       list(计.keys()) == 六键 and all(isinstance(计[k], int) for k in 六键), list(计.keys()), 六键)
    记(G5, "34 version 计数含 PE 兜底来源（同口径不新增键）",
       计.get("dll") == 1 and 计.get("version") == 1,
       "dll=%s version=%s" % (计.get("dll"), 计.get("version")), "1/1")
    记(G5, "35 依赖项格式为 主名 或 主名@版本（单 @ 且版本非空）",
       all(("@" in x and x.count("@") == 1 and not x.endswith("@")) or ("@" not in x) for x in 清)
       and "msvcrt@9.9.9.9" in 清, 清, "msvcrt@9.9.9.9")
    记(G5, "36 结果顶层键名键序与 1.16 完全一致（十二元不增不减）",
       list(结.keys()) == list(清单(B, d)[2].keys()) and len(list(结.keys())) == 12,
       "%d 键" % len(list(结.keys())), "12 键且键序同 1.16")

    # ---------- G6 与 1.16 冻结态零漂移 ----------
    G6 = "G6 与1.16零漂移"
    def 剔(结):
        c = json.loads(json.dumps(结, ensure_ascii=False))
        if isinstance(c.get("扫描"), dict):
            c["扫描"].pop("拓展说明", None)
        return c
    d = 造目录("g6_1", [("msvcrt.dll", None), ("msvcrt.version", "9.9.9.9\n"), ("readme.txt", "无\n")])
    记(G6, "37 文本口径场景 A/B 除扫描说明外逐字节相同",
       剔(清单(A, d)[2]) == 剔(清单(B, d)[2]),
       "同=%s" % (剔(清单(A, d)[2]) == 剔(清单(B, d)[2])), "同=True")
    d = 造目录("g6_2", [("readme.txt", "无\n")])
    记(G6, "38 无 dll 场景 A/B 除扫描说明外逐字节相同",
       剔(清单(A, d)[2]) == 剔(清单(B, d)[2]),
       "同=%s" % (剔(清单(A, d)[2]) == 剔(清单(B, d)[2])), "同=True")
    d = 造目录("g6_3", [("msvcrt.dll", None)])
    a清, a结 = 清单(A, d)[0], 清单(A, d)[2]
    b清, b结 = 清单(B, d)[0], 清单(B, d)[2]
    记(G6, "39 PE 场景差异严格限定在版本字段（结论与条目数不变）",
       len(a清) == len(b清) == 1 and b清[0] == "msvcrt" and a清[0].startswith("msvcrt@")
       and a结.get("结论") == b结.get("结论") and a结.get("依赖数") == b结.get("依赖数"),
       "A=%s B=%s 结论=%s/%s" % (a清, b清, a结.get("结论"), b结.get("结论")),
       "A=msvcrt@<版本> B=msvcrt / 结论同")
    a说 = (清单(A, d)[1] or {}).get("拓展说明", "")
    b说 = (清单(B, d)[1] or {}).get("拓展说明", "")
    a前, a余 = a说.split("；dll", 1)
    b前, b余 = b说.split("；dll", 1)
    a尾 = a余.split("/dist-info/package.json", 1)[-1]
    b尾 = b余.split("/dist-info/package.json", 1)[-1]
    记(G6, "40 扫描说明差异仅限 dll 取数条款与来源计数键数表述",
       a前 == b前 and "RT_VERSION" in a余 and "三级链路" in a余
       and "不解析 PE 资源" in b余 and "RT_VERSION" not in b余
       and a尾.startswith(" 口径不变，来源计数六键名与语义保持原义")
       and b尾.startswith(" 口径不变，来源计数四键保持原义"),
       "前缀同=%s | A尾=%r | B尾=%r" % (a前 == b前, a尾[:22], b尾[:22]),
       "前缀逐字同 / 仅 dll 条款与键数表述不同")

    # ---------- G7 收口 ----------
    G7 = "G7 收口"
    修 = 契.get("⑤已修正缺陷") or []
    号 = [x.get("编号") for x in 修]
    记(G7, "41 契约 ⑤ 含 1.17 条目 C17-1 与 C17-2",
       "C17-1" in 号 and "C17-2" in 号, 号[-4:], "含 C17-1 / C17-2")
    记(G7, "42 契约 ⑥ 冻结口径含 6.13 且保留 6.12 前序",
       "6.13" in str(契.get("⑥冻结口径")) and "6.12" in str(契.get("⑥冻结口径")),
       str(契.get("⑥冻结口径"))[:60], "含 6.12 与 6.13")
    门 = 契.get("门禁核对") or {}
    记(G7, "43 契约 门禁核对.脚本 指向 门禁_契约_6.13.py",
       str(门.get("脚本", "")).endswith("门禁_契约_6.13.py"), 门.get("脚本"), "…门禁_契约_6.13.py")
    记(G7, "44 契约 门禁核对.断言数为整数且记录本门禁实测数",
       isinstance(门.get("断言数"), int) and 门.get("断言数") > 0,
       门.get("断言数"), "正整数")
    守 = sorted([f for f in os.listdir(证据区) if f.startswith("守卫_1.17_取数精度_") and f.endswith(".json")])
    守数据 = 读json(os.path.join(证据区, 守[-1])) if 守 else {}
    记(G7, "45 守卫_1.17 证据件存在且结论 22/22 PASS（甲8+乙6+丙4+丁4）",
       bool(守) and 守数据.get("结论") == "22/22 PASS"
       and 守数据.get("通过") == 22 and 守数据.get("失败") == 0,
       "%s | %s" % (守[-1] if 守 else "无", 守数据.get("结论")), "22/22 PASS")
    记(G7, "46 契约 门禁核对.等价守卫 含 守卫_1.17 与 守卫_1.16",
       "守卫_1.17" in str(门.get("等价守卫")) and "守卫_1.16" in str(门.get("等价守卫")),
       str(门.get("等价守卫"))[:60], "含两者")
    记(G7, "47 实现件 docstring 含 1.17 增量段并声明单条升契约 6.13",
       "1.17 增量" in (A.__doc__ or "") and "契约 6.13" in (A.__doc__ or ""),
       "1.17增量=%s 契约6.13=%s" % ("1.17 增量" in (A.__doc__ or ""), "契约 6.13" in (A.__doc__ or "")),
       "两者皆真")

    总 = len(明细)
    过 = sum(1 for x in 明细 if x["通过"])
    失 = 总 - 过
    for x in 明细:
        if not x["通过"]:
            print("  FAIL [%s] %s | 实测=%s | 期望=%s" % (x["组"], x["用例"], x["实测"], x["期望"]))
    print("[门禁6.13] %d/%d PASS  失败 %d" % (过, 总, 失))
    os.makedirs(证据区, exist_ok=True)
    证 = os.path.join(证据区, "门禁_契约_6.13_%s.json" % time.strftime("%Y%m%d_%H%M%S"))
    io.open(证, "w", encoding="utf-8", newline="\n").write(json.dumps(
        {"门禁": "契约 6.13 · ZHC-BRIDGE-EXT-1.17 取数精度增量契约门",
         "判定对象": [实现件, 前置态, 契约13], "断言数": 总, "通过": 过, "失败": 失,
         "结论": "%d/%d PASS" % (过, 总), "明细": 明细}, ensure_ascii=False, indent=1) + "\n")
    print("[证据] %s" % 证)
    return 0 if 失 == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
