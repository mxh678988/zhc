#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ZHC 自然语言交互智能体

定位：ZHC 纯中文编程语言的对话式开发终端。
能力：
  1. 多轮对话：保留上下文，支持"把刚才那个改成……"这类增量指令
  2. 意图路由：解释 / 查看 / 运行 / 修改 / 创建 / 手册 / 问答
  3. 代码上下文：始终持有当前源码，修改类指令在其基础上增量改写
  4. 编译自愈：生成 → 编译 → 报错回灌 → 重生成，直到通过或达到上限
  5. 运行反馈：编译通过可直接执行并把程序输出回显给用户
  6. 文档同源：内置函数手册直接从 zhc.py 的 BUILTIN_DOC / api_manual 取，杜绝文档与实现漂移
  7. 会话留痕：每轮交互写入 智能/会话记录/，可回放
  8. 高质旁路：--高质 时改走 transformers 三级分层级联（实测 97.0%），
     默认仍是 ollama 双路由（94.0%）；交互模式用 /高质 随时切换

用法：
    python 智能\\zhc智能体.py                     # 进入交互模式
    python 智能\\zhc智能体.py "写个程序统计 1 到 100 的偶数和" --run
    python 智能\\zhc智能体.py --file 示例\\你好.zc   # 带着已有源码进入对话
    python 智能\\zhc智能体.py "写个程序统计 1 到 100 的偶数和" --高质 --run
                                   # --高质：改走 transformers 三级级联，慢约 2 倍、通过率最高
