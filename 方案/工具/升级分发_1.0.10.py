# -*- coding: utf-8 -*-
"""把 分发/ 四目录从 1.0.9（契约 ZHC-LANG-1.7）升到 1.0.10（契约 ZHC-LANG-1.8）。

只动文档层：不碰 scripts/zhc.py（已是基线 2.2、与线上内核逐字节同源）、
不碰 vsix、不碰 推理/冻结/ 下任何冻结件。
references 人读件（全量参考 / 错误码表 / 快速参考）已由 `渲染分发参考.py --写 --四目录 --换版`
按契约 1.8 现渲染并四目录同源，本脚本不再重复渲染，只做文档层追版。

逐项替换一律断言「恰好命中 N 次」，命中数不符即整脚本失败退出（先全算后统一落盘），
不留半改状态。

用法：
    python 方案\\工具\\升级分发_1.0.10.py            # 演练，只打印将要发生的改动
    python 方案\\工具\\升级分发_1.0.10.py --写       # 落盘
"""
import hashlib
import io
import json
import os
import sys

根 = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
分发 = os.path.join(根, "分发")
写模式 = "--写" in sys.argv

J = json.load(io.open(os.path.join(根, "方案", "契约_1.8.json"), encoding="utf-8"))
族 = J["契约族版本"]
修 = J["契约版本"]
时刻 = J["生成时刻"]
assert 族 == "1.8", 族
print("源契约：族 %s / 内部修订 %s / 生成时刻 %s" % (族, 修, 时刻))

四 = ["skill/laomeng-zhc", "skill/laomeng-zhc-agent",
      "skillhub/laomeng-zhc", "skillhub/laomeng-zhc-agent"]
旧包, 新包 = "1.0.9", "1.0.10"
旧约, 新约 = "ZHC-LANG-1.7", "ZHC-LANG-1.8"
旧日, 新日 = "2026-11-12", "2026-11-13"

改动 = []          # (路径, 新文本, 说明列表)


def 读(p):
    return io.open(p, encoding="utf-8").read()


def 替(s, 老, 新, 应, 标签):
    实 = s.count(老)
    if 实 != 应:
        raise SystemExit("替换命中数不符：%s 期望 %d 实得 %d —— %r" % (标签, 应, 实, 老[:70]))
    return s.replace(老, 新)


for d in 四:
    root = os.path.join(分发, *d.split("/"))
    记 = []

    # ── SKILL.md：frontmatter 版本 / 契约 / 冻结日 ＋ 正文活引用 ─────────────
    sp = os.path.join(root, "SKILL.md")
    s0 = 读(sp)
    s = 替(s0, "version: %s\n" % 旧包, "version: %s\n" % 新包, 1, d + " SKILL version")
    s = 替(s, "contract: ZHC-AGENT-1.0 / ZHC-LSP-1.0 / %s / OFFICE-WEB 2.4" % 旧约,
           "contract: ZHC-AGENT-1.0 / ZHC-LSP-1.0 / %s / OFFICE-WEB 2.4" % 新约, 1,
           d + " SKILL contract(agent)") if "ZHC-AGENT-1.0" in s0 else \
       替(s, "contract: %s / OFFICE-WEB 2.4" % 旧约,
           "contract: %s / OFFICE-WEB 2.4" % 新约, 1, d + " SKILL contract(lang)")
    s = 替(s, "frozen: %s\n" % 旧日, "frozen: %s\n" % 新日, 1, d + " SKILL frozen")
    s = 替(s, "本技能对应语言面 `%s`" % 旧约, "本技能对应语言面 `%s`" % 新约,
           1 if "本技能对应语言面" in s0 else 0, d + " SKILL 正文活引用")
    记.append("SKILL.md：version 1.0.9→1.0.10、contract→1.8、frozen→2026-11-13、正文活引用追平")

    # ── SkillHub 两份另有顶部变更记录，插一条 1.0.10 ────────────────────────
    if d.startswith("skillhub/"):
        锚 = "> **%s（%s）** 语言面契约升 **`%s`**" % (旧包, 旧日, 旧约)
        if 锚 in s:
            条 = ("> **%s（%s）** 语言面契约升 **`%s`**（内部修订 %s），**内核零改动**"
                  "（`zhc.py` 仍为基线 2.2，%s 字节，与 1.0.9 期逐字节相同）。"
                  "契约仅白名单改动：新增 `门禁核对.第4级门禁_4.5`（文件 I/O 跨目标字节级等价性，"
                  "门禁 74/74 PASS）与 `已知局限[10]` 一条澄清；`①语法集` 四项计数与七组关键字零改动，"
                  "错误码位仍 38。references 三件按契约 1.8 现渲染，四目录逐字节同源。" % (新包, 新日, 新约, 修, "155671"))
            s = s.replace(锚, 条 + "\n" + 锚, 1)
            记.append("SKILL.md：顶部变更记录插入 1.0.10 条目")

    if s != s0:
        改动.append((sp, s, 记))

    # ── README.md：版本表头 ＋ IDE 对应关系表插行 ───────────────────────────
    rp = os.path.join(root, "README.md")
    r0 = 读(rp)
    r = r0
    记2 = []
    if "| 技能版本 |" in r:
        r = 替(r, "| 技能版本 | %s |" % 旧包, "| 技能版本 | %s |" % 新包, 1, d + " README 版本表")
        r = 替(r, "| 语言面契约 | %s |" % 旧约, "| 语言面契约 | %s |" % 新约, 1, d + " README 契约")
        记2.append("README：版本表 1.0.9→1.0.10、语言面契约→1.8")
    if "| %s | 0.2.7 | %s / OFFICE-WEB 2.4 |" % (旧包, 旧约) in r:
        r = 替(r, "| %s | 0.2.7 | %s / OFFICE-WEB 2.4 |" % (旧包, 旧约),
               "| %s | 0.2.7 | %s / OFFICE-WEB 2.4 |\n| %s | 0.2.7 | %s / OFFICE-WEB 2.4 |"
               % (新包, 新约, 旧包, 旧约), 1, d + " README 版本对应表")
        记2.append("README：IDE 对应关系表插入 1.0.10 行")
    if "- Skill 版本 %s" % 旧包 in r:
        r = 替(r, "- Skill 版本 %s" % 旧包, "- Skill 版本 %s" % 新包, 1, d + " README 版本行")
        r = 替(r, "语言面契约 %s" % 旧约, "语言面契约 %s" % 新约, 1, d + " README 契约行")
        记2.append("README：版本/契约行追平")
    if r != r0:
        改动.append((rp, r, 记2))

print("\n将改动 %d 个文件：" % len(改动))
for p, _, 记 in 改动:
    print("  " + p.replace(根 + os.sep, ""))
    for x in 记:
        print("      - " + x)

if not 写模式:
    print("\n演练模式，未写盘。加 --写 落盘。")
    raise SystemExit(0)

for p, s, _ in 改动:
    io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("\n已落盘 %d 个文件。" % len(改动))
for d in 四:
    root = os.path.join(分发, *d.split("/"))
    sp = os.path.join(root, "SKILL.md")
    ver = [l for l in 读(sp).split("\n")[:10] if l.strip().startswith("version:")]
    print("  %-28s %s" % (d, ver[0].strip() if ver else "?"))
