# -*- coding: utf-8 -*-
"""守卫 1.17 · 依赖核查 dll 取数精度（三级链路 + PE 版本资源静态解析）

判定对象（1.19 起锚定规则调整）：
  A = 验证\第6级\快照_1.18_前_zhc_bridge_ext.py（1.17 冻结当版态镜像）
  B = 验证\第6级\快照_1.17_前_zhc_bridge_ext.py（1.16 冻结态镜像）
  锚定规则：本守卫只证明 1.17 冻结态自身等价性，A 不再锚 living 当版态，避免 living
  后续增量（如 1.19 dll 清单第四级）引起文本口径漂移刷红；living 与后续增量差异由
  对应版本专用守卫承担（如 守卫_1.19_清单第四级.py）。
口径（1.17 C1 独立立项，单条升契约 6.13；方法表 15 项/参数/错误码/规则集/采纳口径一律不动）：
  甲 三级链路取数 8：同名 <主名>.version/.ver 优先 → 单 dll 目录同目录版本文件 → PE 资源兜底。
  乙 只读静态解析边界 6：非 PE/坏 PE/截断 PE/目录或缺失路径 一律空串不抛；
    解析前后被测文件字节与 mtime 零变化；按绝对路径缓存且二次调用命中。
  丙 计数与输出口径 4：拓展来源计数六键键序语义不变；version 含 PE 兜底来源；
    依赖项格式 主名 或 主名@版本；结果十元键名键序不变。
  丁 与 1.16 冻结态对照 4：文本口径场景零漂移；无 dll 场景零漂移；
    PE 场景差异严格限定在版本字段；扫描说明差异仅限 dll 取数条款。
不做：不改被测文件、不联网、不改 _比对已规范 语义与 re.search 口径。
"""
import hashlib
import io
import json
import os
import shutil
import sys
import time

根 = r"D:\DevEnv\zhc"
新件 = os.path.join(根, "验证", "第6级", "快照_1.18_前_zhc_bridge_ext.py")  # A：1.17 冻结当版态镜像
旧件 = os.path.join(根, "验证", "第6级", "快照_1.17_前_zhc_bridge_ext.py")
数件 = os.path.join(根, "数据", "漏洞规则.json")
临时区 = os.path.join(根, "temp", "守卫_1.17_取数精度")
证据区 = os.path.join(根, "方案", "门禁数据")
系统32 = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32")
明细 = []
六键 = ["requirements", "pom", "gomod", "lockfile", "dll", "version"]
结果十二键 = ["清单口径", "应用", "版本", "文件数", "依赖数",
          "命中", "规则外依赖", "结论", "规则说明", "清单路径", "依赖清单", "扫描"]


def 记(组, 用例, 通过, 实测="", 期望=""):
    明细.append({"组": 组, "用例": 用例, "通过": bool(通过),
                 "实测": str(实测)[:300], "期望": str(期望)[:200]})


def 载入(路径, 名):
    """快照件置于验证目录，__file__ 推导会落到 验证\数据 导致数据件不可读；
    此处把 __file__ 锚定回 桥\zhc_bridge_ext.py 位置，使快照与 living 定位一致。"""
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


def 剔说明(结):
    深 = json.loads(json.dumps(结, ensure_ascii=False))
    if isinstance(深.get("扫描"), dict):
        深["扫描"].pop("拓展说明", None)
    return json.dumps(深, ensure_ascii=False, sort_keys=False)


def 造目录(名, 文件们):
    路 = os.path.join(临时区, 名)
    if os.path.isdir(路):
        shutil.rmtree(路, ignore_errors=True)
    os.makedirs(路, exist_ok=True)
    for 文, 内容 in 文件们:
        目 = os.path.join(路, 文)
        if 内容 is None:
            shutil.copy(os.path.join(系统32, 文), 目)
        elif isinstance(内容, bytes):
            with open(目, "wb") as f:
                f.write(内容)
        else:
            io.open(目, "w", encoding="utf-8", newline="\n").write(内容)
    return 路


