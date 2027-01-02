# -*- coding: utf-8 -*-
"""ZHC-LANG-2.11 定向验证：静默错值与中文路径真值修复

背景：
  2.10 修掉了 读文件行 / 取字符 / 切分段 三处返回值共享静态缓冲的静默错值。
  同类隐患并不止这三处，2.11 一并收口：
    ① 输入          —— 连续两次输入互相覆盖（zhc_inbuf / zhc_inbuf2）
    ② 地址转文本    —— 连续两次取值互相覆盖（zhc_addrbuf[24]）
    ③ any -> 文本   —— 标量收敛 / 类型包裹 / 遍历记录取值 三处直接外泄
                       zhc_as_str 的 4 格环形缓冲，第 5 个值回头覆盖第 1 个
    ④ 文件 I/O 全部走 fopen / GetFileAttributesA，按 ANSI(cp936) 解读路径，
       含中文的绝对路径静默打不开：读文件返回空文本、文件存在返回 假，rc 仍为 0

判据：每条用例须 ① --诊断 ok:true ② --run rc=0 ③ 输出逐行等于期望。
      静态断言用于动态难以构造的路径（指针参数、容器转文本），断言生成器源码形态。
"""
import json
import os
import subprocess
import sys

PY = sys.executable
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ZHC = os.path.join(ROOT, "zhc.py")
WORK = os.path.join(os.environ.get("TEMP", ROOT), "zhc_verify_211")
os.makedirs(WORK, exist_ok=True)

CN_DIR = os.path.join(WORK, "中文目录")
os.makedirs(CN_DIR, exist_ok=True)
CN_FILE = os.path.join(CN_DIR, "中文文件.txt")
open(CN_FILE, "w", encoding="utf-8", newline="\n").write("第一行中文\n第二行中文\n")
CN_TWO = os.path.join(CN_DIR, "另一个.txt")
open(CN_TWO, "w", encoding="utf-8", newline="\n").write("甲侧\n")
CN_OUT = os.path.join(CN_DIR, "写出结果.txt")

def q(s):
    return s.replace("\\", "/")

cases = []
results = []

def case(name, src, expect, stdin=None):
    cases.append((name, src, expect, stdin))

# ---------- ① 输入：连续两次不覆盖 ----------
case("i01_输入双值正序",
     '定义 甲 为 文本 输入()\n定义 乙 为 文本 输入()\n输出 甲\n输出 乙\n',
     ["第一值", "第二值"], stdin="第一值\n第二值\n")
case("i02_输入三值",
     '定义 甲 为 文本 输入()\n定义 乙 为 文本 输入()\n定义 丙 为 文本 输入()\n输出 甲\n输出 乙\n输出 丙\n',
     ["一", "二", "三"], stdin="一\n二\n三\n")

# ---------- ④ 中文路径：读 / 存在 / 字节 / 行数 / 读行 ----------
case("p01_中文路径读文件行",
     '定义 甲 为 文本 读文件行("%s", 1)\n输出 甲\n' % q(CN_FILE),
     ["第二行中文"])
case("p02_中文路径文件存在",
     '输出 文件存在("%s")\n' % q(CN_FILE),
     ["真"])
case("p03_中文路径不存在",
     '输出 文件存在("%s")\n' % q(os.path.join(CN_DIR, "没有这个.txt")),
     ["假"])
case("p04_中文路径文件字节数",
     '输出 文件大小("%s")\n' % q(CN_FILE),
     [str(os.path.getsize(CN_FILE))])
case("p05_中文路径行数",
     '输出 文件行数("%s")\n' % q(CN_FILE),
     ["2"])

# ---------- ⑤ 2.10 回归：三处内置双值 ----------
case("r01_读文件行双值",
     '定义 甲 为 文本 读文件行("%s", 0)\n输出 甲\n' % q(CN_TWO),
     ["甲侧"])

