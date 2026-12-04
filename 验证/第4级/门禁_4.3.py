#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""4.3 门禁：C→wasm32-wasi 第二目标 + 双目标行为一致。

跑法：python 门禁_4.3.py [--跳过回归] [--json] [--报告路径 <路径>]
退出码：0 全绿；1 存在红项；2 工具链缺失（SKIP，非通过）。
产物：门禁证据/第4级/门禁_4.3_报告.json
落盘避让：全量组写上述默认路径；子集模式（--跳过回归，即 4.5 的 E3 内部调用）
          自动改写 方案/门禁数据/复跑/门禁_4.3_子集_<时间戳>.json，不再覆盖全量组留档；
          显式 --报告路径 优先于以上两者。

判据（唯一判据是双目标行为一致，不是能编译出 .wasm）：
  A 组 L1 双构建：同一 .zc 经 x86-64 与 wasm32-wasi 两链都 rc=0 出产物；
                  wasm 魔数为 0x00 0x61 0x73 0x6d 且版本 01000000；产出可被 wasmtime 直接执行。
  B 组 L2 行为一致：stdout 归一化后逐字节相等、exitcode 相等、stderr 归一化后相等；
                   另断言 x86 侧不出现孤立 CR（保证归一化只吃掉行尾差异）。
  D 组 错误路径：同一错误源码在两条链上报同一错误码、同一行号、同一文案。
  C 组 L3 回归不破：门禁_4.1、门禁_4.2、全量 A/B、架构自检 全部维持原绿。

工具链缺失纪律：wasi-sdk / wasmtime / MSVC 任一缺失时 A/B/D 组一律 [跳过]，退出码 2，
报告结论 SKIP_工具链缺失 并附缺口清单。禁止把断言写成「无编译器即视为通过」。

