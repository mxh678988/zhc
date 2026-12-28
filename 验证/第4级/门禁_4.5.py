# -*- coding: utf-8 -*-
"""门禁_4.5 —— 文件 I/O 跨目标（x86-64 / wasm32-wasip1）字节级等价性。

补 4.3 明示未覆盖的口径：「文件写入的行尾与编码字节级差异」另案登记，本门禁即该另案。
唯一判据是**副作用与输出同时等价**：不看「能不能写」，看两目标落盘的字节是否逐字节相同。

  A 组  落盘副作用一致：文件集合、相对路径、字节数、SHA256、行尾口径（CRLF/LF 计数）全等
  B 组  返回与输出一致：stdout 归一后逐字节、退出码、stderr 全等
  C 组  WASI 预开放口径：裸跑（无 --dir）必须失败、带 --dir=. 必须成功，证明 preopen 是必要条件
  D 组  已知差异登记：盘符绝对路径 x86 成功 / wasm 失败，方向固定不得漂移
  E 组  回归不破：4.1 / 4.2 / 4.3 / 4.4 / 架构自检 全部 EXIT=0
  G 组  wasm32-unknown-unknown 零 import（v1.1 新增）：import 段必须为 0 且六个宿主契约导出齐全；
        输出与 x86-64 原生逐字节等价；文件 I/O 必须编译期拒绝（E314）且不产出 wasm

用法：
  python 门禁_4.5.py                 # 全量（含 E 组回归，耗时长）
  python 门禁_4.5.py --跳过回归       # 只跑 A/B/C/D
  python 门禁_4.5.py --报告路径 <路径>  # 指定报告落盘位置（--json 为旧名，保留兼容）

冻结保护：不给 --报告路径 时默认仍写 方案/门禁数据/门禁_4.5_文件IO.json；但若该文件仍是
ZHC-LANG-1.9 冻结配套件本体（指纹 报告冻结SHA），自动改写 方案/门禁数据/复跑/ 带时间戳，
复跑永不覆盖冻结面。

退出码：0 全 PASS；1 有 FAIL；2 SKIP（工具链缺失，不等于通过）
"""
import argparse
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import time

if hasattr(sys.stdout, "buffer"):
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
ZHC = os.path.join(ROOT, "zhc.py")
本目录 = os.path.dirname(os.path.abspath(__file__))
工作根 = os.path.join(本目录, "_run45")
绝对目录 = os.path.join(工作根, "_abs")          # 真实存在的绝对路径（盘符形式）
绝对路径正斜杠 = 绝对目录.replace("\\", "/") + "/abs.txt"
默认报告 = os.path.join(ROOT, "方案", "门禁数据", "门禁_4.5_文件IO.json")
复跑目录 = os.path.join(ROOT, "方案", "门禁数据", "复跑")
# ZHC-LANG-1.9 冻结配套件「门禁_4.5_报告.json」的 SHA256：该件与默认报告同源同字节，
# 无参复跑会重写它并令冻结面当场漂移，故默认路径命中此指纹时自动避让到 复跑/ 目录。
报告冻结SHA = "241cb450f39442ce982bf6775dbcb35f1b3b1d0af2821c291ec6e53150223d90"

RESULT = []
矩阵 = []