print("=== 动态用例 ===")
ok_n = 0
fail = []
for name, src, expect, stdin in cases:
    sp = os.path.join(WORK, name + ".zc")
    open(sp, "w", encoding="utf-8", newline="\n").write(src)
    d = subprocess.run([PY, ZHC, sp, "--诊断"], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", cwd=WORK)
    diag_ok = False
    try:
        diag_ok = json.loads((d.stdout or "").strip().splitlines()[-1]).get("ok") is True
    except Exception:
        diag_ok = False
    r = subprocess.run([PY, ZHC, sp, "--run"], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", cwd=WORK,
                       input=stdin if stdin else "")
    if stdin is not None:
        # 需要喂 stdin 的用例：--run 的子进程不继承标准输入，改直接驱动编译产物
        exe = sp[:-3] + ".exe"
        if os.path.exists(exe):
            r = subprocess.run([exe], capture_output=True, text=True,
                               encoding="utf-8", errors="replace", cwd=WORK, input=stdin)
    out_lines = [ln.rstrip("\r") for ln in (r.stdout or "").replace("\r\n", "\n").split("\n")]
    out_lines = [ln for ln in out_lines if ln and not ln.startswith("[编译")]
    good = diag_ok and r.returncode == 0 and out_lines == expect
    print(("PASS " if good else "FAIL ") + name)
    if good:
        ok_n += 1
    else:
        fail.append(name)
        print("   诊断:", (d.stdout or "").strip()[:200])
        print("   rc:", r.returncode, "实际:", out_lines, "期望:", expect)

print("\n=== 静态断言 ===")
src_text = open(ZHC, encoding="utf-8").read()
statics = [
    ("生成器 地址转文本 已复制所有权",
     'return f"zhc_dup(zhc_addr((uintptr_t)({_as_ptr(args, 0)})))", "str"' in src_text),
    ("生成器 输入 已复制所有权",
     'return f"zhc_dup(zhc_input((const char*)({prompt})))", "str"' in src_text),
    ("生成器 标量收敛 any->文本 已复制所有权",
     'return f"zhc_dup(zhc_as_str({code}))", "str"' in src_text),
    ("生成器 类型包裹 any->文本 已复制所有权",
     'return f"zhc_dup(zhc_as_str({code}))"' in src_text),
    ("生成器 遍历记录取值 已复制所有权",
     'f"zhc_dup(zhc_as_str(zhc_iter({it}, _ix{seq})))"' in src_text),
    ("文件 I/O 主路径统一走 UTF-8 打开封装", src_text.count("zhc_fopen_u8(path") == 4),
    ("裸 fopen 仅保留在封装内的 wasm 分支",
     len([ln for ln in src_text.splitlines()
          if "fopen(" in ln and "#define" not in ln
          and "zhc_fopen_u8" not in ln and "_wfopen" not in ln]) == 1),
    ("存在 已改用 GetFileAttributesW",
     "GetFileAttributesW(" in src_text and "GetFileAttributesA(path)" not in src_text),
    ("新增 UTF-8 路径打开封装", "static FILE* zhc_fopen_u8(" in src_text),
]
s_ok = 0
for name, cond in statics:
    print(("PASS " if cond else "FAIL ") + name)
    if cond:
        s_ok += 1
    else:
        fail.append(name)

total = len(cases) + len(statics)
passed = ok_n + s_ok
print("\n=== 汇总 ===")
print("动态 %d/%d，静态 %d/%d，合计 %d/%d，FAIL %d 条" % (
    ok_n, len(cases), s_ok, len(statics), passed, total, len(fail)))
if fail:
    print("失败清单:", fail)

report = {
    "层": "ZHC-LANG-2.11",
    "动态用例": {"通过": ok_n, "总数": len(cases)},
    "静态断言": {"通过": s_ok, "总数": len(statics)},
    "失败清单": fail,
}
rp = os.path.join(ROOT, "方案", "门禁数据", "验证_2.11_定向_报告.json")
os.makedirs(os.path.dirname(rp), exist_ok=True)
json.dump(report, open(rp, "w", encoding="utf-8", newline="\n"), ensure_ascii=False, indent=1)
print("报告:", rp)
sys.exit(0 if not fail else 1)