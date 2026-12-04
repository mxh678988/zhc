# -*- coding: utf-8 -*-
"""界面层回归（stub 后端）：命令注册一致性、dock 折叠统一、快捷键、菜单/面板/帮助层、智能体 CHIPS。"""
import json
import os
import pathlib

from playwright.sync_api import sync_playwright

UI = pathlib.Path(r"D:\DevEnv\zhc\桌面壳\ui")
ROOT = pathlib.Path(r"D:\DevEnv\zhc")
OUT = ROOT / "temp" / "冒烟_界面"; OUT.mkdir(parents=True, exist_ok=True)
NOISE = {"__pycache__", ".git", ".svn", ".idea", ".vscode", "node_modules", ".venv", "venv", "target", "dist", ".cache"}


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


def handle(source, cmd, args):
    args = args or {}
    if cmd == "zhc_version":
        return {"version": "0.1.0", "ok": True, "zhc": str(ROOT / "zhc.py"), "python": "python",
                "targets": ["x86-64", "wasm32-wasi", "wasm32-unknown-unknown"]}
    if cmd == "zhc_fs_list":
        return fs_list(args.get("dir"))
    if cmd == "zhc_fs_read":
        p = pathlib.Path(args["path"])
        return {"path": str(p), "content": p.read_text(encoding="utf-8", errors="replace")}
    return {}


info = {}
with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=True, args=["--allow-file-access-from-files"])
    pg = b.new_page(viewport={"width": 1440, "height": 900})
    errors = []
    pg.on("pageerror", lambda e: errors.append("PAGEERROR: " + str(e)))
    pg.expose_binding("__stub", handle)
    pg.add_init_script("window.__TAURI__ = { core: { invoke: (c, a) => Promise.resolve(window.__stub(c, a || {})) } };")
    pg.goto(UI.joinpath("index.html").as_uri(), wait_until="load")
    pg.wait_for_timeout(1800)

    info["cmd"] = pg.evaluate("""(() => {
      const ids = (window.Z.cmdList||[]).map(x => x.id);
      const dup = ids.filter((v,i) => ids.indexOf(v) !== i);
      return { list: ids.length, map: window.Z.cmds.size, dup: [...new Set(dup)],
               hasViewDock: ids.includes('view.dock'), icons: (window.Z.cmdList||[]).filter(x=>x.icon).length };
    })()""")

    info["dock"] = pg.evaluate("""(() => {
      const d = document.getElementById('dock');
      const a = window.Z.toggleDock();
      const collapsed1 = d.classList.contains('collapsed');
      const b2 = window.Z.toggleDock();
      const collapsed2 = d.classList.contains('collapsed');
      const c = window.Z.toggleDock(true);
      const collapsed3 = d.classList.contains('collapsed');
      window.Z.toggleDock(false);
      return { first: a, collapsed1, second: b2, collapsed2, forced: c, collapsed3, final: d.classList.contains('collapsed') };
    })()""")

    info["keymap"] = pg.evaluate("(() => { const k = window.Z.KEYMAP || {}; return { size: Object.keys(k).length, hasDock: k['ctrl+`'] || null, hasPalette: k['ctrl+shift+p'] || null }; })()")

    info["menus"] = pg.evaluate("document.querySelectorAll('.menu-root').length")
    info["chips"] = pg.evaluate("Array.from(document.querySelectorAll('#agentChips .chip')).map(e => e.textContent.trim())")
    info["targets"] = pg.evaluate("document.querySelectorAll('.target-card, .tcard').length")

    # 帮助层
    sheets = {}
    for fn in ["showManual", "showBuiltins", "showErrors", "showKeys", "showAbout"]:
        pg.evaluate(f"window.Z.{fn}()")
        pg.wait_for_timeout(400)
        sheets[fn] = {
            "shown": pg.evaluate("!!document.querySelector('.sheet-mask.show')"),
            "title": pg.evaluate("(document.querySelector('#sheetTitle')||{}).textContent"),
            "rows": pg.evaluate("document.querySelectorAll('.sheet-mask.show tbody tr').length"),
        }
        pg.evaluate("window.Z.sheetClose()")
        pg.wait_for_timeout(100)
    info["sheets"] = sheets

    # 命令面板
    pg.keyboard.press("Control+Shift+P")
    pg.wait_for_timeout(400)
    info["palette"] = pg.evaluate("document.querySelectorAll('#paletteList .palette-item').length")
    pg.keyboard.type("导出")
    pg.wait_for_timeout(250)
    info["palette_export"] = pg.evaluate("Array.from(document.querySelectorAll('#paletteList .palette-item')).map(e=>e.textContent.replace(/\\s+/g,' ').trim())")
    pg.keyboard.press("Escape")

    # 面板切换
    pg.evaluate("window.Z.showPanel('convert')")
    pg.wait_for_timeout(200)
    info["convert_active"] = pg.evaluate("!!document.querySelector('#convert, .convert-center') || !!document.querySelector('#panel-convert')")

    info["errors"] = errors
    pg.screenshot(path=str(OUT / "zhc_ui_regression.png"))
    b.close()

print(json.dumps(info, ensure_ascii=False, indent=2))