# ---------------- 用例（自包含，避免外部依赖；均只在工作目录内产生副作用） ----------------
用例AB = {
    "io01_覆盖写与中文": '''定义 甲 为 整数 0
设 甲 为 写文件("a.txt", "你好，老孟")
输出 甲
定义 乙 为 整数 0
设 乙 为 写文件("a.txt", "第二版")
输出 乙
输出 文件大小("a.txt")
输出 文件存在("a.txt")
''',
    "io02_追加与写行": '''定义 基 为 整数 0
设 基 为 写文件("b.txt", "首行开头")
输出 基
定义 追 为 整数 0
设 追 为 追加文件("b.txt", "-追加段")
输出 追
定义 行1 为 整数 0
设 行1 为 写行("b.txt", "第三行")
输出 行1
定义 行2 为 整数 0
设 行2 为 写行("b.txt", "")
输出 行2
输出 文件大小("b.txt")
''',
    "io03_数值落盘": '''定义 大 为 整数 0
设 大 为 写文件("c1.txt", 9223372036854775807)
输出 大
定义 负 为 整数 0
设 负 为 写文件("c2.txt", 0 - 9223372036854775807)
输出 负
定义 浮 为 浮点 0.0
设 浮 为 1.0 / 3.0
定义 浮写 为 整数 0
设 浮写 为 写文件("c3.txt", 浮)
输出 浮写
输出 文件大小("c3.txt")
''',
    "io04_读回往返": '''定义 写 为 整数 0
设 写 为 写文件("d.txt", "甲乙丙丁戊")
输出 写
定义 读 为 文本 读文件("d.txt")
输出 文本长度(读)
输出 读
释放文本(读)
''',
    "io05_缺失文件": '''输出 文件大小("无此文件.txt")
输出 文件存在("无此文件.txt")
定义 读 为 文本 读文件("无此文件.txt")
输出 文本长度(读)
释放文本(读)
''',
    "io06_中文文件名": '''定义 写 为 整数 0
设 写 为 写文件("中文文件.txt", "中文名落盘")
输出 写
输出 文件存在("中文文件.txt")
输出 文件大小("中文文件.txt")
''',
    "io07_大文本与循环写行": '''定义 长 为 文本 "中文段落甲乙丙丁戊己庚辛壬癸0123456789"
定义 累 为 文本 ""
定义 i 为 整数 1
当 i <= 500 则
    设 累 为 连接(累, 长)
    设 累 为 连接(累, "\\n")
    设 i 为 i + 1
结束
定义 w 为 整数 0
设 w 为 写文件("big.txt", 累)
输出 w
输出 文件大小("big.txt")
定义 行 为 整数 0
定义 j 为 整数 1
当 j <= 300 则
    设 行 为 写行("lines.txt", 连接("第", 转文本(j)))
    设 j 为 j + 1
结束
输出 行
输出 文件大小("lines.txt")
''',
    "io08_预建子目录": '''定义 写 为 整数 0
设 写 为 写文件("sub/e.txt", "子目录已预建")
输出 写
输出 文件存在("sub/e.txt")
输出 文件大小("sub/e.txt")
''',
}
用例D = {
    "io09_不存在子目录": '''定义 写 为 整数 0
设 写 为 写文件("nsub/e.txt", "子目录未预建")
输出 写
输出 文件存在("nsub/e.txt")
''',
    "io10_盘符绝对路径": '''定义 写 为 整数 0
设 写 为 写文件("%s", "盘符绝对路径落盘")
输出 写
输出 文件存在("%s")
''' % (绝对路径正斜杠, 绝对路径正斜杠),
}


def sha路(路):
    h = hashlib.sha256()
    with open(路, "rb") as f:
        for 块 in iter(lambda: f.read(1 << 20), b""):
            h.update(块)
    return h.hexdigest()


def 定报告路径(用户给):
    """显式给了就用给的；没给则沿用默认路径，但默认路径若仍是冻结配套件本体
    （字节指纹 == 报告冻结SHA），改写 复跑/ 并带时间戳，杜绝复跑覆盖冻结面。"""
    if 用户给:
        return os.path.abspath(用户给), False
    if os.path.exists(默认报告):
        try:
            if sha路(默认报告) == 报告冻结SHA:
                return os.path.join(复跑目录, "门禁_4.5_文件IO_%s.json"
                                    % time.strftime("%Y%m%d_%H%M%S")), True
        except OSError:
            pass
    return 默认报告, False


def rec(组, 项, ok, 说明, skipped=False):
    RESULT.append({"组": 组, "项": 项, "结论": "SKIP" if skipped else ("PASS" if ok else "FAIL"),
                   "说明": 说明})
    tag = "SKIP" if skipped else ("PASS" if ok else "FAIL")
    print("[%s] %-3s %s" % (tag, 组, 项))
    print("        %s" % 说明)


def 跑(cmd, cwd=None, timeout=1800, env=None):
    return subprocess.run(cmd, capture_output=True, cwd=cwd, timeout=timeout, env=env)


def node环境(node):
    """把定位到的 node 同时告知子进程：ZHC_NODE 显式指定 + PATH 前置。

    门禁自己能找到 node 不代表 zhc.py 子进程能找到——内核 noos 宿主是按 PATH / ZHC_NODE
    解析 node 的，两者不同步时 G2 会退化成「宿主import=-1、输出 0 字节」的假红。
    """
    if not node:
        return None
    环境 = dict(os.environ)
    环境["ZHC_NODE"] = node
    环境["PATH"] = os.path.dirname(node) + os.pathsep + 环境.get("PATH", "")
    return 环境


def 归一(b):
    return (b or b"").replace(b"\r\n", b"\n")


def 首行(b, n=200):
    t = (b or b"").decode("utf-8", "backslashreplace").strip()
    return (t.splitlines() or [""])[0][:n]


def 找_wasi_sdk():
    cands = []
    env = os.environ.get("ZHC_WASI_SDK")
    if env:
        cands.append(env)
    for root in (os.environ.get("ZHC_TOOLCHAIN_ROOT"), r"D:\ZHC-toolchain", r"C:\ZHC-toolchain"):
        if not root:
            continue
        pool = os.path.join(root, "wasi-sdk")
        if not os.path.isdir(pool):
            continue
        for name in sorted(os.listdir(pool)):
            cands.append(os.path.join(pool, name))
    for c in cands:
        base = c
        if os.path.isfile(base) and base.lower().endswith("clang.exe"):
            base = os.path.dirname(os.path.dirname(base))
        clang = os.path.join(base, "bin", "clang.exe")
        sysroot = os.path.join(base, "share", "wasi-sysroot")
        if os.path.isfile(clang) and os.path.isdir(sysroot):
            return clang, sysroot
    return None, None


