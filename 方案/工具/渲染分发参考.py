# -*- coding: utf-8 -*-
"""从 契约_<最新>.json 渲染分发包 references（全量人读参考 ＋ 错误码表）。

取代 `渲染分发参考_1.4.py` / `渲染分发参考_1.5.py`。旧版把契约版本号、产物件名、
标题文本全部硬编码在代码里，每升一版就得复制改造一份脚本、再内联裸跑一次——
1.0.6 → 1.0.7 这一轮正是这么干的，脚本没落盘，于是盘上的
`契约_1.6_全量参考.md`(21883 B) 与 `错误码表_E_1.5.md`(8748 B) 两份交付件
**无生成器、不可复现**：C11 只核四目录计数同值、两渠道同源，不核"能不能重新渲出来"，
所以红灯不亮。本版改为从 `方案/契约_*.json` 自动发现最新契约，
件名、标题、正文里出现的契约号全部由契约族版本导出，升版只需换 json，不再改脚本。

用法：
    python 方案\\工具\\渲染分发参考.py                  # 演练：只渲染到内存并与盘上件比对，不写盘
    python 方案\\工具\\渲染分发参考.py --写              # 写盘（默认单目录 skill/laomeng-zhc）
    python 方案\\工具\\渲染分发参考.py --写 --四目录     # 四目录全渲，并断言四份逐字节同源
    python 方案\\工具\\渲染分发参考.py --契约 1.6 --写   # 显式指定契约族版本

只读 json，不改任何冻结件；不硬编码 44 / 72 / 39 / 38 一类真值，全部现算，
契约一变而本脚本不改，就能把落差打出来（这正是它作为生成器而非留影的价值）。

1.0.9 期补一段：`①语法集.预留关键字`（契约 1.7 新增字段）一并渲染成人读小节，
字段不存在则整段不出，向前兼容 1.6 及更早；这样 references 里能直接读到
「`接受` 是预留词、无语法作用、误写会被 E208 拦下」，而不必去翻机器件。
"""
import io
import json
import os
import sys

# ── 码表版本线：独立于契约线的序列 ───────────────────────────────
# 1.0.6 期定为 E 1.5，1.0.7 未升（错误码位 38 个未变）。该值不写在契约 json 里，
# 只能由人工在此推进；推进时改这一行即可，**不要**再复制脚本改件名。
码表版本线 = "1.5"

四目录 = [os.path.join("skill", "laomeng-zhc"),
          os.path.join("skill", "laomeng-zhc-agent"),
          os.path.join("skillhub", "laomeng-zhc"),
          os.path.join("skillhub", "laomeng-zhc-agent")]

根 = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
方案 = os.path.join(根, "方案")
分发 = os.path.join(根, "分发")

def 原(值):
    if isinstance(值, bool):
        return "是" if 值 else "否"
    if 值 is None:
        return "—"
    if isinstance(值, (int, float)):
        return str(值)
    if isinstance(值, str):
        return 值.replace("|", "\\|").replace("\n", " ")
    return json.dumps(值, ensure_ascii=False)

def 递归(值, 缩=0):
    出 = []
    空 = "  " * 缩
    if isinstance(值, dict):
        for k, v in 值.items():
            if isinstance(v, (dict, list)):
                出.append("%s- **%s**" % (空, k))
                出 += 递归(v, 缩 + 1)
            else:
                出.append("%s- %s：%s" % (空, k, 原(v)))
    elif isinstance(值, list):
        for x in 值:
            if isinstance(x, (dict, list)):
                出 += 递归(x, 缩)
            else:
                出.append("%s- %s" % (空, 原(x)))
    else:
        出.append("%s- %s" % (空, 原(值)))
    return 出

