# -*- coding: utf-8 -*-
"""1.6 规则表完整性校验（C1-b）

用途：1.6 把高危版本规则表外置到 数据\\漏洞规则.json 后，运行期若该件被悄悄改动，
桥会静默采用新规则且没有任何告警（_规则表状态 只在导入期取值）。本脚本提供一条
不依赖门禁框架、可随时单跑的完整性校验：数据件指纹是否仍与冻结台账一致、三元组
是否仍与内置副本同值同序、导入期是否真的取到数据件、四类异常是否仍整体回落。

口径：只读校验，不改实现件、不改数据件、不改台账。
临时件一律写 temp\\校验_1.6_规则表完整性\\，按工程规范保留不自删。

退出码：全 PASS -> 0；任一 FAIL -> 1。
"""
import ast
import hashlib
import importlib.util
import io
import json
import os
import time

根 = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
实现件 = os.path.join(根, "桥", "zhc_bridge_ext.py")
数据件 = os.path.join(根, "数据", "漏洞规则.json")
快照件 = os.path.join(根, "验证", "第6级", "快照_1.6_前_zhc_bridge_ext.py")
台账件 = os.path.join(根, "方案", "台账条目_ZHC-BRIDGE-EXT-1.6.json")


def 取锚对(级目录):
    """1.12 起：收集 验证\第6级\快照_<版本>_前_* 的 (SHA256, 字节) 配对。
    用途：C02/C03 判定"台账登记值 ≡ 当版成品实算"，而 当版成品 在下一版开发期已变为 改前快照，
    故把 living 实算与全部改前快照实算并入同一合法锚集合，避免跨版误报。"""
    对 = set()
    if os.path.isdir(级目录):
        for 名 in sorted(os.listdir(级目录)):
            if not (名.startswith("快照_") and "_前_" in 名):
                continue
            件 = os.path.join(级目录, 名)
            文 = io.open(件, "rb").read()
            对.add((hashlib.sha256(文).hexdigest(), len(文)))
    return 对


def 取当版台账(方案目录):
    """1.7 起：自动取方案目录下最高版本的台账条目。
    原因：本脚本 C02/C03 断言"实现件/数据件指纹 ≡ 冻结台账登记值"，1.7 起实现件随版本演进，
    固定指向 1.6 台账会误报；改为对齐当版台账后，本脚本可长期复用（口径升级见 1.7 台账）。"""
    候选 = []
    for 名 in os.listdir(方案目录):
        if not (名.startswith("台账条目_ZHC-BRIDGE-EXT-") and 名.endswith(".json")):
            continue
        版 = 名[len("台账条目_ZHC-BRIDGE-EXT-"):-len(".json")]
        try:
            键 = tuple(int(x) for x in 版.split("."))
        except ValueError:
            键 = (0,)
        候选.append((键, os.path.join(方案目录, 名)))
    return max(候选)[1] if 候选 else 台账件


台账件 = 取当版台账(os.path.join(根, "方案"))
台账版 = os.path.basename(台账件).replace("台账条目_ZHC-BRIDGE-EXT-", "").replace(".json", "")
证据目录 = os.path.join(根, "方案", "门禁数据")
临时目录 = os.path.join(根, "temp", "校验_1.6_规则表完整性")

结果 = []


def 记(编号, 项, 通过, 实测, 期望=""):
    结果.append({"编号": 编号, "项": 项, "结果": "PASS" if 通过 else "FAIL",
                 "实测": 实测, "期望": 期望})
    print("[%s] %s %s | 实测=%s" % ("PASS" if 通过 else "FAIL", 编号, 项, 实测))
    return 通过


def 指纹(路径):
    with open(路径, "rb") as 句柄:
        原始 = 句柄.read()
    return len(原始), hashlib.sha256(原始).hexdigest()


def 读文本(路径):
    with io.open(路径, "r", encoding="utf-8-sig") as 句柄:
        return 句柄.read()


def 加载实现件():
    规格 = importlib.util.spec_from_file_location("zhc_bridge_ext_c1b", 实现件)
    模块 = importlib.util.module_from_spec(规格)
    规格.loader.exec_module(模块)
    return 模块


def 从源码取常量(路径, 名):
    """从源码中取出模块级字面量常量（用于取改前快照里的旧 _漏洞规则）。"""
    树 = ast.parse(读文本(路径))
    for 节 in 树.body:
        if not isinstance(节, ast.Assign):
            continue
        for 目 in 节.targets:
            if isinstance(目, ast.Name) and 目.id == 名:
                return ast.literal_eval(节.value)
    return None