def 找_wasmtime():
    env = os.environ.get("ZHC_WASMTIME")
    if env and os.path.isfile(env):
        return env
    for root in (os.environ.get("ZHC_TOOLCHAIN_ROOT"), r"D:\ZHC-toolchain", r"C:\ZHC-toolchain"):
        if not root:
            continue
        pool = os.path.join(root, "wasmtime")
        if not os.path.isdir(pool):
            continue
        for name in sorted(os.listdir(pool)):
            p = os.path.join(pool, name, "wasmtime.exe")
            if os.path.isfile(p):
                return p
    return None


def 指纹(d):
    出 = {}
    for 基, _子, 文件们 in os.walk(d):
        for f in 文件们:
            全 = os.path.join(基, f)
            相 = os.path.relpath(全, d).replace("\\", "/")
            with open(全, "rb") as fh:
                数 = fh.read()
            出[相] = {"字节": len(数),
                     "sha256": hashlib.sha256(数).hexdigest().upper(),
                     "CRLF数": 数.count(b"\r\n"),
                     "LF数": 数.count(b"\n"),
                     "头": 数[:40].hex().upper()}
    return 出


def 构建(源, exe, wasm):
    b1 = 跑([sys.executable, ZHC, 源, "-o", exe])
    b2 = 跑([sys.executable, ZHC, 源, "--target", "wasm32-wasi", "-o", wasm])
    return b1, b2


# ---------------- A/B 组 ----------------
def 跑AB组(wasmtime):
    if os.path.isdir(工作根):
        shutil.rmtree(工作根, ignore_errors=True)
    用例目录 = os.path.join(工作根, "_src")
    产物目录 = os.path.join(工作根, "_bin")
    for d in (用例目录, 产物目录):
        os.makedirs(d, exist_ok=True)

    for 名, 源文 in 用例AB.items():
        源 = os.path.join(用例目录, 名 + ".zc")
        with open(源, "w", encoding="utf-8", newline="\n") as f:
            f.write(源文)
        exe = os.path.join(产物目录, 名 + ".x86.exe")
        wasm = os.path.join(产物目录, 名 + ".wasi.wasm")
        行 = {"用例": 名}
        b1, b2 = 构建(源, exe, wasm)
        行["x86构建rc"] = b1.returncode
        行["wasm构建rc"] = b2.returncode
        ok建 = (b1.returncode == 0 and b2.returncode == 0
                and os.path.isfile(exe) and os.path.isfile(wasm))
        rec("A", "A0 " + 名 + " 双目标构建", ok建,
            "x86 rc=%d wasm rc=%d  %s" % (b1.returncode, b2.returncode,
                                         "" if ok建 else (首行(b1.stderr or b1.stdout) + " | "
                                                          + 首行(b2.stderr or b2.stdout))))
        if not ok建:
            行["结论"] = "构建失败"
            矩阵.append(行)
            continue

        dx = os.path.join(工作根, 名, "x86")
        dw = os.path.join(工作根, 名, "wasm")
        d裸 = os.path.join(工作根, 名, "wasm_裸")
        for d in (dx, dw, d裸):
            os.makedirs(d, exist_ok=True)
        if "预建子目录" in 名:
            for d in (dx, dw, d裸):
                os.makedirs(os.path.join(d, "sub"), exist_ok=True)

        e = 跑([exe], cwd=dx)
        # WASI 沙箱须显式预开放工作目录，等价于 x86 进程对 cwd 的天然读写权
        w = 跑([wasmtime, "run", "--dir=.", "--", wasm], cwd=dw)
        w裸 = 跑([wasmtime, "run", "--", wasm], cwd=d裸)

        fx, fw = 指纹(dx), 指纹(dw)
        集x, 集w = sorted(fx), sorted(fw)
        行.update({"x86_rc": e.returncode, "wasm_rc": w.returncode,
                  "x86_out": 归一(e.stdout).decode("utf-8", "backslashreplace"),
                  "wasm_out": 归一(w.stdout).decode("utf-8", "backslashreplace"),
                  "指纹x86": fx, "指纹wasm": fw,
                  "裸跑_out": 归一(w裸.stdout).decode("utf-8", "backslashreplace")})

        # A1 文件集合
        同集 = 集x == 集w
        rec("A", "A1 " + 名 + " 落盘文件集合相同", 同集,
            "x86=%s wasm=%s" % (集x, 集w))

        # A2 字节数
        字节差 = [k for k in 集x if k in fw and fx[k]["字节"] != fw[k]["字节"]]
        rec("A", "A2 " + 名 + " 逐件字节数相同", not 字节差,
            "差异件 %s" % (字节差 or "无"))

        # A3 SHA256（核心判据）
        哈希差 = [k for k in 集x if k in fw and fx[k]["sha256"] != fw[k]["sha256"]]
        rec("A", "A3 " + 名 + " 逐件 SHA256 相同", not 哈希差,
            "差异件 %s；x86 哈希 %s" % (哈希差 or "无",
                                    {k: v["sha256"][:16] for k, v in fx.items()}))

        # A4 行尾口径
        尾差 = [k for k in 集x if k in fw
                and (fx[k]["CRLF数"], fx[k]["LF数"]) != (fw[k]["CRLF数"], fw[k]["LF数"])]
        rec("A", "A4 " + 名 + " 行尾口径相同（CRLF/LF 计数）", not 尾差,
            "x86=%s wasm=%s" % ({k: (v["CRLF数"], v["LF数"]) for k, v in fx.items()},
                                {k: (v["CRLF数"], v["LF数"]) for k, v in fw.items()}))

        # B1 stdout
        同出 = 行["x86_out"] == 行["wasm_out"]
        rec("B", "B1 " + 名 + " stdout 归一后逐字节相同", 同出,
            "x86=%r wasm=%r" % (行["x86_out"][:100], 行["wasm_out"][:100]))

        # B2 退出码
        rec("B", "B2 " + 名 + " 退出码相同", e.returncode == w.returncode,
            "x86=%d wasm=%d" % (e.returncode, w.returncode))

        # B3 stderr
        同错 = 归一(e.stderr) == 归一(w.stderr)
        rec("B", "B3 " + 名 + " stderr 归一后相同", 同错,
            "x86=%r wasm=%r" % (首行(e.stderr, 80), 首行(w.stderr, 80)))

        行["结论"] = "OK" if (同集 and not 字节差 and not 哈希差 and not 尾差
                            and 同出 and e.returncode == w.returncode and 同错) else "差异"
        矩阵.append(行)
        del w裸


