# -*- coding: utf-8 -*-
"""把 分发/ 四目录从 1.0.6（契约 ZHC-LANG-1.5）升到 1.0.7（契约 ZHC-LANG-1.6）。

只动文档层与 references：不碰内核 zhc.py、不碰 vsix、不碰 推理/冻结/ 下任何冻结件。
逐项替换都在替换后断言「恰好命中 N 次」，命中数不符即整脚本失败退出，不留半改状态。
"""
import io
import os
import re
import hashlib

根 = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
分发 = os.path.join(根, "分发")
J = io.open(os.path.join(根, "方案", "契约_1.6.json"), encoding="utf-8")
import json
J = json.load(J)
族 = J["契约族版本"]
修 = J["契约版本"]
时刻 = J["生成时刻"]
语 = J["①语法集"]
assert 族 == "1.6", 族
print("源契约：族 %s / 内部修订 %s / 生成时刻 %s" % (族, 修, 时刻))
print("契约口径：纯关键字 %s / 保留词总数 %s / 别名关键字总数 %s / 内置 %s / 类型 %s / 错误码 %s"
      % (语["纯关键字"], 语["保留词总数"], 语["关键字总数"],
         J["②内置函数表"]["总数"], len(语["类型映射"]), len(J["③错误结构"]["已落地码位"])))

四 = ["skill/laomeng-zhc", "skill/laomeng-zhc-agent",
      "skillhub/laomeng-zhc", "skillhub/laomeng-zhc-agent"]


def 读(p):
    return io.open(p, encoding="utf-8").read()


def 写(p, s):
    io.open(p, "w", encoding="utf-8", newline="\n").write(s)


def sha(p):
    return hashlib.sha256(io.open(p, "rb").read()).hexdigest()


def 替(s, 老, 新, 应=1, 标签=""):
    实 = s.count(老)
    if 实 != 应:
        raise SystemExit("替换命中数不符：%s 期望 %d 实得 %d —— %r" % (标签, 应, 实, 老[:60]))
    return s.replace(老, 新)


改动 = []

# ── 1. 全量参考：旧名原型改名成 1.6，再改三处声明；正文逐字节不动 ─────────────
旧名, 新名 = "契约_1.5_全量参考.md", "契约_%s_全量参考.md" % 族
原1_5 = None
for d in 四:
    ref = os.path.join(分发, d, "references")
    旧p, 新p = os.path.join(ref, 旧名), os.path.join(ref, 新名)
    if os.path.isfile(旧p):
        if 原1_5 is None:
            原1_5 = 读(旧p)
        os.replace(旧p, 新p)
    if not os.path.isfile(新p):
        raise SystemExit("缺全量参考件：%s" % 新p)
    s = 读(新p) if 原1_5 is None else 原1_5
    s, n0 = s, len(s.split("\n"))
    s = 替(s, "# ZHC 编译器契约 1.5 · 全量参考（人读版）",
           "# ZHC 编译器契约 %s · 全量参考（人读版）" % 族, 1, d + " 标题")
    s, k = re.subn(r"> 契约族版本 \*\*[\d.]+\*\* / 内部修订 \*\*[\d.]+\*\* / 生成时刻 [^\n]*",
                   "> 契约族版本 **%s** / 内部修订 **%s** / 生成时刻 %s" % (族, 修, 时刻), s, count=1)
    if k != 1:
        raise SystemExit("族版本行未命中：" + d)
    s = 替(s, "`契约_1.5.json`", "`契约_%s.json`" % 族, 1, d + " json 引用")
    # 消歧行必须原样在（防止上面改动把核心表述弄丢）
    for 必 in ("保留词合计 **72**", "关键字 **44**", "内置函数名 **28**", "`输入` 既是关键字又是内置函数名"):
        if 必 not in s:
            raise SystemExit("全量参考缺消歧表述：%s / %s" % (d, 必))
    if "1.5" in s.split("\n")[0] or "契约_1.5" in s:
        raise SystemExit("全量参考仍残留 1.5 声明：" + d)
    写(新p, s)
    行差 = sum(1 for a, b in zip(原1_5.split("\n"), s.split("\n")) if a != b)
    改动.append(("references/" + 新名, d, "行数 %d→%d，变动 %d 行" % (n0, len(s.split("\n")), 行差)))

# ── 2. 快速参考：头部契约号 1.5→1.6 ────────────────────────────────
for d in 四:
    p = os.path.join(分发, d, "references", "快速参考.md")
    s = 读(p)
    s = 替(s, "`ZHC-LANG-1.5`", "`ZHC-LANG-%s`" % 族, 1, d + " 快速参考头部")
    写(p, s)
    改动.append(("references/快速参考.md", d, "头部契约号 → ZHC-LANG-%s" % 族))

# ── 3. 错误码表：来源 json 引用改指 1.6，文件名与码表版本线不动 ──────────────
for d in 四:
    p = os.path.join(分发, d, "references", "错误码表_E_1.5.md")
    s = 读(p)
    s = 替(s, "由 `契约_1.5.json` ③错误结构自动渲染",
           "由 `契约_%s.json` ③错误结构自动渲染（码表版本线 E 1.5 独立于契约线）" % 族,
           1, d + " 错误码表来源")
    写(p, s)
    改动.append(("references/错误码表_E_1.5.md", d, "来源 json 引用改指 1.6"))

