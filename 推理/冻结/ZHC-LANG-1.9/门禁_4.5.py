# -*- coding: utf-8 -*-
"""门禁_4.5 —— 文件 I/O 跨目标（x86-64 / wasm32-wasip1）字节级等价性。

补 4.3 明示未覆盖的口径：「文件写入的行尾与编码字节级差异」另案登记，本门禁即该另案。
唯一判据是**副作用与输出同时等价**：不看「能不能写」，看两目标落盘的字节是否逐字节相同。

  A 组  落盘副作用一致：文件集合、相对路径、字节数、SHA256、行尾口径（CRLF/LF 计数）全等
  B 组  返回与输出一致：stdout 归一后逐字节、退出码、stderr 全等
  C 组  WASI 预开放口径：裸跑（无 --dir）必须失败、带 --dir=. 必须成功，证明 preopen 是必要条件
  D 组  已知差异登记：盘符绝对路径 x86 成功 / wasm 失败，方向固定不得漂移
  E 组  回归不破：4.1 / 4.2 / 4.3 / 4.4 / 架构自检 全部 EXIT=0

用法：
  python 门禁_4.5.py                 # 全量（含 E 组回归，耗时长）
  python 门禁_4.5.py --跳过回归       # 只跑 A/B/C/D
  python 门禁_4.5.py --json <路径>    # 指定报告落盘位置

退出码：0 全 PASS；1 有 FAIL；2 SKIP（工具链缺失，不等于通过）
"""
import argparse
import hashlib
import io
import json
import os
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


def rec(组, 项, ok, 说明, skipped=False):
    RESULT.append({"组": 组, "项": 项, "结论": "SKIP" if skipped else ("PASS" if ok else "FAIL"),
                   "说明": 说明})
    tag = "SKIP" if skipped else ("PASS" if ok else "FAIL")
    print("[%s] %-3s %s" % (tag, 组, 项))
    print("        %s" % 说明)


def 跑(cmd, cwd=None, timeout=1800):
    return subprocess.run(cmd, capture_output=True, cwd=cwd, timeout=timeout)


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
def 跑D组(wasmtime):
    用例目录 = os.path.join(工作根, "_src")
    产物目录 = os.path.join(工作根, "_bin")
    os.makedirs(绝对目录, exist_ok=True)

    for 名, 源文 in 用例D.items():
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
        for f in os.listdir(绝对目录):
            try:
                os.remove(os.path.join(绝对目录, f))
            except OSError:
                pass

        e = 跑([exe], cwd=dx)
        绝对_x86 = 指纹(绝对目录)
        出x = 归一(e.stdout).decode("utf-8", "backslashreplace")
        for f in os.listdir(绝对目录):
            try:
                os.remove(os.path.join(绝对目录, f))
            except OSError:
                pass

        w = 跑([wasmtime, "run", "--dir=.", "--", wasm], cwd=dw)
        绝对_wasm = 指纹(绝对目录)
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
            ok = (len(绝对_x86) == 1 and not 绝对_wasm
                  and 出x != 出w and "-1" in 出w)
            rec("D", "D2 盘符绝对路径：x86 成功 / wasm 失败（已知差异，方向固定）", ok,
                "x86 落盘 %s（%r），wasm 落盘 %s（%r）；WASI 无盘符语义，属目标能力差异非缺陷"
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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--跳过回归", action="store_true", help="跳过 E 组")
    ap.add_argument("--json", default=默认报告, help="报告落盘路径")
    args = ap.parse_args()

    print("=" * 78)
    print("门禁 4.5 · 文件 I/O 跨目标（x86-64 / wasm32-wasip1）字节级等价性")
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
        "版本": "1.0",
        "时间": time.strftime("%Y-%m-%d %H:%M:%S"),
        "耗时秒": round(耗时, 1),
        "主判据": "同一源码在 x86-64 与 wasm32-wasip1 两目标下的文件副作用与输出同时等价",
        "口径": {
            "WASI预开放": "wasm 侧以 wasmtime run --dir=. 预开放工作目录，等价于 x86 进程对 cwd 的天然读写权",
            "预开放必要性": "C1 断言裸跑（无 --dir）写盘必须失败，证明 --dir 是必要条件而非放水",
            "行尾": "A4 直接比对落盘字节的 CRLF/LF 计数，不做任何归一化；内核写盘走二进制模式，两侧应同为 LF",
            "归一化范围": "仅 stdout/stderr 做 CRLF->LF（宿主 CRT 文本模式），落盘字节一律不归一",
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
