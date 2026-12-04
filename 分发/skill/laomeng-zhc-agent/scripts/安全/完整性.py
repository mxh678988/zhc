# -*- coding: utf-8 -*-
"""
ZHC 安全工厂 · 完整性

职责：
1. 为核心资产建立指纹清单（sha256）并用 Ed25519 签名，防止改代码后仍冒充正品运行。
2. 校验时给出四档处置结论：0 通过 / 1 提醒 / 2 降级 / 3 拒跑。
3. 反调试与反注入探测：调试器附着、PYTHONINSPECT、pydevd、断点残留等一律视为异常环境。

纪律：
- 本模块只读，不修改被校验对象。
- 任何内部异常都不向上抛给业务主流程（自检钩子除外，可显式要求严格模式）。
- 清单与签名分离存放，公钥内置到本文件，替换公钥必须同时改动本文件（而本文件自身也在
  清单中，形成自校验闭环）。
"""

import os
import sys
import json
import hashlib
import datetime

try:
    from . import 签名 as _签名
except (ImportError, ValueError):  # 直接以脚本方式被调用时
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import 签名 as _签名


口径 = "ZHC-SAFE-1.0"

# 校验结果分档
档_通过 = 0
档_提醒 = 1
档_降级 = 2
档_拒跑 = 3

_档名 = {0: "通过", 1: "提醒", 2: "降级", 3: "拒跑"}

# 公钥：由「安全工厂 build」首次生成后写回此处，禁止随意替换
内置公钥 = "dc75f7706dcc17791e09ffd0e6001765ecf589f435998c3f87ea84ce31d4256d"

# 核心资产登记表：角色 -> 相对路径。角色决定篡改后的处置档位。
核心资产 = [
    ("内核", "zhc.py"),
    ("桥", os.path.join("桥", "zhc_bridge.py")),
    ("桌面壳", os.path.join("桌面壳", "src", "main.rs")),
    ("知识库", os.path.join("知识库", "知识库.py")),
    ("签名", os.path.join("安全", "签名.py")),
    ("完整性", os.path.join("安全", "完整性.py")),
    ("哨兵", os.path.join("安全", "哨兵.py")),
    ("水印", os.path.join("安全", "水印.py")),
    ("授权", os.path.join("安全", "授权.py")),
    ("发行标记", os.path.join("安全", "发行标记.txt")),
]

# 篡改后的处置档位：内核/签名类被改即拒跑，其余核心降级
_角色档位 = {
    "内核": 档_拒跑,
    "签名": 档_拒跑,
    "完整性": 档_拒跑,
    "哨兵": 档_拒跑,
    "水印": 档_降级,
    "授权": 档_拒跑,
    # 桥必须是拒跑档：桥是面向编辑器的独立入口，自身又须锚住 安全/哨兵.py 的摘要。
    # 若停在降级档，攻击者改桥（例如删掉 _安全自检入口 的调用）只会得到 2，桥照常服务，
    # 等于把这条入口的整套校验摘掉还继续跑。实测用例 H（改桥追加一字节）曾由此放行。
    "桥": 档_拒跑,
    "桌面壳": 档_降级,
    "知识库": 档_降级,
    "发行标记": 档_拒跑,
}

_清单名 = "指纹清单.json"
_签名名 = "指纹清单.sig"
_公钥名 = "公钥.txt"
_私钥名 = "私钥.txt"


class Mxh_安全_完整性错误(Exception):
    pass


def 安全目录():
    return os.path.dirname(os.path.abspath(__file__))


def 工程根目录():
    return os.path.dirname(安全目录())


def _规范化(obj):
    """稳定序列化，保证签名与验签两侧字节完全一致。"""
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def _有效公钥(显式=None, 目录=None):
    """
    取校验用公钥。取序经加固：内置公钥恒优先，磁盘上的 公钥.txt 只作为一致性旁证。

    【为什么要改】原实现「目录/公钥.txt 优先于内置值」。攻击者只要替换这个不在清单
    内的小文本，再用自己的密钥对重签清单，就能在不改动任何受保护代码的前提下把整包
    洗成「正品」—— 这是一条完整的绕过链。现在磁盘公钥不再参与决策，且本文件内置值的
    指纹由 安全/哨兵.py 与 zhc.py、桥 三处独立锁定，改内置值必然对不上任何一处。
    显式传入仅用于单元测试沙盒，正式调用链不会走该分支。
    """
    if 显式:
        return 显式
    if 内置公钥:
        return 内置公钥
    if 目录:
        p0 = os.path.join(目录, _公钥名)
        if os.path.isfile(p0):
            with open(p0, "r", encoding="utf-8-sig") as f:
                值 = f.read().strip()
            if 值:
                return 值
    p = os.path.join(安全目录(), _公钥名)
    if os.path.isfile(p):
        with open(p, "r", encoding="utf-8-sig") as f:
            return f.read().strip()
    return ""