"""

import argparse
import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request

# ---------------------------------------------------------------- 第 2 级：轮数决策
# 决策是纯函数（柔轮决策.py），账是它的记忆（柔轮账.py）。这里只负责把它们接到循环上。
try:
    from 柔轮决策 import 柔轮决, 柔轮说, 柔轮记, 归错误类, 封顶初值, 轮下限, 回灌摘要
    from 柔轮账 import 读账 as 读轮账, 写账 as 写轮账, 账默认 as 轮账默认, 路径 as 轮账路径
except ImportError:                                    # 直接从别的 cwd 起 python 时兜底
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from 柔轮决策 import 柔轮决, 柔轮说, 柔轮记, 归错误类, 封顶初值, 轮下限, 回灌摘要
    from 柔轮账 import 读账 as 读轮账, 写账 as 写轮账, 账默认 as 轮账默认, 路径 as 轮账路径

# ---------------------------------------------------------------- 路径与环境

BASE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(BASE)
ZHC_PY = os.path.join(ROOT, "zhc.py")
示例目录 = os.path.join(ROOT, "示例")
记录目录 = os.path.join(BASE, "会话记录")

for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8")
    except Exception:
        pass


def load_compiler(path=ZHC_PY):
    """动态加载编译器模块，复用其词法/语法/手册，保证单一事实来源。"""
    if not os.path.isfile(path):
        raise SystemExit(f"[错误] 未找到编译器：{path}")
    spec = importlib.util.spec_from_file_location("zhc_compiler", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


ZHC = load_compiler()

# ---------------------------------------------------------------- 语言说明

SYNTAX_BRIEF = """你是 ZHC 纯中文编程语言的代码生成器。规则必须严格遵守：
- 定义 变量名 为 类型 初值；类型只能写 整数/浮点/文本/逻辑/字节/无符号/指针/表/记录/列表；容器只能写类型词（定义 t 为 表／记录／列表），写 定义 t 为 新建(表) 报 E205，容器间换值用 设 t 为 解JSON(文本)
- 容器：造列(t, 列名, 类型词) 只对表，列表/记录用了报 E401；表加行 追加(t, r)，r 是先 定义 r 为 记录 再 置元素(r, 键, 值) 装好的行；改表内单元格 定义 r 为 记录 后 设 r 为 取元素(t, 行号)（与表共享行，写入即生效）再 置元素(r, 键, 值)，换整行 置元素(t, 行号, r)；上面 t/r 是变量名，容器名一律用变量，不能直接写 表/记录/列表 当实参
- 容器取值：长度(容器)、取元素(容器, 键或下标)、转JSON(容器)、解JSON(文本)、列表 追加(l, 值) 尾插；置元素恒 3 参，绝不加行号；下标自 0 起
- 设 变量名 为 表达式；没有 = 赋值（= 只用于 == !=）；变量首次出现必须 定义，禁止直接 设 未定义名；累加器在外层定义，循环内只 设
- 输出 表达式, 表达式（半角逗号分隔）；打印结论一律用关键字 输出，没有 打印；多段拼接拆成多行
- 文本拼接 连接(a, b)，转文本 转文本(x)，用完都要 释放文本；文本不能 + 或 ==，比较用 文本相同(a, b)，字数用 文本长度(t)
- 取字符(t, 序号) 第N个字符（中文算1）；切分段数(t, 分隔符)、切分段(t, 分隔符, 序号) 取第N段；分隔符 "" 按字符切；序号自 0 起，越界给空文本
- 文件：写文件/追加文件/写行(路径, 内容)、文件存在/文件大小/文件行数(路径) 返回整数；读文件(路径)、读文件行(路径, 行号)、输入([提示]) 返回文本；逐行写只用 写行，不要手工拼 "\n"
- 系统：系统节拍()、进程编号()、参数个数() 返回整数；睡眠(毫秒)、弹窗(正文, 标题)、取环境(变量名)、取参数(序号)；内置一律带括号调用，绝不写 睡眠 300 这种空格形态
- 内存：必须 定义 块 为 指针 申请内存(32) 接住，再 写双字(块, 0, 123456)；不许 定义 块 为 指针 空、不许把 申请内存 放进 如果 条件、不许用 -> 或 成功 承接（丢掉返回值就是空指针，写双字 运行期崩溃）；释放内存(块) 返回整数；读字节/读字/读双字/读四字 只有两参(块, 整数偏移) 返回整数，无出参
- 写字节/写字/写双字(块, 偏移, 值) 没有返回值，只能单独一行，不能写进 设、不能与任何值比较、不进任何表达式
- 条件：如果 条件 则 … 否则如果 条件 则 … 否则 … 结束
- 计数循环：循环 变量 从 起 到 止 步 步长 … 结束，变量自动递增，体内不要再自增，绝不写 则
- 当循环：当 条件 则 … 结束，不自增，体内须 设 变量 为 变量 + 1；「步」只属于 循环，当 里写 步 必报 E204，正确形状：当 甲 < 10 则
- 没有任何跳出语句：退出/跳出/继续/终止/结束循环/break/continue 都不存在，循环只由条件自然收尾；要提前结束就 定义 标志 为 整数 0，命中时 设 标志 为 1，后面每条语句都用 如果 标志 == 0 则 包住
- 函数：函数 名称(参数名:类型) 返回 类型 … 结束，用 返回 表达式，先定义后调用
- 算术 + - * / % 与括号，整数除法向下取整，% 取余
- 布尔 真/假；条件中缀 甲 且 乙（无 && || !）；比较 < > <= >= == !=；位运算全中缀：甲 位与 乙、甲 位或 乙、甲 位异或 乙、甲 左移 n、甲 右移 n；唯一例外是 取反 甲 前缀，没有 位取反；数字只写十进制，没有 0x
- 注释用 #；禁止 [ ] { } ++ -- += -= 与 // ；文本与路径用半角双引号
- 变量名/函数名不能与关键字、类型名、内置函数同名，不能含空格；如果/否则如果/当 必须以 则 收尾
- 【硬性】无符号 已是完整类型：定义 大值 为 无符号 4000000000，不要写 无符号 整数
- 【硬性】变量名别以内置函数名开头：进程编号文本、文件大小结果 会被切开报 E011，改 进程号文本、大小结果
- 【硬性】内置只有上面这些加容器 8 个（新建/长度/取元素/置元素/追加/造列/转JSON/解JSON），禁止发明：重复/取命令行/转整数/打印/参数/字符串长度/按字符拆分/取行/取文件行/取段/状态条/开方根/平方根/幂 都不存在；重复输出同字符用两层 循环 嵌套，取第N个参数用 取参数(N)
只输出代码本身，不要解释，不要 Markdown 围栏。"""

意图表 = [
    ("手册", ("手册", "内置函数", "系统调用", "有哪些函数", "哪些函数", "api", "API", "接口", "接口列表",
              "都哪些", "都有哪些", "有没有能", "有没有可以", "有没有函数",
              "哪些写法", "怎么写法")),
    ("查看", ("当前代码", "看看代码", "显示代码", "查看代码", "代码贴出来")),
    ("解释", ("解释", "什么意思", "是什么", "为什么", "怎么用", "怎么算", "区别", "原理", "讲讲", "分析一下",
              "有什么不同", "有什么区别", "干什么", "干嘛", "有什么用")),
    ("修改", ("改成", "修改", "加上", "增加", "去掉", "删掉", "删除", "换成", "调整", "优化", "再加",
              "加一行", "加个", "添一行", "补一行", "改一下", "换掉", "改掉")),
    ("运行", ("运行一下", "运行它", "执行一下", "跑一下", "跑起来", "运行结果", "试试效果",
              "跑一遍", "再跑", "重跑",
              "试一下", "试下效果")),
    ("创建", ("写", "生成", "实现", "做个", "做一个", "开发", "编个", "编写",
              "统计", "计算", "算出", "打印", "输出到",
              "写到另一个", "写到一个", "写到文件", "存到文件", "保存到",
              "写回另一个", "写入另一个", "写回文件")),
]

# 自然口语兜底（2026-12-27 增补）：关键词表覆盖不到「从命令行拿两个数显示出来」这类说法，
# 会整体落到问答分支。改为在关键词全不命中时，若同时出现「程序性对象词」与「动作词」则判创建。
# 保留克制：只用低歧义词，宁可漏判也不把闲聊误判为创建。
程序名词 = (
    "文件", "文档", "命令行", "参数", "变量", "函数", "循环", "数组", "列表",
    "整数", "浮点", "字符串", "文本", "字节", "毫秒", "平方根", "平方",
    "闰年", "面积", "程序", "代码", "弹窗", "消息框", "进程编号", "进程号",
    "数字", "偶数", "奇数", "个数", "次数", "多少行", "个字",
    "阶乘", "小数", "质数", "三角形", "华氏", "摄氏", "序号", "节拍", "用户名",
    "整除", "两个词", "一句话", "文字", "任务", "窗口", "段文字", "一句话",
)
疑问保护 = ("能不能", "可不可以", "行不行", "是否")
# 判定类名词 + 计算动作词同时出现时，句子一定是要一段判定程序（「看 7 是不是奇数」
# 「判断能不能被 3 整除」），而不是在问语言有没有某能力，故优先于疑问保护判创建。
判定名词 = ("闰年", "奇数", "偶数", "质数", "整除", "三角形", "平方根", "面积", "阶乘", "华氏", "摄氏")
判定动作 = ("看", "判断", "算", "求", "数一数")
# 累加/求和是典型编程需求（「从 1 加到 100」），单靠对象词会漏，单独认这一个信号
累加信号 = ("加到", "加起来")
# 输出落地动词：与解释类宽泛词同现时说明用户要的是程序，不是讲解
落地动词 = ("显示", "打印", "输出", "记录", "生成", "统计", "计算", "保存", "写到")
动作词 = (
    "算", "求", "数一数", "拼", "判断", "读", "写", "记", "显示", "打出来",
    "打印", "输出", "统计", "告诉", "提示", "停", "拿", "加起来", "启动",
    "调用", "定义", "复制", "换算", "保留", "找", "试", "加到", "多少个", "弹",
)


def 判定意图(text):
    """按关键字最长优先的思路给用户输入分流；都不命中时再按口语结构兜底判创建，仍不中则视为普通问答。"""
    命中 = []
    for 名, 词表 in 意图表:
        # 取本类里最长的命中词：词表内短词排在前时，不能把后面的长词挡掉
        # （旧写法 break 在首个命中词上，「写到另一个文件里」会被「写」抢先记账，长词失效）
        最长 = 0
        for 词 in 词表:
            if 词 in text and len(词) > 最长:
                最长 = len(词)
        if 最长:
            命中.append((最长, 名))
    if not 命中:
        if any(w in text for w in 累加信号):
            return "创建"
        if any(w in text for w in 判定名词) and any(w in text for w in 判定动作):
            return "创建"
        if any(w in text for w in 疑问保护):
            return "问答"
        if any(w in text for w in 程序名词) and any(w in text for w in 动作词):
            return "创建"
        return "问答"
    命中.sort(reverse=True)
    # 「…是什么，显示出来」这类句子含解释类宽泛词，但带明确的输出落地动作，
    # 实际是要一段程序；只认输出型动词，不认「写」，否则「循环怎么写」会被误判创建。
    if any(名 == "解释" for _, 名 in 命中) and any(w in text for w in 落地动词) \
            and any(w in text for w in 程序名词):
        return "创建"
    return 命中[0][1]


def 清洗代码(text):
    """剥掉模型常见的外壳：代码围栏、开场白、结尾说明。"""
    text = text.strip()
    text = re.sub(r"^```[a-zA-Z]*\s*", "", text)
    text = re.sub(r"```\s*$", "", text).strip()
    行列表 = []
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("```"):
            continue
        if 行列表 == [] and re.match(r"^(以下是|下面是|这是|好的|代码如下)", s):
            continue
        if s.startswith("以上代码") or s.startswith("这段代码") or s.startswith("说明："):
            continue
        # 尾部自然语言说明（注意：/备注：/解释：），一旦出现即视为代码结束
        if re.match(r"^(注意|备注|注|解释|提示)\s*[:：]", s):
            break
        # 含 Markdown 反引号的行不是代码，直接结束
        if "`" in s:
            break
        行列表.append(line.rstrip())
    while 行列表 and not 行列表[-1].strip():
        行列表.pop()
    return "\n".join(行列表)


_内置名 = "|".join(sorted(ZHC.BUILTINS.keys(), key=len, reverse=True))
_多余前缀 = re.compile(r"(?:系统|内置)(?:" + _内置名 + r")(\s*\()")
_类型词 = "整数|浮点|文本|逻辑|字节|无符号|指针"
# 赋值语句里不该出现类型词；模型常写成「设 名 为 整数 表达式」
_设带类型 = re.compile(r"^设\s+(\S+?)\s+为\s+(" + _类型词 + r")\s+(\S.*)$")
_定义名 = re.compile(r"^定义\s+(\S+?)\s+为\s+")
_循环名 = re.compile(r"^循环\s+(\S+?)\s+从\s")
# 漏写「设」的纯赋值：「写入 为 表达式」（首词须是已定义变量，且不是关键字行）
_裸赋值 = re.compile(r"^([^\s，。()]{1,24})\s+为\s+\S")
# 只有「设」没有类型词的普通赋值：「设 名 为 表达式」
_设无类型 = re.compile(r"^设\s+(\S+?)\s+为\s+(\S.*)$")
# 模型偶尔写成英文结束标记
_伪结束 = re.compile(r"^(?:End|Ends|END|EndIf|endif|Endif|End of if)\s*[:：]?$")
# 模型偶尔把赋值写成「当 名 为 表达式 则」
_当误用 = re.compile(r"^当\s+(\S+?)\s+为\s+(.+?)\s*则$")


# ---------------------------------------------------------------- 预处理定点化
# 第 2 级分层消融（方案/门禁_第2级_分层消融_1.0.md）把「语法预处理 +9pp 净收益」
# 底下的 5 条改坏样本逐条归因，全部落在三处越界改写上：
#   序 16 / 78：`定义 X 为 整数 (系统节拍())` → 前置规则吃掉类型词与表达式间的空格后，
#                `_补漏类型词` 只按 `split()[0]` 认类型词，认不出「整数(系统节拍())」，
#                于是又插一个类型词，变成 `为 整数 整数(系统节拍())`（E203「意外的整数」）。
#   序 62 / 69：`设 X 为 追加文件(a, b)` / `设 X 为 写文件(a, b)` 被 `_剥无返回外壳` 剥掉外壳，
#                参数裸留在赋值右侧（E202「无法识别的语句起始 ,」）。多参调用的内层不是可求值
#                表达式，剥外壳本来就无从谈起。
#   序 75：     `文件大小("取环境(PATH)")` 里引号内是嵌套调用，`_剥伪引号` 把它当「整句表达式
#                连引号一起写」剥掉引号，PATH 变成未定义标识符（E301）。
# 定点化 = 只在这三处加「本就不该动手」的判据，不做规则重写、不动其余 30 余条规则：
#   改坏面从 5/100 归零，救活面（E301 补缺失定义那 15 条主力）不受影响。
# 开关为 False 时逐位回到 1.0 行为，供单点消融对照臂使用。
定点化开关 = True


# ---------------------------------------------------------------- 手册按需检索
# 第 2 级分层消融实测：L0 裸提示 27.0% → L1 加「API 手册全文内联」22.0%（−5.0pp），
# 是全表唯一负贡献件。手册本身只有 1.5KB、30 余条，问题不在内容量，而在
# 小模型（qwen2.5:3b）读长清单时会按清单「就近抄」：需求要 追加文件，它看到
# 清单里相邻的 写文件 就写 写文件；需求要 文件大小，它抄成 读文件。
# 按需检索 = 保留类型段（7 个类型，写代码必需）+ 只内联与本需求相关的条目，
# 命中不了就把「无关条目」交给 /手册 这类外置通道，不再占用提示预算。
# 开关为 False 时逐位回到 1.0 行为（全文内联），供消融对照臂使用。
手册按需开关 = False
手册条目上限 = 10

# 兜底常用集：命中条数不足时补齐，保证提示里至少能写出「读—算—写—释放」基本盘。
# 只补 4 条最小盘：读、写、转文本、释放文本，够写「读—算—写」骨架，又不会把
# 内存族/文件族的无关条目挤进来（原 10 条兜底会把按需选中结果整体顶掉）。
_手册兜底 = ("读文件", "写文件", "转文本", "释放文本", "连接")

# 需求说法与手册条目名不同名时靠这张表补分（离线回放 REPLAY-MAN-1.0 抓出来的 4 条漏检全部属于此类）：
# 「字符数」→ 文本长度、「拼接」→ 连接、「逐行/三行」→ 写行、「消息框」→ 弹窗。
_手册同义 = (
    (("字符数", "字数", "长度", "多少个字"), ("文本长度",)),
    (("拼接", "连接", "合并", "接起来", "拼成"), ("连接",)),
    (("逐行", "每行", "多行", "三行", "两行", "几行", "行写入", "写行"), ("写行",)),
    (("消息框", "弹窗", "弹出"), ("弹窗",)),
    (("是否相同", "相同", "相等", "比较"), ("文本相同",)),
    (("是否存在", "存在"), ("文件存在",)),
    (("字节数", "多大", "大小"), ("文件大小",)),
)

_手册条目 = re.compile(r"^  (\S+?)\s*\(")


def _手册分段():
    """把 api_manual() 拆成 (非函数条目段, [(条目名, 条目整行)])。

    非条目段 = 类型表 + 运算符 + 外部函数声明，按需检索时原样保留；
    「ZHC 系统级内置函数：」这个标签行被吃掉，改由调用方按需重写表头。
    """
    文本 = ZHC.api_manual()
    头, 条目 = [], []
    进了函数段 = False
    for line in 文本.splitlines():
        if not 进了函数段:
            if line.strip().endswith("内置函数：") or line.strip().endswith("内置函数:"):
                进了函数段 = True
                continue
            头.append(line)
            continue
        m = _手册条目.match(line)
        if m:
            条目.append((m.group(1), line))
        elif line.strip():
            头.append(line)  # 段后的非条目行（分节说明）留在头部
    return "\n".join(头).strip(), 条目


def _字片(名):
    """条目名的 2 字片段集合，用于和需求做粗匹配（中文无空格分词，双字够用）。"""
    return {名[i:i + 2] for i in range(max(1, len(名) - 1))}


def 检索手册(需求, 上限=None):
    """按需求检索相关手册条目；命中不足时用兜底常用集补齐。"""
    if not 手册按需开关:
        return ZHC.api_manual()
    上限 = 手册条目上限 if 上限 is None else 上限
    需求 = (需求 or "").strip()
    if not 需求:
        return ZHC.api_manual()
    类型段, 条目 = _手册分段()
    if not 条目:
        return ZHC.api_manual()
    打分 = {}
    for 名, _行 in 条目:
        分 = 0
        if 名 in 需求:
            分 += 6                       # 需求直接点名，必进
        elif len(名) >= 2 and 名[:2] in 需求:
            分 += 3                       # 名前两字命中（如「追加文件」↔「追加」）
        else:
            分 += sum(1 for w in _字片(名) if w in 需求)   # 双字片段零散命中
        for 触发, 目标 in _手册同义:
            if 名 in 目标 and any(w in 需求 for w in 触发):
                分 += 4                                  # 同义说法补分
        if 分:
            打分[名] = 分
    排序 = [名 for 名, _ in sorted(打分.items(), key=lambda kv: (-kv[1], kv[0]))]
    选中 = 排序[:上限]
    for 名 in _手册兜底:
        if len(选中) >= 上限:
            break
        if 名 not in 选中 and any(n == 名 for n, _ in 条目):
            选中.append(名)
    表 = dict(条目)
    行集 = [表[名] for 名 in 选中 if 名 in 表]
    说明 = "ZHC 系统级内置函数（下表只列与本需求相关的条目，未列出的与本需求无关）："
    return 类型段 + "\n\n" + 说明 + "\n" + "\n".join(行集)


def 手册块(需求):
    """提示词里的手册段：开关关时全文内联（1.0 行为），开时按需检索。"""
    if 手册按需开关:
        return 检索手册(需求)
    return "下面是本机编译器的完整内置函数手册（可直接调用）：\n" + ZHC.api_manual()


def 语法预处理(code):
    """对模型输出里确定性的语法瑕疵做保守修补，改不动的一律留给编译器报错回灌。

    处理：// 行尾注释剥离、C 写法（++/--/+=/裸 &）改写、多写「系统/内置」前缀、
    漏写「则」、漏写循环步长、首次出现却误用「设」、以及末尾多余的「结束」。
    """
    code = _多余前缀.sub(
        lambda m: m.group(0).replace("系统", "", 1).replace("内置", "", 1), code)
    code = _修编造内置名(code)
    code = _全局避让内置名(code)
    code = "\n".join(_净化标识符(_删非法定义行(code.splitlines())))

    结果 = []
    已定义 = set()
    块栈 = []
    别名 = {}
    for line in code.splitlines():
        去空 = _清非法字符(line).strip()
        缩进 = line[:len(line) - len(去空)]
        if 去空 and not 去空.startswith("#"):
            去空 = _去行尾注释(去空)
            if not 去空:
                continue
            去空 = _清C语法(去空)
            去空 = _去尾标点(去空)
            去空 = _去中文标点(去空).strip()
            if not 去空:
                continue
            if _是裸说明(去空):
                continue
            去空 = _英式关键字(去空)
            if not 去空:
                continue
            去空 = _清幻觉名(去空).strip()
            if not 去空:
                continue
            去空 = _英式函数名归正(去空)
            去空 = _函数归名(去空)
            去空 = _平方立方降级(去空)
            去空 = _补定义类型(去空)
            去空 = _去定义多余类型词(去空)
            去空 = _套用别名(去空, 别名)
            去空 = _修粘连(去空)
            去空 = _避让内置名(去空, 别名)
            去空 = _剥伪引号(去空)
            去空 = _路径加引号(去空)
            去空 = _拆嵌套写(去空)
            去空 = _折叠多参(去空, "写行", 首参保留=True, 文本化=True)
            去空 = _折叠多参(去空, "写文件", 首参保留=True, 文本化=True)
            去空 = _折叠多参(去空, "追加文件", 首参保留=True, 文本化=True)
            去空 = _折叠多参(去空, "弹窗", 首参保留=True, 文本化=True)
            去空 = _折叠连接(去空)
            if not _括号平衡(去空):
                continue
            # 零、英文变体「结束」归正，误用「当 ... 为 ... 则」当赋值的还原为「设」
            if _伪结束.match(去空):
                去空 = "结束"
            m当 = _当误用.match(去空)
            if m当:
                去空 = f"设 {m当.group(1)} 为 {m当.group(2)}"
            # 零之前：把「当 X 从 A 到 B」这种把当循环与计数循环混写的行归正为「循环」
            候选当 = 去空[:-1].rstrip() if 去空.endswith("则") else 去空
            m混写 = re.match(r"^当\s+([^\s，,]+)\s+从\s+(.+)$", 候选当)
            if m混写:
                去空 = f"循环 {m混写.group(1)} 从 {m混写.group(2)}"
            # 一、补「则」
            if 去空.startswith(("如果", "当", "否则如果")) and 去空.endswith("为"):
                去空 = 去空[:-1] + "则"
            if 去空.startswith("否则如果") and "则" not in 去空:
                去空 += " 则"
            elif 去空.startswith("如果") and "则" not in 去空:
                去空 += " 则"
            elif 去空.startswith("当") and "则" not in 去空:
                去空 += " 则"
            # 二、补循环步长
            elif 去空.startswith("循环") and "从" in 去空 and "到" in 去空 and "步" not in 去空:
                去空 += " 步 1"

            名 = _定义名.match(去空)
            if 名:
                已定义.add(名.group(1))
            名 = _循环名.match(去空)
            if 名:
                已定义.add(名.group(1))

            # 三、纠正赋值语句里混进来的类型词：首见转「定义」，再见删类型词
            m = _设带类型.match(去空)
            if m:
                名m, 型, 表达 = m.group(1), m.group(2), m.group(3)
                去空 = (f"定义 {名m} 为 {型} {表达}" if 名m not in 已定义
                        else f"设 {名m} 为 {表达}")
                已定义.add(名m)
            else:
                # 三之二、漏写「设」的纯赋值：已定义的变量名紧跟「为」
                m = _裸赋值.match(去空)
                if m and m.group(1) in 已定义:
                    去空 = "设 " + 去空
                    m = None
                # 三之三、首见即用「设」却从未定义：按表达式推断类型，升级为「定义」
                n = _设无类型.match(去空 or "")
                if n and n.group(1) not in 已定义:
                    型 = _推断类型(n.group(2))
                    去空 = f"定义 {n.group(1)} 为 {型} {n.group(2)}"
                    已定义.add(n.group(1))

            # 三之四、本语言没有「否则如果」：拆成「否则」+「如果」两层，块尾结束由补齐兜住
            if 去空.startswith("否则如果"):
                余 = 去空[len("否则如果"):].strip()
                结果.append(缩进 + "否则")
                结果.append(缩进 + "如果 " + 余)
                块栈.append("否则")
                continue
            # 四、块平衡：多余的「结束」丢弃；函数体外的「返回」丢弃
            if 去空 == "结束":
                if not 块栈:
                    continue
                块栈.pop()
            elif 去空.startswith(("如果", "当", "循环", "函数")):
                块栈.append(去空[:2])
            if 去空.startswith("返回") and "函数" not in 块栈:
                continue
        结果.append(缩进 + 去空 if 去空 else "")
    # 五、模型常漏写结尾的「结束」：文件读到末尾还挂着块栈时按层数补齐
    while 块栈:
        结果.append("结束")
        块栈.pop()
    # 四、文件函数首参用了没定义过的裸变量名（模型常直接写「路径」）→ 开头补文本定义
    结果 = _补循环变量(结果)
    结果 = _补条件则(结果)
    结果 = _平衡块标记(结果)
    结果 = _删空块(结果)
    结果 = _去白释放(结果)
    结果 = _去字面量释放(结果)
    结果 = _清非法释放(结果)
    结果 = _剥无返回外壳(结果)
    结果 = _补定义名(结果)
    结果 = _归正未知函数(结果)
    结果 = _提块内定义出块(结果)
    结果 = _重复定义降级为设(结果)
    结果 = _当改如果(_删非法定义行(结果))
    结果 = _空判断归正(结果)
    结果 = _删行内多余类型词(结果)
    结果 = _删多余名字(结果)
    结果 = _补漏类型词(结果)
    结果 = _剥无返回外壳(结果)
    结果 = _设文本量取长度(结果)
    结果 = _加号拼接转连接(结果)
    结果 = _连接折叠(结果)
    结果 = _循环in改从(结果)
    结果 = _编号漂移归并(结果)
    结果 = _归并未定义变量(结果)
    代码 = "\n".join(_净化标识符(结果))
    代码 = _补未定义路径(代码, 已定义)
    return _连接参数转文本(代码)


_全部类型词 = {"整数", "文本", "浮点", "逻辑", "字节", "无符号", "指针",
              "字符串", "字符", "布尔", "数字", "小数"}


def _补条件则(行s):
    """「如果 …」「当 …」忘了结尾的「则」，编译器会报「此处应为「则」」。"""
    出 = []
    for 行 in 行s:
        t = 行.strip()
        缩 = 行[:len(行) - len(行.lstrip())]
        if (re.match(r"^(?:否则)?如果\s", t) or re.match(r"^当\s", t)) \
                and not t.endswith("则") and "则" not in t:
            t = t + " 则"
        出.append(缩 + t if t else "")
    return 出


def _平衡块标记(行s):
    """多余的「结束」、没有配对「如果」的「否则」直接删掉。

    模型在末段常把整段重抄一遍或多补一层「结束」，编译器报「多余的结束」「此处不应出现关键字 否则」。
    """
    def _是头(t):
        return bool(_块头形.match(t)) or t.startswith("否则如果")

    深 = 0
    出 = []
    for 行 in 行s:
        t = 行.strip()
        if t == "结束" or _伪结束.match(t):
            if 深 == 0:
                continue
            深 -= 1
            出.append(行)
            continue
        if t.startswith("否则"):
            if 深 == 0:
                continue
            出.append(行)
            continue
        if _是头(t):
            深 += 1
        出.append(行)
    return 出


_语言内置函数 = set(
    "写双字 写字 写字节 写文件 写行 参数个数 取参数 取环境 地址转文本 弹窗 文件大小 "
    "文件存在 文本相同 文本长度 申请内存 睡眠 系统节拍 读双字 读四字 读字 读字节 读文件 "
    "转文本 输入 进程编号 连接 追加文件 释放内存 释放文本 输出 返回".split()
)

_函数别名 = {
    "读行": "读文件", "读全文": "读文件", "读取文件": "读文件", "读文本": "读文件", "读内容": "读文件",
    "写文本": "写文件", "保存文件": "写文件", "写入文件": "写文件", "写内容": "写文件",
    "追加写": "追加文件", "追加内容": "追加文件", "追加行": "写行",
    "字符串长度": "文本长度", "长度": "文本长度", "求长度": "文本长度", "字符长度": "文本长度",
    "转字符串": "转文本", "整数转文本": "转文本", "数字转文本": "转文本",
    "拼接": "连接", "合并文本": "连接", "拼接文本": "连接",
    "打印": "输出", "显示": "输出", "输出行": "输出", "打印行": "输出",
    "文本相等": "文本相同", "是否相同": "文本相同", "比较文本": "文本相同",
    "回收": "释放文本", "删除文本": "释放文本", "释放字符串": "释放文本", "释放内存文本": "释放文本",
    "文件是否存在": "文件存在", "存在": "文件存在",
    "获取文件大小": "文件大小", "大小": "文件大小",
}

_函数调用形 = re.compile(r"(?<![\w\u4e00-\u9fff])([\u4e00-\u9fff]{2,8})\s*(?=\()")


_语言关键字 = set("""且 为 从 位与 位异或 位或 假 写双字 写字 写字节 写文件 写行 函数 则 到
参数个数 取参数 取反 取环境 右移 否则 否则如果 地址转文本 外部 如果 字节 定义 左移 弹窗 当 循环 或 指针
接受 整数 文件大小 文件存在 文本 文本相同 文本长度 无符号 步 浮点 申请内存 真 睡眠 空 系统节拍 结束 设
读双字 读四字 读字 读字节 读文件 转文本 输入 输出 返回 进程编号 连接 追加文件 逻辑 释放内存 释放文本 非""".split())


def _拆字面量(行):
    """把一行拆成 [(是否字符串, 片段)]，便于只在字符串外做标识符替换。"""
    段 = []
    for i, 片 in enumerate(re.split(r'("[^"]*")', 行)):
        段.append((i % 2 == 1, 片))
    return 段


def _删非法定义行(行s):
    """「定义 文件存在 为 整数 0」这种把关键字/内置函数名当变量名的定义，编译器必然报错 → 直接删掉。"""
    出 = []
    for 行 in 行s:
        m = re.match(r"^定义\s+(\S+?)\s+为\s+", 行.strip())
        if m and (m.group(1) in _语言关键字 or m.group(1) in _语言内置函数):
            continue
        出.append(行)
    return 出


def _当改如果(行s):
    """编译器只允许「如果 … 则 / 否则」，「当 … 则」不带 否则 分支。
    模型常写「当 文件存在(…) 则 … 否则 … 结束」→ 把该「当」改成「如果」。"""
    行s = list(行s)
    栈 = []
    for i, 行 in enumerate(行s):
        t = 行.strip()
        缩 = len(行) - len(行.lstrip())
        if re.match(r"^(如果|否则如果)\s", t) or re.match(r"^当\s", t) or re.match(r"^循环\s", t) or re.match(r"^函数\s", t):
            栈.append([i, 缩, "当" if t.startswith("当") else "他"])
        elif t == "结束" or t.startswith("结束"):
            for k in range(len(栈) - 1, -1, -1):
                if 栈[k][1] == 缩:
                    栈.pop(k)
                    break
        elif t.startswith("否则") and 栈:
            最近 = None
            for k in range(len(栈) - 1, -1, -1):
                if 栈[k][2] == "当" and 栈[k][1] <= 缩:
                    最近 = 栈[k]
                    break
                if 栈[k][2] == "他":
                    break
            if 最近:
                行s[最近[0]] = 行s[最近[0]].replace("当", "如果", 1)
                最近[2] = "他"
    return 行s


_循环in = re.compile(r"^(\s*循环\s+\S+\s+)(?:in|IN|In)\s+")


def _循环in改从(行s):
    """循环头部把英文 in 换成中文「从」：循环 序 in 0 到 5 步 1 → 循环 序 从 0 到 5 步 1。"""
    出 = []
    for 行 in 行s:
        m = _循环in.match(行)
        出.append(_循环in.sub(lambda x: x.group(1) + "从 ", 行) if m else 行)
    return 出


def _编号漂移归并(行s):
    """模型给同一变量换编号（定义 变量1，后面写 变量2/变量3）→ 词干相同且已定义唯一时归并。"""
    已定 = []
    for 行 in 行s:
        t = 行.strip()
        for pat in (r"^定义\s+(\S+)\s+为", r"^设\s+(\S+)\s+为",
                    r"^循环\s+(\S+)\s+从", r"^循环\s+(\S+)\s+当"):
            m = re.match(pat, t)
            if m:
                已定.append(m.group(1))
    已定 = [d for d in 已定 if d and d not in _语言关键字]
    if not 已定 or any(re.match(r"^函数\s", 行.strip()) for 行 in 行s):
        return 行s

    def 词干(名):
        return re.sub(r"[0-9０-９]+$", "", 名).rstrip("_")

    词干表 = {}
    for d in 已定:
        干 = 词干(d)
        if len(干) >= 1 and 干 != d:
            词干表.setdefault(干, set()).add(d)
    词干表 = {k: v.pop() for k, v in 词干表.items() if len(v) == 1}
    if not 词干表:
        return 行s

    映射 = {}
    for 行 in 行s:
        t = 行.strip()
        if re.match(r"^(定义|设|函数|循环)\s", t) or t.startswith("#"):
            continue
        for 是否串, 片 in _拆字面量(行):
            if 是否串:
                continue
            for 块 in re.findall(r"[\w\u4e00-\u9fff]+", 片):
                if (块 in 已定 or 块 in 映射 or 块 in _语言关键字
                        or 块 in _语言内置函数 or 块 in _全部类型词):
                    continue
                干 = 词干(块)
                if 干 and 干 != 块 and 干 in 词干表:
                    映射[块] = 词干表[干]
    if not 映射:
        return 行s
    出 = []
    for 行 in 行s:
        拼 = []
        for 是否串, 片 in _拆字面量(行):
            if not 是否串:
                for 旧, 新名 in 映射.items():
                    片 = re.sub(rf"(?<![\w\u4e00-\u9fff]){re.escape(旧)}(?![\w\u4e00-\u9fff])", 新名, 片)
            拼.append(片)
        出.append("".join(拼))
    return 出


def _归并未定义变量(行s):
    """小模型常把同一个量换个近义名（已定义「内容」却又用「内容长度」）→ 未定义名含唯一已定义名时归并。"""
    已定 = []
    for 行 in 行s:
        t = 行.strip()
        for pat in (r"^定义\s+(\S+)\s+为", r"^设\s+(\S+)\s+为", r"^循环\s+(\S+)\s+从", r"^循环\s+(\S+)\s+当"):
            m = re.match(pat, t)
            if m:
                已定.append(m.group(1))
    if not 已定 or any(re.match(r"^函数\s", 行.strip()) for 行 in 行s):
        return 行s
    已定 = [d for d in 已定 if d and d not in _语言关键字]
    块形 = re.compile(r"[\w\u4e00-\u9fff]+")
    映射 = {}
    for 行 in 行s:
        t = 行.strip()
        if re.match(r"^(定义|设|函数|循环)\s", t) or t.startswith("#"):
            continue
        for 是否串, 片 in _拆字面量(行):
            if 是否串:
                continue
            for 块 in 块形.findall(片):
                if (块 in 已定 or 块 in 映射 or 块 in _语言关键字
                        or 块 in _语言内置函数 or 块 in _全部类型词):
                    continue
                候 = [d for d in 已定 if len(d) >= 2 and (d in 块 or 块 in d)]
                if len(候) == 1:
                    映射[块] = 候[0]
                elif len(候) > 1:
                    映射[块] = max(候, key=len)
    if not 映射:
        return 行s
    出 = []
    for 行 in 行s:
        拼 = []
        for 是否串, 片 in _拆字面量(行):
            if not 是否串:
                for 旧, 新名 in 映射.items():
                    片 = re.sub(rf"(?<![\w\u4e00-\u9fff]){re.escape(旧)}(?![\w\u4e00-\u9fff])", 新名, 片)
            拼.append(片)
        出.append("".join(拼))
    return 出


def _净化标识符(行s):
    """本语言中文无空格分词：标识符内部一旦出现关键字（如「文本A」「值文本」）就会被切成 关键字+余部，
    编译器报「此处应为标识符/为」→ 凡是含关键字子串的标识符，统一改名为「变量N」并同步替换全文引用。
    注意：字符串字面量内部一律不动。"""
    已用 = set()
    待改 = {}
    块形 = re.compile(r"[\w\u4e00-\u9fff]+")
    for 行 in 行s:
        止 = 行.find("#")
        文 = 行 if 止 < 0 else 行[:止]
        for 是否串, 片 in _拆字面量(文):
            if 是否串:
                continue
            for 块 in 块形.findall(片):
                if 块 in _语言关键字 or 块 in 已用 or 块 in 待改:
                    continue
                if any(k in 块 for k in _语言关键字):
                    待改[块] = None
                else:
                    已用.add(块)
    if not 待改:
        return 行s
    n = 0
    for 旧 in 待改:
        while True:
            n += 1
            新名 = f"变量{n}"
            if 新名 not in 已用 and 新名 not in 待改:
                break
        待改[旧] = 新名
        已用.add(新名)
    出 = []
    for 行 in 行s:
        拼 = []
        for 是否串, 片 in _拆字面量(行):
            if not 是否串:
                for 旧, 新名 in 待改.items():
                    片 = re.sub(rf"(?<![\w\u4e00-\u9fff]){re.escape(旧)}(?![\w\u4e00-\u9fff])", 新名, 片)
            拼.append(片)
        出.append("".join(拼))
    return 出


def _归正未知函数(行s):
    """把模型自造的、本语言没有的函数名映射到真实内置函数（读行→读文件、打印→输出…）。"""
    文本 = "\n".join(行s)
    自定义 = set(re.findall(r"函数\s+([^\s(（]+)", 文本))
    允许 = _语言内置函数 | 自定义

    def 换(m):
        名 = m.group(1)
        if 名 in 允许:
            return 名
        新 = _函数别名.get(名)
        return 新 if 新 else 名

    出 = []
    for 行 in 行s:
        if "函数 " in 行 or 行.strip().startswith("函数"):
            出.append(行)
            continue
        出.append(_函数调用形.sub(换, 行))
    return 出


def _顶层逗号(t):
    """判断字符串里是否有括号深度 0 处的逗号（即「多参数」）。"""
    深 = 0
    for 字 in t:
        if 字 in "（(":
            深 += 1
        elif 字 in "）)":
            深 -= 1
        elif 字 in ",，" and 深 == 0:
            return True
    return False


def _剥无返回外壳(行s):
    """「定义 X 为 文本 释放文本(读文件(路径))」「设 X 为 释放文本(...)」这类把无返回值函数套在值外面
    的写法 → 剥掉外壳只留里层表达式。"""
    无返回 = ("释放文本", "释放数字", "释放", "写行", "写文件", "追加文件",
              "输出", "打印", "弹窗", "落盘", "保存")
    出 = []
    for 行 in 行s:
        t = 行.strip()
        缩 = 行[:len(行) - len(t)]
        m = re.match(r"^((?:定义|设)\s+\S+\s+为\s+)"
                     r"((?:整数|浮点|文本|逻辑|字节|无符号|指针)\s+)?"
                     r"([\u4e00-\u9fffA-Za-z_]\w*)\s*\((.*)\)$", t)
        if m and m.group(3) in 无返回:
            内 = m.group(4).strip()
            # 【定点化·序 62/69】写文件/追加文件/写行 是「无返回 + 多参数」函数，括号里是参数表，
            # 不是可求值的里层表达式。剥掉外壳只会把参数裸留在赋值右侧（设 X 为 a, b → E202）。
            多参 = 定点化开关 and _顶层逗号(内)
            if not 多参:
                深, 平衡 = 0, True
                for 字 in 内:
                    if 字 in "（(":
                        深 += 1
                    elif 字 in "）)":
                        深 -= 1
                    if 深 < 0:
                        平衡 = False
                        break
            else:
                深, 平衡 = 0, False
            if 平衡 and 深 == 0 and 内:
                类型段 = m.group(2) or ""
                出.append(缩 + m.group(1).rstrip() + " " + 类型段 + 内)
                continue
        出.append(行)
    return 出


def _空判断归正(行s):
    """模型常写「如果 内容 为空 则」——「为空」含关键字「空」会被当非法标识符 → 改成 文本长度(…) 比较。"""
    出 = []
    for 行 in 行s:
        t = 行.strip()
        缩 = 行[:len(行) - len(t)]
        m = re.match(r"^(如果|当)\s+(.+?)\s*为空\s*则?$", t)
        if m:
            出.append(缩 + f"{m.group(1)} 文本长度({m.group(2).strip()}) = 0 则")
            continue
        m = re.match(r"^(如果|当)\s+(.+?)\s*非空\s*则?$", t)
        if m:
            出.append(缩 + f"{m.group(1)} 文本长度({m.group(2).strip()}) > 0 则")
            continue
        出.append(行)
    return 出


def _推类型(值):
    v = 值.strip()
    if v.startswith('"'):
        return "文本"
    if v in ("真", "假"):
        return "逻辑"
    if re.fullmatch(r"-?\d+", v):
        return "整数"
    if re.fullmatch(r"-?\d+\.\d+", v):
        return "浮点"
    for f in ("读文件", "连接", "转文本", "地址转文本", "输入"):
        if v.startswith(f + "("):
            return "文本"
    for f in ("文本长度", "文件大小", "申请内存", "取环境"):
        if v.startswith(f + "("):
            return "整数"
    return "整数"


def _删多余名字(行s):
    """「定义 路径 文件路径 为 文本 "a.txt"」两个标识符 → 删掉前一个，保留真正的变量名。"""
    类型表 = {"整数", "浮点", "文本", "逻辑", "字节", "无符号", "指针"}
    出 = []
    for 行 in 行s:
        t = 行.strip()
        缩 = 行[:len(行) - len(t)]
        m = re.match(r"^定义\s+(\S+)\s+(\S+)\s+为\s+(.+)$", t)
        if m and m.group(1) not in 类型表 and m.group(2) not in 类型表:
            t = f"定义 {m.group(2)} 为 {m.group(3)}"
        出.append(缩 + t)
    return 出


def _按顶层加号拆(s):
    """按括号/引号外的 + 拆表达式，返回各段。"""
    项, 起, 深, 在串, i = [], 0, 0, False, 0
    while i < len(s):
        c = s[i]
        if c == '"':
            在串 = not 在串
        elif not 在串:
            if c in "(（":
                深 += 1
            elif c in ")）":
                深 -= 1
            elif c == "+" and 深 == 0:
                项.append(s[起:i])
                起 = i + 1
        i += 1
    项.append(s[起:])
    return [x.strip() for x in 项 if x.strip()]


def _裸文件名补引号(t):
    """括号内漏引号的裸文件名（连接(字符数.txt, x)）补成 连接("字符数.txt", x)。"""
    return re.sub(
        r'(?<!["\w.])([\u4e00-\u9fa5A-Za-z][\w\u4e00-\u9fa5\-]*)\.(txt|zc|log|csv|dat|json)\b',
        lambda m: f'"{m.group(1)}.{m.group(2)}"', t)


def _剥伪引号(行):
    """模型把整句表达式连引号一起写（"连接(内容, 转文本(x))"）→ 剥掉外层引号并按需补裸路径引号。"""
    def 替(m):
        内 = m.group(1)
        if (len(内) >= 4 and 内[-1] in ")）" and ("(" in 内 or "（" in 内)
                and not re.search(r"[，。：；！？、]", 内)
                and re.match(r"^[\u4e00-\u9fa5A-Za-z_]{2,20}[\(（]", 内)):
            return _裸文件名补引号(内)
        return m.group(0)
    # 【定点化·序 75】引号串前面紧贴「(（,，」时，它是被当成参数写进来的，不是「整句表达式
    # 连引号一起写」。此时剥引号会把嵌套调用暴露成裸标识符（文件大小("取环境(PATH)") →
    # 文件大小(取环境(PATH))，PATH 未定义 E301），故一律不动。
    模式 = r'(?<![(（,，])"([^"]*)"' if 定点化开关 else r'"([^"]*)"'
    return re.sub(模式, 替, 行)


def _加号拼接转连接(行s):
    """模型用「+」拼字符串（本语言没有 + 拼文本）→ 改成 连接()。"""
    出 = []
    for 行 in 行s:
        t = 行.strip()
        缩 = 行[:len(行) - len(t)]
        if "+" in t and '"' in t:
            m = re.match(r"^(定义\s+\S+\s+为\s+(?:(?:整数|浮点|文本|逻辑)\s+)?|设\s+\S+\s+为\s+|输出\s+)(.+)$", t)
            if m and not re.search(r"[<>!=]=?\s*$", m.group(2)):
                项 = _按顶层加号拆(m.group(2))
                if len(项) >= 2 and any('"' in x for x in 项):
                    acc = 项[0]
                    for x in 项[1:]:
                        acc = f"连接({acc}, {x})"
                    t = m.group(1) + acc
        出.append(缩 + t)
    return 出


def _连接折叠(行s):
    """内置「连接」只接受 2 个参数，模型写 3 个以上 → 左折叠成嵌套调用。"""
    def 折(t):
        out, i = [], 0
        while i < len(t):
            if t.startswith("连接", i) and i + 2 < len(t) and t[i + 2] in "(（":
                j, 深, 起, 参 = i + 3, 1, i + 3, []
                闭 = False
                while j < len(t):
                    c = t[j]
                    if c in "(（":
                        深 += 1
                    elif c in ")）":
                        深 -= 1
                        if 深 == 0:
                            参.append(t[起:j])
                            闭 = True
                            break
                    elif c in ",，" and 深 == 1:
                        参.append(t[起:j])
                        起 = j + 1
                    j += 1
                if 闭:
                    参 = [x.strip() for x in 参 if x.strip()]
                    if len(参) > 2:
                        acc = 参[0]
                        for x in 参[1:]:
                            acc = f"连接({acc}, {x})"
                        out.append(acc)
                        i = j + 1
                        continue
            out.append(t[i])
            i += 1
        return "".join(out)
    return [折(x) if "连接" in x else x for x in 行s]


def _删行内多余类型词(行s):
    """语句中间混入类型词（「设 整数 内容 为 …」「输出 整数 内容」「定义 X 为 整数 整数 0」）→ 去掉多余的类型词。"""
    T = r"(?:整数|浮点|文本|逻辑|字节|无符号)"
    出 = []
    for 行 in 行s:
        t = 行.strip()
        缩 = 行[:len(行) - len(t)]
        t = re.sub(r"^(设)\s+" + T + r"\s+(\S+)\s+为\s+", r"\1 \2 为 ", t)
        t = re.sub(r"^(输出)\s+" + T + r"\s+", r"\1 ", t)
        t = re.sub(r"^(定义\s+\S+\s+为\s+)(" + T + r")\s+" + T + r"\s+", r"\1\2 ", t)
        # 【类型词连写】模型常把无符号写成复合名「无符号整数 / 无符号整型」，ZHC 类型词只有
        # 「无符号」。不折叠的话 _补漏类型词 会把整串当成值，生成 定义 X 为 文本 "无符号整数 5"
        # 这种语义错的代码（题45 亏损根源）。只折叠到 无符号/指针 后紧跟基础类型词的情形。
        t = re.sub(r"^(定义\s+\S+\s+为\s+)(无符号|指针)\s*(?:整数|浮点|文本|逻辑|字节|整型)\s+",
                   r"\1\2 ", t)
        t = re.sub(r"^(返回)\s+" + T + r"\s+", r"\1 ", t)
        出.append(缩 + t)
    return 出


def _补漏类型词(行s):
    """「定义 X 为 \"abc\"」漏写类型词，编译器报「此处应为类型…」→ 按右值形状补一个类型词。"""
    出 = []
    类型表 = {"整数", "浮点", "文本", "逻辑", "字节", "无符号", "指针"}
    for 行 in 行s:
        t = 行.strip()
        缩 = 行[:len(行) - len(t)]
        m = re.match(r"^定义\s+(\S+)\s+为\s+(.+)$", t)
        if m:
            值 = m.group(2).strip()
            已有型 = re.match(r"^(" + "|".join(类型表) + r")(?=$|[\s(（\"''])", 值)
            if 定点化开关 and 已有型:
                # 【定点化·序 16/78】值开头已经是类型词，只是和后面的表达式粘连在一起
                # （前置规则把「整数 (系统节拍())」的空格吃掉了）。此时只需补回空格，
                # 绝不能再插第二个类型词（否则 为 整数 整数(系统节拍()) → E203）。
                型 = 已有型.group(1)
                余式 = 值[len(型):].lstrip()
                t = f"定义 {m.group(1)} 为 {型}" + (f" {余式}" if 余式 else "")
                出.append(缩 + t)
                continue
            首 = 值.split()[0]
            if 首 not in 类型表:
                if not 值.startswith('"') and (
                        re.search(r"[的，。：！？]", 值)
                        or (len(值) >= 6 and not re.fullmatch(r"[\w()\"'.+\-*/<>= \u4e00-\u9fff]*", 值))
                        or (len(值) >= 10 and "（" not in 值 and "(" not in 值)):
                    值 = '"' + 值.replace('"', '') + '"'
                    t = f"定义 {m.group(1)} 为 文本 {值}"
                else:
                    t = f"定义 {m.group(1)} 为 {_推类型(值)} {值}"
        出.append(缩 + t)
    return 出


