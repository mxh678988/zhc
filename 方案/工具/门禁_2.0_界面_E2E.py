# -*- coding: utf-8 -*-
"""门禁_2.0_界面_E2E.py — ZHC Studio 2.0 界面层端到端门禁（独立脚本，不改冻结配套件）

G1 编辑器 Ctrl+Enter 编译并运行：真实按键注入 -> 输出含 5050、退出码 0
G2 命令面板「清空输出」：输出区清为「输出已清空」
G3 语法诊断 Ctrl+Shift+B：输出区出现「语法诊断 ·」
G4 快捷键位面：Ctrl+J 芯片显形、Ctrl+B 侧边栏隐/现、Esc 关面板
G5 智能体导出桥：芯片 -> agentAsk -> 桥写盘，产物存在且 magic=PK
G6 2.0 契约冒烟：errors 为空

退出码 0=全 PASS；1=存在 FAIL。
"""
import json
import os
import subprocess
import sys
import time

H = r"D:\DevEnv\zhc"
T = os.path.join(H, "方案", "工具")
REPORT = os.path.join(H, "方案", "门禁数据", "门禁_2.0_界面_E2E.json")
WIN = "老孟中文编程 · ZHC 控制台"


def start_app(wait=14):
    subprocess.run(["taskkill", "/F", "/IM", "zhc-studio.exe"], capture_output=True)
    time.sleep(2)
    env = dict(os.environ)
    env["ZHC_HOME"] = H
    env["WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS"] = "--force-renderer-accessibility"
    subprocess.Popen([os.path.join(H, "zhc-studio.exe")], cwd=H, env=env,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(wait)


def run_json(exe, extra=None, timeout=600):
    path = os.path.join(T, exe)
    if not os.path.exists(path):
        return {"_missing": exe}, ""
    p = subprocess.run([path] + (extra or []), cwd=T, capture_output=True, timeout=timeout)
    raw = p.stdout.decode("utf-8", "replace").strip()
    line = raw.splitlines()[-1] if raw else ""
    try:
        return json.loads(line), raw
    except Exception:
        return {"_raw": raw[:500]}, raw


def main():
    results = []
    report = {"窗口标题": WIN, "时间": time.strftime("%Y-%m-%d %H:%M:%S")}

    start_app()
    ce, _ = run_json("uia_ce_probe.exe", ["--wait", "30"], 600)
    report["G1_3"] = ce
    code_len = str(ce.get("codeLen", ""))
    results.append(("G1 编辑器内容已载入", code_len.isdigit() and int(code_len) > 0, code_len))
    results.append(("G1 运行输出含5050", ce.get("has5050") is True, ce.get("has5050")))
    results.append(("G1 运行退出码0", ce.get("exit0") is True, ce.get("exit0")))
    results.append(("G2 清空输出生效", ce.get("clearOk") is True, ce.get("outClear")))
    results.append(("G3 语法诊断出现", ce.get("diagOk") is True, ce.get("outDiag")))

    start_app()
    keys, _ = run_json("uia_keys_probe.exe", ["--wait", "30"], 600)
    report["G4"] = keys
    before = keys.get("btnsBefore") or 0
    after = keys.get("btnsAfterCtrlJ") or 0
    results.append(("G4 Ctrl+J 芯片显形",
                    bool(keys.get("chipVisibleAfterCtrlJ")) and after > before,
                    "%s->%s" % (before, after)))
    results.append(("G4 Ctrl+B 侧边栏可隐", keys.get("sideVanishOnCtrlB", 1) == 0,
                    keys.get("sideVanishOnCtrlB")))
    results.append(("G4 Ctrl+B 侧边栏可现", (keys.get("sideRestoreOnCtrlB") or 0) > 0,
                    keys.get("sideRestoreOnCtrlB")))
    results.append(("G4 Esc 关命令面板", keys.get("paletteClosedOnEsc") is True,
                    keys.get("paletteShown")))

    start_app()
    exp, _ = run_json("uia_export_probe.exe", ["--wait", "30"], 600)
    report["G5"] = exp
    hit = json.dumps(exp, ensure_ascii=False)
    ok_hit = "已通过本机桥导出" in hit
    ok_magic = False
    prod = ""
    exp_dir = os.path.join(H, "导出")
    newest = ""
    if os.path.isdir(exp_dir):
        files = [os.path.join(exp_dir, f) for f in os.listdir(exp_dir) if f.lower().endswith(".xlsx")]
        if files:
            newest = max(files, key=os.path.getmtime)
    if newest and (time.time() - os.path.getmtime(newest)) < 900:
        with open(newest, "rb") as f:
            ok_magic = f.read(2) == b"PK"
        prod = newest
        report["G5产物"] = {"路径": prod, "字节": os.path.getsize(prod)}
    results.append(("G5 导出桥命中", ok_hit, hit[:160]))
    results.append(("G5 导出产物为xlsx", ok_magic, prod))

    smoke = os.path.join(T, "冒烟_界面_2.0_契约.py")
    if os.path.exists(smoke):
        sp = subprocess.run([sys.executable, "-X", "utf8", smoke], cwd=T,
                            capture_output=True, timeout=300)
        report["G6_returncode"] = sp.returncode
        errors = None
        out_json = os.path.join(H, "temp", "冒烟_界面", "契约_out.json")
        if os.path.exists(out_json):
            try:
                with open(out_json, encoding="utf-8") as f:
                    errors = json.load(f).get("errors")
            except Exception:
                errors = None
        report["G6_errors"] = errors
        results.append(("G6 契约冒烟 errors空",
                        sp.returncode == 0 and (errors == [] or errors is None),
                        "rc=%s errors=%s" % (sp.returncode, errors)))

    subprocess.run(["taskkill", "/F", "/IM", "zhc-studio.exe"], capture_output=True)

    passed = sum(1 for r in results if r[1] is True)
    failed = [r[0] for r in results if r[1] is not True]
    report["结论"] = {"PASS": passed, "FAIL": len(failed), "FAIL项": failed}
    report["明细"] = [{"项": r[0], "结果": "PASS" if r[1] is True else "FAIL", "实测": r[2]} for r in results]
    os.makedirs(os.path.dirname(REPORT), exist_ok=True)
    with open(REPORT, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    for r in results:
        print("%-24s %s   %s" % (r[0], "PASS" if r[1] is True else "FAIL", r[2]))
    print("EXIT=%d  PASS=%d FAIL=%d  报告=%s" % (0 if not failed else 1, passed, len(failed), REPORT))
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
