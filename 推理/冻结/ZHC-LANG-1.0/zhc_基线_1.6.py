#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
zhc —— 纯中文编程语言编译器（面向 x86-64 原生可执行文件）

设计原则：
1. 源码全中文：关键字、标识符、字面量、注释均为中文，不出现英文语法成分。
2. 64 位语义：整数统一 int64_t，浮点统一 double，指针 64 位。
3. 中文分词：采用"关键字最长匹配 + 余下归标识符"的贪心切分，无需依赖空格。
4. 后端：生成 C99 中间码，交由 MSVC(cl) 编译为 x64 原生 exe，借用其优化器。

用法：
    python zhc.py 源码.zc                 # 编译为同名 exe
    python zhc.py 源码.zc --run           # 编译并运行
    python zhc.py 源码.zc --emit-c        # 只输出中间 C 代码
"""

import os
import re
import sys
import json
import bisect
import difflib
import subprocess
import argparse

# ---------------------------------------------------------------- 基础表

# 全角符号 -> 半角符号（仅符号，不触碰汉字）
FULL2HALF = {
    "（": "(", "）": ")", "，": ",", "：": ":", "；": ";",
    "“": '"', "”": '"', "‘": "'", "’": "'",
    "＋": "+", "－": "-", "＊": "*", "／": "/", "％": "%",
    "＜": "<", "＞": ">", "＝": "=", "！": "!",
    "　": " ",
}

# 关键字（长词优先由排序保证）
KEYWORDS = [
    "否则如果", "否则", "如果", "则", "结束",
    "当", "循环", "从", "到", "步",
    "定义", "设", "为", "输出", "输入",
    "函数", "返回", "接受",
    "且", "或", "非", "真", "假",
    "整数", "浮点", "文本", "逻辑", "空",
    # ---- 系统级扩展（P0）
    "外部", "位异或", "位与", "位或", "左移", "右移", "取反",
    "字节", "无符号", "指针",
]
KEYWORDS_SORTED = sorted(KEYWORDS, key=len, reverse=True)
KW_SET = set(KEYWORDS)

TYPE_KW = {
    "整数": "int", "浮点": "double", "文本": "str", "逻辑": "bool",
    # 系统级标量
    "字节": "u8", "无符号": "u64", "指针": "ptr",
}
C_TYPE = {
    "int": "int64_t", "double": "double", "str": "const char*", "bool": "int",
    "u8": "uint8_t", "u64": "uint64_t", "ptr": "void*",
}

# 运算符（按长度优先匹配）
OPERATORS = ["<=", ">=", "==", "!=", "+", "-", "*", "/", "%", "(", ")", ",", ":", "<", ">", "="]


def is_word_char(ch):
    """可作为中文标识符成分的字符：汉字、字母、数字、下划线。"""
    if ch == "_":
        return True
    if ch.isdigit():
        return True
    if ch.isalpha():
        return True
    code = ord(ch)
    # CJK 基本区 / 扩展A / 兼容区
    return (0x4E00 <= code <= 0x9FFF) or (0x3400 <= code <= 0x4DBF) or (0xF900 <= code <= 0xFAFF)


class Token:
    """词法单元。line 为 1 基行号，col 为 1 基列号（按 Unicode 码点计，制表符算 1 列）。"""

    __slots__ = ("kind", "val", "line", "col")

    def __init__(self, kind, val, line, col=0):
        self.kind = kind
        self.val = val
        self.line = line
        self.col = col

    def __repr__(self):
        return f"Token({self.kind},{self.val!r},L{self.line}C{self.col})"


# 错误码位与行号：从既有消息措辞中解析，保证 40 处 raise 的文案一字不改
_码模式 = re.compile(r"\[(E\d{3})\]")
_行模式 = re.compile(r"第\s*(\d+)\s*行")

# 最近一次被定位到源码的记号。深层函数（如 cast）拿不到 token，用它兜底取行/列。
_定位锚 = None

# 当前正在解析的语句起始记号。语义/类型类错误往往不带自己的 token，用它兜底定位到语句。
_语句锚 = None


def _锚():
    return _定位锚


def _定位():
    """隐式转换等没有自带记号的错误用它取位置：优先当前语句起始，退到最近读取的记号。"""
    return _语句锚 if _语句锚 is not None else _定位锚


def _列(line=0):
    """只有行号、没有自带记号的错误用它补列：锚正好落在该行就取锚的列，否则 0（未知）。"""
    a = _定位()
    if a is None:
        return 0
    if not line or a.line == line:
        return a.col
    return 0


class 编译错误(Exception):
    """编译期错误：既保留人类可读措辞（__str__ 与改造前完全一致），又携带结构化定位字段。

      码   错误码（E204 等）；无法解析时为 None
      行   1 基行号；0 表示不适用（构建期错误）
      列   1 基列号；0 表示不适用
      期望 期望出现的记号/类型，仅部分错误提供
      实际 实际出现的记号/类型，仅部分错误提供
      类别 源码（词法/语法/语义）或 构建（工具链环境）
    """

    def __init__(self, 消息="", *, 码=None, 行=None, 列=None, 期望=None, 实际=None, 类别="源码"):
        self.消息 = 消息
        if 码 is None:
            m = _码模式.search(消息)
            码 = m.group(1) if m else None
        self.码 = 码
        if 行 is None:
            m = _行模式.search(消息)
            if m:
                行 = int(m.group(1))
            else:
                # 消息里没写行号（内部校验类错误）：退到当前语句起始记号，保证至少给出语句行
                b = _语句锚
                if b is not None:
                    行 = b.line
                    if 列 is None:
                        列 = b.col
        self.行 = 行
        if 列 is None and 行 is not None:
            a = _定位锚
            if a is not None and a.line == 行:
                列 = a.col
            else:
                b = _语句锚
                if b is not None and b.line == 行:
                    列 = b.col
        self.列 = 列
        self.期望 = 期望
        self.实际 = 实际
        self.类别 = 类别
        super().__init__(消息)

    def __str__(self):
        return self.消息

    def 定位(self):
        """(行, 列)，缺省以 0 兜底，便于下游直接使用。"""
        return (self.行 or 0, self.列 or 0)

    def 转字典(self):
        return {
            "码": self.码,
            "行": self.行,
            "列": self.列,
            "期望": self.期望,
            "实际": self.实际,
            "类别": self.类别,
            "消息": self.消息,
        }


# ---------------------------------------------------------------- 词法分析

class Lexer:
    def __init__(self, src):
        # 兼容 Windows 记事本等工具写出的 UTF-8 BOM，否则首字符会被判成非法字符
        if src[:1] == "\ufeff":
            src = src[1:]
        # 保留原文：字符串字面量内部的中文全角标点必须原样保留
        self.raw = src
        self.src = "".join(FULL2HALF.get(c, c) for c in src)
        self.i = 0
        self.n = len(self.src)
        self.line = 1
        self.tokens = []
        # 每一行的起始偏移（0 基），用于把偏移量换算成 1 基列号
        self._行首 = [0]
        for _k, _ch in enumerate(self.src):
            if _ch == "\n":
                self._行首.append(_k + 1)

    def _列(self, pos):
        """把 0 基字符偏移换算成 1 基列号。"""
        if pos < 0:
            pos = 0
        row = bisect.bisect_right(self._行首, pos)
        return pos - self._行首[row - 1] + 1

    def _行号(self, pos):
        """把 0 基字符偏移换算成 1 基行号（不受扫描过程中行计数状态影响）。"""
        if pos < 0:
            pos = 0
        return bisect.bisect_right(self._行首, pos)

    def emit(self, kind, val, start=None):
        """start 为该记号首个字符的 0 基偏移；缺省取当前读取位置。"""
        pos = self.i if start is None else start
        self.tokens.append(Token(kind, val, self.line, self._列(pos)))

    def run(self):
        s, n = self.src, self.n
        while self.i < n:
            c = s[self.i]
            if c in " \t\r":
                self.i += 1
                continue
            if c == "\n":
                self.line += 1
                self.i += 1
                continue
            if c == "#":                      # 注释到行尾
                while self.i < n and s[self.i] != "\n":
                    self.i += 1
                continue
            if c == ";":                      # 可选语句分隔符，忽略
                self.i += 1
                continue
            if c == '"':
                self.lex_string()
                continue
            if c.isdigit():
                self.lex_number()
                continue
            if c == "「":                      # 标识符强制转义
                self.lex_quoted_ident()
                continue
            if is_word_char(c):
                self.lex_word()
                continue
            self.lex_operator()
        self.emit("EOF", "<文件结束>")
        return self.tokens

    def lex_string(self):
        start = self.i
        self.i += 1
        buf = []
        s, n, raw = self.raw, self.n, self.raw
        while self.i < n:
            c = s[self.i]
            if c == '"':
                self.i += 1
                self.emit("STR", "".join(buf), start)
                return
            if c == "\\" and self.i + 1 < n:
                nxt = s[self.i + 1]
                mapping = {"n": "\n", "t": "\t", "\\": "\\", '"': '"'}
                buf.append(mapping.get(nxt, nxt))
                self.i += 2
                continue
            if c == "\n":
                self.line += 1
            buf.append(raw[self.i])   # 原样保留全角标点与中文
            self.i += 1
        raise 编译错误(
            f"第 {self._行号(start)} 行：[E002] 字符串未闭合：缺少结尾的半角双引号 \"，字符串不能跨行",
            码="E002", 行=self._行号(start), 列=self._列(start))

    def lex_number(self):
        s, n = self.src, self.n
        start = self.i
        while self.i < n and s[self.i].isdigit():
            self.i += 1
        is_float = False
        if self.i + 1 < n and s[self.i] == "." and s[self.i + 1].isdigit():
            is_float = True
            self.i += 1
            while self.i < n and s[self.i].isdigit():
                self.i += 1
        text = s[start:self.i]
        self.emit("FLT" if is_float else "INT", text, start)

    def lex_quoted_ident(self):
        s, n = self.src, self.n
        start = self.i
        self.i += 1
        bstart = self.i
        while self.i < n and s[self.i] != "」":
            self.i += 1
        if self.i >= n:
            raise 编译错误(
                f"第 {self.line} 行：[E003] 「」标识符未闭合：缺少结尾的「」，标识符不能跨行",
                码="E003", 行=self.line, 列=self._列(start))
        self.emit("ID", s[bstart:self.i], start)
        self.i += 1

    def lex_word(self):
        """核心：中文无空格分词——关键字最长匹配，余下累积为标识符。"""
        s, n = self.src, self.n
        buf = []
        buf_start = None
        while self.i < n and is_word_char(s[self.i]):
            matched = None
            for kw in KEYWORDS_SORTED:
                if s.startswith(kw, self.i):
                    # 词边界检查：关键字后面若还黏着标识符字符，说明这是更长的标识符，
                    # 不能按关键字切分。例：「当前」≠「当」+「前」，「文本A」≠「文本」+「A」。
                    j = self.i + len(kw)
                    if j < n and is_word_char(s[j]):
                        break
                    matched = kw
                    break
            if matched:
                if buf:
                    self.emit("ID", "".join(buf), buf_start)
                    buf = []
                    buf_start = None
                self.emit("KW", matched, self.i)
                self.i += len(matched)
            else:
                if buf_start is None:
                    buf_start = self.i
                buf.append(s[self.i])
                self.i += 1
        if buf:
            self.emit("ID", "".join(buf), buf_start)

    def lex_operator(self):
        s = self.src
        for op in OPERATORS:
            if s.startswith(op, self.i):
                self.emit("OP", op, self.i)
                self.i += len(op)
                return
        ch = self.src[self.i]
        if ch in ".。·":
            raise 编译错误(
                f"第 {self.line} 行：[E013] 标识符中不允许出现「{ch}」："
                f"文件名、路径和普通文本必须用半角双引号包起来，"
                f"例如 读文件(\"数据.txt\")",
                码="E013", 行=self.line, 列=self._列(self.i))
        raise 编译错误(
            f"第 {self.line} 行：[E004] 无法识别的字符 {ch!r}："
            f"该字符不属于本语言词法单元（中文、字母、数字、半角运算符、半角引号与本语言标点之外一律不识别）",
            码="E004", 行=self.line, 列=self._列(self.i))


# ---------------------------------------------------------------- 系统内置函数
# 由编译器直接展开为 Win32 / CRT 调用。设计原则：内存类内置一律按【字节偏移】寻址，
# 避免"字 / 字节"两套索引带来的歧义。

def _as_ptr(args, i):
    code, typ = args[i]
    if typ == "ptr":
        return code
    if typ == "str":
        return f"((void*)({code}))"
    return f"((void*)(intptr_t)({code}))"


def _as_i64(args, i):
    code, typ = args[i]
    if typ == "ptr":
        return f"((int64_t)(intptr_t)({code}))"
    return f"((int64_t)({code}))"


def _bi_tick(args):
    return "(int64_t)GetTickCount64()", "int"


def _bi_pid(args):
    return "(int64_t)(uint32_t)GetCurrentProcessId()", "int"


def _bi_sleep(args):
    return f"Sleep((DWORD)({_as_i64(args, 0)}))", "void"


def _bi_alloc(args):
    return ("VirtualAlloc(NULL,(SIZE_T)(%s),MEM_COMMIT|MEM_RESERVE,PAGE_READWRITE)"
            % _as_i64(args, 0)), "ptr"


def _bi_free(args):
    return f"VirtualFree({_as_ptr(args, 0)},0,MEM_RELEASE)", "int"


def _bi_read_byte(args):
    return ("((int64_t)((uint8_t*)%s)[(size_t)(%s)])"
            % (_as_ptr(args, 0), _as_i64(args, 1))), "int"


def _bi_write_byte(args):
    return ("(((uint8_t*)%s)[(size_t)(%s)]=(uint8_t)(%s))"
            % (_as_ptr(args, 0), _as_i64(args, 1), _as_i64(args, 2))), "void"


def _bi_read_word(args):
    return ("((int64_t)*(uint16_t*)((uint8_t*)%s+(size_t)(%s)))"
            % (_as_ptr(args, 0), _as_i64(args, 1))), "int"


def _bi_write_word(args):
    return ("(*(uint16_t*)((uint8_t*)%s+(size_t)(%s))=(uint16_t)(%s))"
            % (_as_ptr(args, 0), _as_i64(args, 1), _as_i64(args, 2))), "void"


def _bi_read_dword(args):
    return ("((int64_t)*(uint32_t*)((uint8_t*)%s+(size_t)(%s)))"
            % (_as_ptr(args, 0), _as_i64(args, 1))), "int"


def _bi_write_dword(args):
    return ("(*(uint32_t*)((uint8_t*)%s+(size_t)(%s))=(uint32_t)(%s))"
            % (_as_ptr(args, 0), _as_i64(args, 1), _as_i64(args, 2))), "void"


def _bi_read_qword(args):
    return ("((int64_t)*(uint64_t*)((uint8_t*)%s+(size_t)(%s)))"
            % (_as_ptr(args, 0), _as_i64(args, 1))), "int"


def _bi_msgbox(args):
    return ("zhc_msgbox((const char*)(%s),(const char*)(%s))"
            % (args[0][0], args[1][0])), "int"


def _bi_getenv(args):
    return f"zhc_getenv((const char*)({args[0][0]}))", "str"


def _bi_addr2str(args):
    return f"zhc_addr((uintptr_t)({_as_ptr(args, 0)}))", "str"


# ---- 控制台输入与文件 I/O（P0 标准库最小集） ----

def _bi_input(args):
    prompt = args[0][0] if args else '""'
    return f"zhc_input((const char*)({prompt}))", "str"


def _bi_read_file(args):
    return f"zhc_read_file((const char*)({args[0][0]}))", "str"


def _text_arg(args, idx):
    """取第 idx 个参数为 C 文本指针；数值/逻辑自动走环形缓冲转文本，省掉手工 转文本 嵌套，也不会泄漏。"""
    code, typ = args[idx][0], args[idx][1]
    if typ == "str":
        return f"(const char*)({code})"
    if typ in ("bool", "logic"):
        return f"zhc_tmp_b((int)({code}))"
    if typ == "double":
        return f"zhc_tmp_d({code})"
    return f"zhc_tmp_i((int64_t)({code}))"


def _bi_write_file(args):
    return ("zhc_write_file((const char*)(%s),(const char*)(%s),0)"
            % (args[0][0], _text_arg(args, 1))), "int"


def _bi_append_file(args):
    return ("zhc_write_file((const char*)(%s),(const char*)(%s),1)"
            % (args[0][0], _text_arg(args, 1))), "int"


def _bi_write_line(args):
    return ("zhc_write_line((const char*)(%s),(const char*)(%s))"
            % (args[0][0], _text_arg(args, 1))), "int"


def _bi_file_size(args):
    return f"zhc_file_size((const char*)({args[0][0]}))", "int"


def _bi_file_exists(args):
    return f"zhc_file_exists((const char*)({args[0][0]}))", "bool"


def _bi_argc(args):
    return "zhc_argc_n", "int"


def _bi_arg(args):
    return f"zhc_arg(({_as_i64(args, 0)}))", "str"


def _bi_free_text(args):
    return f"zhc_free_text((const char*)({args[0][0]}))", "void"


# ---- 文本处理：拼接与转文本（结果均由 malloc 分配，须 释放文本） ----

def _bi_concat(args):
    return ("zhc_concat((const char*)(%s),(const char*)(%s))"
            % (args[0][0], args[1][0])), "str"


def _bi_tostr(args):
    code, typ = args[0][0], args[0][1]
    if typ == "str":
        return f"zhc_dup((const char*)({code}))", "str"
    if typ in ("bool", "logic"):
        return f"zhc_bool2str((int)({code}))", "str"
    if typ == "double":
        return f"zhc_num2str_d({code})", "str"
    return f"zhc_num2str((int64_t)({code}))", "str"


def _bi_len(args):
    return f"zhc_textlen((const char*)({args[0][0]}))", "int"


def _bi_eq(args):
    return ("zhc_text_eq((const char*)(%s),(const char*)(%s))"
            % (args[0][0], args[1][0])), "bool"


# 名字 -> (最少参数, 最多参数, 生成器)
BUILTINS = {
    "系统节拍": (0, 0, _bi_tick),
    "进程编号": (0, 0, _bi_pid),
    "睡眠": (1, 1, _bi_sleep),
    "申请内存": (1, 1, _bi_alloc),
    "释放内存": (1, 1, _bi_free),
    "读字节": (2, 2, _bi_read_byte),
    "写字节": (3, 3, _bi_write_byte),
    "读字": (2, 2, _bi_read_word),
    "写字": (3, 3, _bi_write_word),
    "读双字": (2, 2, _bi_read_dword),
    "写双字": (3, 3, _bi_write_dword),
    "读四字": (2, 2, _bi_read_qword),
    "弹窗": (2, 2, _bi_msgbox),
    "取环境": (1, 1, _bi_getenv),
    "地址转文本": (1, 1, _bi_addr2str),
    "输入": (0, 1, _bi_input),
    "读文件": (1, 1, _bi_read_file),
    "写文件": (2, 2, _bi_write_file),
    "追加文件": (2, 2, _bi_append_file),
    "写行": (2, 2, _bi_write_line),
    "文件大小": (1, 1, _bi_file_size),
    "文件存在": (1, 1, _bi_file_exists),
    "参数个数": (0, 0, _bi_argc),
    "取参数": (1, 1, _bi_arg),
    "释放文本": (1, 1, _bi_free_text),
    "连接": (2, 2, _bi_concat),
    "转文本": (1, 1, _bi_tostr),
    "文本长度": (1, 1, _bi_len),
    "文本相同": (2, 2, _bi_eq),
}

# 内置函数文档：名字 -> (签名, 说明)。供 --api 输出与自然语言智能体取用，保证文档与实现同源。
BUILTIN_DOC = {
    "系统节拍": ("系统节拍() -> 整数", "系统启动至今的毫秒数"),
    "进程编号": ("进程编号() -> 整数", "当前进程 ID"),
    "睡眠": ("睡眠(毫秒)", "让当前线程休眠指定毫秒"),
    "申请内存": ("申请内存(字节数) -> 指针", "向系统提交可读写内存页，失败返回 空"),
    "释放内存": ("释放内存(内存块) -> 整数", "释放由 申请内存 得到的内存"),
    "读字节": ("读字节(内存块, 偏移) -> 整数", "读 8 位无符号数"),
    "写字节": ("写字节(内存块, 偏移, 值)", "写 8 位无符号数"),
    "读字": ("读字(内存块, 偏移) -> 整数", "读 16 位无符号数"),
    "写字": ("写字(内存块, 偏移, 值)", "写 16 位无符号数"),
    "读双字": ("读双字(内存块, 偏移) -> 整数", "读 32 位无符号数"),
    "写双字": ("写双字(内存块, 偏移, 值)", "写 32 位无符号数"),
    "读四字": ("读四字(内存块, 偏移) -> 整数", "读 64 位无符号数"),
    "弹窗": ("弹窗(正文, 标题) -> 整数", "弹出系统消息框，返回按键值"),
    "取环境": ("取环境(变量名) -> 文本", "读取环境变量，不存在时返回空文本"),
    "地址转文本": ("地址转文本(内存块) -> 文本", "把地址格式化为 0x 开头的文本"),
    "输入": ("输入([提示]) -> 文本", "在控制台打印提示并读入一行（结果下次调用会被覆盖）"),
    "读文件": ("读文件(路径) -> 文本", "按 UTF-8 读取整个文件，失败返回空文本；用完须 释放文本"),
    "写文件": ("写文件(路径, 内容) -> 整数", "整体覆盖写入，返回字节数，失败返回 -1；内容可为文本或数值（自动转文本）"),
    "追加文件": ("追加文件(路径, 内容) -> 整数", "在文件末尾追加，返回字节数，失败返回 -1；内容可为文本或数值"),
    "写行": ("写行(路径, 内容) -> 整数", "在文件末尾追加一行（自动补换行符），返回字节数，失败返回 -1；逐行写文件首选"),
    "文件大小": ("文件大小(路径) -> 整数", "文件字节数，失败返回 -1"),
    "文件存在": ("文件存在(路径) -> 逻辑", "文件存在返回 真"),
    "参数个数": ("参数个数() -> 整数", "命令行参数个数，含程序名"),
    "取参数": ("取参数(序号) -> 文本", "取第 N 个命令行参数（自 0 起），越界返回空文本"),
    "释放文本": ("释放文本(文本)", "释放 读文件 / 连接 / 转文本 申请的内存，其他文本不可释放"),
    "连接": ("连接(文本A, 文本B) -> 文本", "拼接两段文本，结果须 释放文本"),
    "转文本": ("转文本(值) -> 文本", "整数/浮点/逻辑/文本 转文本，结果须 释放文本"),
    "文本长度": ("文本长度(文本) -> 整数", "按字符数（非字节数）返回长度，中文算 1 个"),
    "文本相同": ("文本相同(文本A, 文本B) -> 逻辑", "内容相同返回 真；文本不能用 == 直接比较"),
}


def _pad(text, width):
    """按显示宽度补齐（中文字符占两列），保证手册纵向对齐。"""
    w = sum(2 if ord(ch) > 0x2E7F else 1 for ch in text)
    return text + " " * max(1, width - w)


def api_manual():
    """生成系统级类型与内置函数手册（纯文本）。"""
    lines = ["ZHC 类型："]
    lines.append("  整数 int64   浮点 double   文本 char*   逻辑 真/假")
    lines.append("  字节 uint8   无符号 uint64  指针 void*（空 = 空指针）")
    lines.append("")
    lines.append("ZHC 系统级内置函数：")
    for name, (sig, desc) in BUILTIN_DOC.items():
        lines.append(f"  {_pad(sig, 32)}{desc}")
    lines.append("")
    lines.append("ZHC 运算符：")
    lines.append("  算术 + - * / %   比较 < > <= >= == !=")
    lines.append("  位运算 位与 位或 位异或 左移 右移 取反")
    lines.append("  逻辑 且 或 非")
    lines.append("")
    lines.append("ZHC 外部函数（直接声明 Win32 导出符号，名字必须是 ASCII）：")
    lines.append("  外部 函数 GetTickCount64() 返回 整数")
    return "\n".join(lines)


# 内置函数名也参与分词，避免被拆成普通标识符
for _bn in BUILTINS:
    if _bn not in KEYWORDS:
        KEYWORDS.append(_bn)

# 必须重建分词索引：否则「读字节」会被关键字「字节」截断成「读」+「字节」
KEYWORDS_SORTED = sorted(set(KEYWORDS), key=len, reverse=True)
KW_SET = set(KEYWORDS)


class FuncSig:
    def __init__(self, name, params, ret):
        self.name = name
        self.params = params      # [(名字, 类型)]
        self.ret = ret            # 类型 或 None
        self.cname = None
        self.extern = False       # 外部函数：cname 保持原名，不生成函数体
        self.line = 0             # 函数定义所在的 1 基行号（用于重名等错误定位）
        self.col = 0              # 函数定义所在的 1 基列号


# 运行库：内置函数展开时会用到，随中间码一并输出（static，未使用时由编译器丢弃）
ZHC_RUNTIME = r'''
/* ---- zhc 运行库 ---- */
static int zhc_msgbox(const char* s, const char* t) {
    int n1 = MultiByteToWideChar(CP_UTF8, 0, s, -1, NULL, 0);
    wchar_t* w1 = (wchar_t*)malloc(sizeof(wchar_t) * (size_t)(n1 > 0 ? n1 : 1));
    if (n1 > 0) MultiByteToWideChar(CP_UTF8, 0, s, -1, w1, n1);
    int n2 = MultiByteToWideChar(CP_UTF8, 0, t, -1, NULL, 0);
    wchar_t* w2 = (wchar_t*)malloc(sizeof(wchar_t) * (size_t)(n2 > 0 ? n2 : 1));
    if (n2 > 0) MultiByteToWideChar(CP_UTF8, 0, t, -1, w2, n2);
    int r = MessageBoxW(NULL, w1, w2, MB_OK | MB_ICONINFORMATION);
    free(w1); free(w2);
    return r;
}

static const char* zhc_getenv(const char* n) {
    const char* v = getenv(n);
    return v ? v : "";
}

static const char* zhc_addr(uintptr_t p) {
    static char b[24];
    sprintf(b, "0x%llX", (unsigned long long)p);
    return b;
}

/* ---- 控制台输入 ---- */
static char zhc_inbuf[8192];
static char zhc_inbuf2[8192];

static void zhc_wputs(const char* s) {
    int n = MultiByteToWideChar(CP_UTF8, 0, s, -1, NULL, 0);
    if (n <= 0) return;
    wchar_t* w = (wchar_t*)malloc(sizeof(wchar_t) * (size_t)n);
    if (!w) return;
    MultiByteToWideChar(CP_UTF8, 0, s, -1, w, n);
    DWORD wr = 0;
    WriteConsoleW(GetStdHandle(STD_OUTPUT_HANDLE), w, (DWORD)(n - 1), &wr, NULL);
    free(w);
}

static int zhc_utf8_ok(const unsigned char* s, size_t n) {
    size_t i = 0;
    while (i < n) {
        unsigned char c = s[i];
        if (c < 0x80) { i++; continue; }
        int k;
        if ((c & 0xE0) == 0xC0) k = 1;
        else if ((c & 0xF0) == 0xE0) k = 2;
        else if ((c & 0xF8) == 0xF0) k = 3;
        else return 0;
        for (int j = 1; j <= k; j++) {
            if (i + (size_t)j >= n) return 0;
            if ((s[i + (size_t)j] & 0xC0) != 0x80) return 0;
        }
        i += (size_t)k + 1;
    }
    return 1;
}

/* 把 src 从代码页 cp 转为 UTF-8 写入 dst，失败返回 0 */
static int zhc_cp_to_utf8(const char* src, int n, char* dst, int cap, UINT cp) {
    int wl, ul, ok = 0;
    wchar_t* w;
    if (n <= 0) { if (cap > 0) dst[0] = 0; return 1; }
    wl = MultiByteToWideChar(cp, MB_ERR_INVALID_CHARS, src, n, NULL, 0);
    if (wl <= 0) return 0;
    w = (wchar_t*)malloc(sizeof(wchar_t) * (size_t)wl);
    if (!w) return 0;
    MultiByteToWideChar(cp, 0, src, n, w, wl);
    ul = WideCharToMultiByte(CP_UTF8, 0, w, wl, NULL, 0, NULL, NULL);
    if (ul > 0 && ul < cap) {
        WideCharToMultiByte(CP_UTF8, 0, w, wl, dst, ul, NULL, NULL);
        dst[ul] = 0;
        ok = 1;
    }
    free(w);
    return ok;
}

/* 提示语后读一行；中文输入若为 ANSI/GBK 编码则自动转 UTF-8。返回值下次调用会被覆盖 */
static const char* zhc_input(const char* prompt) {
    size_t n;
    if (prompt && prompt[0]) zhc_wputs(prompt);
    if (!fgets(zhc_inbuf, (int)sizeof zhc_inbuf, stdin)) { zhc_inbuf[0] = 0; return zhc_inbuf; }
    n = strlen(zhc_inbuf);
    while (n > 0 && (zhc_inbuf[n - 1] == '\n' || zhc_inbuf[n - 1] == '\r')) zhc_inbuf[--n] = 0;
    if (zhc_utf8_ok((const unsigned char*)zhc_inbuf, n)) return zhc_inbuf;
    if (zhc_cp_to_utf8(zhc_inbuf, (int)n, zhc_inbuf2, (int)sizeof zhc_inbuf2, CP_ACP)) return zhc_inbuf2;
    if (CP_ACP != 936 && zhc_cp_to_utf8(zhc_inbuf, (int)n, zhc_inbuf2, (int)sizeof zhc_inbuf2, 936))
        return zhc_inbuf2;
    return zhc_inbuf;
}

/* ---- 文件读写 ---- */
static const char* zhc_read_file(const char* path) {
    char* b;
    FILE* f;
    long n;
    size_t got;
    f = fopen(path, "rb");
    if (!f) { b = (char*)malloc(1); if (b) b[0] = 0; return b; }
    fseek(f, 0, SEEK_END);
    n = ftell(f);
    fseek(f, 0, SEEK_SET);
    if (n < 0) n = 0;
    b = (char*)malloc((size_t)n + 1);
    if (!b) { fclose(f); return NULL; }
    got = fread(b, 1, (size_t)n, f);
    fclose(f);
    b[got] = 0;
    /* 去掉 UTF-8 BOM，避免输出时出现不可见前缀 */
    if (got >= 3 && (unsigned char)b[0] == 0xEF && (unsigned char)b[1] == 0xBB
        && (unsigned char)b[2] == 0xBF) {
        memmove(b, b + 3, got - 2);
        got -= 3;
    }
    /* 老式 GBK 文本：转为 UTF-8 后再交给程序 */
    if (got > 0 && !zhc_utf8_ok((const unsigned char*)b, got)) {
        int wl = MultiByteToWideChar(936, 0, b, (int)got, NULL, 0);
        if (wl > 0) {
            wchar_t* w = (wchar_t*)malloc(sizeof(wchar_t) * (size_t)wl);
            if (w) {
                int ul;
                MultiByteToWideChar(936, 0, b, (int)got, w, wl);
                ul = WideCharToMultiByte(CP_UTF8, 0, w, wl, NULL, 0, NULL, NULL);
                if (ul > 0) {
                    char* u = (char*)malloc((size_t)ul + 1);
                    if (u) {
                        WideCharToMultiByte(CP_UTF8, 0, w, wl, u, ul, NULL, NULL);
                        u[ul] = 0;
                        free(b);
                        free(w);
                        return u;
                    }
                }
                free(w);
            }
        }
    }
    return b;
}

static int zhc_write_file(const char* path, const char* s, int append) {
    FILE* f = fopen(path, append ? "ab" : "wb");
    if (!f) return -1;
    if (!s) s = "";
    size_t n = strlen(s);
    size_t w = fwrite(s, 1, n, f);
    fclose(f);
    return (int)w;
}

static int zhc_file_exists(const char* path) {
    DWORD a = GetFileAttributesA(path);
    return (a != INVALID_FILE_ATTRIBUTES && !(a & FILE_ATTRIBUTE_DIRECTORY)) ? 1 : 0;
}

/* 数值/逻辑 临时转文本：8 槽环形缓冲，专供 写文件 / 写行 这类即用即弃的场景，调用方不得保存指针 */
static const char* zhc_tmp_i(int64_t v) {
    static char b[8][32];
    static int i = 0;
    i = (i + 1) & 7;
    sprintf_s(b[i], sizeof(b[i]), "%lld", (long long)v);
    return b[i];
}

static const char* zhc_tmp_d(double v) {
    static char b[8][64];
    static int i = 0;
    i = (i + 1) & 7;
    sprintf_s(b[i], sizeof(b[i]), "%.15g", v);
    return b[i];
}

static const char* zhc_tmp_b(int v) {
    return v ? "真" : "假";
}

/* 追加一行：内容后自动补换行，省掉手工拼接换行符 */
static int zhc_write_line(const char* path, const char* s) {
    FILE* f;
    size_t n, w, w2;
    if (!s) s = "";
    f = fopen(path, "ab");
    if (!f) return -1;
    n = strlen(s);
    w = fwrite(s, 1, n, f);
    w2 = fwrite("\n", 1, 1, f);
    fclose(f);
    return (int)(w + w2);
}

/* 文件字节数，失败返回 -1 */
static int64_t zhc_file_size(const char* path) {
    FILE* f = fopen(path, "rb");
    long sz;
    if (!f) return -1;
    fseek(f, 0, SEEK_END);
    sz = ftell(f);
    fclose(f);
    return (int64_t)sz;
}

static void zhc_free_text(const char* s) {
    if (s) free((void*)s);
}

/* ---- 文本处理：拼接 / 转文本 / 长度 / 比较 ---- */
static const char* zhc_dup(const char* s) {
    size_t n;
    char* r;
    if (!s) s = "";
    n = strlen(s);
    r = (char*)malloc(n + 1);
    if (!r) return "";
    memcpy(r, s, n + 1);
    return r;
}

static const char* zhc_concat(const char* a, const char* b) {
    size_t na, nb;
    char* r;
    if (!a) a = "";
    if (!b) b = "";
    na = strlen(a);
    nb = strlen(b);
    r = (char*)malloc(na + nb + 1);
    if (!r) return a;
    memcpy(r, a, na);
    memcpy(r + na, b, nb + 1);
    return r;
}

static const char* zhc_num2str(int64_t v) {
    char b[32];
    sprintf_s(b, sizeof(b), "%lld", (long long)v);
    return zhc_dup(b);
}

static const char* zhc_num2str_d(double v) {
    char b[64];
    sprintf_s(b, sizeof(b), "%.15g", v);
    return zhc_dup(b);
}

static const char* zhc_bool2str(int v) {
    return zhc_dup(v ? "真" : "假");
}

static int64_t zhc_textlen(const char* s) {
    int n;
    if (!s) return 0;
    n = MultiByteToWideChar(CP_UTF8, 0, s, -1, NULL, 0);
    return n > 0 ? (int64_t)(n - 1) : 0;
}

static int zhc_text_eq(const char* a, const char* b) {
    if (!a) a = "";
    if (!b) b = "";
    return strcmp(a, b) == 0 ? 1 : 0;
}

/* ---- 命令行参数（宽字符读入后转 UTF-8） ---- */
static int zhc_argc_n = 0;
static char** zhc_argv = NULL;

static void zhc_init_args(void) {
    LPWSTR* w = CommandLineToArgvW(GetCommandLineW(), &zhc_argc_n);
    if (!w || zhc_argc_n <= 0) { zhc_argc_n = 0; return; }
    zhc_argv = (char**)malloc(sizeof(char*) * (size_t)zhc_argc_n);
    for (int i = 0; i < zhc_argc_n; i++) {
        int n = WideCharToMultiByte(CP_UTF8, 0, w[i], -1, NULL, 0, NULL, NULL);
        char* b = (char*)malloc((size_t)(n > 0 ? n : 1));
        if (n > 0) WideCharToMultiByte(CP_UTF8, 0, w[i], -1, b, n, NULL, NULL);
        else b[0] = 0;
        zhc_argv[i] = b;
    }
    LocalFree(w);
}

static const char* zhc_arg(int i) {
    if (!zhc_argv || i < 0 || i >= zhc_argc_n) return "";
    return zhc_argv[i];
}
'''

class Compiler:
    def __init__(self, tokens):
        global _定位锚, _语句锚
        self.toks = tokens
        self.p = 0
        self.lines = []           # main 函数体 C 行
        self.funcs = []           # FuncSig 列表（定义顺序）
        self.func_bodies = {}     # cname -> [C 行]
        self.scopes = [{}]        # 名字 -> (cname, 类型)
        self.var_seq = 0
        self.label_seq = 0
        self.cur_func = None
        self.cur_buf = self.lines
        # 同一进程内可能多次编译（LSP 复用），每次编译重置定位锚，避免上一轮残留
        _定位锚 = tokens[0] if tokens else None
        _语句锚 = tokens[0] if tokens else None

    # ---------------- 词法辅助
    def peek(self, k=0):
        t = self.toks[min(self.p + k, len(self.toks) - 1)]
        if k == 0:
            global _定位锚
            _定位锚 = t
        return t

    def next(self):
        t = self.toks[self.p]
        self.p += 1
        return t

    def is_kw(self, val, k=0):
        t = self.peek(k)
        return t.kind == "KW" and t.val == val

    def accept_kw(self, val):
        if self.is_kw(val):
            self.p += 1
            return True
        return False

    def expect_kw(self, val):
        if not self.accept_kw(val):
            t = self.peek()
            raise 编译错误(f"第 {t.line} 行：[E204] 此处应为「{val}」，实际是 {t.val!r}",
                         码="E204", 行=t.line, 列=t.col,
                         期望=f"关键字「{val}」", 实际=f"{t.val!r}" if t.val else "空")

    def is_op(self, val, k=0):
        t = self.peek(k)
        return t.kind == "OP" and t.val == val

    def accept_op(self, val):
        if self.is_op(val):
            self.p += 1
            return True
        return False

    def expect_op(self, val):
        if not self.accept_op(val):
            t = self.peek()
            raise 编译错误(f"第 {t.line} 行：[E204] 此处应为「{val}」，实际是 {t.val!r}",
                         码="E204", 行=t.line, 列=t.col,
                         期望=f"符号「{val}」", 实际=f"{t.val!r}" if t.val else "空")

    def expect_id(self):
        t = self.peek()
        if t.kind != "ID":
            if t.kind == "KW":
                _n = t.val
                if _n in TYPE_KW:
                    raise 编译错误(
                        f"第 {t.line} 行：[E012] 变量名不能与类型名「{_n}」相同，"
                        f"请改名（如「{_n}值」「我的{_n}」）",
                        码="E012", 行=t.line, 列=t.col, 期望="标识符（非类型名）", 实际=f"类型名「{_n}」")
                if _n in BUILTINS:
                    raise 编译错误(
                        f"第 {t.line} 行：[E011] 变量名不能与内置函数「{_n}」相同，"
                        f"请改名（如「{_n}值」「我的{_n}」）",
                        码="E011", 行=t.line, 列=t.col, 期望="标识符（非内置函数名）", 实际=f"内置函数名「{_n}」")
                raise 编译错误(
                    f"第 {t.line} 行：[E010] 变量名不能与关键字「{_n}」相同，"
                    f"请改名（如「{_n}值」「我的{_n}」）",
                    码="E010", 行=t.line, 列=t.col, 期望="标识符（非关键字）", 实际=f"关键字「{_n}」")
            raise 编译错误(f"第 {t.line} 行：[E001] 此处应为标识符，实际是 {t.val!r}",
                         码="E001", 行=t.line, 列=t.col, 期望="标识符", 实际=f"{t.val!r}")
        self.p += 1
        return t.val

    def expect_type(self):
        t = self.peek()
        if t.kind == "KW" and t.val in TYPE_KW:
            self.p += 1
            return TYPE_KW[t.val]
        raise 编译错误(f"第 {t.line} 行：[E205] 此处应为类型（整数/浮点/文本/逻辑），实际是 {t.val!r}",
                     码="E205", 行=t.line, 列=t.col,
                     期望="类型（整数/浮点/文本/逻辑）", 实际=f"{t.val!r}")

    # ---------------- 作用域
    def push_scope(self):
        self.scopes.append({})

    def pop_scope(self):
        self.scopes.pop()

    def declare(self, name, typ):
        self.var_seq += 1
        cname = f"v{self.var_seq}"
        self.scopes[-1][name] = (cname, typ)
        return cname

    def lookup(self, name, line):
        for sc in reversed(self.scopes):
            if name in sc:
                return sc[name]
        _可见 = []
        for sc in self.scopes:
            _可见.extend(sc.keys())
        _候选 = difflib.get_close_matches(name, _可见, n=3, cutoff=0.5)
        _提示 = ("，最接近的是 " + "、".join(f"「{c}」" for c in _候选)) if _候选 else ""
        raise 编译错误(
            f"第 {line} 行：[E301] 未定义的变量「{name}」，请先用 定义 语句声明"
            f"（注意全角/半角与繁简写法）{_提示}",
            码="E301", 行=line, 列=_列(line),
            期望="已声明的变量", 实际=f"未定义的「{name}」")

    def new_label(self, tag):
        self.label_seq += 1
        return f"{tag}{self.label_seq}"

    def emit(self, line=""):
        self.cur_buf.append("    " + line if line else "")

    # ---------------- 程序结构
    def scan_signatures(self):
        """第一遍：收集函数签名，供前置声明与调用检查。"""
        i = 0
        toks = self.toks
        while i < len(toks):
            t = toks[i]
            if t.kind == "KW" and t.val == "函数":
                j = i + 1
                if j >= len(toks) or toks[j].kind != "ID":
                    raise 编译错误(f"第 {t.line} 行：[E207] 函数名缺失：函数 后面必须紧跟函数名，例如 函数 相加(甲:整数) 返回 整数",
                          码="E207", 行=t.line, 列=t.col, 期望="函数名", 实际=repr(t.val))
                name = toks[j].val
                j += 1
                if j >= len(toks) or not (toks[j].kind == "OP" and toks[j].val == "("):
                    raise 编译错误(f"第 {t.line} 行：[E208] 函数参数列表缺失：函数名后面必须紧跟半角括号，例如 相加()",
                          码="E208", 行=t.line, 列=t.col)
                j += 1
                params = []
                if not (toks[j].kind == "OP" and toks[j].val == ")"):
                    while True:
                        if toks[j].kind != "ID":
                            raise 编译错误(f"第 {t.line} 行：[E014] 参数名非法：参数位必须是标识符（不能是数字、关键字或运算符），例如 (甲:整数)",
                          码="E014", 行=t.line, 列=t.col)
                        pname = toks[j].val
                        j += 1
                        if not (toks[j].kind == "OP" and toks[j].val == ":"):
                            raise 编译错误(f"第 {t.line} 行：[E210] 参数缺少类型标注：每个参数写成 名字:类型，例如 (甲:整数)",
                              码="E210", 行=t.line, 列=t.col)
                        j += 1
                        if not (toks[j].kind == "KW" and toks[j].val in TYPE_KW):
                            raise 编译错误(f"第 {t.line} 行：[E211] 参数类型非法：类型须为 整数／浮点／文本／逻辑（扩展类型 字节／无符号／指针 同样合法）",
                              码="E211", 行=t.line, 列=t.col)
                        ptype = TYPE_KW[toks[j].val]
                        j += 1
                        params.append((pname, ptype))
                        if toks[j].kind == "OP" and toks[j].val == ",":
                            j += 1
                            continue
                        break
                if not (toks[j].kind == "OP" and toks[j].val == ")"):
                    raise 编译错误(f"第 {t.line} 行：[E209] 参数列表未闭合：缺少右半角括号 )",
                          码="E209", 行=t.line, 列=t.col)
                j += 1
                ret = None
                if toks[j].kind == "KW" and toks[j].val == "返回":
                    j += 1
                    if not (toks[j].kind == "KW" and toks[j].val in TYPE_KW):
                        raise 编译错误(f"第 {t.line} 行：[E212] 返回类型非法：返回 后面必须跟合法类型，例如 返回 整数",
                          码="E212", 行=t.line, 列=t.col)
                    ret = TYPE_KW[toks[j].val]
                sig = FuncSig(name, params, ret)
                sig.line = t.line
                sig.col = t.col
                if i > 0 and toks[i - 1].kind == "KW" and toks[i - 1].val == "外部":
                    # 外部函数：直接使用 C 侧原始符号名（需为 ASCII 合法标识符）
                    sig.extern = True
                    sig.cname = name
                else:
                    sig.cname = f"f{len(self.funcs) + 1}"
                self.funcs.append(sig)
            i += 1
        # 重名检查
        seen = set()
        for f in self.funcs:
            if f.name in seen:
                raise 编译错误(
                    f"第 {f.line} 行：[E305] 函数「{f.name}」重复定义，同一个函数名只能定义一次，请改名或删除其中一个",
                    码="E305", 行=f.line, 列=f.col)
            seen.add(f.name)

    def find_func(self, name):
        for f in self.funcs:
            if f.name == name:
                return f
        return None

    def compile(self):
        self.scan_signatures()
        self.parse_block(stop=set())
        if self.peek().kind != "EOF":
            t = self.peek()
            raise 编译错误(f"第 {t.line} 行：[E213] 多余内容 {t.val!r}：此处已超出可归属的语句结构，请检查是否缺少关键字或括号",
                          码="E213", 行=t.line, 列=t.col)
        return self.assemble()

    # ---------------- 语句
    def parse_block(self, stop):
        while True:
            t = self.peek()
            if t.kind == "EOF":
                if stop:
                    raise 编译错误(f"[E201] 第 {t.line} 行附近：文件在块结束前到达末尾，缺少「结束」：每个 如果／否则如果／当／循环／函数 块都必须有配对的「结束」",
                          码="E201", 行=t.line, 列=t.col, 期望="结束", 实际="文件末尾")
                return
            if t.kind == "KW" and t.val in stop:
                return
            if t.kind == "KW" and t.val == "结束":
                # 无对应块的孤立结束
                raise 编译错误(f"第 {t.line} 行：[E206] 多余的「结束」：这里没有与之配对的 如果／当／循环／函数 块",
                          码="E206", 行=t.line, 列=t.col)
            self.parse_stmt()

    def parse_stmt(self):
        global _语句锚
        t = self.peek()
        _语句锚 = t
        if t.kind == "KW":
            v = t.val
            if v in BUILTINS:
                self.stmt_call()
                return
            if v == "外部":
                return self.stmt_extern()
            if v == "定义":
                return self.stmt_define()
            if v == "设":
                return self.stmt_assign()
            if v == "输出":
                return self.stmt_output()
            if v == "如果":
                return self.stmt_if()
            if v == "当":
                return self.stmt_while()
            if v == "循环":
                return self.stmt_for()
            if v == "函数":
                return self.stmt_func()
            if v == "返回":
                return self.stmt_return()
            raise 编译错误(f"第 {t.line} 行：[E214] 此处不应出现关键字「{v}」：该关键字不能作为语句开头",
                          码="E214", 行=t.line, 列=t.col)
        if t.kind == "ID" and self.is_op("(", 1):
            self.stmt_call()
            return
        raise 编译错误(f"第 {t.line} 行：[E202] 无法识别的语句起始 {t.val!r}：语句须以 定义／设／输出／输入／如果／当／循环／函数／返回 等关键字开头，或是一个已知的函数调用",
                          码="E202", 行=t.line, 列=t.col, 实际=repr(t.val))

    def stmt_define(self):
        line = self.next().line
        name = self.expect_id()
        self.expect_kw("为")
        typ = self.expect_type()
        cname = self.declare(name, typ)
        if self.at_stmt_boundary():
            # 允许只声明不给初值（系统编程里常先声明后填充），统一按零值初始化
            zero = {"int": "0", "double": "0.0", "str": '""', "bool": "0",
                    "u8": "0", "u64": "0", "ptr": "((void*)0)"}[typ]
            self.emit(f"{C_TYPE[typ]} {cname} = {zero};")
            return
        code, etyp = self.parse_expr()
        if typ != etyp:
            code = self.cast(code, etyp, typ)
        self.emit(f"{C_TYPE[typ]} {cname} = {code};")

    STMT_KW = {"定义", "设", "输出", "如果", "当", "循环", "函数",
               "返回", "结束", "外部", "否则", "否则如果"}

    def at_stmt_boundary(self):
        t = self.peek()
        if t.kind == "EOF":
            return True
        return t.kind == "KW" and t.val in self.STMT_KW

    def stmt_assign(self):
        line = self.next().line
        name = self.expect_id()
        self.expect_kw("为")
        cname, typ = self.lookup(name, line)
        code, etyp = self.parse_expr()
        if typ != etyp:
            code = self.cast(code, etyp, typ)
        self.emit(f"{cname} = {code};")

    def stmt_output(self):
        line = self.next().line
        parts = [self.parse_expr()]
        while True:
            if self.accept_op(","):
                parts.append(self.parse_expr())
                continue
            t = self.peek()
            if t.kind in ("INT", "FLT", "STR") or (t.kind == "ID") or (t.kind == "OP" and t.val in ("(", "-")):
                parts.append(self.parse_expr())
                continue
            break
        for code, typ in parts:
            if typ == "int":
                self.emit(f'printf("%lld", (long long)({code}));')
            elif typ == "double":
                self.emit(f'printf("%g", (double)({code}));')
            elif typ == "str":
                self.emit(f'printf("%s", (const char*)({code}));')
            elif typ == "u8":
                self.emit(f'printf("%lld", (long long)(unsigned char)({code}));')
            elif typ == "u64":
                self.emit(f'printf("%llu", (unsigned long long)({code}));')
            elif typ == "ptr":
                self.emit(f'printf("%s", zhc_addr((uintptr_t)({code})));')
            else:
                self.emit(f'printf("%s", ({code}) ? "\\xe7\\x9c\\x9f" : "\\xe5\\x81\\x87");')
        self.emit('printf("\\n");')

    def stmt_if(self):
        line = self.next().line
        cond, _ = self.parse_expr()
        self.expect_kw("则")
        self.emit(f"if ({cond}) {{")
        self.parse_block(stop={"否则如果", "否则", "结束"})
        self.emit("}")
        while self.is_kw("否则如果"):
            self.next()
            cond2, _ = self.parse_expr()
            self.expect_kw("则")
            self.emit(f"else if ({cond2}) {{")
            self.parse_block(stop={"否则如果", "否则", "结束"})
            self.emit("}")
        if self.accept_kw("否则"):
            self.emit("else {")
            self.parse_block(stop={"结束"})
            self.emit("}")
        self.expect_kw("结束")

    def 中文名(self, cname):
        """由 C 名反查源码里的中文变量名，仅用于报错信息。"""
        for sc in reversed(self.scopes):
            for name, (c, _typ) in sc.items():
                if c == cname:
                    return name
        return cname

    def stmt_while(self):
        _起 = self.next()
        line = _起.line
        cond, _ = self.parse_expr()
        self.expect_kw("则")
        # 静态检查：条件变量必须在循环体内被改写，否则一定是死循环
        需检查 = []
        if re.search(r"(<=|>=|==|!=|(?<![<>])<(?![<>=])|(?<![<>])>(?![<>=]))", cond):
            需检查 = sorted(set(re.findall(r"\bv\d+\b", cond)))
        起位置 = len(self.cur_buf)
        self.emit(f"while ({cond}) {{")
        self.parse_block(stop={"结束"})
        self.emit("}")
        if 需检查:
            循环体 = "\n".join(self.cur_buf[起位置:])
            有改写 = False
            for v in 需检查:
                模式 = re.compile(
                    rf"\b{v}\b\s*(?:\+=|-=|\*=|/=|%=|(?<![=!<>])=(?!=))"
                    rf"|(?:\+\+|--)\s*\b{v}\b|\b{v}\b\s*(?:\+\+|--)")
                if 模式.search(循环体):
                    有改写 = True
                    break
            if not 有改写:
                名 = "、".join(f"「{self.中文名(v)}」" for v in 需检查)
                raise 编译错误(
                    f"第 {line} 行：[E304] 当循环的条件变量 {名} 在循环体内从未被修改，会无限循环；"
                    f"请在循环体内改写它（如 设 序 为 序 + 1），或改用 循环 序 从 … 到 … 步 …",
                    码="E304", 行=line, 列=_起.col)
        self.expect_kw("结束")

    def stmt_for(self):
        line = self.next().line
        name = self.expect_id()
        self.expect_kw("从")
        e_from, _ = self.parse_expr()
        self.expect_kw("到")
        e_to, _ = self.parse_expr()
        if self.accept_kw("步"):
            e_step, _ = self.parse_expr()
        else:
            e_step = ("1LL", "int")
        self.emit("{")
        self.push_scope()
        cname = self.declare(name, "int")
        self.emit(f"{C_TYPE['int']} _b = {e_from}, _e = {e_to}, _s = {e_step};")
        self.emit(f"for ({C_TYPE['int']} {cname} = _b; _s > 0 ? {cname} <= _e : {cname} >= _e; {cname} += _s) {{")
        self.parse_block(stop={"结束"})
        self.emit("}")
        self.pop_scope()
        self.emit("}")
        self.expect_kw("结束")

    def stmt_func(self):
        line = self.next().line
        name = self.expect_id()
        sig = self.find_func(name)
        # 跳过签名部分（已在第一遍解析过）
        self.expect_op("(")
        if not self.is_op(")"):
            while True:
                self.expect_id()
                self.expect_op(":")
                self.expect_type()
                if self.accept_op(","):
                    continue
                break
        self.expect_op(")")
        if self.accept_kw("返回"):
            self.expect_type()

        saved_buf, saved_scopes, saved_func = self.cur_buf, self.scopes, self.cur_func
        body = []
        self.cur_buf = body
        self.scopes = [{}]
        self.cur_func = sig
        self.push_scope()
        params = []
        for pname, ptype in sig.params:
            cname = self.declare(pname, ptype)
            params.append(f"{C_TYPE[ptype]} {cname}")
        self.parse_block(stop={"结束"})
        self.cur_buf, self.scopes, self.cur_func = saved_buf, saved_scopes, saved_func
        self.func_bodies[sig.cname] = (sig, ",".join(params) or "void", body)
        self.expect_kw("结束")

    def stmt_return(self):
        line = self.next().line
        if self.cur_func is None:
            raise 编译错误(f"第 {line} 行：[E306] 「返回」只能用于函数内部：顶层代码没有可返回的函数",
                          码="E306", 行=line, 列=_列(line))
        t = self.peek()
        if t.kind == "KW" and (t.val in ("结束", "否则") or t.val in TYPE_KW):
            self.emit("return;")
            return
        code, etyp = self.parse_expr()
        want = self.cur_func.ret
        if want and etyp != want:
            code = self.cast(code, etyp, want)
        self.emit(f"return {code};")

    def stmt_call(self):
        code, _ = self.parse_expr()
        self.emit(f"{code};")

    def stmt_extern(self):
        """外部函数声明：外部 函数 GetTickCount64() 返回 整数

        仅登记签名（第一遍扫描时已完成），此处校验并消耗记号；
        C 侧声明由 assemble() 统一生成，符号名必须是 ASCII 标识符。
        """
        line = self.next().line          # 消费「外部」
        self.expect_kw("函数")
        name = self.expect_id()
        self.expect_op("(")
        if not self.is_op(")"):
            while True:
                self.expect_id()
                self.expect_op(":")
                self.expect_type()
                if self.accept_op(","):
                    continue
                break
        self.expect_op(")")
        if self.accept_kw("返回"):
            self.expect_type()
        sig = self.find_func(name)
        if sig is None or not sig.extern:
            raise 编译错误(f"第 {line} 行：[E312] 外部函数「{name}」签名登记失败：外部 函数 声明须与第一遍解析一致（名字、参数、返回类型都要能重新识别）",
                          码="E312", 行=line, 列=_列(line))
        if not re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", sig.cname):
            raise 编译错误(
                f"第 {line} 行：[E313] 外部函数名必须是 ASCII 标识符（如 MessageBoxW / GetTickCount64）：C 符号名不能含中文",
                码="E313", 行=line, 列=_列(line))

    def parse_builtin(self, name, line):
        lo, hi, gen = BUILTINS[name]
        self.expect_op("(")
        args = []
        if not self.is_op(")"):
            while True:
                args.append(self.parse_expr())
                if self.accept_op(","):
                    continue
                break
        self.expect_op(")")
        if not (lo <= len(args) <= hi):
            raise 编译错误(
                f"第 {line} 行：[E303] 内置函数「{name}」需要 {lo if lo == hi else str(lo) + '~' + str(hi)} 个参数，实际 {len(args)} 个（运行 --api 查看该函数用法）",
                码="E303", 行=line, 列=_列(line),
                期望=f"{lo if lo == hi else str(lo) + '~' + str(hi)} 个参数", 实际=f"{len(args)} 个参数")
        return gen(args)

    # ---------------- 表达式（Pratt 风格分层）
    def parse_expr(self):
        return self.parse_or()

    def parse_or(self):
        code, typ = self.parse_and()
        while self.accept_kw("或"):
            rc, rt = self.parse_and()
            code = f"(({code}) || ({rc}))"
            typ = "bool"
        return code, typ

    def parse_and(self):
        code, typ = self.parse_not()
        while self.accept_kw("且"):
            rc, rt = self.parse_not()
            code = f"(({code}) && ({rc}))"
            typ = "bool"
        return code, typ

    def parse_not(self):
        if self.accept_kw("非"):
            c, _ = self.parse_not()
            return f"(!({c}))", "bool"
        return self.parse_cmp()

    def parse_cmp(self):
        left, lt = self.parse_bitor()
        t = self.peek()
        if t.kind == "OP" and t.val in ("<", ">", "<=", ">=", "==", "!="):
            op = self.next().val
            right, rt = self.parse_bitor()
            if lt == "str" and rt == "str":
                if op == "==":
                    return f"(strcmp({left},{right}) == 0)", "bool"
                if op == "!=":
                    return f"(strcmp({left},{right}) != 0)", "bool"
                raise 编译错误(f"第 {t.line} 行：[E310] 文本仅支持 == 与 != 比较：其他比较请先取 长度 或转成数字后再比较",
                          码="E310", 行=t.line, 列=t.col)
            return f"(({left}) {op} ({right}))", "bool"
        return left, lt

    # ---- 位运算层（C 优先级：| < ^ < & < 移位），供系统级编程使用
    def parse_bitor(self):
        code, typ = self.parse_bitxor()
        while self.accept_kw("位或"):
            rc, _ = self.parse_bitxor()
            code = f"(({code}) | ({rc}))"
        return code, typ

    def parse_bitxor(self):
        code, typ = self.parse_bitand()
        while self.accept_kw("位异或"):
            rc, _ = self.parse_bitand()
            code = f"(({code}) ^ ({rc}))"
        return code, typ

    def parse_bitand(self):
        code, typ = self.parse_shift()
        while self.accept_kw("位与"):
            rc, _ = self.parse_shift()
            code = f"(({code}) & ({rc}))"
        return code, typ

    def parse_shift(self):
        code, typ = self.parse_add()
        while True:
            if self.accept_kw("左移"):
                c, _ = self.parse_add()
                code = f"((uint64_t)({code}) << (uint64_t)({c}))"
                typ = "u64"
                continue
            if self.accept_kw("右移"):
                c, _ = self.parse_add()
                code = f"((uint64_t)({code}) >> (uint64_t)({c}))"
                typ = "u64"
                continue
            break
        return code, typ

    def parse_add(self):
        code, typ = self.parse_mul()
        while True:
            t = self.peek()
            if t.kind == "OP" and t.val in ("+", "-"):
                op = self.next().val
                rc, rt = self.parse_mul()
                if typ == "str" or rt == "str":
                    raise 编译错误(f"第 {t.line} 行：[E311] 文本不支持算术运算，请用逗号分隔输出：文本拼接请改用 连接 或在 输出 里用逗号分隔",
                          码="E311", 行=t.line, 列=t.col)
                typ = "double" if "double" in (typ, rt) else "int"
                code = f"(({code}) {op} ({rc}))"
                continue
            break
        return code, typ

    def parse_mul(self):
        code, typ = self.parse_unary()
        while True:
            t = self.peek()
            if t.kind == "OP" and t.val in ("*", "/", "%"):
                op = self.next().val
                rc, rt = self.parse_unary()
                if typ == "str" or rt == "str":
                    raise 编译错误(f"第 {t.line} 行：[E311] 文本不支持算术运算，请用逗号分隔输出：文本拼接请改用 连接 或在 输出 里用逗号分隔",
                          码="E311", 行=t.line, 列=t.col)
                typ = "double" if "double" in (typ, rt) else "int"
                code = f"(({code}) {op} ({rc}))"
                continue
            break
        return code, typ

    def parse_unary(self):
        if self.accept_op("-"):
            c, t = self.parse_unary()
            return f"(-({c}))", t
        if self.accept_kw("取反"):
            c, _ = self.parse_unary()
            return f"(~(uint64_t)({c}))", "u64"
        return self.parse_primary()

    def parse_primary(self):
        t = self.peek()
        if t.kind == "INT":
            self.next()
            return f"{t.val}LL", "int"
        if t.kind == "FLT":
            self.next()
            return t.val, "double"
        if t.kind == "STR":
            self.next()
            return c_string(t.val), "str"
        if t.kind == "KW" and t.val in ("真", "假"):
            self.next()
            return ("1", "bool") if t.val == "真" else ("0", "bool")
        if t.kind == "KW" and t.val == "空":
            self.next()
            return "((void*)0)", "ptr"
        if t.kind == "KW" and t.val in BUILTINS:
            self.next()
            return self.parse_builtin(t.val, t.line)
        if t.kind == "ID":
            self.next()
            if self.is_op("("):
                if t.val in BUILTINS:
                    return self.parse_builtin(t.val, t.line)
                return self.parse_call(t.val, t.line)
            cname, typ = self.lookup(t.val, t.line)
            return cname, typ
        if self.is_op("("):
            self.next()
            c, typ = self.parse_expr()
            self.expect_op(")")
            return f"({c})", typ
        raise 编译错误(f"第 {t.line} 行：[E203] 表达式处出现意外的 {t.val!r}：这里应是一个值（数字、文本、变量名或函数调用）",
                          码="E203", 行=t.line, 列=t.col, 期望="值或函数调用", 实际=repr(t.val))

    def parse_call(self, name, line):
        sig = self.find_func(name)
        if sig is None:
            _候选 = difflib.get_close_matches(
                name, list(BUILTINS) + [f.name for f in self.funcs], n=3, cutoff=0.5)
            _提示 = ("，最接近的是 " + "、".join(f"「{c}」" for c in _候选)) if _候选 else ""
            raise 编译错误(
                f"第 {line} 行：[E302] 未定义的函数「{name}」{_提示}。"
                f"本语言共有 {len(BUILTINS)} 个内置函数，运行 --api 可查完整手册；"
                f"自定义函数须先用 函数 名字（参数）…结束 定义",
                    码="E302", 行=line, 列=_列(line),
                    期望="已定义的函数", 实际=f"未定义的「{name}」")
        self.expect_op("(")
        args = []
        if not self.is_op(")"):
            while True:
                ac, at = self.parse_expr()
                args.append((ac, at))
                if self.accept_op(","):
                    continue
                break
        self.expect_op(")")
        if len(args) != len(sig.params):
            raise 编译错误(f"第 {line} 行：[E303] 函数「{name}」需要 {len(sig.params)} 个参数，实际 {len(args)} 个：请按函数定义时的参数个数与顺序传参",
                          码="E303", 行=line, 列=_列(line),
                          期望=f"{len(sig.params)} 个参数", 实际=f"{len(args)} 个参数")
        final = []
        for (ac, at), (pname, ptype) in zip(args, sig.params):
            if at != ptype:
                ac = self.cast(ac, at, ptype)
            final.append(ac)
        return f"{sig.cname}({','.join(final)})", (sig.ret or "void")

    def cast(self, code, frm, to):
        if frm == to:
            return code
        # 隐式转换没有自己的 token，定位到当前语句起始（退回最近读取的记号）
        _a = _定位()
        _行 = _a.line if _a is not None else 0
        _列 = _a.col if _a is not None else 0
        if frm == "void":
            raise 编译错误(
                f"第 {_行} 行：[E307] 无返回值函数不能作为表达式使用：它没有返回值，请单独调用一行",
                码="E307", 行=_行, 列=_列, 期望="有返回值的表达式", 实际="无返回值（void）")
        if to == "double":
            return f"((double)({code}))"
        if to == "bool":
            return f"(({code}) != 0)"
        if to == "int":
            if frm == "ptr":
                return f"((int64_t)(intptr_t)({code}))"
            return f"((int64_t)({code}))"
        if to == "u64":
            if frm == "ptr":
                return f"((uint64_t)(uintptr_t)({code}))"
            return f"((uint64_t)({code}))"
        if to == "u8":
            return f"((uint8_t)({code}))"
        if to == "ptr":
            if frm in ("int", "u64", "u8", "bool"):
                return f"((void*)(intptr_t)({code}))"
            return f"((void*)({code}))"
        if to == "str":
            raise 编译错误(
                f"第 {_行} 行：[E309] 只有文本可以赋给文本类型（指针需转文本请用「格式化地址」）",
                码="E309", 行=_行, 列=_列, 期望="文本", 实际=frm)
        raise 编译错误(
            f"第 {_行} 行：[E308] 无法把 {frm} 转换为 {to}：请显式改用兼容类型，或先转成 整数／浮点 再转换",
            码="E308", 行=_行, 列=_列, 期望=to, 实际=frm)

    # ---------------- 装配
    def assemble(self):
        out = []
        out.append("/* 由 zhc 中文编译器生成，请勿手工修改 */")
        out.append("#include <stdio.h>")
        out.append("#include <stdint.h>")
        out.append("#include <string.h>")
        out.append("#include <stdlib.h>")
        out.append("#include <windows.h>")
        out.append("")
        out.append('#pragma comment(lib, "kernel32.lib")')
        out.append('#pragma comment(lib, "user32.lib")')
        out.append('#pragma comment(lib, "shell32.lib")')
        out.append(ZHC_RUNTIME)
        out.append("")
        for sig in self.funcs:
            ret = C_TYPE[sig.ret] if sig.ret else "void"
            params = ", ".join(f"{C_TYPE[t]} a{i}" for i, (_, t) in enumerate(sig.params)) or "void"
            if sig.extern:
                out.append(f"extern {ret} {sig.cname}({params});")
            else:
                out.append(f"static {ret} {sig.cname}({params});")
        out.append("")
        for sig in self.funcs:
            entry = self.func_bodies.get(sig.cname)
            if entry is None:
                continue
            _, params, body = entry
            ret = C_TYPE[sig.ret] if sig.ret else "void"
            out.append(f"static {ret} {sig.cname}({params}) {{")
            if sig.ret and not any("return" in ln for ln in body):
                if sig.ret in ("int", "bool"):
                    default_val = "0"
                elif sig.ret == "double":
                    default_val = "0.0"
                else:
                    default_val = '""'
                out.append("    return " + default_val + ";")
            out.extend(body)
            out.append("}")
            out.append("")
        out.append("int main(void) {")
        out.append("    zhc_init_args();")
        out.append("    SetConsoleOutputCP(65001);")
        out.append("    SetConsoleCP(65001);")
        out.extend(self.lines)
        out.append("    return 0;")
        out.append("}")
        return "\n".join(out)


def c_string(text):
    """把中文按 UTF-8 逐字节转成 C 转义串，规避编码差异。"""
    data = text.encode("utf-8")
    body = "".join(f"\\x{b:02x}" for b in data)
    return f'"{body}"'


# ---------------------------------------------------------------- 驱动

def find_vcvars():
    cands = [
        r"C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvars64.bat",
        r"C:\Program Files\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvars64.bat",
        r"C:\Program Files\Microsoft Visual Studio\2022\Community\VC\Auxiliary\Build\vcvars64.bat",
        r"C:\Program Files\Microsoft Visual Studio\2022\Professional\VC\Auxiliary\Build\vcvars64.bat",
        r"C:\Program Files\Microsoft Visual Studio\2022\Enterprise\VC\Auxiliary\Build\vcvars64.bat",
    ]
    for p in cands:
        if os.path.isfile(p):
            return p
    return None


def build(c_path, exe_path):
    """在 ASCII 临时目录中调用 cl 构建，规避中文路径与 cmd 引号转义问题。"""
    import tempfile
    import hashlib
    import shutil

    vcvars = find_vcvars()
    if not vcvars:
        raise 编译错误("[E901] 未找到 vcvars64.bat，请安装 Visual Studio Build Tools（或先设置 VSCMD 环境）",
                     码="E901", 行=0, 列=0, 类别="构建")

    tag = hashlib.md5(os.path.abspath(exe_path).encode("utf-8")).hexdigest()[:10]
    work = os.path.join(tempfile.gettempdir(), "zhc_build", tag)
    os.makedirs(work, exist_ok=True)

    shutil.copy(c_path, os.path.join(work, "prog.c"))
    bat = os.path.join(work, "build.bat")
    with open(bat, "w", encoding="mbcs", errors="replace") as f:
        f.write("@echo off\r\n")
        f.write(f'call "{vcvars}" >nul 2>&1\r\n')
        f.write(f'cd /d "{work}"\r\n')
        f.write("cl /nologo /utf-8 /O2 prog.c /Fe:prog.exe /link /SUBSYSTEM:CONSOLE\r\n")

    r = subprocess.run([bat], capture_output=True, text=True, encoding="mbcs", errors="replace")
    log = (r.stdout or "") + (r.stderr or "")
    out_exe = os.path.join(work, "prog.exe")
    if os.path.isfile(out_exe):
        shutil.copy(out_exe, exe_path)
        return True, log
    return False, log


def _杀进程树(pid):
    """按进程树强制结束。超时程序可能是 cmd/cl 的子孙进程，只 kill 直接子进程会留孤儿。"""
    if os.name == "nt":
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(pid)],
                       capture_output=True)
    else:
        try:
            os.kill(pid, 9)
        except OSError:
            pass


def _限时运行(cmd, 限时=20):
    """运行外部可执行文件，超时按进程树强杀。

    不用管道捕获输出：死循环程序会一直持有管道写端，一旦父进程被杀就会变成孤儿进程
    继续运行（实测可持续写盘数 MB）。让输出直接继承终端，wait 只等待进程本身，
    并在超时后 taskkill /T 连同子孙一并结束。
    """
    旗 = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    p = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, creationflags=旗)
    try:
        p.wait(timeout=限时)
    except subprocess.TimeoutExpired:
        _杀进程树(p.pid)
        try:
            p.wait(timeout=5)
        except subprocess.TimeoutExpired:
            pass
        return "超时", p.returncode
    return "结束", p.returncode


def main():
    ap = argparse.ArgumentParser(description="zhc 纯中文编程语言编译器（x86-64）")
    ap.add_argument("source", nargs="?", help="中文源码文件（.zc）")
    ap.add_argument("-o", "--output", default=None, help="输出 exe 路径")
    ap.add_argument("--emit-c", action="store_true", help="仅输出中间 C 代码")
    ap.add_argument("--run", action="store_true", help="编译后立即运行")
    ap.add_argument("--运行限时", type=int, default=20, dest="运行限时",
                    help="--run 时生成程序的最长运行秒数，超时按进程树强制终止（默认 20）")
    ap.add_argument("--keep-c", action="store_true", help="保留中间 C 文件")
    ap.add_argument("--api", action="store_true", help="打印系统级类型与内置函数手册")
    ap.add_argument("--诊断", action="store_true", dest="诊断",
                    help="只做词法与语法检查，以 JSON 输出诊断（供编辑器/LSP 使用）")
    args = ap.parse_args()

    if args.api:
        print(api_manual())
        return 0
    if not args.source:
        ap.error("需要提供源码文件，或使用 --api 查看内置 API 手册")

    # utf-8-sig：自动吞掉 UTF-8 BOM（记事本/部分编辑器默认写入），避免首字符报非法
    with open(args.source, "r", encoding="utf-8-sig") as f:
        src = f.read()

    try:
        tokens = Lexer(src).run()
        c_code = Compiler(tokens).compile()
    except 编译错误 as e:
        if args.诊断:
            # 结构化诊断：码/行/列/期望/实际 供 LSP 与智能体直接取用，消息键保留原措辞
            print(json.dumps({"ok": False, **e.转字典()}, ensure_ascii=False))
            return 1
        print(f"[编译失败] {e}", file=sys.stderr)
        return 1

    if args.诊断:
        print(json.dumps({"ok": True, "消息": "", "码": None, "行": None, "列": None,
                          "期望": None, "实际": None, "类别": None}, ensure_ascii=False))
        return 0

    if args.emit_c:
        print(c_code)
        return 0

    base = os.path.splitext(os.path.abspath(args.source))[0]
    c_path = base + ".gen.c"
    exe_path = os.path.abspath(args.output or (base + ".exe"))
    with open(c_path, "w", encoding="utf-8") as f:
        f.write(c_code)

    ok, log = build(c_path, exe_path)
    if not ok:
        print("[本地构建失败] 中间 C 代码已保留，便于定位：", c_path, file=sys.stderr)
        print(log, file=sys.stderr)
        return 2
    if not args.keep_c and os.path.isfile(c_path):
        os.remove(c_path)
    print(f"[编译成功] {exe_path}")

    if args.run:
        状态, 码 = _限时运行([exe_path], args.运行限时)
        if 状态 == "超时":
            print(f"[运行超时] 程序 {args.运行限时} 秒未结束，已按进程树强制终止"
                  f"（疑似死循环：当 条件 恒为真，或循环里漏写自增）", flush=True)
            return 1
        if 码 != 0:
            print(f"[运行崩溃] 程序返回码 {码}"
                  f"（0x{码 & 0xFFFFFFFF:08X}）", flush=True)
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