def _设文本量取长度(行s):
    """整数变量被直接赋了文本类返回值（「设 字符数 为 读文件(路径)」）→ 包一层 文本长度()。"""
    整型名 = set()
    for 行 in 行s:
        m = re.match(r"^定义\s+(\S+)\s+为\s+整数", 行.strip())
        if m:
            整型名.add(m.group(1))
    出 = []
    for 行 in 行s:
        t = 行.strip()
        缩 = 行[:len(行) - len(t)]
        m = re.match(r"^设\s+(\S+)\s+为\s+(读文件|连接|输入|转文本)\s*\((.*)\)$", t)
        if m and m.group(1) in 整型名:
            t = f"设 {m.group(1)} 为 文本长度({m.group(2)}({m.group(3)}))"
        出.append(缩 + t)
    return 出


def _补定义名(行s):
    """「定义 文本 "abc"」这种把类型词当变量名、漏写名字的写法 → 自动补一个可用名字（并同步改掉后续引用）。"""
    命中 = []
    for i, 行 in enumerate(行s):
        m = re.match(r"^定义\s+(\S+)\s*(.*)$", 行.strip())
        if m and m.group(1) in _全部类型词:
            命中.append((i, m.group(1), 行))
    if not 命中:
        return 行s
    计数 = {}
    出 = list(行s)
    for i, 类, 原行 in 命中:
        计数[类] = 计数.get(类, 0) + 1
        名 = f"{类}值{计数[类]}"
        s = 原行.strip()
        缩 = 原行[:len(原行) - len(s)]
        余 = s[len("定义"):].strip()
        余 = 余[len(类):].strip()
        if 余.startswith("为"):
            余 = 余[1:].strip()
            if 余.startswith(类):
                余 = 余[len(类):].strip()
        if not 余:
            余 = '""' if 类 == "文本" else "0"
        出[i] = 缩 + f"定义 {名} 为 {类} {余}"
        # 后续行若把这个类型词当变量用，一并换成新名字
        形 = re.compile(rf"(?<![\w\u4e00-\u9fff]){re.escape(类)}(?![\w\u4e00-\u9fff])")
        for j in range(i + 1, len(出)):
            t = 出[j].strip()
            if t.startswith("定义 ") and t.split()[1:2] == [类]:
                continue
            if 形.search(出[j]):
                出[j] = 形.sub(名, 出[j])
    return 出


def _清非法释放(行s):
    """释放文本(...) 只允许用在「文本类型的变量」上。

    模型会写 释放文本("序")、释放文本("\\t")、释放文本(平方值)（整数变量），
    字面量不在堆上、整数不是文本指针，一释放就是 0xC0000374 堆损坏，运行直接崩。
    """
    类型 = {}
    for 行 in 行s:
        m = re.match(r"^定义\s+(\S+?)\s+为\s+(\S+)", 行.strip())
        if m:
            类型[m.group(1)] = m.group(2)
    出 = []
    for 行 in 行s:
        m = _白释放形.match(行.strip())
        if m:
            参 = m.group(1).strip()
            if 参[:1] in ('"', "'", "“", "”", "「", "『"):
                continue
            if 类型.get(参) not in ("文本", "字符串"):
                continue
        出.append(行)
    return 出


def _重复定义降级为设(行s):
    """同一变量被第二次「定义」→ 改写成「设」。

    模型常在循环体里把外部已定义过的变量再定义一遍，编译能过，但出块后变量悬空，
    实跑会 0xC0000005 崩溃。降级为赋值即可保住语义。
    """
    已 = set()
    出 = []
    for 行 in 行s:
        s = 行.strip()
        缩 = 行[:len(行) - len(s)]
        m = _定义名.match(s)
        if m and m.group(1) in 已:
            余 = s[m.end():].strip()
            首, _, 后 = 余.partition(" ")
            if 首 in _全部类型词 and 后.strip():
                值 = 后.strip()
            else:
                值 = 余
            if 值:
                出.append(缩 + f"设 {m.group(1)} 为 {值}")
                continue
        if m:
            已.add(m.group(1))
        出.append(行)
    return 出


_连接形 = re.compile(r"(?:连接|拼接)\s*\(")
_数字形 = re.compile(r"^-?\d+(?:\.\d+)?$")
_取值类 = re.compile(r"^(?:文本长度|取值长度|长度|大小)\s*\(")


def _切实参(串):
    """按顶层逗号切分实参，跳过字符串字面量与括号内部。"""
    出, 起, 深, i, n = [], 0, 0, 0, len(串)
    while i < n:
        c = 串[i]
        if c == '"':
            i += 1
            while i < n and 串[i] != '"':
                i += 1
        elif c in "([":
            深 += 1
        elif c in ")]":
            深 -= 1
        elif c == "," and 深 == 0:
            出.append(串[起:i])
            起 = i + 1
        i += 1
    出.append(串[起:])
    return 出


def _连接参数转文本(code):
    """连接/拼接 的实参若明显不是文本（数字、文本长度(...)、算术表达式、整数变量），套一层 转文本。

    直接把整数传给 连接 会让运行时按文本指针解引用，实跑必崩（0xC0000005）。
    """
    整数变量 = set(re.findall(
        r"定义\s+(\S+?)\s+为\s+(?:整数|浮点|数字|小数)\b", code))

    def 需包(参):
        t = 参.strip()
        if not t:
            return False
        if t.startswith('"') or t.startswith("转文本("):
            return False
        if _数字形.match(t) or _取值类.match(t):
            return True
        if re.match(r"^[^\s，。()]+$", t) and t in 整数变量:
            return True
        if not t.startswith('"') and re.search(r"[+\-*/%]", t):
            return True
        return False

    出现 = [(m.end() - 1) for m in _连接形.finditer(code)]
    for 左 in reversed(出现):
        深, j = 0, 左
        while j < len(code):
            c = code[j]
            if c == '"':
                j += 1
                while j < len(code) and code[j] != '"':
                    j += 1
            elif c == "(":
                深 += 1
            elif c == ")":
                深 -= 1
                if 深 == 0:
                    break
            j += 1
        if j >= len(code):
            continue
        实参 = _切实参(code[左 + 1:j])
        新 = ", ".join(
            f"转文本({a.strip()})" if 需包(a) else a.strip() for a in 实参)
        code = code[:左 + 1] + 新 + code[j:]
    return code


_块头形 = re.compile(r"^(当|循环|如果|函数)\s")


def _提块内定义出块(行s):
    """变量在块内「定义」、但块外还要用 → 把定义行提到块头之前。

    3b 常把累加器/文本变量定义在循环体内，出块即失效：编译器报「未定义的变量」，
    侥幸编过也是悬空指针（实跑 0xC0000005）。
    """
    深度, d = [], 0
    for 行 in 行s:
        t = 行.strip()
        if t == "结束" or _伪结束.match(t):
            d = max(0, d - 1)
            深度.append(d)
        elif _块头形.match(t):
            深度.append(d)
            d += 1
        else:
            深度.append(d)

    外定义 = {m.group(1) for 行, 深 in zip(行s, 深度) if 深 == 0
              for m in [_定义名.match(行.strip())] if m}
    出 = list(行s)
    for i in range(len(行s)):
        if 深度[i] == 0:
            continue
        m = _定义名.match(行s[i].strip())
        if not m:
            continue
        名 = m.group(1)
        if 名 in 外定义:
            continue
        尾 = "\n".join(x for j, x in enumerate(行s) if j > i)
        if not re.search(rf"(?<![\w]){re.escape(名)}(?![\w])", 尾):
            continue
        if not re.search(rf"(?<![\w]){re.escape(名)}(?![\w])",
                         "\n".join(x for j, x in enumerate(行s)
                                   if j > i and 深度[j] == 0)):
            continue
        # 找到本行所属块头，插到它前面
        头 = i
        while 头 >= 0 and not (_块头形.match(行s[头].strip())
                              and 深度[头] == 深度[i] - 1):
            头 -= 1
        if 头 < 0:
            continue
        if 行s[i] in 出:
            出.remove(行s[i])
        出.insert(出.index(行s[头]), 行s[i].strip())
        外定义.add(名)
    return 出


def _删空块(行s):
    """块头下一行就是「结束」（块内一条语句都没有）→ 整块删掉。

    模型在分段生成时容易写出「当 序 <= 5 则 / 结束」这种空循环，能编译通过但一运行就死循环。
    """
    出 = []
    i = 0
    while i < len(行s):
        s = 行s[i].strip()
        if _块头形.match(s) and i + 1 < len(行s) and 行s[i + 1].strip() == "结束":
            i += 2
            continue
        出.append(行s[i])
        i += 1
    return 出


_白释放形 = re.compile(r"^释放文本\s*\(\s*([^\s()]+)\s*\)$")


def _去白释放(行s):
    """释放文本(名) 之后还有语句用到该变量 → 这行释放是多余的（且会让后面读文件失败），去掉。"""
    出 = []
    for i, 行 in enumerate(行s):
        m = _白释放形.match(行.strip())
        if m:
            名 = re.escape(m.group(1))
            if re.search(rf"(?<![\w]){名}(?![\w])", "\n".join(行s[i + 1:])):
                continue
        出.append(行)
    return 出


def _去字面量释放(行s):
    """释放文本(X) 而 X 是用字符串字面量定义的 → 字面量不在堆上，释放会触发堆损坏崩溃，删掉这行。"""
    字面 = set()
    for 行 in 行s:
        m = re.match(r'^定义\s+(\S+?)\s+为\s+文本\s+"', 行.strip())
        if m:
            字面.add(m.group(1))
    if not 字面:
        return 行s
    出 = []
    for 行 in 行s:
        m = _白释放形.match(行.strip())
        if m and m.group(1) in 字面:
            continue
        出.append(行)
    return 出


_形如自增 = re.compile(
    r"^(?:\+\+|--)?\s*([\u4e00-\u9fffA-Za-z_][\u4e00-\u9fffA-Za-z0-9_]*)\s*(\+\+|--)$")
_形如复合赋值 = re.compile(
    r"^(?:设\s+)?([\u4e00-\u9fffA-Za-z_][\u4e00-\u9fffA-Za-z0-9_]*)\s*([+\-*/])=\s*(.+)$")
_裸与 = re.compile(r"&\s*(?=[\u4e00-\u9fffA-Za-z_])")
_禁用符号 = ("[", "]", "{", "}")


def _去行尾注释(行):
    """剥掉引号之外的 // 注释（字符串里的 http:// 不动）。"""
    在引号 = False
    i = 0
    while i < len(行):
        ch = 行[i]
        if ch == '"':
            在引号 = not 在引号
        elif not 在引号 and 行.startswith("//", i):
            return 行[:i].rstrip()
        i += 1
    return 行