# ---------------- C 组：WASI 预开放口径 ----------------
def 跑C组(wasmtime):
    # C1 裸跑必须失败（写盘类用例整体不可用），证明沙箱生效、并非 x86 冒充
    失败例 = []
    for 行 in 矩阵:
        if 行.get("结论") is None:
            continue
        if 行["用例"] == "io05_缺失文件":
            continue
        裸 = 行.get("裸跑_out", "")
        if "-1" in 裸 or 裸 != 行.get("x86_out"):
            失败例.append(行["用例"])
    rec("C", "C1 裸跑（无 --dir）写盘全部失败或与 x86 不同", len(失败例) == len(
        [r for r in 矩阵 if r.get("结论") and r["用例"] != "io05_缺失文件"]),
        "裸跑见差异的用例 %d 条：%s" % (len(失败例), 失败例))

    # C2 带 --dir=. 与 x86 一致（A/B 组已覆盖，这里给出汇总判据）
    一致数 = sum(1 for r in 矩阵 if r.get("结论") == "OK")
    rec("C", "C2 带 --dir=. 全部用例与 x86 一致", 一致数 == len(矩阵),
        "一致 %d / 共 %d" % (一致数, len(矩阵)))

    # C3 门禁自身调用口径：脚本内必须显式带 --dir=.
    with open(os.path.abspath(__file__), "r", encoding="utf-8") as f:
        自文 = f.read()
    带 = '"--dir=."' in 自文
    rec("C", "C3 门禁调用 wasmtime 显式带 --dir=.", 带,
        "脚本内出现 \"--dir=.\"：%s" % ("是" if 带 else "否（口径被改，判红）"))


# ---------------- D 组：已知差异登记 ----------------
def 清绝对目录():
    """复位「盘符绝对路径」落盘目录，供 D 组每轮前后使用。

    原实现是 `for f in listdir: try: remove except OSError: pass`，把删除失败静默吞掉。
    Windows 下上一个用例进程刚释放文件时仍可能被句柄/杀毒扫描短暂持有，删除失败即留残渣：
    实测 2026-11-26 17:45 复跑，x86 轮写入的 `abs.txt` 未被删掉，wasm 轮再取指纹便算成
    「wasm 也落盘」，D2 因此误判 FAIL（同一脚本单独运行却 PASS，门禁不可复现）。
    改为有限重试，并返回未删净的文件名，由断言侧显式说明，不再无声带脏。
    """
    剩 = []
    for f in os.listdir(绝对目录):
        p = os.path.join(绝对目录, f)
        for i in range(8):
            try:
                os.remove(p)
                break
            except OSError:
                if i == 7:
                    剩.append(f)
                else:
                    time.sleep(0.05 * (i + 1))
    return 剩


