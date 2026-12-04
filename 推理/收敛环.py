# -*- coding: utf-8 -*-
"""ZHC 收敛环：太易推理（乾域）→ 编译器诊断 → 实编运行 → 中文报错回灌 → 再生成。

闭环原则：
1. 先跑 --诊断 做廉价语法判定，通过后再实编译运行，避免每轮都构建 exe；
2. 失败时只回灌「中文报错 + 出错行原文 + 上次代码」，不做语义改写；
3. 轮数用尽仍失败则显性失败，绝不把半成品当成功；
4. 每轮轨迹完整保留，便于归因（是语法错还是逻辑错）。

用法：
    python 收敛环.py "需求描述" [--轮数 3] [--限时 15] [--目录 输出目录]
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time

此目录 = os.path.dirname(os.path.abspath(__file__))
ZHC根 = os.path.dirname(此目录)
ZHC = os.path.join(ZHC根, "zhc.py")
if 此目录 not in sys.path:
    sys.path.insert(0, 此目录)

import 接入_太易推理 as 太易  # noqa: E402

围栏行 = re.compile(r"^\s*```[a-zA-Z0-9_+-]*\s*$", re.MULTILINE)
前言行 = re.compile(r"^\s*(以下是|程序如下|代码如下|ZHC ?程序[:：]?|代码[:：])")

语法要点 = (
    "ZHC 语法（逐条遵守，不得自创关键字）：\n"
    "1. 声明：定义 名 为 类型 值　例：定义 甲 为 整数 0\n"
    "2. 赋值：设 名 为 值　例：设 甲 为 甲 + 1\n"
    "3. 判断：如果 条件 则 … 否则如果 条件 则 … 否则 … 结束\n"
    "4. 条件循环：当 条件 则 … 结束\n"
    "5. 计数循环：循环 序 从 1 到 10 步 1 … 结束\n"
    "6. 函数：函数 名(甲:整数) 返回 整数 … 返回 值 … 结束\n"
    "7. 输出：输出 \"文本\", 变量（逗号分隔，可多项）\n"
    "8. 文本只能 == 与 != 比较；拼接用 连接(a,b)；数值转文本用 转文本(x)\n"
    "9. 只用中文关键字与中文标识符；禁止 def/print/while，禁止 ``` 围栏，禁止解释文字\n"
    "10. 每行一条语句，每个块必须用「结束」闭合\n"
    "11. 计数循环的循环变量必须先单独「定义」且初值等于「从」的起点；循环体里绝不要再写自增或赋值给循环变量\n"
    "12. 修改任何变量都必须写「设 名 为 值」，不能只写「名 为 值」\n"
    "13. 字符串为空时写 定义 名 为 文本 \"\"，不存在「空字符串」类型\n"
    "14. 要输出多个结果时必须用计数循环，禁止手工罗列一堆变量；每条输出单独一行，不要把整个循环塞进一个巨大的 连接(...)\n"
    "示例（批量输出）：\n"
    "定义 序 为 整数 1\n"
    "循环 序 从 1 到 6 步 1\n"
    "    输出 阶乘(序)\n"
    "结束\n"
)


def 清洗(文本: str) -> str:
    """剥离 Markdown 围栏与客套前后言行，只留程序本体。"""
    文本 = 围栏行.sub("", 文本 or "")
    保留 = []
    for 行 in 文本.splitlines():
        if 前言行.match(行):
            continue
        保留.append(行.rstrip())
    while 保留 and not 保留[0].strip():
        保留.pop(0)
    while 保留 and not 保留[-1].strip():
        保留.pop()
    return "\n".join(保留) + ("\n" if 保留 else "")


标识映射 = {
    "result": "结果", "sum": "合计", "count": "计数", "total": "总计", "text": "文本内容",
    "i": "序", "j": "值", "k": "次", "n": "个数", "s": "内容", "t": "临时",
    "a": "甲", "b": "乙", "c": "丙", "x": "甲", "y": "乙", "z": "丙",
}
英文词 = re.compile(r"(?<![A-Za-z0-9_])(" + "|".join(sorted(标识映射, key=len, reverse=True)) + r")(?![A-Za-z0-9_])")
定义行 = re.compile(r"^(\s*)定义\s+(\S+)\s+为\s+(\S+)\s*(.*)$")
循环行 = re.compile(r"^(\s*)循环\s+(\S+)\s+从\s+(.+?)\s+到\s+(.+?)(\s+步\s+.+)?$")
赋值为 = re.compile(r"^(\s*)(\S+)\s+为\s+(.+)$")
块首 = ("定义", "设", "如果", "否则", "当", "循环", "函数", "返回", "输出", "输入", "结束", "外部")
内置函数 = ("转文本", "连接", "长度", "读文件", "写文件", "取子文", "平方根")


def 修中缀连接(行: str) -> tuple[str, bool]:
    """把「A 连接 B 连接 C」的中缀误用改写成 连接(连接(A,B),C)。"""
    if " 连接 " not in 行:
        return 行, False
    前缀 = ""
    表达式 = 行.strip()
    if 表达式.startswith("设 "):
        _, 名, 余 = 表达式.split(None, 2)
        前缀 = f"设 {名} 为 "
        表达式 = 余[2:] if 余.startswith("为 ") else 余
    elif 表达式.startswith("输出 "):
        前缀 = "输出 "
        表达式 = 表达式[3:]

    片段, 当前, 深度, 位 = [], "", 0, 0
    while 位 < len(表达式):
        if 深度 == 0 and 表达式.startswith(" 连接 ", 位) and 当前.strip():
            片段.append(当前)
            当前 = ""
            位 += 4
            continue
        字符 = 表达式[位]
        if 字符 in "(（":
            深度 += 1
        elif 字符 in ")）":
            深度 -= 1
        当前 += 字符
        位 += 1
    片段.append(当前)
    片段 = [段.strip() for 段 in 片段 if 段.strip()]
    if len(片段) < 2:
        return 行, False
    折叠 = 片段[0]
    for 段 in 片段[1:]:
        折叠 = f"连接({折叠}, {段})"
    return 前缀 + 折叠, True


def 推断类型(表达式: str) -> str:
    if '"' in 表达式 or "连接(" in 表达式 or "转文本(" in 表达式 or "读文件(" in 表达式:
        return "文本"
    if any(词 in 表达式 for 词 in ("且", "或", "真", "假", "==", "!=")):
        return "逻辑"
    if "." in 表达式:
        return "浮点"
    return "整数"


def 预处理(代码: str) -> tuple[str, list[str]]:
    """修补 3B 模型可 100% 判定的高频语法瑕疵（不做语义改写）。"""
    记录: list[str] = []

    # 一、英文标识符 → 中文标识符
    if 英文词.search(代码):
        命中 = sorted({m.group(1) for m in 英文词.finditer(代码)})
        代码 = 英文词.sub(lambda m: 标识映射[m.group(1)], 代码)
        记录.append("英文标识符转中文：" + "、".join(命中))

    # 二、「定义 X 为 空/空字符串」→ 文本空串（ZHC 无此类型）
    代码 = re.sub(r"(定义\s+\S+\s+为\s+)空字符串?", r'\1文本 ""', 代码, flags=re.MULTILINE)

    已定义: set[str] = set()
    块栈: list[tuple[str, str]] = []
    输出行: list[str] = []

    def 循环变量们() -> set[str]:
        return {变量 for 类型, 变量 in 块栈 if 类型 == "循环"}

    for 行 in 代码.splitlines():
        行 = 行.rstrip()
        内容 = 行.strip()
        if not 内容 or 内容.startswith("#"):
            输出行.append(行)
            continue

        缩进 = re.match(r"^(\s*)", 行).group(1)

        # 三、行尾孤立的「结束」（模型把块闭合误写到语句尾巴上）
        if not 内容.startswith("结束") and re.search(r"\s结束\s*$", 内容):
            内容 = re.sub(r"\s+结束\s*$", "", 内容).strip()
            行 = 缩进 + 内容
            记录.append("删行尾孤立「结束」")

        # 四、中缀「连接」改为函数嵌套调用
        改写, 改过 = 修中缀连接(内容)
        if 改过:
            内容 = 改写
            行 = 缩进 + 改写
            记录.append("中缀「连接」改为函数调用")

        声明 = 定义行.match(行)
        if 声明:
            名, 类型, 值 = 声明.group(2), 声明.group(3), 声明.group(4)
            if 类型 not in ("整数", "浮点", "文本", "逻辑"):
                推 = 推断类型(f"{类型} {值}")
                行 = f"{缩进}定义 {名} 为 {推} {类型} {值}".rstrip()
                记录.append(f"补类型声明：{名} → {推}")
            已定义.add(名)
            输出行.append(行)
            continue

        循环 = 循环行.match(行)
        if 循环:
            变量 = 循环.group(2)
            if 变量 not in 已定义:
                输出行.append(f"{缩进}定义 {变量} 为 整数 {循环.group(3).strip()}")
                已定义.add(变量)
                记录.append(f"补循环变量声明：{变量}")
            块栈.append(("循环", 变量))
            输出行.append(行)
            continue

        # 四、块闭合：多余的「结束」直接删掉，粘连的尾巴一律削平
        if 内容.startswith("结束"):
            if not 块栈:
                记录.append("删多余「结束」")
                continue
            块栈.pop()
            if 内容 != "结束":
                记录.append("削平「结束」行尾部粘连")
            行 = 缩进 + "结束"
            输出行.append(行)
            continue

        for 开头, 类型 in (("如果", "如果"), ("当", "当"), ("函数", "函数")):
            if 内容.startswith(开头):
                块栈.append((类型, ""))
                break

        # 五、循环体内多余自增（计数循环自带步长）
        自增 = re.match(r"^(?:设\s+)?(\S+)\s*(?:加\s*1|加一|为\s*\1\s*\+\s*1)$", 内容)
        if 自增 and 自增.group(1) in 循环变量们():
            记录.append(f"删循环体多余自增：{自增.group(1)}")
            continue

        # 六、内置函数漏写括号：输出 转文本 平方 → 输出 转文本(平方)
        函数 = re.match(r"^(输出|设\s+\S+\s+为)\s+(" + "|".join(内置函数) + r")\s+([^(（].+)$", 内容)
        if 函数:
            内容 = f"{函数.group(1)} {函数.group(2)}({函数.group(3).strip()})"
            行 = 缩进 + 内容
            记录.append(f"补函数括号：{函数.group(2)}")

        # 七、漏写「设」的赋值：已定义变量后接「为 值」或直接接表达式
        赋值 = 赋值为.match(行)
        if 赋值:
            名 = 赋值.group(2)
            if 名 in 已定义:
                输出行.append(f"{缩进}设 {名} 为 {赋值.group(3)}")
                记录.append(f"补「设」关键字：{名}")
                continue
            if not 内容.startswith(块首) and len(名) <= 8:
                推 = 推断类型(赋值.group(3))
                输出行.append(f"{缩进}定义 {名} 为 {推} {赋值.group(3)}")
                已定义.add(名)
                记录.append(f"补变量声明：{名} → {推}")
                continue

        tokens = 内容.split(None, 1)
        if len(tokens) == 2 and tokens[0] in 已定义 and not 内容.startswith(块首):
            输出行.append(f"{缩进}设 {tokens[0]} 为 {tokens[1]}")
            记录.append(f"补「设 名为」结构：{tokens[0]}")
            continue

        输出行.append(行)

    # 八、块未闭合时在末尾补足「结束」
    while 块栈:
        块栈.pop()
        输出行.append("结束")
        记录.append("补足未闭合「结束」")

    新代码 = "\n".join(输出行).strip() + "\n"
    return 新代码, 记录


def 跑(参数: list[str], 超时: int = 300) -> tuple[int, str, str]:
    进程 = subprocess.run(
        [sys.executable, "-X", "utf8", ZHC] + 参数,
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=超时,
    )
    return 进程.returncode, (进程.stdout or "").strip(), (进程.stderr or "").strip()


def 诊断(路径: str) -> tuple[bool, str]:
    码, 出, 错 = 跑([路径, "--诊断"])
    候选 = [行 for 行 in 出.splitlines() if 行.strip().startswith("{")]
    if not 候选:
        return False, (错 or 出).strip() or "诊断无输出"
    try:
        报告 = json.loads(候选[-1])
    except json.JSONDecodeError:
        return False, 候选[-1][:400]
    return bool(报告.get("ok")), str(报告.get("消息") or 报告.get("错误") or "").strip()


def 编译运行(路径: str, 限时: int = 15) -> tuple[bool, str, str]:
    可执行 = os.path.splitext(路径)[0] + ".exe"
    码, 出, 错 = 跑([路径, "-o", 可执行, "--run", "--运行限时", str(限时)])
    return 码 == 0, 出, 错


def 提取出错行(路径: str, 消息: str) -> str:
    命中 = re.search(r"第\s*(\d+)\s*行", 消息 or "")
    if not 命中:
        return ""
    try:
        with open(路径, encoding="utf-8-sig") as 文件:
            行们 = 文件.read().splitlines()
        序号 = int(命中.group(1)) - 1
        return 行们[序号] if 0 <= 序号 < len(行们) else ""
    except OSError:
        return ""


def 首轮提示(需求: str) -> str:
    return f"用 ZHC 纯中文语言写一个完整可运行程序，只输出程序本体。\n需求：{需求}\n\n{语法要点}"


def 回灌提示(需求: str, 上次代码: str, 报错: str, 出错行: str) -> str:
    return (
        f"上一版 ZHC 程序编译失败，请按报错修正后重写完整程序，只输出程序本体，不要解释。\n"
        f"需求：{需求}\n\n"
        f"【上一版程序】\n{上次代码}\n"
        f"【编译器中文报错】\n{报错}\n"
        + (f"【出错行原文】\n{出错行}\n" if 出错行 else "")
        + f"\n{语法要点}"
    )


def 收敛(需求: str, 轮数: int = 3, 限时: int = 15, 输出目录: str | None = None) -> dict:
    输出目录 = 输出目录 or os.path.join(ZHC根, "智能")
    os.makedirs(输出目录, exist_ok=True)
    轨迹: list[dict] = []
    上次代码, 上次报错, 上次出错行 = "", "", ""
    开始 = time.time()

    for 序 in range(1, 轮数 + 1):
        提示 = 首轮提示(需求) if 序 == 1 else 回灌提示(需求, 上次代码, 上次报错, 上次出错行)
        时刻 = time.time()
        代码 = 清洗(太易.生成(提示, 域="乾"))
        代码, 修补 = 预处理(代码)
        路径 = os.path.join(输出目录, f"收敛_{time.strftime('%H%M%S')}_{序}.zc")
        with open(路径, "w", encoding="utf-8") as 文件:
            文件.write(代码)

        条目 = {"轮": 序, "文件": 路径, "耗时": round(time.time() - 时刻, 2),
              "代码行数": len(代码.splitlines()), "修补": 修补}

        语法通过, 诊断消息 = 诊断(路径)
        if not 语法通过:
            条目.update({"阶段": "诊断", "结果": "失败", "报错": 诊断消息})
            轨迹.append(条目)
            上次代码, 上次报错 = 代码, 诊断消息
            上次出错行 = 提取出错行(路径, 诊断消息)
            continue

        运行通过, 出, 错 = 编译运行(路径, 限时)
        if not 运行通过:
            报错 = (错 or 出 or "编译或运行失败").strip()
            条目.update({"阶段": "编译运行", "结果": "失败", "报错": 报错[:500]})
            轨迹.append(条目)
            上次代码, 上次报错 = 代码, 报错
            上次出错行 = 提取出错行(路径, 报错)
            continue

        条目.update({"阶段": "运行", "结果": "成功", "输出": 出[:800],
                     "可执行": os.path.splitext(路径)[0] + ".exe"})
        轨迹.append(条目)
        return {"成功": True, "需求": 需求, "轮次": 序, "代码": 代码, "文件": 路径,
                "输出": 出, "轨迹": 轨迹, "总耗时": round(time.time() - 开始, 2)}

    return {"成功": False, "需求": 需求, "轮次": 轮数, "代码": 上次代码, "文件": 轨迹[-1]["文件"],
            "输出": "", "终错": 上次报错, "轨迹": 轨迹, "总耗时": round(time.time() - 开始, 2)}


def main() -> int:
    解析 = argparse.ArgumentParser(description="ZHC 收敛环")
    解析.add_argument("需求", nargs="+")
    解析.add_argument("--轮数", type=int, default=3)
    解析.add_argument("--限时", type=int, default=15)
    解析.add_argument("--目录", default=None)
    参数 = 解析.parse_args()

    结果 = 收敛(" ".join(参数.需求), 参数.轮数, 参数.限时, 参数.目录)
    for 条目 in 结果["轨迹"]:
        报错 = 条目.get("报错", "")
        修补 = 条目.get("修补") or []
        print(f"[第{条目['轮']}轮] {条目['阶段']} {条目['结果']} {条目['耗时']}s"
              + (f" | 修补{len(修补)}项" if 修补 else "")
              + (f" | {报错.splitlines()[0][:90]}" if 报错 else ""))

    if 结果["成功"]:
        print(f"[收敛成功] 第 {结果['轮次']} 轮，总耗时 {结果['总耗时']}s，文件：{结果['文件']}")
        print("[程序输出]")
        print(结果["输出"])
        return 0

    print(f"[收敛失败] {结果['轮次']} 轮未通过，终错：{结果['终错']}")
    print(f"[最后代码] {结果['文件']}")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