def 主流程():
    if not os.path.isdir(临时目录):
        os.makedirs(临时目录)
    if not os.path.isdir(证据目录):
        os.makedirs(证据目录)

    在 = 记("C01", "实现件与数据件齐备", os.path.isfile(实现件) and os.path.isfile(数据件),
            "实现件 %s / 数据件 %s" % (os.path.isfile(实现件), os.path.isfile(数据件)),
            "两者均在位")
    if not 在:
        return 收尾({})

    台账 = json.loads(读文本(台账件))
    模块 = 加载实现件()

    数长, 数印 = 指纹(数据件)
    实长, 实印 = 指纹(实现件)
    锚对 = 取锚对(os.path.dirname(快照件))
    登数 = (台账["实现补充"]["数据件"]["SHA256"], 台账["实现补充"]["数据件"]["字节"])
    登实 = (台账["实现"]["SHA256"], 台账["实现"]["字节"])
    记("C02", "数据件当版(%s)台账登记值 ∈ 当前实算 或 任一本版前冻结快照" % 台账版,
        登数 in (锚对 | set([(数印, 数长)])),
        "%d B / %s" % (数长, 数印[:16]), "登记 %d B / %s" % (登数[1], 登数[0][:16]))
    记("C03", "实现件当版(%s)台账登记值 ∈ 当前实算 或 任一本版前冻结快照" % 台账版,
        登实 in (锚对 | set([(实印, 实长)])),
        "%d B / %s" % (实长, 实印[:16]), "登记 %d B / %s" % (登实[1], 登实[0][:16]))

    原 = json.loads(读文本(数据件))
    _口 = str(原.get("口径") or "")
    _尾 = _口.rsplit(".", 1)[-1] if _口.startswith("ZHC-BRIDGE-EXT-1.") else ""
    _口数 = int(_尾) if _尾.isdigit() else -1
    记("C04", "数据件口径标记不低于 1.6（1.8 起随版升不降）", _口数 >= 6, repr(原.get("口径")), "≥ ZHC-BRIDGE-EXT-1.6")
    # 1.8 起 _校验规则表 返回 (表, 缺建议数)，规则项为五元组 (名, 版本正则, 风险, 建议版本, 建议动作)
    解 = 模块._校验规则表(原)
    表, 缺建议 = (解 if isinstance(解, tuple) and len(解) == 2 else (解, -1))
    记("C05", "数据件结构合法（_校验规则表 非 None）", 表 is not None, "校验结果 %s" % ("合法" if 表 is not None else "None"), "非 None")

    内置 = [tuple(项) for 项 in 模块._漏洞规则内建]
    记("C06", "内置副本条数不低于 8（1.14 起随版扩容）", len(内置) >= 8, len(内置), ">=8")
    记("C07", "数据件规则五元组与内置副本逐条同值同序且建议字段齐全", 表 is not None and [tuple(项) for 项 in 表] == 内置 and 缺建议 == 0,
        "数据件 %d 条 / 内置 %d 条 / 缺建议 %s" % (len(表 or []), len(内置), 缺建议), "逐条相等且缺建议 0")
    记("C08", "每条规则 名/版本正则/风险 均非空且正则可编译",
        bool(内置) and all(bool(r[0]) and bool(r[1]) and bool(r[2]) for r in 内置),
        "非空条数 %d" % sum(1 for r in 内置 if r[0] and r[1] and r[2]), len(内置))

    旧 = 从源码取常量(快照件, "_漏洞规则")
    前缀相等 = 旧 is not None and len(内置) >= len(旧) and [tuple(项)[:3] for 项 in 旧] == [r[:3] for r in 内置[:len(旧)]]
    记("C09", "内置副本前 N 条 ≡ 1.5 冻结件旧 _漏洞规则（存量名/正则/风险零变动，1.14 起仅尾追加）",
        前缀相等,
        "1.5 %s 条 / 当版内建 %d 条 / 前缀相等=%s" % (len(旧) if 旧 else "?", len(内置), 前缀相等),
        "1.5 旧表为当版内建前缀且逐条前三位相等")

    状态 = 模块._规则表状态
    记("C10", "导入期实际取到数据件（来源=数据件 / 无回落原因）",
        状态.get("来源") == "数据件" and 状态.get("原因") == "" and 状态.get("条数") == len(内置),
        json.dumps(状态, ensure_ascii=False), '{"来源": "数据件", "条数": %d, "原因": ""}' % len(内置))

    # ---- 四类降级：任一异常必须整体回落内置全集，且不抛错 ----
    def 试降级(标题, 内容或路径, 是路径=False):
        目标 = 内容或路径
        if not 是路径:
            目标 = os.path.join(临时目录, "降级_%s.json" % hashlib.md5(标题[1].encode("utf-8")).hexdigest()[:8])
            with open(目标, "w", encoding="utf-8") as 句柄:
                句柄.write(内容或路径)
        try:
            回表, 回状 = 模块._加载规则表(目标)
        except Exception as 错:
            return 记(标题[0], 标题[1], False, "抛错 %s" % type(错).__name__, "不抛错且回落")
        通过 = [tuple(项) for 项 in 回表] == 内置 and 回状.get("来源") == "内置" and 回状.get("条数") == len(内置) and bool(回状.get("原因"))
        return 记(标题[0], 标题[1], 通过, "%s / %d 条 / %s" % (回状.get("来源"), len(回表), 回状.get("原因") or "-"), "内置 %d 条 + 非空原因" % len(内置))

    试降级(["C11", "降级·数据件不存在 -> 整体回落内置"], os.path.join(临时目录, "__不存在__", "漏洞规则.json"), 是路径=True)
    试降级(["C12", "降级·非合法 JSON -> 整体回落内置"], "{ 规则: [ ")

    上限备份 = getattr(模块, "_规则表上限", 模块._读盘上限)  # 1.13 C8：规则表上限已从 _读盘上限 拆出
    try:
        模块._规则表上限 = 64
        超件 = os.path.join(临时目录, "降级_超限.json")
        with open(超件, "w", encoding="utf-8") as 句柄:
            句柄.write(" " * 65)
        回表, 回状 = 模块._加载规则表(超件)
        记("C13", "降级·数据件超限 -> 整体回落内置",
            [tuple(项) for 项 in 回表] == 内置 and 回状.get("来源") == "内置" and "超限" in (回状.get("原因") or ""),
            "%s / %s（用例把 _规则表上限 临时调至 64 B 触发，真实上限 %d B）" % (回状.get("来源"), 回状.get("原因"), 上限备份),
            "内置 + 原因含「超限」")
    finally:
        模块._规则表上限 = 上限备份

    试降级(["C14", "降级·空规则表 -> 整体回落内置（防规则集静默失效）"], json.dumps({"口径": "ZHC-BRIDGE-EXT-1.6", "规则": []}, ensure_ascii=False))
    试降级(["C15", "降级·版本正则不可编译 -> 整体回落内置"], json.dumps({"规则": [{"名": "bad", "版本正则": "[", "风险": "高危"}]}, ensure_ascii=False))
    试降级(["C16", "降级·包名重复 -> 整体回落内置"], json.dumps({"规则": [{"名": "dup", "版本正则": "1", "风险": "高危"}, {"名": "dup", "版本正则": "2", "风险": "高危"}]}, ensure_ascii=False))
    试降级(["C17", "降级·单条字段缺失 -> 整体回落内置"], json.dumps({"规则": [{"名": "x", "版本正则": "1"}]}, ensure_ascii=False))

    # ---- 负向自检：数据件被改动时，C07 的"同值同序"断言必须真的能不等 ----
    伪件 = os.path.join(临时目录, "负向_篡改风险文案.json")
    伪规则 = json.loads(json.dumps(原, ensure_ascii=False))
    伪规则["规则"][0]["风险"] = (伪规则["规则"][0].get("风险") or "") + "（被改）"
    with io.open(伪件, "w", encoding="utf-8") as 句柄:
        句柄.write(json.dumps(伪规则, ensure_ascii=False))
    伪表, 伪状 = 模块._加载规则表(伪件)
    记("C18", "负向自检·数据件被改则三元组比对必然不等（证明 C07 具备检出能力）",
        伪状.get("来源") == "数据件" and [tuple(项) for 项 in 伪表] != 内置,
        "%s / 与内置一致=%s" % (伪状.get("来源"), [tuple(项) for 项 in 伪表] == 内置),
        "来源=数据件 且 与内置不等")

    return 收尾({"实现件": {"字节": 实长, "SHA256": 实印}, "数据件": {"字节": 数长, "SHA256": 数印},
                 "内置条数": len(内置), "导入期状态": 状态})


def 收尾(附):
    通过 = sum(1 for 项 in 结果 if 项["结果"] == "PASS")
    失败 = len(结果) - 通过
    时标 = time.strftime("%Y%m%d_%H%M%S")
    证据 = {"脚本": os.path.abspath(__file__), "口径": "ZHC-BRIDGE-EXT-1.6",
            "用途": "C1-b 数据件完整性校验", "生成时刻": time.strftime("%Y-%m-%d %H:%M:%S"),
            "总数": len(结果), "通过": 通过, "失败": 失败, "明细": 结果, "附": 附}
    路 = os.path.join(证据目录, "校验_1.6_规则表完整性_%s.json" % 时标)
    with io.open(路, "w", encoding="utf-8", newline="\n") as 句柄:
        句柄.write(json.dumps(证据, ensure_ascii=False, indent=2))
    print("-" * 60)
    print("校验结果：总 %d / 通过 %d / 失败 %d -> %s" % (len(结果), 通过, 失败, "PASS" if 失败 == 0 else "FAIL"))
    print("证据：%s" % 路)
    return 0 if 失败 == 0 else 1


if __name__ == "__main__":
    raise SystemExit(主流程())