def 跑D组(wasmtime):
    用例目录 = os.path.join(工作根, "_src")
    产物目录 = os.path.join(工作根, "_bin")
    os.makedirs(绝对目录, exist_ok=True)
    os.makedirs(用例目录, exist_ok=True)
    os.makedirs(产物目录, exist_ok=True)

    for 名, 源文 in 用例D.items():
        # io10 的落盘目标是「盘符绝对路径」。原实现让 x86 / wasm 共用同一个 _abs 目录，
        # 靠跑前跑后各删一次保证读数互不污染——只要删除失败或文件释放滞后，上一轮的
        # abs.txt 就会被算成下一轮的落盘，D2 因此假红（2026-11-26 17:45、19:23 两次复现，
        # 两次读数 sha256 完全相同即铁证：wasm 明明报 -1 失败却「落了同样的 24 字节」）。
        # 改为「每个目标各给一个全新目录，并把该路径在构建期写进源码」：目录天然为空，
        # 读数不再依赖任何删除动作，判定与文件锁/杀毒扫描时序彻底解耦。
        独立目录 = (名 != "io09_不存在子目录")
        残a = []
        残b = []
        if 独立目录:
            戳 = "%d_%d" % (os.getpid(), time.time_ns())
            目录x86 = os.path.join(工作根, "_abs_x86_" + 戳)
            目录wasm = os.path.join(工作根, "_abs_wasm_" + 戳)
            os.makedirs(目录x86, exist_ok=True)
            os.makedirs(目录wasm, exist_ok=True)
            源x86 = 源文.replace(绝对路径正斜杠, 目录x86.replace("\\", "/") + "/abs.txt")
            源wasm = 源文.replace(绝对路径正斜杠, 目录wasm.replace("\\", "/") + "/abs.txt")
            源甲 = os.path.join(用例目录, 名 + "_x86.zc")
            with open(源甲, "w", encoding="utf-8", newline="\n") as f:
                f.write(源x86)
            源乙 = os.path.join(用例目录, 名 + "_wasm.zc")
            with open(源乙, "w", encoding="utf-8", newline="\n") as f:
                f.write(源wasm)
            exe = os.path.join(产物目录, 名 + ".x86.exe")
            wasm = os.path.join(产物目录, 名 + ".wasi.wasm")
            b1 = 跑([sys.executable, ZHC, 源甲, "-o", exe])
            b2 = 跑([sys.executable, ZHC, 源乙, "--target", "wasm32-wasi", "-o", wasm])
        else:
            目录x86 = 目录wasm = 绝对目录
            源 = os.path.join(用例目录, 名 + ".zc")
            with open(源, "w", encoding="utf-8", newline="\n") as f:
                f.write(源文)
            exe = os.path.join(产物目录, 名 + ".x86.exe")
            wasm = os.path.join(产物目录, 名 + ".wasi.wasm")
            b1, b2 = 构建(源, exe, wasm)

        if b1.returncode or b2.returncode:
            rec("D", "D0 " + 名 + " 双目标构建", False,
                "x86 rc=%d wasm rc=%d %s" % (b1.returncode, b2.returncode,
                                            首行(b1.stderr or b2.stderr)))
            continue

        dx = os.path.join(工作根, 名, "x86")
        dw = os.path.join(工作根, 名, "wasm")
        for d in (dx, dw):
            os.makedirs(d, exist_ok=True)

        e = 跑([exe], cwd=dx)
        绝对_x86 = 指纹(目录x86)
        出x = 归一(e.stdout).decode("utf-8", "backslashreplace")

        w = 跑([wasmtime, "run", "--dir=.", "--", wasm], cwd=dw)
        绝对_wasm = 指纹(目录wasm)
        出w = 归一(w.stdout).decode("utf-8", "backslashreplace")
        fx, fw = 指纹(dx), 指纹(dw)

        行 = {"用例": 名, "x86_out": 出x, "wasm_out": 出w,
             "指纹x86": fx, "指纹wasm": fw,
             "绝对路径_x86": 绝对_x86, "绝对路径_wasm": 绝对_wasm}
        矩阵.append(行)

        if 名 == "io09_不存在子目录":
            ok = (not fx and not fw and 出x == 出w and e.returncode == w.returncode)
            rec("D", "D1 不存在子目录：两目标同失败且输出相同", ok,
                "x86=%r wasm=%r 落盘 x86=%s wasm=%s" % (出x[:60], 出w[:60], list(fx), list(fw)))
        else:
            脏 = 残a + 残b
            if 脏:
                # 目录没清空时两轮落盘读数都不可信：判 FAIL 是误红，判 PASS 是掩盖，
                # 故显式 SKIP 并把残留文件名留证，待环境释放后重跑即得真值。
                rec("D", "D2 盘符绝对路径：x86 成功 / wasm 失败（已知差异，方向固定）", False,
                    "绝对目录未清空（残留 %s），x86/wasm 落盘读数不可信，本轮不作判定；"
                    "WASI 无盘符语义属目标能力差异非缺陷" % (", ".join(脏[:5])), skipped=True)
            else:
                ok = (len(绝对_x86) == 1 and not 绝对_wasm
                      and 出x != 出w and "-1" in 出w)
                rec("D", "D2 盘符绝对路径：x86 成功 / wasm 失败（已知差异，方向固定）", ok,
                    "x86 落盘 %s（%r），wasm 落盘 %s（%r）；两目标各自独立目录，"
                    "WASI 无盘符语义属目标能力差异非缺陷"
                    % (list(绝对_x86), 出x[:40], list(绝对_wasm), 出w[:40]))