def _清C语法(行):
    """把 ++/--、+= 这类 C 写法改成本语言的 设 X 为 X + 1，并去掉裸 & 取地址符。"""
    m = _形如自增.match(行)
    if m:
        名, 符 = m.group(1), m.group(2)
        return f"设 {名} 为 {名} {'+' if 符 == '++' else '-'} 1"
    m = _形如复合赋值.match(行)
    if m:
        名, 符, 右 = m.group(1), m.group(2), m.group(3).strip()
        return f"设 {名} 为 {名} {符} {右}"
    if '"' not in 行:
        行 = _裸与.sub("", 行)
    return 行


def _禁用构造(code):
    """返回命中的不可实现构造描述（引号外出现 [ ] { }）；没有命中返回空串。"""
    for i, 行 in enumerate(code.splitlines(), 1):
        s = 行.strip()
        if not s or s.startswith("#"):
            continue
        在引号 = False
        for ch in s:
            if ch == '"':
                在引号 = not 在引号
            elif not 在引号 and ch in _禁用符号:
                return f"第 {i} 行出现 `{ch}`（本语言没有数组、下标、花括号）"
    return ""


def _清非法字符(行):
    """模型输出里混进的替换符/零宽字符/全角空格会直接让词法报「无法识别的字符」，先剔掉。"""
    return re.sub(r"[\ufffd\u200b-\u200f\u2028\u2029\ufeff\u00a0]", "", 行).replace("　", " ")


_类型词 = ("整数", "文本", "浮点", "逻辑", "字符串", "字符", "布尔", "数字", "小数")


_已知类型 = ("整数", "文本", "浮点", "逻辑", "指针", "空", "字节", "字", "双字")


def _补定义类型(行):
    """`定义 内容 为 读文件(路径)` 漏了类型词，按函数返回值补上。"""
    m = re.match(r"^(定义)\s+(\S+?)\s+为\s+([\u4e00-\u9fffA-Za-z_][\u4e00-\u9fffA-Za-z0-9_]*)\s*(\(.*)$", 行)
    if not m:
        return 行
    名, 词, 余 = m.group(2), m.group(3), m.group(4)
    if 词 in _已知类型:
        return 行
    return f"定义 {名} 为 {_推断类型(词 + 余)} {词}{余}"


def _去定义多余类型词(行):
    """`定义 字符串 数字 为 整数 0` 这类把类型词写到名字前的，删掉多余类型词。"""
    m = re.match(r"^(定义)\s+(" + "|".join(_类型词) + r")\s+(\S+)\s+为\s+(.+)$", 行)
    if m and m.group(3) not in _类型词:
        return f"{m.group(1)} {m.group(3)} 为 {m.group(4)}"
    return 行


def _补循环变量(行s):
    """`循环 序 从 1 到 5`、`当 序 <= 5 则` 里用到的变量必须预定义，缺了就补一行 `定义 名 为 整数 0`。"""
    已定义 = set()
    结果 = []
    for 行 in 行s:
        s = 行.strip()
        m = re.match(r"定义\s+(\S+?)\s+为\s+", s)
        if m:
            已定义.add(m.group(1))
        m = re.match(r"循环\s+(\S+?)\s+从", s)
        名 = None
        if m and m.group(1) not in 已定义:
            名 = m.group(1)
        if 名 is None and re.match(r"^(?:当|如果|while|if)\s", s):
            # 条件里的裸变量名（后接比较符）没定义过 → 当整数补定义
            候选 = re.findall(r"^\s*(?:当|如果|while|if)\s+([\u4e00-\u9fffA-Za-z_][\w\u4e00-\u9fff]*)", s)
            if 候选 and 候选[0] not in 已定义 and 候选[0] not in _全部类型词:
                名 = 候选[0]
        if 名:
            缩进 = 行[:len(行) - len(s)]
            结果.append(f"{缩进}定义 {名} 为 整数 0")
            已定义.add(名)
        结果.append(行)
    return 结果


def _清幻觉名(行):
    """删掉模型凭空写的「内存错误/错误码/errno」等本语言不存在的名字，保留其余判断。"""
    for 名 in ("内存错误", "错误码", "错误信息"):
        行 = re.sub(rf"\s*(?:且|或)\s*{名}", "", 行)
        行 = 行.replace(名, "")
    行 = re.sub(r"\s*(?:且|或)\s*(?:errno|err)\b", "", 行)
    return re.sub(r"\b(?:errno|err)\b", "", 行)


def _英式关键字(行):
    """把 if / else / end / while + then 这类英文关键行改写成中文关键字；改不了原样返回。"""
    s = 行.strip()
    m = re.match(r"^(?:else\s*if|elseif|elif)\s+(.+)$", s, re.I)
    if m:
        条件 = _去尾then(m.group(1))
        return f"否则如果 {条件} 则" if 条件 else "否则"
    if re.match(r"^else\s*[:：]?$", s, re.I):
        return "否则"
    m = re.match(r"^if\s*(?:\(| )\s*(.+?)\s*\)?$", s, re.I)
    if m:
        条件 = _去尾then(m.group(1))
        return f"如果 {条件} 则" if 条件 else ""
    m = re.match(r"^while\s*(?:\(| )\s*(.+?)\s*\)?$", s, re.I)
    if m:
        条件 = _去尾then(m.group(1))
        return f"当 {条件} 则" if 条件 else ""
    if re.match(r"^end(?:\s*(?:if|while|for|loop|function|sub|结束|如果|当|循环|函数))*\s*[:：]?$", s, re.I):
        return "结束"
    if re.match(r"^(?:endloop|endif|endwhile|endfor|endfunction)\s*[:：]?$", s, re.I):
        return "结束"
    if re.match(r"^then\s*[:：]?$", s, re.I):
        return ""
    return 行


def _去尾then(条件):
    条件 = re.sub(r"\s*then\s*$", "", 条件.strip(), flags=re.I)
    return 条件.strip().rstrip(":：")


_类型名 = ("整数", "浮点", "文本", "逻辑")


def _变量清单(code):
    """从已有代码里抽出可直接使用的变量名与类型，供下一段提示沿用，避免模型另造变量名。"""
    名单 = []
    for 行 in code.splitlines():
        s = 行.strip()
        m = re.match(r"^定义\s+(\S+?)\s+为\s+(\S+)", s)
        if m:
            类型 = m.group(2).strip("\"“”'")
            标记 = f"（{类型}）" if 类型 in _类型名 else "（变量）"
            名单.append(m.group(1) + 标记)
            continue
        m = re.match(r"^循环\s+(\S+?)\s+从", s)
        if m:
            名单.append(m.group(1) + "（整数）")
    return 名单


def _去尾标点(行):
    """模型偶尔把中文句号/分号写在代码行尾，引号外的行尾标点直接去掉。"""
    s = 行.rstrip()
    for _ in range(4):
        if not s or s[-1] not in "。；，、":
            break
        if s.count('"') % 2 or s.count("“") != s.count("”"):
            break
        s = s[:-1].rstrip()
    return s


def _去中文标点(行):
    """引号外的中文句号/分号/顿号会让词法报「无法识别的字符」，一律换成空格。"""
    出 = []
    在引号 = False
    for ch in 行:
        if ch == '"':
            在引号 = not 在引号
            出.append(ch)
            continue
        if not 在引号 and ch == "，":
            出.append(",")
            continue
        if not 在引号 and ch in "。；、：":
            出.append(" ")
            continue
        出.append(ch)
    return "".join(出)


def _单参连接改输出(code):
    """模型常把只有一个参数的 连接(x) 当成打印用；改成 输出(x)。"""
    结果 = []
    i = 0
    while True:
        j = code.find("连接(", i)
        if j < 0:
            结果.append(code[i:])
            break
        k = j + 3
        深, 有逗号, 引号 = 1, False, False
        while k < len(code) and 深:
            c = code[k]
            if c == '"':
                引号 = not 引号
            elif not 引号:
                if c == "(":
                    深 += 1
                elif c == ")":
                    深 -= 1
                elif c in ",，" and 深 == 1:
                    有逗号 = True
            k += 1
        结果.append(code[i:j])
        结果.append("连接(" if 有逗号 else "输出(")
        i = j + 3
    return "".join(结果)


_符号位运算 = (("<<", " 左移 "), (">>", " 右移 "), ("&&", " 且 "), ("||", " 或 "),
             ("&", " 位与 "), ("|", " 位或 "), ("^", " 位异或 "), ("~", " 取反 "))


def _符号位运算修复(code, 报错):
    """模型退回 C 风格符号时，按报错把禁用符号换成本语言的中缀关键字。

    只动本语言明令禁用的 << >> & | ^ ~ && || 和前缀 !，双引号字面量内部一律不碰，
    替换只改形式不改语义，改不动的照旧交编译器回灌。
    """
    报错 = 报错 or ""
    if "[E004]" not in 报错 and "[E203]" not in 报错:
        return None
    改动 = 0
    新行 = []
    for 行 in code.splitlines():
        段 = []
        在串 = False
        i = 0
        while i < len(行):
            c = 行[i]
            if c == '"':
                在串 = not 在串
                段.append(c)
                i += 1
                continue
            if 在串:
                段.append(c)
                i += 1
                continue
            if c == "!" and not 行.startswith("!=", i):
                段.append(" 非 ")
                i += 1
                改动 += 1
                continue
            命中 = False
            for 符, 词 in _符号位运算:
                if 行.startswith(符, i):
                    段.append(词)
                    i += len(符)
                    改动 += 1
                    命中 = True
                    break
            if 命中:
                continue
            段.append(c)
            i += 1
        新行.append("".join(段))
    if not 改动:
        return None
    结果 = "\n".join(新行)
    if code.endswith("\n"):
        结果 += "\n"
    return 结果 if 结果 != code else None


def _左项(行, pos):
    """取 + 号左侧操作数，返回 (文本, 起始, 结束)。平衡括号，遇顶层逗号或左括号停。"""
    i = pos - 1
    while i >= 0 and 行[i] in " \t":
        i -= 1
    末 = i
    深 = 0
    while i >= 0:
        c = 行[i]
        if c == ")":
            深 += 1
        elif c == "(":
            if 深 == 0:
                break
            深 -= 1
        elif c in ",+" and 深 == 0:
            break
        i -= 1
    return 行[i + 1:末 + 1], i + 1, 末 + 1


def _右项(行, pos):
    """取 + 号右侧操作数，返回 (文本, 起始, 结束)。平衡括号，遇顶层逗号或右括号停。"""
    i = pos + 1
    while i < len(行) and 行[i] in " \t":
        i += 1
    起 = i
    深 = 0
    while i < len(行):
        c = 行[i]
        if c == "(":
            深 += 1
        elif c == ")":
            if 深 == 0:
                break
            深 -= 1
        elif c in ",+" and 深 == 0:
            break
        i += 1
    return 行[起:i], 起, i


def _项已文本(项):
    s = 项.strip()
    if not s:
        return False
    return '"' in s or s.startswith("转文本") or s.startswith("连接(")


def _机械文本拼接修复(code, 报错):
    """E311：文本参与 + 运算。输出行里带文本项的 + 改成逗号分隔，
    其他位置把 A + B 折叠成 连接(A, B)，非文本项套 转文本。
    两侧都是普通变量的 +（整数求和）一律不碰，只改形式不动语义。
    """
    if "[E311]" not in (报错 or ""):
        return None
    行s = code.splitlines()
    改动 = 0
    for i, 行 in enumerate(行s):
        原行 = 行
        是输出 = bool(re.match(r"^\s*输出\s", 行))
        for _ in range(10):
            位 = [k for k, c in enumerate(行) if c == "+"]
            改了 = False
            for k in reversed(位):
                左, 左起, 左止 = _左项(行, k)
                右, 右起, 右止 = _右项(行, k)
                if not (_项已文本(左) or _项已文本(右)):
                    continue
                if 是输出:
                    行 = 行[:k] + "," + 行[k + 1:]
                    改了 = True
                    break
                左s, 右s = 左.strip(), 右.strip()
                if not 左s or not 右s:
                    continue
                左包 = 左s if _项已文本(左s) else "转文本(%s)" % 左s
                右包 = 右s if _项已文本(右s) else "转文本(%s)" % 右s
                新 = "连接(%s, %s)" % (左包, 右包)
                行 = 行[:左起] + 新 + 行[右止:]
                改了 = True
                break
            if not 改了:
                break
        if 行 != 原行:
            行s[i] = 行
            改动 += 1
    if not 改动:
        return None
    结果 = "\n".join(行s)
    if code.endswith("\n"):
        结果 += "\n"
    return 结果 if 结果 != code else None


_循环头尾结束 = re.compile(r"^(\s*)((?:循环)\b.*?\b步\s+\S+)\s+结束\s*$")


def _机械多余结束修复(code, 报错):
    """循环头同一行行尾多写了 结束：循环会被当场关掉，后面缩进更深的语句
    反而落进外层，直接毁掉结构（常表现为 E206 多余结束或 E304 变量未修改）。
    只在后一行缩进更深时删掉那个行尾 结束，改不动的不碰。
    """
    报错 = 报错 or ""
    if "[E206]" not in 报错 and "[E304]" not in 报错:
        return None
    行s = code.splitlines()
    改动 = 0
    for i, 行 in enumerate(行s):
        m = _循环头尾结束.match(行)
        if not m:
            continue
        if i + 1 >= len(行s):
            continue
        下行 = 行s[i + 1]
        if not 下行.strip() or 下行.strip() == "结束":
            continue
        本缩 = len(m.group(1))
        下缩 = len(下行) - len(下行.lstrip())
        if 下缩 <= 本缩:
            continue
        行s[i] = 行[:m.start(2)] + m.group(2).rstrip() + " "
        行s[i] = 行s[i].rstrip()
        改动 += 1
    if not 改动:
        return None
    结果 = "\n".join(行s)
    if code.endswith("\n"):
        结果 += "\n"
    return 结果 if 结果 != code else None


_十六进制 = re.compile(r"\b0[xX]([0-9A-Fa-f]+)")
_中缀位取反 = re.compile(r"([A-Za-z_\u4e00-\u9fa5][\w\u4e00-\u9fa5]*)\s*位取反")


_类型词集 = ("整数", "浮点", "文本", "逻辑", "字节", "无符号", "指针", "表", "记录", "列表")


def _调换取反(m):
    """中缀 甲 位取反 调换成前缀 取反 甲；左邻是类型词时不调换，避免吃掉定义语句的类型。"""
    左 = m.group(1)
    if 左 in _类型词集:
        return 左 + " 取反"
    return "取反 " + 左


def _机械取反进制修复(code, 报错):
    """位取反 不是关键字：正确写法是前缀 取反 甲，模型常写成中缀 甲 位取反。
    这里把中缀形态整段调换成前缀，残留的 位取反 直接改 取反。
    0x 十六进制字面量本语言不支持，按十进制还原。只改形式不动语义。
    """
    报错 = 报错 or ""
    if not 报错:
        return None
    if not any(k in 报错 for k in ("[E202]", "[E302]", "[E004]", "[E203]", "[E214]")):
        return None
    改动 = 0
    行s = []
    for 行 in code.splitlines():
        片 = 行.split('"')
        for idx in range(0, len(片), 2):
            段 = 片[idx]
            if not 段:
                continue
            新 = _中缀位取反.sub(_调换取反, 段)
            新 = 新.replace("位取反", "取反")
            新 = _十六进制.sub(lambda m: str(int(m.group(1), 16)), 新)
            if 新 != 段:
                片[idx] = 新
                改动 += 1
        行s.append('"'.join(片))
    if not 改动:
        return None
    结果 = "\n".join(行s)
    if code.endswith("\n"):
        结果 += "\n"
    return 结果 if 结果 != code else None


def _机械当则修复(code, 报错):
    """模型把「当 … 则」写成「当 … 时」，编译器报 E204 期望「则」实际 '时'。
    只改行尾那个「时」，且条件体里不许再出现「时」，一次改全文同类行。"""
    if "[E204]" not in (报错 or "") or "应为「则」" not in 报错 or "'时'" not in 报错:
        return None
    行s = code.splitlines()
    改动 = 0
    for i, s in enumerate(行s):
        m = re.match(r"^(\s*)(.*?)(\s*)时\s*$", s)
        if not m:
            continue
        体 = m.group(2).strip()
        if not re.match(r"^(当|如果|否则如果|否则若)", 体):
            continue
        纯条件 = 体
        for 头 in ("否则如果", "否则若", "如果", "当"):
            if 纯条件.startswith(头):
                纯条件 = 纯条件[len(头):]
                break
        if "时" in 纯条件:
            continue          # 条件里另有「时」，不敢动
        行s[i] = f"{m.group(1)}{m.group(2)}{m.group(3)}则"
        改动 += 1
    if not 改动:
        return None
    return "\n".join(行s)


def _机械当步修复(code, 报错):
    """模型把 计数循环 的「步」写进 当 循环，编译器报 E204 期望「则」实际 '步'。

    只删该 当 行末尾的 步 <标识符>，保留条件本体；条件里另有「步」则不动，
    其余行与字符串字面量一律不碰。
    """
    报错 = 报错 or ""
    if "[E204]" not in 报错 or "应为「则」" not in 报错 or "'步'" not in 报错:
        return None
    改动 = 0
    新行 = []
    for 行 in code.splitlines():
        m = re.match(r"^(\s*)(当\s+.*?)\s+步\s+([^\s则]+)\s*则\s*$", 行)
        if m:
            条件 = m.group(2).strip()
            if not re.search(r"(^|\s)步(\s|$)", 条件):
                新行.append("%s%s 则" % (m.group(1), 条件))
                改动 += 1
                continue
        新行.append(行)
    if not 改动:
        return None
    结果 = "\n".join(新行)
    if code.endswith("\n"):
        结果 += "\n"
    return 结果 if 结果 != code else None


def _机械空格调用修复(code, 报错):
    """模型把内置写成空格调用形态（`睡眠 300`、`删除 文件`）时补回括号。

    只在报错明确点名「无法识别的语句起始 '某内置名'」时触发，只改该内置名开头的
    整行语句，双引号字面量内部不碰，其余语句不动。
    """
    报错 = 报错 or ""
    if "无法识别的语句起始" not in 报错:
        return None
    m = re.search(r"无法识别的语句起始 '([^']+)'", 报错)
    名 = (m.group(1) or "").strip() if m else ""
    if 名 not in ("睡眠", "弹窗", "输入", "输出", "写行", "写文件", "追加文件", "读文件",
                  "释放内存", "释放文本", "转文本", "连接", "文本长度", "文本相同",
                  "系统节拍", "进程编号", "参数个数", "取参数", "取环境", "取字符",
                  "切分段", "切分段数", "文件大小", "文件存在", "文件行数", "读文件行",
                  "申请内存", "地址转文本", "读字节", "读字", "读双字", "读四字"):
        return None
    改动 = 0
    新行 = []
    for 行 in code.splitlines():
        mm = re.match(r"^(\s*)%s\s+(?!\()(.+?)\s*$" % re.escape(名), 行)
        if mm:
            参 = re.sub(r"\s*(毫秒|秒钟|秒)\s*$", "", mm.group(2))
            新行.append("%s%s(%s)" % (mm.group(1), 名, 参))
            改动 += 1
        else:
            新行.append(行)
    if not 改动:
        return None
    结果 = "\n".join(新行)
    if code.endswith("\n"):
        结果 += "\n"
    return 结果 if 结果 != code else None


def _是交互件(code):
    """程序是否含阻塞式交互调用（弹窗 / 输入）。这类程序在无人值守实跑里必然超时，
    不是死循环，不能据此判崩溃。"""
    s = code or ""
    s = re.sub(r'"[^"]*"', '""', s)
    return bool(re.search(r"弹窗\s*\(", s) or re.search(r"输入\s*\(", s))


def _机械赋值等号修复(code, 报错):
    """模型用 C 风格 `变量 = 值` 赋值时，改成本语言的 `设 变量 为 值`。

    只在报错含 E202 / 无法识别的语句起始 时触发；只改行首是已 定义 过的变量、
    等号右侧非空的语句行；== != <= >= 一律不碰（负向断言卡住），字符串行不匹配。
    """
    报错 = 报错 or ""
    if "[E202]" not in 报错 and "无法识别的语句起始" not in 报错:
        return None
    已定义 = set(x.strip() for x in re.findall(r"定义\s+(\S+?)\s+为", code))
    if not 已定义:
        return None
    改动 = 0
    新行 = []
    for 行 in code.splitlines():
        m = re.match(r"^(\s*)([^\s=<>!+\-*/%()（），,\"']+)\s*(?<![<>=!])=(?!=)\s*(\S.*)$", 行)
        if m and m.group(2) in 已定义:
            新行.append("%s设 %s 为 %s" % (m.group(1), m.group(2), m.group(3).rstrip()))
            改动 += 1
        else:
            新行.append(行)
    if not 改动:
        return None
    结果 = "\n".join(新行)
    if code.endswith("\n"):
        结果 += "\n"
    return 结果 if 结果 != code else None


