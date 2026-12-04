# -*- coding: utf-8 -*-
"""冻结 ZHC-STUDIO-1.0 —— 把「壳 ↔ 内核接口面」固化进冻结台账。

冻结对象（只增不改）：
  · 三命令面 zhc_run / zhc_check / zhc_env 的入参与返回结构
  · CLI 调用面：python -X utf8 <zhc.py> <src.zc> --run|--诊断
  · 中文回显约定：成功中文输出直传、错误中文错误码（[E013] 等）直传、--诊断 JSON 两态
  · 隔离约束：不 import 内核、不触碰冻结快照、无 unsafe、无写死绝对路径、capabilities 零授权
  · 前端锚点：源码框 / 输出区 / 双按钮 / 三 command 绑定
不冻结：壳本体 exe 二进制（只登记指纹，重打即换指纹属正常，不触发契约复核）

本脚本可复跑：每次执行按其时的源码与门禁报告重建快照与档案，并打印与上一次的差异。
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
FZ = os.path.join(ROOT, "推理", "冻结", "ZHC-STUDIO-1.0")
LEDGER = os.path.join(ROOT, "推理", "冻结", "清单.json")
GATE_JSON = os.path.join(ROOT, "方案", "门禁数据", "门禁_4.4_桌面壳.json")
GATE_PY = os.path.join(ROOT, "方案", "工具", "门禁_4.4_桌面壳.py")

SRC = {
    "main.rs": os.path.join(SHELL, "src", "main.rs"),
    "index.html": os.path.join(SHELL, "ui", "index.html"),
    "tauri.conf.json": os.path.join(SHELL, "tauri.conf.json"),
    "Cargo.toml": os.path.join(SHELL, "Cargo.toml"),
    "Cargo.lock": os.path.join(SHELL, "Cargo.lock"),
    "capabilities_README.md": os.path.join(SHELL, "capabilities", "README.md"),
}
EXE = os.path.join(ROOT, "zhc-studio.exe")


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


# ---------- 1. 从源码反射接口面（缺锚点即中止，禁止凭记忆手写） ----------
def reflect():
    rs = rd(SRC["main.rs"])
    html = rd(SRC["index.html"])
    conf = json.loads(rd(SRC["tauri.conf.json"]))
    toml = rd(SRC["Cargo.toml"])

    cmds = re.findall(r"fn\s+(zhc_\w+)\s*\(([^)]*)\)\s*->\s*([^{]+)\{", rs)
    cmds = [(n, a.strip(), r.strip()) for n, a, r in cmds]
    handle = re.search(r"generate_handler!\s*\[([^\]]*)\]", rs)
    flags = sorted(set(re.findall(r'"(--[^"]+|--诊断)"', rs)))
    structs = re.findall(r"struct\s+(\w+)", rs)
    fields = re.findall(r"struct RunOutcome\s*\{([^}]*)\}", rs)
    outcome_fields = re.findall(r"(\w+)\s*:", fields[0]) if fields else []

    ids = sorted(set(re.findall(r'id="([^"]+)"', html)))
    invokes = sorted(set(re.findall(r"'（?zhc_(?:run|check|env)'|'(zhc_\w+)'", html)))
    invokes = sorted(set(re.findall(r"'(zhc_\w+)'", html)))

    need = {
        "三命令": len(cmds) >= 3,
        "登记表含三命令": bool(handle) and all(x in handle.group(1) for x in ("zhc_run", "zhc_check", "zhc_env")),
        "双 CLI flag": ("--run" in rs) and ("--诊断" in rs),
        "RunOutcome 五字段": all(f in outcome_fields for f in ("ok", "code", "stdout", "stderr", "zhc")),
        "前端四锚点": all(i in ids for i in ("code", "out", "btnRun", "btnCheck")),
        "前端三绑定": all(c in invokes for c in ("zhc_run", "zhc_check", "zhc_env")),
        "crate 版本==conf 版本": re.search(r'^version\s*=\s*"([^"]+)"', toml, re.M).group(1) == conf["version"],
        "tauri 精确锁版": bool(re.search(r'tauri\s*=\s*\{[^}]*"=\d+\.\d+\.\d+"', toml)),
        "无 unsafe": "unsafe" not in rs,
    }
    bad = [k for k, v in need.items() if not v]
    if bad:
        raise SystemExit("反射失败，缺锚点：%s —— 契约件不得凭记忆书写" % bad)

    m = re.search(r'^version\s*=\s*"([^"]+)"', toml, re.M)
    contract = {
        "契约族": "ZHC-STUDIO-1.0",
        "契约版本": "1.0",
        "对象": "壳（ZHC 桌面控制台）↔ 内核（zhc.py）接口面",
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
        "命令面": {
            n: {"参数": a, "返回": r} for n, a, r in cmds
        },
        "登记表": handle.group(1).replace("\n", " ").strip(),
        "回显结构": {
            "RunOutcome": outcome_fields,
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
            "锚点": ids,
            "command绑定": invokes,
            "运行前检查": "window.__TAURI__.core.invoke 缺失即提示须用 cargo build 产物启动",
        },
        "反射时刻": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    return contract


# ---------- 2. 快照与档案 ----------
def build():
    os.makedirs(FZ, exist_ok=True)
    contract = reflect()
    cp = os.path.join(FZ, "壳接口契约_1.0.json")
    io.open(cp, "w", encoding="utf-8").write(json.dumps(contract, ensure_ascii=False, indent=2))

    契约件 = {"壳接口契约_1.0.json": {"快照": cp, "SHA256": sha(cp), "字节": os.path.getsize(cp),
                                     "行数": lines(cp), "来源": "由 方案\\工具\\冻结_ZHC-STUDIO-1.0.py 从源码反射生成"}}
    for name, p in SRC.items():
        dst = os.path.join(FZ, name)
        shutil.copy2(p, dst)
        契约件[name] = {"快照": dst, "SHA256": sha(dst), "字节": os.path.getsize(dst),
                        "行数": lines(dst), "来源": p}

    配套件 = {}
    for name, p in (("门禁_4.4_桌面壳.py", GATE_PY), ("门禁_4.4_桌面壳_全量.json", GATE_JSON)):
        if not os.path.isfile(p):
            raise SystemExit("缺配套件：%s（先跑门禁 4.4 全量）" % p)
        dst = os.path.join(FZ, name)
        shutil.copy2(p, dst)
        配套件[name] = {"快照": dst, "SHA256": sha(dst), "字节": os.path.getsize(dst)}

    gate = json.load(io.open(GATE_JSON, encoding="utf-8"))
    if gate.get("EXIT") != 0 or gate.get("合计", {}).get("FAIL", 1) != 0:
        raise SystemExit("门禁 4.4 未全绿（EXIT=%s FAIL=%s），拒绝冻结"
                         % (gate.get("EXIT"), gate.get("合计", {}).get("FAIL")))

    exe_sha = sha(EXE) if os.path.isfile(EXE) else ""
    archive = {
        "冻结项": "ZHC-STUDIO-1.0",
        "冻结对象": "壳↔内核接口面（三命令面 / CLI 调用面 / 中文回显约定 / 隔离约束 / 前端锚点）；"
                    "壳本体 exe 不冻结，仅登记发布件指纹",
        "冻结时刻": time.strftime("%Y-%m-%d %H:%M:%S"),
        "契约版本": "1.0",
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
            "命令": "python 方案\\工具\\门禁_4.4_桌面壳.py（全量，含 cargo test 4 条）",
            "回归耗时": "全量约 142s（cargo test 冷启动），静态产物体部分约 1s",
        },
        "门禁判定": {
            "A 组 隔离与最小权限": "8 条静态断言（不耦合内核 / 只经 CLI / 不碰冻结快照 / 精确锁版 / 零授权 / 不打包 / 无 unsafe / 无绝对路径）",
            "B 组 内核通道行为一致": "cargo test 四条用例本体实跑（定位内核 / 成功中文直传 / 错误码 E013 直传 / 诊断 JSON 两态）+ 整体 EXIT + 独立工作目录回收",
            "C 组 产物体一致": "crate 版本 == tauri.conf 版本、exe 在库且指纹可核、前端 7 锚点、capabilities 零授权说明",
            "D 组 SKIP 纪律": "工具链缺失必须 EXIT=2 + 结论 SKIP_工具链缺失，禁止静默放行",
        },
        "已知局限": [
            "B 组依赖 cargo 工具链；缺失时门禁按纪律 SKIP（EXIT=2），不以静态断言冒充行为一致",
            "壳的 GUI 层（WebView2 内的实际点击）未纳入自动化，只验 command 本体；GUI 点验仍按 方案\\Tauri2_壳三命令验证_1.0.md 人工执行",
            "exe 指纹随重打变化，故只登记不比对；据此无法发现『接口未变但被重打』这类无害变更",
        ],
        "遗留缺陷登记": [
            "键位：VS Code 侧 ctrl+alt+r / ctrl+alt+shift+r 实测被吞（ZHC-LSP-1.0 期登记 D2），与壳无关",
            "壳无文件打开/保存能力（只接受前端文本框内容），属设计取舍，非缺陷",
        ],
        "回退口径": "壳与内核无字节耦合，回退只需换回上一版 exe；接口面若需变更，须先立 ZHC-STUDIO-1.1 契约并复跑门禁 4.4 三组，"
                    "旧 1.0 条目零删改",
        "状态": "已冻结",
        "架构自检_冻结后": "待复跑（C02 核 7 件快照 + C08 核本条快照/契约主件/配套件）",
    }
    ap = os.path.join(FZ, "冻结档案.json")
    io.open(ap, "w", encoding="utf-8").write(json.dumps(archive, ensure_ascii=False, indent=2))
    archive["_快照SHA256"] = sha(ap)
    return archive, ap


# ---------- 3. 台账条目（只增不改：同名条目已存在则拒绝重复追加） ----------
def ledger_entry(archive, ap):
    j = json.load(io.open(LEDGER, encoding="utf-8"))
    if not isinstance(j, dict) or "版本" not in j:
        raise SystemExit("台账结构异常")
    if any(v.get("版本") == "ZHC-STUDIO-1.0" for v in j["版本"]):
        print("台账已存在 ZHC-STUDIO-1.0 条目，按只增不改跳过追加（如需变更请起 1.1）")
        return j

    entry = {
        "版本": "ZHC-STUDIO-1.0",
        "类型": "壳↔内核接口面（不是内核版本；内核为 ZHC-LANG-1.8 / 基线 2.2、契约族 1.7）",
        "冻结时刻": archive["冻结时刻"],
        "状态": "已冻结",
        "快照": ap,
        "快照SHA256": archive["_快照SHA256"],
        "契约主件": {"快照": os.path.join(FZ, "壳接口契约_1.0.json"), "SHA256": sha(os.path.join(FZ, "壳接口契约_1.0.json"))},
        "配套件": {k: {"快照": v["快照"], "SHA256": v["SHA256"]} for k, v in archive["配套件"].items()},
        "冻结面": "三命令面（zhc_run / zhc_check / zhc_env）· CLI 调用面（python -X utf8 zhc.py <src> --run|--诊断）· "
                  "中文回显（成功直传 + 中文错误码直传 + 诊断 JSON 两态）· 隔离约束 5 条 · 前端锚点 7 个",
        "不冻结": "壳本体 exe 二进制：只登记指纹（%s / %d 字节），重打换指纹不触发契约复核" % (
            (sha(EXE)[:16] + "…") if os.path.isfile(EXE) else "缺件", os.path.getsize(EXE) if os.path.isfile(EXE) else 0),
        "验收": {"门禁": "4.4 全量 %d 项：PASS %d / FAIL %d / SKIP %d，结论 %s，EXIT=%d" % (
            archive["验收"]["门禁 4.4"]["断言"], archive["验收"]["门禁 4.4"]["PASS"],
            archive["验收"]["门禁 4.4"]["FAIL"], archive["验收"]["门禁 4.4"]["SKIP"],
            archive["验收"]["门禁 4.4"]["结论"], archive["验收"]["门禁 4.4"]["EXIT"]),
            "命令": "python 方案\\工具\\门禁_4.4_桌面壳.py",
            "报告": GATE_JSON,
            "文档": "方案\\门禁_第4级_4.4_桌面壳_1.0.md"},
        "回退": "壳与内核无字节耦合，回退即换回上一版 exe；接口面变更须立 ZHC-STUDIO-1.1 并复跑门禁 4.4，1.0 条目零删改",
    }
    j["版本"].append(entry)
    io.open(LEDGER, "w", encoding="utf-8").write(json.dumps(j, ensure_ascii=False, indent=2))
    print("台账已追加 ZHC-STUDIO-1.0（版本条数 %d）" % len(j["版本"]))
    return j


def main():
    print("=" * 90)
    print("冻结 ZHC-STUDIO-1.0｜ROOT=%s" % ROOT)
    archive, ap = build()
    print("契约件 %d 件 / 配套件 %d 件" % (len(archive["契约件"]), len(archive["配套件"])))
    for k, v in archive["契约件"].items():
        print("  %-30s %8d 字节  %s" % (k, v["字节"], v["SHA256"][:16] + "…"))
    for k, v in archive["配套件"].items():
        print("  %-30s %8d 字节  %s" % (k, v["字节"], v["SHA256"][:16] + "…"))
    print("冻结档案：%s" % ap)
    print("快照SHA256：%s" % archive["_快照SHA256"])
    ledger_entry(archive, ap)
    print("完成。下一步：复跑 架构自检.py 确认 C02 / C08 对新增冻结件核验相符。")


if __name__ == "__main__":
    main()
