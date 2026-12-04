# -*- coding: utf-8 -*-
"""守卫 1.19 · 依赖核查 dll 取数第四级（外挂 .manifest 清单回落）

判定对象：
  A = 桥\zhc_bridge_ext.py（1.19 living 当版态）
  B = 验证\第6级\快照_1.19_前_zhc_bridge_ext.py（1.18 冻结态镜像）
口径（1.19 C19-1 立项 + C19-2 取向关闭，单条升契约 6.15；
方法表 15 项/参数/错误码/规则集/采纳口径/写盘守卫一律不动）：
  甲 第四级取数 7：<dll名>.manifest 与 <主名>.manifest 双命名、标签内属性顺序无关、
    UTF-16 BOM 识别、manifest 缺失时回落空串。
  乙 解析边界与只读 7：只读头 64 KiB（越窗标签不命中）、非从属程序集优先、仅从属时取从属值、
    无 version 属性与坏字节一律空串不抛、被测文件字节与 mtime 零变化、按目录+主名缓存命中。
  丙 优先级与计数 4：前三级非空时第四级不生效（.version / 单 dll 目录 VERSION / PE 优先）、
    命中计入 version 计数键且依赖项格式不变。
  丁 与 1.18 冻结态对照 4：无 manifest 场景全字段零漂移、说明差异仅限 dll 取数条款、
    方法表 15 项、结果键名键序不变。
不做：不改被测文件、不联网、不解析 dll 内嵌 RT_MANIFEST 资源（C19-3 挂账）。
"""
import hashlib
import io
import json
import os
import shutil
import sys

根 = r"D:\DevEnv\zhc"
新件 = os.path.join(根, "桥", "zhc_bridge_ext.py")
旧件 = os.path.join(根, "验证", "第6级", "快照_1.19_前_zhc_bridge_ext.py")
数件 = os.path.join(根, "数据", "漏洞规则.json")
临时区 = os.path.join(根, "temp", "守卫_1.19_清单第四级")
证据区 = os.path.join(根, "方案", "门禁数据")
系统32 = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32")
明细 = []
六键 = ["requirements", "pom", "gomod", "lockfile", "dll", "version"]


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


def 清单本(版本, 名="fake", 从属=None):
    """构造最小 .manifest 文本：顶层 assemblyIdentity + 可选从属程序集段。"""
    段 = ['<?xml version="1.0" encoding="utf-8"?>',
          '<assembly xmlns="urn:schemas-microsoft-com:asm.v1" manifestVersion="1.0">',
          '  <assemblyIdentity type="win32" name="%s" version="%s"/>' % (名, 版本)]
    if 从属:
        段.append('  <dependency><dependentAssembly>')
        段.append('    <assemblyIdentity type="win32" name="dep" version="%s" dependencyType="x"/>' % 从属)
        段.append('  </dependentAssembly></dependency>')
    段.append('</assembly>')
    return "\n".join(段) + "\n"