行尾口径（审计可见）：x86-64 侧 stdout 走 Windows CRT 文本模式，把 LF 转成 CR LF；
wasm32-wasi 无此转换。该差异由宿主 C 运行时决定，不属 ZHC 语言语义，故比对统一施加
CR LF -> LF 归一化。文件写入的行尾不属本门禁范围（见报告 口径.未覆盖）。
"""

import json
import os
import subprocess
import sys
import time

CR = chr(13).encode()
LF = chr(10).encode()
CRLF = CR + LF

根 = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
ZHC = os.path.join(根, "zhc.py")
用例目录 = os.path.join(根, "验证", "第4级", "wasm")
工作 = os.path.join(根, "temp", "p43_gate")
旧件目录 = os.path.join(工作, "_旧件归档")
证据目录 = os.path.join(根, "门禁证据", "第4级")
复跑目录 = os.path.join(根, "方案", "门禁数据", "复跑")
报告路径 = os.path.join(证据目录, "门禁_4.3_报告.json")
os.makedirs(工作, exist_ok=True)


def 定报告路径(用户给):
    """报告落盘避让：4.5 的 E3 会以 --跳过回归 调用本脚本取子集结果，
    若仍写默认路径就会覆盖 4.3 全量组报告（留档冲突）。
    规则：显式 --报告路径 优先；子集模式（--跳过回归）自动改写 复跑/ 带时间戳；
    全量组仍写默认路径。"""
    if 用户给:
        return os.path.abspath(用户给)
    if "--跳过回归" in sys.argv:
        os.makedirs(复跑目录, exist_ok=True)
        return os.path.join(复跑目录, "门禁_4.3_子集_%s.json"
                            % time.strftime("%Y%m%d_%H%M%S"))
    return 报告路径

N_用例 = [
    "z01_64位边界.zc", "z02_负数取模.zc", "z03_无符号取反.zc",
    "f01_小数精度.zc", "f02_极值.zc", "f03_浮点比较.zc",
    "c01_表遍历聚合.zc", "c02_嵌套容器.zc", "c03_JSON往返.zc",
    "t01_中文多字节.zc", "t02_转义与空文本.zc", "t03_文本比较与拼接.zc",
    "e04_列表越界.zc",
]
E_用例 = ["e01_语法错误.zc", "e02_类型不符.zc", "e03_语义错误.zc"]

结果 = []


def 记(名, 通过, 说明=""):
    结果.append({"项": 名, "通过": bool(通过), "说明": 说明})
    print(("[绿] " if 通过 else "[红] ") + 名 + ("  " + 说明 if 说明 else ""))


def 跑(cmd, timeout=900, cwd=None):
    return subprocess.run(cmd, capture_output=True, timeout=timeout, cwd=cwd)


def 归一(b):
    return (b or b"").replace(CRLF, LF)


def 首行(b, n=160):
    t = (b or b"").decode("utf-8", "backslashreplace").strip()
    return (t.splitlines() or [""])[0][:n]



def 全文(b, n=1200):
    t = (b or b"").decode("utf-8", "backslashreplace").strip()
    return " ⏎ ".join(t.splitlines())[:n]
def 找_wasi_sdk():
    cands = []
    env = os.environ.get("ZHC_WASI_SDK")
    if env:
        cands.append(env)
    for root in (os.environ.get("ZHC_TOOLCHAIN_ROOT"), "D:" + os.sep + "ZHC-toolchain",
                 "C:" + os.sep + "ZHC-toolchain"):
        if not root:
            continue
        pool = os.path.join(root, "wasi-sdk")
        if os.path.isdir(pool):
            try:
                for name in sorted(os.listdir(pool)):
                    cands.append(os.path.join(pool, name))
            except OSError:
                pass
    for c in cands:
        if not c:
            continue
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
    for root in (os.environ.get("ZHC_TOOLCHAIN_ROOT"), "D:" + os.sep + "ZHC-toolchain",
                 "C:" + os.sep + "ZHC-toolchain"):
        if not root:
            continue
        pool = os.path.join(root, "wasmtime")
        if os.path.isdir(pool):
            try:
                for name in sorted(os.listdir(pool)):
                    p = os.path.join(pool, name, "wasmtime.exe")
                    if os.path.isfile(p):
                        return p
            except OSError:
                pass
    return None


def 找_vcvars():
    cands = [
        os.environ.get("ZHC_VCVARS"),
        "C:" + os.sep + "Program Files (x86)" + os.sep + "Microsoft Visual Studio" + os.sep + "2022"
        + os.sep + "BuildTools" + os.sep + "VC" + os.sep + "Auxiliary" + os.sep + "Build" + os.sep + "vcvars64.bat",
        "C:" + os.sep + "Program Files" + os.sep + "Microsoft Visual Studio" + os.sep + "2022"
        + os.sep + "BuildTools" + os.sep + "VC" + os.sep + "Auxiliary" + os.sep + "Build" + os.sep + "vcvars64.bat",
    ]
    for p in cands:
        if p and os.path.isfile(p):
            return p
    return None


# ---------------- A/B：双构建 + 行为一致
def 跑AB组(clang, sysroot, wasmtime, vcvars):
    # 历史残留（旧实现留下的 .stale/.stale2/.stale3）一次性移入归档子目录：
    # 它们长期被外部扫描器反复持有，留在工作目录会让同目录的改名/换名操作偶发 EACCES。
    try:
        for 残留 in os.listdir(工作):
            if ".stale" in 残留:
                try:
                    os.makedirs(旧件目录, exist_ok=True)
                    os.replace(os.path.join(工作, 残留),
                               os.path.join(旧件目录, "%d_%s" % (time.time_ns(), 残留)))
                except OSError:
                    pass
    except OSError:
        pass

    矩阵 = []
    for 名 in N_用例:
        源 = os.path.join(用例目录, 名)
        干 = os.path.splitext(名)[0]
        if not os.path.isfile(源):
            记("A0 " + 名, False, "用例文件缺失")
            continue
        exe = os.path.join(工作, 干 + ".x86.exe")
        wasm = os.path.join(工作, 干 + ".wasi.wasm")
        行 = {"用例": 名}
        # 构建前把旧产物移入归档子目录：旧文件不得冒充本次成功（防假绿）
        # 归档名带纳秒时间戳，全目录唯一，永不存在「目标名已被占用」的二次占用冲突。
        # 旧实现用固定后缀 .stale/.stale2/.stale3 原地改名，第三轮之后后缀全部存在，隔离必然失败，
        # 旧件留在原位再由内核原子换名撞上外部占用即报 WinError 5，表现为「用例本身坏了」的假 FAIL
        # （2026-11-15 与 2026-11-16 两次实测）。改为唯一名归档后该退化路径不存在。
        for 旧 in (exe, wasm):
            if os.path.isfile(旧):
                try:
                    os.makedirs(旧件目录, exist_ok=True)
                    目标 = os.path.join(旧件目录, "%d_%s" % (time.time_ns(), os.path.basename(旧)))
                    os.replace(旧, 目标)
                except OSError as e:
                    print("[提示] 旧产物归档失败（" + str(getattr(e, "winerror", e)) + "），旧件仍留原位："
                          + os.path.basename(旧) + "——本次构建结果可能受其干扰")

        # A1 x86-64 构建（真跑 zhc.py，走 MSVC 链）
        起1 = time.time()
        b1 = 跑([sys.executable, ZHC, 源, "-o", exe])
        行["x86构建"] = b1.returncode
        行["x86日志"] = 全文(b1.stderr or b1.stdout, 600)
        新1 = os.path.isfile(exe) and os.path.getmtime(exe) >= 起1 - 1
        记("A1 " + 名, b1.returncode == 0 and 新1,
          行["x86日志"] + ("" if 新1 else " ｜产物非本次新生成"))

        # A2 wasm32-wasi 构建（真跑 zhc.py，走 wasi-sdk 链）
        起2 = time.time()
        b2 = 跑([sys.executable, ZHC, 源, "--target", "wasm32-wasi", "-o", wasm])
        行["wasm构建"] = b2.returncode
        行["wasm日志"] = 全文(b2.stderr or b2.stdout, 600)
        新2 = os.path.isfile(wasm) and os.path.getmtime(wasm) >= 起2 - 1
        记("A2 " + 名, b2.returncode == 0 and 新2,
          行["wasm日志"] + ("" if 新2 else " ｜产物非本次新生成"))

        if not (os.path.isfile(exe) and os.path.isfile(wasm)):
            行["结论"] = "构建失败，跳过行为比对"
            矩阵.append(行)
            continue

        # A3 wasm 魔数与版本（不信任扩展名，读字节）
        with open(wasm, "rb") as f:
            头 = f.read(8)
        行["魔数"] = 头[:4].hex()
        行["版本"] = 头[4:8].hex()
        记("A3 " + 名, 头[:4] == b"\x00asm" and 头[4:8] == bytes([1, 0, 0, 0]),
          "魔数 " + 行["魔数"] + " 版本 " + 行["版本"])

        # A4 wasmtime 直接执行（不经任何胶水）
        e = 跑([exe], timeout=120)
        w = 跑([wasmtime, "run", "--", wasm], timeout=300)
        行["x86_rc"] = e.returncode
        行["wasm_rc"] = w.returncode
        行["wasmtime_自噪"] = 首行(w.stderr) if (b"wasmtime" in (w.stderr or b"").lower()
                                             or b"error" in (w.stderr or b"").lower()) else ""
        记("A4 " + 名, not 行["wasmtime_自噪"], 行["wasmtime_自噪"] or "wasmtime 正常托管")

        # B1 stdout 归一化后逐字节相等
        同 = 归一(e.stdout) == 归一(w.stdout)
        行["stdout一致"] = 同
        行["x86_out"] = 归一(e.stdout)[:400].decode("utf-8", "backslashreplace")
        行["wasm_out"] = 归一(w.stdout)[:400].decode("utf-8", "backslashreplace")
        记("B1 " + 名, 同, "" if 同 else "stdout 不一致")

        # B2 exitcode 相等
        记("B2 " + 名, e.returncode == w.returncode,
          "x86=" + str(e.returncode) + " wasm=" + str(w.returncode))

        # B3 stderr 归一化后相等
        同3 = 归一(e.stderr) == 归一(w.stderr)
        行["stderr一致"] = 同3
        记("B3 " + 名, 同3, "" if 同3 else
          "x86_err=" + 首行(e.stderr, 80) + " | wasm_err=" + 首行(w.stderr, 80))

        # B4 x86 侧不得出现孤立 CR（保证归一化只吃掉行尾差异）
        孤 = (e.stdout or b"").replace(CRLF, b"").count(CR)
        记("B4 " + 名, 孤 == 0, "孤立CR数 " + str(孤))

        行["结论"] = "OK" if (同 and 同3 and e.returncode == w.returncode) else "差异"
        矩阵.append(行)
    return 矩阵


# ---------------- D 组：错误路径一致性
def 跑D组():
    矩阵 = []
    for 名 in E_用例:
        源 = os.path.join(用例目录, 名)
        if not os.path.isfile(源):
            记("D0 " + 名, False, "用例文件缺失")
            continue
        a = 跑([sys.executable, ZHC, 源])
        b = 跑([sys.executable, ZHC, 源, "--target", "wasm32-wasi"])
        行 = {"用例": 名, "x86_rc": a.returncode, "wasm_rc": b.returncode,
             "x86_err": 首行(a.stderr), "wasm_err": 首行(b.stderr)}
        # D1 两链都必须在编译期失败（rc=1），不得一侧放过
        记("D1 " + 名, a.returncode == 1 and b.returncode == 1, 行["x86_err"])
        # D2 错误文案逐字节相同（含错误码与行号）
        同 = (a.stderr or b"") == (b.stderr or b"") and (a.stderr or b"") != b""
        行["错误一致"] = 同
        记("D2 " + 名, 同, "" if 同 else "x86=" + 行["x86_err"] + " | wasm=" + 行["wasm_err"])
        矩阵.append(行)
    return 矩阵


# ---------------- C 组：回归不破
def 跑回归():
    项 = [
        ("C1 门禁_4.1（第4级 4.1 全绿）", os.path.join(根, "验证", "第4级", "门禁_4.1.py"), []),
        ("C2 门禁_4.2（第4级 4.2 全绿）", os.path.join(根, "验证", "第4级", "门禁_4.2.py"), []),
        ("C3 全量 A/B（契约 1.1 退化 0）", os.path.join(根, "方案", "工具", "门禁_AB全量_契约1.1.py"), []),
        ("C4 架构自检（C01~C13，无 FAIL 即绿）", os.path.join(根, "方案", "工具", "架构自检.py"), []),
        ("C5 编辑面同源（IDE 侧 ≡ 智能体侧）", os.path.join(根, "验证", "第4级", "门禁_编辑面同源.py"), []),
        ("C6 第5级 P2 源码映射（错位率 0）", os.path.join(根, "验证", "第5级", "门禁_P2_映射.py"), []),
        ("C7 第5级 P2 DAP 调试（断点/变量/单步）", os.path.join(根, "验证", "第5级", "门禁_P2_DAP.py"), []),
        ("C8 第5级 P2 IDE 调试接入（VS Code 清单/随包/时序）", os.path.join(根, "验证", "第5级", "门禁_P2_IDE调试.py"), []),
    ]
    for 名, 脚本, 参数 in 项:
        if not os.path.isfile(脚本):
            记(名, False, "脚本缺失：" + 脚本)
            continue
        r = 跑([sys.executable, 脚本] + 参数, timeout=3600)
        尾 = (r.stdout or b"").decode("utf-8", "backslashreplace").strip().splitlines()
        说明 = (尾[-1][:160] if 尾 else 首行(r.stderr))
        记(名, r.returncode == 0, 说明)


def main():
    global 报告路径
    t0 = time.time()
    只json = "--json" in sys.argv
    跳过回归 = "--跳过回归" in sys.argv
    用户报告 = ""
    if "--报告路径" in sys.argv:
        i = sys.argv.index("--报告路径")
        if i + 1 < len(sys.argv):
            用户报告 = sys.argv[i + 1]
    报告路径 = 定报告路径(用户报告)

    clang, sysroot = 找_wasi_sdk()
    wasmtime = 找_wasmtime()
    vcvars = 找_vcvars()
    缺口 = []
    if not clang:
        缺口.append("wasi-sdk（bin/clang.exe + share/wasi-sysroot）未找到：设 ZHC_WASI_SDK 指向 wasi-sdk 根目录")
    if not wasmtime:
        缺口.append("wasmtime 未找到：设 ZHC_WASMTIME 指向 wasmtime.exe")
    if not vcvars:
        缺口.append("MSVC vcvars64.bat 未找到：x86-64 基线链不可用")

    工具链 = {
        "wasi_sdk_clang": clang,
        "wasi_sdk_sysroot": sysroot,
        "wasmtime": wasmtime,
        "vcvars64": vcvars,
    }
    if 缺口:
        for g in 缺口:
            print("[跳过] " + g)
        print("[跳过] A/B/D 组未执行：工具链不齐，门禁不给出通过结论。")
        结论 = "SKIP_工具链缺失"
        报告 = {
            "门禁": "4.3 C→wasm32-wasi 第二目标",
            "结论": 结论,
            "缺口": 缺口,
            "工具链": 工具链,
            "用例": {"N组": N_用例, "E组": E_用例},
            "A_B组矩阵": [],
            "D组矩阵": [],
            "断言": [{"项": "工具链前置", "通过": False, "跳过": True,
                    "说明": g} for g in 缺口],
            "汇总": {"PASS": 0, "FAIL": 0, "SKIP": len(缺口)},
            "耗时秒": round(time.time() - t0, 1),
        }
        os.makedirs(os.path.dirname(报告路径), exist_ok=True)
        with open(报告路径, "w", encoding="utf-8") as f:
            json.dump(报告, f, ensure_ascii=False, indent=1)
        print("报告：" + 报告路径)
        return 2

    工具链["clang版本"] = 首行(跑([clang, "--version"]).stdout, 120)
    工具链["wasmtime版本"] = 首行(跑([wasmtime, "--version"]).stdout, 120)

    print("=== A/B 组：双构建 + 行为一致（" + str(len(N_用例)) + " 例）===")
    AB = 跑AB组(clang, sysroot, wasmtime, vcvars)
    print("=== D 组：错误路径一致（" + str(len(E_用例)) + " 例）===")
    D = 跑D组()
    if 跳过回归:
        print("=== C 组：按 --跳过回归 未执行 ===")
    else:
        print("=== C 组：回归不破 ===")
        跑回归()

    通过 = sum(1 for r in 结果 if r["通过"])
    失败 = len(结果) - 通过
    结论 = "PASS" if 失败 == 0 and 通过 > 0 else "FAIL"

    报告 = {
        "门禁": "4.3 C→wasm32-wasi 第二目标",
        "结论": 结论,
        "判定口径": {
            "主判据": "同一源码在 x86-64 与 wasm32-wasi 两目标下行为一致（stdout/exitcode/stderr）",
            "行尾归一化": "比对前施加 CR LF -> LF，理由：x86 侧 stdout 走 Windows CRT 文本模式自带转换，属宿主运行时而非语言语义",
            "孤立CR校验": "x86 侧删除 CRLF 后不得残留 CR，防止归一化掩盖真实差异",
            "未覆盖": "文件写入的行尾与编码字节级差异（x86 文本模式会把 LF 落盘为 CR LF）不在本门禁判据内，另案登记",
            "非判据": "能编译出 .wasm 不算通过；命令模块可被 wasmtime 直接执行也只是前置条件",
        },
        "工具链": 工具链,
        "用例": {"N组": N_用例, "E组": E_用例},
        "A_B组矩阵": AB,
        "D组矩阵": D,
        "断言": 结果,
        "汇总": {"PASS": 通过, "FAIL": 失败, "SKIP": 0},
        "耗时秒": round(time.time() - t0, 1),
    }
    os.makedirs(os.path.dirname(报告路径), exist_ok=True)
    with open(报告路径, "w", encoding="utf-8") as f:
        json.dump(报告, f, ensure_ascii=False, indent=1)

    print("")
    print("汇总：PASS " + str(通过) + " / FAIL " + str(失败) + " / 耗时 "
          + str(round(time.time() - t0, 1)) + " 秒")
    print("结论：" + 结论)
    print("报告：" + 报告路径)
    return 0 if 结论 == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
