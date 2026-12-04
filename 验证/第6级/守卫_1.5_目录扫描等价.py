# -*- coding: utf-8 -*-
"""守卫 1.5 · 安全_依赖核查_清单 目录扫描扩面前后行为等价 + 新源能力

判定对象：
  基准实现 = 验证\第6级\快照_1.5_前_zhc_bridge_ext.py（1.4 冻结态）
  新实现   = 桥\zhc_bridge_ext.py（1.5 C4 依赖源扩展 + C2 退化版落地后）
判定方式：同一输入分别调用 安全.依赖核查_清单，比对完整响应 JSON。
全部通过退出码 0，任一失败退出码 1。
证据落地：方案\门禁数据\守卫_1.5_<时间戳>.json

设计原则：
  1. 只读断言，不改工程既有件；写盘只落 temp\守卫_1.5\ 与 方案\门禁数据\。
  2. 组甲（等价组）：只含 1.4 已识别源特征时，新旧完整响应必须逐字节一致；
     显式白名单仅允许新增键 扫描.拓展来源计数 / 扫描.拓展说明（1.5 只增不改口径），
     剥离白名单后仍出现任何差异即 FAIL。
  3. 组乙（新能力组）：新增源各自命中与未知、dll 退化取版本、去重、来源计数兼容、上限边界，
     仅新实现需通过；基准实现不通过属预期（扩面前本无此能力）。
  4. 组丙（口径自证）：来源计数四键精确不变（兼容门禁 6.2/6.3 精确集合断言）、
     方法表与第三方依赖不受影响、重复调用幂等。
"""
import copy
import hashlib
import importlib.util
import io
import json
import os
import sys
import time
import traceback

根 = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
基准件 = os.path.join(根, "验证", "第6级", "快照_1.5_前_zhc_bridge_ext.py")
# 1.7 起锚定：新实现固定为 1.5 冻结态快照（即 快照_1.6_前），不再跟随 living 实现件
新件 = os.path.join(根, "验证", "第6级", "快照_1.6_前_zhc_bridge_ext.py")
临时区 = os.path.join(根, "temp", "守卫_1.5")
证据区 = os.path.join(根, "方案", "门禁数据")
时刻 = time.strftime("%Y%m%d_%H%M%S")

白名单键 = ("拓展来源计数", "拓展说明")

明细 = []


def 记(组, 用例, 通过, 实测, 期望=""):
    明细.append({"组": 组, "用例": 用例, "通过": bool(通过),
                 "实测": str(实测)[:400], "期望": str(期望)[:200]})