def main():
    if not (os.path.isfile(新件) and os.path.isfile(旧件) and os.path.isfile(数件)):
        print("[守卫1.19] 缺件：%s / %s / %s" % (新件, 旧件, 数件))
        return 2
    os.makedirs(临时区, exist_ok=True)
    A = 载入(新件, "ext_1_19")
    B = 载入(旧件, "ext_1_18")
    print("[A] 版本=%s 口径=%s 方法数=%d" % (A.版本, A.口径, len(A.方法表)))
    print("[B] 版本=%s 口径=%s 方法数=%d" % (B.版本, B.口径, len(B.方法表)))

    # ---------- 甲组 第四级取数 ----------
    甲 = "甲组 第四级取数"
    d = 造目录("a1_dll名manifest", [("fake.dll", b"MZ_not_a_real_pe"), ("fake.dll.manifest", 清单本("1.2.3.4"))])
    清, 扫, _ = 清单(A, d)
    记(甲, "01 <dll名>.manifest 命名可命中", 清 == ["fake@1.2.3.4"], 清, ["fake@1.2.3.4"])

    d = 造目录("a2_主名manifest", [("fake.dll", b"MZ_not_a_real_pe"), ("fake.manifest", 清单本("2.3.4.5"))])
    清, 扫, _ = 清单(A, d)
    记(甲, "02 <主名>.manifest 命名可命中", 清 == ["fake@2.3.4.5"], 清, ["fake@2.3.4.5"])

    d = 造目录("a3_属性顺序", [("fake.dll", b"MZ_not_a_real_pe"),
                        ("fake.dll.manifest", '<?xml version="1.0"?>\n<assembly>\n'
                        '  <assemblyIdentity version="5.6.7.8" name="fake" type="win32"/>\n</assembly>\n')])
    清, 扫, _ = 清单(A, d)
    记(甲, "03 version 属性在 name 之前仍可命中（顺序无关）", 清 == ["fake@5.6.7.8"], 清, ["fake@5.6.7.8"])

    文 = 清单本("3.4.5.6").encode("utf-16")
    d = 造目录("a4_utf16", [("fake.dll", b"MZ_not_a_real_pe"), ("fake.dll.manifest", 文)])
    清, 扫, _ = 清单(A, d)
    记(甲, "04 UTF-16 BOM 清单可识别", 清 == ["fake@3.4.5.6"], 清, ["fake@3.4.5.6"])

    d = 造目录("a5_无清单", [("fake.dll", b"MZ_not_a_real_pe")])
    清, 扫, _ = 清单(A, d)
    记(甲, "05 无外挂清单时回落空串（前三级亦空）", 清 == ["fake"], 清, '["fake"]')

    d = 造目录("a6_主名与全名并存", [("fake.dll", b"MZ_not_a_real_pe"),
                             ("fake.dll.manifest", 清单本("1.1.1.1")),
                             ("fake.manifest", 清单本("2.2.2.2"))])
    清, 扫, _ = 清单(A, d)
    记(甲, "06 <dll名>.manifest 优先于 <主名>.manifest", 清 == ["fake@1.1.1.1"], 清, ["fake@1.1.1.1"])

    d = 造目录("a7_多方括号清单", [("fake.dll", b"MZ_not_a_real_pe"),
                          ("fake.dll.manifest",
                           '<?xml version="1.0"?>\n<assembly>\n'
                           '  <assemblyIdentity name="fake" version="7.0.0.1" processorArchitecture="*"/>\n</assembly>\n')])
    清, 扫, _ = 清单(A, d)
    记(甲, "07 自闭合标签带额外属性可命中", 清 == ["fake@7.0.0.1"], 清, ["fake@7.0.0.1"])

    # ---------- 乙组 解析边界与只读 ----------
    乙 = "乙组 解析边界与只读"
    超 = ("<?xml version=\"1.0\"?>\n<assembly>\n" + (" " * (70 * 1024)) +
         '\n  <assemblyIdentity name="fake" version="9.9.9.9"/>\n</assembly>\n')
    d = 造目录("b1_越窗", [("fake.dll", b"MZ_not_a_real_pe"), ("fake.dll.manifest", 超)])
    清, 扫, _ = 清单(A, d)
    记(乙, "01 只读头 64 KiB：越窗标签不命中", 清 == ["fake"], 清, '["fake"]')

    d = 造目录("b2_从属在后", [("fake.dll", b"MZ_not_a_real_pe"),
                        ("fake.dll.manifest", 清单本("4.0.0.0", 从属="9.9.9.9"))])
    清, 扫, _ = 清单(A, d)
    记(乙, "02 非从属程序集优先于 dependentAssembly", 清 == ["fake@4.0.0.0"], 清, ["fake@4.0.0.0"])

    d = 造目录("b3_仅从属", [("fake.dll", b"MZ_not_a_real_pe"),
                       ("fake.dll.manifest", '<?xml version="1.0"?>\n<assembly>\n<dependency><dependentAssembly>\n'
                        '  <assemblyIdentity name="dep" version="6.6.6.6" dependencyType="preRequisite"/>\n'
                        '</dependentAssembly></dependency>\n</assembly>\n')])
    清, 扫, _ = 清单(A, d)
    记(乙, "03 仅存在从属程序集时取从属值", 清 == ["fake@6.6.6.6"], 清, ["fake@6.6.6.6"])

    d = 造目录("b4_无version", [("fake.dll", b"MZ_not_a_real_pe"),
                         ("fake.dll.manifest", '<?xml version="1.0"?>\n<assembly>\n'
                          '  <assemblyIdentity name="fake" processorArchitecture="*"/>\n</assembly>\n')])
    清, 扫, _ = 清单(A, d)
    记(乙, "04 标签无 version 属性回落空串", 清 == ["fake"], 清, '["fake"]')

    d = 造目录("b5_坏字节", [("fake.dll", b"MZ_not_a_real_pe"), ("fake.dll.manifest", b"\x00\x01\x02\xfe\xff")])
    try:
        清, 扫, _ = 清单(A, d)
        记(乙, "05 坏字节清单不抛异常且回落空串", 清 == ["fake"], 清, '["fake"]')
    except Exception as e:
        记(乙, "05 坏字节清单不抛异常且回落空串", False, repr(e), "不抛异常")

    路 = os.path.join(d, "fake.dll.manifest")
    前 = 指纹(路)
    清单(A, d)
    后 = 指纹(路)
    记(乙, "06 解析前后清单文件字节与 mtime 零变化", 前 == 后, "%s -> %s" % (前, 后), "一致")

    d = 造目录("b7_缓存", [("fake.dll", b"MZ_not_a_real_pe"), ("fake.dll.manifest", 清单本("8.1.2.3"))])
    缓 = {}
    一 = A._dll清单版本(d, "fake.dll", 缓)
    二 = A._dll清单版本(d, "fake.dll", 缓)
    记(乙, "07 按目录+主名缓存且二次调用命中", 一 == "8.1.2.3" and 二 == 一 and len(缓) == 1,
       "%s / %s / 缓存%d" % (一, 二, len(缓)), "8.1.2.3 / 8.1.2.3 / 缓存1")

    # ---------- 丙组 优先级与计数 ----------
    丙 = "丙组 优先级与计数"
    d = 造目录("c1_version优先", [("msvcrt.dll", None), ("msvcrt.version", "9.9.9.9\n"),
                           ("msvcrt.dll.manifest", 清单本("7.7.7.7", 名="msvcrt"))])
    清, 扫, _ = 清单(A, d)
    记(丙, "01 同名 .version 非空时第四级不生效", 清 == ["msvcrt@9.9.9.9"], 清, ["msvcrt@9.9.9.9"])

    d = 造目录("c2_目录级优先", [("kernel32.dll", b"MZ_not_a_real_pe"), ("VERSION", "3.3.3\n"),
                          ("kernel32.dll.manifest", 清单本("7.7.7.7", 名="kernel32"))])
    清, 扫, _ = 清单(A, d)
    记(丙, "02 单 dll 目录级文本非空时第四级不生效", 清 == ["kernel32@3.3.3"], 清, ["kernel32@3.3.3"])

    d = 造目录("c3_PE优先", [("msvcrt.dll", None), ("msvcrt.dll.manifest", 清单本("7.7.7.7", 名="msvcrt"))])
    清, 扫, _ = 清单(A, d)
    记(丙, "03 PE 版本非空时第四级不生效",
       len(清) == 1 and 清[0].startswith("msvcrt@7.") and "7.7.7.7" not in 清[0],
       "%s | version=%s" % (清, (扫.get("拓展来源计数") or {}).get("version")), "msvcrt@7.<...>（PE 值） / version=1")

    d = 造目录("c4_计数", [("fake.dll", b"MZ_not_a_real_pe"), ("fake.dll.manifest", 清单本("2.0.0.0")),
                     ("other.dll", b"MZ_not_a_real_pe")])
    清, 扫, _ = 清单(A, d)
    计 = 扫.get("拓展来源计数") or {}
    记(丙, "04 命中计入 version 计数键且依赖项格式为 主名@版本",
       sorted(清) == ["fake@2.0.0.0", "other"] and 计.get("dll") == 2 and 计.get("version") == 1 and list(计.keys()) == 六键,
       "%s | %s" % (清, 计), "['fake@2.0.0.0', 'other'] | dll=2 version=1 六键")

    # ---------- 丁组 与 1.18 冻结态对照 ----------
    丁 = "丁组 与 1.18 冻结态对照"
    for 名, 文件们 in (("d1_无清单", [("msvcrt.dll", None), ("kernel32.dll", None)]),
                    ("d2_文本优先", [("msvcrt.dll", None), ("msvcrt.version", "5.5.5\n")]),
                    ("d3_多源混排", [("package.json", '{"dependencies":{"left-pad":"^1.3.0"}}'),
                               ("go.mod", "module x\n\ngo 1.20\n"),
                               ("fake.dll", b"MZ_not_a_real_pe")])):
        d = 造目录(名, 文件们)
        甲清, 甲扫, 甲结 = 清单(A, d)
        乙清, 乙扫, 乙结 = 清单(B, d)
        记(丁, "01-%s 无 manifest 场景全字段零漂移" % 名, 剔说明(甲结) == 剔说明(乙结),
           "A=%s B=%s" % (甲清, 乙清), "逐字段一致")

    d = 造目录("d4_说明差异", [("fake.dll", b"MZ_not_a_real_pe")])
    _, 扫A, _ = 清单(A, d)
    _, 扫B, _ = 清单(B, d)
    说 = 扫A.get("拓展说明") or ""
    记(丁, "02 扫描说明差异仅限 dll 取数条款",
       "1.19 起外挂清单" in 说 and "四级链路" in 说 and 说.replace("四级链路", "三级链路") != 说
       and (扫B.get("拓展说明") or "").count("外挂清单") == 0,
       "A含四级/外挂清单=%s B含外挂清单=%s" % ("1.19 起外挂清单" in 说,
                                     "外挂清单" in (扫B.get("拓展说明") or "")), "仅 dll 条款差异")

    记(丁, "03 方法表维持 15 项且与 1.18 逐项同名同序", list(A.方法表.keys()) == list(B.方法表.keys())
       and len(A.方法表) == 15, len(A.方法表), 15)

    d = 造目录("d5_键序", [("fake.dll", b"MZ_not_a_real_pe"), ("fake.dll.manifest", 清单本("2.2.2.2"))])
    清, 扫, 结 = 清单(A, d)
    _, 扫B2, 结B = 清单(B, d)
    记(丁, "04 结果键名键序与扫描键名键序不变",
       list(结.keys()) == list(结B.keys()) and list(扫.keys()) == list(扫B2.keys()),
       "结果%s / 扫描%s" % (list(结.keys()), list(扫.keys())), "与 1.18 同序")

    # ---------- 汇总 ----------
    通过 = sum(1 for x in 明细 if x["通过"])
    失败 = [x for x in 明细 if not x["通过"]]
    print("\n[守卫1.19] 断言 %d / PASS %d / FAIL %d" % (len(明细), 通过, len(失败)))
    for x in 明细:
        print("  %s %s | %s" % ("PASS" if x["通过"] else "FAIL", x["用例"],
                               "" if x["通过"] else ("实测=%s 期望=%s" % (x["实测"], x["期望"]))))
    try:
        os.makedirs(证据区, exist_ok=True)
        证 = os.path.join(证据区, "守卫_1.19_清单第四级_结果.json")
        io.open(证, "w", encoding="utf-8", newline="\n").write(json.dumps(
            {"断言": len(明细), "通过": 通过, "失败": len(失败), "明细": 明细},
            ensure_ascii=False, indent=1))
        print("[证据] %s" % 证)
    except OSError as e:
        print("[证据] 写盘失败 %r" % (e,))
    return 0 if not 失败 else 1


if __name__ == "__main__":
    sys.exit(main())