def _机械内存读参修复(code, 报错):
    """模型把 读字节/读字/读双字/读四字 当成三参出参形态时，拆成 设 变量 为 读X(块, 偏移)。

    只处理独立语句行的三参形态，且第三参是合法变量名（出参假设）；其余交回灌。
    """
    报错 = 报错 or ""
    if "[E303]" not in 报错:
        return None
    名们 = ("读字节", "读字", "读双字", "读四字")
    if not any("%s」需要" % n in 报错 for n in 名们):
        return None
    改动 = 0
    新行 = []
    for 行 in code.splitlines():
        m = re.match(r"^(\s*)(读字节|读字|读双字|读四字)\s*\(\s*([^,()]+?)\s*,\s*([^,()]+?)\s*,\s*([A-Za-z_\u4e00-\u9fff][\w\u4e00-\u9fff]*)\s*\)\s*$", 行)
        if m:
            新行.append("%s设 %s 为 %s(%s, %s)" % (m.group(1), m.group(5), m.group(2), m.group(3), m.group(4)))
            改动 += 1
        else:
            新行.append(行)
    if not 改动:
        return None
    结果 = "\n".join(新行)
    if code.endswith("\n"):
        结果 += "\n"
    return 结果 if 结果 != code else None


def _机械修复(code, log):
    """只做确定无害的修：变量定义写在首次使用之后 → 把定义行前移。修不了返回 None。"""
    报错 = log or ""
    取反进制 = _机械取反进制修复(code, 报错)
    if 取反进制 and 取反进制 != code:
        return 取反进制
    符号 = _符号位运算修复(code, 报错)
    if 符号 and 符号 != code:
        return 符号
    赋值 = _机械赋值等号修复(code, 报错)
    if 赋值 and 赋值 != code:
        return 赋值
    拼接 = _机械文本拼接修复(code, 报错)
    if 拼接 and 拼接 != code:
        return 拼接
    多余结束 = _机械多余结束修复(code, 报错)
    if 多余结束 and 多余结束 != code:
        return 多余结束
    当则 = _机械当则修复(code, 报错)
    if 当则 and 当则 != code:
        return 当则
    当步 = _机械当步修复(code, 报错)
    if 当步 and 当步 != code:
        return 当步
    内存读 = _机械内存读参修复(code, 报错)
    if 内存读 and 内存读 != code:
        return 内存读
    空格调用 = _机械空格调用修复(code, 报错)
    if 空格调用 and 空格调用 != code:
        return 空格调用
    夹心 = _机械定义夹心修复(code, 报错)
    if 夹心 and 夹心 != code:
        return 夹心
    设改定义 = _机械设改定义修复(code, 报错)
    if 设改定义 and 设改定义 != code:
        return 设改定义
    if "「连接」需要" in 报错:
        新 = _单参连接改输出(code)
        return 新 if 新 != code else None
    m = re.search(r"未定义的变量「(.+?)」", 报错)
    if not m:
        return None
    名 = m.group(1).strip()
    if not 名:
        return None
    行s = code.splitlines()
    定 = None
    for i, s in enumerate(行s):
        if re.match(rf"^\s*定义\s+{re.escape(名)}\s+为", s):
            定 = i
            break
    if 定 is None:
        return None
    首次 = None
    for i, s in enumerate(行s):
        if i == 定:
            continue
        if re.search(rf"(?<!\w){re.escape(名)}(?!\w)", s):
            首次 = i
            break
    if 首次 is None or 首次 > 定:
        return None
    定义行 = 行s.pop(定)
    行s.insert(首次, 定义行)
    return "\n".join(行s)


def _机械定义夹心修复(code, 报错):
    """E301 报「未定义的变量「X」」，而 X 只是夹在定义行两个类型词之间的噪声词时删掉它。

    真实形态（题 9）：`定义 小数值1 为 整数 小数 整数 20` —— 模型在值前重复类型词，
    中间那个词被编译器当成变量引用。归一为 `定义 小数值1 为 整数 20`。
    只删报错点名的那一个 token，其余行与字符串字面量内部一律不碰。
    """
    报错 = 报错 or ""
    if "[E301]" not in 报错:
        return None
    m = re.search(r"未定义的变量「(.+?)」", 报错)
    if not m:
        return None
    名 = m.group(1).strip()
    # 只排真类型词；_全部类型词 含 小数/数字/布尔 等模型别名，不能当守卫集合
    if not 名 or 名 in {"整数", "浮点", "文本", "逻辑", "字节", "无符号", "指针",
                       "表", "记录", "列表"}:
        return None
    T = r"(?:整数|浮点|文本|逻辑|字节|无符号|指针)"
    规则 = re.compile(r"^(\s*定义\s+\S+\s+为\s+)(" + T + r")\s+" + re.escape(名)
                    + r"\s+" + T + r"(\s+.+)$")
    新行 = []
    改动 = 0
    for 行 in code.splitlines():
        m2 = 规则.match(行)
        if m2:
            新行.append(m2.group(1) + m2.group(2) + m2.group(3))
            改动 += 1
        else:
            新行.append(行)
    if not 改动:
        return None
    结果 = "\n".join(新行)
    if code.endswith("\n"):
        结果 += "\n"
    return 结果 if 结果 != code else None


_文本返回内置 = ("读文件", "读文件行", "连接", "转文本", "地址转文本", "输入",
                "取字符", "切分段", "取环境", "取参数", "解JSON")
_整数返回内置 = ("文本长度", "文件大小", "申请内存", "系统节拍", "进程编号", "参数个数",
                "文件行数", "切分段数", "读字节", "读字", "读双字", "读四字", "释放内存")


def _等长屏蔽(行):
    """字符串字面量内部换成等长空格，供正则定位时保持列偏移不变。"""
    return re.sub(r'"[^"]*"', lambda m: '"' + " " * (len(m.group(0)) - 2) + '"', 行)


def _设值类型(值):
    """只对能确定的字面量/内置返回类型给答案，判不准返回 None（宁可不动，不猜）。"""
    v = (值 or "").strip()
    if not v:
        return None
    if v.startswith('"'):
        return "文本"
    if v in ("真", "假"):
        return "逻辑"
    if re.fullmatch(r"-?\d+", v):
        return "整数"
    if re.fullmatch(r"-?\d+\.\d+", v):
        return "浮点"
    for f in _文本返回内置:
        if v.startswith(f + "("):
            return "文本"
    for f in _整数返回内置:
        if v.startswith(f + "("):
            return "整数"
    return None


def _作用域表(行s):
    """每行标注所属作用域：0 = 顶层，>=1 = 第 N 个函数体。

    前端只有「函数」开新作用域；如果/当/循环/否则 不开，定义按函数级可见
    （ZHC-LANG-2.7 已把嵌套块内 定义 提升到函数体顶部）。所以同名的 定义
    写在函数体里，对顶层不构成声明 —— 题 98 就是这种。
    """
    栈, 表, 下一 = [], [], 1
    for 行 in 行s:
        t = 行.strip()
        当前 = 栈[-1][1] if 栈 else 0
        if re.match(r"^结束\s*$", t):
            表.append(当前)
            if 栈:
                栈.pop()
            continue
        if re.match(r"^函数\s", t):
            表.append(当前)
            栈.append(("函数", 下一))
            下一 += 1
            continue
        if re.match(r"^(如果|当|循环|遍历)\s", t):
            表.append(当前)
            栈.append(("块", 当前))
            continue
        表.append(当前)
    return 表


def _机械设改定义修复(code, 报错):
    """E301 报变量 X 未定义，X 在**报错所在作用域**内没有 定义、而首现是 `设 X 为 值` 时，
    把该行改成 `定义 X 为 类型 值`。

    真实形态（题 98）：函数体里 定义 过 甲值，顶层又直接 `设 甲值 为 36`。全文有 定义，
    但不在同一作用域，所以守卫必须按作用域判、不能按全文判。
    值类型推不准（如 `设 甲 为 甲 + 1`）一律不动，交回灌或 _补缺失定义。
    """
    报错 = 报错 or ""
    if "[E301]" not in 报错:
        return None
    m = re.search(r"未定义的变量「(.+?)」", 报错)
    if not m:
        return None
    名 = m.group(1).strip()
    if not 名 or not re.fullmatch(r"[A-Za-z_\u4e00-\u9fff][\w\u4e00-\u9fff]*", 名):
        return None
    e = re.escape(名)
    行s = code.splitlines()
    if not 行s:
        return None
    表 = _作用域表(行s)
    报错行 = None
    m2 = re.search(r"第\s*(\d+)\s*行", 报错)
    if m2:
        n = int(m2.group(1))
        if 1 <= n <= len(行s):
            报错行 = n - 1
    if 报错行 is None:
        for i, s in enumerate(行s):
            if re.search(r"(?<!\w)" + e + r"(?!\w)", _等长屏蔽(s)):
                报错行 = i
                break
    if 报错行 is None:
        return None
    域 = 表[报错行]
    # 该作用域内已有 定义 → 不是本修复的场景（交 定义前移 等）
    for i, s in enumerate(行s):
        if 表[i] == 域 and re.match(r"^\s*定义\s+" + e + r"\s+为", s):
            return None
    首现 = None
    for i, s in enumerate(行s):
        if 表[i] != 域:
            continue
        if re.search(r"(?<!\w)" + e + r"(?!\w)", _等长屏蔽(s)):
            首现 = i
            break
    if 首现 is None or 首现 > 报错行:
        return None
    行 = 行s[首现]
    屏蔽 = _等长屏蔽(行)
    m3 = re.match(r"^(\s*)设\s+" + e + r"\s+为\s+(\S.*)$", 屏蔽)
    if not m3:
        return None
    值 = 行[m3.start(2):].rstrip()
    类 = _设值类型(值)
    if not 类:
        return None
    行s[首现] = "%s定义 %s 为 %s %s" % (m3.group(1), 名, 类, 值)
    结果 = "\n".join(行s)
    if code.endswith("\n"):
        结果 += "\n"
    return 结果 if 结果 != code else None



def _补缺失定义(code, log):
    """报错说变量未定义、而全文确实没有定义行时，按用法推断类型补一行定义。推不出就不动。"""
    报错 = log or ""
    名们 = []
    for m in re.finditer(r"未定义的变量「(.+?)」", 报错):
        n = m.group(1).strip()
        if n and n not in 名们:
            名们.append(n)
    if not 名们:
        return code
    已定义 = set(x.strip() for x in re.findall(r"定义\s+(\S+?)\s+为", code))
    补 = []
    for 名 in 名们:
        if 名 in 已定义:
            continue
        e = re.escape(名)
        是循环 = re.search(rf"(循环\s+{e}\s*(从|＝|=)|当\s+{e}\s*(<=|<|>=|>))", code)
        是累加 = re.search(rf"设\s+{e}\s+为\s+{e}\s*[-+]", code)
        是文本 = (re.search(rf"(写行|写文件|追加文件)\s*\([^)]*?{e}", code)
                or re.search(rf"连接\s*\([^)]*?{e}", code)
                or re.search(rf"读文件\s*\([^)]*?\)\s*", code) and 名 in ("内容", "文本"))
        if 是循环:
            补.append(f"定义 {名} 为 整数 1")
        elif 是累加:
            补.append(f"定义 {名} 为 整数 0")
        elif 是文本:
            补.append(f'定义 {名} 为 文本 ""')
    if not 补:
        return code
    return "\n".join(补 + code.splitlines()) + "\n"


_关键字行 = ("定义", "如果", "否则", "当", "结束", "输出", "输入", "写", "读", "返回",
            "函数", "循环", "跳出", "继续", "跳出循环", "继续循环", "打印",
            "设", "为", "赋值", "加", "减", "乘", "除")


def _是裸说明(行):
    """整行是不含任何语法成分的中文句子（如「编译器应该不会再报错」），整行丢掉。"""
    s = 行.strip()
    if len(s) < 6 or any(c in s for c in '"“”()（）=：' ):
        return False
    if any(k in s for k in _关键字行):
        return False
    return bool(re.search(r"[\u4e00-\u9fa5]", s))


def _缺输出(需求, 代码):
    """需求里明确要打印/输出结论，但代码里一个 输出 都没有，说明结果没落地。"""
    if not any(k in 需求 for k in ("打印", "输出", "显示")):
        return False
    return "输出(" not in 代码


def _机械补输出(代码):
    """模型死活不肯写 输出(...) 时，按已有变量机械补一行，不再让它猜。"""
    if "输出(" in 代码:
        return 代码
    文本变量 = re.findall(r"^定义\s+([^\s学,，]+)\s+为\s+文本\b", 代码, re.M)
    整数变量 = re.findall(r"^定义\s+([^\s学,，]+)\s+为\s+整数\b", 代码, re.M)
    已释放 = set(re.findall(r"^释放文本\s*\(\s*([^)]+?)\s*\)", 代码, re.M))
    文本变量 = [v for v in 文本变量 if v not in 已释放]
    候选 = None
    for 关键词 in ("结果", "字符数", "长度", "汇总", "统计", "内容", "文本"):
        for v in 文本变量:
            if 关键词 in v:
                候选 = v
                break
        if 候选:
            break
    if 候选 is None and 文本变量:
        候选 = 文本变量[-1]
    if 候选 is not None:
        补 = "输出 " + 候选
    elif 整数变量:
        补 = "输出 " + 整数变量[-1]
    else:
        补 = '输出 "完成"'
    return 代码.rstrip("\n") + "\n" + 补 + "\n"


_英式函数名 = {
    "read_file": "读文件", "write_file": "写文件", "append_file": "追加文件",
    "write_line": "写行", "writeline": "写行", "file_size": "文件大小",
    "file_exists": "文件存在", "print": "输出", "print_line": "输出",
    "len": "文本长度", "strlen": "文本长度", "length": "文本长度",
    "text_length": "文本长度", "concat": "连接", "to_text": "转文本",
    "free_text": "释放文本", "read_line": "读行",
    "trans_text": "转文本", "totext": "转文本", "int_to_text": "转文本",
    "to_string": "转文本", "tostring": "转文本", "str": "转文本",
    "textlen": "文本长度", "size": "文件大小", "filesize": "文件大小",
    "exists": "文件存在", "read": "读文件", "readfile": "读文件",
    "write": "写文件", "writefile": "写文件", "append": "追加文件",
    "println": "输出", "echo": "输出", "msgbox": "弹窗",
    "messagebox": "弹窗", "concat_text": "连接", "join": "连接",
    "free": "释放文本", "malloc": "申请内存", "alloc": "申请内存",
}


def _平方立方降级(行):
    """把模型自造的 平方(x)/立方(x) 展开成乘法表达式（本语言没有这两个内置函数）。

    只认这两个白名单名，其余未知函数照旧留给编译器报错回灌，避免静默改错语义。
    """
    if re.search(r"(^|\s)函数\s", 行):  # 用户自定义函数声明行不碰
        return 行
    行 = re.sub(r"平方\s*[(（]\s*([^()（）]+?)\s*[)）]", r"(\1 * \1)", 行)
    行 = re.sub(r"立方\s*[(（]\s*([^()（）]+?)\s*[)）]", r"(\1 * \1 * \1)", 行)
    return 行


def _英式函数名归正(行):
    """把 read_file( / print( 这类英文函数名换成中文内置名。"""
    def 换(m):
        名 = m.group(1)
        return _英式函数名.get(名.lower(), 名) + m.group(2)
    return re.sub(r"([A-Za-z_][A-Za-z0-9_]*)\s*(\()", 换, 行)


def _函数归名(行):
    """模型常把内置函数写成近义名（长度/字符串长度），统一归到手册里的真名。"""
    行 = re.sub(r"字符串相同\s*\(", "文本相同(", 行)
    行 = re.sub(r"(?:字符串|文本)比较\s*\(", "文本相同(", 行)
    行 = re.sub(r"(?:字符串|文本)连接\s*\(", "连接(", 行)
    行 = re.sub(r"(?:字符串|文本)?长度\s*\(", "文本长度(", 行)
    行 = re.sub(r"文本大小\s*\(", "文本长度(", 行)
    行 = re.sub(r"(?<!文件)大小\s*\(", "文件大小(", 行)
    行 = re.sub(r"(?:字符串|文本)?(?:转|到)文本\s*\(", "转文本(", 行)
    return 行


_嵌套写 = re.compile(
    r"^写文件\(\s*([^,]+?)\s*,\s*(写行|追加文件)\((.*)\)\s*\)$")


def _拆嵌套写(行):
    """把 写文件(路径, 写行(路径, 内容)) 这种把 void 调用当表达式的写法拆掉，只留内层写行。"""
    m = _嵌套写.match(行.strip())
    if not m:
        return 行
    return f"{m.group(2)}({m.group(3)})"


_文件调用首参 = re.compile(
    r"(?:" + "|".join(("读文件", "写文件", "追加文件", "写行", "文件存在", "文件大小"))
    + r")\s*\(\s*([\u4e00-\u9fffA-Za-z_][\u4e00-\u9fffA-Za-z0-9_]*)\s*[,)]")


def _补未定义路径(code, 已定义):
    """文件函数首参用了从未定义过的裸变量名时，在文件开头补一行文本定义兜底。"""
    全定义 = set(已定义) | set(re.findall(r"^定义\s+(\S+?)\s+为\s+", code, re.M))
    缺 = []
    for 行 in code.splitlines():
        if 行.strip().startswith("#"):
            continue
        for m in _文件调用首参.finditer(行):
            名 = m.group(1)
            if 名 not in 全定义 and 名 not in 缺:
                缺.append(名)
    if not 缺:
        return code
    头部 = "\n".join(f'定义 {名} 为 文本 "结果.txt"' for 名 in 缺)
    return 头部 + "\n" + code


_文件函数 = ("读文件", "写文件", "追加文件", "写行", "文件存在", "文件大小")
_裸路径 = re.compile(
    r"(" + "|".join(_文件函数) + r")\s*\(\s*"
    r"([A-Za-z0-9_\u4e00-\u9fff.\-]+\.(?:txt|zc|log|csv|json|md|dat|bin))\s*([,)])")
_已文本 = ("\"", "“", "连接(", "转文本(", "读文件(", "输入(", "取环境(", "取参数(", "地址转文本(")


def _路径加引号(行):
    """写行(智能测试.txt, ...) 这类漏引号的裸文件名补成 写行("智能测试.txt", ...)。"""
    return _裸路径.sub(lambda m: f'{m.group(1)}("{m.group(2)}"{m.group(3)}', 行)


def _文本化(参数):
    """把实参统一成文本表达式：已是文本的保持原样，数字/变量/逻辑包 转文本()。"""
    if 参数.startswith(_已文本):
        return 参数
    return f"转文本({参数})"


def _括号平衡(行):
    """忽略字符串字面量后判断圆括号是否配平；配不平的行必是残缺代码，直接丢弃。"""
    深 = 0
    在串 = False
    i = 0
    while i < len(行):
        ch = 行[i]
        if ch == "\\" and 在串:
            i += 2
            continue
        if ch == '"':
            在串 = not 在串
        elif not 在串:
            if ch == "(":
                深 += 1
            elif ch == ")":
                深 -= 1
                if 深 < 0:
                    return False
        i += 1
    return 深 == 0


_定义目标 = re.compile(r"^(?:定义|设)\s+(\S+?)\s+为\s+")
_粘连为 = re.compile(r"^(定义|设)\s+(\S+?)为\s+(?=\S)")


def _修粘连(行):
    """「定义 文件路径为 文本 "x"」——变量名和「为」粘在一起，补空格。"""
    return _粘连为.sub(lambda m: f"{m.group(1)} {m.group(2)} 为 ", 行)


def _代码段替换(code, 旧, 新):
    """只在字符串字面量之外做标识符替换，避免改坏输出文本。"""
    parts = re.split(r'("[^"]*")', code)
    for i in range(0, len(parts), 2):
        parts[i] = re.sub(
            rf"(?<![一-龥A-Za-z0-9_]){re.escape(旧)}(?![一-龥A-Za-z0-9_])(?!\s*\()", 新, parts[i])
    return "".join(parts)


_编造名映射 = (
    ("取命令行参数", "取参数"),
    ("取命令行", "取参数"),
    ("命令行参数", "取参数"),
    ("参数数量", "参数个数"),
    ("字符串长度", "文本长度"),
    ("文本字符数", "文本长度"),
    ("字符数", "文本长度"),
    ("文件追加", "追加文件"),
)


def _调用位替换(code, 旧, 新):
    """只把「旧(」这种调用位置改成「新(」，字符串字面量内的同名文本不动。"""
    parts = re.split(r'("[^"]*")', code)
    for i in range(0, len(parts), 2):
        parts[i] = re.sub(rf"(?<![一-龥A-Za-z0-9_]){re.escape(旧)}(?=\s*\()", 新, parts[i])
    return "".join(parts)