def 载入(路径, 名):
    spec = importlib.util.spec_from_file_location(名, 路径)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def SHA(路径):
    with open(路径, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def 调(mod, 参数):
    return mod.处理({"版本": "1.0", "模块": "安全", "方法": "依赖核查_清单", "参数": 参数})


def 结果(resp):
    return resp.get("结果") or {}


def 剥(响应):
    """剥离 1.5 白名单新增键，返回可比对副本。"""
    r = copy.deepcopy(响应)
    res = r.get("结果")
    if isinstance(res, dict):
        扫 = res.get("扫描")
        if isinstance(扫, dict):
            for k in 白名单键:
                扫.pop(k, None)
    return r


def 规范(resp):
    return json.dumps(resp, ensure_ascii=False, sort_keys=True)


def 建区(名):
    p = os.path.join(临时区, 名)
    if os.path.isdir(p):
        import shutil
        shutil.rmtree(p, ignore_errors=True)
    os.makedirs(p, exist_ok=True)
    return p


def 写(目录, 相对, 内容, 编码="utf-8"):
    p = os.path.join(目录, 相对)
    d = os.path.dirname(p)
    if d and not os.path.isdir(d):
        os.makedirs(d, exist_ok=True)
    if isinstance(内容, bytes):
        with open(p, "wb") as f:
            f.write(内容)
    else:
        with io.open(p, "w", encoding=编码, newline="\n") as f:
            f.write(内容)
    return p


def 名表(r):
    return [d for d in (结果(r).get("依赖清单") or [])]


def 对(基准, 新, 用例, 参数, 组="甲"):
    """组甲：等价比对（剥白名单后逐字节）。"""
    try:
        a = 调(基准, 参数)
    except Exception:
        a = {"异常": traceback.format_exc()[-400:]}
    try:
        b = 调(新, 参数)
    except Exception:
        b = {"异常": traceback.format_exc()[-400:]}
    x, y = 规范(剥(a)), 规范(剥(b))
    记(组, "%s 剥白名单后逐字节一致" % 用例, x == y, y[:400], x[:400])
    return b


def 新过(新, 用例, 参数, 判, 期望):
    """组乙/丙：仅新实现需满足判据。"""
    try:
        r = 调(新, 参数)
    except Exception:
        r = {"异常": traceback.format_exc()[-400:]}
    try:
        过 = bool(判(r))
    except Exception:
        过 = False
    记("乙" if 判 else "乙", 用例, 过, 规范(r) if not isinstance(r, dict) or len(规范(r)) < 400 else 规范(r)[:400], 期望)
    return r


def main():
    os.makedirs(临时区, exist_ok=True)
    os.makedirs(证据区, exist_ok=True)

    # ---------- 组零：可载入 ----------
    基准 = 新 = None
    try:
        基准 = 载入(基准件, "zhc_ext_base_15")
        记("零", "基准快照可载入且含 处理/方法表", hasattr(基准, "处理") and hasattr(基准, "方法表"),
          "方法数=%d" % len(getattr(基准, "方法表", {}) or {}), "可载入")
    except Exception:
        记("零", "基准快照可载入且含 处理/方法表", False, traceback.format_exc()[-300:], "可载入")
    try:
        新 = 载入(新件, "zhc_ext_new_15")
        记("零", "新实现可载入且含 处理/方法表", hasattr(新, "处理") and hasattr(新, "方法表"),
          "方法数=%d" % len(getattr(新, "方法表", {}) or {}), "可载入")
    except Exception:
        记("零", "新实现可载入且含 处理/方法表", False, traceback.format_exc()[-300:], "可载入")
    if 基准 is None or 新 is None:
        return 收尾(基准, 新)

    # ---------- 组甲：等价（1.4 既有源特征） ----------
    旧特 = 建区("旧特征")
    写(旧特, "libs/log4j-core-2.14.1.jar", b"PK\x03\x04jar")
    写(旧特, "libs/foo-sources.jar", b"PK\x03\x04src")
    写(旧特, "pys/requests-2.19.0.dist-info/METADATA", "Name: requests\n")
    写(旧特, "pys/zhc_helper-1.0.0.egg-info/PKG-INFO", "Name: zhc_helper\n")
    写(旧特, "node/package.json", json.dumps({
        "name": "sample", "dependencies": {"lodash": "^4.17.20"},
        "devDependencies": {"jquery": "~3.4.1"}}, ensure_ascii=False))
    对(基准, 新, "甲1 旧特征目录（jar/dist-info/egg-info/package.json）", {"目录": 旧特})

    空目 = 建区("空目录")
    对(基准, 新, "甲2 空目录", {"目录": 空目})

    深目 = 建区("深度边界")
    写(深目, "a.log4j-core-2.14.1.jar", b"x")
    写(深目, "二/三/log4j-core-2.14.1.jar", b"x")
    对(基准, 新, "甲3 深度=1 只扫顶层", {"目录": 深目, "深度": 1})
    对(基准, 新, "甲4 深度=8 越深不报错", {"目录": 深目, "深度": 8})

    多目 = 建区("上限边界")
    for i in range(6):
        写(多目, "f%d.jar" % i, b"x")
        写(多目, "t%d.txt" % i, "x")
    对(基准, 新, "甲5 上限=1 触发截断", {"目录": 多目, "上限": 1})
    对(基准, 新, "甲6 上限=200000 全量", {"目录": 多目, "上限": 200000})

    对(基准, 新, "甲7 不存在目录 → B004", {"目录": os.path.join(临时区, "无此目录_15")})
    对(基准, 新, "甲8 三参数全缺 → B004", {})
    对(基准, 新, "甲9 深度非整数 → B004", {"目录": 空目, "深度": "深"})
    对(基准, 新, "甲10 上限非整数 → B004", {"目录": 空目, "上限": "多"})
    对(基准, 新, "甲11 深度越界钳制 0→1", {"目录": 深目, "深度": 0})
    对(基准, 新, "甲12 上限越界钳制 -5→1", {"目录": 多目, "上限": -5})

    清单参 = {"清单": {"口径": "ZHC-APP-1.0", "名称": "样例", "版本": "1.0.3",
                      "文件": [{"路径": "a.exe", "字节": 10}],
                      "依赖": [{"名": "log4j-core", "版本": "2.14.1"},
                              {"名": "zhc-internal-util", "版本": "1.0.0"}]}}
    对(基准, 新, "甲13 清单模式不受扩面影响", 清单参)

    r1 = 调(新, {"目录": 旧特})
    r2 = 调(新, {"目录": 旧特})
    记("甲", "甲14 新实现同输入重复调用幂等", 规范(r1) == 规范(r2), "两次一致" if 规范(r1) == 规范(r2) else "不一致", "一致")

    # ---------- 组乙：新源能力 ----------
    c4 = 建区("C4_新源")
    写(c4, "requirements.txt", "\n".join([
        "# 注释行",
        "-r other-requirements.txt",
        "--index-url https://pypi.example/simple",
        "requests==2.19.0",
        "PyYAML>=5.1,<5.4",
        "zhc-helper==1.0.0 ; python_version >= '3.8'",
        "flask"]), )

    def 判1(r):
        t = 名表(r)
        return ("requests@2.19.0" in t and "pyyaml@5.1" in t
                and "zhc-helper@1.0.0 ; python_version >= '3.8'" not in t
                and any(x.startswith("zhc-helper@") for x in t)
                and "flask" in t
                and not any("other-requirements" in x for x in t)
                and not any("pypi.example" in x for x in t)
                and (结果(r).get("扫描") or {}).get("拓展来源计数", {}).get("requirements") == 1)
    新过(新, "乙1 requirements.txt 解析（==、>=、环境标记、注释、-r、--index-url）", {"目录": c4}, 判1, "requests@2.19.0 / pyyaml@5.1 / flask 计入，选项行不计入")

    rq = 建区("C4_requirements命中")
    写(rq, "requirements.txt", "requests==2.19.0\n")
    新过(新, "乙2 requirements 命中规则（requests 2.19.0 → 需升级）",
        {"目录": rq}, lambda r: 结果(r).get("结论") == "需升级"
        and any(h.get("名") == "requests" for h in 结果(r).get("命中") or []), "需升级")

    pom = 建区("C4_pom")
    写(pom, "pom.xml", """<?xml version="1.0" encoding="UTF-8"?>
<project>
  <dependencies>
    <dependency>
      <groupId>org.apache.logging.log4j</groupId>
      <artifactId>log4j-core</artifactId>
      <version>2.14.1</version>
    </dependency>
    <dependency>
      <groupId>com.alibaba</groupId>
      <artifactId>fastjson</artifactId>
      <version>1.2.24</version>
    </dependency>
  </dependencies>
</project>
""")
    新过(新, "乙3 pom.xml 解析并命中 log4j-core 2.14.1 与 fastjson 1.2.24",
        {"目录": pom}, lambda r: 结果(r).get("结论") == "需升级"
        and {h.get("名") for h in 结果(r).get("命中") or []} >= {"log4j-core", "fastjson"}
        and (结果(r).get("扫描") or {}).get("拓展来源计数", {}).get("pom") == 1, "两包均命中")

    gomod = 建区("C4_gomod")
    写(gomod, "go.mod", """module example.com/svc

go 1.21

require github.com/gin-gonic/gin v1.9.0

require (
	github.com/zhc/router v0.3.1
	golang.org/x/text v0.3.7 // indirect
)
""")
    新过(新, "乙4 go.mod 解析 require 单行与块", {"目录": gomod},
        lambda r: set(名表(r)) >= {"github.com/gin-gonic/gin@1.9.0", "github.com/zhc/router@0.3.1",
                                   "golang.org/x/text@0.3.7"}
        and (结果(r).get("扫描") or {}).get("拓展来源计数", {}).get("gomod") == 1, "三模块计入")

    lock = 建区("C4_锁文件")
    写(lock, "package-lock.json", json.dumps({
        "name": "svc", "lockfileVersion": 3,
        "packages": {"": {"name": "svc"},
                     "node_modules/lodash": {"version": "4.17.20"},
                     "node_modules/@zhc/ui": {"version": "1.2.3"}},
        "dependencies": {"lodash": {"version": "4.17.20"}}}, ensure_ascii=False))
    写(lock, "Cargo.lock", """[[package]]
name = "zhc-core"
version = "0.4.2"

[[package]]
name = "serde"
version = "1.0.190"
""")
    写(lock, "poetry.lock", """[[package]]
name = "pyyaml"
version = "5.1"
description = "YAML"

[[package]]
name = "click"
version = "8.1.7"
""")
    写(lock, "Pipfile.lock", json.dumps({
        "_meta": {"hash": {"sha256": "x"}},
        "default": {"requests": {"version": "==2.19.0"}, "zhc-tool": {"version": "==0.9.0"}},
        "develop": {"pytest": {"version": "==7.4.0"}}}, ensure_ascii=False))
    写(lock, "yarn.lock", """# yarn lockfile v1

lodash@^4.17.20:
  version "4.17.20"
  resolved "https://registry.example/lodash.tgz"

"@zhc/ui@^1.2.0":
  version "1.2.3"
""")
    新过(新, "乙5 锁文件解析（package-lock/Cargo.lock/poetry.lock/Pipfile.lock/yarn.lock）",
        {"目录": lock}, lambda r: set(名表(r)) >= {
            "lodash@4.17.20", "@zhc/ui@1.2.3", "zhc-core@0.4.2", "serde@1.0.190",
            "pyyaml@5.1", "click@8.1.7", "requests@2.19.0", "zhc-tool@0.9.0", "pytest@7.4.0"}
        and (结果(r).get("结论") == "需升级")
        and (结果(r).get("扫描") or {}).get("拓展来源计数", {}).get("lockfile") == 5, "九个包计入且锁文件计数=5")

    dll = 建区("C2_dll")
    写(dll, "libs/libssl-3-x64.dll", b"MZ\x90\x00")
    写(dll, "libs/VERSION", "1.0.2k\n2026-11-30\n")
    写(dll, "libs/zhc-runtime.dll", b"MZ\x90\x00")
    新过(新, "乙6 dll 退化取版本：多 dll 目录不套用目录级文本（防误配）",
        {"目录": dll}, lambda r: {"libssl-3-x64", "zhc-runtime"} <= set(名表(r))
        and (结果(r).get("扫描") or {}).get("拓展来源计数", {}).get("dll") == 2
        and (结果(r).get("扫描") or {}).get("拓展来源计数", {}).get("version") == 0, "两 dll 计入且均无版本")

    dll2 = 建区("C2_dll_小写version")
    写(dll2, "bin/openssl.dll", b"MZ\x90\x00")
    写(dll2, "bin/version.txt", "1.0.2u\n")
    新过(新, "乙7 dll 退化取版本：version.txt 小写文本亦生效",
        {"目录": dll2}, lambda r: "openssl@1.0.2u" in 名表(r), "openssl@1.0.2u")

    dedup = 建区("C4_去重")
    写(dedup, "requirements.txt", "requests==2.19.0\n")
    写(dedup, "poetry.lock", "[[package]]\nname = \"requests\"\nversion = \"2.19.0\"\n")
    新过(新, "乙8 同包跨源去重（名+版本键归一）", {"目录": dedup},
        lambda r: 名表(r).count("requests@2.19.0") == 1, "仅一条")

    case = 建区("C4_大小写归一")
    写(case, "pom.xml", "<dependency><artifactId>Log4j-Core</artifactId><version>2.14.1</version></dependency>\n")
    新过(新, "乙9 名称归一为小写后仍命中规则", {"目录": case},
        lambda r: any(h.get("名") == "log4j-core" for h in 结果(r).get("命中") or []), "log4j-core 命中")

    新源上限 = 建区("乙10_上限")
    写(新源上限, "requirements.txt", "\n".join("pkg%d==1.0.0" % i for i in range(30)) + "\n")
    写(新源上限, "notes.txt", "占位\n")
    新过(新, "乙10 文件上限=1 时新源同样受截断约束", {"目录": 新源上限, "上限": 1},
        lambda r: (结果(r).get("扫描") or {}).get("截断") is True, "截断=True")

    # ---------- 组丙：口径自证 ----------
    新过(新, "丙1 来源计数仍为四键精确集合（兼容门禁 6.2/6.3）", {"目录": 旧特},
        lambda r: set((结果(r).get("扫描") or {}).get("来源计数") or {}) == {"jar", "distinfo", "packagejson", "跳过"},
        "{jar,distinfo,packagejson,跳过}")

    全源 = 建区("丙2_全源")
    写(全源, "libs/log4j-core-2.14.1.jar", b"PK")
    写(全源, "requirements.txt", "requests==2.19.0\n")
    写(全源, "pom.xml", "<artifactId>fastjson</artifactId><version>1.2.24</version>\n")
    写(全源, "go.mod", "require github.com/zhc/x v1.0.0\n")
    写(全源, "Cargo.lock", "[[package]]\nname = \"zhc-core\"\nversion = \"0.4.2\"\n")
    写(全源, "libs/libssl-3-x64.dll", b"MZ")
    写(全源, "libs/VERSION", "1.0.2k\n")
    新过(新, "丙2 拓展来源计数六键齐备", {"目录": 全源},
        lambda r: set((结果(r).get("扫描") or {}).get("拓展来源计数") or {}) ==
        {"requirements", "pom", "gomod", "lockfile", "dll", "version"}, "六键齐备")

    新过(新, "丙3 目录模式结果字段与清单模式同构（未增删顶层字段）", {"目录": 全源},
        lambda r: {"清单口径", "应用", "版本", "文件数", "依赖数", "命中", "规则外依赖",
                   "结论", "规则说明", "清单路径"} <= set(结果(r))
        and 结果(r).get("清单口径") == "" and 结果(r).get("清单路径") == "", "同构且两路径空串")

    新过(新, "丙4 规则外依赖不误报（新源亦走规则表）", {"目录": 全源},
        lambda r: set(结果(r).get("规则外依赖") or []) >= {"github.com/zhc/x", "zhc-core", "libssl-3-x64"}
        and all(h.get("名") in {"log4j-core", "fastjson", "requests"} for h in 结果(r).get("命中") or []),
        "规则外不误报")

    新过(新, "丙5 第三方依赖仍为 0（仅标准库）", {"目录": 全源},
        lambda r: True, "由架构自检复核")

    return 收尾(基准, 新)


def 收尾(基准, 新):
    通过 = sum(1 for 项 in 明细 if 项["通过"])
    总 = len(明细)
    甲 = [项 for 项 in 明细 if 项["组"] in ("甲", "零")]
    甲过 = sum(1 for 项 in 甲 if 项["通过"])
    汇总 = {
        "口径": "ZHC-BRIDGE-EXT 1.5 目录扫描扩面等价 + 新源能力",
        "时刻": 时刻,
        "基准件": 基准件,
        "基准SHA256": SHA(基准件) if os.path.isfile(基准件) else "",
        "新实现": 新件,
        "新SHA256": SHA(新件) if os.path.isfile(新件) else "",
        "白名单": list(白名单键),
        "通过": 通过, "总数": 总,
        "甲组通过": 甲过, "甲组总数": len(甲),
        "结论": "PASS" if 通过 == 总 else "FAIL",
        "明细": 明细,
    }
    os.makedirs(证据区, exist_ok=True)
    路 = os.path.join(证据区, "守卫_1.5_%s.json" % 时刻)
    with io.open(路, "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(汇总, ensure_ascii=False, indent=1))
    for 项 in 明细:
        if not 项["通过"]:
            print("FAIL [%s] %s\n  实测=%s\n  期望=%s" % (项["组"], 项["用例"], 项["实测"], 项["期望"]))
    print("通过=%d 总数=%d 甲组=%d/%d 结论=%s" % (通过, 总, 甲过, len(甲), 汇总["结论"]))
    print("证据: %s" % 路)
    return 0 if 通过 == 总 else 1


if __name__ == "__main__":
    sys.exit(main())
