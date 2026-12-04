#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""冒烟_定点化：验证预处理定点化三处判据「只停手、不改写」，并可逐位回退。

检查项（对应 方案/门禁_第2级_同起点消融_1.3.md 的 5 条改坏样本归因）：
  1a/1b  序16、78 型：`定义 X 为 整数 (系统节拍())` → 补回空格，不再插第二个类型词
  2a/2b  序62、69 型：`设 X 为 追加文件(a,b)` / `写文件(a,b)` 多参调用不再被剥外壳
  2c     正例保留：`设 X 为 释放文本(读文件(p))` 单参仍剥外壳（原有救活面不丢）
  3a     序75 型：`文件大小("取环境(PATH)")` 引号前是 `(` → 不再剥伪引号
  3b     正例保留：行首整句表达式连引号写 `"连接(a, 转文本(b))"` 仍剥
  4a     开关关：三处越界改写逐位复现（证明回退可达，不是把规则删了）
  4b     开关开/关 对「本就可编译」样本的编译结果一致（不引入新错误）
  5a     真实样本回放：L1 样本 16/62/69/75/78 预处理后编译 rc==0（原样 rc==0 前提）

不调模型，纯本地判定，秒级。用法：python 方案/工具/冒烟_定点化.py
"""
import os
import sys
import tempfile

BASE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(BASE))
sys.path.insert(0, os.path.join(ROOT, "智能"))

import zhc智能体 as Z  # noqa: E402

结果 = []


def 记(编号, 说明, 过, 证据=""):
    结果.append((编号, 说明, 过, 证据))
    print("[%s] %s %s %s" % ("PASS" if 过 else "FAIL", 编号, 说明, 证据))


def 跑(code, 开=True):
    旧 = Z.定点化开关
    Z.定点化开关 = 开
    try:
        return Z.语法预处理(code)
    finally:
        Z.定点化开关 = 旧


def 编译(code, 工作):
    p = os.path.join(工作, "冒烟_%d.zc" % (len(结果) + os.getpid()))
    open(p, "w", encoding="utf-8").write(code if code.endswith("\n") else code + "\n")
    try:
        return Z.编译源码(p)[0]
    finally:
        try:
            os.unlink(p)
        except OSError:
            pass


def 有重复类型词(文本):
    import re
    return re.search(r"为\s+(?:整数|浮点|文本|逻辑|字节|无符号|指针)\s+(?:整数|浮点|文本|逻辑|字节|无符号|指针)\b", 文本)


def main():
    # 1a / 1b —— 类型词与表达式粘连时只补空格
    s = 跑("定义 起始节拍 为 整数 (系统节拍())\n")
    # 粘连（无空格）写法必须补回空格；带空格写法原样保留——两种都只允许出现一个类型词
    记("1a", "序16 型只补空格不叠类型词",
       not 有重复类型词(s) and s == 跑("定义 起始节拍 为 整数(系统节拍())\n"),
       repr(s.strip()))
    s = 跑("定义 内存块 为 指针 (申请内存(16))\n")
    记("1b", "序78 型指针不叠类型词",
       not 有重复类型词(s) and s == 跑("定义 内存块 为 指针(申请内存(16))\n"),
       repr(s.strip()))

    # 2a / 2b / 2c —— 多参无返回函数不剥外壳，单参仍剥
    s = 跑('设 字节数 为 追加文件("log.txt", "第一次记录")\n')
    记("2a", "序62 型多参追加文件不剥外壳", "追加文件(" in s, repr(s.strip()))
    s = 跑('设 写入状态 为 写文件("out2.txt", "内容")\n')
    记("2b", "序69 型多参写文件不剥外壳", "写文件(" in s, repr(s.strip()))
    s = 跑("设 内容 为 释放文本(读文件(p))\n")
    记("2c", "正例保留：单参释放文本仍剥外壳", "释放文本(" not in s and "读文件(p)" in s, repr(s.strip()))

    # 3a / 3b —— 参数位上的引号串不剥，行首整句表达式仍剥
    s = 跑('设 path_len 为 文件大小("取环境(PATH)")\n')
    记("3a", "序75 型参数位引号不剥", '"取环境(PATH)"' in s, repr(s.strip()))
    s = 跑('"连接(内容, 转文本(年龄))"\n')
    记("3b", "正例保留：整句表达式连引号仍剥", '"连接(' not in s and "连接(" in s, repr(s.strip()))

    # 4a —— 开关关时逐位复现旧行为
    旧16 = 跑("定义 起始节拍 为 整数 (系统节拍())\n", 开=False)
    旧62 = 跑('设 字节数 为 追加文件("log.txt", "第一次记录")\n', 开=False)
    旧75 = 跑('设 path_len 为 文件大小("取环境(PATH)")\n', 开=False)
    回退可达 = bool(有重复类型词(旧16)) and ("追加文件(" not in 旧62) and ('"取环境(PATH)"' not in 旧75)
    记("4a", "开关关：三处越界改写逐位复现", 回退可达,
       "16=%r 62=%r 75=%r" % (旧16.strip(), 旧62.strip(), 旧75.strip()))

    # 4b —— 可编译样本：开/关结果一致且都能编译
    工作 = tempfile.mkdtemp(prefix="冒烟定点化_")
    正常 = '定义 n 为 整数 1\n输出 "值: ", n\n'
    开文本, 关文本 = 跑(正常, True), 跑(正常, False)
    记("4b", "可编译样本开/关结果一致且均编译通过",
       开文本 == 关文本 and 编译(开文本, 工作) == 0, repr(开文本.strip()))

    # 5a —— 五条真实样本回放：预处理后应能编译
    样本目录 = os.path.join(ROOT, "方案", "门禁数据", "样本_消融_L1")
    表 = {}
    if os.path.isdir(样本目录):
        表 = {int(f.split("_")[0]): f for f in os.listdir(样本目录) if f.endswith(".zc")}
    坏 = []
    for 序 in (16, 62, 69, 75, 78):
        if 序 not in 表:
            坏.append("%d(缺样本)" % 序)
            continue
        raw = open(os.path.join(样本目录, 表[序]), encoding="utf-8").read()
        原样 = Z.清洗代码(raw)
        if 编译(原样, 工作) != 0:
            坏.append("%d(原样本不过，不适用)" % 序)
            continue
        if 编译(跑(原样, True), 工作) != 0:
            坏.append("%d(仍被改坏)" % 序)
    记("5a", "五条改坏样本预处理后仍可编译", not 坏, "问题=" + (",".join(坏) if 坏 else "无"))

    过 = sum(1 for r in 结果 if r[2])
    败 = len(结果) - 过
    print("\n合计 %d 项：PASS %d / FAIL %d" % (len(结果), 过, 败))
    return 0 if 败 == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