def _修编造内置名(code):
    """模型常自造近义函数名（参数数量／取命令行／字符数）。映射到真实内置名，参数个数一致才动手。

    只改调用位、且该名没有被自己定义过，不会把用户函数或文本改坏。
    """
    for 旧, 新 in _编造名映射:
        if 旧 in ZHC.BUILTINS or 新 not in ZHC.BUILTINS:
            continue
        if re.search(rf"^\s*(定义|函数)\s+{re.escape(旧)}(?![一-龥A-Za-z0-9_])", code, re.M):
            continue
        code = _调用位替换(code, 旧, 新)
    return code


def _全局避让内置名(code):
    """撞内置函数名的定义/设 整篇改名；裸用的零参内置名补括号调用。

    两类都是编译器必然拒绝或必然未定义的形态，修了只会更好，不会让可编译程序变坏。
    必须在 _删非法定义行 之前跑：否则非法定义行被删后，表达式里残留内置名，
    会把 E011 变成更难修的 E204/E303。
    """
    别名 = {}
    for 名 in list(ZHC.BUILTINS.keys()):
        if not re.search(rf"(?<![一-龥A-Za-z0-9_])(?:定义|设)\s+{re.escape(名)}\s+为", code):
            continue
        新 = 名 + "值"
        while 新 in ZHC.BUILTINS:
            新 += "值"
        别名[名] = 新
    for 旧, 新 in 别名.items():
        code = _代码段替换(code, 旧, 新)
    for 名 in ("参数个数", "进程编号", "系统节拍", "桥可用"):
        if 名 in 别名:
            continue
        行s = []
        for 行 in code.splitlines():
            if re.search(rf"(?<![一-龥A-Za-z0-9_]){名}(?!\s*\()", 行) and "定义 " + 名 not in 行:
                行 = re.sub(rf"(?<![一-龥A-Za-z0-9_]){名}(?![一-龥A-Za-z0-9_])(?!\s*\()", 名 + "()", 行)
            行s.append(行)
        code = "\n".join(行s)
    return code


def _避让内置名(行, 别名):
    """模型常把变量直接命名成内置函数名（如「定义 文件大小 为 整数 0」），该名非法，统一改名为 X值。"""
    m = _定义目标.match(行)
    if not m:
        return 行
    名 = m.group(1)
    if 名 not in ZHC.BUILTINS:
        return 行
    新 = 名 + "值"
    while 新 in ZHC.BUILTINS:
        新 += "值"
    别名[名] = 新
    return 行.replace(名, 新, 1)


def _套用别名(行, 别名):
    for 旧, 新 in 别名.items():
        行 = re.sub(
            rf"(?<![一-龥A-Za-z0-9_]){re.escape(旧)}(?![一-龥A-Za-z0-9_])(?!\s*\()", 新, 行)
    return 行

def _折叠多参(行, 名, 首参保留=False, 文本化=False):
    """把 写行(路径, a, b, c) 这类多参数调用折叠成 写行(路径, 连接(a, 连接(b, c)))。"""
    pos = 0
    头长 = len(名) + 1
    while True:
        起 = 行.find(名 + "(", pos)
        if 起 < 0:
            return 行
        深 = 0
        逗号 = []
        尾 = -1
        for i in range(起 + 头长, len(行)):
            ch = 行[i]
            if ch == "(":
                深 += 1
            elif ch == ")":
                if 深 == 0:
                    尾 = i
                    break
                深 -= 1
            elif 深 == 0 and ch in ",，":
                逗号.append(i)
        if 尾 < 0:
            return 行
        参数 = []
        上 = 起 + 头长
        for c in 逗号:
            参数.append(行[上:c].strip())
            上 = c + 1
        参数.append(行[上:尾].strip())
        需要的多余数 = 3 if 首参保留 else 2
        if len(参数) < 需要的多余数:
            pos = 尾 + 1
            continue
        if 首参保留:
            其余 = 参数[1:]
            折叠 = _文本化(其余[0]) if 文本化 else 其余[0]
            for p in 其余[1:]:
                折叠 = f"连接({折叠}, {_文本化(p) if 文本化 else p})"
            新 = f"{名}({参数[0]}, {折叠})"
        else:
            折叠 = _文本化(参数[0]) if 文本化 else 参数[0]
            for p in 参数[1:]:
                折叠 = f"连接({折叠}, {_文本化(p) if 文本化 else p})"
            新 = f"{名}({折叠})"
        行 = 行[:起] + 新 + 行[尾 + 1:]
        pos = 起 + len(新)


def _折叠连接(行):
    """把 连接(a, b, c) 这类多参数写法折叠成 连接(连接(a, b), c)。语言本身只接受两个参数。"""
    pos = 0
    while True:
        起 = 行.find("连接(", pos)
        if 起 < 0:
            return 行
        深 = 0
        逗号 = []
        尾 = -1
        for i in range(起 + 3, len(行)):
            ch = 行[i]
            if ch == "(":
                深 += 1
            elif ch == ")":
                if 深 == 0:
                    尾 = i
                    break
                深 -= 1
            elif 深 == 0 and ch in ",，":
                逗号.append(i)
        if 尾 < 0:
            return 行
        if not 逗号:
            pos = 尾 + 1
            continue
        参数 = []
        上 = 起 + 3
        for c in 逗号:
            参数.append(行[上:c].strip())
            上 = c + 1
        参数.append(行[上:尾].strip())
        折叠 = 参数[0]
        for p in 参数[1:]:
            折叠 = f"连接({折叠}, {p})"
        行 = 行[:起] + 折叠 + 行[尾 + 1:]
        pos = 起 + len(折叠)


def _推断类型(表达式):
    if "申请内存(" in 表达式:
        return "指针"
    if '"' in 表达式 or "“" in 表达式:
        return "文本"
    for f in ("连接(", "读文件(", "输入(", "取环境(", "转文本(", "地址转文本(", "取参数("):
        if f in 表达式:
            return "文本"
    for f in ("文本相同(", "文件存在("):
        if f in 表达式:
            return "逻辑"
    for w in ("真", "假", "且", "或", "非 "):
        if w in 表达式:
            return "逻辑"
    return "整数"


def _解析阶段(text, 上限=5):
    """从模型输出里解析编号阶段清单。解析不可靠时返回空列表，由调用方退回单段生成。"""
    阶段 = []
    for 行 in (text or "").splitlines():
        s = 行.strip().lstrip("-*·• ").strip()
        m = re.match(r"^[（(]?\s*(\d+)\s*[.、)）:：]\s*(.+)$", s)
        if not m:
            continue
        内容 = m.group(2).strip(" 。.；;：:")
        内容 = re.sub(
            r"^(阶段\s*[一二三四五六七八九十\d]*|第\s*[一二三四五六七八九十\d]+\s*步|"
            r"[一二三四五六七八九十]\s*[、.．)）:：])\s*[:：、.．]?\s*", "", 内容)
        if not (3 <= len(内容) <= 40):
            continue
        if any(内容 == 旧 for 旧 in 阶段):
            continue
        阶段.append(内容)
    if len(阶段) < 2:
        return []
    return 阶段[:上限]


_空转阶段词 = ("关闭文件", "打开文件", "释放文件", "导入", "引入库", "异常处理",
              "错误处理", "释放资源", "结束程序", "退出程序", "初始化环境")


def _滤空转阶段(阶段):
    """模型爱拆出「关闭文件」「导入库」这类本语言根本没有的动作，直接剔除。"""
    留下 = [s for s in 阶段 if not any(k in s for k in _空转阶段词)]
    return 留下 if len(留下) >= 2 else 阶段


def _疑似退化(code):
    """识别小模型常见的复读式自嵌套（同一行几十次 连接(）或超长单行，这类输出不可能跑通。"""
    for line in code.splitlines():
        if len(line) > 900 or line.count("连接(") > 40:
            return True
    return False


def _去多余结束(code):
    """按块栈扫描，删掉没有对应块头的多余「结束」行。"""
    块头 = ("如果", "当", "循环", "否则如果", "函数", "定义函数", "重复", "遍历")
    层 = 0
    出 = []
    for l in code.splitlines():
        s = l.strip()
        if s.startswith("结束"):
            if 层 > 0:
                层 -= 1
                出.append(l)
            continue
        if s.startswith(块头):
            层 += 1
        出.append(l)
    return "\n".join(出).rstrip() + "\n" if 出 else code


def _收口清理(代码):
    """分段拼接完再整体跑一遍确定性清理：跨段才暴露的重复定义、非法释放、空块、多写结束等一次修掉。"""
    try:
        净 = 语法预处理(清洗代码(代码))
    except Exception:
        return 代码
    return 净 if 净.strip() else 代码


def _跨段常量漂移(基底, 代码):
    """查本段是否把前文定过的文本常量改成了别的字面量（分段拼接最典型的语义坑）。

    实测 3b 写第 3 段「读回文件统计」时，会把上一段用的 路径="统计.txt" 又重设成
    "结果.txt"，编译照过、运行却去读一个不相干的旧文件。只认文本字面量赋值，
    查不到或改了非字面量一律不判，避免误伤。
    """
    前文 = {}
    for 行 in 基底.splitlines():
        m = (re.match(r'\s*(?:定义\s+)?([^\s，,]+)\s+为\s+文本\s*"([^"]*)"', 行)
             or re.match(r'\s*设\s+([^\s，,]+)\s+为\s*"([^"]*)"', 行))
        if m:
            前文[m.group(1)] = m.group(2)
    if not 前文:
        return None
    基线行 = set(l.strip() for l in 基底.splitlines())
    for 行 in 代码.splitlines():
        if 行.strip() in 基线行:
            continue
        m = re.match(r'\s*设\s+([^\s，,]+)\s+为\s*"([^"]*)"\s*$', 行)
        if m and m.group(1) in 前文 and 前文[m.group(1)] != m.group(2):
            return (m.group(1), 前文[m.group(1)], m.group(2))
    return None


def _拼接增量(基底, 片段):
    """增量模式：把本阶段新增片段接到基线之后，剔除与基线重复的普通行。"""
    基线行 = 基底.rstrip().splitlines()
    已有 = set(l.strip() for l in 基线行 if l.strip())
    新行 = []
    for l in 片段.splitlines():
        s = l.strip()
        if not s:
            continue
        if s in 已有 and not s.startswith(("结束", "否则", "如果", "循环", "当")):
            continue
        新行.append(l)
    return "\n".join(基线行 + 新行) + "\n"


# 采样种子：None = 沿用 Ollama 默认（每次随机）；设置为整数则整条链路可复现。
# 门禁/消融实验必须固定种子，否则同 prompt 两次跑结果不同，A/B 差值无法与噪声区分。
采样种子 = None


def call_ollama(prompt, model, endpoint, temperature=0.2, num_predict=1200):
    _opts = {"temperature": temperature, "num_predict": num_predict,
             "repeat_penalty": 1.15, "repeat_last_n": 256}
    if 采样种子 is not None:
        _opts["seed"] = int(采样种子)
    payload = json.dumps({
        "model": model,
        "prompt": prompt,
        "stream": False,
        "options": _opts,
    }).encode("utf-8")
    req = urllib.request.Request(
        endpoint.rstrip("/") + "/api/generate",
        data=payload,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=600) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return data.get("response", "")


def _杀进程树(pid):
    """按进程树强制结束，避免超时的生成程序变成孤儿进程继续运行。"""
    if os.name == "nt":
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(pid)], capture_output=True)
    else:
        try:
            os.kill(pid, 9)
        except OSError:
            pass


def 编译源码(src_path, run=False, 运行限时=20):
    """调用 zhc.py 编译（可选运行），返回 (返回码, 合并输出)。

    输出写临时文件而不是管道：死循环程序会长期持有管道写端，父进程被超时终止后
    子进程会变成孤儿继续写盘（实测可持续数 MB）。改为落盘 + 超时按进程树强杀。
    """
    args = [sys.executable, "-X", "utf8", ZHC_PY, src_path]
    if run:
        args += ["--run", "--运行限时", str(运行限时)]
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    旗 = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    总限时 = 运行限时 + 90 if run else 120
    with tempfile.TemporaryFile(mode="w+b") as 输出档:
        p = subprocess.Popen(args, stdout=输出档, stderr=subprocess.STDOUT,
                             stdin=subprocess.DEVNULL, env=env, creationflags=旗)
        try:
            p.wait(timeout=总限时)
        except subprocess.TimeoutExpired:
            _杀进程树(p.pid)
            try:
                p.wait(timeout=5)
            except subprocess.TimeoutExpired:
                pass
            输出档.seek(0)
            已有 = 输出档.read().decode("utf-8", "replace")
            return 1, 已有 + f"\n[超时] 编译/运行超过 {总限时} 秒未结束，已按进程树强制终止"
        输出档.seek(0)
        return p.returncode, 输出档.read().decode("utf-8", "replace")


# ---------------------------------------------------------------- 双路择码
# 第 2 级增益实测暴露的净损全部来自「语法预处理」对本来合规的代码越界改写：
# 模型写对了，预处理把它改错。这里改成编译驱动的双路择码——先按单次基线同尺
# 的原样版（只做清洗代码）编译，能过就绝不改写；过不了才退回预处理版。
# 这样智能体的通过集合必然包含单次基线，净损从结构上消除，而非逐条打补丁。
#
# 【1.2 门禁判定后回退】同起点消融（seed 42，两臂各 100 条）实测：
#   关臂 40/100、开臂 40/100，开 − 关 = 0.0pp；纯产物口径下开臂 48 反而少于关臂 49。
#   机制侧也印证：开臂「原样优先」命中仅 1/100，该分支几乎不触发。
#   结论：双路择码对端到端增益无贡献，按无效改动回退默认关闭。
#   函数与 _试编译 保留（可用于单点诊断，如 --择码 开 的对照臂），默认行为回到 1.0。
择码开关 = False


def _试编译(code):
    """把候选源码写到临时文件编译一次，返回能否编译通过（不占保存序号、不落产物）。"""
    if not code.strip():
        return False
    档 = tempfile.NamedTemporaryFile("w", suffix=".zc", delete=False,
                                    encoding="utf-8", dir=tempfile.gettempdir())
    try:
        with 档 as f:
            f.write(code if code.endswith("\n") else code + "\n")
        rc, _log = 编译源码(档.name)
        return rc == 0
    except OSError:
        return False
    finally:
        try:
            os.unlink(档.name)
        except OSError:
            pass


def 择码(raw, 原样优先=None, 记录=None):
    """返回 (要用的源码, 说明)。原样版能编译就优先用原样版，否则用预处理版。

    原样版与单次不自愈基线用的是同一条清洗链路（清洗代码），因此「原样版能过」
    等价于「基线能过」；此处优先采用即保证智能体不再把基线本来能过的样本改坏。
    """
    原样 = 清洗代码(raw)
    修剪 = 语法预处理(原样)
    开 = 择码开关 if 原样优先 is None else bool(原样优先)
    if 开 and 原样.strip() and 原样 != 修剪 and _试编译(原样):
        说明 = "原样优先：预处理会越界改写已合规代码，本轮采用原样版"
        if 记录 is not None:
            记录.append({"择码": "原样", "行数": len(原样.splitlines())})
        return 原样, 说明
    if 记录 is not None:
        记录.append({"择码": "预处理", "行数": len(修剪.splitlines())})
    return 修剪, ""


# ---------------------------------------------------------------- 智能体主体

def _账实例名(model):
    """一个模型一本账：3B 和 7B 的脾气不该混在一本账里。"""
    名 = re.sub(r"[^0-9A-Za-z\u4e00-\u9fa5]+", "_", str(model or "默认")).strip("_")
    return (名 or "默认")[:40]