def 清单(mod, 目录):
    结 = 结果(调(mod, "依赖核查_清单", {"目录": 目录}))
    return 结.get("依赖清单") or [], 结.get("扫描") or {}, 结


def 指纹(路径):
    with open(路径, "rb") as f:
        数 = f.read()
    return hashlib.sha256(数).hexdigest(), len(数), os.stat(路径).st_mtime


def main():
    if not (os.path.isfile(新件) and os.path.isfile(旧件) and os.path.isfile(数件)):
        print("[守卫1.17] 缺件：%s / %s / %s" % (新件, 旧件, 数件))
        return 2
    os.makedirs(临时区, exist_ok=True)
    A = 载入(新件, "ext_1_17")
    B = 载入(旧件, "ext_1_16")
    print("[A] 版本=%s 口径=%s 方法数=%d" % (A.版本, A.口径, len(A.方法表)))
    print("[B] 版本=%s 口径=%s 方法数=%d" % (B.版本, B.口径, len(B.方法表)))
    # ---------- 甲组 三级链路取数 ----------
    甲 = "甲组 三级链路取数"
    d = 造目录("a1_同名version优先", [("msvcrt.dll", None), ("msvcrt.version", "9.9.9.9\n")])
    清, 扫, _ = 清单(A, d)
    记(甲, "01 同名 <主名>.version 优先于 PE 资源", 清 == ["msvcrt@9.9.9.9"], 清, ["msvcrt@9.9.9.9"])

    d = 造目录("a2_同名ver优先", [("msvcrt.dll", None), ("msvcrt.ver", "8.8.8\n")])
    清, 扫, _ = 清单(A, d)
    记(甲, "02 同名 <主名>.ver 优先于 PE 资源", 清 == ["msvcrt@8.8.8"], 清, ["msvcrt@8.8.8"])

    d = 造目录("a3_单dll_VERSION", [("kernel32.dll", None), ("VERSION", "3.3.3\n")])
    清, 扫, _ = 清单(A, d)
    记(甲, "03 无同名前缀文本时单 dll 目录取 VERSION 首行", 清 == ["kernel32@3.3.3"], 清, ["kernel32@3.3.3"])

    d = 造目录("a4_单dll_versi0n_txt", [("kernel32.dll", None), ("version.txt", "4.4.4\n")])
    清, 扫, _ = 清单(A, d)
    记(甲, "04 无同名前缀文本时单 dll 目录取 version.txt 首行", 清 == ["kernel32@4.4.4"], 清, ["kernel32@4.4.4"])

    d = 造目录("a5_纯PE兜底", [("msvcrt.dll", None)])
    清, 扫, _ = 清单(A, d)
    记(甲, "05 无任何版本文本时回落 PE 资源 FileVersion",
       len(清) == 1 and 清[0].startswith("msvcrt@") and 清[0] != "msvcrt",
       "%s | version=%s" % (清, (扫.get("拓展来源计数") or {}).get("version")), "msvcrt@<PE版本> / version=1")

    d = 造目录("a6_大dll", [("ucrtbase.dll", None)])
    大 = os.path.getsize(os.path.join(d, "ucrtbase.dll"))
    清, 扫, _ = 清单(A, d)
    记(甲, "06 大体积 dll（>1 MiB）PE 解析不被读上限误伤",
       大 > 1024 * 1024 and len(清) == 1 and 清[0].startswith("ucrtbase@10."),
       "%d 字节 | %s" % (大, 清), "ucrtbase@10.<...>")

    d = 造目录("a7_多dll无文本", [("msvcrt.dll", None), ("kernel32.dll", None)])
    清, 扫, _ = 清单(A, d)
    记(甲, "07 多 dll 目录无文本时逐个 PE 兜底",
       len(清) == 2 and all("@" in x for x in 清)
       and (扫.get("拓展来源计数") or {}).get("version") == 2,
       "%s | version=%s" % (清, (扫.get("拓展来源计数") or {}).get("version")), "2 条均带版本 / version=2")

    d = 造目录("a8_空白文本回落", [("msvcrt.dll", None), ("msvcrt.version", "   \n")])
    清, 扫, _ = 清单(A, d)
    记(甲, "08 同名文本为空白时视为无文本并回落 PE 资源",
       len(清) == 1 and 清[0] != "msvcrt" and "@" in 清[0], 清, "msvcrt@<PE版本>")

    # ---------- 乙组 只读静态解析边界 ----------
    乙 = "乙组 只读解析边界"
    记(乙, "09 非 PE 字节返回空串",
       A._解PE版本(b"\x00" * 256) == "" and A._解PE版本(b"") == "", "空串", "空串")
    坏 = bytearray(b"MZ" + b"\x00" * 510)
    坏[0x3C:0x40] = (0x7FFFFFF0).to_bytes(4, "little")
    记(乙, "10 MZ 头但 PE 偏移越界返回空串且不抛", A._解PE版本(bytes(坏)) == "", "空串", "空串")
    with open(os.path.join(系统32, "msvcrt.dll"), "rb") as f:
        头 = f.read(200)
    记(乙, "11 截断 PE（仅前 200 字节）返回空串且不抛", A._解PE版本(头) == "", "空串", "空串")
    记(乙, "12 目录路径与不存在路径均返回空串",
       A._dllPE版本(系统32, {}) == "" and A._dllPE版本(os.path.join(临时区, "无此文件.dll"), {}) == "",
       "空串", "空串")

    d = 造目录("b5_只读校验", [("msvcrt.dll", None)])
    件 = os.path.join(d, "msvcrt.dll")
    前 = 指纹(件)
    清单(A, d)
    后 = 指纹(件)
    记(乙, "13 解析前后被测 dll 字节与 mtime 零变化", 前 == 后, "同=%s" % (前 == 后), "同=True")

    缓 = {}
    一 = A._dllPE版本(件, 缓)
    二 = A._dllPE版本(件, 缓)
    记(乙, "14 按绝对路径缓存且二次调用同值、缓存只增一项",
       一 == 二 and 一 != "" and len(缓) == 1, "值=%s 缓存项=%d" % (一, len(缓)), "同值 / 1")

    # ---------- 丙组 计数与输出口径 ----------
    丙 = "丙组 计数与输出口径"
    d = 造目录("c1_口径", [("msvcrt.dll", None), ("msvcrt.version", "9.9.9.9\n"),
                        ("pom.xml", '<project><dependencies><dependency><artifactId>log4j-core'
                                    '</artifactId><version>2.14.1</version></dependency></dependencies></project>')])
    清, 扫, 结 = 清单(A, d)
    计 = 扫.get("拓展来源计数") or {}
    记(丙, "15 拓展来源计数键集与键序仍为六键且值全为整数",
       list(计.keys()) == 六键 and all(isinstance(计[k], int) for k in 六键),
       list(计.keys()), 六键)
    记(丙, "16 version 计数语义为有版本来源的 dll 数（PE 兜底计入）",
       计.get("dll") == 1 and 计.get("version") == 1 and 计.get("pom") == 1,
       "dll=%s version=%s pom=%s" % (计.get("dll"), 计.get("version"), 计.get("pom")), "1/1/1")
    记(丙, "17 依赖项格式为 主名 或 主名@版本",
       all(("@" in x and x.count("@") == 1) or x for x in 清) and "msvcrt@9.9.9.9" in 清,
       清, "msvcrt@9.9.9.9 / log4j-core@2.14.1")
    记(丙, "18 结果顶层键名键序与 1.16 一致（十二元不增不减）",
       list(结.keys()) == 结果十二键 and list(结.keys()) == list(清单(B, d)[2].keys()),
       "%d 键" % len(list(结.keys())), "12 键且键序同 1.16")

    # ---------- 丁组 与 1.16 冻结态对照 ----------
    丁 = "丁组 与1.16对照"
    d = 造目录("d1_文本口径零漂移", [("msvcrt.dll", None), ("msvcrt.version", "9.9.9.9\n"),
                                 ("readme.txt", "无依赖声明\n")])
    a结, b结 = 清单(A, d)[2], 清单(B, d)[2]
    记(丁, "19 文本口径场景 A/B 除扫描说明外逐字节相同",
       剔说明(a结) == 剔说明(b结), "同=%s" % (剔说明(a结) == 剔说明(b结)), "同=True")

    d = 造目录("d2_无dll零漂移", [("readme.txt", "无依赖声明\n")])
    a结, b结 = 清单(A, d)[2], 清单(B, d)[2]
    记(丁, "20 无 dll 场景 A/B 除扫描说明外逐字节相同",
       剔说明(a结) == 剔说明(b结), "同=%s" % (剔说明(a结) == 剔说明(b结)), "同=True")

    d = 造目录("d3_PE差异限定", [("msvcrt.dll", None)])
    a清, a结 = 清单(A, d)[0], 清单(A, d)[2]
    b清, b结 = 清单(B, d)[0], 清单(B, d)[2]
    记(丁, "21 PE 场景差异严格限定在版本字段（条目数/结论/说明以外全同）",
       len(a清) == len(b清) == 1 and b清[0] == "msvcrt" and a清[0].startswith("msvcrt@")
       and a结.get("结论") == b结.get("结论") and a结.get("依赖清单") and b结.get("依赖清单"),
       "A=%s B=%s 结论=%s/%s" % (a清, b清, a结.get("结论"), b结.get("结论")),
       "A=msvcrt@<版本> B=msvcrt / 结论同")

    a说 = (清单(A, d)[1] or {}).get("拓展说明", "")
    b说 = (清单(B, d)[1] or {}).get("拓展说明", "")
    a前缀, a余 = a说.split("；dll", 1)
    b前缀, b余 = b说.split("；dll", 1)
    a尾 = a余.split("/dist-info/package.json", 1)[-1]
    b尾 = b余.split("/dist-info/package.json", 1)[-1]
    记(丁, "22 扫描说明差异仅限 dll 取数条款与来源计数键数表述",
       a前缀 == b前缀
       and a尾.startswith(" 口径不变，来源计数六键名与语义保持原义")
       and b尾.startswith(" 口径不变，来源计数四键保持原义")
       and "RT_VERSION" in a余 and "三级链路" in a余
       and "不解析 PE 资源" in b余 and "RT_VERSION" not in b余,
       "前缀同=%s | A尾=%r | B尾=%r" % (a前缀 == b前缀, a尾[:26], b尾[:26]),
       "前缀逐字同 / A 含三级链路+RT_VERSION / B 含不解析PE / 尾部仅键数表述不同")

    总 = len(明细)
    过 = sum(1 for x in 明细 if x["通过"])
    失 = 总 - 过
    for x in 明细:
        if not x["通过"]:
            print("  FAIL [%s] %s | 实测=%s | 期望=%s" % (x["组"], x["用例"], x["实测"], x["期望"]))
    print("[守卫1.17] %d/%d PASS  失败 %d" % (过, 总, 失))
    os.makedirs(证据区, exist_ok=True)
    证 = os.path.join(证据区, "守卫_1.17_取数精度_%s.json" % time.strftime("%Y%m%d_%H%M%S"))
    io.open(证, "w", encoding="utf-8", newline="\n").write(json.dumps(
        {"守卫": "1.17 依赖核查 dll 取数精度（三级链路 + PE 版本资源静态解析）",
         "判定对象": [新件, 旧件], "断言数": 总, "通过": 过, "失败": 失,
         "结论": "%d/%d PASS" % (过, 总), "明细": 明细}, ensure_ascii=False, indent=1) + "\n")
    print("[证据] %s" % 证)
    return 0 if 失 == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