def Mxh_公钥指纹():
    """内置公钥的 sha256（大写十六进制），供 安全/哨兵.py 交叉比对，防止内置公钥被替换。"""
    return hashlib.sha256(内置公钥.encode("utf-8")).hexdigest().upper()


# ---------------- 构建 ----------------


def Mxh_构建清单(根=None, 版本=None, 私钥hex=None, 登记表=None):
    """扫描核心资产生成清单并签名，返回 (清单dict, 签名字节)。"""
    根 = 根 or 工程根目录()
    登记表 = 登记表 or 核心资产
    条目 = []
    缺失 = []
    可选缺口 = {"安全/发行标记.txt"}
    for 角色, 相对 in 登记表:
        绝对 = os.path.join(根, 相对)
        if not os.path.isfile(绝对):
            if 相对.replace("\\", "/") in 可选缺口:
                continue
            缺失.append(相对)
            continue
        条目.append({
            "路径": 相对.replace("\\", "/"),
            "角色": 角色,
            "字节": os.path.getsize(绝对),
            "摘要": _签名.Mxh_文件摘要(绝对),
        })
    清单 = {
        "口径": 口径,
        "版本": 版本 or "",
        "生成时刻": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "算法": "sha256",
        "文件": 条目,
    }
    if 私钥hex is None:
        私钥hex = _读私钥()
    签 = _签名.Mxh_签名(私钥hex, _规范化(清单))
    return 清单, 签, 缺失


def Mxh_写清单(清单, 签, 目录=None):
    目录 = 目录 or 安全目录()
    with open(os.path.join(目录, _清单名), "w", encoding="utf-8") as f:
        json.dump(清单, f, ensure_ascii=False, indent=2, sort_keys=True)
    with open(os.path.join(目录, _签名名), "wb") as f:
        f.write(签)
    return os.path.join(目录, _清单名)


def _读私钥():
    p = os.path.join(安全目录(), _私钥名)
    if not os.path.isfile(p):
        raise Mxh_安全_完整性错误("缺少私钥 " + p + "，请先执行 安全工厂.py 密钥")
    with open(p, "r", encoding="utf-8-sig") as f:
        return f.read().strip()


def Mxh_初始化密钥(覆盖=False):
    """生成密钥对落盘。私钥仅本机持有，禁止随分发物下发。"""
    私钥p = os.path.join(安全目录(), _私钥名)
    公钥p = os.path.join(安全目录(), _公钥名)
    if os.path.isfile(私钥p) and not 覆盖:
        return False, "私钥已存在，未覆盖（如需重建加 --覆盖）"
    私, 公 = _签名.Mxh_生成密钥对()
    with open(私钥p, "w", encoding="utf-8") as f:
        f.write(私 + "\n")
    with open(公钥p, "w", encoding="utf-8") as f:
        f.write(公 + "\n")
    return True, "公钥 " + 公


# ---------------- 校验 ----------------


def Mxh_环境探测():
    """返回 (可疑项列表, 是否高危)。调试/注入类环境一律视为可疑。"""
    可疑 = []
    高危 = False
    # 1) 调试器附着：sys.gettrace 或 threading.settrace 残留
    if sys.gettrace() is not None:
        可疑.append("检测到跟踪钩子（sys.gettrace 非空）")
        高危 = True
    # 2) Python 调试/检查环境变量
    for 名 in ("PYTHONINSPECT", "PYTHONBREAKPOINT", "PYDEVD_USE_FRAME_EVAL", "ZHC_DEBUG"):
        值 = os.environ.get(名)
        if 值 and 值 not in ("0", ""):
            可疑.append("环境变量 " + 名 + "=" + 值)
            高危 = True if 名 != "ZHC_DEBUG" else 高危
    # 3) 进程内已加载第三方调试器/注入器模块
    for 模块 in ("pydevd", "debugpy", "ptvsd", "pdb", "frida"):
        if 模块 in sys.modules:
            可疑.append("进程内已加载调试模块 " + 模块)
            高危 = True
    # 4) 断点残留
    if hasattr(sys, "breakpointhook") and getattr(sys, "breakpointhook").__module__ not in ("sys", "builtins"):
        可疑.append("breakpointhook 被替换")
        高危 = True
    return 可疑, 高危


