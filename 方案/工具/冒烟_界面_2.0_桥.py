# -*- coding: utf-8 -*-
"""前端真链路验证：注入 __TAURI__ stub 把 invoke 转给本机（fs 用 Python 实现，bridge 调真实桥进程）。

验证目标：1) 启动默认根目录落在工程内「示例」；2) 智能体把选中表格经桥上盘导出 xlsx。
"""
import json
import os
import pathlib
import subprocess
import time

from playwright.sync_api import sync_playwright

UI = pathlib.Path(r"D:\DevEnv\zhc\桌面壳\ui")
ROOT = pathlib.Path(r"D:\DevEnv\zhc")
BRIDGE = ROOT / "桥" / "zhc_bridge.py"
OUT = ROOT / "temp" / "冒烟_界面"; OUT.mkdir(parents=True, exist_ok=True)
EXPORT_DIR = ROOT / "导出"
NOISE = {"__pycache__", ".git", ".svn", ".idea", ".vscode", "node_modules", ".venv", "venv", "target", "dist", ".cache"}

TABLE = "\n".join([
    "| 零件 | 数量 | 单价 |",
    "| --- | --- | --- |",
    "| 螺丝 | 12 | 0.35 |",
    "| 扳手 | 3 | 19.9 |",
])


def fs_list(d):
    base = pathlib.Path(d) if d else ROOT
    dirs, files = [], []
    for e in sorted(os.scandir(base), key=lambda x: (not x.is_dir(), x.name)):
        if e.is_dir():
            if e.name.lower() in NOISE:
                continue
            dirs.append(e.name)
        else:
            files.append({"name": e.name, "size": e.stat().st_size, "path": str(pathlib.Path(e.path))})
    return {"dir": str(base), "parent": str(base.parent), "dirs": dirs, "files": files}


def bridge_call(args):
    req = {
        "版本": "1.0",
        "模块": args.get("module") or args.get("module_name") or "",
        "方法": args.get("method") or "",
        "参数": args.get("params") or {},
    }
    proc = subprocess.run(
        ["python", "-X", "utf8", str(BRIDGE)],
        input=json.dumps(req, ensure_ascii=False) + "\n",
        capture_output=True,
        text=True,
        encoding="utf-8",
        cwd=str(ROOT),
        timeout=120,
    )
    line = (proc.stdout or "").strip().splitlines()
    if not line:
        return {"成功": False, "错误": {"码": "E_STUB", "信息": (proc.stderr or "桥无响应").strip()[:300]}}
    return json.loads(line[0])


CALLS = []


def handle(source, cmd, args):
    args = args or {}
    CALLS.append(cmd)
    if cmd == "zhc_version":
        return {"version": "0.1.0", "ok": True, "zhc": str(ROOT / "zhc.py"), "python": "python",
                "targets": ["x86-64", "wasm32-wasi", "wasm32-unknown-unknown"]}
    if cmd == "zhc_fs_list":
        return fs_list(args.get("dir"))
    if cmd == "zhc_bridge_call":
        return bridge_call(args)
    if cmd == "zhc_fs_read":
        p = pathlib.Path(args["path"])
        return {"path": str(p), "content": p.read_text(encoding="utf-8", errors="replace")}
    if cmd == "zhc_fs_write":
        p = pathlib.Path(args["path"])
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(args.get("content", ""), encoding="utf-8")
        return {"path": str(p), "name": p.name}
    return {}


info = {}
before = set(p.name for p in EXPORT_DIR.glob("*.xlsx")) if EXPORT_DIR.exists() else set()

with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=True, args=["--allow-file-access-from-files"])
    pg = b.new_page(viewport={"width": 1440, "height": 900})
    errors = []
    pg.on("pageerror", lambda e: errors.append("PAGEERROR: " + str(e)))
    pg.expose_binding("__stub", handle)
    pg.add_init_script("window.__TAURI__ = { core: { invoke: (c, a) => Promise.resolve(window.__stub(c, a || {})) } };")
    pg.goto(UI.joinpath("index.html").as_uri(), wait_until="load")
    pg.wait_for_timeout(2000)

    info["has_backend"] = pg.evaluate("!!window.Z && window.Z.hasBackend")
    info["tree_rows"] = pg.evaluate("document.querySelectorAll('#tree .tree-row').length")
    info["root_path"] = pg.evaluate("(document.querySelector('#tree .tree-row')||{dataset:{}}).dataset.path")
    info["out_text"] = pg.evaluate("(document.getElementById('out')||{}).textContent")
    info["calls"] = CALLS[:8]
    pg.screenshot(path=str(OUT / "zhc_stub_start.png"))

    # 智能体接桥导出
    pg.evaluate("window.Z.showPanel('agent')")
    pg.evaluate(f"window.Z.newDoc('导出测试.txt', {json.dumps(TABLE, ensure_ascii=False)})")
    pg.wait_for_timeout(600)
    info["sel_len"] = pg.evaluate(
        "(() => { const c = document.getElementById('code'); c.focus(); c.selectionStart = 0; c.selectionEnd = c.value.length;"
        " return c.selectionEnd - c.selectionStart; })()"
    )
    t0 = time.time()
    pg.evaluate("window.Z.agentAsk('把选中的表格导出成 xlsx')")
    produced = None
    for _ in range(40):
        pg.wait_for_timeout(500)
        now = set(x.name for x in EXPORT_DIR.glob("*.xlsx")) if EXPORT_DIR.exists() else set()
        if now - before:
            produced = sorted(now - before)[0]
            break
    info["export_file"] = produced
    info["export_wait_s"] = round(time.time() - t0, 1)
    if produced:
        fp = EXPORT_DIR / produced
        info["export_bytes"] = fp.stat().st_size
        with open(fp, "rb") as f:
            info["export_magic"] = f.read(2).hex()
    info["agent_last"] = pg.evaluate("(document.querySelector('#agentLog .msg:last-child')||{}).textContent")
    info["errors"] = errors
    pg.screenshot(path=str(OUT / "zhc_stub_agent.png"))
    b.close()

print(json.dumps(info, ensure_ascii=False, indent=2))
