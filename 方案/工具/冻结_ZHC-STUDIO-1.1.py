# -*- coding: utf-8 -*-
"""冻结 ZHC-STUDIO-1.1 —— 把「壳 ↔ 内核接口面 · 2.0 多文件前端口径」固化进冻结台账。

立版动因（相对 1.0）：
  1.0 的前端面只认 index.html 单文件 7 锚点（code / out / btnRun / btnCheck +
  zhc_run / zhc_check / invoke）。2.0 界面换代后前端拆为五件，运行与诊断统一走
  Z.call('zhc_call', {flag:'--run' / '--诊断'}) 白名单通道，旧锚点已不存在，
  门禁 4.4 C3 因断言口径过期而红。故立 1.1：前端面口径迁到五文件 + 新锚点集 +
  zhc_call 白名单通道，并同步改 门禁_4.4_桌面壳.py 的 C3 判据。

向前兼容（1.0 零删改）：
  · 1.0 三命令面（zhc_run / zhc_check / zhc_env）与 CLI 调用面、中文回显约定、
    隔离约束 5 条 全部保留，1.1 只做增量；
  · 台账中 ZHC-STUDIO-1.0 条目一字不动，本脚本只读复核其快照/契约主件/配套件指纹。

不冻结：壳本体 exe 二进制（只登记指纹，重打即换指纹属正常，不触发契约复核）。

本脚本可复跑：每次执行按其时的源码与门禁报告重建快照与档案，并打印差异。
"""
import hashlib
import io
import json
import os
import re
import shutil
import sys
import time

if hasattr(sys.stdout, "buffer"):
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
SHELL = os.path.join(ROOT, "桌面壳")
UI = os.path.join(SHELL, "ui")
FZ = os.path.join(ROOT, "推理", "冻结", "ZHC-STUDIO-1.1")
FZ10 = os.path.join(ROOT, "推理", "冻结", "ZHC-STUDIO-1.0")
LEDGER = os.path.join(ROOT, "推理", "冻结", "清单.json")
GATE_JSON = os.path.join(ROOT, "方案", "门禁数据", "门禁_4.4_桌面壳.json")
GATE_GUI_JSON = os.path.join(ROOT, "方案", "门禁数据", "门禁_4.4_桌面壳_GUI.json")
GATE_PY = os.path.join(ROOT, "方案", "工具", "门禁_4.4_桌面壳.py")
GATE_GUI_PY = os.path.join(ROOT, "方案", "工具", "门禁_4.4_桌面壳_GUI.py")

UI_FILES = ("index.html", "app-ui.js", "app.js", "lang.js", "style.css")

SRC = {
    "main.rs": os.path.join(SHELL, "src", "main.rs"),
    "index.html": os.path.join(UI, "index.html"),
    "app-ui.js": os.path.join(UI, "app-ui.js"),
    "app.js": os.path.join(UI, "app.js"),
    "lang.js": os.path.join(UI, "lang.js"),
    "style.css": os.path.join(UI, "style.css"),
    "tauri.conf.json": os.path.join(SHELL, "tauri.conf.json"),
    "Cargo.toml": os.path.join(SHELL, "Cargo.toml"),
    "Cargo.lock": os.path.join(SHELL, "Cargo.lock"),
    "capabilities_README.md": os.path.join(SHELL, "capabilities", "README.md"),
}
EXE = os.path.join(ROOT, "zhc-studio.exe")

# 2.0 锚点集（与 门禁_4.4_桌面壳.py C3 判据逐字一致）
ANCHORS = ['id="code"', 'id="out"', 'id="btnRunTop"', 'id="btnCheckTop"', 'id="btnClearOut"',
           'id="btnCopyOut"', 'id="btnBuild"', 'id="emptySample"', 'id="modalClose"', 'id="sbEngine"']


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def rd(p):
    return io.open(p, encoding="utf-8", errors="replace").read()


def lines(p):
    return rd(p).count("\n") + 1


