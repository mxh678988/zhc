# -*- coding: utf-8 -*-
"""TYR-1.8 短块噪声收紧 · 真机验证脚本

验证「短块（净长<150字）只核实质单位、块头元信息先剥离」这一改动：
  A 真机·短块（块字 120，标）  —— 真实 qwen2.5vl 摘要，看是否还把自述数字判落空
  B 真机·长块（块字 2400，标）  —— 长块口径不变，仍须零误报
  C 桩·复述块头（短块，标）     —— 模型如实复述「第 i/N 块原文，共 M 字」，期望零落空
  D 桩·短块篡改实质数字（标）   —— 386 万改成 388 万，期望照样判落空并留痕
  E 桩·短块篡改 + 严模式        —— 期望该块不采信、改附原文片段
"""
import json
import os
import sys
import time

这里 = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, 这里)
import fitz  # noqa: E402
import 太易推理 as T  # noqa: E402

页们 = [
    "青玄项目立项说明。本文件共八页，此处为第一页，列三条要点："
    "其一，项目总投资三百八十六万元，资金来源为自筹加补贴；"
    "其二，工期 90 天，验收日期 2026-12-18；"
    "其三，参与人员 12 人，分三个小组，各组设组长一名。",
    "青玄项目验收要求。本页为第二页，共四条要求："
    "设备清单与实际到货一致，缺件须在 7 天内补齐；"
    "现场测试连续运行 72 小时无故障；"
    "验收资料含图纸 5 套、报告 2 份；"
    "尾款在验收合格后 30 天内结算。",
]


def 造pdf(出目录: str) -> str:
    os.makedirs(出目录, exist_ok=True)
    路 = os.path.join(出目录, "青玄项目说明.pdf")
    doc = fitz.open()
    for t in 页们:
        page = doc.new_page()
        page.insert_textbox(fitz.Rect(50, 50, 545, 780), t,
                            fontname="china-s", fontsize=11, lineheight=1.5)
    doc.save(路)
    doc.close()
    return 路


class 改写通道:
    """包一层，把底层返回的文本替换成我们要注入的内容；底层可以是真机也可以是桩。"""

    def __init__(self, 基, 造):
        self.基 = 基
        self.造 = 造
        self.调用者 = []

    def 调用(self, 后端, 消息, 温度: float = 0.3, 上限: int = 1200):
        果 = self.基.调用(后端, 消息, 温度, 上限)
        题 = ""
        for m in (消息 or []):
            if m.get("role") == "user":
                题 = m.get("content") or ""
        果.成 = True
        果.错误 = ""
        果.文本 = self.造(题)
        self.调用者.append(题)
        return 果


def 造器(篡改: bool):
    """按分块提示词生成一份「像模型会写的那样」的摘要。"""

    def 造(题: str) -> str:
        头 = 题.split("请输出")[0].strip() if "请输出" in 题 else ""
        # 按本块原文实际有什么来写，避免桩自造跨块数据（那是 D 轮专门注入的）
        if "三百八十" in 题:
            实 = ("总投资 388 万元" if 篡改 else "总投资三百八十六万元") + "；工期 90 天，验收日期 2026-12-18"
        else:
            实 = "现场测试 72 小时；图纸 5 套、报告 2 份；尾款 30 天结算"
        # 复述块头 + 自述性数字（页/条/块），放宽前这些全被判落空
        段们 = [
            f"{头} 本块要点：{实}。本块共三条要点，文件共八页，第 2 页有表。",
            f"{头} 本块要点：{实}。本块共两条要点，文件共八页，第 3 页有附件。",
        ]
        return 段们[len(题) % 2]

    return 造


def 跑(器, 源: str, 块字: int, 数校: str):
    t0 = time.time()
    文, 轨, _余 = 器._分块摘要([源], 块字, 4, 0.1, 数校)
    return 文, 轨, round(time.time() - t0, 1)