def Mxh_校验(根=None, 公钥=None, 做环境探测=True, 清单目录=None):
    """
    返回报告 dict：
      {"档位": 0..3, "档名": str, "原因": [..], "明细": {..}}
    只读，不改任何文件。清单目录仅供沙盒回归测试指定，生产留空取本模块目录。
    """
    根 = 根 or 工程根目录()
    目录 = 清单目录 or 安全目录()
    报告 = {"档位": 档_通过, "档名": _档名[档_通过], "原因": [], "明细": {}, "口径": 口径}
    原因 = 报告["原因"]

    清单p = os.path.join(目录, _清单名)
    签名p = os.path.join(目录, _签名名)
    if not os.path.isfile(清单p) or not os.path.isfile(签名p):
        报告.update({"档位": 档_降级, "档名": _档名[档_降级]})
        原因.append("缺少指纹清单或签名，来源不可验证")
        return 报告

    try:
        with open(清单p, "r", encoding="utf-8") as f:
            清单 = json.load(f)
        with open(签名p, "rb") as f:
            签 = f.read()
    except (OSError, ValueError) as e:
        报告.update({"档位": 档_拒跑, "档名": _档名[档_拒跑]})
        原因.append("清单/签名读取失败：" + str(e))
        return 报告

    pk = _有效公钥(公钥, 目录)
    if not pk:
        报告.update({"档位": 档_降级, "档名": _档名[档_降级]})
        原因.append("未配置公钥，无法验签")
        return 报告

    try:
        验签过 = _签名.Mxh_验签(pk, _规范化(清单), 签)
    except _签名.Mxh_安全_签名错误 as e:
        报告.update({"档位": 档_拒跑, "档名": _档名[档_拒跑]})
        原因.append("验签异常：" + str(e))
        return 报告
    if not 验签过:
        报告.update({"档位": 档_拒跑, "档名": _档名[档_拒跑]})
        原因.append("清单签名无效：清单被改写或非本机签发")
        return 报告

    最高 = 档_通过
    明细 = {}
    缺文件 = 0
    for 项 in 清单.get("文件", []):
        相对 = 项.get("路径", "")
        角色 = 项.get("角色", "其他")
        绝对 = os.path.join(根, 相对.replace("/", os.sep))
        if not os.path.isfile(绝对):
            明细[相对] = "缺失"
            缺文件 += 1
            最高 = max(最高, _角色档位.get(角色, 档_降级))
            continue
        实到 = os.path.getsize(绝对)
        实摘 = _签名.Mxh_文件摘要(绝对)
        if 实到 != 项.get("字节") or 实摘 != 项.get("摘要"):
            明细[相对] = "被修改"
            最高 = max(最高, _角色档位.get(角色, 档_降级))
        else:
            明细[相对] = "一致"

    if 最高:
        改 = [k for k, v in 明细.items() if v != "一致"]
        原因.append("核心资产变动 %d 项：%s" % (len(改), "、".join(改[:8]) + ("…" if len(改) > 8 else "")))

    if 做环境探测:
        可疑, 高危 = Mxh_环境探测()
        if 可疑:
            报告["环境"] = 可疑
            if 高危:
                最高 = max(最高, 档_降级)
            else:
                最高 = max(最高, 档_提醒)
            原因.append("运行环境可疑：" + "；".join(可疑[:4]))

    报告["明细"] = 明细
    报告["档位"] = 最高
    报告["档名"] = _档名[最高]
    if not 原因:
        原因.append("核心资产 %d 项全部一致，环境无异常" % len(清单.get("文件", [])))
    return 报告


# ---------------- 处置 ----------------


def Mxh_输出报告(报告, 流=None):
    流 = 流 or sys.stdout
    行 = ["[安全自检] 口径 " + 报告.get("口径", 口径) + " · 结论 " + 报告.get("档名", "?")]
    for r in 报告.get("原因", []):
        行.append("           " + r)
    环境 = 报告.get("环境") or []
    if 环境:
        行.append("           环境：" + "；".join(环境))
    for k, v in 报告.get("明细", {}).items():
        if isinstance(v, list):
            行.append("           " + k + "：" + "；".join(v))
        elif v != "一致":
            行.append("           " + k + " -> " + v)
    print("\n".join(行), file=流, flush=True)


