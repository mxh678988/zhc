# -*- coding: utf-8 -*-
"""自检：_拆嵌套写 / _补未定义路径 两条新规则。"""
import importlib.util
import os
import sys
import tempfile

sys.stdout.reconfigure(encoding="utf-8")

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location(
    "zagent", os.path.join(HERE, "智能", "zhc智能体.py"))
Z = importlib.util.module_from_spec(spec)
spec.loader.exec_module(Z)

通过 = 失败 = 0


def 查(标题, 实际, 期望含=None, 期望不含=None, 完全等于=None):
    global 通过, 失败
    ok = True
    if 完全等于 is not None and 实际 != 完全等于:
        ok = False
    if 期望含 and 期望含 not in 实际:
        ok = False
    if 期望不含 and 期望不含 in 实际:
        ok = False
    print(("PASS " if ok else "FAIL ") + 标题)
    if not ok:
        print("    实际:", repr(实际))
    通过 += ok
    失败 += (not ok)


# 1 拆嵌套写
查("写文件包写行 → 只留写行",
   Z._拆嵌套写("写文件(路径, 写行(路径, 内容))"),
   完全等于="写行(路径, 内容)")

查("写文件包追加文件 → 只留追加文件",
   Z._拆嵌套写("写文件(路径, 追加文件(路径, 内容))"),
   完全等于="追加文件(路径, 内容)")

查("普通写文件不动", Z._拆嵌套写('写文件("a.txt", "内容")'),
   完全等于='写文件("a.txt", "内容")')

# 2 补未定义路径
源码 = '定义 内容 为 文本 "表头"\n写行(路径, 内容)\n释放文本(内容)'
修好 = Z._补未定义路径(源码, set())
查("未定义 路径 → 补定义", 修好.splitlines()[0],
   完全等于='定义 路径 为 文本 "结果.txt"')

查("已定义 路径 → 不补",
   Z._补未定义路径('定义 路径 为 文本 "x.txt"\n写行(路径, "a")', set()),
   期望不含="结果.txt")

查("字面量首参 → 不补",
   Z._补未定义路径('写行("a.txt", "a")', set()),
   期望不含="定义 ")

# 2b 函数名归正与 if( 写法
查("长度( → 文本长度(", Z._函数归名('输出(长度(内容))'),
   完全等于='输出(文本长度(内容))')
查("文本长度 不被二次改写", Z._函数归名('输出(文本长度(内容))'),
   完全等于='输出(文本长度(内容))')
查("if(条件) → 如果 条件 则", Z._英式关键字("if(字符数 > 10)"),
   完全等于="如果 字符数 > 10 则")
查("while(条件) → 当 条件 则", Z._英式关键字("while(序 <= 5)"),
   完全等于="当 序 <= 5 则")

# 3 补完后能编译
临时 = os.path.join(tempfile.gettempdir(), "zhc_自检_路径.zc")
with open(临时, "w", encoding="utf-8") as f:
    f.write(修好 + '\n输出(内容)')
rc, log = Z.编译源码(临时)
查("补定义后编译通过", str(rc), 完全等于="0")
if rc != 0:
    print(log)

# 4 全量示例回归：确认清洗不误伤已有示例
示例目录 = os.path.join(HERE, "示例")
坏 = []
for 名 in sorted(os.listdir(示例目录)):
    if not 名.endswith(".zc") or "智能生成_" in 名:
        continue
    路径 = os.path.join(示例目录, 名)
    rc, log = Z.编译源码(路径)
    if rc != 0:
        坏.append((名, log.strip().splitlines()[-1] if log.strip() else ""))
查(f"示例回归（{len([n for n in os.listdir(示例目录) if n.endswith('.zc') and '智能生成_' not in n])} 个）",
   str(坏), 完全等于="[]")

print(f"\n合计：PASS {通过} / FAIL {失败}")
sys.exit(1 if 失败 else 0)