def 找契约(指定=None):
    """返回 (路径, 契约对象)。指定版本则精确匹配，否则取契约族版本最大者。"""
    候选 = []
    for f in os.listdir(方案):
        if not (f.startswith("契约_") and f.endswith(".json")):
            continue
        p = os.path.join(方案, f)
        try:
            J = json.load(io.open(p, encoding="utf-8"))
        except Exception:  # noqa: BLE001 —— 坏件跳过并如实上报
            print("跳过不可解析的契约件：", f)
            continue
        族 = str(J.get("契约族版本") or "")
        if not 族:
            continue
        候选.append((tuple(int(x) for x in 族.split(".")), p, J))
    if not 候选:
        raise SystemExit("方案/ 下没有可用的 契约_*.json（需含「契约族版本」字段）")
    if 指定:
        精确 = [c for c in 候选 if c[1].endswith("契约_%s.json" % 指定)]
        if not 精确:
            raise SystemExit("未找到 方案/契约_%s.json" % 指定)
        _, p, J = 精确[0]
        return p, J
    _, p, J = max(候选, key=lambda c: c[0])
    return p, J

def 关键字口径(J):
    """现算 保留词 / 纯关键字 / 分组内 / 组外纯 / 组外内置，口径同 C13 与 C11。"""
    语 = J["①语法集"]
    组 = 语["分组"]
    全表 = 语["关键字全表"]
    内置集 = set(J["②内置函数表"]["条目"])
    组内 = sum(len(v) for v in 组.values())
    组项 = set()
    for v in 组.values():
        组项 |= set(v)
    组外 = [w for w in 全表 if w not in 组项]
    组外纯 = [w for w in 组外 if w not in 内置集]
    组外内置 = [w for w in 组外 if w in 内置集]
    return {"保留词": len(全表), "纯关键字": 组内 + len(组外纯), "组内": 组内,
            "组外纯": 组外纯, "组外内置": 组外内置}