def Mxh_处置(报告, 严格=True, 静默=False):
    """
    按档位执行处置并返回退出码（0 继续 / 3 终止）。
    严格=True 时：档 3 直接返回 3（调用方应 sys.exit），档 2 设置降级标志。
    任何情况下都不删改用户文件，只做运行态限制。
    """
    档 = 报告.get("档位", 档_通过)
    if not 静默 and 档 != 档_通过:
        Mxh_输出报告(报告, sys.stderr)
    if 档 == 档_拒跑:
        print("[安全自检] 核心代码已被改动或来源不可信，已停止运行。"
              "如为自研分支，请用正式私钥重建指纹清单。", file=sys.stderr, flush=True)
        return 3 if 严格 else 0
    if 档 == 档_降级:
        os.environ["ZHC_SAFE_MODE"] = "DEGRADED"
        if not 静默:
            print("[安全自检] 已进入降级模式：智能与桥能力受限。", file=sys.stderr, flush=True)
        return 0
    if 档 == 档_提醒:
        os.environ["ZHC_SAFE_MODE"] = "NOTICE"
        return 0
    os.environ["ZHC_SAFE_MODE"] = "OK"
    return 0


def Mxh_启动自检(严格=True, 静默=True):
    """
    供 zhc.py / zhc_bridge.py 入口调用的最小钩子。
    吞掉一切内部异常，保证业务可用性优先；返回退出码（0 继续 / 3 终止）。
    """
    try:
        报告 = Mxh_校验()
        return Mxh_处置(报告, 严格=严格, 静默=静默)
    except Exception:  # noqa: BLE001 自检不得中断业务
        return 0


def Mxh_发行标记(根=None):
    """读取发行标记。文件存在即视为发行包（开发环境没有此文件）。"""
    根 = 根 or 工程根目录()
    p = os.path.join(根, "安全", "发行标记.txt")
    if not os.path.isfile(p):
        return None
    try:
        with open(p, "r", encoding="utf-8-sig") as f:
            标记 = json.load(f)
    except (OSError, ValueError):
        return {"口径": "损坏"}
    return 标记


def Mxh_写发行标记(版本="", 渠道="", 客户="", 私钥hex=None, 根=None):
    """打包发行时写入标记；该文件会进入指纹清单，删除或改写即触发档 3。"""
    根 = 根 or 工程根目录()
    if 私钥hex is None:
        私钥hex = _读私钥()
    标记 = {
        "口径": "ZHC-DIST-1.0",
        "版本": 版本 or "",
        "渠道": 渠道 or "",
        "客户": 客户 or "",
        "签发时刻": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }
    标记["签名"] = _签名.Mxh_签名(私钥hex, _规范化(标记)).hex().upper()
    p = os.path.join(根, "安全", "发行标记.txt")
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        json.dump(标记, f, ensure_ascii=False, indent=2, sort_keys=True)
    return p, 标记


def Mxh_业务自检(严格=True, 静默=False):
    """
    入口统一自检（完整性 + 发行授权）。
    - 开发环境（无 安全\\发行标记.txt）：只做完整性校验，不要求授权；
    - 发行环境（有发行标记且已入指纹清单）：授权必须有效，否则退出码 3。
    发行标记自身登记在清单中，靠删除它来绕过授权的做法会先触发完整性档 3。
    """
    if Mxh_启动自检(严格=True, 静默=静默) >= 档_拒跑:
        return 3
    if Mxh_发行标记() is None:
        return 0
    try:
        import 授权 as _授权
        状 = _授权.Mxh_授权状态()
    except Exception:  # noqa: BLE001 授权模块缺失时不得放行发行包
        if not 静默:
            print("[安全自检] 发行版授权模块不可用，已停止运行。", file=sys.stderr, flush=True)
        return 3 if 严格 else 0
    if not 状.get("有效"):
        if not 静默:
            print("[安全自检] 发行版未通过授权校验：" + "；".join(状.get("原因", [])),
                  file=sys.stderr, flush=True)
        return 3 if 严格 else 0
    os.environ["ZHC_SAFE_LICENSE"] = str(状.get("客户", ""))
    return 0


if __name__ == "__main__":
    好, 说 = _签名.Mxh_算法自检()
    print("[签名算法] " + ("通过 " if 好 else "失败 ") + 说)
    r = Mxh_校验()
    Mxh_输出报告(r)
    sys.exit(0 if r["档位"] <= 档_提醒 else 2)
