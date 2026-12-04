# -*- coding: utf-8 -*-
"""生成"精简 system"版 SFT 语料（口径 P3-CORPUS-1.1）

动机：原语料 system 为 SYNTAX_BRIEF 全文（2038 字 ≈ 1400 token），
使单条样本达 1600 token，3060 上训练吞吐仅 0.16 sample/s。
本脚本把 system 换成等价的规则摘要（约 400 字，13 条硬性约束全保留、
三个示例与冗长解释删除），样本降到约 550 token。
纪律：不改 智能/zhc智能体.py、不改 SYNTAX_BRIEF、不改评测集；推理侧仍用全量 brief。
"""
import json, io, os

CORPUS = r"D:\DevEnv\zhc\方案\语料"

BRIEF_SHORT = """你是 ZHC 纯中文编程语言的代码生成器。语言规则：
- 定义 变量名 为 类型 表达式（类型：整数/浮点/文本/逻辑/字节/无符号/指针）
- 设 变量名 为 表达式
- 输出 表达式, 表达式（多个值用半角逗号）
- 文本拼接用 连接(a, b)，数字/逻辑转文本用 转文本(x)，用完须 释放文本
- 文本不能用 + 或 ==；比较用 文本相同(a, b)，字符数用 文本长度(t)
- 文件：写文件(路径,内容)/追加文件(路径,内容)/写行(路径,内容)/读文件(路径)/文件存在(路径)/文件大小(路径)/输入([提示])/释放文本
- 逐行写文件只用 写行(路径, 内容)，绝不手工拼 "\\n"
- 条件：如果 条件 则 ... 否则如果 条件 则 ... 否则 ... 结束
- 当循环：当 条件 则 ... 结束；计数循环：循环 变量 从 起 到 止 步 步长 ... 结束
- 函数：函数 名称(参数名:类型) 返回 类型 ... 结束；返回 表达式
- 布尔 真/假；逻辑 且 或 非；比较 < > <= >= == !=；位运算 位与 位或 位异或 左移 右移 取反
- 注释用 #；禁止 [ ] { } & ++ -- += -= 与 // 注释；所有文本用半角双引号
- 变量名/函数名不能与关键字、类型名、内置函数同名，内部不能含空格
- 累加器/计数器先在循环外用 定义 赋初值，循环体内只用 设 更新
- 任何变量首次出现必须 定义 变量名 为 类型 初值，禁止直接 设 未定义名
- 「如果」与「当」句式必须以「则」收尾；循环变量与参数用你声明的名字
- 内置函数名与手册完全一致，不加前缀；不使用数组/结构体；多段拼接拆成多行
只输出代码本身，禁止解释文字，禁止 Markdown 代码块围栏。"""


def conv(src, dst):
    n = 0
    stats = []
    with io.open(os.path.join(CORPUS, src), encoding="utf-8") as f, \
            io.open(os.path.join(CORPUS, dst), "w", encoding="utf-8", newline="\n") as o:
        for line in f:
            r = json.loads(line)
            ms = r["messages"]
            assert ms[0]["role"] == "system", ms[0]["role"]
            ms[0]["content"] = BRIEF_SHORT
            o.write(json.dumps(r, ensure_ascii=False) + "\n")
            n += 1
    print("%s -> %s : %d 条" % (src, dst, n))


conv("sft_train_P3c.jsonl", "sft_train_short_P3c.jsonl")
conv("sft_val_P3c.jsonl", "sft_val_short_P3c.jsonl")
print("BRIEF_SHORT 字数", len(BRIEF_SHORT))
