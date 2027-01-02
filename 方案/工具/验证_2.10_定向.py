# -*- coding: utf-8 -*-
"""ZHC-LANG-2.10 定向验证：文本取值返回值的所有权真值（覆盖语义修复）。

背景：2.9 及以前 读文件行 / 取字符 / 切分段 返回共享的静态缓冲指针，
      下一次同类调用会就地覆盖上一次的返回值——程序不报错但输出错值。
2.10 改为生成侧统一包 zhc_dup 复制并登记所有权。

判据：每条用例须 ① --诊断 ok:true ② --run rc=0 ③ 输出逐行等于期望。

口径：ZHC-LANG-2.10 定向验证。用例与 2.9 定向验证互为补充，不替代 AB 全量门禁。
"""

import io
import json
import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ZHC = os.path.join(ROOT, "zhc.py")
PY = sys.executable
工作 = os.path.join(ROOT, "temp", "v210_定向")
报告 = os.path.join(ROOT, "方案", "门禁数据", "验证_2.10_定向_报告.json")


def 转(p):
    return p.replace("\\", "/")


def 跑(源码, 名):
    源 = os.path.join(工作, 名 + ".zc")
    io.open(源, "w", encoding="utf-8", newline="").write(源码.lstrip("\n"))
    d = subprocess.run([PY, ZHC, 源, "--诊断"], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", cwd=ROOT, timeout=300)
    诊断过 = '"ok": true' in (d.stdout or "")
    r = subprocess.run([PY, ZHC, 源, "--run"], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", cwd=ROOT, timeout=300)
    out = (r.stdout or "")
    if "[编译成功]" in out:
        out = out.split("[编译成功]")[0]
    行 = [x.strip() for x in out.strip().split("\n") if x.strip()]
    return 诊断过, r.returncode, 行, (d.stdout or "")[:400], (r.stderr or "")[:400]


def 主():
    os.makedirs(工作, exist_ok=True)
    os.makedirs(os.path.dirname(报告), exist_ok=True)

    甲 = os.path.join(工作, "甲.txt")
    乙 = os.path.join(工作, "乙.txt")
    io.open(甲, "w", encoding="utf-8", newline="").write("甲行内容")
    io.open(乙, "w", encoding="utf-8", newline="").write("乙行内容")
    A, B = 转(甲), 转(乙)

    用例 = [
        ("o01_读文件行双值正序", f'''
定义 甲 为 文本 读文件行("{A}", 0)
定义 乙 为 文本 读文件行("{B}", 0)
输出 甲
''', ["甲行内容"]),

        ("o02_读文件行双值逆序", f'''
定义 乙 为 文本 读文件行("{B}", 0)
定义 甲 为 文本 读文件行("{A}", 0)
输出 乙
''', ["乙行内容"]),

        ("o03_取字符双值", '''
定义 甲 为 文本 取字符("天地", 0)
定义 乙 为 文本 取字符("天地", 1)
输出 甲
''', ["天"]),

        ("o04_取字符八值首尾", '''
定义 s 为 文本 "天地玄黄宇宙洪荒"
定义 c0 为 文本 取字符(s, 0)
定义 c1 为 文本 取字符(s, 1)
定义 c2 为 文本 取字符(s, 2)
定义 c3 为 文本 取字符(s, 3)
定义 c4 为 文本 取字符(s, 4)
定义 c5 为 文本 取字符(s, 5)
定义 c6 为 文本 取字符(s, 6)
定义 c7 为 文本 取字符(s, 7)
输出 c0
输出 c7
''', ["天", "荒"]),

        ("o05_取字符十六值首尾", '''
定义 s 为 文本 "天地玄黄宇宙洪荒日月盈昃辰宿列张"
定义 c0 为 文本 取字符(s, 0)
定义 c1 为 文本 取字符(s, 1)
定义 c2 为 文本 取字符(s, 2)
定义 c3 为 文本 取字符(s, 3)
定义 c4 为 文本 取字符(s, 4)
定义 c5 为 文本 取字符(s, 5)
定义 c6 为 文本 取字符(s, 6)
定义 c7 为 文本 取字符(s, 7)
定义 c8 为 文本 取字符(s, 8)
定义 c9 为 文本 取字符(s, 9)
定义 c10 为 文本 取字符(s, 10)
定义 c11 为 文本 取字符(s, 11)
定义 c12 为 文本 取字符(s, 12)
定义 c13 为 文本 取字符(s, 13)
定义 c14 为 文本 取字符(s, 14)
定义 c15 为 文本 取字符(s, 15)
输出 c0
输出 c15
''', ["天", "张"]),

        ("o06_切分段三值", '''
定义 甲 为 文本 切分段("红,绿,蓝", ",", 0)
定义 乙 为 文本 切分段("红,绿,蓝", ",", 1)
定义 丙 为 文本 切分段("红,绿,蓝", ",", 2)
输出 甲
输出 乙
输出 丙
''', ["红", "绿", "蓝"]),

        ("o07_切分段双值首", '''
定义 甲 为 文本 切分段("红,绿,蓝", ",", 0)
定义 乙 为 文本 切分段("红,绿,蓝", ",", 1)
输出 甲
''', ["红"]),

        ("o08_混合读行与切段", f'''
定义 行 为 文本 读文件行("{A}", 0)
定义 段 为 文本 切分段("甲|乙", "|", 1)
输出 行
输出 段
''', ["甲行内容", "乙"]),

        ("o09_释放新返回值不崩", f'''
定义 s 为 文本 读文件行("{A}", 0)
释放文本(s)
输出 "释放后仍在"
''', ["释放后仍在"]),

        ("o10_释放取字符返回值", '''
定义 c 为 文本 取字符("天地", 0)
释放文本(c)
输出 "取字符释放安全"
''', ["取字符释放安全"]),

        ("o11_字面量释放回归G2", '''
定义 s 为 文本 "甲"
释放文本(s)
输出 "仍在"
''', ["仍在"]),

        ("o12_越界空安全", '''
定义 a 为 文本 读文件行("D:/zhc_不存在_zzz.txt", 5)
定义 b 为 文本 切分段("", ",", 3)
定义 c 为 文本 取字符("", 9)
输出 "越界安全"
''', ["越界安全"]),
    ]

    通过 = 0
    失败 = []
    明细 = []
    t0 = time.time()
    for 名, 源, 期望 in 用例:
        try:
            诊断过, rc, 行, dtxt, rerr = 跑(源, 名)
        except Exception as e:  # 超时或异常
            失败.append(名)
            明细.append({"用例": 名, "结论": "FAIL", "原因": "异常 %r" % (e,)})
            print("[FAIL] %-24s 异常 %r" % (名, e))
            continue
        好 = 诊断过 and rc == 0 and 行 == 期望
        if 好:
            通过 += 1
            print("[PASS] %-24s rc=%d 输出=%r" % (名, rc, 行))
        else:
            失败.append(名)
            原因 = []
            if not 诊断过:
                原因.append("诊断未过: " + dtxt.strip()[:200])
            if rc != 0:
                原因.append("rc=%d stderr=%s" % (rc, rerr.strip()[:200]))
            if 行 != 期望:
                原因.append("输出 %r != 期望 %r" % (行, 期望))
            print("[FAIL] %-24s %s" % (名, "；".join(原因)))
        明细.append({"用例": 名, "结论": "PASS" if 好 else "FAIL",
                     "期望": 期望, "实际": 行, "rc": rc, "诊断ok": 诊断过})

    耗时 = round(time.time() - t0, 1)
    总 = len(用例)
    结论 = "PASS" if not 失败 else "FAIL"
    报告体 = {
        "口径": "ZHC-LANG-2.10 定向验证（文本取值返回值所有权 / 覆盖语义）",
        "时刻": time.strftime("%Y-%m-%d %H:%M:%S"),
        "内核": os.path.getsize(ZHC),
        "总用例": 总, "PASS": 通过, "FAIL": 总 - 通过,
        "失败用例": 失败, "耗时秒": 耗时, "结论": 结论, "明细": 明细,
    }
    io.open(报告, "w", encoding="utf-8", newline="\n").write(
        json.dumps(报告体, ensure_ascii=False, indent=1))
    print("=" * 72)
    print("%d 项：PASS %d / FAIL %d，耗时 %.1f s，结论：%s" % (总, 通过, 总 - 通过, 耗时, 结论))
    print("报告：%s" % 报告)
    return 0 if not 失败 else 1


if __name__ == "__main__":
    sys.exit(主())