def 渲染全量(J):
    族 = str(J["契约族版本"])
    语 = J["①语法集"]
    口 = 关键字口径(J)
    L = []
    L.append("# ZHC 编译器契约 %s · 全量参考（人读版）" % 族)
    L.append("")
    L.append("> 契约族版本 **%s** / 内部修订 **%s** / 生成时刻 %s" % (
        J["契约族版本"], J["契约版本"], J["生成时刻"]))
    L.append("> 口径：%s" % J["口径"])
    L.append("> 本文件由 `契约_%s.json` 自动渲染，与该机器件逐项一致；按「只增不改」演进，仅供阅读与查表。" % 族)
    L.append("")

    # 一、语法集
    L.append("## 一、语法集")
    L.append("")
    L.append("保留词合计 **%d** ＝ 关键字 **%d**（分组 %d 项 + 字面量 `%s`）＋ 内置函数名 **%d**（与关键字不重复计）。" % (
        口["保留词"], 口["纯关键字"], 口["组内"],
        "、".join(口["组外纯"]) or "空", len(口["组外内置"])))
    L.append("其中 `输入` 既是关键字又是内置函数名。词法上全部禁止作标识符。")
    L.append("最长匹配：%s；转义：%s" % (原(语["最长匹配"]), 语["转义"]))
    L.append("")
    L.append("| 分组 | 关键字 |")
    L.append("| --- | --- |")
    for g, ks in 语["分组"].items():
        L.append("| %s | %s |" % (g, "、".join(ks)))
    L.append("")
    L.append("运算符（%d）：%s" % (len(语["运算符"]), " ".join("`%s`" % x for x in 语["运算符"])))
    L.append("")
    L.append("语句形态（%d）：" % len(语["语句形态"]))
    for x in 语["语句形态"]:
        L.append("- `%s`" % x)
    L.append("")
    # 预留关键字（契约 1.7 起才有该字段；无字段则整段不出，向前兼容 1.6 及更早）
    预 = 语.get("预留关键字") or {}
    if 预:
        L.append("预留关键字（%d，**无语法作用**，禁止按它写代码）：" % len(预))
        L.append("")
        for 名, d in 预.items():
            L.append("- `%s`：%s" % (名, 原(d.get("状态", "预留"))))
            for k, v in d.items():
                if k == "状态":
                    continue
                L.append("  - %s：%s" % (k, 原(v)))
        L.append("")
    L.append("类型映射：")
    L.append("")
    L.append("| ZHC 类型 | C 类型 |")
    L.append("| --- | --- |")
    for k, v in 语["类型映射"].items():
        L.append("| %s | `%s` |" % (k, 语["C类型"].get(k, v)))
    L.append("")

    # 二、内置函数表
    内 = J["②内置函数表"]
    L.append("## 二、内置函数表（%s 个）" % 内["总数"])
    L.append("")
    L.append("入口单一来源：%s；两表键一致：%s" % (内["入口单一来源"], 原(内["两表键一致"])))
    L.append("")
    L.append("| 函数 | 签名 | 参数个数 | 说明 |")
    L.append("| --- | --- | --- | --- |")
    for 名, d in 内["条目"].items():
        ar = ("%s~%s" % (d["参数最少"], d["参数最多"])
              if d["参数最少"] != d["参数最多"] else str(d["参数最少"]))
        L.append("| %s | `%s` | %s | %s |" % (名, 原(d["签名"]), ar, 原(d["说明"])))
    L.append("")

    # 三、错误结构
    错 = J["③错误结构"]
    放映 = 错["已落地码位"]
    L.append("## 三、错误结构")
    L.append("")
    L.append("现状：%s" % 错["现状"])
    L.append("")
    L.append("码段分配：")
    for k, v in 错["码段分配"].items():
        L.append("- `%s`：%s" % (k, v))
    L.append("")
    L.append("已落地码位 **%d** 个（码位一经分配永不复用，空置位不回收）：" % len(放映))
    L.append("")
    L.append("| 码位 | raise 处行号 | 出现行号 |")
    L.append("| --- | --- | --- |")
    for c, d in 放映.items():
        L.append("| `%s` | %s | %s |" % (
            c, d.get("行号", "—"), ", ".join(str(x) for x in d.get("全部行号", [])) or "—"))
    L.append("")
    L.append("缺项（%d）：" % len(错["缺项"]))
    for x in 错["缺项"]:
        L.append("- %s" % x)
    L.append("")
    L.append("> 规划稿码位（E1xxx/E2xxx，%d 条）未落地，不作为现行契约；详见机器件 `③错误结构.码表_规划稿_未落地`。"
             % 错["码表_规划稿_未落地"]["条数"])
    L.append("")

    # 四、CLI
    cli = J["④CLI契约"]
    L.append("## 四、CLI 契约")
    L.append("")
    L.append("| 参数 | 必需 | 默认 | 取值 | 说明 |")
    L.append("| --- | --- | --- | --- | --- |")
    for p in cli["参数"]:
        L.append("| `%s` | %s | %s | %s | %s |" % (
            p.get("参数"), 原(p.get("必需")), 原(p.get("默认")),
            原(p.get("取值", "—")) if not isinstance(p.get("取值"), list)
            else " / ".join(str(x) for x in p["取值"]),
            原(p.get("说明", ""))))
    L.append("")
    for k, v in cli.items():
        if k == "参数":
            continue
        L.append("### %s" % k)
        L += 递归(v, 0)
        L.append("")

    # 五、第 4 级
    桥 = J["⑤第4级桥与产物能力"]
    L.append("## 五、第 4 级桥与产物能力")
    L.append("")
    L.append("状态：%s" % 桥["状态"])
    L.append("")
    L.append("方法表（%s 条，只增不删）：%s" % (
        桥["方法表条数"], "、".join("`%s`" % x for x in 桥["方法表"])))
    L.append("")
    for k, v in 桥.items():
        if k in ("状态", "方法表", "方法表条数"):
            continue
        L.append("### %s" % k)
        L += 递归(v, 0)
        L.append("")

    # 六、智能体协议面
    协 = J["⑥智能体协议面"]
    L.append("## 六、智能体协议面")
    L.append("")
    L.append("状态：%s" % 协["状态"])
    L.append("")
    for k, v in 协.items():
        if k == "状态":
            continue
        L.append("### %s" % k)
        L += 递归(v, 0)
        L.append("")

    # 七、第二目标
    L.append("## 七、第二目标 wasm32-wasip1")
    L.append("")
    L += 递归(J["⑦第二目标_wasm32_wasip1"], 0)
    L.append("")

    # 八、门禁核对
    L.append("## 八、门禁核对（实测）")
    L.append("")
    L.append("> 下列为各版冻结当时的实测记载（含 1.0 世代的 1999 用例口径）；现行口径为 AB 全量 2015 用例、退化 0、第 4 级 114/114。")
    L.append("")
    L += 递归(J["门禁核对"], 0)
    L.append("")

    # 九、已知局限
    L.append("## 九、已知局限（累计 %d 条）" % len(J["已知局限"]))
    L.append("")
    for i, x in enumerate(J["已知局限"], 1):
        L.append("%d. %s" % (i, x))
    L.append("")

    # 十、修订规则
    L.append("## 十、修订规则")
    L.append("")
    L.append("加关键字 = 主版本；加语句形态 = 次版本；内置函数只增不删；错误码一经分配永不复用；CLI 参数不许删除。正常不回退，仅门禁失败触发回退并重冻。")
    L.append("")
    return "\n".join(L)

