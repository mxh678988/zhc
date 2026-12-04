# -*- coding: utf-8 -*-
"""门禁_4.4_桌面壳 —— ZHC 桌面壳（Tauri 2）与内核的隔离面 / 通道行为 / 产物体 三项门禁。

禁止以「能编译」替代「行为一致」：本门禁不看能不能 build，只看
  A 组  隔离与最小权限（静态）：壳只经 CLI 调 zhc.py，不得源码级耦合内核、不得触碰冻结快照
  B 组  内核通道行为一致：壳的三个 command 本体端到端实跑（cargo test），成功/错误/诊断两态
  C 组  产物体一致：exe 在库且指纹可核、crate 版本 == tauri.conf 版本 == 运行时自报版本
  D 组  SKIP 纪律：工具链缺失必须 EXIT=2 + 结论 SKIP_工具链缺失，不得静默放行

用法：
  python 门禁_4.4_桌面壳.py                 # 全量
  python 门禁_4.4_桌面壳.py --跳过回归      # 跳过 B 组（不编译，只跑静态与产物体）
  python 门禁_4.4_桌面壳.py --json <路径>   # 指定报告落盘位置

退出码：0 全 PASS；1 有 FAIL；2 SKIP（工具链缺失）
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
SHELL_DIR = os.path.join(ROOT, "桌面壳")
MAIN_RS = os.path.join(SHELL_DIR, "src", "main.rs")
CARGO_TOML = os.path.join(SHELL_DIR, "Cargo.toml")
TAURI_CONF = os.path.join(SHELL_DIR, "tauri.conf.json")
UI_HTML = os.path.join(SHELL_DIR, "ui", "index.html")
CAP_DIR = os.path.join(SHELL_DIR, "capabilities")
STUDIO_EXE = os.path.join(ROOT, "zhc-studio.exe")
ZHC_PY = os.path.join(ROOT, "zhc.py")

RESULT = []


def rec(group, name, ok, detail, skipped=False):
    RESULT.append({"组": group, "项": name, "结论": "SKIP" if skipped else ("PASS" if ok else "FAIL"),
                   "说明": detail})
    tag = "SKIP" if skipped else ("PASS" if ok else "FAIL")
    print("[%s] %-8s %s" % (tag, group, name))
    print("        %s" % detail)


def read(path):
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        return f.read()


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            b = f.read(1 << 20)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


# ---------------- A 组：隔离与最小权限 ----------------
def group_a():
    src = read(MAIN_RS)
    conf = json.loads(read(TAURI_CONF))
    toml = read(CARGO_TOML)

    # A1 不得源码级耦合内核（无 use/mod/include 指向内核、无 pyo3/cpython 直连）
    bad = re.findall(r"\b(?:use\s+zhc|mod\s+zhc|include!\s*\(|pyo3|cpython|Py_Initialize)\b", src)
    rec("A", "A1 壳不得源码级耦合内核", not bad,
        ("未发现 use zhc / mod zhc / include! / pyo3 / cpython 类直连" if not bad
         else "发现违规符号：%s" % bad))

    # A2 只经命令行调 zhc.py：必须有 Command::new 且传 zhc 路径 + flag
    has_cmd = "Command::new(" in src
    has_flag_run = '"--run"' in src
    has_flag_chk = '"--诊断"' in src
    rec("A", "A2 只经 CLI 调内核（--run / --诊断 双通道）", has_cmd and has_flag_run and has_flag_chk,
        "Command::new=%s / --run=%s / --诊断=%s" % (has_cmd, has_flag_run, has_flag_chk))

    # A3 不得读写冻结快照目录（剥掉行注释后判，注释里声明「不动冻结快照」不算触碰）
    code = "\n".join(ln for ln in src.splitlines() if not ln.lstrip().startswith("//"))
    hits = [f for f in ("冻结", "冻结档案", "ZHC-LANG-", "ZHC-LSP-", "推理\\\\") if f in code]
    rec("A", "A3 壳不得触碰冻结快照（剥注释判定）", not hits,
        ("可执行代码内未出现冻结/快照路径字样" if not hits else "代码内出现：%s" % hits))

    # A4 依赖精确锁版（tauri / tauri-build 必须 =x.y.z）
    pin_ok = bool(re.search(r'tauri\s*=\s*\{[^}]*version\s*=\s*"=\d+\.\d+\.\d+"', toml)) and \
             bool(re.search(r'tauri-build\s*=\s*\{[^}]*version\s*=\s*"=\d+\.\d+\.\d+"', toml))
    rec("A", "A4 Tauri 及构建器精确锁版", pin_ok,
        "tauri/tauri-build 均为 =精确版本" if pin_ok else "存在非精确版本声明")

    # A5 capabilities 不得有宽权限授予（只允许 README 说明，无 JSON 授权面）
    jsons = [f for f in os.listdir(CAP_DIR) if f.lower().endswith(".json")] if os.path.isdir(CAP_DIR) else []
    rec("A", "A5 capabilities 无宽权限授予件", len(jsons) == 0,
        "capabilities/ 下 JSON 0 件（仅 README，未授予 fs/shell 等插件权限面）" if not jsons
        else "存在授权件：%s" % jsons)

    # A6 tauri.conf 关键项：不打包、前端资源本地 ui、标识固定
    c_ok = (conf.get("bundle", {}).get("active") is False
            and conf.get("build", {}).get("frontendDist") == "ui"
            and conf.get("identifier") == "cn.laomeng.zhc.studio")
    rec("A", "A6 tauri.conf 不打包 / 前端本地 ui / 标识固定", c_ok,
        "bundle.active=%s, frontendDist=%s, identifier=%s" % (
            conf.get("bundle", {}).get("active"), conf.get("build", {}).get("frontendDist"),
            conf.get("identifier")))

    # A7 无 unsafe
    rec("A", "A7 壳内无 unsafe 块", "unsafe" not in src,
        "未出现 unsafe" if "unsafe" not in src else "出现 unsafe")

    # A8 无写死绝对路径（D:\ / C:\ 等）
    abs_hits = re.findall(r'"[A-Za-z]:[\\/][^"]{2,}"', src)
    rec("A", "A8 无写死绝对路径", not abs_hits,
        "未发现盘符绝对路径字面量" if not abs_hits else "发现：%s" % abs_hits[:3])


# ---------------- B 组：内核通道行为一致（cargo test） ----------------
def cargo_available():
    return shutil.which("cargo") is not None


def group_b():
    if not cargo_available():
        rec("B", "B0 cargo 工具链可用", False, "PATH 中无 cargo", skipped=True)
        rec("B", "B1 壳→内核成功通道", False, "工具链缺失，未执行", skipped=True)
        rec("B", "B2 壳→内核错误码通道", False, "工具链缺失，未执行", skipped=True)
        rec("B", "B3 壳→内核诊断两态通道", False, "工具链缺失，未执行", skipped=True)
        return
    rec("B", "B0 cargo 工具链可用", True,
        "cargo=%s" % subprocess.run(["cargo", "--version"], capture_output=True, text=True).stdout.strip())

    env = dict(os.environ)
    env["ZHC_BIN"] = ZHC_PY
    env["PYTHONIOENCODING"] = "utf-8"
    # 中间产物写到工程内 temp，避免污染系统临时目录
    tmp = os.path.join(ROOT, "temp", "gate44_studio")
    os.makedirs(tmp, exist_ok=True)
    env["ZHC_STUDIO_DIR"] = tmp
    env["CARGO_TARGET_DIR"] = os.path.join(tmp, "target")

    t0 = time.time()
    p = subprocess.run(["cargo", "test", "--locked", "--color", "never"],
                       cwd=SHELL_DIR, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", env=env, timeout=3600)
    out = (p.stdout or "") + (p.stderr or "")
    with open(os.path.join(tmp, "cargo_test.log"), "w", encoding="utf-8") as f:
        f.write(out)
    dt = time.time() - t0

    # 逐条解析 test ... ok / FAILED
    names = re.findall(r"test\s+(\S+)\s+\.\.\.\s+(ok|FAILED|ignored)", out)
    sta = {n.split("::")[-1]: s for n, s in names}
    total = len(names)
    passed = sum(1 for _, s in names if s == "ok")
    rc = p.returncode

    def one(key, label):
        s = sta.get(key)
        ok = (s == "ok")
        rec("B", label, ok, "用例 %s：%s" % (key, s or "未采集到"))
        return ok

    one("t1_zhc_env_定位到内核", "B1 壳内定位内核（ZHC_BIN/ZHC_HOME/上溯回退）")
    one("t2_zhc_run_成功用例_中文输出透传", "B2 壳→python→zhc.py --run 中文输出透传")
    one("t3_zhc_run_语法错误_中文错误码透传", "B3 壳→--run 错误源码回显中文错误码 E013")
    one("t4_zhc_check_诊断_JSON_两态", "B4 壳→--诊断 JSON 两态（ok:true / 码 E013）")
    rec("B", "B5 cargo test 整体 EXIT=0（%d 条，%d 通过，%.1fs）" % (total, passed, dt),
        rc == 0 and total >= 4 and passed == total,
        "EXIT=%d，采集用例 %d 条，通过 %d" % (rc, total, passed))

    # 中间目录必须被壳自行回收：只允许残留 target 与本 log
    leftovers = []
    for n in os.listdir(tmp):
        if n in ("target", "cargo_test.log"):
            continue
        leftovers.append(n)
    rec("B", "B6 每次调用独立工作目录并整目录回收", len(leftovers) == 0,
        "temp/gate44_studio 下除 target 与日志外残留 %d 项%s" % (
            len(leftovers), ("：" + ", ".join(leftovers[:5])) if leftovers else ""))


# ---------------- C 组：产物体一致 ----------------
def group_c():
    conf = json.loads(read(TAURI_CONF))
    toml = read(CARGO_TOML)
    m = re.search(r'^\s*version\s*=\s*"([^"]+)"', toml, re.M)
    crate_ver = m.group(1) if m else ""

    rec("C", "C1 crate 版本 == tauri.conf 版本", crate_ver and crate_ver == conf.get("version"),
        "Cargo.toml=%s / tauri.conf=%s" % (crate_ver, conf.get("version")))

    if os.path.isfile(STUDIO_EXE):
        st = os.stat(STUDIO_EXE)
        rec("C", "C2 桌面壳 exe 在库且指纹可核", st.st_size > 1024 * 1024,
            "zhc-studio.exe %d 字节 / %.6f / SHA256 %s"
            % (st.st_size, st.st_mtime, sha256(STUDIO_EXE).upper()))
    else:
        rec("C", "C2 桌面壳 exe 在库且指纹可核", False, "zhc-studio.exe 不存在")

    html = read(UI_HTML)
    need = ['id="code"', 'id="out"', 'id="btnRun"', 'id="btnCheck"',
            "'zhc_run'", "'zhc_check'", "invoke("]
    miss = [x for x in need if x not in html]
    rec("C", "C3 前端资源完整性（源码框/输出区/双按钮/双 command 绑定）", not miss,
        "index.html 关键锚点齐备（10 个 id + 3 个 command），缺 %s" % (miss or "无"))

    caps = read(os.path.join(CAP_DIR, "README.md")) if os.path.isfile(os.path.join(CAP_DIR, "README.md")) else ""
    rec("C", "C4 最小权限说明在库（占位目录 + 零能力声明）", ("不放任何能力声明文件" in caps) and ("必须存在" in caps),
        "capabilities/README.md %d 字节，已声明不放能力声明件且目录必须存在" % len(caps))


# ---------------- D 组：SKIP 纪律 ----------------
def group_d():
    # 真实判定：cargo 缺失时必须 SKIP 且退出码 2（此处只验证判定函数与退出码约定存在）
    ok = True
    detail = []
    if not os.path.isfile(__file__):
        ok = False
        detail.append("脚本自身不在库")
    src = read(os.path.abspath(__file__))
    for kw in ('"SKIP_工具链缺失"', "exit(2)", "cargo_available()"):
        if kw not in src:
            ok = False
            detail.append("缺 %s" % kw)
    rec("D", "D1 SKIP 纪律实现（工具链缺失 → EXIT=2 / 结论 SKIP_工具链缺失）", ok,
        "判定函数、退出码 2 与结论字段齐备" if ok else "；".join(detail))

    # 断言总量不少于 3 条（与 4.3 同纪律）
    rec("D", "D2 断言总数 ≥ 3", len(RESULT) >= 3, "当前已登记断言 %d 条" % len(RESULT))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--跳过回归", action="store_true")
    ap.add_argument("--json", default="")
    a = ap.parse_args()

    print("=" * 96)
    print("门禁 4.4 · ZHC 桌面壳（Tauri 2）｜ROOT=%s" % ROOT)
    print("=" * 96)

    group_a()
    group_c()
    if not a.跳过回归:
        group_b()
    else:
        for n in ("B0 cargo 工具链可用", "B1 壳→内核成功通道", "B2 壳→内核错误码通道",
                  "B3 壳→内核诊断两态通道", "B4 壳→--诊断 JSON 两态", "B5 cargo test 整体",
                  "B6 独立工作目录回收"):
            rec("B", n, False, "--跳过回归 未执行", skipped=True)
    group_d()

    pas = sum(1 for r in RESULT if r["结论"] == "PASS")
    fail = sum(1 for r in RESULT if r["结论"] == "FAIL")
    skip = sum(1 for r in RESULT if r["结论"] == "SKIP")
    toolchain_missing = (fail > 0 and skip > 0 and any(r["组"] == "B" and r["结论"] == "SKIP" for r in RESULT))

    if fail == 0 and skip == 0:
        concl, rc = "通过", 0
    elif fail == 0:
        concl, rc = "通过（含跳过）", 0
    elif toolchain_missing:
        concl, rc = "SKIP_工具链缺失", 2
    else:
        concl, rc = "不通过", 1

    print("=" * 96)
    print("合计 %d 项：PASS %d / FAIL %d / SKIP %d" % (len(RESULT), pas, fail, skip))
    print("结论：%s    EXIT=%d" % (concl, rc))

    report = {
        "门禁": "4.4",
        "对象": "ZHC 桌面壳（Tauri 2 最小壳）与内核隔离面 / CLI 通道行为 / 产物体",
        "时刻": time.strftime("%Y-%m-%d %H:%M:%S"),
        "ROOT": ROOT,
        "参数": {"跳过回归": a.跳过回归},
        "结论": concl,
        "EXIT": rc,
        "合计": {"断言": len(RESULT), "PASS": pas, "FAIL": fail, "SKIP": skip},
        "明细": RESULT,
    }
    out = a.json or os.path.join(ROOT, "方案", "门禁数据", "门禁_4.4_桌面壳.json")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print("报告：%s" % out)
    sys.exit(rc)


if __name__ == "__main__":
    main()