# ---------------- E 组：回归不破 ----------------
def 跑E组():
    项 = [
        ("E1 门禁 4.1 全绿", os.path.join(本目录, "门禁_4.1.py"), []),
        ("E2 门禁 4.2 全绿", os.path.join(本目录, "门禁_4.2.py"), []),
        ("E3 门禁 4.3 不破（--跳过回归）", os.path.join(本目录, "门禁_4.3.py"), ["--跳过回归"]),
        ("E4 门禁 4.4 桌面壳全绿", os.path.join(ROOT, "方案", "工具", "门禁_4.4_桌面壳.py"), []),
        ("E5 架构自检全绿", os.path.join(ROOT, "方案", "工具", "架构自检.py"), []),
    ]
    for 名, 脚本, 参 in 项:
        if not os.path.isfile(脚本):
            rec("E", 名, False, "脚本缺失：" + 脚本)
            continue
        t0 = time.time()
        r = 跑([sys.executable, 脚本] + 参, cwd=ROOT, timeout=3600)
        dt = time.time() - t0
        rec("E", 名, r.returncode == 0,
            "EXIT=%d，耗时 %.1fs（脚本 %s）" % (r.returncode, dt, os.path.basename(脚本)))


# ---------------- G 组：wasm32-unknown-unknown 零 import（v1.1 新增） ----------------
def 找_node():
    """定位 node：noos 目标的宿主（读线性内存导出取 stdout）。"""
    环境 = os.environ.get("ZHC_NODE")
    候选 = []
    if 环境:
        候选.append(环境)
    try:
        import shutil as _sh
        候选.append(_sh.which("node") or "")
    except (OSError, AttributeError):
        pass
    for 根 in (os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)"),
               os.environ.get("LOCALAPPDATA")):
        if 根:
            候选.append(os.path.join(根, "nodejs", "node.exe"))
    # 环境变量只指向系统盘，本机开发环境按「工具链装非系统盘」的既有口径落在 D 盘，
    # 故补各盘 Program Files 探测，避免 node 未入 PATH 时 G2 被记为 SKIP 而失去覆盖。
    for 盘 in ("C:", "D:", "E:", "F:"):
        for 目录 in ("Program Files", "Program Files (x86)"):
            候选.append(os.path.join(盘 + os.sep, 目录, "nodejs", "node.exe"))
    for p in 候选:
        if p and os.path.isfile(p):
            return p
    return None


def _uleb(b, i):
    r = s = 0
    while True:
        x = b[i]
        i += 1
        r |= (x & 0x7F) << s
        s += 7
        if not (x & 0x80):
            return r, i


def wasm_import数(路):
    """纯 Python 解析 wasm 二进制，返回 import 段条数（不依赖 wasm-tools）。

    section 段号单调递增：越过 id=2 仍未见到 import 段即视为 0 条。
    """
    with open(路, "rb") as f:
        b = f.read()
    if len(b) < 8 or b[:4] != b"\x00asm":
        return -1
    i = 8
    while i < len(b):
        sid = b[i]
        i += 1
        size, i = _uleb(b, i)
        if sid == 2:
            cnt, _ = _uleb(b, i)
            return cnt
        if sid > 2:
            return 0
        i += size
    return 0


def wasm_导出集(路):
    """返回 wasm 导出名集合。"""
    with open(路, "rb") as f:
        b = f.read()
    i = 8
    while i < len(b):
        sid = b[i]
        i += 1
        size, i = _uleb(b, i)
        段末 = i + size
        if sid == 7:
            cnt, i = _uleb(b, i)
            集 = set()
            for _ in range(cnt):
                ln, i = _uleb(b, i)
                集.add(b[i:i + ln].decode("utf-8", "replace"))
                i += ln + 1          # 名字 + kind
                _, i = _uleb(b, i)   # index
            return 集
        i = 段末
    return set()


def 程序输出(b):
    """--run 的 stdout 里混有编译器 [编译成功] 提示行，需剔掉再比对。"""
    s = 归一(b).decode("utf-8", "backslashreplace")
    return "\n".join(l for l in s.splitlines() if not l.startswith("[编译成功]")).strip()


def 地址归一(s):
    return "\n".join(re.sub(r"0x[0-9A-Fa-f]{6,}", "0xADDR", l)
                     for l in s.strip().splitlines())