def 渲染错误码表(J):
    族 = str(J["契约族版本"])
    错 = J["③错误结构"]
    放映 = 错["已落地码位"]
    E = []
    E.append("# ZHC 编译错误码表 E %s" % 码表版本线)
    E.append("")
    E.append("> 由 `契约_%s.json` ③错误结构自动渲染（码表版本线 E %s 独立于契约线）；码位一经分配永不复用，空置位不回收。" % (族, 码表版本线))
    E.append("> 现行已落地码位 **%d** 个；`E901` 语义被冻结档案锁定为 x86 vcvars64 专用（不参与 wasm 目标）。" % len(放映))
    E.append("")
    E.append("## 一、码段划分")
    E.append("")
    for k, v in 错["码段分配"].items():
        E.append("- `%s`：%s" % (k, v))
    E.append("")
    E.append("## 二、已登记码位（%d）" % len(放映))
    E.append("")
    E.append("| 码位 | raise 处行号 | 出现行号 |")
    E.append("| --- | --- | --- |")
    for c, d in 放映.items():
        E.append("| `%s` | %s | %s |" % (
            c, d.get("行号", "—"), ", ".join(str(x) for x in d.get("全部行号", [])) or "—"))
    E.append("")
    E.append("## 三、消息模板清单（%d 条，编译器实际文案）" % len(错["实际消息清单"]))
    E.append("")
    E.append("| 码位 | 类别 | 模板 |")
    E.append("| --- | --- | --- |")
    for m in 错["实际消息清单"]:
        E.append("| `%s` | %s | `%s` |" % (m.get("码"), m.get("类别"), 原(m.get("模板"))))
    E.append("")
    E.append("## 四、缺项与精度说明")
    E.append("")
    for x in 错["缺项"]:
        E.append("- %s" % x)
    E.append("")
    E.append("## 五、同一错误两目标（x86-64 / wasm32-wasip1）一致性")
    E.append("")
    E.append("同一错误源码必须报同一码位、同一行号、同一文案；由 `验证\\第4级\\门禁_4.3.py` D 组逐例断言（e01 语法错误 / e02 类型不符 / e03 语义错误）。")
    E.append("")
    return "\n".join(E)