def main() -> int:
    基准 = os.path.join(os.path.dirname(os.path.dirname(这里)), "temp", "真机_短块噪声")
    pdf = 造pdf(基准)
    print(f"[造料] {pdf}")

    判 = {}

    def 记(名, 真, 细=""):
        判[名] = {"过": bool(真), "细": str(细)[:600]}
        print(("[过] " if 真 else "[败] ") + 名 + ("" if 真 else "  ← " + str(细)[:600]))

    # ---- A 真机·短块 ----
    真器 = T.太易推理器(后端表=[b for b in T.默认后端表() if b.名 == "本机大核"],
                        通道=T.兼容通道(), 台账路径=os.path.join(基准, "台账.json"))
    就绪 = 真器._摘要后端()
    if not 就绪:
        raise SystemExit("本机大核未就绪，真机轮无法执行")
    print(f"[后端] {[b.名 for b in 就绪]}")
    文A, 轨A, 耗A = 跑(真器, pdf, 120, "标")
    print(f"\n[A 真机短块 120 字] {耗A}s\n{文A}\n" + "\n".join("  " + x for x in 轨A))
    落A = [x for x in 轨A if "落空" in x]
    短A = [x for x in 轨A if "短块放宽" in x]
    记("A 短块确实被识别（轨迹有短块放宽）", bool(短A) or bool(落A), "｜".join(轨A[:6]))
    记("A 真机短块：自述性数字不再判落空", not 落A, "｜".join(落A))

    # ---- B 真机·长块 ----
    文B, 轨B, 耗B = 跑(真器, pdf, 2400, "标")
    print(f"\n[B 真机长块 2400 字] {耗B}s\n{文B}\n" + "\n".join("  " + x for x in 轨B))
    落B = [x for x in 轨B if "落空" in x]
    记("B 真机长块：零误报", not 落B, "｜".join(落B))
    记("B 长块不带短块放宽标记", not any("短块放宽" in x for x in 轨B),
       "｜".join(x for x in 轨B if "短块" in x))

    # ---- C/D/E 桩注入 ----
    桩表 = [b for b in T.默认后端表() if b.名 == "本机大核"]
    器C = T.太易推理器(后端表=桩表, 通道=改写通道(T.桩通道({"本机大核": "占位"}), 造器(False)),
                        台账路径=os.path.join(基准, "台账C.json"))
    文C, 轨C, _ = 跑(器C, pdf, 120, "标")
    落C = [x for x in 轨C if "落空" in x]
    print(f"\n[C 桩·复述块头 短块]\n{文C}\n" + "\n".join("  " + x for x in 轨C))
    记("C 摘要确实成功（不是全败退原文）",
       sum(1 for x in 轨C if "块摘要" in x and "字（" in x) >= 1, "｜".join(轨C))
    记("C 复述块头（第 i/N 块、共 M 字）不判落空", not 落C, "｜".join(落C))
    记("C 自述性数字（页/条）不判落空",
       not any(("页" in x or "条" in x) and "落空" in x for x in 轨C), "｜".join(落C))

    器D = T.太易推理器(后端表=桩表, 通道=改写通道(T.桩通道({"本机大核": "占位"}), 造器(True)),
                        台账路径=os.path.join(基准, "台账D.json"))
    文D, 轨D, _ = 跑(器D, pdf, 120, "标")
    落D = [x for x in 轨D if "落空" in x]
    print(f"\n[D 桩·短块篡改实质数字 标模式]\n{文D}\n" + "\n".join("  " + x for x in 轨D))
    记("D 短块篡改金额仍被检出", bool(落D), "｜".join(落D))
    记("D 检出的正是被改的金额", any("388" in x for x in 落D), "｜".join(落D))
    记("D 标模式在块内标注待核",
       any("标注待核" in x for x in 轨D) and "未在原文核对到的数字" in 文D, "｜".join(轨D))
    记("D 标注项只含实质数字、无自述噪声",
       all(("388" in x) for x in 落D), "｜".join(落D))

    器E = T.太易推理器(后端表=桩表, 通道=改写通道(T.桩通道({"本机大核": "占位"}), 造器(True)),
                        台账路径=os.path.join(基准, "台账E.json"))
    文E, 轨E, _ = 跑(器E, pdf, 120, "严")
    print(f"\n[E 桩·短块篡改 + 严模式]\n{文E[:400]}\n" + "\n".join("  " + x for x in 轨E))
    记("E 严模式：篡改块不采信、改附原文", any("不采信" in x and "附原文" in x for x in 轨E),
       "｜".join(轨E))
    记("E 严模式：篡改块改附原文、388 不进上下文",
       any("附原文" in x for x in 轨E) and "388" not in 文E,
       "文内含 388" if "388" in 文E else "｜".join(轨E))
    记("E 严模式：正确数字仍在（386 万元或三百八十六万）",
       ("386" in 文E) or ("三百八十六" in 文E) or ("八十六万" in 文E), 文E[:200])

    过 = sum(1 for v in 判.values() if v["过"])
    print(f"\n[真机验证] {'全过' if 过 == len(判) else '有失败'}（{过}/{len(判)} 项）")
    出 = os.path.join(这里, "真机_短块噪声_结果.json")
    json.dump({"pdf": pdf, "判": 判,
               "A": {"文": 文A, "轨": 轨A, "耗": 耗A},
               "B": {"文": 文B, "轨": 轨B, "耗": 耗B},
               "C": {"文": 文C, "轨": 轨C},
               "D": {"文": 文D, "轨": 轨D},
               "E": {"文": 文E, "轨": 轨E}},
              open(出, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print(f"[结果] {出}")
    return 0 if 过 == len(判) else 1


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
