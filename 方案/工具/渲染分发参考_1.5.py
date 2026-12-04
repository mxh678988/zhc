# -*- coding: utf-8 -*-
"""从 契约_1.5.json 渲染分发包 references（全量人读参考 + 错误码表）。
只读 json，不改任何冻结件。产物：
  分发/skill/laomeng-zhc/references/契约_1.5_全量参考.md
  分发/skill/laomeng-zhc/references/错误码表_E_1.4.md
"""
import io
import json
import os

根 = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
J = json.load(io.open(os.path.join(根, "方案", "契约_1.5.json"), encoding="utf-8"))
REF = os.path.join(根, "分发", "skill", "laomeng-zhc", "references")
os.makedirs(REF, exist_ok=True)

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

L = []
L.append("# ZHC 编译器契约 1.5 · 全量参考（人读版）")
L.append("")
L.append("> 契约族版本 **%s** / 内部修订 **%s** / 生成时刻 %s" % (
    J["契约族版本"], J["契约版本"], J["生成时刻"]))
L.append("> 口径：%s" % J["口径"])
L.append("> 本文件由 `契约_1.5.json` 自动渲染，与该机器件逐项一致；按「只增不改」演进，仅供阅读与查表。")
L.append("")

# 一、语法集
语 = J["①语法集"]
L.append("## 一、语法集")
L.append("")
L.append("关键字总数 **%s**，最长匹配：%s；转义：%s" % (
    语["关键字总数"], 原(语["最长匹配"]), 语["转义"]))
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
L.append("类型映射：")
L.append("")
L.append("| ZHC 类型 | C 类型 |")
L.append("| --- | --- |")
for k, v in 语["类型映射"].items():
    L.append("| %s | `%s` |" % (k, 语["C类型"].get(k, v)))
L.append("")

# 二、内置函数
内 = J["②内置函数表"]
L.append("## 二、内置函数表（%s 个）" % 内["总数"])
L.append("")
L.append("入口单一来源：%s；两表键一致：%s" % (内["入口单一来源"], 原(内["两表键一致"])))
L.append("")
L.append("| 函数 | 签名 | 参数个数 | 说明 |")
L.append("| --- | --- | --- | --- |")
for 名, d in 内["条目"].items():
    ar = "%s~%s" % (d["参数最少"], d["参数最多"]) if d["参数最少"] != d["参数最多"] else str(d["参数最少"])
    L.append("| %s | `%s` | %s | %s |" % (名, 原(d["签名"]), ar, 原(d["说明"])))
L.append("")

# 三、错误结构
错 = J["③错误结构"]
L.append("## 三、错误结构")
L.append("")
L.append("现状：%s" % 错["现状"])
L.append("")
L.append("码段分配：")
for k, v in 错["码段分配"].items():
    L.append("- `%s`：%s" % (k, v))
L.append("")
放映 = 错["已落地码位"]
L.append("已落地码位 **%d** 个（码位一经分配永不复用，空置位不回收）：" % len(放映))
L.append("")
L.append("| 码位 | raise 处行号 | 出现行号 |")
L.append("| --- | --- | --- |")
for c, d in 放映.items():
    L.append("| `%s` | %s | %s |" % (c, d.get("行号", "—"), ", ".join(str(x) for x in d.get("全部行号", [])) or "—"))
L.append("")
L.append("缺项（%d）：" % len(错["缺项"]))
for x in 错["缺项"]:
    L.append("- %s" % x)
L.append("")
L.append("> 规划稿码位（E1xxx/E2xxx，%d 条）未落地，不作为现行契约；详见机器件 `③错误结构.码表_规划稿_未落地`。" % 错["码表_规划稿_未落地"]["条数"])
L.append("")

# 四、CLI
cli = J["④CLI契约"]
L.append("## 四、CLI 契约")
L.append("")
参数 = cli["参数"]
L.append("| 参数 | 必需 | 默认 | 取值 | 说明 |")
L.append("| --- | --- | --- | --- | --- |")
for p in 参数:
    L.append("| `%s` | %s | %s | %s | %s |" % (
        p.get("参数"), 原(p.get("必需")), 原(p.get("默认")),
        原(p.get("取值", "—")) if not isinstance(p.get("取值"), list) else " / ".join(str(x) for x in p["取值"]),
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
L.append("方法表（%s 条，只增不删）：%s" % (桥["方法表条数"], "、".join("`%s`" % x for x in 桥["方法表"])))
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

# 八、验收与局限
L.append("## 八、门禁核对（实测）")
L.append("")
L += 递归(J["门禁核对"], 0)
L.append("")
L.append("## 九、已知局限（累计 %d 条）" % len(J["已知局限"]))
L.append("")
for i, x in enumerate(J["已知局限"], 1):
    L.append("%d. %s" % (i, x))
L.append("")
L.append("## 十、修订规则")
L.append("")
L.append("加关键字 = 主版本；加语句形态 = 次版本；内置函数只增不删；错误码一经分配永不复用；CLI 参数不许删除。正常不回退，仅门禁失败触发回退并重冻。")
L.append("")

全量路径 = os.path.join(REF, "契约_1.5_全量参考.md")
io.open(全量路径, "w", encoding="utf-8", newline="\n").write("\n".join(L))
print("已渲染", os.path.relpath(全量路径, 根), os.path.getsize(全量路径), "字节", len(L), "行")

# ── 错误码表 ───────────────────────────────────────────────
E = []
E.append("# ZHC 编译错误码表 E 1.4")
E.append("")
E.append("> 由 `契约_1.5.json` ③错误结构自动渲染；码位一经分配永不复用，空置位不回收。")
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
    E.append("| `%s` | %s | %s |" % (c, d.get("行号", "—"), ", ".join(str(x) for x in d.get("全部行号", [])) or "—"))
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
码表路径 = os.path.join(REF, "错误码表_E_1.4.md")
io.open(码表路径, "w", encoding="utf-8", newline="\n").write("\n".join(E))
print("已渲染", os.path.relpath(码表路径, 根), os.path.getsize(码表路径), "字节", len(E), "行")