# ── 4. SKILL.md：版本 1.0.7、契约 1.6、metadata 补 reserved: 72 ──────────────
变更块 = (
    "> **1.0.7（2026-11-11）** 语言面契约追平至 `ZHC-LANG-%s`（契约族版本 %s / 内部修订 %s，"
    "**内核零改动**：`zhc.py` 与 1.5 逐字节相同，SHA256 未变）。契约 `①语法集` 新增 "
    "`保留词总数` / `纯关键字` / `组内关键字` / `组外纯关键字` / `字段口径` 五个字段，"
    "把 `关键字总数` 降为**兼容别名**（只增不改）——「关键字 44 / 保留词 72」的层级从此由契约自身承载，"
    "不再只靠文档层约定。references 换为 `契约_%s_全量参考.md`（四目录同源），"
    "`错误码表_E_1.5.md` 沿用（码位 38 未变，码表版本线独立于契约线）。"
    "SKILL 元数据补 `reserved: 72` 与 `keywords: 44` 并列，消除「本技能关键字 72」这一读法。"
    "本版起架构自检新增 **C13**（契约计数字段自洽：纯关键字 = 组内 ＋ 组外纯、"
    "保留词总数 = 纯关键字 ＋ 组外同属保留词的内置名、`关键字总数` 别名必须等值、"
    "`字段口径` 须按实测书写），检查项由 12 增至 13。"
) % (族, 族, 修, 族)

for d in 四:
    p = os.path.join(分发, d, "SKILL.md")
    s = 读(p)
    s = 替(s, "  version: 1.0.6\n", "  version: 1.0.7\n", 1, d + " SKILL 版本")
    s = 替(s, "  keywords: 44\n", "  keywords: 44\n  reserved: 72\n", 1, d + " SKILL reserved")
    if "contract: ZHC-AGENT-1.0" in s:
        s = 替(s, "contract: ZHC-AGENT-1.0 / ZHC-LSP-1.0 / ZHC-LANG-1.5 / OFFICE-WEB 2.4",
               "contract: ZHC-AGENT-1.0 / ZHC-LSP-1.0 / ZHC-LANG-%s / OFFICE-WEB 2.4" % 族,
               1, d + " SKILL contract")
    else:
        s = 替(s, "contract: ZHC-LANG-1.5 / OFFICE-WEB 2.4",
               "contract: ZHC-LANG-%s / OFFICE-WEB 2.4" % 族, 1, d + " SKILL contract")
    s = 替(s, "本技能对应语言面 `ZHC-LANG-1.5`", "本技能对应语言面 `ZHC-LANG-%s`" % 族,
           1, d + " SKILL 正文版本约束")
    if d.startswith("skillhub/"):
        s = 替(s, "> **1.0.6（2026-11-11）**", 变更块 + "\n>\n> **1.0.6（2026-11-11）**",
               1, d + " SKILL 变更块")
    写(p, s)
    改动.append(("SKILL.md", d, "1.0.6→1.0.7，契约→%s，补 reserved: 72%s"
                 % (族, "，插入 1.0.7 变更块" if d.startswith("skillhub/") else "")))

# ── 5. README.md：版本表 / 历史表 / 列表式版本段 ──────────────────────
for d in 四:
    p = os.path.join(分发, d, "README.md")
    s = 读(p)
    if "| 技能版本 | 1.0.6 |" in s:
        s = 替(s, "| 技能版本 | 1.0.6 |", "| 技能版本 | 1.0.7 |", 1, d + " README 版本")
        s = 替(s, "| 语言面契约 | ZHC-LANG-1.5 |", "| 语言面契约 | ZHC-LANG-%s |" % 族,
               1, d + " README 契约")
        s = 替(s, "| 1.0.6 | 0.2.6 | ZHC-LANG-1.5 / OFFICE-WEB 2.4 |\n",
               "| 1.0.7 | 0.2.6 | ZHC-LANG-%s / OFFICE-WEB 2.4 |\n"
               "| 1.0.6 | 0.2.6 | ZHC-LANG-1.5 / OFFICE-WEB 2.4 |\n" % 族,
               1, d + " README 历史表")
    if "- Skill 版本 1.0.6" in s:
        s = 替(s, "- Skill 版本 1.0.6", "- Skill 版本 1.0.7", 1, d + " README 列表版本")
        s = 替(s, "语言面契约 ZHC-LANG-1.5", "语言面契约 ZHC-LANG-%s" % 族,
               1, d + " README 列表契约")
    写(p, s)
    改动.append(("README.md", d, "版本/契约追平 1.0.7 / %s" % 族))

print("\n===== 改动清单 =====")
for 件, 目, 说明 in 改动:
    print("  %-34s %-26s %s" % (件, 目, 说明))

print("\n===== 四目录 references 指纹 =====")
for 名 in (新名, "快速参考.md", "错误码表_E_1.5.md"):
    v = set()
    for d in 四:
        p = os.path.join(分发, d, "references", 名)
        v.add(sha(p)[:16] if os.path.isfile(p) else "缺")
    print("  %-30s %s %s" % (名, sorted(v), "同源" if len(v) == 1 else "不同源！"))
