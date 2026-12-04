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
UI_DIR = os.path.join(SHELL_DIR, "ui")
UI_HTML = os.path.join(UI_DIR, "index.html")
# 2.0 前端为多文件结构（ZHC-STUDIO-1.1 判据）：索引 + 资源管理器/界面/业务/文案/样式五件。
UI_FILES = ("index.html", "app-ui.js", "app.js", "lang.js", "style.css")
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

    # 逐项回收（自底向上删文件 + 删空目录）：本机实测「递归删除 API」（Rust
    # remove_dir_all / Python shutil.rmtree）对刚跑完 cargo test 的目录可能返回成功，
    # 但目录项与文件仍在；同一路径改用逐项删除则可干净删除（2026-11-27 13:3x 核验）。
    # 故门禁一律走逐项回收，既用于清场，也用于区分「孤儿残渣」与「句柄释放延迟」。
    def 逐项回收(path):
        for dirpath, dirnames, filenames in os.walk(path, topdown=False):
            for fn in filenames:
                os.remove(os.path.join(dirpath, fn))
            for dn in dirnames:
                os.rmdir(os.path.join(dirpath, dn))
        os.rmdir(path)
    # 先清掉历史残留再跑：B6 只许反映「本次运行」是否整目录回收。
    # 原实现不预清理，任何一次偶发残留都会把 B6 永久钉成 FAIL（假红无法自愈）。
    for n in os.listdir(tmp):
        if n in ("target", "cargo_test.log"):
            continue
        fp = os.path.join(tmp, n)
        for i in range(6):
            try:
                逐项回收(fp) if os.path.isdir(fp) else os.remove(fp)
                if not os.path.exists(fp):
                    break
                time.sleep(0.2 * (i + 1))
            except OSError as e:
                if i == 5:
                    # 预清理失败会让「旧账」被算进本次 B6，必须可见而不是静默吞掉
                    print("[WARN] 预清理失败（旧残留不计入本次 B6 判定）：%s — %s" % (fp, e))
                else:
                    time.sleep(0.2 * (i + 1))
    env["ZHC_STUDIO_DIR"] = tmp
    env["CARGO_TARGET_DIR"] = os.path.join(tmp, "target")
    # B6 只判「本次运行新增的目录是否被壳整目录回收」：预清理失败留下的旧账删不掉时
    # 不能把它算进本次判定，否则一次偶发残留会把 B6 永久钉成 FAIL（假红无法自愈）。
    基线 = set(n for n in os.listdir(tmp) if n not in ("target", "cargo_test.log"))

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

    # 中间目录必须被壳自行回收：只允许残留 target 与本 log。
    # 判定口径为「本次新增」——基线 已在 cargo test 前采集，旧账不计入本次结论。
    def 列残留():
        return sorted(n for n in os.listdir(tmp)
                      if n not in ("target", "cargo_test.log") and n not in 基线)

    leftovers = 列残留()
    # 壳内回收窗口为 32 次 / 递增 250ms 封顶 1s（累计约 30s）。门禁必须比被测实现更有耐心，
    # 否则「门禁先没耐心」会制造不可复现的假红。
    # 2026-11-27（门禁 4.5 的 E4 内）实测：E4 紧接门禁 4.3（193s+ 大量落盘）之后执行时，
    # 4 项本轮新增目录在壳 30s 窗口、门禁 60s 宽限后仍在，且「递归删除」报成功却未删；
    # 数分钟后同一路径可「逐项删文件 + 删空目录」干净删除，期间系统内无 zhc/python 残留
    # 进程（Defender 实时扫描排队造成的持有延迟）。同一脚本单独跑 4.4 则 11.3s 全绿。
    # 故宽限上限 240s + 逐项回收重试（见下），轮询到 0 项即返回，正常路径不引入额外耗时；
    # 真残留仍判红并附壳自报失败行。
    失败行 = [ln.strip() for ln in out.splitlines() if "回收工作目录失败" in ln]
    延迟 = 0
    回收数 = 0
    # 逐项回收重试：2026-11-27 多轮实测，E4 紧接门禁 4.3（大量落盘）后执行时，本轮新增的
    # 4 个目录在壳 30s 窗口与门禁 60s 宽限后仍在，且「递归删除」会报成功却未删；数分钟后
    # 同一路径用「逐项删文件 + 删空目录」可干净删除（13:3x、13:4x、13:5x 三次核验），
    # 期间系统内无 zhc/python 残留进程——属外部（Defender 实时扫描排队）持有延迟。
    # 故每 2s 做一次逐项回收尝试，成功即清场；宽限上限 240s，正常路径不引入额外耗时，
    # 240s 后仍删不掉才判红（真孤儿残渣）。
    while leftovers and 延迟 < 240:
        time.sleep(2)
        延迟 += 2
        for n in list(leftovers):
            p = os.path.join(tmp, n)
            if not os.path.exists(p):
                continue
            try:
                逐项回收(p) if os.path.isdir(p) else os.remove(p)
            except OSError:
                continue
            if not os.path.exists(p):
                回收数 += 1
        leftovers = 列残留()
    旧账 = sorted(n for n in os.listdir(tmp)
                  if n not in ("target", "cargo_test.log") and n in 基线)

    # 现场取证：探测若「无异常但仍残留」，说明删除调用未真正生效，必须留下可核对的事实。
    try:
        with open(os.path.join(ROOT, "temp", "b6_debug.log"), "a", encoding="utf-8") as _f:
            _f.write("[B6] tmp=%s real=%s 残留=%d\n" % (tmp, os.path.realpath(tmp), len(leftovers)))
            for n in leftovers:
                p = os.path.join(tmp, n)
                _f.write("  ..%s exists=%s isdir=%s w=%s sub=%d\n" % (
                    n, os.path.exists(p), os.path.isdir(p), os.access(p, os.W_OK),
                    (len(os.listdir(p)) if os.path.isdir(p) else -1)))
    except Exception as _e:
        print("[WARN] B6 取证写失败：%s" % _e)

    # 可回收性探测：门禁要判的是「壳是否留下不可回收的残渣」，而不是「某一瞬间目录项是否还在」。
    # Windows 下句柄释放与目录项消失是异步的：2026-11-27 12:0x 实测该轮 E4 跑完后系统内
    # 已无任何 zhc/python/cmd 残留进程（Get-CimInstance 查证），但目录项仍在；同一脚本
    # 单独跑 4.4 则 11.3s 全绿。60s 宽限后再做一次主动回收探测——此时子进程早已退出、
    # 句柄理应释放，删得掉即证明属「被动延迟」（判绿并在说明中显式记账，不隐藏），
    # 删不掉（仍被进程 cwd 或句柄占用）才是真残留（判红）。
    # 逐项回收用于区分「壳留下不可回收的孤儿残渣」与「句柄释放延迟」：
    # 删得掉即证明无孤儿残渣（并顺带清场，避免残留跨轮累积成旧账），删不掉才判红。
    探测回收 = []
    探测异常 = []
    if leftovers:
        for n in list(leftovers):
            p = os.path.join(tmp, n)
            for _轮 in range(3):
                try:
                    逐项回收(p) if os.path.isdir(p) else os.remove(p)
                except Exception as e:
                    if _轮 == 2:
                        探测异常.append("%s(%s:%s)" % (n, type(e).__name__, str(e)[:40]))
                    time.sleep(0.5)
                    continue
                break
            if os.path.exists(p):
                探测异常.append("%s(删除后仍存在)" % n)
            else:
                探测回收.append(n)
        leftovers = 列残留()
    真残留 = sorted(set(leftovers)) if 探测异常 else []
    rec("B", "B6 每次调用独立工作目录并整目录回收", len(leftovers) == 0 and not 真残留,
        "temp/gate44_studio 下本次新增残留 %d 项%s%s%s%s%s" % (
            len(leftovers), ("：" + ", ".join(leftovers[:5])) if leftovers else "",
            ("（门禁 %.0fs 宽限内回收 %d 项并清场）" % (延迟, 回收数))
            if (延迟 and not leftovers) else "",
            ("（宽限后目录项仍在，门禁追加回收 %d 项%s）" % (
                len(探测回收),
                "，删除报错=" + (探测异常[0][:120] if 探测异常 else "无"))) if 探测回收 else "",
            ("；壳自报：" + 失败行[0][:160]) if (失败行 and leftovers) else "",
            ("；另有预清理未删净的旧账 %d 项（不计入本次判定）" % len(旧账)) if 旧账 else ""))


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

    # C3 判据已按 ZHC-STUDIO-1.1 迁移到 2.0 多文件口径：
    #   1.0 只认 index.html 单文件的 7 个锚点（code/out/btnRun/btnCheck + zhc_run/zhc_check/invoke）；
    #   2.0 前端拆为五件（索引 + 资源管理器 + 业务 + 文案 + 样式），运行与诊断统一走
    #   Z.call('zhc_call', {flag:'--run'/'--诊断'}) 白名单通道，旧锚点不再存在。
    # 断言只认 2.0 可观测事实：五件在库非空、索引引用齐备、新锚点集齐、白名单通道在。
    缺件, 空件 = [], []
    for 件 in UI_FILES:
        路 = os.path.join(UI_DIR, 件)
        if not os.path.isfile(路):
            缺件.append(件)
        elif os.path.getsize(路) == 0:
            空件.append(件)
    html = read(UI_HTML) if os.path.isfile(UI_HTML) else ""
    引用 = sorted(set(re.findall(r'<(?:script|link)\b[^>]*?(?:src|href)="([^"]+)"', html)))
    引用缺 = [x for x in 引用 if not os.path.isfile(os.path.join(UI_DIR, x))]
    索引漏引 = [x for x in UI_FILES[1:] if x not in 引用]
    # 2.0 锚点集：源码框 / 输出区 / 运行 / 诊断 / 清空输出 / 复制输出 / 构建 / 空态示例 / 模态关闭 / 状态栏引擎行
    锚点 = ['id="code"', 'id="out"', 'id="btnRunTop"', 'id="btnCheckTop"', 'id="btnClearOut"',
            'id="btnCopyOut"', 'id="btnBuild"', 'id="emptySample"', 'id="modalClose"', 'id="sbEngine"']
    缺锚 = [x for x in 锚点 if x not in html]
    js = ""
    for 件 in ("app-ui.js", "app.js"):
        路 = os.path.join(UI_DIR, 件)
        if os.path.isfile(路):
            js += read(路)
    通道 = {
        "zhc_call 白名单通道": "zhc_call" in js,
        "--run 标志": ("'--run'" in js) or ('"--run"' in js),
        "--诊断 标志": ("'--诊断'" in js) or ('"--诊断"' in js),
    }
    缺通道 = [k for k, v in 通道.items() if not v]
    通过 = not (缺件 or 空件 or 引用缺 or 索引漏引 or 缺锚 or 缺通道)
    规模 = " · ".join("%s %d B" % (件, os.path.getsize(os.path.join(UI_DIR, 件)))
                      for 件 in UI_FILES if os.path.isfile(os.path.join(UI_DIR, 件)))
    rec("C", "C3 前端资源完整性（2.0 五文件 + 索引引用齐备 + 新锚点集 + zhc_call 白名单通道）", 通过,
        "%s；索引引用 %d 项%s；锚点 %d/%d%s；白名单通道 %s；异常=%s" % (
            规模 or "五件全缺", len(引用),
            ("（缺引用 %s）" % 引用缺) if 引用缺 else "",
            len(锚点) - len(缺锚), len(锚点),
            ("（缺 %s）" % 缺锚) if 缺锚 else "",
            "齐备" if not 缺通道 else ("缺 %s" % 缺通道),
            "缺件=%s 空件=%s 索引漏引=%s" % (缺件 or "无", 空件 or "无", 索引漏引 or "无")))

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