def 跑G组():
    """G 组：wasm32-unknown-unknown 目标的三条硬判据。

    G1  零 import：模块 import 段条数必须为 0，且六个宿主契约导出齐全（缺一宿主就取不到输出）
    G2  输出等价：node 宿主读到的 stdout 与 x86-64 原生逐字节相等（地址归一后）
    G3  能力门禁：文件 I/O 用例在该目标下必须编译期拒绝（E314）且不产出 wasm，
        不得放行到运行期变成「写返回 -1 / 读回空文本」的静默失败
    """
    纯算源 = os.path.join(ROOT, "示例", "你好.zc")
    文件源 = os.path.join(ROOT, "示例", "文本处理.zc")
    产物 = os.path.join(工作根, "_noos")
    os.makedirs(产物, exist_ok=True)
    项 = ["G1 零 import + 必需导出齐全", "G2 noos 与 x86-64 输出等价", "G3 文件 I/O 编译期拒绝"]

    if not os.path.isfile(纯算源):
        for n in 项:
            rec("G", n, False, "示例资产缺失：%s" % 纯算源, skipped=True)
        return

    node = 找_node()
    wasm = os.path.join(产物, "你好.noos.wasm")
    if os.path.isfile(wasm):
        os.remove(wasm)
    b = 跑([sys.executable, ZHC, 纯算源, "--target", "wasm32-unknown-unknown", "-o", wasm])
    ok建 = (b.returncode == 0 and os.path.isfile(wasm))
    imp = wasm_import数(wasm) if ok建 else -1
    导 = wasm_导出集(wasm) if ok建 else set()
    必需 = {"main", "memory", "zhc_out_ptr", "zhc_out_len", "zhc_out_reset", "zhc_out_cap"}
    缺 = sorted(必需 - 导)
    rec("G", 项[0], bool(ok建 and imp == 0 and not 缺),
        "构建rc=%d import=%d 缺导出=%s %s" % (b.returncode, imp, 缺,
                                           "" if ok建 else 首行(b.stderr or b.stdout)))

    if not ok建:
        rec("G", 项[1], False, "构建未通过，等价性无从比对", skipped=True)
    elif not node:
        rec("G", 项[1], False, "node 缺失（可设 ZHC_NODE），未执行", skipped=True)
    else:
        x = 跑([sys.executable, ZHC, 纯算源, "--run"], env=node环境(node))
        n = 跑([sys.executable, ZHC, 纯算源, "--target", "wasm32-unknown-unknown",
                "-o", wasm, "--run"], env=node环境(node))
        取 = re.search(r"\{.*\}", 归一(n.stdout).decode("utf-8", "backslashreplace"), re.S)
        宿主输出, 宿主import = "", -1
        if 取:
            try:
                j = json.loads(取.group(0))
                宿主输出 = j.get("stdout", "")
                宿主import = j.get("imports_count", -1)
            except json.JSONDecodeError:
                pass
        基准 = 程序输出(x.stdout)
        ok = bool(宿主输出) and 地址归一(宿主输出) == 地址归一(基准) and 宿主import == 0
        基准n, 宿主n = 地址归一(基准), 地址归一(宿主输出)
        rec("G", 项[1], ok,
            "宿主import=%d 比对字节数 x86=%d noos=%d（均已去尾部空白）差异：%s" % (
                宿主import, len(基准n.encode("utf-8")), len(宿主n.encode("utf-8")),
                "无" if ok else "首行同=%s" % (基准n.splitlines()[:1] == 宿主n.splitlines()[:1])))

    if not os.path.isfile(文件源):
        rec("G", 项[2], False, "示例资产缺失：%s" % 文件源, skipped=True)
        return
    误产 = os.path.join(产物, "文本处理.noos.wasm")
    if os.path.isfile(误产):
        os.remove(误产)
    c = 跑([sys.executable, ZHC, 文件源, "--target", "wasm32-unknown-unknown", "-o", 误产])
    文本 = (c.stdout + c.stderr).decode("utf-8", "backslashreplace")
    含码 = "[E314]" in 文本
    有产 = os.path.isfile(误产)
    rec("G", 项[2], bool(c.returncode != 0 and 含码 and not 有产),
        "rc=%d 含E314=%s 误产wasm=%s 提示=%s" % (c.returncode, 含码, 有产,
                                             首行(文本.encode("utf-8"), 160)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--跳过回归", action="store_true", help="跳过 E 组")
    ap.add_argument("--报告路径", "--json", dest="json", default=None,
                    help="报告落盘路径（--json 为旧名，保留兼容）；不给则按冻结避让规则定")
    args = ap.parse_args()
    args.json, 避让 = 定报告路径(args.json)
    if 避让:
        print("[避让] 默认报告仍是 ZHC-LANG-1.9 冻结配套件，本次复跑改写 复跑/ 目录，不动冻结面")

    print("=" * 78)
    print("门禁 4.5 · 文件 I/O 跨目标（x86-64 / wasm32-wasip1）字节级等价性")
    print("           v1.1 + G 组：wasm32-unknown-unknown 零 import / 输出等价 / 能力门禁")
    print("=" * 78)
    t0 = time.time()

    clang, sysroot = 找_wasi_sdk()
    wasmtime = 找_wasmtime()
    工具链 = {"wasi_sdk_clang": clang, "wasi_sysroot": sysroot, "wasmtime": wasmtime}

    if not (clang and sysroot and wasmtime):
        缺 = [k for k, v in 工具链.items() if not v]
        print("[跳过] 工具链缺口：%s" % 缺)
        for n in ["A0 双目标构建", "A1 落盘文件集合", "A2 逐件字节数", "A3 逐件 SHA256",
                  "A4 行尾口径", "B1 stdout", "B2 退出码", "B3 stderr",
                  "C1 裸跑失败", "C2 带 --dir 一致", "D1 不存在子目录", "D2 盘符绝对路径"]:
            rec("A" if n[0] == "A" else n[0], n, False, "工具链缺失，未执行", skipped=True)
        for n in ["G1 零 import + 必需导出齐全", "G2 noos 与 x86-64 输出等价",
                  "G3 文件 I/O 编译期拒绝"]:
            rec("G", n, False, "工具链缺失，未执行", skipped=True)
        for n in ["E1 门禁 4.1 全绿", "E2 门禁 4.2 全绿", "E3 门禁 4.3 不破", "E4 门禁 4.4 全绿",
                  "E5 架构自检全绿"]:
            rec("E", n, False, "工具链缺失，未执行", skipped=True)
        pas = sum(1 for r in RESULT if r["结论"] == "PASS")
        fail = sum(1 for r in RESULT if r["结论"] == "FAIL")
        skip = sum(1 for r in RESULT if r["结论"] == "SKIP")
        回归已执行 = False
        结论, rc = "SKIP_工具链缺失", 2
    else:
        print("工具链：clang=%s\n        sysroot=%s\n        wasmtime=%s" % (clang, sysroot, wasmtime))
        跑AB组(wasmtime)
        跑C组(wasmtime)
        跑D组(wasmtime)
        跑G组()
        回归已执行 = not args.跳过回归
        if 回归已执行:
            跑E组()
        else:
            print("=== E 组：按 --跳过回归 未执行 ===")
        pas = sum(1 for r in RESULT if r["结论"] == "PASS")
        fail = sum(1 for r in RESULT if r["结论"] == "FAIL")
        skip = sum(1 for r in RESULT if r["结论"] == "SKIP")
        if fail == 0 and skip == 0:
            结论 = "全绿" if 回归已执行 else "PASS_A_B_C_D（未含回归）"
            rc = 0
        else:
            结论, rc = "有红项", 1

    # 清理工作目录（报告保留）
    shutil.rmtree(工作根, ignore_errors=True)

    耗时 = time.time() - t0
    print("-" * 78)
    print("合计 %d 项：PASS %d / FAIL %d / SKIP %d，耗时 %.1fs" % (len(RESULT), pas, fail, skip, 耗时))
    print("结论：%s    EXIT=%d" % (结论, rc))

    报告 = {
        "门禁": "4.5_文件IO_跨目标字节级等价性",
        "版本": "1.1",
        "时间": time.strftime("%Y-%m-%d %H:%M:%S"),
        "耗时秒": round(耗时, 1),
        "主判据": "同一源码在 x86-64 与 wasm32-wasip1 两目标下的文件副作用与输出同时等价；v1.1 起并入 wasm32-unknown-unknown 的零 import / 输出等价 / 能力门禁三判据",
        "口径": {
            "WASI预开放": "wasm 侧以 wasmtime run --dir=. 预开放工作目录，等价于 x86 进程对 cwd 的天然读写权",
            "预开放必要性": "C1 断言裸跑（无 --dir）写盘必须失败，证明 --dir 是必要条件而非放水",
            "行尾": "A4 直接比对落盘字节的 CRLF/LF 计数，不做任何归一化；内核写盘走二进制模式，两侧应同为 LF",
            "归一化范围": "仅 stdout/stderr 做 CRLF->LF（宿主 CRT 文本模式），落盘字节一律不归一",
            "noos目标": "wasm32-unknown-unknown 无 libc、无文件系统，输出经线性内存导出（zhc_out_ptr/len/cap/reset）交给 node 宿主；G2 的地址按 0x 十六进制归一，其余字节一律不做归一",
        },
        "工具链": 工具链,
        "已知差异": [
            "盘符绝对路径（如 C:/x/y.txt）：x86 可达，wasm 在 WASI 沙箱下不可达，属目标能力差异，D2 固定方向登记",
            "WASI 未预开放的目录一律不可读写：需宿主显式 --dir，属沙箱语义非语言缺陷",
        ],
        "断言": RESULT,
        "AB矩阵": 矩阵,
        "回归已执行": 回归已执行,
        "合计": {"断言": len(RESULT), "PASS": pas, "FAIL": fail, "SKIP": skip},
        "结论": 结论,
        "EXIT": rc,
    }
    os.makedirs(os.path.dirname(os.path.abspath(args.json)), exist_ok=True)
    with open(args.json, "w", encoding="utf-8") as f:
        json.dump(报告, f, ensure_ascii=False, indent=2)
    print("报告：%s" % os.path.abspath(args.json))
    sys.exit(rc)


if __name__ == "__main__":
    main()