# ---------- 1. 从源码反射 2.0 接口面（缺锚点即中止，禁止凭记忆手写） ----------
def reflect():
    rs = rd(SRC["main.rs"])
    html = rd(SRC["index.html"])
    conf = json.loads(rd(SRC["tauri.conf.json"]))
    toml = rd(SRC["Cargo.toml"])

    cmds = [(n, a.strip(), r.strip()) for n, a, r in
            re.findall(r"fn\s+(zhc_\w+)\s*\(([^)]*)\)\s*->\s*([^{]+)\{", rs)]
    handle = re.search(r"generate_handler!\s*\[([^\]]*)\]", rs)
    handle_txt = handle.group(1).replace("\n", " ").strip() if handle else ""

    safe_body = re.search(r"fn is_safe_flag\(flag:\s*&str\)\s*->\s*bool\s*\{(.*?)\n\}", rs, re.S)
    flags = sorted(set(re.findall(r'"(--[^"\s]+|--诊断)"', safe_body.group(1)))) if safe_body else []
    tgt_body = re.search(r"fn is_target\(t:\s*&str\)\s*->\s*bool\s*\{(.*?)\n\}", rs, re.S)
    targets = sorted(set(re.findall(r'"([^"]+)"', tgt_body.group(1)))) if tgt_body else []

    call_body = re.search(r"fn zhc_call\([^)]*\)\s*->\s*Result<[^{]*\{(.*?)\n\}", rs, re.S)
    call_guard = bool(call_body) and "is_safe_flag" in call_body.group(1)

    ro = re.findall(r"struct RunOutcome\s*\{([^}]*)\}", rs)
    bo = re.findall(r"struct BuildOutcome\s*\{([^}]*)\}", rs)
    ro_f = re.findall(r"(\w+)\s*:", ro[0]) if ro else []
    bo_f = re.findall(r"(\w+)\s*:", bo[0]) if bo else []

    ids = sorted(set(re.findall(r'id="([^"]+)"', html)))
    refs = sorted(set(re.findall(r'<(?:script|link)\b[^>]*?(?:src|href)="([^"]+)"', html)))
    js = rd(SRC["app-ui.js"]) + rd(SRC["app.js"])
    css = rd(SRC["style.css"])
    lang = rd(SRC["lang.js"])
    gate = rd(GATE_PY)

    need = {
        "2.0 命令面 ≥ 11 条": len(cmds) >= 11,
        "登记表含 11 命令": all(x in handle_txt for x in
                          ("zhc_run", "zhc_check", "zhc_env", "zhc_fs_list", "zhc_fs_read",
                           "zhc_fs_write", "zhc_build", "zhc_call", "zhc_version",
                           "zhc_reveal", "zhc_bridge_call")),
        "1.0 三命令面仍在": all(x in handle_txt for x in ("zhc_run", "zhc_check", "zhc_env")),
        "双 CLI flag 仍在": ("--run" in rs) and ("--诊断" in rs),
        "白名单 7 标志": flags == sorted(["--run", "--诊断", "--emit-c", "--api", "--关于", "--版本", "--调试"]),
        "zhc_call 走白名单校验": call_guard,
        "转换目标 3 项": targets == ["wasm32-unknown-unknown", "wasm32-wasi", "x86-64"],
        "RunOutcome 五字段": all(f in ro_f for f in ("ok", "code", "stdout", "stderr", "zhc")),
        "BuildOutcome 十字段": all(f in bo_f for f in ("ok", "code", "target", "artifact", "name",
                                                    "bytes", "sha256", "stdout", "stderr", "zhc")),
        "前端五件在库非空": all(os.path.isfile(os.path.join(UI, f)) and os.path.getsize(os.path.join(UI, f)) > 0
                        for f in UI_FILES),
        "索引引用四资源": all(f in refs for f in ("style.css", "lang.js", "app.js", "app-ui.js")),
        "2.0 锚点 10 项": all(a in html for a in ANCHORS),
        "zhc_call 通道在前端": ("zhc_call" in js) and (("'--run'" in js) or ('"--run"' in js))
                       and (("'--诊断'" in js) or ('"--诊断"' in js)),
        "前端无内联 invoke 遗留": "invoke(" not in html,
        "lang.js 有语言表": all(k in lang for k in ("keywords", "types", "builtins")),
        "style.css 有样式规模": css.count("{") > 100,
        "crate 版本==conf 版本": re.search(r'^version\s*=\s*"([^"]+)"', toml, re.M).group(1) == conf["version"],
        "tauri 精确锁版": bool(re.search(r'tauri\s*=\s*\{[^}]*"=\d+\.\d+\.\d+"', toml)),
        "无 unsafe": "unsafe" not in rs,
        "capabilities 零授权件": len([x for x in os.listdir(os.path.join(SHELL, "capabilities"))
                              if x.lower().endswith(".json")]) == 0 if os.path.isdir(
            os.path.join(SHELL, "capabilities")) else False,
        "门禁 C3 已为 1.1 口径": all(k in gate for k in ('"app-ui.js"', '"app.js"', '"lang.js"',
                                                   '"style.css"', "zhc_call", "btnRunTop")),
    }
    bad = [k for k, v in need.items() if not v]
    if bad:
        raise SystemExit("反射失败，缺锚点：%s —— 契约件不得凭记忆书写" % bad)

    m = re.search(r'^version\s*=\s*"([^"]+)"', toml, re.M)
    contract = {
        "契约族": "ZHC-STUDIO-1.1",
        "契约版本": "1.1",
        "对象": "壳（ZHC 桌面控制台 2.0）↔ 内核（zhc.py）接口面",
        "继承": {
            "基线": "ZHC-STUDIO-1.0",
            "向前兼容": "1.0 三命令面 / CLI 调用面 / 中文回显约定 / 隔离约束 5 条 全部保留；1.1 只做增量",
            "1.0 条目": "台账 ZHC-STUDIO-1.0 条目零删改，其快照/契约主件/配套件指纹经只读复核仍相符",
        },
        "不冻结": "壳本体 exe 二进制（重打即换指纹，只登记指纹，不触发契约复核）",
        "壳": {
            "crate": "zhc-studio",
            "版本": m.group(1),
            "tauri": re.search(r'tauri\s*=\s*\{[^}]*"=([\d.]+)"', toml).group(1),
            "tauri-build": re.search(r'tauri-build\s*=\s*\{[^}]*"=([\d.]+)"', toml).group(1),
            "identifier": conf["identifier"],
            "productName": conf["productName"],
            "frontendDist": conf["build"]["frontendDist"],
            "bundle_active": conf["bundle"]["active"],
        },
        "CLI调用面": {
            "命令行": ["python", "-X", "utf8", "<zhc.py>", "<src.zc>", "<flag>"],
            "run_flag": "--run",
            "check_flag": "--诊断",
            "解释器可覆盖": "ZHC_PYTHON",
            "内核可覆盖": ["ZHC_BIN（指向 zhc.py 文件）", "ZHC_HOME（指向其目录）"],
            "回退定位": "exe 所在目录向上最多 6 级查找 zhc.py",
            "工作目录": "每次调用独立目录 <ZHC_STUDIO_DIR 或系统临时目录>/<tag>_<pid>_<纳秒>_<序号>",
            "回收": "调用后整目录删除（cl 产出的 .c/.exe 一并回收）",
            "隔离": "只经子进程调用，不 import 内核、不读冻结快照",
        },
        "命令面": {n: {"参数": a, "返回": r} for n, a, r in cmds},
        "登记表": handle_txt,
        "白名单通道": {
            "调用点": "zhc_call(source, flag)",
            "校验": "is_safe_flag(flag) 不通过即 Err（前端不得拼接任意命令行）",
            "允许标志": flags,
            "转换目标": targets,
            "产物命名": "sanitize_name 仅保留 alnum / _ / - / .，其余转 _",
        },
        "回显结构": {
            "RunOutcome": ro_f,
            "BuildOutcome": bo_f,
            "ok": "进程退出码是否为 0",
            "code": "退出码原值（Some(i32) / None）",
            "stdout": "UTF-8 无损解码后的标准输出",
            "stderr": "UTF-8 无损解码后的标准错误",
            "zhc": "本次实际调用的 zhc.py 绝对路径",
        },
        "中文回显约定": {
            "成功": "直传内核中文 stdout（如「你好，老孟」「[编译成功]」「结果：7」）",
            "错误": "直传中文错误码行（如 [E013]、[E208]），壳不做二次翻译",
            "诊断": "--诊断 输出 JSON 两态：正常 {\"ok\": true, \"消息\": \"\"}；异常含 \"码\": \"E013\"",
        },
        "隔离约束": [
            "不得 use/mod/include 内核源码，不得 pyo3/cpython 直连",
            "可执行代码内不得出现冻结快照路径或冻结字样",
            "不得出现 unsafe 块",
            "不得写死盘符绝对路径",
            "capabilities 目录零能力声明（不授予 fs/shell 等插件权限面）",
        ],
        "前端面": {
            "文件清单": {f: {"字节": os.path.getsize(os.path.join(UI, f)),
                            "SHA256": sha(os.path.join(UI, f))} for f in UI_FILES},
            "索引引用": refs,
            "锚点集": ANCHORS,
            "id 总数": len(ids),
            "command绑定": sorted(set(re.findall(r"zhc_\w+", js))),
            "运行通道": "Z.call('zhc_call', {source, flag:'--run'})",
            "诊断通道": "Z.call('zhc_call', {source, flag:'--诊断'})",
            "清空通道": "btnClearOut 直点 + 输出区文本置空",
            "运行前检查": "window.__TAURI__.core.invoke 缺失即提示须用 cargo build 产物启动",
        },
        "门禁判据迁移": {
            "C3 1.0 口径": "index.html 单文件 7 锚点：id=code / id=out / id=btnRun / id=btnCheck / 'zhc_run' / 'zhc_check' / invoke(",
            "C3 1.1 口径": "五文件在库非空 + 索引引用齐备 + 2.0 锚点 10 项 + zhc_call 白名单通道（zhc_call / --run / --诊断）",
            "迁移理由": "2.0 界面换代后旧锚点物理不存在，属断言口径过期而非功能回归；口径只认 2.0 可观测事实",
        },
        "反射时刻": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    return contract, ids, refs, flags


# ---------- 2. 1.0 只读复核（零改动证明） ----------
def verify_10():
    路 = os.path.join(FZ10, "冻结档案.json")
    if not os.path.isfile(路):
        return {"结论": "1.0 快照目录缺失，未复核"}
    档 = json.load(io.open(路, encoding="utf-8"))
    坏 = []
    if 档.get("_快照SHA256") and sha(路) != 档["_快照SHA256"]:
        坏.append("冻结档案 SHA 与档案自记不符")
    for 名, 信息 in (档.get("契约件") or {}).items():
        快照 = 信息.get("快照", "")
        if not os.path.isfile(快照):
            坏.append("%s 快照不可达" % 名)
        elif sha(快照) != 信息.get("SHA256"):
            坏.append("%s 快照 SHA 不符" % 名)
    for 名, 信息 in (档.get("配套件") or {}).items():
        快照 = 信息.get("快照", "")
        if not os.path.isfile(快照):
            坏.append("配套件 %s 快照不可达" % 名)
        elif sha(快照) != 信息.get("SHA256"):
            坏.append("配套件 %s SHA 不符" % 名)
    return {"结论": "1.0 快照与契约件/配套件指纹全部相符，零删除零改动" if not 坏 else "；".join(坏),
            "契约件件数": len(档.get("契约件") or {}), "配套件件数": len(档.get("配套件") or {})}


# ---------- 3. 快照与档案 ----------
def build():
    os.makedirs(FZ, exist_ok=True)
    contract, ids, refs, flags = reflect()
    cp = os.path.join(FZ, "壳接口契约_1.1.json")
    io.open(cp, "w", encoding="utf-8").write(json.dumps(contract, ensure_ascii=False, indent=2))

    契约件 = {"壳接口契约_1.1.json": {"快照": cp, "SHA256": sha(cp), "字节": os.path.getsize(cp),
                                     "行数": lines(cp),
                                     "来源": "由 方案\\工具\\冻结_ZHC-STUDIO-1.1.py 从源码反射生成"}}
    for name, p in SRC.items():
        dst = os.path.join(FZ, name)
        shutil.copy2(p, dst)
        契约件[name] = {"快照": dst, "SHA256": sha(dst), "字节": os.path.getsize(dst),
                        "行数": lines(dst), "来源": p}

    配套件 = {}
    for name, p in (("门禁_4.4_桌面壳.py", GATE_PY), ("门禁_4.4_桌面壳_全量.json", GATE_JSON),
                    ("门禁_4.4_桌面壳_GUI.py", GATE_GUI_PY), ("门禁_4.4_桌面壳_GUI.json", GATE_GUI_JSON)):
        if not os.path.isfile(p):
            raise SystemExit("缺配套件：%s（先跑对应门禁）" % p)
        dst = os.path.join(FZ, name)
        shutil.copy2(p, dst)
        配套件[name] = {"快照": dst, "SHA256": sha(dst), "字节": os.path.getsize(dst)}

    gate = json.load(io.open(GATE_JSON, encoding="utf-8"))
    if gate.get("EXIT") != 0 or gate.get("合计", {}).get("FAIL", 1) != 0:
        raise SystemExit("门禁 4.4 未全绿（EXIT=%s FAIL=%s），拒绝冻结"
                         % (gate.get("EXIT"), gate.get("合计", {}).get("FAIL")))
    gui = {}
    if os.path.isfile(GATE_GUI_JSON):
        gui = json.load(io.open(GATE_GUI_JSON, encoding="utf-8"))

    exe_sha = sha(EXE) if os.path.isfile(EXE) else ""
    archive = {
        "冻结项": "ZHC-STUDIO-1.1",
        "冻结对象": "壳↔内核接口面 · 2.0 多文件前端口径（11 命令面 / zhc_call 白名单通道 / 五文件前端面 / "
                    "CLI 调用面 / 中文回显约定 / 隔离约束 5 条）；壳本体 exe 不冻结，仅登记发布件指纹",
        "继承": {
            "基线": "ZHC-STUDIO-1.0",
            "向前兼容": "1.0 三命令面（zhc_run / zhc_check / zhc_env）、CLI 调用面、中文回显约定、隔离约束 5 条全部保留；"
                        "1.1 仅把前端面口径由 1.0 七锚点迁到 2.0 五文件 + 新锚点集 + zhc_call 白名单通道",
            "1.0 条目": "台账 ZHC-STUDIO-1.0 条目零删改（本脚本只读复核，不写 1.0 任何文件）",
            "1.0 只读复核": verify_10(),
        },
        "冻结时刻": time.strftime("%Y-%m-%d %H:%M:%S"),
        "契约版本": "1.1",
        "只增不改": True,
        "快照目录": FZ,
        "契约件": 契约件,
        "配套件": 配套件,
        "基线指纹": {
            "壳 exe": {"文件": EXE, "字节": os.path.getsize(EXE) if os.path.isfile(EXE) else 0,
                       "SHA256": exe_sha,
                       "说明": "exe 属可重打产物，指纹仅作留痕；换指纹不触发契约复核，接口面变更才触发"},
            "内核": {"同源于": "推理\\冻结\\ZHC-LANG-1.8\\zhc_基线_2.2.py", "SHA256": sha(os.path.join(ROOT, "zhc.py")),
                     "说明": "壳不绑定内核字节，只绑定 CLI 面；内核升版须复跑门禁 4.4 B 组"},
        },
        "验收": {
            "门禁 4.4": {"断言": gate["合计"]["断言"], "PASS": gate["合计"]["PASS"],
                          "FAIL": gate["合计"]["FAIL"], "SKIP": gate["合计"]["SKIP"],
                          "结论": gate["结论"], "EXIT": gate["EXIT"],
                          "报告": GATE_JSON, "耗时": gate.get("时刻")},
            "门禁 4.4-E GUI": {"断言": gui.get("合计", {}).get("断言", 0), "PASS": gui.get("合计", {}).get("PASS", 0),
                               "FAIL": gui.get("合计", {}).get("FAIL", 0), "结论": gui.get("结论", "未采集"),
                               "报告": GATE_GUI_JSON},
            "命令": "python 方案\\工具\\门禁_4.4_桌面壳.py（全量，含 cargo test）",
            "门禁 4.5": "见 台账『门禁进度』与 方案\\门禁数据\\复跑\\ 最新 4.5 报告（E4 判 4.4 全绿）",
        },
        "门禁判定": {
            "A 组 隔离与最小权限": "8 条静态断言（不耦合内核 / 只经 CLI / 不碰冻结快照 / 精确锁版 / 零授权 / 不打包 / 无 unsafe / 无绝对路径）",
            "B 组 内核通道行为一致": "cargo test 四条用例本体实跑（定位内核 / 成功中文直传 / 错误码 E013 直传 / 诊断 JSON 两态）+ 整体 EXIT + 独立工作目录回收",
            "C 组 产物体一致": "crate 版本 == tauri.conf 版本、exe 在库且指纹可核、前端五文件与新锚点集（1.1 口径）、capabilities 零授权说明",
            "D 组 SKIP 纪律": "工具链缺失必须 EXIT=2 + 结论 SKIP_工具链缺失，禁止静默放行",
            "E 组 GUI 实点": "独立脚本 门禁_4.4_桌面壳_GUI.py（双 UIA 探针，E0–E9 十项，不并入 1.1 冻结配套件断言链但同轮取证）",
        },
        "已知局限": [
            "B 组依赖 cargo 工具链；缺失时门禁按纪律 SKIP（EXIT=2），不以静态断言冒充行为一致",
            "E 组为人工触发的独立脚本，未并入 4.4 主门禁自动序列（挂账待决）",
            "exe 指纹随重打变化，故只登记不比对；据此无法发现『接口未变但被重打』这类无害变更",
        ],
        "遗留缺陷登记": [
            "键位：VS Code 侧 ctrl+alt+r / ctrl+alt+shift+r 实测被吞（ZHC-LSP-1.0 期登记 D2），与壳无关",
            "门禁数据为覆盖式单文件落盘，多轮取证散落在 方案\\门禁数据\\复跑\\ 目录（挂账待决）",
        ],
        "回退口径": "壳与内核无字节耦合，回退只需换回上一版 exe；接口面若需再变更，须先立 ZHC-STUDIO-1.2 契约并复跑门禁 4.4 三组，"
                    "1.0 / 1.1 条目零删改",
        "状态": "已冻结",
        "架构自检_冻结后": "待复跑（C02 核快照件 + C08 核本条快照/契约主件/配套件逐件指纹）",
    }
    ap = os.path.join(FZ, "冻结档案.json")
    io.open(ap, "w", encoding="utf-8").write(json.dumps(archive, ensure_ascii=False, indent=2))
    archive["_快照SHA256"] = sha(ap)
    return archive, ap, contract


# ---------- 4. 台账条目（字符串级纯插入：旧字节零变动） ----------
def ledger_entry(archive, ap):
    raw = io.open(LEDGER, encoding="utf-8").read()
    j = json.loads(raw)
    if not isinstance(j, dict) or "版本" not in j:
        raise SystemExit("台账结构异常")
    if any(v.get("版本") == "ZHC-STUDIO-1.1" for v in j["版本"]):
        print("台账已存在 ZHC-STUDIO-1.1 条目，按只增不改跳过追加（如需变更请起 1.2）")
        return j

    entry = {
        "版本": "ZHC-STUDIO-1.1",
        "类型": "壳↔内核接口面 · 2.0 多文件前端口径（不是内核版本；继承 ZHC-STUDIO-1.0，1.0 条目零删改）",
        "冻结时刻": archive["冻结时刻"],
        "状态": "已冻结",
        "快照": ap,
        "快照SHA256": archive["_快照SHA256"],
        "契约主件": {"快照": os.path.join(FZ, "壳接口契约_1.1.json"),
                      "SHA256": sha(os.path.join(FZ, "壳接口契约_1.1.json"))},
        "配套件": {k: {"快照": v["快照"], "SHA256": v["SHA256"]} for k, v in archive["配套件"].items()},
        "冻结面": "命令面 11 条（zhc_run / zhc_check / zhc_env / zhc_fs_list / zhc_fs_read / zhc_fs_write / "
                  "zhc_build / zhc_call / zhc_version / zhc_reveal / zhc_bridge_call）· zhc_call 白名单通道"
                  "（7 标志：--run / --诊断 / --emit-c / --api / --关于 / --版本 / --调试；3 转换目标）· "
                  "前端面 2.0 五文件（index.html / app-ui.js / app.js / lang.js / style.css）+ 锚点 10 项 · "
                  "CLI 调用面（python -X utf8 zhc.py <src> --run|--诊断）· 中文回显（成功直传 + 中文错误码直传 + "
                  "诊断 JSON 两态）· 隔离约束 5 条",
        "不冻结": "壳本体 exe 二进制：只登记指纹（%s / %d 字节），重打换指纹不触发契约复核" % (
            (sha(EXE)[:16] + "…") if os.path.isfile(EXE) else "缺件",
            os.path.getsize(EXE) if os.path.isfile(EXE) else 0),
        "验收": {"门禁": "4.4 全量 %d 项：PASS %d / FAIL %d / SKIP %d，结论 %s，EXIT=%d" % (
            archive["验收"]["门禁 4.4"]["断言"], archive["验收"]["门禁 4.4"]["PASS"],
            archive["验收"]["门禁 4.4"]["FAIL"], archive["验收"]["门禁 4.4"]["SKIP"],
            archive["验收"]["门禁 4.4"]["结论"], archive["验收"]["门禁 4.4"]["EXIT"]),
            "E 组": "4.4-E GUI %d 项：PASS %d / FAIL %d，结论 %s" % (
                archive["验收"]["门禁 4.4-E GUI"]["断言"], archive["验收"]["门禁 4.4-E GUI"]["PASS"],
                archive["验收"]["门禁 4.4-E GUI"]["FAIL"], archive["验收"]["门禁 4.4-E GUI"]["结论"]),
            "命令": "python 方案\\工具\\门禁_4.4_桌面壳.py",
            "报告": GATE_JSON,
            "文档": "方案\\门禁_第4级_4.4_桌面壳_1.0.md"},
        "继承": {"基线": "ZHC-STUDIO-1.0",
                  "向前兼容": "三命令面 / CLI 调用面 / 中文回显 / 隔离 5 条全部保留，1.1 只增量迁前端面口径",
                  "1.0 条目零删改": archive["继承"]["1.0 只读复核"]["结论"]},
        "回退": "壳与内核无字节耦合，回退即换回上一版 exe；接口面再变更须立 ZHC-STUDIO-1.2 并复跑门禁 4.4，1.0 / 1.1 条目零删改",
    }

    idx = raw.rfind("\n  ]")          # 顶层『版本』数组的闭合行（嵌套数组缩进更深，不会命中）
    if idx < 0 or not raw[idx + 4:].startswith(","):
        raise SystemExit("台账版本数组定位失败，拒绝盲写")
    body = json.dumps(entry, ensure_ascii=False, indent=2)
    body = "\n".join("    " + l for l in body.split("\n"))
    new_raw = raw[:idx] + ",\n" + body + "\n  ]" + raw[idx + 4:]

    j2 = json.loads(new_raw)
    变动 = [k for k in j if k != "版本" and json.dumps(j[k], ensure_ascii=False, sort_keys=True)
            != json.dumps(j2.get(k), ensure_ascii=False, sort_keys=True)]
    旧版本变动 = [v["版本"] for v in j["版本"]
                if json.dumps(v, ensure_ascii=False, sort_keys=True)
                != json.dumps(j2["版本"][[x.get("版本") for x in j2["版本"]].index(v["版本"])],
                              ensure_ascii=False, sort_keys=True)]
    if 变动 or 旧版本变动:
        raise SystemExit("只增不改校验失败：顶层键变动=%s / 旧版本条目变动=%s" % (变动, 旧版本变动))

    io.open(LEDGER, "w", encoding="utf-8", newline="").write(new_raw)
    print("台账已追加 ZHC-STUDIO-1.1（版本条数 %d → %d，旧键与旧版本条目零变动）"
          % (len(j["版本"]), len(j2["版本"])))
    return j2


def main():
    print("=" * 96)
    print("冻结 ZHC-STUDIO-1.1｜ROOT=%s" % ROOT)
    archive, ap, contract = build()
    print("契约件 %d 件 / 配套件 %d 件" % (len(archive["契约件"]), len(archive["配套件"])))
    for k, v in archive["契约件"].items():
        print("  %-30s %8d 字节  %s" % (k, v["字节"], v["SHA256"][:16] + "…"))
    for k, v in archive["配套件"].items():
        print("  %-30s %8d 字节  %s" % (k, v["字节"], v["SHA256"][:16] + "…"))
    print("1.0 只读复核：%s" % archive["继承"]["1.0 只读复核"]["结论"])
    print("前端五件：%s" % " · ".join("%s %d B" % (k, v["字节"]) for k, v in contract["前端面"]["文件清单"].items()))
    print("白名单标志：%s" % " ".join(contract["白名单通道"]["允许标志"]))
    print("冻结档案：%s" % ap)
    print("快照SHA256：%s" % archive["_快照SHA256"])
    ledger_entry(archive, ap)
    print("完成。下一步：复跑 架构自检.py 确认 C02 / C08 对新增冻结件核验相符。")


if __name__ == "__main__":
    main()