class 智能体:
    """持有对话上下文与当前源码的交互式智能体。"""

    def __init__(self, model="qwen2.5:3b", endpoint="http://127.0.0.1:11434",
                 rounds=3, run_after=False, src_path=None, 分段优先=False, 分段上限=5, 段轮=None,
                 自愈=True, 轮账=None, 高质=False, 高质解释器=None):
        self.模型链 = [m.strip() for m in str(model or "").split(",") if m.strip()] or ["qwen2.5:3b"]
        self.model = self.模型链[0]
        self.endpoint = endpoint
        # 高质模式：绕开 ollama，走 transformers 三级分层级联（慢约 6 倍、通过率最高）
        self.高质 = bool(高质)
        self.高质解释器 = (高质解释器 or os.environ.get("ZHC_高质解释器")
                           or r"D:\DevEnv\venv-train\Scripts\python.exe")
        self._高质服务 = None
        if self.高质:
            import atexit
            atexit.register(self._关高质)
        # rounds 从"写死跑几轮"降级为"预算上限"：真给几轮由决策器按账上实测定，
        # 但任何情况都不超过这个预算，用户说 3 就是最多 3。
        self.预算轮 = max(1, rounds)
        self.段预算 = max(1, 段轮 if 段轮 else max(3, self.预算轮))
        self.自愈 = bool(自愈)
        self.账路 = (os.path.abspath(轮账) if 轮账
                     else 轮账路径(记录目录, _账实例名(model)))
        self.已分段 = False
        # 一趟需求的累计消耗：中间阶段只往这里加，等整趟有结论才落一笔账
        self._本趟轮 = 0
        self._本趟连败 = 0
        self._本趟通过 = False
        self._趟落 = False        # 本趟是否已结过账，防外层重复落笔
        if self.自愈:
            self.轮账, self.轮账说明 = 读轮账(self.账路, self.预算轮)
        else:
            self.轮账 = 轮账默认(_账实例名(model), self.预算轮)
            self.轮账说明 = "自愈已关：按写死 %d 轮跑，不读账" % self.预算轮
        self.封顶轮 = float(self.轮账.get("封顶轮") or 封顶初值)
        self.run_after = run_after
        self.分段优先 = False if self.高质 else 分段优先   # 高质旁路走整体生成，与分段互斥
        self.分段上限 = max(2, 分段上限)
        self.历史 = []            # [{"角色": "用户"/"智能体", "内容": str}]
        self.当前代码 = ""
        self.当前文件 = None
        self.轮次 = 0
        self.最近错误 = ""
        self.分段成果 = ""    # 分段流程留下的最后一个可编译成果，用于失败兜底
        os.makedirs(记录目录, exist_ok=True)
        self.会话文件 = os.path.join(
            记录目录, time.strftime("会话_%Y%m%d_%H%M%S.jsonl"))
        if src_path:
            self.载入(src_path)

    # ---------------- 生成后端：ollama 默认 / transformers 高质旁路 ----------------

    def _高质起服务(self):
        """懒启动 transformers 分层推理常驻子进程：一次加载模型，之后逐题复用。"""
        if self._高质服务 and self._高质服务.poll() is None:
            return self._高质服务
        服务脚本 = os.path.join(BASE, "高质推理服务_1.0.py")
        if not os.path.isfile(服务脚本):
            raise RuntimeError("缺少高质推理服务脚本：%s" % 服务脚本)
        if not os.path.isfile(self.高质解释器):
            raise RuntimeError("高质模式需要带 torch 的解释器，未找到：%s" % self.高质解释器)
        print(f"[高质] 启动分层推理后端（{self.高质解释器}），首次加载约 30 秒…")
        proc = subprocess.Popen(
            [self.高质解释器, 服务脚本],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            text=True, encoding="utf-8", errors="replace", bufsize=1,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        首行 = proc.stdout.readline()
        try:
            头 = json.loads(首行)
        except Exception:
            头 = {}
        while 首行 and not 头.get("就绪") and "错" not in 头:
            首行 = proc.stdout.readline()
            try:
                头 = json.loads(首行)
            except Exception:
                头 = {}
        if not 头.get("就绪"):
            try:
                proc.kill()
            except Exception:
                pass
            raise RuntimeError("高质后端启动失败：%s" % (头.get("错") or "无响应"))
        self._高质服务 = proc
        print(f"[高质] 就绪 | 路由 {头.get('路由')}")
        return proc

    def _高质请求(self, 提示, 需求=None, 上下文="", 修改态=False):
        """把智能体的富提示压回高质后端认得的「裸口径需求 + 必要上下文」。

        97.0% 那个成绩是在「纯需求」口径下测出来的；手册注入、分段指令这些
        额外装饰喂给级联反而会把它拉偏，所以这里只补三类真需要的信息：
        用户原话、当前阶段说明/基线代码、上一轮报错摘要。
        """
        请求 = str(需求 or "").strip() or 提示
        if 上下文.strip():
            请求 += "\n\n" + 上下文.strip()
        if self.最近错误.strip():
            请求 += ("\n\n上一次写这个程序没通过编译，报错是：\n"
                     + 回灌摘要(self.最近错误, 归错误类(self.最近错误))
                     + "\n请修正后重新输出完整程序。")
        if 修改态 and self.当前代码.strip():
            请求 += ("\n\n当前已有的完整代码如下（请在此基础上改，输出改完后的完整程序）：\n"
                     + self.当前代码)
        return 请求

    def _高质生成(self, 提示, 需求=None, 上下文="", 修改态=False):
        """一次高质生成。后端异常时自动降级回 ollama，不让旁路拖垮主链路。"""
        请求 = self._高质请求(提示, 需求, 上下文, 修改态)
        try:
            proc = self._高质起服务()
            proc.stdin.write(json.dumps({"需求": 请求}, ensure_ascii=False) + "\n")
            proc.stdin.flush()
            行 = proc.stdout.readline()
            if not 行:
                raise RuntimeError("高质后端无输出（进程可能已退出）")
            d = json.loads(行)
            if d.get("错"):
                print(f"        [高质] 生成异常：{d.get('错')}；本题降级 ollama")
                return call_ollama(提示, self.model, self.endpoint)
            print("        [高质] 级联 %s 跳，编译%s" % (
                d.get("跳"), "通过" if d.get("ok") else "未通过"))
            return d.get("码") or ""
        except Exception as e:
            print(f"        [高质] {type(e).__name__}: {e}；本题降级 ollama")
            self._高质服务 = None
            return call_ollama(提示, self.model, self.endpoint)

    def _生成(self, 提示, 模型=None, 需求=None, 上下文="", 修改态=False):
        """统一生成入口：高质模式走 transformers 级联，否则走 ollama 原样提示。"""
        if self.高质:
            return self._高质生成(提示, 需求, 上下文, 修改态)
        return call_ollama(提示, 模型 or self.model, self.endpoint)

    def _关高质(self):
        """收工：让常驻后端自己退出，别留着占显存。"""
        proc, self._高质服务 = self._高质服务, None
        if not proc:
            return
        try:
            if proc.poll() is None:
                proc.stdin.write(json.dumps({"退出": True}) + "\n")
                proc.stdin.flush()
                proc.wait(timeout=8)
        except Exception:
            pass
        finally:
            try:
                if proc.poll() is None:
                    proc.kill()
            except Exception:
                pass

    # ---------------- 轮数决策（AGENT-1.0） ----------------

    def _起手(self, 预算=None, 已分段=False, 静=False):
        """开工前问一次决策器：这次给几轮。上限来自账上实测，不再是写死常量。"""
        预算 = max(1, int(预算 if 预算 is not None else self.预算轮))
        self.已分段 = bool(已分段)
        if not self.自愈:
            if not 静:
                print(f"[轮数] 自愈已关：按写死 {预算} 轮跑（账不参与，留作对照）")
            return 预算
        self.轮账["连败"] = 0     # 新任务新连败：上一桩败了几轮，不该拖累这一桩
        决 = 柔轮决({"连败": 0, "本轮序": 0, "错误类": "K0", "预算轮": 预算,
                     "样本": self.轮账.get("样本"), "封顶轮": self.轮账.get("封顶轮"),
                     "已分段": self.已分段})
        上 = max(1, min(int(决.get("本轮上限") or 预算), 预算))
        if not 静:
            print("[轮数] " + 柔轮说(self.轮账))
            print(f"[轮数] 本次给 {上} 轮（用户预算 {预算} 轮；{self.轮账说明[:60]}）")
        return 上

    def _判(self, 类, 连败, 预算=None, 已分段=None):
        """问一次决策器：还续、该换招、还是止损。连败是本任务内实数。"""
        if not self.自愈:
            return {"动作": "续", "本轮上限": 0, "说明": "自愈已关，按写死轮数跑，不参与决策"}
        预算 = max(1, int(预算 if 预算 is not None else self.预算轮))
        return 柔轮决({"连败": 连败, "本轮序": 连败, "错误类": 类, "预算轮": 预算,
                       "样本": self.轮账.get("样本"), "封顶轮": self.轮账.get("封顶轮"),
                       "已分段": self.已分段 if 已分段 is None else bool(已分段)})

    def _产物复核(self, path=None):
        """统一判定器复核落盘件：编译 rc==0 且 实跑 rc==0。

        自评不得凌驾产物证据（1.2 门禁核查结论）：
          - 产物已编译且已实跑通过 → 自评不得给否定（9 条误判走这条）；
          - 实跑退出码非 0 或超时   → 自评不得给肯定（2 条漏判走这条）。
        返回 (通过, 说明)。
        """
        路 = path or self.当前文件
        if not 路 or not os.path.exists(路):
            return False, "未落盘"
        rc, log = 编译源码(路)
        if rc != 0:
            末 = [l for l in (log or "").splitlines() if l.strip()]
            return False, "编译未通过：" + (末[-1][:120] if 末 else "无输出")
        rrc, rlog = 编译源码(路, run=True)
        if rrc != 0:
            末 = [l for l in (rlog or "").splitlines() if l.strip()]
            return False, "实跑未通过（退出码 %s）：%s" % (rrc, 末[-1][:120] if 末 else "无输出")
        return True, ""

    def _收账(self, 通过, 用量, 连败=None, 自终=True):
        """一桩任务有了结论才落账：账上只记真实发生过的成败，不记"大概"。

        一趟需求里单段失败、改走分段、分段又成功，如果每个阶段各落一笔，
        样本窗口 8 笔会被一次需求塞进三四笔，把别的需求实测挤出去——
        账就变成"谁的分段多谁说了算"。所以中间阶段一律挂起（自终=False），
        只累计本趟消耗，等整趟有结论时合并成一笔：通过取最终结果、
        用量取全趟总轮数、连败取最后值。

        连败传 None 表示"沿用本趟已挂起的值"，避免终笔把中间阶段的连败抹成 0；
        结论为通过时必须显式传 0，让账上的连败归零。
        """
        if not self.自愈:
            return
        self._本趟轮 += max(0, int(用量 or 0))
        if 连败 is not None:
            self._本趟连败 = max(0, int(连败 or 0))
        self._本趟通过 = bool(通过)
        if not 自终:
            return
        if self._趟落:      # 本趟已由内层（分段/重生成）结过账，外层不重复记
            self._趟落 = False
            return
        新 = 柔轮记(self.轮账, self._本趟通过, self._本趟轮, self.预算轮, 连败=self._本趟连败)
        盘, 说 = 写轮账(self.账路, 新, self.预算轮)
        self.轮账 = 盘
        self.封顶轮 = float(盘.get("封顶轮") or 封顶初值)
        print("[账] " + 说)
        self._趟落 = True
        self._本趟轮, self._本趟连败, self._本趟通过 = 0, 0, False

    # ---------------- 基础操作 ----------------

    def 载入(self, path):
        path = os.path.abspath(path)
        with open(path, "r", encoding="utf-8") as f:
            self.当前代码 = f.read()
        self.当前文件 = path
        print(f"[已载入] {path}（{len(self.当前代码.splitlines())} 行）")

    def 保存(self, code, path=None):
        path = os.path.abspath(path or self.当前文件 or os.path.join(
            示例目录, time.strftime("智能生成_%m%d_%H%M%S.zc")))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        if not code.endswith("\n"):
            code += "\n"
        # 覆盖已有源码前留一份 .bak，避免智能体改写把原文件毁掉
        if os.path.exists(path):
            旧 = ""
            try:
                with open(path, "r", encoding="utf-8") as f:
                    旧 = f.read()
            except OSError:
                旧 = ""
            if 旧 and 旧 != code:
                with open(path + ".bak", "w", encoding="utf-8") as f:
                    f.write(旧)
        with open(path, "w", encoding="utf-8") as f:
            f.write(code)
        self.当前代码 = code
        self.当前文件 = path
        return path

    def 记一笔(self, 用户输入, 意图, 结果):
        row = {
            "时间": time.strftime("%Y-%m-%d %H:%M:%S"),
            "轮次": self.轮次,
            "输入": 用户输入,
            "意图": 意图,
            "文件": self.当前文件,
            "结果": 结果,
        }
        with open(self.会话文件, "a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")

    def 上下文(self, 条数=6):
        """取最近若干轮对话，拼成提示词里的对话背景。"""
        片 = self.历史[-条数:]
        if not 片:
            return ""
        行 = ["最近对话："]
        for it in 片:
            行.append(f"{it['角色']}：{it['内容'][:400]}")
        return "\n".join(行)

    # ---------------- 提示词构造 ----------------

    拆解提示 = (
        "你是 ZHC 中文编程助教。把下面这个编程需求拆成 2 到 5 个先后有序的小阶段，"
        "每个阶段只要写几行代码就能完成，后一阶段在前一阶段成果上继续叠加。\n"
        "语言限制（拆阶段时必须避开）：这门语言没有数组、没有列表、没有字典、没有结构体，"
        "没有方括号下标，没有 & 取地址；只能用 整数/浮点/文本/逻辑 变量、如果/当/循环、"
        "以及 写文件/追加文件/写行/读文件/文本长度 等内置函数。\n"
        "所以每个阶段都要写成这门语言能直接写出来的动作，例如「建立文件并写入表头」"
        "「循环把每行内容追加进文件」「读回文件并统计字符数」「判断结果并打印结论」；"
        "禁止出现「存进数组」「遍历列表」这类本语言做不到的阶段。\n"
        "输出要求：只输出编号清单，每行形如「1. 建立文件并写入表头」，每行不超过 20 个字；"
        "不要输出解释、不要输出代码、不要输出空行、不要输出其它文字。\n\n需求："
    )

    def 生成提示(self, 需求):
        块 = [SYNTAX_BRIEF, "", 手册块(需求)]
        if self.当前代码.strip():
            块 += ["", "当前源码（用户可能要求在此基础修改，未要求修改就重写完整程序）：",
                   "```", self.当前代码.strip(), "```"]
        背景 = self.上下文()
        if 背景:
            块 += ["", 背景]
        块 += ["", "用户需求：" + 需求, "", "只输出完整可运行的 ZHC 代码。"]
        return "\n".join(块)

    def 问答提示(self, 问题):
        块 = ["你是 ZHC 纯中文编程语言的助教，用中文简洁回答，不要堆砌客套话。",
              "", "语言手册：", 手册块(问题)]
        if self.当前代码.strip():
            块 += ["", "当前源码：", "```", self.当前代码.strip(), "```"]
        背景 = self.上下文()
        if 背景:
            块 += ["", 背景]
        块 += ["", "用户问题：" + 问题]
        return "\n".join(块)

    # ---------------- 核心流程 ----------------

    # ---- 分段生成：先拆阶段，再逐段增量生成并各自编译验证 ----

    def 拆解需求(self, 需求):
        """让模型输出有序阶段清单；拿不到可靠清单就返回空列表。"""
        print("[分段] 先让模型把需求拆成阶段…")
        try:
            raw = call_ollama(self.拆解提示 + 需求, self.model, self.endpoint,
                              temperature=0.1, num_predict=300)
        except urllib.error.URLError as e:
            print(f"[错误] 连接不到 Ollama（{self.endpoint}）：{e}")
            return []
        for 候选 in (清洗代码(raw), raw):
            阶段 = _解析阶段(候选, self.分段上限)
            if 阶段:
                return _滤空转阶段(阶段)
        return []

    def 分段提示(self, 需求, 阶段, 序号, 本阶段, 基底):
        """单段提示：已有成果必须保留，只做本阶段的最小增量。"""
        块 = [SYNTAX_BRIEF, "", 手册块(需求)]
        背景 = self.上下文()
        if 背景:
            块 += ["", 背景]
        块 += ["", "总体需求：" + 需求, "", "该需求按阶段推进，全部阶段如下："]
        for i, s in enumerate(阶段, 1):
            if i == 序号:
                标 = "   ← 现在只做这一段"
            elif i < 序号:
                标 = "（已完成）"
            else:
                标 = "（更后面的阶段，先别管）"
            块.append(f"  {i}. {s}{标}")
        if 基底.strip():
            块 += ["", "已完成阶段的代码（可靠成果，必须原样保留，不许删改）：",
                   "```", 基底.strip(), "```"]
            已有 = _变量清单(基底)
            if 已有:
                块 += ["", "上面这段代码里已经定义、可以直接拿来用的变量："
                       + "、".join(已有)
                       + "。本阶段禁止另造同义的新变量名（例如已有「字符数」就不要写「字符串总数」），"
                         "要用新变量必须先写一行 定义。"]
        块 += ["", f"现在只写第 {序号} 阶段：{本阶段}",
               "要求：在已有代码基础上增量修改，保留全部已有代码，只补与本阶段有关的最少内容；"
               "本阶段写完时程序必须能单独编译并运行；更后面阶段的内容一律不要提前写。",
               "", "只输出完整可运行的 ZHC 代码，不要输出解释。"]
        return "\n".join(块)

    def _留档(self, raw, 代码, 序号, rnd):
        """ZHC_DEBUG=1 时把每段的模型原文与清洗结果写进临时目录，便于定位是哪一步失真。"""
        if os.environ.get("ZHC_DEBUG") != "1":
            return
        try:
            目录 = os.path.join(tempfile.gettempdir(), "zhc_分段留档")
            os.makedirs(目录, exist_ok=True)
            标记 = time.strftime("%H%M%S")
            for 后缀, 文本 in (("原文", raw), ("清洗", 代码)):
                文件 = os.path.join(目录, f"段{序号}_{rnd}_{标记}_{后缀}.zc")
                with open(文件, "w", encoding="utf-8") as f:
                    f.write(文本)
        except OSError:
            pass

    def _分段推进(self, 需求, 阶段, 序号, 本阶段, 基底):
        """单段内部：生成 → 编译 → 报错回灌。轮数同样由决策器定，不再写死 段轮 轮。"""
        基础行数 = len(基底.splitlines()) if 基底.strip() else 0
        漂移提示过 = False
        上限 = self._起手(预算=self.段预算, 已分段=True, 静=True)
        连败 = 0
        本段最佳 = ""      # 段内定点回滚锚点：本段曾编译通过的最高成果
        本段最佳轮 = 0
        for rnd in range(1, 上限 + 1):
            提示 = self.分段提示(需求, 阶段, 序号, 本阶段, 基底)
            增量模式 = bool(基础行数) and rnd == 1
            if 增量模式:
                提示 += ("\n\n这次请只输出本阶段需要【新增】的语句片段，"
                        "不要重复已有代码，不要输出完整程序，也不要在片段里加任何解释。")
            if rnd > 1 and self.最近错误:
                # 回灌改成「错误摘要 + 反例指令」：原文整段回塞会让模型在同一处
                # 反复犯同一个错（1.2 净损归因之三「回灌锁死」）。
                提示 += ("\n\n你上一次写这一段没通过编译。\n"
                        + 回灌摘要(self.最近错误, 归错误类(self.最近错误))
                        + "\n请修正这一段后重新输出完整程序。")
                if "未定义的变量" in self.最近错误:
                    已有 = _变量清单(基底)
                    if 已有:
                        提示 += ("\n注意：报错指的是变量没定义。基线里可直接使用的变量只有："
                                 + "、".join(已有)
                                 + "；要么直接用它们，要么先用「定义 名 为 文本 \"\"」这类语句定义后再用。")
                if "未定义的函数" in self.最近错误:
                    提示 += ("\n注意：本语言没有这个函数。可用的函数只有："
                             + "、".join(sorted(_语言内置函数))
                             + "。必须改用其中已有的函数，或干脆不用函数、把逻辑逐行写开。")
                if "应为标识符" in self.最近错误:
                    提示 += ("\n注意：这里名字写错了。定义变量的格式只能是「定义 名字 为 类型 值」，"
                             "名字必须是普通中文名词（如 路径、内容、个数），"
                             "不能直接用「文本」「整数」「字符数」这类类型词当变量名。")
                if "无返回值函数" in self.最近错误:
                    提示 += ("\n注意：写行、写文件、追加文件、输出、释放文本 都没有返回值，"
                             "不能写在「设 X 为」后面或别的表达式里，只能单独占一行。")
            _段模型 = self.模型链[(rnd - 1) % len(self.模型链)]
            _段显示 = "高质级联" if self.高质 else _段模型
            print(f"        本地模型 {_段显示} 生成第 {序号} 段（第 {rnd} 次）…")
            _段上下文 = "本次只需要完成这一个阶段：%s" % 本阶段
            if 基底.strip():
                _段上下文 += "\n\n前面阶段已经写好的代码如下，请在此基础上继续，不要推翻：\n" + 基底
            try:
                raw = self._生成(提示, _段模型, 需求, _段上下文)
            except urllib.error.URLError as e:
                print(f"[错误] 连接不到 Ollama（{self.endpoint}）：{e}")
                return None
            代码, 择码说明 = 择码(raw)
            if 择码说明:
                print(f"        [{择码说明}]")
            if 增量模式 and 代码.strip():
                片段行数 = len(代码.splitlines())
                代码 = _拼接增量(基底, 代码)
                代码 = _去多余结束(代码)
                print(f"        [增量] 本段只新增 {片段行数} 行，已接到基线之后（共 {len(代码.splitlines())} 行）。")
            代码 = _收口清理(代码)
            self._留档(raw, 代码, 序号, rnd)
            if not 代码.strip():
                print("        [警告] 返回为空，重试。")
                continue
            if _疑似退化(代码):
                print("        [警告] 输出出现重复自嵌套，丢弃重试。")
                self.最近错误 = "输出出现无意义重复嵌套，请用最朴素写法逐行赋值"
                continue
            禁用 = _禁用构造(代码)
            if 禁用:
                print(f"        [警告] 本段含本语言不支持的构造（{禁用}），丢弃重试。")
                self.最近错误 = 禁用 + "，请改用普通整数/文本变量逐行处理，不要用数组或下标"
                continue
            写短了 = bool(基础行数) and not 增量模式 and len(代码.splitlines()) < 基础行数 - 2
            if 写短了 and (rnd <= 2 or len(代码.splitlines()) < 基础行数 * 0.6):
                print(f"        [重试] 本段只写了 {len(代码.splitlines())} 行，比基线 {基础行数} 行短，"
                      "疑似把前面的代码丢了，要求补齐重写。")
                self.最近错误 = (f"你输出的程序只有 {len(代码.splitlines())} 行，比已有 {基础行数} 行短，"
                            "说明把前面阶段的代码删掉了。必须保留已有全部代码，只做本阶段增量。")
                continue
            路径 = self.保存(代码)
            print(f"        已写入 {路径}（{len(代码.splitlines())} 行）")
            rc, log = 编译源码(路径)
            if rc != 0:
                补过 = _补缺失定义(代码, log)
                if 补过 != 代码:
                    代码 = 补过
                    路径 = self.保存(代码)
                    rc, log = 编译源码(路径)
                    if rc == 0:
                        print("        [兜底] 按用法自动补上缺失的变量定义，本段通过。")
                修好 = _机械修复(代码, log)
                if rc != 0 and 修好 and 修好 != 代码:
                    代码 = 修好
                    路径 = self.保存(代码)
                    rc, log = 编译源码(路径)
                    if rc == 0:
                        print("        [修复] 已按报错做确定性形式修补，本段通过。")
            if rc == 0:
                本段最佳, 本段最佳轮 = 代码, rnd    # 段内定点回滚锚点
                漂移 = _跨段常量漂移(基底, 代码)
                if 漂移 and not 漂移提示过 and rnd < 上限:
                    漂移提示过 = True
                    print(f"        [重试] 本段把前文的「{漂移[0]}」从「{漂移[1]}」改成了「{漂移[2]}」，"
                          "会读写到错误的文件，回灌要求改回。")
                    self.最近错误 = (f"本段把前面阶段已经定好的「{漂移[0]}」从「{漂移[1]}」"
                                f"改成了「{漂移[2]}」。这会导致读写的不是同一个文件。"
                                f"请沿用前面的「{漂移[0]}」=「{漂移[1]}」，不要重新赋值。")
                    continue
                if 漂移:
                    print(f"        [提醒] 本段仍把「{漂移[0]}」改成了「{漂移[2]}」，按现状接受。")
                print(f"        [成功] 第 {序号} 段编译通过。")
                self.最近错误 = ""
                self._收账(True, rnd, 0, 自终=False)   # 段内挂起：由外层分段链路统一结账
                return 代码
            self.最近错误 = log.strip()
            末行 = self.最近错误.splitlines()[-1] if self.最近错误 else "（无输出）"
            类 = 归错误类(self.最近错误)
            连败 += 1
            决 = self._判(类, 连败, 预算=self.段预算, 已分段=True)
            if 决["动作"] == "顶":
                print("        [止损] " + 决["说明"])
                break
            print("        [失败] 编译器报错（%s），回灌本段修正：%s" % (类, 末行))
        if 本段最佳.strip():
            # 段内定点回滚：本段第 N 轮曾编译通过，之后想改好反而越改越坏时，
            # 回滚到那个快照继续下一段——不再「整段丢弃、退回上一段」。
            # 1.2 净损归因之二「分段回退」即此：一次漂移 continue 就能把整段好代码扔掉。
            print(f"        [定点回滚] 第 {序号} 段第 {本段最佳轮} 轮曾编译通过，"
                  "回滚到该快照继续，不整段丢弃。")
            self.最近错误 = ""
            self._收账(True, rnd, 0, 自终=False)   # 本段算过（回滚保住成果）
            return 本段最佳
        self._收账(False, rnd, 连败, 自终=False)   # 段内挂起：由外层分段链路统一结账
        print(f"        [放弃] 第 {序号} 段连续 {rnd} 轮未通过。")
        return None

    def 分段生成并编译(self, 需求, 修改态=False, 自终=True):
        """多阶段：每段基于上一段可编译成果增量生成并验证，最后收口为完整程序。"""
        self._运行回灌过 = False
        阶段 = self.拆解需求(需求)
        if not 阶段:
            print("[分段] 模型没给出可用的阶段拆分，退回单段生成。")
            return False
        print(f"[分段] 拆出 {len(阶段)} 个阶段：")
        for i, s in enumerate(阶段, 1):
            print(f"        {i}. {s}")
        基底 = self.当前代码 if (修改态 and self.当前代码.strip()) else ""
        成果 = []
        for i, s in enumerate(阶段, 1):
            print(f"[第 {i}/{len(阶段)} 段] {s}")
            代码 = self._分段推进(需求, 阶段, i, s, 基底)
            if not 代码:
                if 成果:
                    self.当前代码 = _收口清理(成果[-1])
                    self.分段成果 = self.当前代码
                    self.保存(self.当前代码)
                    print(f"[分段] 中断在第 {i} 段；已完成 {len(成果)} 段的成果保留在 {self.当前文件}")
                else:
                    print("[分段] 第 1 段就失败了，没有可用成果。")
                self._收账(False, 0, 自终=自终)   # 整趟结论：分段半途而废，沿用段内连败
                return False
            基底 = 代码
            成果.append(代码)
            self.保存(代码)   # 每段落盘，便于人工核对阶段产物
        self.当前代码 = _收口清理(成果[-1])
        self.保存(self.当前代码)
        print(f"[分段] {len(阶段)} 段全部通过并拼接完成：{self.当前文件}"
              f"（{len(self.当前代码.splitlines())} 行）")
        if _是交互件(self.当前代码):
            跑码, 跑日志 = 0, ""
            print("       [运行] 程序含 弹窗/输入，属阻塞式交互，跳过无人值守实跑（窗口需人工确认）。")
        else:
            跑码, 跑日志 = 编译源码(self.当前文件, run=True)
        尾行 = [l for l in (跑日志 or "").splitlines() if l.strip()]
        if 跑码 == 0:
            print("       [运行] 实跑通过；程序输出：")
            for l in 尾行[-8:]:
                print("         | " + l)
        else:
            尾 = 尾行[-1][:200] if 尾行 else "无输出"
            print("       [运行] 编译过了但实跑没通过：" + (尾行[-1][:100] if 尾行 else "无输出"))
            self.最近错误 = "分段成果编译通过但运行未通过：" + 尾
            # 编译过、运行崩（空指针/悬空变量）时，带运行报错重生成一版整体代码，最多一次
            if not getattr(self, "_运行回灌过", False):
                self._运行回灌过 = True
                原代码 = self.当前代码
                print("       [兜底] 带着运行报错重新生成一版整体代码")
                self.生成并编译(需求, 修改态=True, 允许分段=False, 自终=False)
                if self.当前代码 != 原代码:
                    rc2, log2 = 编译源码(self.当前文件, run=True)
                    if rc2 == 0:
                        print("       [修复] 重生成后实跑通过。")
                        if self.run_after:
                            self.执行()
                        self._收账(True, 0, 0, 自终=自终)   # 整趟结论：兜底重生成救回来了，算这趟通过
                        return True
                    print("       [修复] 重生成后实跑仍未通过，回退原分段成果。")
                self.当前代码 = 原代码
                self.保存(self.当前代码)
        if self.run_after:
            self.执行()
        # 自评以产物为准。此行以前是无条件判通过，连实跑崩溃也记成通过
        # （序 65 堆损坏 0xC0000374、序 74 20 秒超时——1.2 的两条漏判正是这条路径）。
        复过, 复说明 = self._产物复核()
        if not 复过:
            self.最近错误 = 复说明 or self.最近错误
            print("       [判定] 分段成果复核不通过：" + (复说明 or "未落盘"))
            self._收账(False, 0, 自终=自终)   # 整趟结论：编译过但实跑未过，按失败结账
            return False
        self._收账(True, 0, 0, 自终=自终)       # 整趟结论：分段全部通过，落一笔通过
        return True

    def 生成并编译(self, 需求, 修改态=False, 允许分段=True, 自终=True):
        """生成 → 编译 → 报错回灌。给几轮由决策器按账上实测定，用户预算是硬上限。

        自终=False 供分段链路的兜底重生成复用：那条腿属于同一趟需求，
        只累计消耗不单独落账，最终由发起方合并成一笔。
        """
        self.最近错误 = ""
        if 自终:
            self._趟落 = False       # 新的一趟需求：清掉上一趟的结账标记
        提示 = self.生成提示(需求)
        上限 = self._起手()
        连败 = 0
        决 = {"动作": "续", "本轮上限": 上限, "说明": ""}
        for rnd in range(1, 上限 + 1):
            _本轮模型 = self.模型链[(rnd - 1) % len(self.模型链)]
            _本轮显示 = "高质级联" if self.高质 else _本轮模型
            print(f"[第 {rnd} 轮] 本地模型 {_本轮显示} 生成代码…")
            try:
                raw = self._生成(提示, _本轮模型, 需求, 修改态=修改态)
            except urllib.error.URLError as e:
                print(f"[错误] 连接不到 Ollama（{self.endpoint}）：{e}")
                print("       请先运行：ollama serve")
                return False
            code, 择码说明 = 择码(raw)
            if 择码说明:
                print(f"        [{择码说明}]")
            if not code.strip():
                print("[警告] 模型返回为空，重试。")
                continue
            if _疑似退化(code):
                print("[警告] 生成内容出现重复自嵌套（模型退化），本轮丢弃后重试。")
                提示 += "\n\n注意：上一次输出出现了无意义的重复嵌套，请用最朴素的写法，逐行赋值，不要写超长表达式。"
                continue
            禁用 = _禁用构造(code)
            if 禁用:
                print(f"[警告] 生成内容含本语言不支持的构造（{禁用}），本轮丢弃后回灌。")
                提示 += (f"\n\n注意：上一次输出{禁用}。本语言没有数组、列表、下标、花括号，"
                        "请改用普通整数/文本变量逐行处理。")
                continue
            path = self.保存(code)
            print(f"        已写入 {path}（{len(code.splitlines())} 行）")
            rc, log = 编译源码(path)
            if rc != 0:
                补过 = _补缺失定义(code, log)
                if 补过 != code:
                    code = 补过
                    path = self.保存(code)
                    rc, log = 编译源码(path)
                    if rc == 0:
                        print("[兜底] 按用法自动补上缺失的变量定义，通过。")
                修好 = _机械修复(code, log)
                if rc != 0 and 修好 and 修好 != code:
                    code = 修好
                    path = self.保存(code)
                    rc, log = 编译源码(path)
                    if rc == 0:
                        print("[修复] 已按报错做机械修复，通过。")
            if rc == 0 and _缺输出(需求, code):
                补码 = _机械补输出(code)
                补rc, 补log = (1, "")
                if 补码 != code:
                    补路径 = self.保存(补码)
                    补rc, 补log = 编译源码(补路径)
                if 补rc == 0:
                    code, path, rc, log = 补码, 补路径, 0, 补log
                    print("[修复] 需求要打印结论，已机械补上一行 输出(...)。")
                else:
                    print("[提示] 需求要求打印结论，但代码里没有 输出(...)，回灌补一行。")
                    self.最近错误 = "代码能编译，但没有任何 输出(...) 语句，用户看不到结果"
                    提示 = (self.生成提示(需求)
                            + "\n\n" + 回灌摘要(self.最近错误, "K0")
                            + "\n请保留全部逻辑，只在合适位置补上 输出(...) 把结论打印出来。")
                    continue
            if rc == 0 and _是交互件(code):
                self.最近错误 = ""
                self._收账(True, rnd, 0, 自终=自终)
                self.当前代码 = code
                print("[成功] 编译通过；程序含 弹窗/输入 属阻塞式交互，跳过无人值守实跑（窗口需人工确认）。")
                if self.run_after:
                    self.执行()
                return True
            if rc == 0:
                跑码, 跑日志 = 编译源码(path, run=True)
                行s = [l for l in (跑日志 or "").splitlines() if l.strip()]
                末 = 行s[-1][:160] if 行s else "无输出"
                if 跑码 != 0:
                    self.最近错误 = "编译通过但实跑未通过：" + 末
                    连败 += 1
                    决 = self._判("K9", 连败)
                    if 决["动作"] == "续" and rnd < 上限:
                        print("[失败] 编译过了但实跑崩溃：" + 末 + "；回灌重生成。")
                        提示 = (self.生成提示(需求)
                                + "\n\n" + 回灌摘要(末, "K9")
                                + "\n请修正后重新输出完整代码。")
                        continue
                    if 决["动作"] == "顶":
                        print("[止损] " + 决["说明"])
                    else:
                        print("[放弃] 编译通过但实跑反复崩溃：" + 末)
                    # 实跑未通过不得判通过（1.2 实测 2 条漏判走的就是这条路径）：
                    # 自评让位于产物证据，结失败账并退出本轮循环，
                    # 交给尾部复核与分段兜底，而不是把实跑崩的件当成功返回。
                    self.当前代码 = code
                    self._收账(False, rnd, 连败, 自终=False)
                    break
                self.最近错误 = ""
                self._收账(True, rnd, 0, 自终=自终)
                self.当前代码 = code
                print("[成功] 编译通过且实跑通过。")
                if self.run_after:
                    self.执行()
                return True
            self.最近错误 = log.strip()
            末行 = self.最近错误.splitlines()[-1] if self.最近错误 else "（无输出）"
            类 = 归错误类(self.最近错误)
            连败 += 1
            决 = self._判(类, 连败)
            if 决["动作"] == "顶":
                print("[止损] " + 决["说明"])
                break
            if 决["动作"] == "分":
                print("[换招] " + 决["说明"])
                break
            print("[失败] 编译器报错（%s），回灌模型修正：%s" % (类, 末行))
            提示 = (self.生成提示(需求)
                    + "\n\n" + 回灌摘要(self.最近错误, 类)
                    + "\n请修正后重新输出完整代码。")
        # 放弃之前先复核落盘产物：自评不得凌驾产物证据。
        # 1.2 实测有 9 条「产物已编译已实跑通过、自评却给否定」——多出于
        # 缺输出/实跑偶发失败触发的回灌在轮数耗尽时把最后一版好代码判成失败。
        # 这里用统一判定器（编译+实跑）复核，过了就按通过结账。
        复核过, 复核说明 = self._产物复核()
        if 复核过:
            try:
                with open(self.当前文件, "r", encoding="utf-8") as f:
                    self.当前代码 = f.read()
            except OSError:
                pass
            print("[复核] 落盘产物已编译且已实跑通过，自评改判通过（原自评：" +
                  (self.最近错误.splitlines()[-1][:80] if self.最近错误 else "无") + "）")
            self.最近错误 = ""
            self._收账(True, rnd, 0, 自终=自终)
            if self.run_after:
                self.执行()
            return True
        self._收账(False, rnd, 连败, 自终=False)
        print(f"[放弃] 单段生成连续 {rnd} 轮未通过编译。最后错误：\n{self.最近错误}")
        # 该不该换分段，由错误类说话：K1/K2 撞的是文法骨架，同一招再磨也没用，换战术；
        # K3~K7 是局部写错，磨到封顶仍不行才是模型能力的真上限，止损并把账更新掉。
        if 允许分段 and not self.高质:
            该分 = (决.get("动作") == "分") if self.自愈 else (len(需求.strip()) >= 12)
            if 该分:
                print("[分段] 单段生成不稳，自动升级为分段生成。")
                if self.分段生成并编译(需求, 修改态=修改态, 自终=自终):
                    return True
        # 单段与分段都没走通时，若分段留下过可编译成果，就用它兜底，别让失败版覆盖成果
        if getattr(self, "分段成果", ""):
            self.当前代码 = self.分段成果
            self.保存(self.当前代码)
            print(f"[分段] 回退到分段已通过的部分成果（{len(self.当前代码.splitlines())} 行）：{self.当前文件}")
        self._收账(False, 0, 自终=自终)   # 整趟结论：单段+分段都没通过，沿用单段连败
        return False

    def 执行(self):
        if not self.当前文件:
            print("[提示] 当前没有源码文件。")
            return
        rc, log = 编译源码(self.当前文件, run=True)
        if "[编译成功]" not in log:
            print(log.strip())
            return
        # [编译成功] 行后面是程序自身的输出，逐行保留
        尾部 = log.split("[编译成功]", 1)[1]
        行列表 = 尾部.splitlines()
        正文 = "\n".join(行列表[1:]).strip() if len(行列表) > 1 else ""
        print("--- 运行输出 ---")
        print(正文 or "（程序无输出）")

    def 回答(self, 问题):
        print("[思考] 正在基于语言手册回答…")
        try:
            text = call_ollama(self.问答提示(问题), self.model, self.endpoint,
                               temperature=0.3, num_predict=800)
        except urllib.error.URLError as e:
            print(f"[错误] 连接不到 Ollama（{self.endpoint}）：{e}")
            return
        print(清洗代码(text) or text.strip())

    def 处理(self, 输入文本):
        self.轮次 += 1
        意图 = 判定意图(输入文本)
        self.历史.append({"角色": "用户", "内容": 输入文本})

        if 意图 == "手册":
            print(ZHC.api_manual())
            结果 = "已输出手册"
        elif 意图 == "查看":
            print(self.当前代码.strip() or "（当前还没有代码）")
            结果 = "已展示当前代码"
        elif 意图 == "运行":
            self.执行()
            结果 = "已运行"
        elif 意图 == "解释":
            self.回答(输入文本)
            结果 = "已解释"
        elif 意图 in ("修改", "创建"):
            修改态 = (意图 == "修改")
            self.分段成果 = ""      # 每轮从零开始，避免上一轮成果被当成本轮兜底
            if 修改态 and not self.当前代码.strip():
                print("[提示] 还没有可修改的代码，按新建处理。")
                修改态 = False
            if self.分段优先:
                ok = self.分段生成并编译(输入文本, 修改态=修改态)
                if not ok:
                    print("[分段] 分段这条路没走通，改用单段生成再试一次。")
                    ok = self.生成并编译(输入文本, 修改态=修改态, 允许分段=False)
            else:
                ok = self.生成并编译(输入文本, 修改态=修改态)
            结果 = "编译通过" if ok else "编译失败"
        else:
            # 普通问答：有代码且问题指向代码时走解释，否则也走解释（模型自行判断）
            self.回答(输入文本)
            结果 = "已应答"

        self.历史.append({"角色": "智能体", "内容": 结果})
        self.记一笔(输入文本, 意图, 结果)
        print(f"[意图] {意图} · {结果}")


# ---------------------------------------------------------------- 交互循环与外驱

帮助文本 = """可用指令：
  /载入 [文件]     载入已有 .zc 作为当前源码
  /手册 [关键字]   打印系统级类型与内置函数手册（可带关键字过滤）
  /代码            查看当前源码
  /运行            编译并运行当前程序
  /保存 [路径]     另存当前源码
  /清空            清空对话上下文（不删文件）
  /记录            显示本次会话记录文件路径
  /分段            开/关分段生成（大需求拆阶段→逐段编译→拼接）
  /帮助            显示本帮助
  /退出            结束会话

直接输入中文需求即可，例如：
  写个程序把 1 到 20 的阶乘打印出来
  改成只算偶数
  解释一下这段代码在做什么
"""


def 交互循环(agent):
    print("ZHC 智能体已就绪。输入需求直接对话，/帮助 查看指令。")
    if agent.当前文件:
        print(f"当前源码：{agent.当前文件}")
    while True:
        try:
            行 = input("\n你> ").strip().lstrip("\ufeff")
        except (EOFError, KeyboardInterrupt):
            print("\n再见。")
            break
        if not 行:
            continue
        if 行 in ("/退出", "/quit", "/exit", "退出"):
            print("再见。")
            break
        if 行 == "/帮助":
            print(帮助文本)
            continue
        if 行.startswith("/手册"):
            片 = 行.split(maxsplit=1)
            if len(片) > 1 and 片[1].strip():
                关键 = 片[1].strip()
                命中 = [l for l in ZHC.api_manual().splitlines() if 关键 in l]
                print("\n".join(命中) if 命中 else f"手册里没有与「{关键}」匹配的条目。")
            else:
                print(ZHC.api_manual())
            continue
        if 行.startswith("/载入"):
            片 = 行.split(maxsplit=1)
            if len(片) < 2 or not 片[1].strip():
                print("用法：/载入 示例" + os.sep + "系统信息.zc")
                continue
            try:
                agent.载入(片[1].strip())
            except FileNotFoundError:
                print(f"找不到文件：{片[1].strip()}")
            continue
        if 行 == "/代码":
            print(agent.当前代码.strip() or "（当前还没有代码）")
            continue
        if 行 == "/运行":
            agent.执行()
            continue
        if 行.startswith("/保存"):
            片 = 行.split(maxsplit=1)
            路径 = 片[1] if len(片) > 1 else None
            print(f"已保存：{agent.保存(agent.当前代码, 路径)}")
            continue
        if 行 == "/清空":
            agent.历史.clear()
            print("已清空对话上下文。")
            continue
        if 行 == "/记录":
            print(f"会话记录：{agent.会话文件}")
            continue
        if 行 == "/高质":
            agent.高质 = not agent.高质
            if agent.高质:
                agent.分段优先 = False
            else:
                agent._关高质()
            print("[高质] 已%s。" % ("开启：走 transformers 三级级联，慢约 6 倍、通过率最高"
                                    if agent.高质 else "关闭：回到 ollama 双路由"))
            continue
        if 行 == "/分段":
            if agent.高质:
                print("[分段] 高质模式走整体生成，与分段互斥；如需分段请先 /高质 关闭。")
                continue
            agent.分段优先 = not agent.分段优先
            print(f"[分段] 已{'开启' if agent.分段优先 else '关闭'}。")
            continue
        agent.处理(行)


def main():
    ap = argparse.ArgumentParser(description="ZHC 自然语言交互智能体")
    ap.add_argument("need", nargs="?", default=None, help="一次性需求，给出后不进入交互模式")
    ap.add_argument("--model", default="zhc-coder-v15:q8,zhc-coder-v16:q8",
                    help="Ollama 模型名；可用英文逗号给多路由（第 N 轮取第 N 个，编译失败回灌时自动换模型）")
    ap.add_argument("--endpoint", default="http://127.0.0.1:11434", help="Ollama 地址")
    ap.add_argument("--rounds", type=int, default=3, help="自愈轮数预算（上限），默认 3")
    ap.add_argument("--段轮", type=int, default=3, dest="段轮",
                   help="分段模式下每段内部的自愈轮数预算（上限），默认 3")
    ap.add_argument("--轮账", default=None, dest="轮账",
                   help="轮数账文件路径，默认 智能/会话记录/轮账_<模型>.json")
    ap.add_argument("--自愈", default="开", dest="自愈", choices=("开", "关"),
                   help="按账上实测自适应每轮给几次（默认 开）；关=退回写死 --rounds 轮")
    ap.add_argument("--run", action="store_true", help="编译通过后立即运行")
    ap.add_argument("--file", default=None, help="载入已有 .zc 源码进入对话")
    ap.add_argument("--分段", action="store_true", dest="分段",
                    help="创建/修改需求一律先分段生成（拆阶段→逐段编译→拼接）")
    ap.add_argument("--段数", type=int, default=5, dest="段数", help="分段生成的阶段上限，默认 5")
    ap.add_argument("--高质", action="store_true", dest="高质",
                    help="走 transformers 三级分层级联（慢约 6 倍、通过率最高），需 venv-train 解释器")
    ap.add_argument("--高质解释器", default=None, dest="高质解释器",
                    help="高质模式的 python 解释器，默认 D:\\DevEnv\\venv-train\\Scripts\\python.exe")
    ap.add_argument("--api", action="store_true", help="只打印语言手册后退出")
    args = ap.parse_args()

    if args.api:
        print(ZHC.api_manual())
        return 0

    agent = 智能体(model=args.model, endpoint=args.endpoint, rounds=args.rounds, 段轮=args.段轮,
                   run_after=args.run, src_path=args.file,
                   分段优先=args.分段, 分段上限=args.段数,
                   自愈=(args.自愈 == "开"), 轮账=args.轮账,
                   高质=args.高质, 高质解释器=args.高质解释器)

    if args.need:
        agent.处理(args.need)
        agent._关高质()
        return 0

    交互循环(agent)
    agent._关高质()
    return 0


if __name__ == "__main__":
    sys.exit(main())