def 主(argv):
    写 = "--写" in argv
    全目录 = "--四目录" in argv
    指定 = None
    if "--契约" in argv:
        指定 = argv[argv.index("--契约") + 1]
    契路径, J = 找契约(指定)
    族 = str(J["契约族版本"])
    print("契约源：%s（族版本 %s / 内部修订 %s / 生成时刻 %s）" % (
        os.path.relpath(契路径, 根), 族, J["契约版本"], J["生成时刻"]))
    print("码表版本线：E %s（脚本常量，独立序列）" % 码表版本线)
    print("模式：%s%s" % ("写盘" if 写 else "演练（不写盘）", " / 四目录" if 全目录 else ""))

    全量名 = "契约_%s_全量参考.md" % 族
    码表名 = "错误码表_E_%s.md" % 码表版本线
    全量 = 渲染全量(J)
    码表 = 渲染错误码表(J)
    产物 = {全量名: 全量, 码表名: 码表}

    目标 = 四目录 if 全目录 else [四目录[0]]

    # 换版守卫：盘上现存的全量参考是哪一版，就必须渲哪一版；拿旧契约件去渲会静默把
    # 现行交付件改成旧版（件名不同则"新建"一份旧版、码表则直接"内容不同"），
    # 属跨版覆盖，须显式 --换版 才放行。
    现存版 = set()
    首目 = os.path.join(分发, 四目录[0], "references")
    if os.path.isdir(首目):
        for f in os.listdir(首目):
            if f.startswith("契约_") and f.endswith("_全量参考.md"):
                现存版.add(f[len("契约_"):-len("_全量参考.md")])
    if 写 and 现存版 and 族 not in 现存版 and "--换版" not in argv:
        print("[停] 盘上现行全量参考为 %s，本次渲染的是 %s，件名不同＝跨版覆盖；"
              "确需换版请加 --换版。" % ("、".join(sorted(现存版)), 族))
        return 2

    指纹 = {}
    否 = 0
    for 目 in 目标:
        REF = os.path.join(分发, 目, "references")
        if not os.path.isdir(REF):
            print("[缺] %s 不存在，跳过" % os.path.relpath(REF, 根))
            否 += 1
            continue
        # 版本线守卫：目录内已有别的码表版本件，说明脚本常量与交付面不一致，中止而非静默新造
        既有 = sorted(f for f in os.listdir(REF)
                      if f.startswith("错误码表_E_") and f.endswith(".md") and f != 码表名)
        if 既有:
            print("[停] %s 内已有 %s，与脚本码表版本线 E %s 不一致；"
                  "先确认该升版还是改常量，不得并存。" % (os.path.relpath(REF, 根), "、".join(既有), 码表版本线))
            否 += 1
            continue
        for 名, 文 in 产物.items():
            p = os.path.join(REF, 名)
            旧 = io.open(p, encoding="utf-8").read() if os.path.isfile(p) else None
            新字节 = 文.encode("utf-8")
            同 = 旧 is not None and 旧 == 文
            标 = "逐字节相同" if 同 else ("新建" if 旧 is None else "**内容不同**")
            print("  %s/%s  %d B  %s" % (目.replace(os.sep, "/"), 名, len(新字节), 标))
            if 旧 is not None and not 同:
                否 += 1
            if 写 and not 同:
                io.open(p, "w", encoding="utf-8", newline="\n").write(文)
            # 指纹取"写盘后盘上实况"，演练模式下已存在者取旧字节、缺失者取本次渲染
            指纹.setdefault(名, set()).add(io.open(p, "rb").read() if os.path.isfile(p) else 新字节)
        # 四目录同源校验：以盘上实况为准（写盘模式下即本次渲染结果）
    for 名 in 产物:
        集 = 指纹.get(名, set())
        if len(集) > 1:
            print("[红] %s 在多目录间不同源（%d 种）" % (名, len(集)))
            否 += 1
    if len(目标) > 1 and not any(len(v) > 1 for v in 指纹.values()):
        print("四目录 references 同源：OK（%d 目录 × %d 件指纹一致）" % (len(目标), len(产物)))
    if 否:
        print("结论：存在 %d 处待处置" % 否)
    else:
        print("结论：全部一致（%s）" % ("盘上件与渲染结果逐字节相同，未写盘" if not 写 else "已写盘"))
    return 1 if 否 else 0

if __name__ == "__main__":
    sys.exit(主(sys.argv[1:]))
